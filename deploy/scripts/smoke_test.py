"""Check F-02 acceptance criteria against running containers.

Run from the repo root after `docker compose ... up -d`:
    python deploy/scripts/smoke_test.py            # all checks
    python deploy/scripts/smoke_test.py --no-chat  # skip the Claude call

Exit code 0 = every check passed. Keys are read from deploy/data/<tenant>/.env and never printed.
"""

from __future__ import annotations

import argparse
import http.client
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from init_tenants import TENANTS, read_env  # noqa: E402

PORTS = {"dev": 8642, "admin": 8643, "owner": 8644}
REPO_ROOT = Path(__file__).resolve().parents[2]


def request(port: int, path: str, key: str | None = None, body: dict | None = None):
    url = f"http://127.0.0.1:{port}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body else "GET")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", "replace")
    except (urllib.error.URLError, http.client.HTTPException, OSError) as err:
        return None, f"{type(err).__name__}: {err}"


def wait_for_health(port: int, timeout: float) -> tuple[int | None, str]:
    """Poll /health until it answers 200 or the timeout runs out."""
    deadline = time.monotonic() + timeout
    status, detail = None, ""
    while time.monotonic() < deadline:
        status, detail = request(port, "/health")
        if status == 200:
            break
        time.sleep(2)
    return status, detail


def docker_exec(container: str, *cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "exec", container, *cmd], capture_output=True, text=True, timeout=60
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-chat", action="store_true", help="skip the Claude chat check")
    parser.add_argument(
        "--wait", type=float, default=90, help="seconds to wait for /health (default 90)"
    )
    args = parser.parse_args()

    keys = {
        t: read_env(REPO_ROOT / "deploy" / "data" / t / ".env").get("API_SERVER_KEY", "")
        for t in TENANTS
    }
    results: list[tuple[str, bool, str]] = []

    # 1. health (containers may need a moment after `up -d`)
    for t in TENANTS:
        status, detail = wait_for_health(PORTS[t], args.wait)
        note = f"status={status}" if status else detail[:80]
        results.append((f"1. /health {t}", status == 200, note))

    # 2. wrong key is rejected
    status, _ = request(PORTS["dev"], "/v1/models", key=keys["admin"])
    results.append(("2. dev rejects admin key", status == 401, f"status={status}"))
    status, _ = request(PORTS["dev"], "/v1/models", key=keys["dev"])
    results.append(("2. dev accepts dev key", status == 200, f"status={status}"))

    # 3. isolation: files and network
    for t in TENANTS:
        proc = docker_exec(f"hermes-{t}", "cat", "/opt/data/TENANT")
        seen = proc.stdout.strip()
        results.append((f"3. hermes-{t} sees only its own data", seen == t, f"TENANT={seen!r}"))
    probe = (
        "import urllib.request\n"
        "try:\n"
        "    urllib.request.urlopen('http://hermes-admin:8642/health', timeout=5)\n"
        "    print('REACHED')\n"
        "except Exception:\n"
        "    print('BLOCKED')\n"
    )
    proc = docker_exec("hermes-dev", "python3", "-c", probe)
    verdict = proc.stdout.strip() or f"docker exec failed (exit {proc.returncode})"
    results.append(("3. hermes-dev cannot reach hermes-admin", verdict == "BLOCKED", verdict[:80]))

        # 5. /opt/data is not writable by group or others (F-12)
    modes = {}
    for t in TENANTS:
        proc = docker_exec(f"hermes-{t}", "stat", "-c", "%a", "/opt/data")
        modes[t] = proc.stdout.strip() or "?"
    safe = all(m.isdigit() and int(m, 8) & 0o022 == 0 for m in modes.values())
    detail = " ".join(f"{t}={m}" for t, m in modes.items())
    results.append(("5. /opt/data not writable by others", safe, detail))


    # 4. chat with Claude
    if not args.no_chat:
        for t in TENANTS:
            body = {
                "model": "hermes-agent",
                "messages": [{"role": "user", "content": "Reply with the single word: pong"}],
            }
            status, text = request(PORTS[t], "/v1/chat/completions", key=keys[t], body=body)
            answer = ""
            if status == 200:
                try:
                    answer = json.loads(text)["choices"][0]["message"]["content"].strip()
                except (KeyError, IndexError, ValueError):
                    answer = ""
            results.append((f"4. chat {t}", status == 200 and bool(answer), f"status={status}"))

    width = max(len(name) for name, _, _ in results)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {detail}")
    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
