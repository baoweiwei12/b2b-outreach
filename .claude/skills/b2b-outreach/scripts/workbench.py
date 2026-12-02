#!/usr/bin/env python3
"""Local workbench for b2b-outreach: a web page on this computer for approving drafts,
watching today's numbers, browsing leads and editing the campaign docs.

Python stdlib only. It reads and writes the same campaign files as leads.py, listens on
127.0.0.1 only, and nothing leaves this computer.

  python3 workbench.py [--campaigns DIR] [--port 8765] [--open]
"""
import argparse
import json
import os
import re
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import leads as L  # noqa: E402

PAGE = os.path.join(HERE, "workbench.html")
DOCS = ("campaign.md", "playbook.md")
MAX_BODY = 1 << 20


class HttpError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def default_campaigns_dir():
    here = os.path.join(os.getcwd(), "campaigns")
    if os.path.isdir(here):
        return here
    return os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "campaigns"))


def campaign_names(root):
    if not os.path.isdir(root):
        return []
    return sorted(n for n in os.listdir(root) if os.path.isfile(os.path.join(root, n, "leads.csv")))


def mtime(path):
    return str(os.stat(path).st_mtime_ns) if os.path.exists(path) else ""


def state(cdir, name):
    lp, gp = L.paths(cdir)
    leads = L.read(lp, L.FIELDS)
    by_id = {r["id"]: r for r in leads}
    drafts = L.read_drafts(cdir)
    out_drafts = []
    for d in drafts:
        lead = by_id.get(d["lead_id"], {})
        out_drafts.append({**d, "hash": L.draft_hash(d), "blockers": L.draft_blockers(d),
                           "state": L.approval_state(d), "business": lead.get("business", ""),
                           "city": lead.get("city", ""), "hook": lead.get("hook", ""),
                           "lead_status": lead.get("status", "")})
    due = []
    for r, kind in L.due_rows(cdir):
        due.append({"id": r["id"], "business": r["business"], "city": r["city"], "channel": r["channel"],
                    "last_contact": r["last_contact"], "touches": r["touches"], "next": kind,
                    "has_draft": bool(L.open_drafts(drafts, r["id"]))})
    docs = {}
    for doc in DOCS:
        p = os.path.join(cdir, doc)
        docs[doc] = {"text": open(p, encoding="utf-8").read() if os.path.exists(p) else "", "mtime": mtime(p)}
    return {
        "campaign": name, "path": os.path.abspath(cdir), "today": L.today(),
        "summary": L.today_summary(cdir), "drafts": out_drafts, "leads": leads,
        "log": L.read(gp, L.LOG_FIELDS), "due": due, "todos": L.check_items(cdir),
        "playbook_status": L.playbook_status(cdir), "docs": docs,
        "limits": {"linkedin_chars": L.LINKEDIN_NOTE_MAX, "dm_words": 60, "email_words": 120},
    }


def change_draft(cdir, draft_id, action, body):
    lp = L.paths(cdir)[0]
    leads = L.read(lp, L.FIELDS)
    drafts = L.read_drafts(cdir)
    d = L.find_draft(drafts, draft_id)
    lead = next((r for r in leads if r["id"] == d["lead_id"]), None)
    if action in ("save", "approve"):
        # The page sends the fingerprint of the draft it showed; refuse if the file changed since.
        if body.get("hash") != L.draft_hash(d):
            raise HttpError(409, "这条草稿在你打开页面之后被改过了，已刷新，请再看一遍")
        if "text" in body or "subject" in body:
            L.edit_draft(d, str(body.get("text", d["text"])), str(body.get("subject", d["subject"])))
        if action == "approve":
            L.approve_draft(d, lead)
    elif action == "unapprove":
        L.unapprove_draft(d)
    elif action == "skip":
        L.skip_draft(d, drafts, lead, str(body.get("reason", "")))
    elif action == "restore":
        L.restore_draft(d, drafts, lead)
    else:
        raise HttpError(404, "unknown action")
    L.write(L.drafts_path(cdir), L.DRAFT_FIELDS, drafts)
    L.write(lp, L.FIELDS, leads)
    return {"ok": True, "draft": d["id"], "status": d["status"]}


def change_lead(cdir, lead_id, body):
    lp = L.paths(cdir)[0]
    leads = L.read(lp, L.FIELDS)
    lead = next((r for r in leads if r["id"] == lead_id), None)
    if not lead:
        raise HttpError(404, f"没有这家店：{lead_id}")
    if "status" in body:
        if body["status"] not in L.STATUSES:
            raise HttpError(400, "状态不对")
        lead["status"] = body["status"]
        if body["status"] in L.CLOSED:
            # Nobody marked closed may keep an approved or pending message.
            drafts = L.read_drafts(cdir)
            for d in L.open_drafts(drafts, lead_id):
                label = {"not_interested": "不感兴趣", "do_not_contact": "勿再联系"}[body["status"]]
                d.update(status="skipped", approved_at="", approved_hash="",
                         note=d["note"] or f"店铺标记为「{label}」")
            L.write(L.drafts_path(cdir), L.DRAFT_FIELDS, drafts)
    if "notes" in body:
        lead["notes"] = " ".join(str(body["notes"]).split())
    L.write(lp, L.FIELDS, leads)
    return {"ok": True}


def save_doc(cdir, doc, body):
    if doc not in DOCS:
        raise HttpError(404, "unknown document")
    p = os.path.join(cdir, doc)
    if body.get("mtime") != mtime(p):
        raise HttpError(409, f"{doc} 在你打开之后被改过了，已刷新，请把修改再做一遍")
    text = str(body.get("text", "")).replace("\r\n", "\n")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, p)
    return {"ok": True, "mtime": mtime(p)}


class Handler(BaseHTTPRequestHandler):
    server_version = "b2b-workbench"

    def log_message(self, fmt, *args):
        if args and str(args[1] if len(args) > 1 else "").startswith(("4", "5")):
            sys.stderr.write("%s %s\n" % (self.command, fmt % args))

    # ---- plumbing
    def _send(self, code, payload, ctype="application/json; charset=utf-8"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                             "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                             "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _guard(self):
        # Only this computer, by name: blocks DNS-rebinding pages that resolve to 127.0.0.1.
        host = (self.headers.get("Host") or "").lower()
        if host not in self.server.allowed_hosts:
            raise HttpError(403, "forbidden host")

    def _campaign(self, query):
        name = (query.get("c") or [""])[0]
        names = campaign_names(self.server.root)
        if name not in names:
            raise HttpError(404, "unknown campaign")
        return os.path.join(self.server.root, name), name

    def _run(self, fn):
        try:
            self._guard()
            fn()
        except HttpError as e:
            self._send(e.code, {"error": str(e)})
        except L.DraftError as e:
            self._send(400, {"error": str(e)})
        except SystemExit as e:  # leads.read() exits on a missing file
            self._send(500, {"error": str(e)})
        except Exception as e:  # keep serving; report the problem to the page
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    # ---- routes
    def do_GET(self):
        def go():
            url = urlparse(self.path)
            q = parse_qs(url.query)
            if url.path in ("/", "/index.html"):
                with open(PAGE, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            elif url.path == "/api/campaigns":
                self._send(200, {"campaigns": campaign_names(self.server.root), "root": self.server.root})
            elif url.path == "/api/state":
                cdir, name = self._campaign(q)
                self._send(200, state(cdir, name))
            else:
                raise HttpError(404, "not found")
        self._run(go)

    def do_POST(self):
        def go():
            # A page on another site can't add this header or send JSON without a CORS preflight,
            # and this server never answers preflights, so only the workbench page can change data.
            if self.headers.get("X-Workbench") != "1" or \
                    not (self.headers.get("Content-Type") or "").startswith("application/json"):
                raise HttpError(403, "forbidden")
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc.lower() not in self.server.allowed_hosts:
                raise HttpError(403, "forbidden origin")
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise HttpError(413, "too large")
            body = json.loads(self.rfile.read(n) or b"{}")
            url = urlparse(self.path)
            cdir, _ = self._campaign(parse_qs(url.query))
            m = re.fullmatch(r"/api/draft/(D\d+)/(\w+)", url.path)
            if m:
                return self._send(200, change_draft(cdir, m.group(1), m.group(2), body))
            m = re.fullmatch(r"/api/lead/(L\d+)", url.path)
            if m:
                return self._send(200, change_lead(cdir, m.group(1), body))
            m = re.fullmatch(r"/api/doc/([\w.]+)", url.path)
            if m:
                return self._send(200, save_doc(cdir, m.group(1), body))
            raise HttpError(404, "not found")
        self._run(go)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--campaigns", default=default_campaigns_dir(), help="folder holding the campaign folders")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the page in the default browser")
    a = ap.parse_args()
    server = HTTPServer(("127.0.0.1", a.port), Handler)
    server.root = os.path.abspath(a.campaigns)
    server.allowed_hosts = {f"127.0.0.1:{a.port}", f"localhost:{a.port}"}
    url = f"http://localhost:{a.port}/"
    print(f"workbench: {url}  (campaigns: {server.root}; Ctrl+C to stop)", flush=True)
    if a.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
