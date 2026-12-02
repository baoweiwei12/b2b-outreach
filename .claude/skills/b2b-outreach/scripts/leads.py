#!/usr/bin/env python3
"""Lead tracker for b2b-outreach campaigns. Python stdlib only.

Each campaign folder holds leads.csv (one row per business),
outreach_log.csv (one row per message sent or received) and
searches.csv (one row per sourcing search already run).

Usage:
  leads.py init   <campaign_dir>                        # scaffold campaign.md, playbook.md, csvs, drafts/ (never overwrites)
  leads.py check  <campaign_dir>                        # list sections still marked 待补充 and what they block
  leads.py find   <campaign_dir> '<json: any of website/instagram/facebook/linkedin/youtube/email/phone/business+city>'
  leads.py add    <campaign_dir> '<json lead>'          # refuses duplicates, prints the new id
  leads.py import <campaign_dir> <file.json> [--dry-run]  # add a JSON array of leads; prints id or duplicate per row
  leads.py update <campaign_dir> <id> key=value [key=value ...]
  leads.py show   <campaign_dir> <id>
  leads.py list   <campaign_dir> [status ...]
  leads.py log    <campaign_dir> <id> <channel> <kind> <text>   # kind: first|followup1|followup2|reply
  leads.py today  <campaign_dir>                        # messages sent today, per channel
  leads.py due    <campaign_dir> [days]                 # contacted leads with no touch for N days (default 4)
  leads.py searched <campaign_dir>                      # list searches already run (so runs don't repeat them)
  leads.py searched <campaign_dir> <platform> <query> <listings> <added> [notes]   # record one search
"""
import csv
import datetime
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


def today():
    return datetime.date.today().isoformat()


def paths(campaign):
    return os.path.join(campaign, "leads.csv"), os.path.join(campaign, "outreach_log.csv")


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
    os.makedirs(os.path.join(campaign, "drafts"), exist_ok=True)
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
    for p, f in ((lp, FIELDS), (gp, LOG_FIELDS), (sp, SEARCH_FIELDS)):
        if os.path.exists(p):
            print(f"kept    {p}")
        else:
            write(p, f, [])
            print(f"created {p}")
    print(f"ready   {os.path.join(campaign, 'drafts')}/")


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


def cmd_check(campaign):
    missing = False
    for doc in ("campaign.md", "playbook.md"):
        path = os.path.join(campaign, doc)
        if not os.path.exists(path):
            print(f"{doc}: missing - run: leads.py init {campaign}")
            missing = True
            continue
        if doc == "playbook.md":
            with open(path, encoding="utf-8") as f:
                status = next((l.strip() for l in f if l.startswith("状态：")), "状态：(no status line)")
            print(f"playbook.md {status}")
        seen = {}
        for h2, h3, line in todo_sections(path):
            key = h2 + (f" / {h3}" if h3 else "")
            seen.setdefault(key, (BLOCKS.get(doc, {}).get(h2, "drafting"), []))[1].append(line)
        for key, (blocks, lines) in seen.items():
            missing = True
            print(f"{doc} > {key}  [needed for: {blocks}]")
            for l in lines[:3]:
                print(f"    {l}")
    for p in paths(campaign):
        if not os.path.exists(p):
            print(f"{os.path.basename(p)}: missing - run: leads.py init {campaign}")
            missing = True
    if not missing:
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


def cmd_today(campaign):
    counts = {}
    for g in read(paths(campaign)[1], LOG_FIELDS):
        if g["at"].startswith(today()) and g["kind"] != "reply":
            counts[g["channel"]] = counts.get(g["channel"], 0) + 1
    print(json.dumps({"date": today(), "sent": counts, "total": sum(counts.values())}))


def cmd_due(campaign, days):
    cutoff = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    for r in read(paths(campaign)[0], FIELDS):
        if r["status"] == "contacted" and r["last_contact"] and r["last_contact"] <= cutoff \
                and int(r["touches"] or 0) < 3:
            print(f"{r['id']}\t{r['business']}\tlast {r['last_contact']}\ttouches {r['touches']}\tvia {r['channel']}")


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
        cmd_due(campaign, int(rest[0]) if rest else 4)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
