"""Backend finto, in memoria: serve per i test."""

from __future__ import annotations

from datetime import datetime

from ..clock import Clock


class FakeBackend:
    """Tiene le luci in memoria e registra ogni chiamata ricevuta."""

    def __init__(self, on: set[str] | None = None, clock: Clock | None = None) -> None:
        self._on: dict[str, bool] = {entity_id: True for entity_id in (on or set())}
        self._clock = clock
        # Ogni chiamata: (ora, "on" oppure "off", entity_id, brightness)
        self.calls: list[tuple[datetime | None, str, str, int | None]] = []

    def _time(self) -> datetime | None:
        return self._clock.now() if self._clock is not None else None

    def is_on(self, entity_id: str) -> bool:
        return self._on.get(entity_id, False)

    def turn_on(self, entity_id: str, brightness: int | None = None) -> None:
        self.calls.append((self._time(), "on", entity_id, brightness))
        self._on[entity_id] = True

    def turn_off(self, entity_id: str) -> None:
        self.calls.append((self._time(), "off", entity_id, None))
        self._on[entity_id] = False
