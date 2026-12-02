"""Calls to one room's Hermes API server (F-05).

The backend is the only place that knows a room's URL and key: the key is decrypted here,
used in the Authorization header and never returned to the browser. Hermes errors are turned
into HermesUnavailable so nothing about Hermes's internals leaks into our responses.
"""

from __future__ import annotations

from collections.abc import Iterator
from urllib.parse import quote

import httpx2

from app.models import Tenant
from app.security import decrypt_secret

# connecting must be quick; a run's event stream may stay quiet for a while between events
# (Hermes sends a keepalive comment now and then, so 120 s without a byte means it is gone)
TIMEOUT = httpx2.Timeout(10.0)
STREAM_TIMEOUT = httpx2.Timeout(10.0, read=120.0)


class HermesUnavailable(Exception):
    """Hermes did not answer, or answered with an error."""


class Hermes:
    def __init__(
        self,
        tenant: Tenant,
        encryption_key: str,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.base_url = tenant.hermes_url.rstrip("/")
        key = decrypt_secret(tenant.hermes_key_encrypted, encryption_key)
        self._headers = {"Authorization": f"Bearer {key}"}
        self._transport = transport

    def _client(self, timeout: httpx2.Timeout = TIMEOUT) -> httpx2.Client:
        return httpx2.Client(
            base_url=self.base_url,
            headers=self._headers,
            timeout=timeout,
            transport=self._transport,
        )

    def _json(self, method: str, path: str, **kwargs) -> dict:
        try:
            with self._client() as client:
                response = client.request(method, path, **kwargs)
                response.raise_for_status()
                return response.json()
        except (httpx2.HTTPError, ValueError) as exc:
            raise HermesUnavailable(f"{method} {path}") from exc

    def create_session(self) -> str:
        """A new, empty Hermes session; returns its id."""
        return self._json("POST", "/api/sessions", json={})["session"]["id"]

    def messages(self, session_id: str) -> list[dict]:
        """Every message Hermes stored for the session, oldest first."""
        path = f"/api/sessions/{quote(session_id, safe='')}/messages"
        return self._json("GET", path, params={"order": "oldest"})["data"]

    def start_run(self, session_id: str, text: str) -> str:
        """Ask the agent to answer `text` inside the session; returns Hermes's run_id at once."""
        body = {"input": text, "session_id": session_id}
        return self._json("POST", "/v1/runs", json=body)["run_id"]

    def open_events(self, run_id: str) -> Iterator[bytes]:
        """Open the run's server-sent events and return them chunk by chunk, as they arrive.

        The connection is opened here, so a Hermes error becomes HermesUnavailable (502) before
        our own stream has started; once relaying, a dropped connection just ends the stream.
        """
        client = self._client(STREAM_TIMEOUT)
        request = client.build_request(
            "GET",
            f"/v1/runs/{quote(run_id, safe='')}/events",
            headers={"Accept": "text/event-stream"},
        )
        try:
            response = client.send(request, stream=True)
        except httpx2.HTTPError as exc:
            client.close()
            raise HermesUnavailable(f"events {run_id}") from exc
        if response.status_code != 200:
            response.close()
            client.close()
            raise HermesUnavailable(f"events {run_id}: {response.status_code}")

        def relay() -> Iterator[bytes]:
            try:
                yield from response.iter_raw()
            except httpx2.HTTPError:
                return  # Hermes went away mid-answer: end our stream too
            finally:
                response.close()
                client.close()

        return relay()
