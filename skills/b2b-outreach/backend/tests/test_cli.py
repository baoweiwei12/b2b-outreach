import json

import pytest

from outreach.cli import main

from .conftest import CAMPAIGN


def run(capsys, *args):
    main(list(args))
    return capsys.readouterr().out


def test_cli_end_to_end(settings, capsys, tmp_path):
    assert run(capsys, "add", CAMPAIGN, json.dumps({"business": "Zen", "instagram": "@zen"})).strip() == "L0001"
    with pytest.raises(SystemExit, match="duplicate of L0001"):
        main(["add", CAMPAIGN, json.dumps({"business": "Zen 2", "instagram": "zen"})])
    capsys.readouterr()
    f = tmp_path / "leads.json"
    f.write_text(json.dumps([{"business": "A", "city": "LA"}, {"business": "Zen", "instagram": "zen"}]))
    out = run(capsys, "import", f"campaigns/{CAMPAIGN}", str(f), "--dry-run")
    assert "dry run: 1 of 2 are new" in out
    assert "L0002" not in run(capsys, "list", CAMPAIGN)

    d = tmp_path / "drafts.json"
    d.write_text(json.dumps([{"lead_id": "L0001", "channel": "instagram", "recipient": "@zen", "text": "Hi {名字}"}]))
    out = run(capsys, "add-drafts", CAMPAIGN, str(d))
    assert out.startswith("D0001\tL0001\tinstagram\tZen\tcannot be approved yet")
    e = tmp_path / "edit.json"
    e.write_text(json.dumps({"text": "Hi Zen"}))
    assert "D0001 updated (pending -> pending)" in run(capsys, "edit-draft", CAMPAIGN, "D0001", str(e))
    assert json.loads(run(capsys, "ready", CAMPAIGN)) == {"ready": [], "not_ready": []}
    with pytest.raises(SystemExit, match="not ready to send"):
        main(["sent", CAMPAIGN, "D0001"])
    capsys.readouterr()

    assert "logged reply to L0001" in run(capsys, "log", CAMPAIGN, "L0001", "instagram", "reply", "hello")
    assert "recorded search" in run(capsys, "searched", CAMPAIGN, "google_maps", "head spa LA", "20", "5", "next: SF")
    assert "head spa LA" in run(capsys, "searched", CAMPAIGN)
    assert json.loads(run(capsys, "today", CAMPAIGN))["caps"]["total"] == 4
    assert "campaign.md >" not in run(capsys, "check", CAMPAIGN)  # the test campaign.md has no 待补充


def test_init_and_unknown_campaign(settings, capsys):
    out = run(capsys, "init", "salon-chairs")
    assert "created" in out and (settings.campaigns_dir / "salon-chairs" / "playbook.md").exists()
    with pytest.raises(SystemExit, match="no campaign 'ghost'"):
        main(["list", "ghost"])
    with pytest.raises(SystemExit, match="lowercase"):
        main(["init", "Bad Name"])


def test_init_from_another_campaign_resets_the_sender(settings, capsys):
    src = settings.campaigns_dir / CAMPAIGN / "campaign.md"
    src.write_text("# test-camp\n\n## 产品\n\nHeadspa Bed\n\n## 发件人\n\n- 名字：Alex\n- 公司：Acme\n", encoding="utf-8")
    out = run(capsys, "init", "test-camp-sam", "--from", CAMPAIGN)
    assert "copied from test-camp" in out
    text = (settings.campaigns_dir / "test-camp-sam" / "campaign.md").read_text(encoding="utf-8")
    assert text.startswith("# test-camp\n") and "Headspa Bed" in text
    assert "Alex" not in text and "- 名字：待补充" in text
    with pytest.raises(SystemExit, match="no campaign or preset 'ghost' to copy"):
        main(["init", "x-new", "--from", "ghost"])


def test_presets_ship_with_the_skill_and_setup_checks_the_page(settings, capsys):
    preset = settings.presets_dir / "demo-line"
    preset.mkdir(parents=True)
    (preset / "campaign.md").write_text("# demo\n\n## 发件人\n\n- 名字：Alex\n", encoding="utf-8")
    (preset / "playbook.md").write_text("# playbook\n", encoding="utf-8")
    assert "copied from demo-line" in run(capsys, "init", "demo-mine", "--from", "demo-line")
    assert "Alex" not in (settings.campaigns_dir / "demo-mine" / "campaign.md").read_text(encoding="utf-8")
    assert "demo-line" in run(capsys, "campaigns")
    with pytest.raises(SystemExit, match="reinstall the skill"):
        main(["setup"])
    settings.frontend_dist.mkdir(parents=True)
    (settings.frontend_dist / "index.html").write_text("<html></html>")
    out = run(capsys, "setup")
    assert "workbench page ok" in out and str(settings.home) in out


def test_serve_reports_a_running_workbench_of_another_version(settings, capsys, monkeypatch):
    from outreach import __version__, cli

    monkeypatch.setattr(cli, "port_in_use", lambda port: True)
    monkeypatch.setattr(cli, "running_workbench", lambda port: __version__)
    assert "already running" in run(capsys, "serve", "--port", "8799")

    monkeypatch.setattr(cli, "running_workbench", lambda port: "0.0.1")
    out = run(capsys, "serve", "--port", "8799")
    assert f"workbench 0.0.1 is running at http://localhost:8799/, but this is {__version__}" in out
    assert "lsof -ti tcp:8799" in out

    monkeypatch.setattr(cli, "running_workbench", lambda port: None)
    with pytest.raises(SystemExit, match="taken by another program"):
        main(["serve", "--port", "8799"])


def test_doctor_names_the_running_workbench_version(settings, capsys, monkeypatch):
    from outreach import cli

    monkeypatch.setattr(cli, "running_workbench", lambda port: "0.0.1")
    try:
        main(["doctor"])
    except SystemExit:
        pass  # other checks may fail in the test environment; only the workbench line matters here
    assert "workbench 0.0.1 running at http://localhost:8765/, not this" in capsys.readouterr().out


def test_a_database_from_a_newer_version_gives_a_clear_error(engine):
    from sqlalchemy import text

    from outreach.errors import OutreachError
    from outreach.migrate import ensure_db

    with engine.begin() as c:
        c.execute(text("UPDATE alembic_version SET version_num = 'ffffffffffff'"))
    with pytest.raises(OutreachError, match="newer version"):
        ensure_db(engine)
