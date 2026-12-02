"""Where things live. Every path can be overridden with an environment variable."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = PACKAGE_DIR / "templates"
DEFAULT_PORT = 8765


@dataclass(frozen=True)
class Settings:
    home: Path
    campaigns_dir: Path
    data_dir: Path
    db_url: str
    frontend_dist: Path

    @property
    def db_path(self) -> Path | None:
        prefix = "sqlite:///"
        return Path(self.db_url[len(prefix):]) if self.db_url.startswith(prefix) else None


def _repo_root() -> Path:
    env = os.environ.get("OUTREACH_HOME")
    # app/backend/outreach -> app/backend -> app -> repository root
    return Path(env).expanduser().resolve() if env else PACKAGE_DIR.parents[2]


@lru_cache
def get_settings() -> Settings:
    home = _repo_root()
    campaigns = Path(os.environ.get("OUTREACH_CAMPAIGNS_DIR") or home / "campaigns").expanduser().resolve()
    data = Path(os.environ.get("OUTREACH_DATA_DIR") or home / "data").expanduser().resolve()
    url = os.environ.get("OUTREACH_DB_URL") or f"sqlite:///{data / 'outreach.db'}"
    dist = Path(os.environ.get("OUTREACH_FRONTEND_DIST") or home / "app" / "frontend" / "dist").expanduser().resolve()
    return Settings(home=home, campaigns_dir=campaigns, data_dir=data, db_url=url, frontend_dist=dist)
