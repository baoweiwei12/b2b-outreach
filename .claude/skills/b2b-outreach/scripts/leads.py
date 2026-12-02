#!/usr/bin/env python3
"""Lead tracker for b2b-outreach campaigns. Python stdlib only.

Each campaign folder holds leads.csv (one row per business),
outreach_log.csv (one row per message sent or received),
searches.csv (one row per sourcing search already run) and
drafts.csv (one row per drafted message and its approval).

Usage:
  leads.py init   <campaign_dir>                        # scaffold campaign.md, playbook.md and the csvs (never overwrites)
  leads.py check  <campaign_dir>                        # list sections still marked 待补充 and what they block
  leads.py find   <campaign_dir> '<json: any of website/instagram/facebook/linkedin/youtube/email/phone/business+city>'
  leads.py add    <campaign_dir> '<json lead>'          # refuses duplicates, prints the new id
  leads.py import <campaign_dir> <file.json> [--dry-run]  # add a JSON array of leads; prints id or duplicate per row
  leads.py update <campaign_dir> <id> key=value [key=value ...]
  leads.py show   <campaign_dir> <id>
  leads.py list   <campaign_dir> [status ...]
  leads.py log    <campaign_dir> <id> <channel> <kind> <text>   # kind: first|followup1|followup2|reply
  leads.py today  <campaign_dir>                        # messages sent today, daily caps and what is left, per channel
  leads.py due    <campaign_dir> [days]                 # contacted leads due a follow-up (default: 4 days after
                                                        # the first touch, 7 after the second; days overrides both)
  leads.py searched <campaign_dir>                      # list searches already run (so runs don't repeat them)
  leads.py searched <campaign_dir> <platform> <query> <listings> <added> [notes]   # record one search
  leads.py add-drafts <campaign_dir> <file.json>        # add a JSON array of drafts as pending:
                                                        # {lead_id, channel, kind, recipient, subject, text, note}
  leads.py edit-draft <campaign_dir> <draft_id> <file.json>   # {text, subject}; an approved draft goes back to pending
  leads.py drafts <campaign_dir> [status ...]           # list drafts (pending|approved|skipped|sent)
  leads.py ready  <campaign_dir>                        # drafts approved in the workbench today and unchanged since:
                                                        # the only messages that may be sent
  leads.py sent   <campaign_dir> <draft_id>             # after sending one: log its exact text, mark it sent

Approving a draft happens only in the workbench (workbench.py), where the user clicks 批准.
This script has no approve command on purpose.
"""
import csv
import datetime
import hashlib
import json
import os
import re
import sys
from urllib.parse import urlparse

TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates")
TODO = "待补充"
# Which step of a run each section is needed for. Sections not listed are needed for drafting.
BLOCKS = {
    "campaign.md": {
        "产品": "sourcing", "目标地区": "sourcing", "搜索词": "sourcing", "合格客户": "qualifying",
        "卖点和价格": "replies only (first messages can go out without it)",
        "发件人": "email (sender name, company and postal address are required)",
    },
    "playbook.md": {
        "产品介绍（对方回复以后才用）": "replies only", "常见问题和回答": "replies only",
        "邮件模板": "email", "LinkedIn 加好友附言（200 字符以内，免费账号）": "LinkedIn",
    },
}

FIELDS = [
    "id", "business", "category", "city", "region", "country",
    "website", "email", "phone", "instagram", "facebook", "linkedin", "youtube",
    "contact_name", "source", "product_fit", "hook", "status", "channel",
    "first_contact", "last_contact", "touches", "notes", "added",
]
LOG_FIELDS = ["at", "lead_id", "channel", "kind", "text"]
SEARCH_FIELDS = ["date", "platform", "query", "listings", "added", "notes"]
STATUSES = [
    "new", "qualified", "skipped", "drafted", "approved", "contacted",
    "replied", "interested", "not_interested", "do_not_contact", "won",
]
# Hosts many unrelated businesses share; the path, not the host, identifies the business.
SHARED_HOSTS = (
    "vagaro.com", "booksy.com", "square.site", "squareup.com", "linktr.ee", "glossgenius.com",
    "fresha.com", "schedulicity.com", "styleseat.com", "mindbodyonline.com", "business.site",
    "wixsite.com", "yelp.com", "google.com", "facebook.com", "instagram.com", "beacons.ai",
)

DRAFT_FIELDS = [
    "id", "lead_id", "channel", "kind", "recipient", "subject", "text", "status",
    "created", "approved_at", "approved_hash", "sent_at", "note",
]
DRAFT_STATUSES = ["pending", "approved", "skipped", "sent"]
CHANNELS = ["instagram", "email", "facebook", "linkedin"]
KINDS = ["first", "followup1", "followup2"]
LINKEDIN_NOTE_MAX = 200
PLACEHOLDER = re.compile(r"\{[^{}\n]+\}")
# Lead statuses that must never get another message.
CLOSED = ("not_interested", "do_not_contact")
# Days to wait after the n-th touch before the next follow-up (campaign default: 4, then 7).
FOLLOWUP_WAIT = {1: 4, 2: 7}
# Words in the 每日上限 table of campaign.md, mapped to log channels.
CAP_WORDS = (("instagram", "instagram"), ("邮件", "email"), ("email", "email"), ("gmail", "email"),
             ("facebook", "facebook"), ("linkedin", "linkedin"), ("合计", "total"), ("total", "total"))


class DraftError(Exception):
    """A draft action the current state does not allow; the message is shown to the user."""


def today():
    return datetime.date.today().isoformat()


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def paths(campaign):
    return os.path.join(campaign, "leads.csv"), os.path.join(campaign, "outreach_log.csv")


def drafts_path(campaign):
    return os.path.join(campaign, "drafts.csv")


def read(path, fields):
    if not os.path.exists(path):
        sys.exit(f"missing {path} - run: leads.py init <campaign_dir>")
    with open(path, newline="", encoding="utf-8") as f:
        return [{k: r.get(k, "") or "" for k in fields} for r in csv.DictReader(f)]


def write(path, fields, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def _url(u):
    u = (u or "").strip().lower()
    if not u:
        return None
    return urlparse(u if "://" in u else "http://" + u)


def web_key(u):
    p = _url(u)
    if not p:
        return ""
    host = p.netloc[4:] if p.netloc.startswith("www.") else p.netloc
    if any(host == s or host.endswith("." + s) for s in SHARED_HOSTS):
        return host + p.path.rstrip("/")
    return host


def ig_key(v):
    v = (v or "").strip().lower().lstrip("@")
    if "instagram.com" in v:
        v = _url(v).path.strip("/").split("/")[0]
    return v.strip("/")


def social_key(v):
    p = _url(v)
    if not p:
        return ""
    host = p.netloc
    for prefix in ("www.", "m.", "web."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    q = f"?{p.query}" if "profile.php" in p.path else ""
    return host + p.path.rstrip("/") + q


def slug(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def keys(row):
    k = set()
    if row.get("website"):
        k.add("web:" + web_key(row["website"]))
    if row.get("instagram"):
        k.add("ig:" + ig_key(row["instagram"]))
    for f in ("facebook", "linkedin", "youtube"):
        if row.get(f):
            k.add(f + ":" + social_key(row[f]))
    if row.get("email"):
        k.add("email:" + row["email"].strip().lower())
    digits = re.sub(r"\D", "", row.get("phone") or "")
    if len(digits) >= 10:
        k.add("phone:" + digits[-10:])
    if slug(row.get("business")) and slug(row.get("city")):
        k.add("name:" + slug(row["business"]) + "@" + slug(row["city"]))
    return {x for x in k if not x.endswith(":")}


def matches(rows, probe):
    pk = keys(probe)
    return [r for r in rows if keys(r) & pk]


def cmd_init(campaign):
    lp, gp = paths(campaign)
    os.makedirs(campaign, exist_ok=True)
    name = os.path.basename(os.path.normpath(campaign))
    for doc in ("campaign.md", "playbook.md"):
        dst = os.path.join(campaign, doc)
        if os.path.exists(dst):
            print(f"kept    {dst}")
            continue
        with open(os.path.join(TEMPLATES, doc), encoding="utf-8") as f:
            text = f.read().replace("{name}", name)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"created {dst}")
    sp = os.path.join(campaign, "searches.csv")
    for p, f in ((lp, FIELDS), (gp, LOG_FIELDS), (sp, SEARCH_FIELDS), (drafts_path(campaign), DRAFT_FIELDS)):
        if os.path.exists(p):
            print(f"kept    {p}")
        else:
            write(p, f, [])
            print(f"created {p}")


def todo_sections(path):
    """Return [(h2, h3, line)] for every line containing TODO, with the headings it sits under."""
    h2 = h3 = ""
    hits = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                h2, h3 = line[3:].strip(), ""
            elif line.startswith("### "):
                h3 = line[4:].strip()
            elif TODO in line and not line.startswith((">", "状态：")):
                hits.append((h2, h3, line.strip()))
    return hits


def playbook_status(campaign):
    path = os.path.join(campaign, "playbook.md")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return next((l.strip() for l in f if l.startswith("状态：")), "状态：(no status line)")


def check_items(campaign):
    """Sections still marked TODO and missing files: [{doc, section, blocks, lines}]."""
    items = []
    for doc in ("campaign.md", "playbook.md"):
        path = os.path.join(campaign, doc)
        if not os.path.exists(path):
            items.append({"doc": doc, "section": "", "blocks": "everything", "lines": ["missing"]})
            continue
        seen = {}
        for h2, h3, line in todo_sections(path):
            key = h2 + (f" / {h3}" if h3 else "")
            if key not in seen:
                seen[key] = {"doc": doc, "section": key, "blocks": BLOCKS.get(doc, {}).get(h2, "drafting"),
                             "lines": []}
                items.append(seen[key])
            seen[key]["lines"].append(line)
    for p in (*paths(campaign), drafts_path(campaign)):
        if not os.path.exists(p):
            items.append({"doc": os.path.basename(p), "section": "", "blocks": "everything", "lines": ["missing"]})
    return items


def cmd_check(campaign):
    if os.path.exists(os.path.join(campaign, "playbook.md")):
        print(f"playbook.md {playbook_status(campaign)}")
    items = check_items(campaign)
    for it in items:
        if it["lines"] == ["missing"]:
            print(f"{it['doc']}: missing - run: leads.py init {campaign}")
            continue
        print(f"{it['doc']} > {it['section']}  [needed for: {it['blocks']}]")
        for l in it["lines"][:3]:
            print(f"    {l}")
    if not items:
        print("complete: nothing marked " + TODO)


def cmd_find(campaign, probe_json):
    rows = read(paths(campaign)[0], FIELDS)
    hits = matches(rows, json.loads(probe_json))
    if not hits:
        print("none")
    for r in hits:
        print(f"{r['id']}\t{r['status']}\t{r['business']}\t{r['city']}")


def add_row(rows, lead):
    """Append lead to rows unless it duplicates one; return (id, None) or (None, reason)."""
    unknown = set(lead) - set(FIELDS)
    if unknown:
        return None, f"unknown fields: {sorted(unknown)}"
    if not (lead.get("business") or "").strip():
        return None, "business is required"
    dup = matches(rows, lead)
    if dup:
        return None, f"duplicate of {dup[0]['id']} ({dup[0]['business']}, {dup[0]['status']})"
    status = lead.get("status") or "new"
    if status not in STATUSES:
        return None, f"status must be one of {STATUSES}"
    n = max([int(r["id"][1:]) for r in rows if r["id"][1:].isdigit()] or [0]) + 1
    row = {k: "" for k in FIELDS}
    row.update({k: str(v) for k, v in lead.items()})
    if row["instagram"]:
        row["instagram"] = ig_key(row["instagram"])
    row.update(id=f"L{n:04d}", added=today(), status=status, touches=row["touches"] or "0")
    rows.append(row)
    return row["id"], None


def cmd_add(campaign, lead_json):
    lp = paths(campaign)[0]
    rows = read(lp, FIELDS)
    new_id, err = add_row(rows, json.loads(lead_json))
    if err:
        sys.exit(err)
    write(lp, FIELDS, rows)
    print(new_id)


def cmd_import(campaign, path, dry_run=False):
    lp = paths(campaign)[0]
    rows = read(lp, FIELDS)
    with open(path, encoding="utf-8") as f:
        leads = json.load(f)
    if not isinstance(leads, list):
        sys.exit("expected a JSON array of lead objects")
    added = 0
    for lead in leads:
        new_id, err = add_row(rows, lead)
        added += bool(new_id)
        print(f"{new_id or '-'}\t{lead.get('status') or 'new'}\t{lead.get('business', '?')}\t{err or 'added'}")
    if dry_run:
        print(f"dry run: {added} of {len(leads)} are new, nothing written")
        return
    write(lp, FIELDS, rows)
    print(f"added {added} of {len(leads)}")


def cmd_update(campaign, lead_id, pairs):
    lp = paths(campaign)[0]
    rows = read(lp, FIELDS)
    row = next((r for r in rows if r["id"] == lead_id), None)
    if not row:
        sys.exit(f"no lead {lead_id}")
    for p in pairs:
        k, _, v = p.partition("=")
        if k not in FIELDS or k in ("id", "added"):
            sys.exit(f"cannot set {k!r}")
        if k == "status" and v not in STATUSES:
            sys.exit(f"status must be one of {STATUSES}")
        row[k] = v
    write(lp, FIELDS, rows)
    print(f"{lead_id} updated")


def cmd_show(campaign, lead_id):
    lp, gp = paths(campaign)
    row = next((r for r in read(lp, FIELDS) if r["id"] == lead_id), None)
    if not row:
        sys.exit(f"no lead {lead_id}")
    for k in FIELDS:
        if row[k]:
            print(f"{k}: {row[k]}")
    for g in read(gp, LOG_FIELDS):
        if g["lead_id"] == lead_id:
            print(f"--- {g['at']} {g['channel']} {g['kind']}\n{g['text']}")


def cmd_list(campaign, statuses):
    for r in read(paths(campaign)[0], FIELDS):
        if statuses and r["status"] not in statuses:
            continue
        reach = ",".join(f for f in ("email", "instagram", "facebook", "linkedin") if r[f])
        print(f"{r['id']}\t{r['status']}\t{r['business']}\t{r['city']}\t{r['product_fit']}\t{reach}")


def cmd_log(campaign, lead_id, channel, kind, text):
    lp, gp = paths(campaign)
    rows = read(lp, FIELDS)
    row = next((r for r in rows if r["id"] == lead_id), None)
    if not row:
        sys.exit(f"no lead {lead_id}")
    log = read(gp, LOG_FIELDS)
    log.append({"at": datetime.datetime.now().isoformat(timespec="seconds"),
                "lead_id": lead_id, "channel": channel, "kind": kind, "text": text})
    write(gp, LOG_FIELDS, log)
    if kind == "reply":
        if row["status"] in ("contacted", "approved", "drafted"):
            row["status"] = "replied"
    else:
        row["first_contact"] = row["first_contact"] or today()
        row["last_contact"] = today()
        row["touches"] = str(int(row["touches"] or 0) + 1)
        row["channel"] = channel
        if row["status"] in ("new", "qualified", "drafted", "approved"):
            row["status"] = "contacted"
    write(lp, FIELDS, rows)
    print(f"logged {kind} to {lead_id} via {channel}")


def caps(campaign):
    """Daily caps from the 每日上限 table in campaign.md: {channel or 'total': n}."""
    path = os.path.join(campaign, "campaign.md")
    out, in_section = {}, False
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                in_section = "上限" in line
            elif in_section and line.startswith("|"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(cells) >= 2 and cells[1].isdigit():
                    label = cells[0].lower()
                    key = next((k for word, k in CAP_WORDS if word in label), None)
                    if key and key not in out:
                        out[key] = int(cells[1])
    return out


def today_summary(campaign):
    counts = {}
    for g in read(paths(campaign)[1], LOG_FIELDS):
        if g["at"].startswith(today()) and g["kind"] != "reply":
            counts[g["channel"]] = counts.get(g["channel"], 0) + 1
    total = sum(counts.values())
    cap = caps(campaign)
    left = {k: v - (total if k == "total" else counts.get(k, 0)) for k, v in cap.items()}
    return {"date": today(), "sent": counts, "total": total, "caps": cap, "left": left}


def cmd_today(campaign):
    print(json.dumps(today_summary(campaign), ensure_ascii=False))


def due_rows(campaign, days=None):
    """[(lead, next_kind)] for contacted leads whose next follow-up is due."""
    out = []
    for r in read(paths(campaign)[0], FIELDS):
        if r["status"] != "contacted" or not r["last_contact"]:
            continue
        touches = int(r["touches"] or 0)
        wait = FOLLOWUP_WAIT.get(touches) if days is None else (days if touches < 3 else None)
        if wait is None:
            continue
        if r["last_contact"] <= (datetime.date.today() - datetime.timedelta(days=wait)).isoformat():
            out.append((r, "followup1" if touches <= 1 else "followup2"))
    return out


def cmd_due(campaign, days):
    for r, kind in due_rows(campaign, days):
        print(f"{r['id']}\t{r['business']}\tlast {r['last_contact']}\ttouches {r['touches']}\t"
              f"via {r['channel']}\tnext {kind}")


# ---- drafts and approval -------------------------------------------------

def read_drafts(campaign):
    p = drafts_path(campaign)
    return read(p, DRAFT_FIELDS) if os.path.exists(p) else []


def draft_hash(d):
    """Fingerprint of what the user approves: channel, recipient, subject and text."""
    s = "\x1f".join((d["channel"], d["recipient"], d["subject"], d["text"]))
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def draft_blockers(d):
    """Reasons this draft cannot be approved or sent (shown to the user in Chinese)."""
    out = []
    text, subject = d["text"], d["subject"]
    if not text.strip():
        out.append("正文是空的")
    if not d["recipient"].strip():
        out.append("没有收件人")
    ph = sorted(set(PLACEHOLDER.findall(subject + "\n" + text)))
    if ph:
        out.append("还有占位符没替换：" + " ".join(ph))
    if TODO in subject or TODO in text:
        out.append("含有「待补充」")
    if d["channel"] == "email" and not subject.strip():
        out.append("邮件没有主题")
    if d["channel"] == "linkedin" and len(text) > LINKEDIN_NOTE_MAX:
        out.append(f"LinkedIn 附言 {len(text)} 字符，超过 {LINKEDIN_NOTE_MAX}")
    return out


def approval_state(d):
    """'ok' when an approved draft may be sent now; otherwise why not (or the plain status)."""
    if d["status"] != "approved":
        return d["status"]
    if not d["approved_at"].startswith(today()):
        return "expired"
    if d["approved_hash"] != draft_hash(d):
        return "changed"
    if draft_blockers(d):
        return "blocked"
    return "ok"


def find_draft(drafts, draft_id):
    d = next((x for x in drafts if x["id"] == draft_id), None)
    if not d:
        raise DraftError(f"没有这条草稿：{draft_id}")
    return d


def open_drafts(drafts, lead_id, exclude=None):
    return [x for x in drafts if x["lead_id"] == lead_id and x["status"] in ("pending", "approved")
            and x is not exclude]


def edit_draft(d, text, subject):
    """Change the text; an approved draft goes back to pending, because approval covers exact text."""
    if d["status"] == "sent":
        raise DraftError("已发送的消息不能再改")
    text = text.replace("\r\n", "\n")
    subject = " ".join(subject.split())
    if (text, subject) != (d["text"], d["subject"]):
        d["text"], d["subject"] = text, subject
        unapprove_draft(d)


def approve_draft(d, lead=None):
    if d["status"] not in ("pending", "approved"):
        raise DraftError(f"这条的状态是 {d['status']}，不能批准")
    if lead and lead["status"] in CLOSED:
        raise DraftError(f"这家店的状态是 {lead['status']}，不能再联系")
    blockers = draft_blockers(d)
    if blockers:
        raise DraftError("；".join(blockers))
    d.update(status="approved", approved_at=now(), approved_hash=draft_hash(d))


def unapprove_draft(d):
    if d["status"] == "approved":
        d.update(status="pending", approved_at="", approved_hash="")


def skip_draft(d, drafts, lead, reason=""):
    if d["status"] not in ("pending", "approved"):
        raise DraftError(f"这条的状态是 {d['status']}，不能跳过")
    d.update(status="skipped", approved_at="", approved_hash="")
    if reason.strip():
        d["note"] = reason.strip()
    if lead and lead["status"] in ("drafted", "approved") and not open_drafts(drafts, lead["id"]):
        lead["status"] = "qualified"


def restore_draft(d, drafts, lead):
    if d["status"] != "skipped":
        raise DraftError("只有跳过的草稿可以恢复")
    if lead and lead["status"] in CLOSED:
        raise DraftError(f"这家店的状态是 {lead['status']}，不能再联系")
    if open_drafts(drafts, d["lead_id"]):
        raise DraftError("这家店已经有一条待批准的草稿")
    d["status"] = "pending"
    if lead and lead["status"] in ("new", "qualified", "skipped"):
        lead["status"] = "drafted"


def cmd_add_drafts(campaign, path):
    lp = paths(campaign)[0]
    leads = read(lp, FIELDS)
    drafts = read_drafts(campaign)
    with open(path, encoding="utf-8") as f:
        items = json.load(f)
    if not isinstance(items, list):
        sys.exit("expected a JSON array of draft objects")
    allowed = {"lead_id", "channel", "kind", "recipient", "subject", "text", "note"}
    added = 0
    for it in items:
        lead = next((r for r in leads if r["id"] == it.get("lead_id")), None)
        kind = it.get("kind") or "first"
        err = None
        if set(it) - allowed:
            err = f"unknown fields: {sorted(set(it) - allowed)}"
        elif not lead:
            err = "no such lead"
        elif it.get("channel") not in CHANNELS:
            err = f"channel must be one of {CHANNELS}"
        elif kind not in KINDS:
            err = f"kind must be one of {KINDS}"
        elif lead["status"] in CLOSED:
            err = f"lead is {lead['status']}"
        elif open_drafts(drafts, lead["id"]):
            err = f"already has an open draft {open_drafts(drafts, lead['id'])[0]['id']}"
        if err:
            print(f"-\t{it.get('lead_id', '?')}\t{err}")
            continue
        n = max([int(x["id"][1:]) for x in drafts if x["id"][1:].isdigit()] or [0]) + 1
        d = {k: "" for k in DRAFT_FIELDS}
        d.update(id=f"D{n:04d}", lead_id=lead["id"], channel=it["channel"], kind=kind,
                 recipient=str(it.get("recipient") or "").strip(), subject=" ".join(str(it.get("subject") or "").split()),
                 text=str(it.get("text") or "").replace("\r\n", "\n").strip(), status="pending",
                 created=now(), note=str(it.get("note") or ""))
        drafts.append(d)
        if lead["status"] in ("new", "qualified"):
            lead["status"] = "drafted"
        added += 1
        warn = draft_blockers(d)
        print(f"{d['id']}\t{lead['id']}\t{d['channel']}\t{lead['business']}"
              + (f"\tcannot be approved yet: {'; '.join(warn)}" if warn else ""))
    write(drafts_path(campaign), DRAFT_FIELDS, drafts)
    write(lp, FIELDS, leads)
    print(f"added {added} of {len(items)} as pending; the user approves them in the workbench")


def cmd_edit_draft(campaign, draft_id, path):
    """Rewrite a draft's text/subject at the user's request; an approved draft drops back to pending."""
    drafts = read_drafts(campaign)
    with open(path, encoding="utf-8") as f:
        change = json.load(f)
    if not isinstance(change, dict) or set(change) - {"text", "subject"}:
        sys.exit('expected a JSON object with "text" and/or "subject"')
    try:
        d = find_draft(drafts, draft_id)
        was = d["status"]
        edit_draft(d, str(change.get("text", d["text"])), str(change.get("subject", d["subject"])))
    except DraftError as e:
        sys.exit(str(e))
    write(drafts_path(campaign), DRAFT_FIELDS, drafts)
    warn = draft_blockers(d)
    print(f"{draft_id} updated ({was} -> {d['status']})" + (f"; cannot be approved yet: {'; '.join(warn)}" if warn else ""))


def cmd_drafts(campaign, statuses):
    leads = {r["id"]: r for r in read(paths(campaign)[0], FIELDS)}
    for d in read_drafts(campaign):
        if statuses and d["status"] not in statuses:
            continue
        state = approval_state(d)
        biz = leads.get(d["lead_id"], {}).get("business", "?")
        first = " ".join(d["text"].split())[:60]
        print(f"{d['id']}\t{state}\t{d['lead_id']}\t{biz}\t{d['channel']}\t{d['kind']}\t{d['recipient']}\t{first}")


def ready_drafts(campaign):
    leads = {r["id"]: r for r in read(paths(campaign)[0], FIELDS)}
    ready, not_ready = [], []
    for d in read_drafts(campaign):
        if d["status"] != "approved":
            continue
        state = approval_state(d)
        lead = leads.get(d["lead_id"], {})
        if state == "ok" and lead.get("status") in CLOSED:
            state = f"lead is {lead['status']}"
        if state != "ok":
            not_ready.append({"id": d["id"], "lead_id": d["lead_id"], "reason": state})
            continue
        ready.append({"id": d["id"], "lead_id": d["lead_id"], "business": lead.get("business", ""),
                      "channel": d["channel"], "kind": d["kind"], "recipient": d["recipient"],
                      "subject": d["subject"], "text": d["text"], "approved_at": d["approved_at"]})
    return {"ready": ready, "not_ready": not_ready}


def cmd_ready(campaign):
    print(json.dumps(ready_drafts(campaign), ensure_ascii=False, indent=1))


def cmd_sent(campaign, draft_id):
    drafts = read_drafts(campaign)
    try:
        d = find_draft(drafts, draft_id)
    except DraftError as e:
        sys.exit(str(e))
    hit = next((x for x in ready_drafts(campaign)["ready"] if x["id"] == draft_id), None)
    if not hit:
        sys.exit(f"{draft_id} is not ready to send ({approval_state(d)}); nothing logged")
    text = f"Subject: {d['subject']}\n\n{d['text']}" if d["channel"] == "email" else d["text"]
    cmd_log(campaign, d["lead_id"], d["channel"], d["kind"], text)
    d.update(status="sent", sent_at=now())
    write(drafts_path(campaign), DRAFT_FIELDS, drafts)
    print(f"{draft_id} marked sent")


def cmd_searched(campaign, rest):
    sp = os.path.join(campaign, "searches.csv")
    rows = read(sp, SEARCH_FIELDS) if os.path.exists(sp) else []
    if not rest:
        if not rows:
            print("no searches recorded")
        for r in rows:
            print(f"{r['date']}\t{r['platform']}\t{r['query']}\tlistings {r['listings']}\tadded {r['added']}\t{r['notes']}")
        return
    if len(rest) < 4:
        sys.exit(__doc__)
    rows.append(dict(zip(SEARCH_FIELDS, [today(), *rest[:4], " ".join(rest[4:])])))
    write(sp, SEARCH_FIELDS, rows)
    print(f"recorded search: {rest[0]} {rest[1]!r}")


def main(a):
    if len(a) < 2:
        sys.exit(__doc__)
    cmd, campaign, rest = a[0], a[1], a[2:]
    if cmd == "init":
        cmd_init(campaign)
    elif cmd == "check":
        cmd_check(campaign)
    elif cmd == "find" and len(rest) == 1:
        cmd_find(campaign, rest[0])
    elif cmd == "add" and len(rest) == 1:
        cmd_add(campaign, rest[0])
    elif cmd == "import" and len(rest) in (1, 2) and rest[1:] in ([], ["--dry-run"]):
        cmd_import(campaign, rest[0], dry_run=bool(rest[1:]))
    elif cmd == "searched":
        cmd_searched(campaign, rest)
    elif cmd == "update" and len(rest) >= 2:
        cmd_update(campaign, rest[0], rest[1:])
    elif cmd == "show" and len(rest) == 1:
        cmd_show(campaign, rest[0])
    elif cmd == "list":
        cmd_list(campaign, rest)
    elif cmd == "log" and len(rest) == 4:
        cmd_log(campaign, *rest)
    elif cmd == "today":
        cmd_today(campaign)
    elif cmd == "due":
        cmd_due(campaign, int(rest[0]) if rest else None)
    elif cmd == "add-drafts" and len(rest) == 1:
        cmd_add_drafts(campaign, rest[0])
    elif cmd == "edit-draft" and len(rest) == 2:
        cmd_edit_draft(campaign, *rest)
    elif cmd == "drafts":
        cmd_drafts(campaign, rest)
    elif cmd == "ready" and not rest:
        cmd_ready(campaign)
    elif cmd == "sent" and len(rest) == 1:
        cmd_sent(campaign, rest[0])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
