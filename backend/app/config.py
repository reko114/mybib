from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]


def _default_static_dir() -> Path:
    container_dir = Path("/app/static")
    if container_dir.is_dir():
        return container_dir
    return REPO_ROOT / "frontend" / "build"


@dataclass(frozen=True)
class Settings:
    admin_password: str
    public_url: str
    data_dir: Path
    static_dir: Path
    session_ttl_hours: int = 24 * 7
    passkey_challenge_ttl_seconds: int = 300
    fetch_timeout_seconds: float = 12.0

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'mybib.db'}"

    @property
    def origin(self) -> str:
        parts = urlsplit(self.public_url)
        return f"{parts.scheme}://{parts.netloc}"

    @property
    def rp_id(self) -> str:
        return urlsplit(self.public_url).hostname or "localhost"

    @property
    def cookie_secure(self) -> bool:
        return urlsplit(self.public_url).scheme == "https"

    @classmethod
    def from_env(cls) -> Settings:
        password = os.environ.get("MYBIB_ADMIN_PASSWORD", "")
        if not password:
            raise RuntimeError(
                "MYBIB_ADMIN_PASSWORD is not set. Configure it in the .env file "
                "(see .env.example) and restart the application."
            )
        data_dir = Path(os.environ.get("MYBIB_DATA_DIR", str(REPO_ROOT / "data"))).expanduser()
        static_dir = Path(
            os.environ.get("MYBIB_STATIC_DIR", str(_default_static_dir()))
        ).expanduser()
        return cls(
            admin_password=password,
            public_url=os.environ.get("MYBIB_PUBLIC_URL", "http://localhost:8000").rstrip("/"),
            data_dir=data_dir,
            static_dir=static_dir,
        )
