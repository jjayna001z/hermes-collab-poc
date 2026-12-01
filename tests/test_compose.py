"""Static checks for F-02: deploy/docker-compose.yml and the tenant init script.

These run in CI without Docker. The live checks are in deploy/scripts/smoke_test.py.
"""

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
    for t in TENANTS:
        assert hermes(compose, t)["networks"] == [f"net-{t}"]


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


def test_hermes_waits_for_its_seed(compose):
    for t in TENANTS:
        dep = hermes(compose, t)["depends_on"]
        assert dep == {f"seed-{t}": {"condition": "service_completed_successfully"}}


def test_ports_bound_to_localhost_only(compose):
    for t in TENANTS:
        assert hermes(compose, t)["ports"] == [f"127.0.0.1:{HOST_PORTS[t]}:8642"]


def test_api_server_enabled_without_hardcoded_key(compose):
    for t in TENANTS:
        env = hermes(compose, t)["environment"]
        assert env["API_SERVER_ENABLED"] == "true"
        assert env["API_SERVER_HOST"] == "0.0.0.0"
        assert "API_SERVER_KEY" not in env


def test_claude_credentials_mounted_read_only(compose):
    for t in TENANTS:
        creds = [v for v in hermes(compose, t)["volumes"] if ".credentials.json" in v]
        assert len(creds) == 1 and creds[0].endswith(":ro")
        assert creds[0].startswith("${CLAUDE_CREDENTIALS_PATH")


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


def test_init_generates_distinct_keys(repo, tmp_path):
    mod = load_init_module()
    keys = mod.init(repo, home=tmp_path / "nohome")
    assert set(keys) == set(TENANTS)
    assert len(set(keys.values())) == len(TENANTS)
    for t, key in keys.items():
        assert len(key) >= 8 and not key.startswith("change-me")
        env = mod.read_env(repo / "deploy" / "data" / t / ".env")
        assert env["API_SERVER_KEY"] == key
        assert (repo / "deploy" / "data" / t / "TENANT").read_text().strip() == t


def test_init_syncs_root_env(repo, tmp_path):
    mod = load_init_module()
    keys = mod.init(repo, home=tmp_path / "nohome")
    root_env = mod.read_env(repo / ".env")
    for t, key in keys.items():
        assert root_env[f"HERMES_{t.upper()}_KEY"] == key


def test_init_is_idempotent(repo, tmp_path):
    mod = load_init_module()
    first = mod.init(repo, home=tmp_path / "nohome")
    config = repo / "deploy" / "data" / "dev" / "config.yaml"
    config.write_text("# edited by hand\n", encoding="utf-8")
    second = mod.init(repo, home=tmp_path / "nohome")
    assert first == second
    assert config.read_text(encoding="utf-8") == "# edited by hand\n"


def test_init_finds_claude_credentials(repo, tmp_path):
    mod = load_init_module()
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / ".credentials.json").write_text("{}", encoding="utf-8")
    mod.init(repo, home=home)
    path = mod.read_env(repo / ".env")["CLAUDE_CREDENTIALS_PATH"]
    assert path.endswith("/.claude/.credentials.json")
    assert "\\" not in path
