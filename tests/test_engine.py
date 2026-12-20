from __future__ import annotations

import pytest

from presence_sim.backends.base import BackendError
from presence_sim.backends.fake import FakeBackend
from presence_sim.engine import Simulator
from presence_sim.state import StateStore
from tests.helpers import FakeClock, at, make_config

ALL_LAMPS = ("light.soggiorno", "light.cucina", "light.camera")


def build(config, backend, clock, store):
    lines: list[str] = []
    simulator = Simulator(config, backend, clock, store, out=lines.append)
    return simulator, lines


def test_full_evening_turns_all_lamps_on_and_off(tmp_path):
    config = make_config()
    clock = FakeClock(at(17, 0))
    backend = FakeBackend(clock=clock)
    store = StateStore(tmp_path / "state")
    simulator, lines = build(config, backend, clock, store)

    assert simulator.run() is True

    # Ogni lampada è stata accesa e poi spenta, e alla fine sono tutte spente.
    for entity_id in ALL_LAMPS:
        actions = [call[1] for call in backend.calls if call[2] == entity_id]
        assert actions == ["on", "off"]
        assert not backend.is_on(entity_id)

    # Tutte le azioni cadono nella finestra serale; la prima accensione dopo le 18:01.
    for moment, _action, _entity, _brightness in backend.calls:
        assert at(18, 0) <= moment <= at(23, 0)
    on_moments = [call[0] for call in backend.calls if call[1] == "on"]
    assert min(on_moments) >= at(18, 1)

    # Il file di stato e il flag di stop vengono puliti alla fine.
    assert store.read_state() is None
    assert not store.stop_path.exists()
    assert any("accendo" in line for line in lines)
    assert any("Serata completata" in line for line in lines)


def test_already_on_lamps_are_not_touched(tmp_path):
    config = make_config()
    clock = FakeClock(at(17, 0))
    backend = FakeBackend(on={"light.cucina"}, clock=clock)
    store = StateStore(tmp_path / "state")
    simulator, lines = build(config, backend, clock, store)

    assert simulator.run() is True

    assert backend.is_on("light.cucina")
    assert all(call[2] != "light.cucina" for call in backend.calls)
    assert any("già accesa" in line for line in lines)


class StopOnFirstOn(FakeBackend):
    """Chiede lo stop appena la simulazione accende la prima luce."""

    def __init__(self, store, clock, on=None):
        super().__init__(on=on, clock=clock)
        self._store = store

    def turn_on(self, entity_id, brightness=None):
        super().turn_on(entity_id, brightness)
        self._store.request_stop()


def test_stop_restores_initial_state(tmp_path):
    config = make_config()
    clock = FakeClock(at(17, 0))
    store = StateStore(tmp_path / "state")
    backend = StopOnFirstOn(store, clock)
    simulator, lines = build(config, backend, clock, store)

    assert simulator.run() is False

    # La luce accesa dalla simulazione viene spenta subito; le altre non si accendono.
    assert not any(backend.is_on(entity_id) for entity_id in ALL_LAMPS)
    assert len([call for call in backend.calls if call[1] == "on"]) == 1
    assert len([call for call in backend.calls if call[1] == "off"]) == 1
    assert clock.current < at(23, 0)
    assert any("Richiesta di stop" in line for line in lines)
    assert store.read_state() is None
    assert not store.stop_path.exists()


def test_stop_keeps_initially_on_lamps_on(tmp_path):
    config = make_config()
    clock = FakeClock(at(17, 0))
    store = StateStore(tmp_path / "state")
    backend = StopOnFirstOn(store, clock, on={"light.cucina"})
    simulator, _lines = build(config, backend, clock, store)

    assert simulator.run() is False

    assert backend.is_on("light.cucina")
    assert not backend.is_on("light.soggiorno")
    assert not backend.is_on("light.camera")


def test_started_after_bedtime_does_nothing(tmp_path):
    config = make_config()
    clock = FakeClock(at(23, 30))
    backend = FakeBackend(clock=clock)
    store = StateStore(tmp_path / "state")
    simulator, lines = build(config, backend, clock, store)

    assert simulator.run() is True
    assert backend.calls == []
    assert any("finestra" in line.lower() for line in lines)
    assert store.read_state() is None


def test_all_lamps_already_on_does_nothing(tmp_path):
    config = make_config()
    clock = FakeClock(at(17, 0))
    backend = FakeBackend(on=set(ALL_LAMPS), clock=clock)
    store = StateStore(tmp_path / "state")
    simulator, lines = build(config, backend, clock, store)

    assert simulator.run() is True
    assert backend.calls == []
    assert any("già accese" in line for line in lines)


class BrokenReadBackend(FakeBackend):
    def is_on(self, entity_id):
        raise BackendError("Home Assistant non è raggiungibile")


def test_backend_error_at_start_is_raised_and_state_is_cleared(tmp_path):
    config = make_config()
    clock = FakeClock(at(17, 0))
    store = StateStore(tmp_path / "state")
    simulator, _lines = build(config, BrokenReadBackend(), clock, store)

    with pytest.raises(BackendError):
        simulator.run()
    assert store.read_state() is None
    assert not store.stop_path.exists()


class FailOneOn(FakeBackend):
    def turn_on(self, entity_id, brightness=None):
        if entity_id == "light.cucina":
            raise BackendError("timeout")
        super().turn_on(entity_id, brightness)


def test_turn_on_error_does_not_stop_the_evening(tmp_path):
    config = make_config()
    clock = FakeClock(at(17, 0))
    backend = FailOneOn(clock=clock)
    store = StateStore(tmp_path / "state")
    simulator, lines = build(config, backend, clock, store)

    assert simulator.run() is True
    assert not any(backend.is_on(entity_id) for entity_id in ALL_LAMPS)
    assert any("ERRORE" in line for line in lines)
    off_entities = {call[2] for call in backend.calls if call[1] == "off"}
    assert "light.cucina" not in off_entities  # non è mai stata accesa


def test_state_file_shows_progress_while_running(tmp_path):
    config = make_config()
    clock = FakeClock(at(17, 0))
    backend = FakeBackend(clock=clock)
    store = StateStore(tmp_path / "state")
    simulator, _lines = build(config, backend, clock, store)

    snapshots = []

    def snapshot_on_minute(fake_clock):
        if fake_clock.current.second == 0:
            state = store.read_state()
            if state is not None:
                snapshots.append(state)

    clock.on_sleep = snapshot_on_minute
    assert simulator.run() is True

    assert snapshots
    assert all(state["events_total"] == 6 for state in snapshots)
    assert any(
        state["events_done"] >= 1 and state["next_event"] is not None for state in snapshots
    )
    assert any(state["lamps_on"] for state in snapshots)
