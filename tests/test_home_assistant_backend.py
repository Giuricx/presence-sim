from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from presence_sim.backends.base import BackendError
from presence_sim.backends.home_assistant import HomeAssistantBackend


class StubHomeAssistant:
    """Finto server HTTP di Home Assistant: registra le richieste e risponde."""

    def __init__(self):
        self.requests: list[dict] = []
        self.responses: dict[tuple[str, str], tuple[int, dict]] = {}
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def _handle(self, method: str) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode("utf-8") if length else ""
                stub.requests.append(
                    {
                        "method": method,
                        "path": self.path,
                        "auth": self.headers.get("Authorization"),
                        "payload": json.loads(body) if body else None,
                    }
                )
                status, data = stub.responses.get((method, self.path), (200, {}))
                encoded = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def do_GET(self) -> None:
                self._handle("GET")

            def do_POST(self) -> None:
                self._handle("POST")

            def log_message(self, *args) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    @property
    def url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"


@pytest.fixture
def stub():
    with StubHomeAssistant() as server:
        yield server


def test_is_on_reads_the_state(stub):
    stub.responses[("GET", "/api/states/light.salotto")] = (
        200,
        {"entity_id": "light.salotto", "state": "on"},
    )
    stub.responses[("GET", "/api/states/light.cucina")] = (
        200,
        {"entity_id": "light.cucina", "state": "off"},
    )
    backend = HomeAssistantBackend(stub.url, "token-segreto")

    assert backend.is_on("light.salotto") is True
    assert backend.is_on("light.cucina") is False
    assert stub.requests[0]["auth"] == "Bearer token-segreto"


def test_turn_on_sends_entity_and_brightness(stub):
    backend = HomeAssistantBackend(stub.url, "token-segreto")
    backend.turn_on("light.salotto", 120)
    backend.turn_on("light.cucina")

    first, second = stub.requests
    assert first["method"] == "POST"
    assert first["path"] == "/api/services/light/turn_on"
    assert first["payload"] == {"entity_id": "light.salotto", "brightness": 120}
    assert second["payload"] == {"entity_id": "light.cucina"}


def test_turn_off_sends_the_entity(stub):
    backend = HomeAssistantBackend(stub.url, "token-segreto")
    backend.turn_off("light.salotto")
    request = stub.requests[0]
    assert request["path"] == "/api/services/light/turn_off"
    assert request["payload"] == {"entity_id": "light.salotto"}


def test_rejected_token_gives_a_clear_error(stub):
    stub.responses[("GET", "/api/states/light.salotto")] = (401, {"message": "Unauthorized"})
    backend = HomeAssistantBackend(stub.url, "sbagliato")
    with pytest.raises(BackendError, match="token"):
        backend.is_on("light.salotto")


def test_missing_entity_gives_a_clear_error(stub):
    stub.responses[("GET", "/api/states/light.inesistente")] = (
        404,
        {"message": "Entity not found."},
    )
    backend = HomeAssistantBackend(stub.url, "token-segreto")
    with pytest.raises(BackendError, match="non trova"):
        backend.is_on("light.inesistente")
