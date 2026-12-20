"""Collegamento a Home Assistant tramite la sua API REST."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .base import BackendError


class HomeAssistantBackend:
    """Accende e spegne le luci di Home Assistant tramite l'API REST."""

    def __init__(self, base_url: str, token: str, timeout: float = 10.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }
        request = urllib.request.Request(
            self._base_url + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise BackendError(
                    "Home Assistant ha rifiutato il token (HA_TOKEN). Controllalo."
                ) from exc
            if exc.code == 404:
                raise BackendError(
                    f"Home Assistant non trova {path}. Controlla che l'entità esista."
                ) from exc
            raise BackendError(
                f"Home Assistant ha risposto con errore {exc.code} a {method} {path}."
            ) from exc
        except OSError as exc:
            reason = getattr(exc, "reason", exc)
            raise BackendError(
                f"Home Assistant non è raggiungibile su {self._base_url}: {reason}"
            ) from exc
        if not body:
            return None
        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise BackendError(
                f"Risposta non valida da Home Assistant per {method} {path}."
            ) from exc

    def is_on(self, entity_id: str) -> bool:
        safe_id = urllib.parse.quote(entity_id)
        state = self._request("GET", f"/api/states/{safe_id}")
        if not isinstance(state, dict):
            raise BackendError(f"Home Assistant non ha restituito lo stato di {entity_id}.")
        return state.get("state") == "on"

    def turn_on(self, entity_id: str, brightness: int | None = None) -> None:
        payload: dict[str, Any] = {"entity_id": entity_id}
        if brightness is not None:
            payload["brightness"] = brightness
        self._request("POST", "/api/services/light/turn_on", payload)

    def turn_off(self, entity_id: str) -> None:
        self._request("POST", "/api/services/light/turn_off", {"entity_id": entity_id})
