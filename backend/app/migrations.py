from __future__ import annotations

import sys
from pathlib import Path

from alembic.config import Config

from alembic import command

from .config import Settings

BACKEND_DIR = Path(__file__).resolve().parents[1]


def run_migrations(settings: Settings) -> None:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(alembic_cfg, "head")
