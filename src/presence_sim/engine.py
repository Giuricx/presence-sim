"""Motore della simulazione: esegue gli eventi della serata e ripristina le luci."""

from __future__ import annotations

import os
import random
import time as _time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from .backends.base import BackendError, LightBackend
from .clock import Clock
from .models import Config, Lamp
from .planner import ACTION_ON, Event, evening_bounds, plan_evening
from .state import StateStore

WAIT_SLICE_SECONDS = 0.5
HEARTBEAT_SECONDS = 2.0


class Simulator:
    """Esegue una serata di simulazione: accende e spegne le luci, poi le rimette a posto."""

    def __init__(
        self,
        config: Config,
        backend: LightBackend,
        clock: Clock,
        store: StateStore,
        out: Callable[[str], None] = print,
    ) -> None:
        self.config = config
        self.backend = backend
        self.clock = clock
        self.store = store
        self.rng = random.Random(config.seed)
        self.out = out
        self._lamps: dict[str, Lamp] = {
            lamp.entity_id: lamp for room in config.rooms for lamp in room.lamps
        }
        self._started_at = ""
        self._window: tuple[datetime, datetime] | None = None
        self._events: list[Event] = []
        self._done = 0
        self._turned_on: list[str] = []
        self._last_heartbeat = 0.0

    def run(self) -> bool:
        """Esegue la simulazione.

        Ritorna True se la serata è stata completata, False se è stata fermata prima.
        """
        local_tz = self.config.home.timezone
        now = self.clock.now().astimezone(local_tz)
        self.store.prepare_start()
        try:
            return self._run_loop(now)
        except KeyboardInterrupt:
            self._restore()
            self.out("Simulazione interrotta. Luci riportate allo stato iniziale.")
            return False
        finally:
            self.store.clear_state()
            self.store.clear_stop()

    def _run_loop(self, now: datetime) -> bool:
        available = self._find_available_lamps()
        start, bedtime = evening_bounds(self.config.home, now)
        self._window = (max(start, now), bedtime)
        self._started_at = now.isoformat(timespec="seconds")
        self._events = plan_evening(self.config, now, self.rng, available)

        if not self._events:
            if not available:
                self.out("Tutte le luci sono già accese: non c'è niente da simulare.")
            else:
                self.out("La finestra serale è già finita: nessuna luce da simulare stasera.")
            return True

        self.out(f"Simulazione avviata. Finestra serale: {start:%H:%M}-{bedtime:%H:%M}.")
        for index, event in enumerate(self._events):
            self._done = index
            self._write_state()
            if not self._wait_until(event.at):
                self.out("Richiesta di stop ricevuta.")
                self._restore()
                return False
            self._apply(event)
            self._done = index + 1
        self._restore()
        self._write_state()
        self.out("Serata completata: tutte le luci della simulazione sono spente.")
        return True

    def _find_available_lamps(self) -> set[str]:
        available: set[str] = set()
        for entity_id, lamp in self._lamps.items():
            if self.backend.is_on(entity_id):
                self.out(f"Lampada già accesa, non la tocco: {lamp.name} ({entity_id}).")
            else:
                available.add(entity_id)
        return available

    def _apply(self, event: Event) -> None:
        stamp = event.at.strftime("%H:%M")
        if event.action == ACTION_ON:
            for lamp in event.lamps:
                try:
                    self.backend.turn_on(lamp.entity_id, lamp.brightness)
                except BackendError as exc:
                    self.out(f"{stamp} ERRORE accensione {lamp.name}: {exc}")
                    continue
                self._turned_on.append(lamp.entity_id)
            self.out(f"{stamp} accendo: {event.room}")
        else:
            for lamp in event.lamps:
                # Spegne solo le luci accese dalla simulazione: le altre non si toccano.
                if lamp.entity_id not in self._turned_on:
                    continue
                try:
                    self.backend.turn_off(lamp.entity_id)
                except BackendError as exc:
                    self.out(f"{stamp} ERRORE spegnimento {lamp.name}: {exc}")
                    continue
                self._turned_on.remove(lamp.entity_id)
            self.out(f"{stamp} spengo: {event.room}")

    def _restore(self) -> None:
        """Spegne solo le luci accese dalla simulazione; le altre restano come erano."""
        for entity_id in list(self._turned_on):
            lamp = self._lamps[entity_id]
            try:
                self.backend.turn_off(entity_id)
            except BackendError as exc:
                self.out(f"ERRORE spegnimento {lamp.name}: {exc}")
                continue
            self._turned_on.remove(entity_id)

    def _wait_until(self, target: datetime) -> bool:
        """Aspetta fino a target, controllando ogni mezzo secondo la richiesta di stop."""
        self._last_heartbeat = _time.monotonic()
        while True:
            if self.store.stop_requested():
                return False
            remaining = (target - self.clock.now()).total_seconds()
            if remaining <= 0:
                return True
            self.clock.sleep(min(remaining, WAIT_SLICE_SECONDS))
            current = _time.monotonic()
            if current - self._last_heartbeat >= HEARTBEAT_SECONDS:
                self._last_heartbeat = current
                self._write_state()

    def _write_state(self) -> None:
        next_event = self._events[self._done] if self._done < len(self._events) else None
        payload: dict[str, Any] = {
            "pid": os.getpid(),
            "started_at": self._started_at,
            "window_start": self._window[0].isoformat(timespec="seconds") if self._window else None,
            "bedtime": self._window[1].isoformat(timespec="seconds") if self._window else None,
            "events_total": len(self._events),
            "events_done": self._done,
            "next_event": _event_summary(next_event) if next_event is not None else None,
            "lamps_on": list(self._turned_on),
        }
        self.store.write_state(payload)


def _event_summary(event: Event) -> dict[str, Any]:
    return {
        "at": event.at.isoformat(timespec="seconds"),
        "action": event.action,
        "room": event.room,
        "lamps": [lamp.entity_id for lamp in event.lamps],
    }
