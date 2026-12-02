"""Count the chat sessions stored in each room's Hermes (F-05).

Shows which container a chat really went to: open a new chat in room dev on the web,
run this again, and only dev's number goes up. Keys are read from deploy/data/<room>/.env
and never printed.

Run from the repo root on your machine:  python deploy/scripts/count_sessions.py
"""

from __future__ import annotations

import json
import sys

from init_tenants import read_env
from smoke_test import PORTS, REPO_ROOT, request


def main() -> int:
    for room, port in PORTS.items():
        key = read_env(REPO_ROOT / "deploy" / "data" / room / ".env").get("API_SERVER_KEY", "")
        status, text = request(port, "/api/sessions?limit=200", key=key, timeout=10)
        if status != 200:
            print(f"{room:6} cannot read sessions (status {status})")
            continue
        sessions = json.loads(text)["data"]
        latest = sessions[0]["id"] if sessions else "-"
        print(f"{room:6} {len(sessions):3} session(s)   latest: {latest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
