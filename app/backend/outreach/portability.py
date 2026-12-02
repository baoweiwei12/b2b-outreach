"""CSV in and out: import a campaign kept in the old CSV files, and export one as CSV backups.

The CSV columns are the ones the first version of this tool used, so an export can be opened in
a spreadsheet and an old campaign folder can be brought into the database unchanged."""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from sqlalchemy import select

from . import rules
from .errors import Conflict, Invalid
from .models import Draft, Lead, LogEntry, Search
from .services import Outreach, parse_date, parse_int

LEAD_COLUMNS = ["id", *rules.LEAD_FIELDS, "added"]
LOG_COLUMNS = ["at", "lead_id", "channel", "kind", "text", "draft_id"]
SEARCH_COLUMNS = ["date", "platform", "query", "listings", "added", "notes"]
DRAFT_COLUMNS = ["id", "lead_id", "channel", "kind", "recipient", "subject", "text", "status",
                 "created", "approved_at", "approved_hash", "sent_at", "note"]
LEGACY_FILES = ("leads.csv", "drafts.csv", "outreach_log.csv", "searches.csv")


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return [{k: (v or "") for k, v in row.items() if k is not None} for row in csv.DictReader(f)]


def _write(path: Path, columns: list[str], rows: list[dict]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def _dt(v: str) -> dt.datetime | None:
    if not v:
        return None
    try:
        return dt.datetime.fromisoformat(v)
    except ValueError as e:
        raise Invalid(f"not a date-time: {v!r}") from e


def has_legacy_csv(cdir: Path) -> bool:
    return (cdir / "leads.csv").is_file()


def import_csv(svc: Outreach, cdir: Path) -> dict[str, int]:
    """Copy leads.csv, drafts.csv, outreach_log.csv and searches.csv into an empty campaign,
    keeping the lead and draft ids, approval fingerprints and timestamps exactly."""
    s, cid = svc.s, svc.campaign.id
    if s.scalar(select(Lead.id).where(Lead.campaign_id == cid).limit(1)) is not None:
        raise Conflict(f"campaign {svc.campaign.name} already has leads in the database; nothing imported")
    leads: dict[str, Lead] = {}
    for r in _read(cdir / "leads.csv"):
        lead = Lead(campaign_id=cid, code=r["id"], added=parse_date(r.get("added")) or svc.today())
        for f in rules.LEAD_FIELDS:
            v = r.get(f, "")
            if f == "touches":
                lead.touches = parse_int(v, "touches")
            elif f in ("first_contact", "last_contact"):
                setattr(lead, f, parse_date(v))
            else:
                setattr(lead, f, v)
        lead.status = lead.status or "new"
        s.add(lead)
        leads[lead.code] = lead
    s.flush()

    drafts: list[Draft] = []
    for r in _read(cdir / "drafts.csv"):
        lead = leads.get(r["lead_id"])
        if not lead:
            raise Invalid(f"draft {r['id']} points at unknown lead {r['lead_id']}")
        d = Draft(campaign_id=cid, code=r["id"], lead=lead, channel=r["channel"], kind=r["kind"] or "first",
                  recipient=r["recipient"], subject=r["subject"], text=r["text"], status=r["status"] or "pending",
                  created_at=_dt(r.get("created", "")) or svc.clock.now(), approved_at=_dt(r.get("approved_at", "")),
                  approved_hash=r.get("approved_hash", ""), sent_at=_dt(r.get("sent_at", "")), note=r.get("note", ""))
        s.add(d)
        drafts.append(d)
    s.flush()

    def sent_text(d: Draft) -> str:
        return f"Subject: {d.subject}\n\n{d.text}" if d.channel == "email" else d.text

    unmatched = [d for d in drafts if d.status == "sent"]
    log_n = 0
    for r in _read(cdir / "outreach_log.csv"):
        lead = leads.get(r["lead_id"])
        if not lead:
            raise Invalid(f"log entry at {r['at']} points at unknown lead {r['lead_id']}")
        # Link a send to the draft it came from when the text matches exactly.
        draft = next((d for d in unmatched if d.lead is lead and d.channel == r["channel"] and d.kind == r["kind"]
                      and sent_text(d) == r["text"]), None)
        if draft:
            unmatched.remove(draft)
        s.add(LogEntry(campaign_id=cid, lead_id=lead.id, draft_id=draft.id if draft else None, at=_dt(r["at"]),
                       channel=r["channel"], kind=r["kind"], text=r["text"]))
        log_n += 1

    search_n = 0
    for r in _read(cdir / "searches.csv"):
        s.add(Search(campaign_id=cid, date=parse_date(r["date"]) or svc.today(), platform=r["platform"],
                     query=r["query"], listings=r["listings"], added=r["added"], notes=r["notes"]))
        search_n += 1
    s.flush()
    return {"leads": len(leads), "drafts": len(drafts), "log": log_n, "searches": search_n}


def export_csv(svc: Outreach, out: Path) -> list[Path]:
    """Write the campaign's tables as CSV files into `out` (a backup you can open in a spreadsheet)."""
    out.mkdir(parents=True, exist_ok=True)
    codes = {d.id: d.code for d in svc.drafts()}

    def lead_row(x: Lead) -> dict:
        row = {"id": x.code, "added": x.added.isoformat()}
        for f in rules.LEAD_FIELDS:
            v = getattr(x, f)
            row[f] = v.isoformat() if isinstance(v, dt.date) else ("" if v is None else v)
        return row

    def iso(v: dt.datetime | None) -> str:
        return v.isoformat() if v else ""

    files = {
        "leads.csv": (LEAD_COLUMNS, [lead_row(x) for x in svc.leads()]),
        "drafts.csv": (DRAFT_COLUMNS, [
            {"id": d.code, "lead_id": d.lead.code, "channel": d.channel, "kind": d.kind, "recipient": d.recipient,
             "subject": d.subject, "text": d.text, "status": d.status, "created": iso(d.created_at),
             "approved_at": iso(d.approved_at), "approved_hash": d.approved_hash, "sent_at": iso(d.sent_at),
             "note": d.note} for d in svc.drafts()]),
        "outreach_log.csv": (LOG_COLUMNS, [
            {"at": iso(e.at), "lead_id": e.lead.code, "channel": e.channel, "kind": e.kind, "text": e.text,
             "draft_id": codes.get(e.draft_id, "")} for e in svc.log_entries()]),
        "searches.csv": (SEARCH_COLUMNS, [
            {"date": x.date.isoformat(), "platform": x.platform, "query": x.query, "listings": x.listings,
             "added": x.added, "notes": x.notes} for x in svc.searches()]),
    }
    written = []
    for name, (cols, rows) in files.items():
        _write(out / name, cols, rows)
        written.append(out / name)
    return written
