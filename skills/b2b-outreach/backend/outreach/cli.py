"""outreach: the command line the agent (and you) use. Run `scripts/outreach --help` from the skill folder.

Every command that takes <campaign> accepts the folder name (beauty-equipment) or its path
(campaigns/beauty-equipment). Approving drafts is not here on purpose: only the user can approve,
by clicking 批准 in the workbench.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import urllib.request
import webbrowser
from collections.abc import Callable
from pathlib import Path

from . import __version__, docs, portability, rules
from .config import DEFAULT_PORT, SKILL_DIR, Settings, get_settings, launcher
from .db import make_engine, make_sessionmaker, session_scope
from .errors import OutreachError
from .migrate import current_revision, ensure_db, head_revision
from .services import Outreach, lead_dict, open_campaign


def out(line: str = "") -> None:
    print(line, flush=True)


def campaign_name(arg: str) -> str:
    return docs.check_name(Path(arg.rstrip("/")).name)


def load_json(arg: str):
    """A JSON value from a file path, or '-' for stdin."""
    text = sys.stdin.read() if arg == "-" else Path(arg).read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise OutreachError(f"{arg} is not valid JSON: {e}") from e


class App:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._engine = None

    @property
    def engine(self):
        if self._engine is None:
            self._engine = make_engine(self.settings.db_url)
            ensure_db(self._engine)
        return self._engine

    def run(self, campaign: str, fn: Callable[[Outreach], object], create: bool = False):
        with session_scope(make_sessionmaker(self.engine)) as s:
            svc = Outreach(s, open_campaign(s, self.settings, campaign_name(campaign), create=create), self.settings)
            return fn(svc)


# ---- campaign commands -----------------------------------------------------------------------

def cmd_init(app: App, a) -> None:
    name = campaign_name(a.campaign)
    cdir = docs.campaign_dir(app.settings.campaigns_dir, name)
    source = None
    if a.copy_from:
        source = find_source(app.settings, campaign_name(a.copy_from))
    for what, p in docs.scaffold(cdir, name, source):
        out(f"{what} {p}")
    app.run(name, lambda svc: None, create=True)
    out(f"campaign {name} ready; fill in the 待补充 sections, then: {launcher()} check {name}")


def find_source(s, name: str) -> Path:
    """A campaign to copy from: one of the user's own, or a preset that ships with the skill."""
    for base in (s.campaigns_dir, s.presets_dir):
        cdir = docs.campaign_dir(base, name)
        if (cdir / "campaign.md").is_file():
            return cdir
    presets = docs.list_campaigns(s.presets_dir)
    raise OutreachError(f"no campaign or preset {name!r} to copy from"
                        + (f" (presets: {', '.join(presets)})" if presets else ""))


def cmd_check(app: App, a) -> None:
    cdir = docs.campaign_dir(app.settings.campaigns_dir, campaign_name(a.campaign))
    if (cdir / "playbook.md").exists():
        out(f"playbook.md {docs.playbook_status(cdir)}")
    items = docs.check_items(cdir)
    for it in items:
        if it["lines"] == ["missing"]:
            out(f"{it['doc']}: missing - run: {launcher()} init {cdir.name}")
            continue
        out(f"{it['doc']} > {it['section']}  [needed for: {it['blocks']}]")
        for line in it["lines"][:3]:
            out(f"    {line}")
    if not items:
        out("complete: nothing marked " + rules.TODO)


def cmd_find(app: App, a) -> None:
    def go(svc: Outreach):
        hits = svc.find(json.loads(a.probe))
        if not hits:
            out("none")
        for r in hits:
            out(f"{r.code}\t{r.status}\t{r.business}\t{r.city}")
    app.run(a.campaign, go)


def cmd_add(app: App, a) -> None:
    out(app.run(a.campaign, lambda svc: svc.add_lead(json.loads(a.lead)).code))


def cmd_import(app: App, a) -> None:
    items = load_json(a.file)

    def go(svc: Outreach):
        res = svc.import_leads(items, dry_run=a.dry_run)
        for r in res:
            out(f"{r.code or '-'}\t{r.status}\t{r.business}\t{r.error or 'added'}")
        added = sum(1 for r in res if r.code)
        out(f"dry run: {added} of {len(res)} are new, nothing written" if a.dry_run else f"added {added} of {len(res)}")
    app.run(a.campaign, go)


def cmd_update(app: App, a) -> None:
    changes = {}
    for pair in a.pairs:
        k, sep, v = pair.partition("=")
        if not sep:
            raise OutreachError(f"expected key=value, got {pair!r}")
        changes[k] = v
    app.run(a.campaign, lambda svc: svc.update_lead(a.lead, changes))
    out(f"{a.lead} updated")


def cmd_show(app: App, a) -> None:
    def go(svc: Outreach):
        lead = svc.lead(a.lead)
        for k, v in lead_dict(lead).items():
            if v and v != "0":
                out(f"{k}: {v}")
        for d in lead.drafts:
            out(f"--- draft {d.code} {svc.state_of(d)} {d.channel} {d.kind}")
        for e in svc.log_entries(lead):
            out(f"--- {e.at.isoformat()} {e.channel} {e.kind}\n{e.text}")
    app.run(a.campaign, go)


def cmd_list(app: App, a) -> None:
    def go(svc: Outreach):
        for r in svc.leads(a.statuses or None):
            reach = ",".join(f for f in ("email", "instagram", "facebook", "linkedin") if getattr(r, f))
            out(f"{r.code}\t{r.status}\t{r.business}\t{r.city}\t{r.product_fit}\t{reach}")
    app.run(a.campaign, go)


def cmd_log(app: App, a) -> None:
    app.run(a.campaign, lambda svc: svc.log(a.lead, a.channel, a.kind, a.text))
    out(f"logged {a.kind} to {a.lead} via {a.channel}")


def cmd_today(app: App, a) -> None:
    out(json.dumps(app.run(a.campaign, lambda svc: svc.today_summary()), ensure_ascii=False))


def cmd_due(app: App, a) -> None:
    def go(svc: Outreach):
        for r, kind in svc.due(a.days):
            last = r.last_contact.isoformat() if r.last_contact else ""
            out(f"{r.code}\t{r.business}\tlast {last}\ttouches {r.touches}\tvia {r.channel}\tnext {kind}")
    app.run(a.campaign, go)


def cmd_searched(app: App, a) -> None:
    rest = a.rest

    def go(svc: Outreach):
        if not rest:
            rows = svc.searches()
            if not rows:
                out("no searches recorded")
            for r in rows:
                out(f"{r.date.isoformat()}\t{r.platform}\t{r.query}\tlistings {r.listings}\tadded {r.added}\t{r.notes}")
            return
        if len(rest) < 4:
            raise OutreachError("usage: outreach searched <campaign> <platform> <query> <listings> <added> [notes]")
        svc.add_search(rest[0], rest[1], rest[2], rest[3], " ".join(rest[4:]))
        out(f"recorded search: {rest[0]} {rest[1]!r}")
    app.run(a.campaign, go)


# ---- drafts ----------------------------------------------------------------------------------

def cmd_add_drafts(app: App, a) -> None:
    items = load_json(a.file)

    def go(svc: Outreach):
        res = svc.add_drafts(items)
        for r in res:
            if r.error:
                out(f"-\t{r.business}\t{r.error}")
                continue
            d = svc.draft(r.code)
            warn = f"\tcannot be approved yet: {'; '.join(r.warnings)}" if r.warnings else ""
            out(f"{d.code}\t{d.lead.code}\t{d.channel}\t{d.lead.business}{warn}")
        added = sum(1 for r in res if r.code)
        out(f"added {added} of {len(res)} as pending; the user approves them in the workbench")
    app.run(a.campaign, go)


def cmd_edit_draft(app: App, a) -> None:
    change = load_json(a.file)
    if not isinstance(change, dict) or not change or set(change) - {"text", "subject"}:
        raise OutreachError('expected a JSON object with "text" and/or "subject"')

    def go(svc: Outreach):
        was = svc.draft(a.draft).status
        d = svc.edit_draft(a.draft, change.get("text"), change.get("subject"))
        warn = svc.blockers_of(d)
        out(f"{d.code} updated ({was} -> {d.status})" + (f"; cannot be approved yet: {'; '.join(warn)}" if warn else ""))
    app.run(a.campaign, go)


def cmd_drafts(app: App, a) -> None:
    def go(svc: Outreach):
        for d in svc.drafts(a.statuses or None):
            first = " ".join(d.text.split())[:60]
            out(f"{d.code}\t{svc.state_of(d)}\t{d.lead.code}\t{d.lead.business}\t{d.channel}\t{d.kind}\t"
                f"{d.recipient}\t{first}")
    app.run(a.campaign, go)


def cmd_ready(app: App, a) -> None:
    out(json.dumps(app.run(a.campaign, lambda svc: svc.ready()), ensure_ascii=False, indent=1))


def cmd_sent(app: App, a) -> None:
    app.run(a.campaign, lambda svc: svc.mark_sent(a.draft))
    out(f"{a.draft} marked sent")


# ---- data ------------------------------------------------------------------------------------

def cmd_inquiries(app: App, a) -> None:
    items = load_json(a.file)

    def go(svc: Outreach):
        res = svc.plan_inquiries(items) if a.plan else svc.sync_inquiries(items)
        out(json.dumps(res, ensure_ascii=False, indent=1))
    app.run(a.campaign, go)


def cmd_campaigns(app: App, a) -> None:
    names = docs.list_campaigns(app.settings.campaigns_dir)
    if not names:
        out(f"no campaigns in {app.settings.campaigns_dir}; create one with: {launcher()} init <name>")
    for n in names:
        counts = app.run(n, lambda svc: (len(svc.leads()), len(svc.drafts(["pending"]))))
        out(f"{n}\tleads {counts[0]}\tpending {counts[1]}")
    presets = docs.list_campaigns(app.settings.presets_dir)
    if presets:
        out(f"presets (start one with: {launcher()} init <name> --from <preset>): {', '.join(presets)}")


def cmd_migrate_csv(app: App, a) -> None:
    name = campaign_name(a.campaign)
    cdir = docs.campaign_dir(app.settings.campaigns_dir, name)
    if not portability.has_legacy_csv(cdir):
        raise OutreachError(f"no leads.csv in {cdir}")
    n = app.run(name, lambda svc: portability.import_csv(svc, cdir), create=True)
    out(f"imported {n['leads']} leads, {n['drafts']} drafts, {n['log']} log entries, {n['searches']} searches")
    out("check them in the workbench, then the CSV files can be removed (or kept as a backup).")


def cmd_export(app: App, a) -> None:
    name = campaign_name(a.campaign)
    dest = Path(a.out) if a.out else app.settings.data_dir / "exports" / name
    for p in app.run(name, lambda svc: portability.export_csv(svc, dest)):
        out(f"wrote {p}")


def cmd_db_upgrade(app: App, a) -> None:
    engine = make_engine(app.settings.db_url)
    applied = ensure_db(engine)
    out(f"database {'upgraded' if applied else 'already up to date'} at {current_revision(engine)}: "
        f"{app.settings.db_url}")


def cmd_openapi(app: App, a) -> None:
    from .api import create_app

    spec = create_app(app.settings, engine=make_engine("sqlite://"), migrate=False).openapi()
    text = json.dumps(spec, ensure_ascii=False, indent=2) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        out(f"wrote {a.out}")
    else:
        sys.stdout.write(text)


# ---- workbench and setup ---------------------------------------------------------------------

def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def running_workbench(port: int) -> str | None:
    """The version of the workbench answering on this port ("" if it does not say), or None if none answers."""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/health", headers={"Host": f"localhost:{port}"})
        with urllib.request.urlopen(req, timeout=1) as r:
            body = json.load(r)
    except Exception:
        return None
    return str(body.get("version") or "") if body.get("status") == "ok" else None


def cmd_serve(app: App, a) -> None:
    import uvicorn

    from .api import create_app

    url = f"http://localhost:{a.port}/"
    if port_in_use(a.port):
        running = running_workbench(a.port)
        if running is not None:
            if running == __version__:
                out(f"the workbench is already running: {url}")
            else:
                # After an update the old server keeps answering until it is stopped.
                out(f"workbench {running or '(unknown version)'} is running at {url}, but this is {__version__}. "
                    f"To switch, stop the process listening on port {a.port} (lsof -ti tcp:{a.port}) "
                    f"and run serve again.")
            if a.open:
                webbrowser.open(url)
            return
        raise OutreachError(f"port {a.port} is taken by another program; try: {launcher()} serve --port {a.port + 1}")
    app.engine  # migrate before the first request
    if not (app.settings.frontend_dist / "index.html").is_file():
        out(f"warning: the workbench page is missing from {app.settings.frontend_dist}; reinstall the skill")
    out(f"workbench: {url}  (campaigns: {app.settings.campaigns_dir}; Ctrl+C to stop)")
    if a.open:
        webbrowser.open(url)
    uvicorn.run(create_app(app.settings, engine=app.engine), host="127.0.0.1", port=a.port, log_level="warning")


def page_ok(settings) -> bool:
    return (settings.frontend_dist / "index.html").is_file()


def cmd_setup(app: App, a) -> None:
    s = app.settings
    out(f"outreach {__version__}")
    out(f"skill folder: {SKILL_DIR}")
    out(f"your data:    {s.home}  (campaigns/ and data/outreach.db; set OUTREACH_HOME to move it)")
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.campaigns_dir.mkdir(parents=True, exist_ok=True)
    existed = s.db_path.exists() if s.db_path else True
    applied = ensure_db(make_engine(s.db_url))
    state = "created" if not existed else "upgraded" if applied else "up to date"
    out(f"[1/3] database {state}: {s.db_path or s.db_url}")
    if not page_ok(s):
        raise OutreachError(f"the workbench page is missing from {s.frontend_dist}; reinstall the skill")
    out("[2/3] workbench page ok")
    names = docs.list_campaigns(s.campaigns_dir)
    out(f"[3/3] campaigns in {s.campaigns_dir}: {', '.join(names) or 'none yet'}")
    for n in names:
        cdir = docs.campaign_dir(s.campaigns_dir, n)
        leads = app.run(n, lambda svc: len(svc.leads()))
        if portability.has_legacy_csv(cdir) and not leads:
            out(f"      {n}: old CSV files found; bring them in with: {launcher()} migrate-csv {n}")
        todo = len(docs.check_items(cdir))
        out(f"      {n}: {leads} leads, {todo} section(s) still marked {rules.TODO}")
    presets = docs.list_campaigns(s.presets_dir)
    out("")
    out(f"next: {launcher()} serve --open   (then open http://localhost:{DEFAULT_PORT}/)")
    if not names:
        out(f"      {launcher()} init <name>                     (a new campaign, e.g. salon-chairs)")
        for p in presets:
            out(f"      {launcher()} init <name> --from {p}   (start from the {p} preset)")


def cmd_doctor(app: App, a) -> None:
    s = app.settings
    problems = 0

    def line(ok: bool, text: str, fix: str = "") -> None:
        nonlocal problems
        problems += not ok
        out(f"{'ok  ' if ok else 'FAIL'}  {text}" + (f"\n      fix: {fix}" if fix and not ok else ""))

    line(sys.version_info >= (3, 11), f"python {sys.version.split()[0]}", "install uv; it brings its own Python")
    out(f"info  your data: {s.home}")
    engine = make_engine(s.db_url)
    cur, head = current_revision(engine), head_revision(engine)
    line(cur == head, f"database {s.db_path or s.db_url} at {cur or 'empty'} (latest {head})", f"{launcher()} setup")
    line(page_ok(s), f"workbench page in {s.frontend_dist}", "reinstall the skill")
    names = docs.list_campaigns(s.campaigns_dir)
    presets = docs.list_campaigns(s.presets_dir)
    out(f"info  campaigns: {', '.join(names) or 'none yet'}"
        + ("" if names else f" (create one: {launcher()} init <name>, or --from {' / '.join(presets) or '<campaign>'})"))
    running = running_workbench(DEFAULT_PORT)
    if running is None:
        out("info  workbench not running")
    elif running == __version__:
        out(f"info  workbench {running} running at http://localhost:{DEFAULT_PORT}/")
    else:
        out(f"info  workbench {running or '(unknown version)'} running at http://localhost:{DEFAULT_PORT}/, "
            f"not this {__version__}: stop it and run serve again to switch")
    if problems:
        raise SystemExit(1)


# ---- argument parsing ------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="outreach", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"outreach {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="<command>")

    def cmd(name: str, fn, help: str, campaign: bool = True):
        sp = sub.add_parser(name, help=help, description=help)
        if campaign:
            sp.add_argument("campaign", help="campaign name or folder, e.g. beauty-equipment")
        sp.set_defaults(fn=fn)
        return sp

    cmd("setup", cmd_setup, "first-time setup: your data folder and database; safe to re-run", campaign=False)
    cmd("doctor", cmd_doctor, "check that everything is in place", campaign=False)
    sp = cmd("serve", cmd_serve, "run the workbench at http://localhost:8765/", campaign=False)
    sp.add_argument("--port", type=int, default=DEFAULT_PORT)
    sp.add_argument("--open", action="store_true", help="open it in the default browser")
    cmd("campaigns", cmd_campaigns, "list campaigns", campaign=False)

    cmd("init", cmd_init, "create a campaign folder with campaign.md and playbook.md (never overwrites)") \
        .add_argument("--from", dest="copy_from", metavar="CAMPAIGN",
                      help="copy the docs of an existing campaign (products, regions, playbook) instead of the "
                           "blank templates; the sender block is reset for the new person")
    cmd("check", cmd_check, "sections still marked 待补充 and which step they block")
    cmd("find", cmd_find, "find leads matching any identity key").add_argument(
        "probe", help="JSON with any of website/instagram/facebook/linkedin/youtube/email/phone/business+city")
    cmd("add", cmd_add, "add one lead (refuses duplicates), prints its id").add_argument("lead", help="JSON lead")
    sp = cmd("import", cmd_import, "add a JSON array of leads; prints the id or why not, per row")
    sp.add_argument("file", help="JSON file, or - for stdin")
    sp.add_argument("--dry-run", action="store_true")
    sp = cmd("update", cmd_update, "change fields of a lead")
    sp.add_argument("lead")
    sp.add_argument("pairs", nargs="+", metavar="key=value")
    cmd("show", cmd_show, "one lead with its drafts and every message").add_argument("lead")
    cmd("list", cmd_list, "leads, optionally only some statuses").add_argument("statuses", nargs="*")
    sp = cmd("log", cmd_log, "record a message sent outside a draft, or a reply received")
    sp.add_argument("lead")
    sp.add_argument("channel", choices=rules.CHANNELS)
    sp.add_argument("kind", choices=rules.LOG_KINDS)
    sp.add_argument("text")
    cmd("today", cmd_today, "messages sent today, daily caps and what is left (JSON)")
    cmd("due", cmd_due, "leads that need a message from us: follow-ups (4 days after the first touch, 7 after "
        "the second) and Alibaba.com buyers waiting for an answer") \
        .add_argument("days", nargs="?", type=int)
    cmd("searched", cmd_searched, "list searches already run; with arguments, record one: "
        "<platform> <query> <listings> <added> [notes]").add_argument("rest", nargs="*")

    sp = cmd("inquiries", cmd_inquiries, "Alibaba.com inquiries: record conversations read from their pages "
             "([{alibaba, business, country, email, ..., messages: [{at, from: buyer|us, text}]}]) and print what "
             "each needs next (JSON); with --plan, read rows of the inquiry list ([{alibaba, updated}]) and print "
             "which to open")
    sp.add_argument("file", help="JSON file, or -")
    sp.add_argument("--plan", action="store_true", help="only decide which conversations to open")

    cmd("add-drafts", cmd_add_drafts, "add a JSON array of drafts as pending "
        "({lead_id, channel, kind, recipient, subject, text, note})").add_argument("file", help="JSON file, or -")
    sp = cmd("edit-draft", cmd_edit_draft, "rewrite a draft ({text, subject}); an approved one goes back to pending")
    sp.add_argument("draft")
    sp.add_argument("file", help="JSON file, or -")
    cmd("drafts", cmd_drafts, "list drafts (pending|approved|skipped|sent)").add_argument("statuses", nargs="*")
    cmd("ready", cmd_ready, "drafts approved in the workbench today and unchanged since: the only ones to send")
    cmd("sent", cmd_sent, "after sending one: log its exact text and mark it sent").add_argument("draft")

    cmd("migrate-csv", cmd_migrate_csv, "bring a campaign kept in the old CSV files into the database")
    cmd("export", cmd_export, "write the campaign as CSV files (a backup)").add_argument("--out")
    cmd("db-upgrade", cmd_db_upgrade, "apply database migrations", campaign=False)
    cmd("openapi", cmd_openapi, "print the API schema (for the frontend types)", campaign=False) \
        .add_argument("--out")
    return p


def main(argv: list[str] | None = None) -> None:
    a = build_parser().parse_args(argv)
    try:
        a.fn(App(get_settings()), a)
    except OutreachError as e:
        sys.exit(str(e))
    except json.JSONDecodeError as e:
        sys.exit(f"not valid JSON: {e}")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
