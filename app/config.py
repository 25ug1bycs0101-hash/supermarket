"""Configuration loader for environment variables and .env settings."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ADMIN_SECRET_CODE = "ADMIN123"


def _read_env_value(key: str, env_path: Path) -> str | None:
    """Read a key=value entry from a simple .env file without extra libraries."""
    if not env_path.exists():
        return None
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key:
            return v.strip().strip('"').strip("'")
    return None


def get_admin_secret_code() -> str:
    """Return ADMIN_SECRET_CODE from environment or .env (default: ADMIN123)."""
    env_val = os.environ.get("ADMIN_SECRET_CODE")
    if env_val is not None and env_val.strip():
        return env_val.strip()

    file_val = _read_env_value("ADMIN_SECRET_CODE", BASE_DIR / ".env")
    if file_val:
        return file_val

    return DEFAULT_ADMIN_SECRET_CODE
