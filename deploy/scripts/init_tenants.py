"""Prepare per-tenant Hermes data folders and API keys (F-02).

Run from the repo root:  python deploy/scripts/init_tenants.py

What it does (safe to run again; it never overwrites existing values):
- copies deploy/hermes/<tenant>/config.yaml and .env.example into deploy/data/<tenant>/
- generates a random API_SERVER_KEY for each tenant
- creates the root .env from .env.example if missing, and syncs HERMES_<TENANT>_KEY
- fills CLAUDE_CREDENTIALS_PATH in the root .env if the Claude Code credential file exists

It never prints keys.
"""

from __future__ import annotations

import re
import secrets
import shutil
import sys
from pathlib import Path

TENANTS = ("dev", "admin", "owner")
PLACEHOLDER = "change-me"


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Z][A-Z0-9_]*)=(.*)$", line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def set_env_value(path: Path, key: str, value: str) -> None:
    """Set KEY=value in an env file, replacing an existing line or appending one."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    pattern = re.compile(rf"^{re.escape(key)}=")
    for i, line in enumerate(lines):
        if pattern.match(line):
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def init_tenant(repo_root: Path, tenant: str) -> str:
    """Create deploy/data/<tenant>/ and return the tenant's API key."""
    template = repo_root / "deploy" / "hermes" / tenant
    data = repo_root / "deploy" / "data" / tenant
    data.mkdir(parents=True, exist_ok=True)

    config = data / "config.yaml"
    if not config.exists():
        shutil.copyfile(template / "config.yaml", config)

    env = data / ".env"
    if not env.exists():
        shutil.copyfile(template / ".env.example", env)

    key = read_env(env).get("API_SERVER_KEY", "")
    if len(key) < 8 or key.startswith(PLACEHOLDER):
        key = secrets.token_hex(32)
        set_env_value(env, "API_SERVER_KEY", key)

    marker = data / "TENANT"
    if not marker.exists():
        marker.write_text(tenant + "\n", encoding="utf-8")
    return key


def find_claude_credentials(home: Path) -> Path | None:
    path = home / ".claude" / ".credentials.json"
    return path if path.is_file() else None


def init(repo_root: Path, home: Path | None = None) -> dict[str, str]:
    """Initialise every tenant and the root .env. Returns {tenant: key}."""
    keys = {tenant: init_tenant(repo_root, tenant) for tenant in TENANTS}

    root_env = repo_root / ".env"
    if not root_env.exists():
        shutil.copyfile(repo_root / ".env.example", root_env)
    for tenant, key in keys.items():
        set_env_value(root_env, f"HERMES_{tenant.upper()}_KEY", key)

    if not read_env(root_env).get("CLAUDE_CREDENTIALS_PATH"):
        found = find_claude_credentials(home or Path.home())
        if found:
            set_env_value(root_env, "CLAUDE_CREDENTIALS_PATH", found.resolve().as_posix())
    return keys


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    init(repo_root)
    root_env = read_env(repo_root / ".env")
    print("Initialised tenants:", ", ".join(TENANTS))
    print("  data folders: deploy/data/<tenant>/ (ignored by Git)")
    print("  root .env:    HERMES_<TENANT>_KEY synced")
    if root_env.get("CLAUDE_CREDENTIALS_PATH"):
        print("  Claude credential: found, path written to .env")
    else:
        print("  Claude credential: NOT found. Log in with Claude Code first,")
        print("  or set CLAUDE_CREDENTIALS_PATH in .env by hand.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
