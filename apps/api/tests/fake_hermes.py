"""A pretend Hermes for the tests (F-05): no container, no model, no quota.

It answers the handful of Hermes API calls the backend makes and writes down every request,
so a test can check which room's Hermes was called and with which key.
"""

from __future__ import annotations

import json

import httpx2


def hermes_key(slug: str) -> str:
    """The plain Hermes key seed gives a room in the tests (see conftest.seeded_url)."""
    return f"test-key-{slug}"


def sse(event: dict, seq: int) -> bytes:
    """One server-sent event in Hermes's wire format."""
    return f"id: {seq}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n".encode()


class FakeHermes:
    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.sessions: dict[str, list[dict]] = {}
        self.events: dict[str, list[bytes]] = {}
        self.down = False  # True: every call fails as if the container were stopped

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def calls(self, method: str, path_start: str) -> list[httpx2.Request]:
        return [
            r for r in self.requests if r.method == method and r.url.path.startswith(path_start)
        ]

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if self.down:
            raise httpx2.ConnectError("connection refused", request=request)
        self.requests.append(request)
        room = request.url.host.removeprefix("hermes-")  # hermes-dev -> dev
        path = request.url.path
        if request.method == "POST" and path == "/api/sessions":
            session_id = f"{room}-session-{len(self.sessions) + 1}"
            self.sessions[session_id] = []
            return httpx2.Response(
                201, json={"object": "hermes.session", "session": {"id": session_id}}
            )
        if (
            request.method == "GET"
            and path.startswith("/api/sessions/")
            and path.endswith("/messages")
        ):
            session_id = path.split("/")[3]
            if session_id not in self.sessions:
                return httpx2.Response(
                    404, json={"error": {"message": f"Session not found: {session_id}"}}
                )
            return httpx2.Response(200, json={"object": "list", "data": self.sessions[session_id]})
        if request.method == "POST" and path == "/v1/runs":
            body = json.loads(request.content)
            run_id = f"run_{room}_{len(self.events) + 1}"
            answer = f"สวัสดีจาก hermes-{room}"
            self.sessions[body["session_id"]] += [
                {"role": "user", "content": body["input"], "timestamp": 1.0},
                # a tool step and an empty assistant step, as a real turn may have
                {"role": "assistant", "content": "", "tool_calls": [{"id": "call_1"}]},
                {"role": "tool", "content": "sandbox-dev", "tool_call_id": "call_1"},
                {"role": "assistant", "content": answer, "timestamp": 2.0},
            ]
            self.events[run_id] = [
                sse({"event": "message.delta", "run_id": run_id, "delta": part}, n)
                for n, part in enumerate(["สวัสดี", "จาก ", f"hermes-{room}"])
            ] + [sse({"event": "run.completed", "run_id": run_id, "output": answer}, 3)]
            return httpx2.Response(
                202, json={"run_id": run_id, "status": "started", "replayed": False}
            )
        if request.method == "GET" and path.startswith("/v1/runs/") and path.endswith("/events"):
            run_id = path.split("/")[3]
            if run_id not in self.events:
                return httpx2.Response(404, json={"error": {"message": "Run not found"}})
            return httpx2.Response(
                200,
                headers={"Content-Type": "text/event-stream"},
                content=iter(self.events[run_id]),  # a stream, sent piece by piece
            )
        return httpx2.Response(404, json={"error": {"message": "Not found"}})
