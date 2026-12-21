"""Interfaccia a riga di comando: presence-sim start | stop | status | plan."""

from __future__ import annotations

import argparse
import os
import random
import signal
import sys
import time as _time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from .backends.base import BackendError
from .backends.home_assistant import HomeAssistantBackend
from .clock import SystemClock
from .config import ConfigError, load_config
from .engine import Simulator
from .planner import ACTION_ON, evening_bounds, plan_evening
from .state import StateStore, default_state_dir, is_state_stale

DEFAULT_CONFIG = "config.toml"
TOKEN_ENV = "HA_TOKEN"
STOP_TIMEOUT_SECONDS = 5.0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="presence-sim",
        description="Simulazione di presenza: luci credibili quando non sei a casa.",
    )
    parser.add_argument(
        "--state-dir", help="Cartella per i file di stato (default: ~/.presence-sim)."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    start = commands.add_parser("start", help="Avvia la simulazione per la serata di oggi.")
    _add_config_argument(start)
    commands.add_parser("stop", help="Ferma la simulazione e riporta le luci allo stato iniziale.")
    commands.add_parser("status", help="Mostra se la simulazione è in corso e cosa farà dopo.")
    plan = commands.add_parser(
        "plan", help="Mostra la serata che verrebbe simulata, senza toccare le luci."
    )
    _add_config_argument(plan)
    return parser


def _add_config_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-c",
        "--config",
        default=DEFAULT_CONFIG,
        help=f"File di configurazione (default: {DEFAULT_CONFIG}).",
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    state_dir = Path(args.state_dir).expanduser() if args.state_dir else default_state_dir()
    store = StateStore(state_dir)
    try:
        if args.command == "start":
            return cmd_start(store, args.config)
        if args.command == "stop":
            return cmd_stop(store)
        if args.command == "status":
            return cmd_status(store)
        return cmd_plan(args.config)
    except ConfigError as exc:
        print(f"Errore di configurazione: {exc}", file=sys.stderr)
        return 2
    except BackendError as exc:
        print(f"Errore: {exc}", file=sys.stderr)
        return 1


def cmd_start(store: StateStore, config_path: str) -> int:
    config = load_config(config_path)
    token = os.environ.get(TOKEN_ENV, "").strip()
    if not token:
        raise ConfigError(
            f"Manca il token di Home Assistant. Imposta la variabile d'ambiente {TOKEN_ENV}."
        )
    current = store.read_state()
    if current is not None and not is_state_stale(current):
        print(
            'C\'è già una simulazione in corso. Usa prima "presence-sim stop".',
            file=sys.stderr,
        )
        return 1
    _install_sigterm_handler()
    backend = HomeAssistantBackend(config.home_assistant_url, token)
    simulator = Simulator(config, backend, SystemClock(), store)
    simulator.run()
    return 0


def cmd_stop(store: StateStore) -> int:
    state = store.read_state()
    if state is None or is_state_stale(state):
        store.clear_state()
        store.clear_stop()
        print("Nessuna simulazione in corso.")
        return 0
    store.request_stop()
    deadline = _time.monotonic() + STOP_TIMEOUT_SECONDS
    while _time.monotonic() < deadline:
        if store.read_state() is None:
            print("Simulazione fermata. Luci riportate allo stato iniziale.")
            return 0
        _time.sleep(0.1)
    print("Richiesta di stop inviata, ma la simulazione non ha risposto in tempo.", file=sys.stderr)
    return 1


def cmd_status(store: StateStore) -> int:
    state = store.read_state()
    if state is None or is_state_stale(state):
        print("Nessuna simulazione in corso.")
        return 0
    print(format_status(state))
    return 0


def cmd_plan(config_path: str, now: datetime | None = None) -> int:
    config = load_config(config_path)
    current = now or datetime.now(config.home.timezone)
    start, bedtime = evening_bounds(config.home, current)
    events = plan_evening(config, current, random.Random(config.seed))
    print(
        f"Anteprima della serata (presuppone tutte le luci spente). "
        f"Finestra: {start:%H:%M}-{bedtime:%H:%M}."
    )
    if not events:
        print("Nessun evento: la finestra serale è già finita.")
        return 0
    for event in events:
        verb = "accendo" if event.action == ACTION_ON else "spengo"
        lamps = ", ".join(lamp.name for lamp in event.lamps)
        print(f"{event.at:%H:%M} {verb} {event.room} ({lamps})")
    return 0


def format_status(state: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"Simulazione in corso (avviata: {_format_timestamp(state.get('started_at'))}).")
    lines.append(
        f"Finestra serale: {_format_timestamp(state.get('window_start'))} - "
        f"{_format_timestamp(state.get('bedtime'))}."
    )
    lines.append(f"Azioni completate: {state.get('events_done')}/{state.get('events_total')}.")
    next_event = state.get("next_event")
    if isinstance(next_event, dict):
        verb = "accendi" if next_event.get("action") == ACTION_ON else "spegni"
        at = _format_timestamp(next_event.get("at"))
        lines.append(f"Prossima azione: {at} {verb} {next_event.get('room')}.")
    else:
        lines.append("Prossima azione: nessuna, la serata è quasi finita.")
    lamps = state.get("lamps_on") or []
    if lamps:
        names = ", ".join(str(item) for item in lamps)
        lines.append(f"Luci accese dalla simulazione: {names}.")
    else:
        lines.append("Nessuna luce accesa dalla simulazione in questo momento.")
    return "\n".join(lines)


def _format_timestamp(value: Any) -> str:
    if not isinstance(value, str):
        return "?"
    try:
        return datetime.fromisoformat(value).strftime("%H:%M")
    except ValueError:
        return "?"


def _install_sigterm_handler() -> None:
    """Trasforma SIGTERM in KeyboardInterrupt, così le luci vengono rimesse a posto."""

    def _handler(signum: int, frame: Any) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _handler)
