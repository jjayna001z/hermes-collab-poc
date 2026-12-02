"""Settings for the backend, read from the environment first, then from the root .env file."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = REPO_ROOT / ".env"
PLACEHOLDER = "change-me"


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def setting(name: str, env_file: Path = ENV_FILE) -> str:
    """Return one setting, or stop with a clear message while it is missing or a placeholder."""
    value = os.environ.get(name) or read_env_file(env_file).get(name, "")
    if not value or value.startswith(PLACEHOLDER):
        raise RuntimeError(f"{name} is not set. Run: python deploy/scripts/init_tenants.py")
    return value
