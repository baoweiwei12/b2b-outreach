"""Where things live. Every path can be overridden with an environment variable.

The code ships inside the skill folder (skills/b2b-outreach/backend); the user's campaigns and
database live in a separate workspace, OUTREACH_HOME (default ~/b2b-outreach), so installing,
updating or removing the skill never touches them.
"""
from __future__ import annotations

import os
import shlex
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
# backend/outreach -> backend -> the skill folder
SKILL_DIR = PACKAGE_DIR.parents[1]
TEMPLATES_DIR = PACKAGE_DIR / "templates"
DEFAULT_PORT = 8765
DEFAULT_HOME = Path.home() / "b2b-outreach"


@dataclass(frozen=True)
class Settings:
    home: Path
    campaigns_dir: Path
    data_dir: Path
    db_url: str
    frontend_dist: Path
    presets_dir: Path
    quotes_dir: Path
    quote_script: Path

    @property
    def db_path(self) -> Path | None:
        prefix = "sqlite:///"
        return Path(self.db_url[len(prefix):]) if self.db_url.startswith(prefix) else None


def _path(var: str, default: Path) -> Path:
    return Path(os.environ.get(var) or default).expanduser().resolve()


@lru_cache
def get_settings() -> Settings:
    home = _path("OUTREACH_HOME", DEFAULT_HOME)
    data = _path("OUTREACH_DATA_DIR", home / "data")
    return Settings(
        home=home,
        campaigns_dir=_path("OUTREACH_CAMPAIGNS_DIR", home / "campaigns"),
        data_dir=data,
        db_url=os.environ.get("OUTREACH_DB_URL") or f"sqlite:///{data / 'outreach.db'}",
        frontend_dist=_path("OUTREACH_FRONTEND_DIST", SKILL_DIR / "web"),
        presets_dir=_path("OUTREACH_PRESETS_DIR", SKILL_DIR / "presets"),
        # 报价单: runs written by the 1688-sourcing skill, and its quote command (a sibling skill folder
        # in the plugin, in ~/.agents/skills and in this repository).
        quotes_dir=_path("OUTREACH_QUOTES_DIR", home / "quotes"),
        quote_script=_path("OUTREACH_QUOTE_SCRIPT", SKILL_DIR.parent / "1688-sourcing" / "scripts" / "quote.py"),
    )


def launcher() -> str:
    """How to run this command line, for the hints it prints (the skill's scripts/outreach)."""
    path = os.environ.get("OUTREACH_LAUNCHER") or str(SKILL_DIR / "scripts" / "outreach")
    return shlex.quote(path)
