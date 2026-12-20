"""Interfaccia comune per i backend delle luci."""

from __future__ import annotations

from typing import Protocol


class BackendError(RuntimeError):
    """Errore di comunicazione con il sistema che controlla le luci."""


class LightBackend(Protocol):
    def is_on(self, entity_id: str) -> bool:
        """Dice se la lampada è accesa adesso."""
        ...

    def turn_on(self, entity_id: str, brightness: int | None = None) -> None:
        """Accende la lampada (con una luminosità, se indicata)."""
        ...

    def turn_off(self, entity_id: str) -> None:
        """Spegne la lampada."""
        ...
