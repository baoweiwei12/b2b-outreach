import json
from pathlib import Path

from fastapi.testclient import TestClient

from .conftest import CAMPAIGN, lead

BASE = f"/api/campaigns/{CAMPAIGN}"
# tests -> backend -> skills/b2b-outreach -> skills -> repository root; absent in an installed skill
OPENAPI = Path(__file__).resolve().parents[4] / "frontend" / "src" / "api" / "openapi.json"


def seed(client):
    rt = client.app.state.runtime

    def go(svc):
        svc.add_lead(lead())
        svc.add_lead({"business": "Bailey", "email": "b@bailey.com"})
        svc.add_drafts([
            {"lead_id": "L0001", "channel": "instagram", "recipient": "@zen", "text": "Hi Zen"},
            {"lead_id": "L0002", "channel": "email", "recipient": "b@bailey.com", "subject": "Hi",
             "text": "Hi {名字}"},
        ])
    rt.run(CAMPAIGN, go)


def drafts(client):
    return {d["id"]: d for d in client.get(f"{BASE}/drafts").json()}


def test_guard_rejects_foreign_hosts_and_bare_posts(client):
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/health", headers={"Host": "evil.example:8765"}).status_code == 403
    url = f"{BASE}/drafts/D0001/unapprove"
    assert client.post(url, json={}, headers={"X-Workbench": "0"}).status_code == 403
    assert client.post(url, content="{}", headers={"Content-Type": "text/plain"}).status_code == 403
    assert client.post(url, json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    r = client.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY" and "default-src 'self'" in r.headers["content-security-policy"]


def test_overview_and_counts(client):
    seed(client)
    o = client.get(f"{BASE}/overview").json()
    assert o["counts"] == {"pending": 2, "blocked": 1, "ready": 0, "stale": 0, "sent_today": 0, "leads": 2}
    assert o["summary"]["caps"] == {"instagram": 2, "email": 3, "total": 4}
    assert client.get("/api/campaigns").json()["campaigns"] == [{"name": CAMPAIGN, "pending": 2, "leads": 2}]
    assert client.get("/api/campaigns/nope/overview").status_code == 404
    assert client.get("/api/campaigns/..%2Fetc/overview").status_code in (400, 404)


def test_approve_flow_with_conflicts(client, clock):
    seed(client)
    d = drafts(client)["D0001"]
    r = client.post(f"{BASE}/drafts/D0001/approve", json={"base_hash": "nope"})
    assert r.status_code == 409 and "改过" in r.json()["error"]
    r = client.post(f"{BASE}/drafts/D0001/approve", json={"base_hash": d["hash"]})
    assert r.status_code == 200 and r.json()["state"] == "ok"
    assert client.get(f"{BASE}/overview").json()["counts"]["ready"] == 1

    blocked = drafts(client)["D0002"]
    r = client.post(f"{BASE}/drafts/D0002/approve", json={"base_hash": blocked["hash"]})
    assert r.status_code == 400 and "占位符" in r.json()["error"]
    r = client.post(f"{BASE}/drafts/D0002/approve", json={"base_hash": blocked["hash"], "text": "Hi Bailey"})
    assert r.json()["status"] == "approved"

    r = client.post(f"{BASE}/drafts/D0001/save", json={"base_hash": r.json()["hash"], "text": "x"})
    assert r.status_code == 409  # hash of D0002 is not D0001's
    cur = drafts(client)["D0001"]
    r = client.post(f"{BASE}/drafts/D0001/save", json={"base_hash": cur["hash"], "text": "Hi Zen!"})
    assert r.json()["status"] == "pending"

    clock.advance(days=1)
    assert drafts(client)["D0002"]["state"] == "expired"


def test_skip_restore_and_closing_a_lead(client):
    seed(client)
    r = client.post(f"{BASE}/drafts/D0001/skip", json={"reason": "not a fit"})
    assert r.json()["status"] == "skipped" and r.json()["note"] == "not a fit"
    assert client.post(f"{BASE}/drafts/D0001/restore", json={}).json()["status"] == "pending"
    r = client.patch(f"{BASE}/leads/L0001", json={"status": "do_not_contact", "notes": "asked  us\nto stop"})
    body = r.json()
    assert body["lead"]["status"] == "do_not_contact" and body["lead"]["notes"] == "asked us to stop"
    assert body["drafts"][0]["status"] == "skipped"
    assert client.post(f"{BASE}/drafts/D0001/restore", json={}).status_code == 400
    assert client.patch(f"{BASE}/leads/L0001", json={"status": "maybe"}).status_code == 400
    assert client.patch(f"{BASE}/leads/L0404", json={"notes": ""}).status_code == 404


def test_lead_detail_includes_log(client):
    seed(client)
    client.app.state.runtime.run(CAMPAIGN, lambda svc: svc.log("L0001", "instagram", "reply", "Interested!"))
    detail = client.get(f"{BASE}/leads/L0001").json()
    assert detail["lead"]["status"] == "replied"
    assert [e["text"] for e in detail["log"]] == ["Interested!"]
    assert client.get(f"{BASE}/overview").json()["recent"][0]["text"] == "Interested!"


def test_docs_save_with_version_check(client):
    doc = client.get(f"{BASE}/docs/playbook.md").json()
    r = client.put(f"{BASE}/docs/playbook.md", json={"text": "new\r\ntext", "version": doc["version"]})
    assert r.status_code == 200 and r.json()["text"] == "new\ntext"
    r = client.put(f"{BASE}/docs/playbook.md", json={"text": "lost", "version": doc["version"]})
    assert r.status_code == 409
    assert client.get(f"{BASE}/docs/secrets.txt").status_code == 404


def test_validation_errors_are_readable(client):
    seed(client)
    r = client.post(f"{BASE}/drafts/D0001/approve", json={})
    assert r.status_code == 422 and "base_hash" in r.json()["error"]


def test_frontend_fallback(client, settings):
    r = client.get("/today")
    assert r.status_code == 503 and "重新安装" in r.text
    dist = settings.frontend_dist
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "app-123.js").write_text("console.log(1)")
    assert client.get("/c/x/approve").text == "<html>app</html>"
    assert client.head("/c/x/approve").status_code == 200
    r = client.get("/assets/app-123.js")
    assert "immutable" in r.headers["cache-control"]
    assert client.get("/../../etc/passwd").text == "<html>app</html>"
    assert client.get("/api/nope").status_code == 404


def test_committed_openapi_matches_the_app(client):
    if not OPENAPI.exists():
        return
    assert json.loads(OPENAPI.read_text()) == client.app.openapi(), \
        "API changed: run `skills/b2b-outreach/scripts/outreach openapi --out frontend/src/api/openapi.json && pnpm --dir frontend gen:api`"


def test_no_approve_outside_the_workbench(settings, engine):
    from outreach.cli import build_parser

    commands = build_parser()._subparsers._group_actions[0].choices
    assert "approve" not in commands and "unapprove" not in commands
    app_client = TestClient(client_app(settings, engine), base_url="http://127.0.0.1:8765")
    assert app_client.post(f"{BASE}/drafts/D0001/approve", json={"base_hash": "x"}).status_code == 403


def client_app(settings, engine):
    from outreach.api import create_app
    return create_app(settings, engine=engine)
