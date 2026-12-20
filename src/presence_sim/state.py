"""File di stato della simulazione: servono ai comandi status e stop."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATE_FILE = "state.json"
STOP_FILE = "stop.flag"
STALE_AFTER_SECONDS = 15.0


def default_state_dir() -> Path:
    override = os.environ.get("PRESENCE_SIM_STATE_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".presence-sim"


class StateStore:
    """Legge e scrive i file condivisi tra il processo della simulazione e i comandi."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        self.state_path = self.directory / STATE_FILE
        self.stop_path = self.directory / STOP_FILE

    def prepare_start(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        self.stop_path.unlink(missing_ok=True)

    def write_state(self, data: dict[str, Any]) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        payload = dict(data)
        payload["updated_at"] = _utc_now_iso()
        tmp = self.state_path.with_name(f"{STATE_FILE}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)

    def read_state(self) -> dict[str, Any] | None:
        try:
            raw = self.state_path.read_text(encoding="utf-8")
        except OSError:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    def clear_state(self) -> None:
        self.state_path.unlink(missing_ok=True)

    def request_stop(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        self.stop_path.write_text("stop", encoding="utf-8")

    def stop_requested(self) -> bool:
        return self.stop_path.exists()

    def clear_stop(self) -> None:
        self.stop_path.unlink(missing_ok=True)


def is_state_stale(state: dict[str, Any], now: datetime | None = None) -> bool:
    """True se il file di stato non viene aggiornato da troppo tempo (processo morto)."""
    updated = state.get("updated_at")
    if not isinstance(updated, str):
        return True
    try:
        stamp = datetime.fromisoformat(updated)
    except ValueError:
        return True
    if stamp.tzinfo is None:
        return True
    current = now or datetime.now(timezone.utc)
    return (current - stamp).total_seconds() > STALE_AFTER_SECONDS


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
