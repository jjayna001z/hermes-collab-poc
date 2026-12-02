"""Static checks for F-02, F-12, F-13, F-03: docker-compose.yml, sandbox, app DB and init script.

These run in CI without Docker. The live checks are in deploy/scripts/smoke_test.py.
"""

import base64
import importlib.util
import re
import shutil
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = ROOT / "deploy" / "docker-compose.yml"
TENANTS = ("dev", "admin", "owner")
HOST_PORTS = {"dev": "8642", "admin": "8643", "owner": "8644"}


@pytest.fixture(scope="module")
def compose():
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def hermes(compose, tenant):
    return compose["services"][f"hermes-{tenant}"]


def test_three_hermes_services(compose):
    names = {n for n in compose["services"] if n.startswith("hermes-")}
    assert names == {f"hermes-{t}" for t in TENANTS}


def test_each_tenant_has_its_own_network(compose):
    # net-<room>: Hermes and its sandbox · link-<room>: Hermes and the backend (F-05)
    for t in TENANTS:
        assert hermes(compose, t)["networks"] == [f"net-{t}", f"link-{t}"]


def members(compose, network):
    return {name for name, svc in compose["services"].items() if network in svc.get("networks", [])}


def test_link_network_holds_only_the_rooms_hermes_and_the_backend(compose):
    for t in TENANTS:
        assert members(compose, f"link-{t}") == {f"hermes-{t}", "api"}
        assert f"link-{t}" in compose["networks"]


def test_backend_never_joins_a_room_network(compose):
    # on net-<room> the backend would be reachable from the agent's sandbox
    for t in TENANTS:
        assert members(compose, f"net-{t}") >= {f"hermes-{t}", f"sandbox-{t}"}
        assert "api" not in members(compose, f"net-{t}")


def test_each_tenant_has_its_own_named_volume(compose):
    for t in TENANTS:
        data = [v for v in hermes(compose, t)["volumes"] if v.endswith(":/opt/data")]
        assert data == [f"hermes-{t}-data:/opt/data"]
        assert f"hermes-{t}-data" in compose["volumes"]


def test_seed_copies_tenant_files_into_its_own_volume(compose):
    for t in TENANTS:
        seed = compose["services"][f"seed-{t}"]
        assert seed["volumes"] == [f"./data/{t}:/seed:ro", f"hermes-{t}-data:/data"]
        assert seed["network_mode"] == "none"
        script = seed["command"][-1]
        assert "chown 10000:10000" in script and "chmod 600 /data/.env" in script


def test_hermes_waits_for_its_seed_and_sandbox(compose):
    for t in TENANTS:
        dep = hermes(compose, t)["depends_on"]
        assert dep == {
            f"seed-{t}": {"condition": "service_completed_successfully"},
            f"sandbox-{t}": {"condition": "service_started"},
        }


def test_ports_bound_to_localhost_only(compose):
    for t in TENANTS:
        assert hermes(compose, t)["ports"] == [f"127.0.0.1:{HOST_PORTS[t]}:8642"]


def test_api_server_enabled_without_hardcoded_key(compose):
    for t in TENANTS:
        env = hermes(compose, t)["environment"]
        assert env["API_SERVER_ENABLED"] == "true"
        assert env["API_SERVER_HOST"] == "0.0.0.0"
        assert "API_SERVER_KEY" not in env


def test_no_claude_credentials_mounted():
    # F-13: Hermes gets ANTHROPIC_TOKEN from its .env; no Claude Code credential file
    text = COMPOSE.read_text(encoding="utf-8")
    assert ".credentials.json" not in text
    assert "CLAUDE_CREDENTIALS_PATH" not in text


def test_ollama_only_in_qwen_profile(compose):
    assert compose["services"]["ollama"]["profiles"] == ["qwen"]


def test_compose_file_has_no_secrets():
    text = COMPOSE.read_text(encoding="utf-8")
    assert not re.search(r"(sk-ant-|ghp_|API_SERVER_KEY\s*[:=]\s*\S)", text)


def test_tenant_templates_exist():
    for t in TENANTS:
        folder = ROOT / "deploy" / "hermes" / t
        assert (folder / "config.yaml").is_file()
        assert "API_SERVER_KEY=change-me" in (folder / ".env.example").read_text(encoding="utf-8")


# --- sandbox (F-13) -----------------------------------------------------------


def sandbox(compose, tenant):
    return compose["services"][f"sandbox-{tenant}"]


def test_three_sandbox_services(compose):
    names = {n for n in compose["services"] if n.startswith("sandbox-")}
    assert names == {f"sandbox-{t}" for t in TENANTS}


def test_sandbox_sees_no_hermes_secrets(compose):
    for t in TENANTS:
        volumes = sandbox(compose, t)["volumes"]
        assert volumes == [
            f"./data/{t}/ssh/id_ed25519.pub:/seed/id_ed25519.pub:ro",
            f"sandbox-{t}-home:/home/agent",
            f"sandbox-{t}-keys:/etc/ssh/keys",
        ]
        joined = " ".join(volumes)
        assert "/opt/data" not in joined
        assert ".credentials.json" not in joined
        assert "ssh/id_ed25519:" not in joined  # private key stays with Hermes


def test_sandbox_is_private_to_its_tenant(compose):
    for t in TENANTS:
        box = sandbox(compose, t)
        assert box["networks"] == [f"net-{t}"]
        assert box["hostname"] == f"sandbox-{t}"
        assert "ports" not in box
        assert "no-new-privileges:true" in box["security_opt"]


def test_seed_gives_hermes_the_private_key(compose):
    for t in TENANTS:
        script = compose["services"][f"seed-{t}"]["command"][-1]
        assert "cp /seed/ssh/id_ed25519 /data/ssh/id_ed25519" in script
        assert "chmod 600 /data/ssh/id_ed25519" in script


def test_tenant_config_runs_terminal_in_own_sandbox():
    for t in TENANTS:
        path = ROOT / "deploy" / "hermes" / t / "config.yaml"
        terminal = yaml.safe_load(path.read_text(encoding="utf-8"))["terminal"]
        assert terminal["backend"] == "ssh"
        assert terminal["ssh_host"] == f"sandbox-{t}"
        assert terminal["ssh_user"] == "agent"
        assert terminal["ssh_key"] == "/opt/data/ssh/id_ed25519"


class StrictLoader(yaml.SafeLoader):
    """Reads YAML like Hermes does: a key that appears twice is an error, not "last one wins"."""


def _mapping_without_duplicates(loader, node, deep=False):
    keys = [loader.construct_object(key, deep=deep) for key, _ in node.value]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    if duplicates:
        raise yaml.constructor.ConstructorError(
            None, None, f"duplicate keys {duplicates}", node.start_mark
        )
    return loader.construct_mapping(node, deep=deep)


StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping_without_duplicates
)


def test_tenant_configs_have_no_duplicate_keys():
    # Hermes cannot parse a config with a repeated key and silently falls back to
    # the local terminal, which would put the agent next to the room's secrets.
    for t in TENANTS:
        path = ROOT / "deploy" / "hermes" / t / "config.yaml"
        yaml.load(path.read_text(encoding="utf-8"), Loader=StrictLoader)


def test_sandbox_sshd_allows_keys_only():
    path = ROOT / "deploy" / "sandbox" / "sshd_config"
    assert b"\r" not in path.read_bytes(), "sshd_config must use LF line endings"
    settings = dict(
        line.split(None, 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    )
    assert settings["PasswordAuthentication"] == "no"
    assert settings["PermitRootLogin"] == "no"
    assert settings["AllowUsers"] == "agent"
    assert settings["AllowTcpForwarding"] == "no"


# --- app database (F-03) -----------------------------------------------------


def test_db_service_is_private_to_the_app(compose):
    db = compose["services"]["db"]
    assert db["image"].startswith("postgres:")
    assert db["ports"] == ["127.0.0.1:5432:5432"]
    assert db["networks"] == ["net-app"]
    assert db["volumes"] == ["postgres-data:/var/lib/postgresql/data"]
    assert "postgres-data" in compose["volumes"]


def test_db_password_comes_from_env(compose):
    env = compose["services"]["db"]["environment"]
    assert env["POSTGRES_PASSWORD"].startswith("${POSTGRES_PASSWORD")


def test_db_has_healthcheck(compose):
    assert "pg_isready" in " ".join(compose["services"]["db"]["healthcheck"]["test"])


def test_tenants_cannot_reach_db(compose):
    # no shared network in either direction: the DB holds every room's data
    db_networks = set(compose["services"]["db"]["networks"])
    for t in TENANTS:
        for box in (hermes(compose, t), sandbox(compose, t)):
            assert not db_networks & set(box["networks"])


def test_api_tools_only_reach_the_app_network(compose):
    tools = compose["services"]["api-tools"]
    assert tools["profiles"] == ["tools"]  # not started by `up`
    assert tools["networks"] == ["net-app"]
    assert "ports" not in tools
    assert tools["depends_on"] == {"db": {"condition": "service_healthy"}}


def test_api_tools_database_url_comes_from_env(compose):
    url = compose["services"]["api-tools"]["environment"]["DATABASE_URL"]
    assert url.startswith("postgresql+psycopg://")
    assert "${POSTGRES_PASSWORD" in url and "@db:5432/" in url


def test_api_is_private_to_the_app(compose):
    api = compose["services"]["api"]
    assert "profiles" not in api  # started by `up`
    assert api["ports"] == ["127.0.0.1:8000:8000"]
    assert api["networks"] == ["net-app", "link-dev", "link-admin", "link-owner"]
    assert api["depends_on"] == {"db": {"condition": "service_healthy"}}
    assert api["image"] == compose["services"]["api-tools"]["image"]


def test_api_migrates_then_runs_the_app_factory(compose):
    command = " ".join(compose["services"]["api"]["command"])
    assert command.index("alembic upgrade head") < command.index("uvicorn")
    assert "app.main:create_app --factory" in command
    assert "/health" in " ".join(compose["services"]["api"]["healthcheck"]["test"])


def test_api_database_url_comes_from_env(compose):
    assert (
        compose["services"]["api"]["environment"]["DATABASE_URL"]
        == compose["services"]["api-tools"]["environment"]["DATABASE_URL"]
    )


def test_web_is_private_to_the_app(compose):
    web = compose["services"]["web"]
    assert "profiles" not in web  # started by `up`
    assert web["ports"] == ["127.0.0.1:3000:3000"]
    assert web["networks"] == ["net-app"]
    assert web["depends_on"] == {"api": {"condition": "service_healthy"}}


def test_web_sends_api_calls_to_the_backend(compose):
    env = compose["services"]["web"]["environment"]
    assert env["API_INTERNAL_URL"] == "${API_INTERNAL_URL:-http://api:8000}"


def test_web_never_gets_hermes_keys_or_app_secrets(compose):
    # the browser must never hold a Hermes key (AGENTS.md), so the web container gets none either
    web = compose["services"]["web"]
    assert "env_file" not in web
    env = " ".join(f"{k}={v}" for k, v in web["environment"].items())
    for word in ("HERMES_", "_KEY", "PASSWORD", "TOKEN", "DATABASE_URL"):
        assert word not in env
    # only apps/web is mounted, never the repo root that holds .env
    assert "../apps/web:/app" in web["volumes"]
    assert not any(v.startswith("..:") for v in web["volumes"])


def test_web_keeps_node_modules_in_a_volume(compose):
    volumes = compose["services"]["web"]["volumes"]
    assert "web-node-modules:/app/node_modules" in volumes
    assert "web-node-modules" in compose["volumes"]


# --- init_tenants.py ---------------------------------------------------------


def load_init_module():
    path = ROOT / "deploy" / "scripts" / "init_tenants.py"
    spec = importlib.util.spec_from_file_location("init_tenants", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def repo(tmp_path):
    shutil.copytree(ROOT / "deploy" / "hermes", tmp_path / "deploy" / "hermes")
    shutil.copyfile(ROOT / ".env.example", tmp_path / ".env.example")
    return tmp_path


def test_init_generates_distinct_keys(repo):
    mod = load_init_module()
    keys = mod.init(repo)
    assert set(keys) == set(TENANTS)
    assert len(set(keys.values())) == len(TENANTS)
    for t, key in keys.items():
        assert len(key) >= 8 and not key.startswith("change-me")
        env = mod.read_env(repo / "deploy" / "data" / t / ".env")
        assert env["API_SERVER_KEY"] == key
        assert (repo / "deploy" / "data" / t / "TENANT").read_text().strip() == t


def test_init_syncs_root_env(repo):
    mod = load_init_module()
    keys = mod.init(repo)
    root_env = mod.read_env(repo / ".env")
    for t, key in keys.items():
        assert root_env[f"HERMES_{t.upper()}_KEY"] == key


def test_init_is_idempotent(repo):
    mod = load_init_module()
    first = mod.init(repo)
    config = repo / "deploy" / "data" / "dev" / "config.yaml"
    config.write_text("# edited by hand\n", encoding="utf-8")
    second = mod.init(repo)
    assert first == second
    assert config.read_text(encoding="utf-8") == "# edited by hand\n"


def test_init_copies_claude_token_to_every_tenant(repo):
    mod = load_init_module()
    mod.init(repo)  # root .env still has the change-me placeholder
    for t in TENANTS:
        assert "ANTHROPIC_TOKEN" not in mod.read_env(repo / "deploy" / "data" / t / ".env")

    mod.set_env_value(repo / ".env", "ANTHROPIC_TOKEN", "sk-ant-oat01-fake-for-tests")
    mod.init(repo)
    for t in TENANTS:
        env = mod.read_env(repo / "deploy" / "data" / t / ".env")
        assert env["ANTHROPIC_TOKEN"] == "sk-ant-oat01-fake-for-tests"


def test_init_updates_claude_token_when_it_changes(repo):
    mod = load_init_module()
    mod.set_env_value(repo / ".env", "ANTHROPIC_TOKEN", "sk-ant-oat01-old")
    mod.init(repo)
    mod.set_env_value(repo / ".env", "ANTHROPIC_TOKEN", "sk-ant-oat01-new")
    mod.init(repo)
    env = mod.read_env(repo / "deploy" / "data" / "dev" / ".env")
    assert env["ANTHROPIC_TOKEN"] == "sk-ant-oat01-new"


def test_init_creates_one_ssh_key_pair_per_tenant(repo):
    mod = load_init_module()
    mod.init(repo)
    publics = set()
    for t in TENANTS:
        ssh = repo / "deploy" / "data" / t / "ssh"
        assert (ssh / "id_ed25519").is_file()
        public = (ssh / "id_ed25519.pub").read_text(encoding="utf-8").strip()
        assert public.startswith("ssh-ed25519 ") and public.endswith(f"hermes-{t}")
        publics.add(public)
    assert len(publics) == len(TENANTS)


def test_init_keeps_existing_ssh_key(repo):
    mod = load_init_module()
    mod.init(repo)
    public = repo / "deploy" / "data" / "dev" / "ssh" / "id_ed25519.pub"
    first = public.read_text(encoding="utf-8")
    mod.init(repo)
    assert public.read_text(encoding="utf-8") == first


def test_init_fills_app_secrets(repo):
    mod = load_init_module()
    mod.init(repo)
    env = mod.read_env(repo / ".env")
    for name in mod.APP_SECRETS:
        assert env[name] and not env[name].startswith("change-me")
    assert len(base64.urlsafe_b64decode(env["APP_ENCRYPTION_KEY"])) == 32
    password = env["POSTGRES_PASSWORD"]
    assert env["DATABASE_URL"] == (
        f"postgresql+psycopg://hermes:{password}@127.0.0.1:5432/hermes_collab"
    )


def test_init_keeps_app_secrets(repo):
    mod = load_init_module()
    mod.init(repo)
    first = mod.read_env(repo / ".env")
    mod.init(repo)
    second = mod.read_env(repo / ".env")
    for name in (*mod.APP_SECRETS, "DATABASE_URL"):
        assert first[name] == second[name]


def test_init_respects_a_hand_picked_db_password(repo):
    mod = load_init_module()
    mod.set_env_value(repo / ".env", "POSTGRES_PASSWORD", "p@ss:word")
    mod.init(repo)
    env = mod.read_env(repo / ".env")
    assert env["POSTGRES_PASSWORD"] == "p@ss:word"
    assert "hermes:p%40ss%3Aword@127.0.0.1" in env["DATABASE_URL"]
