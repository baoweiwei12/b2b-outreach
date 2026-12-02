"""Everything the CLI and the workbench can do to a campaign, in one place.

The CLI and the HTTP API are thin layers over `Outreach`; the rules themselves are in rules.py.
Approving a draft is deliberately only reachable from the workbench API: the CLI has no
approve command, so the agent cannot approve its own drafts.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import docs, rules
from .config import Settings, launcher
from .errors import Conflict, Invalid, NotFound
from .models import Campaign, Draft, Lead, LogEntry, Search

CLOSED_LABEL = {"not_interested": "不感兴趣", "do_not_contact": "勿再联系"}
TEXT_FIELDS = tuple(f for f in rules.LEAD_FIELDS if f not in ("touches", "first_contact", "last_contact"))
# Fields an incoming lead may carry but that are always assigned here.
IGNORED_ON_ADD = ("id", "code", "added")


class Clock:
    """Local wall-clock time. Approvals last for the local calendar day."""

    def now(self) -> dt.datetime:
        return dt.datetime.now().replace(microsecond=0)

    def today(self) -> dt.date:
        return self.now().date()


@dataclass
class AddResult:
    code: str | None
    business: str
    status: str
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


def open_campaign(session: Session, settings: Settings, name: str, clock: Clock | None = None,
                  create: bool = False) -> Campaign:
    """The campaign row for a campaign folder, created on first use."""
    docs.check_name(name)
    row = session.scalar(select(Campaign).where(Campaign.name == name))
    if row:
        return row
    cdir = docs.campaign_dir(settings.campaigns_dir, name)
    if not create and not (cdir / "campaign.md").exists():
        raise NotFound(f"no campaign {name!r} (no {cdir / 'campaign.md'}); run: {launcher()} init {name}")
    row = Campaign(name=name, created_at=(clock or Clock()).now())
    session.add(row)
    session.flush()
    return row


def parse_date(v) -> dt.date | None:
    if v in (None, ""):
        return None
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError as e:
        raise Invalid(f"not a date (YYYY-MM-DD): {v!r}") from e


def parse_int(v, name: str) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError) as e:
        raise Invalid(f"{name} must be a whole number: {v!r}") from e


def lead_dict(lead: Lead) -> dict:
    """A lead as the old CSV row: every field a string, keyed by the visible code."""
    d = {"id": lead.code}
    for f in rules.LEAD_FIELDS:
        v = getattr(lead, f)
        d[f] = v.isoformat() if isinstance(v, dt.date) else ("" if v is None else str(v))
    d["added"] = lead.added.isoformat()
    return d


class Outreach:
    def __init__(self, session: Session, campaign: Campaign, settings: Settings, clock: Clock | None = None):
        self.s = session
        self.campaign = campaign
        self.settings = settings
        self.clock = clock or Clock()

    @property
    def dir(self) -> Path:
        return docs.campaign_dir(self.settings.campaigns_dir, self.campaign.name)

    def today(self) -> dt.date:
        return self.clock.today()

    # ---- leads -------------------------------------------------------------------------------

    def leads(self, statuses: list[str] | None = None) -> list[Lead]:
        q = select(Lead).where(Lead.campaign_id == self.campaign.id)
        if statuses:
            q = q.where(Lead.status.in_(statuses))
        return list(self.s.scalars(q.order_by(Lead.id)))

    def lead(self, code: str) -> Lead:
        row = self.s.scalar(select(Lead).where(Lead.campaign_id == self.campaign.id, Lead.code == code))
        if not row:
            raise NotFound(f"no lead {code}")
        return row

    def find(self, probe: dict) -> list[Lead]:
        pk = rules.lead_keys(probe)
        if not pk:
            return []
        return [r for r in self.leads() if rules.lead_keys(lead_dict(r)) & pk]

    def _next_code(self, model, prefix: str) -> str:
        codes = self.s.scalars(select(model.code).where(model.campaign_id == self.campaign.id))
        n = max((int(c[1:]) for c in codes if c[1:].isdigit()), default=0) + 1
        return f"{prefix}{n:04d}"

    def add_lead(self, data: dict) -> Lead:
        """Add one lead; refuses duplicates (Conflict) and bad input (Invalid)."""
        unknown = set(data) - set(rules.LEAD_FIELDS) - set(IGNORED_ON_ADD)
        if unknown:
            raise Invalid(f"unknown fields: {sorted(unknown)}")
        if not str(data.get("business") or "").strip():
            raise Invalid("business is required")
        dup = self.find(data)
        if dup:
            raise Conflict(f"duplicate of {dup[0].code} ({dup[0].business}, {dup[0].status})")
        status = data.get("status") or "new"
        if status not in rules.STATUSES:
            raise Invalid(f"status must be one of {list(rules.STATUSES)}")
        lead = Lead(campaign_id=self.campaign.id, code=self._next_code(Lead, "L"), added=self.today())
        for f in TEXT_FIELDS:
            setattr(lead, f, str(data.get(f) or "").strip())
        lead.status = status
        lead.instagram = rules.ig_key(lead.instagram) if lead.instagram else ""
        lead.touches = parse_int(data.get("touches"), "touches")
        lead.first_contact = parse_date(data.get("first_contact"))
        lead.last_contact = parse_date(data.get("last_contact"))
        self.s.add(lead)
        self.s.flush()
        return lead

    def import_leads(self, items: list, dry_run: bool = False) -> list[AddResult]:
        if not isinstance(items, list):
            raise Invalid("expected a JSON array of lead objects")
        out = []
        sp = self.s.begin_nested()
        for it in items:
            if not isinstance(it, dict):
                out.append(AddResult(None, "?", "?", "not a JSON object"))
                continue
            try:
                with self.s.begin_nested():
                    lead = self.add_lead(it)
                out.append(AddResult(lead.code, lead.business, lead.status))
            except (Invalid, Conflict) as e:
                out.append(AddResult(None, str(it.get("business", "?")), str(it.get("status") or "new"), str(e)))
        if dry_run:
            sp.rollback()
        else:
            sp.commit()
        return out

    def update_lead(self, code: str, changes: dict[str, str]) -> Lead:
        lead = self.lead(code)
        for k, v in changes.items():
            if k not in rules.LEAD_FIELDS:
                raise Invalid(f"cannot set {k!r}")
            if k == "status":
                self.set_status(lead, v)
            elif k == "touches":
                lead.touches = parse_int(v, "touches")
            elif k in ("first_contact", "last_contact"):
                setattr(lead, k, parse_date(v))
            elif k == "instagram":
                lead.instagram = rules.ig_key(v) if v else ""
            elif k == "business" and not str(v).strip():
                raise Invalid("business is required")
            else:
                setattr(lead, k, str(v))
        self.s.flush()
        return lead

    def set_status(self, lead: Lead, status: str) -> None:
        """Change a lead's status. Marking it closed skips every message still waiting for it."""
        if status not in rules.STATUSES:
            raise Invalid(f"status must be one of {list(rules.STATUSES)}")
        lead.status = status
        if status in rules.CLOSED:
            for d in self.open_drafts(lead):
                d.status, d.approved_at, d.approved_hash = "skipped", None, ""
                d.note = f"店铺标记为「{CLOSED_LABEL[status]}」"

    def set_notes(self, lead: Lead, notes: str) -> None:
        lead.notes = " ".join(str(notes).split())

    # ---- log, today, follow-ups --------------------------------------------------------------

    def log_entries(self, lead: Lead | None = None, kind: str | None = None, limit: int | None = None):
        q = select(LogEntry).where(LogEntry.campaign_id == self.campaign.id)
        if lead is not None:
            q = q.where(LogEntry.lead_id == lead.id)
        if kind:
            q = q.where(LogEntry.kind == kind)
        q = q.order_by(LogEntry.at.desc(), LogEntry.id.desc()) if limit else q.order_by(LogEntry.at, LogEntry.id)
        return list(self.s.scalars(q.limit(limit) if limit else q))

    def log(self, code: str, channel: str, kind: str, text: str, draft: Draft | None = None) -> LogEntry:
        """Record a message sent (first/followup1/followup2) or a reply received."""
        lead = self.lead(code)
        if channel not in rules.CHANNELS:
            raise Invalid(f"channel must be one of {list(rules.CHANNELS)}")
        if kind not in rules.LOG_KINDS:
            raise Invalid(f"kind must be one of {list(rules.LOG_KINDS)}")
        entry = LogEntry(campaign_id=self.campaign.id, lead_id=lead.id, draft_id=draft.id if draft else None,
                         at=self.clock.now(), channel=channel, kind=kind, text=text)
        self.s.add(entry)
        if kind == "reply":
            if lead.status in ("contacted", "approved", "drafted"):
                lead.status = "replied"
        else:
            lead.first_contact = lead.first_contact or self.today()
            lead.last_contact = self.today()
            lead.touches = (lead.touches or 0) + 1
            lead.channel = channel
            if lead.status in ("new", "qualified", "drafted", "approved"):
                lead.status = "contacted"
        self.s.flush()
        return entry

    def today_summary(self) -> dict:
        start = dt.datetime.combine(self.today(), dt.time())
        rows = self.s.execute(
            select(LogEntry.channel, func.count())
            .where(LogEntry.campaign_id == self.campaign.id, LogEntry.kind != "reply",
                   LogEntry.at >= start, LogEntry.at < start + dt.timedelta(days=1))
            .group_by(LogEntry.channel)
        ).all()
        counts = {ch: n for ch, n in rows}
        total = sum(counts.values())
        cap = docs.caps(self.dir)
        left = {k: v - (total if k == "total" else counts.get(k, 0)) for k, v in cap.items()}
        return {"date": self.today().isoformat(), "sent": counts, "total": total, "caps": cap, "left": left}

    def due(self, days: int | None = None) -> list[tuple[Lead, str]]:
        out = []
        for lead in self.leads(["contacted"]):
            kind = rules.next_followup(lead.status, lead.last_contact, lead.touches, self.today(), days)
            if kind:
                out.append((lead, kind))
        return out

    def searches(self) -> list[Search]:
        return list(self.s.scalars(select(Search).where(Search.campaign_id == self.campaign.id).order_by(Search.id)))

    def add_search(self, platform: str, query: str, listings: str, added: str, notes: str = "") -> Search:
        if not platform.strip() or not query.strip():
            raise Invalid("platform and query are required")
        row = Search(campaign_id=self.campaign.id, date=self.today(), platform=platform.strip(),
                     query=query.strip(), listings=str(listings), added=str(added), notes=notes)
        self.s.add(row)
        self.s.flush()
        return row

    # ---- drafts ------------------------------------------------------------------------------

    def drafts(self, statuses: list[str] | None = None) -> list[Draft]:
        q = select(Draft).where(Draft.campaign_id == self.campaign.id)
        if statuses:
            q = q.where(Draft.status.in_(statuses))
        return list(self.s.scalars(q.order_by(Draft.id)))

    def draft(self, code: str) -> Draft:
        row = self.s.scalar(select(Draft).where(Draft.campaign_id == self.campaign.id, Draft.code == code))
        if not row:
            raise NotFound(f"没有这条草稿：{code}")
        return row

    def open_drafts(self, lead: Lead, exclude: Draft | None = None) -> list[Draft]:
        return [d for d in lead.drafts if d.status in rules.OPEN_DRAFT and d is not exclude]

    @staticmethod
    def hash_of(d: Draft) -> str:
        return rules.draft_hash(d.channel, d.recipient, d.subject, d.text)

    @staticmethod
    def blockers_of(d: Draft) -> list[str]:
        return rules.draft_blockers(d.channel, d.recipient, d.subject, d.text)

    def state_of(self, d: Draft) -> str:
        return rules.approval_state(d.status, d.approved_at, d.approved_hash, self.hash_of(d),
                                    self.blockers_of(d), self.today())

    def add_drafts(self, items: list) -> list[AddResult]:
        """Add drafts as pending. Only the user, in the workbench, can approve them."""
        if not isinstance(items, list):
            raise Invalid("expected a JSON array of draft objects")
        allowed = {"lead_id", "channel", "kind", "recipient", "subject", "text", "note"}
        out = []
        for it in items:
            if not isinstance(it, dict):
                out.append(AddResult(None, "?", "?", "not a JSON object"))
                continue
            code = str(it.get("lead_id") or "?")
            kind = it.get("kind") or "first"
            lead = self.s.scalar(select(Lead).where(Lead.campaign_id == self.campaign.id, Lead.code == code))
            err = None
            if set(it) - allowed:
                err = f"unknown fields: {sorted(set(it) - allowed)}"
            elif not lead:
                err = "no such lead"
            elif it.get("channel") not in rules.CHANNELS:
                err = f"channel must be one of {list(rules.CHANNELS)}"
            elif kind not in rules.KINDS:
                err = f"kind must be one of {list(rules.KINDS)}"
            elif lead.status in rules.CLOSED:
                err = f"lead is {lead.status}"
            elif self.open_drafts(lead):
                err = f"already has an open draft {self.open_drafts(lead)[0].code}"
            if err:
                out.append(AddResult(None, lead.business if lead else code, "-", err))
                continue
            d = Draft(campaign_id=self.campaign.id, code=self._next_code(Draft, "D"), lead=lead,
                      channel=it["channel"], kind=kind, recipient=str(it.get("recipient") or "").strip(),
                      subject=rules.normalize_subject(str(it.get("subject") or "")),
                      text=rules.normalize_text(str(it.get("text") or "")).strip(), status="pending",
                      created_at=self.clock.now(), note=str(it.get("note") or ""))
            self.s.add(d)
            self.s.flush()
            if lead.status in ("new", "qualified"):
                lead.status = "drafted"
            out.append(AddResult(d.code, lead.business, "pending", warnings=self.blockers_of(d)))
        self.s.flush()
        return out

    def _unapprove(self, d: Draft) -> None:
        if d.status == "approved":
            d.status, d.approved_at, d.approved_hash = "pending", None, ""

    def edit_draft(self, code: str, text: str | None = None, subject: str | None = None) -> Draft:
        """Change the text; an approved draft goes back to pending, because approval covers exact text."""
        d = self.draft(code)
        if d.status == "sent":
            raise Invalid("已发送的消息不能再改")
        new_text = rules.normalize_text(d.text if text is None else text)
        new_subject = rules.normalize_subject(d.subject if subject is None else subject)
        if (new_text, new_subject) != (d.text, d.subject):
            d.text, d.subject = new_text, new_subject
            self._unapprove(d)
        self.s.flush()
        return d

    def _check_base(self, d: Draft, base_hash: str) -> None:
        # The page sends the fingerprint of the draft it showed; refuse if it changed since.
        if base_hash != self.hash_of(d):
            raise Conflict("这条草稿在你打开页面之后被改过了，已刷新，请再看一遍")

    def save_draft(self, code: str, base_hash: str, text: str | None, subject: str | None) -> Draft:
        self._check_base(self.draft(code), base_hash)
        return self.edit_draft(code, text, subject)

    def approve_draft(self, code: str, base_hash: str, text: str | None = None,
                      subject: str | None = None) -> Draft:
        """Workbench only. Records the moment and the fingerprint of exactly what was approved."""
        d = self.draft(code)
        self._check_base(d, base_hash)
        if text is not None or subject is not None:
            self.edit_draft(code, text, subject)
        if d.status not in rules.OPEN_DRAFT:
            raise Invalid(f"这条的状态是 {d.status}，不能批准")
        if d.lead.status in rules.CLOSED:
            raise Invalid(f"这家店的状态是「{rules.STATUS_LABELS[d.lead.status]}」，不能再联系")
        blockers = self.blockers_of(d)
        if blockers:
            raise Invalid("；".join(blockers))
        d.status, d.approved_at, d.approved_hash = "approved", self.clock.now(), self.hash_of(d)
        self.s.flush()
        return d

    def unapprove_draft(self, code: str) -> Draft:
        d = self.draft(code)
        self._unapprove(d)
        self.s.flush()
        return d

    def skip_draft(self, code: str, reason: str = "") -> Draft:
        d = self.draft(code)
        if d.status not in rules.OPEN_DRAFT:
            raise Invalid(f"这条的状态是 {d.status}，不能跳过")
        d.status, d.approved_at, d.approved_hash = "skipped", None, ""
        if reason.strip():
            d.note = reason.strip()
        lead = d.lead
        if lead.status in ("drafted", "approved") and not self.open_drafts(lead):
            lead.status = "qualified"
        self.s.flush()
        return d

    def restore_draft(self, code: str) -> Draft:
        d = self.draft(code)
        if d.status != "skipped":
            raise Invalid("只有跳过的草稿可以恢复")
        lead = d.lead
        if lead.status in rules.CLOSED:
            raise Invalid(f"这家店的状态是「{rules.STATUS_LABELS[lead.status]}」，不能再联系")
        if self.open_drafts(lead, exclude=d):
            raise Invalid("这家店已经有一条待批准的草稿")
        d.status = "pending"
        if lead.status in ("new", "qualified", "skipped"):
            lead.status = "drafted"
        self.s.flush()
        return d

    def ready(self) -> dict:
        """Drafts approved in the workbench today and unchanged since: the only ones that may be sent."""
        ready, not_ready = [], []
        for d in self.drafts(["approved"]):
            state = self.state_of(d)
            if state == "ok" and d.lead.status in rules.CLOSED:
                state = f"lead is {d.lead.status}"
            if state != "ok":
                not_ready.append({"id": d.code, "lead_id": d.lead.code, "reason": state})
                continue
            ready.append({"id": d.code, "lead_id": d.lead.code, "business": d.lead.business,
                          "channel": d.channel, "kind": d.kind, "recipient": d.recipient,
                          "subject": d.subject, "text": d.text, "approved_at": d.approved_at.isoformat()})
        return {"ready": ready, "not_ready": not_ready}

    def mark_sent(self, code: str) -> Draft:
        """After the message went out: log its exact text and mark the draft sent."""
        d = self.draft(code)
        if not any(r["id"] == code for r in self.ready()["ready"]):
            raise Invalid(f"{code} is not ready to send ({self.state_of(d)}); nothing logged")
        text = f"Subject: {d.subject}\n\n{d.text}" if d.channel == "email" else d.text
        self.log(d.lead.code, d.channel, d.kind, text, draft=d)
        d.status, d.sent_at = "sent", self.clock.now()
        self.s.flush()
        return d
