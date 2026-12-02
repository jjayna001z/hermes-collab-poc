"""Prepare per-tenant Hermes data folders, API keys and app secrets (F-02, F-13, F-03).

Run from the repo root:  python deploy/scripts/init_tenants.py

What it does (safe to run again; it never overwrites existing values):
- copies deploy/hermes/<tenant>/config.yaml and .env.example into deploy/data/<tenant>/
- generates a random API_SERVER_KEY for each tenant
- creates the root .env from .env.example if missing, and syncs HERMES_<TENANT>_KEY
- copies ANTHROPIC_TOKEN from the root .env into every tenant's .env (F-13)
- fills random app secrets in the root .env and builds DATABASE_URL from them (F-03)
- creates an SSH key pair per tenant so Hermes can reach its own sandbox (F-13)

It never prints keys.
"""

from __future__ import annotations

import base64
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

TENANTS = ("dev", "admin", "owner")
PLACEHOLDER = "change-me"
APP_SECRETS = ("POSTGRES_PASSWORD", "APP_SECRET_KEY", "APP_ENCRYPTION_KEY", "SEED_USER_PASSWORD")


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

    ensure_ssh_key(data, tenant)
    return key


def ensure_ssh_key(data: Path, tenant: str) -> Path:
    """Create data/ssh/id_ed25519 and id_ed25519.pub once. Returns the private key path."""
    ssh_dir = data / "ssh"
    private = ssh_dir / "id_ed25519"
    public = ssh_dir / "id_ed25519.pub"
    if private.is_file() and public.is_file():
        return private

    keygen = shutil.which("ssh-keygen")
    if keygen is None:
        raise RuntimeError(
            "ssh-keygen not found. On Windows enable 'OpenSSH Client' in Optional features."
        )
    ssh_dir.mkdir(parents=True, exist_ok=True)
    # a half-made pair is useless; remove it so ssh-keygen does not ask to overwrite
    private.unlink(missing_ok=True)
    public.unlink(missing_ok=True)
    subprocess.run(
        [keygen, "-q", "-t", "ed25519", "-N", "", "-C", f"hermes-{tenant}", "-f", str(private)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return private


def new_secret(name: str) -> str:
    if name == "APP_ENCRYPTION_KEY":
        # a Fernet key is 32 random bytes written as url-safe base64
        return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
    return secrets.token_urlsafe(32)


def ensure_app_secrets(root_env: Path) -> None:
    """Replace app secrets that are still placeholders, then rebuild DATABASE_URL to match."""
    env = read_env(root_env)
    for name in APP_SECRETS:
        value = env.get(name, "")
        if not value or value.startswith(PLACEHOLDER):
            set_env_value(root_env, name, new_secret(name))

    env = read_env(root_env)
    user = env.get("POSTGRES_USER") or "hermes"
    database = env.get("POSTGRES_DB") or "hermes_collab"
    password = quote(env["POSTGRES_PASSWORD"], safe="")  # a hand-picked password may contain @ or :
    url = f"postgresql+psycopg://{user}:{password}@127.0.0.1:5432/{database}"
    set_env_value(root_env, "DATABASE_URL", url)


def claude_token(root_env: Path) -> str:
    """ANTHROPIC_TOKEN from the root .env, or "" while it is missing or still a placeholder."""
    token = read_env(root_env).get("ANTHROPIC_TOKEN", "").strip()
    return "" if not token or token.startswith(PLACEHOLDER) else token


def init(repo_root: Path) -> dict[str, str]:
    """Initialise every tenant and the root .env. Returns {tenant: key}."""
    root_env = repo_root / ".env"
    if not root_env.exists():
        shutil.copyfile(repo_root / ".env.example", root_env)
    ensure_app_secrets(root_env)

    keys = {tenant: init_tenant(repo_root, tenant) for tenant in TENANTS}
    for tenant, key in keys.items():
        set_env_value(root_env, f"HERMES_{tenant.upper()}_KEY", key)

    # one token for every room; change it in the root .env and run this script again
    token = claude_token(root_env)
    if token:
        for tenant in TENANTS:
            tenant_env = repo_root / "deploy" / "data" / tenant / ".env"
            set_env_value(tenant_env, "ANTHROPIC_TOKEN", token)
    return keys


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    try:
        init(repo_root)
    except RuntimeError as exc:
        print("ERROR:", exc)
        return 1
    print("Initialised tenants:", ", ".join(TENANTS))
    print("  data folders: deploy/data/<tenant>/ (ignored by Git)")
    print("  root .env:    HERMES_<TENANT>_KEY synced")
    print("  app secrets:  set; DATABASE_URL matches POSTGRES_PASSWORD")
    print("  SSH keys:     deploy/data/<tenant>/ssh/id_ed25519(.pub)")
    if claude_token(repo_root / ".env"):
        print("  Claude token: copied to every tenant's .env")
    else:
        print("  Claude token: NOT set. Run `claude setup-token` and put the result")
        print("  in the root .env as ANTHROPIC_TOKEN=..., then run this script again.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
