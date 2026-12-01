"""Repo-level checks for F-01: the factory's ground rules stay in place."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_PATHS = [
    "AGENTS.md",
    "specs/PRODUCT.md",
    "specs/TECH.md",
    ".env.example",
    ".gitignore",
    ".github/workflows/ci.yml",
    "apps/web",
    "apps/api",
    "services/board-mcp",
    "deploy/hermes/dev",
    "deploy/hermes/admin",
    "deploy/hermes/owner",
]

REQUIRED_ENV_KEYS = [
    "DATABASE_URL",
    "APP_SECRET_KEY",
    "APP_ENCRYPTION_KEY",
    "HERMES_DEV_URL",
    "HERMES_DEV_KEY",
    "HERMES_ADMIN_URL",
    "HERMES_ADMIN_KEY",
    "HERMES_OWNER_URL",
    "HERMES_OWNER_KEY",
    "BOARD_MCP_URL",
]


def test_required_paths_exist():
    missing = [p for p in REQUIRED_PATHS if not (ROOT / p).exists()]
    assert not missing, f"missing: {missing}"


def test_env_example_has_required_keys():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    keys = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", text, flags=re.MULTILINE))
    missing = [k for k in REQUIRED_ENV_KEYS if k not in keys]
    assert not missing, f".env.example is missing: {missing}"


def test_env_example_has_no_real_secrets():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for line in text.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.endswith(("_KEY", "_PASSWORD", "_TOKEN")):
            assert value.startswith("change-me"), f"{key} must be a placeholder"


def test_gitignore_blocks_secrets():
    lines = {
        line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    }
    for pattern in [".env", "deploy/hermes/*/.env", ".credentials.json"]:
        assert pattern in lines, f".gitignore must contain {pattern!r}"
    assert "!.env.example" in lines, ".env.example must stay committed"


def test_ci_has_required_jobs():
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    for job in ["lint", "test", "secret-scan"]:
        assert re.search(rf"^  {re.escape(job)}:", ci, flags=re.MULTILINE), f"CI job {job!r}"


def test_agents_md_documents_test_command():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "python -m pytest" in text
    assert "python -m ruff check ." in text
