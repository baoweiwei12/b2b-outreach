"""Bring the database schema up to date (alembic upgrade head), only when it is behind."""
from __future__ import annotations

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from .errors import OutreachError


def alembic_config(engine: Engine) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", "outreach:migrations")
    cfg.set_main_option("sqlalchemy.url", engine.url.render_as_string(hide_password=False))
    return cfg


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def head_revision(engine: Engine) -> str | None:
    return ScriptDirectory.from_config(alembic_config(engine)).get_current_head()


def ensure_db(engine: Engine) -> bool:
    """Upgrade to head if needed; return True when something was applied.

    A database already upgraded by a newer version of this tool is left alone, with a clear message."""
    current = current_revision(engine)
    if current == head_revision(engine):
        return False
    if current is not None and not _known(engine, current):
        raise OutreachError(
            f"the database was upgraded by a newer version of b2b-outreach (revision {current}); "
            "update this skill (b2b-outreach 更新到最新版) before using it again")
    cfg = alembic_config(engine)
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    return True


def _known(engine: Engine, revision: str) -> bool:
    try:
        return ScriptDirectory.from_config(alembic_config(engine)).get_revision(revision) is not None
    except Exception:
        return False

