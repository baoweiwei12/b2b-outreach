import datetime as dt
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from outreach import docs
from outreach.api import create_app
from outreach.config import Settings, get_settings
from outreach.db import make_engine, make_sessionmaker
from outreach.migrate import ensure_db
from outreach.services import Clock, Outreach, open_campaign

CAMPAIGN = "test-camp"
CAPS = """
## 每日上限

| 渠道 | 每天最多 |
|---|---|
| Instagram 私信 | 2 |
| 邮件 | 3 |
| 合计 | 4 |

## 发件人

- 名字：Alex
"""


class FakeClock(Clock):
    def __init__(self, at: dt.datetime):
        self.at = at

    def now(self) -> dt.datetime:
        return self.at

    def advance(self, **kw) -> None:
        self.at += dt.timedelta(**kw)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    cdir = tmp_path / "campaigns" / CAMPAIGN
    docs.scaffold(cdir, CAMPAIGN)
    (cdir / "campaign.md").write_text("# test\n" + CAPS, encoding="utf-8")
    return tmp_path


@pytest.fixture
def settings(home: Path, monkeypatch) -> Settings:
    monkeypatch.setenv("OUTREACH_HOME", str(home))
    monkeypatch.setenv("OUTREACH_FRONTEND_DIST", str(home / "dist"))
    monkeypatch.setenv("OUTREACH_PRESETS_DIR", str(home / "presets"))
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(dt.datetime(2026, 12, 2, 10, 0, 0))


@pytest.fixture
def engine(settings):
    e = make_engine(settings.db_url)
    ensure_db(e)
    yield e
    e.dispose()


@pytest.fixture
def svc(engine, settings, clock):
    with make_sessionmaker(engine)() as s:
        yield Outreach(s, open_campaign(s, settings, CAMPAIGN, clock), settings, clock)
        s.rollback()


@pytest.fixture
def client(settings, engine, clock):
    app = create_app(settings, clock=clock, engine=engine)
    with TestClient(app, base_url="http://localhost:8765") as c:
        c.headers.update({"X-Workbench": "1"})
        yield c


def lead(**kw) -> dict:
    base = {"business": "Zen Head Spa", "city": "Irvine", "instagram": "@zen", "email": "hi@zen.com"}
    return {**base, **kw}
