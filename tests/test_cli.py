from __future__ import annotations

from presence_sim.cli import cmd_plan, format_status, main
from tests.helpers import at

MINIMAL_TOML = """
[home_assistant]
url = "http://homeassistant.local:8123"

[home]
latitude = 45.4642
longitude = 9.19
timezone = "Europe/Rome"
bedtime = "23:30"

[[rooms]]
name = "soggiorno"
[[rooms.lamps]]
entity_id = "light.salotto"

[[rooms]]
name = "cucina"
[[rooms.lamps]]
entity_id = "light.cucina"

[[rooms]]
name = "camera"
[[rooms.lamps]]
entity_id = "light.camera"
"""


def write_config(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(MINIMAL_TOML, encoding="utf-8")
    return path


def test_status_without_state(tmp_path, capsys):
    code = main(["--state-dir", str(tmp_path / "state"), "status"])
    assert code == 0
    assert "Nessuna simulazione in corso" in capsys.readouterr().out


def test_stop_without_state(tmp_path, capsys):
    code = main(["--state-dir", str(tmp_path / "state"), "stop"])
    assert code == 0
    assert "Nessuna simulazione in corso" in capsys.readouterr().out


def test_start_without_token_is_an_error(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("HA_TOKEN", raising=False)
    config_path = write_config(tmp_path)
    code = main(["--state-dir", str(tmp_path / "state"), "start", "-c", str(config_path)])
    assert code == 2
    captured = capsys.readouterr()
    assert "HA_TOKEN" in captured.err
    assert not (tmp_path / "state" / "state.json").exists()


def test_plan_command_prints_the_evening(tmp_path, capsys):
    config_path = write_config(tmp_path)
    code = cmd_plan(str(config_path), now=at(17, 0))
    assert code == 0
    out = capsys.readouterr().out
    assert "Anteprima" in out
    assert out.count("accendo") == 3
    assert out.count("spengo") == 3
    for room in ("soggiorno", "cucina", "camera"):
        assert room in out


def test_plan_command_after_bedtime(tmp_path, capsys):
    config_path = write_config(tmp_path)
    code = cmd_plan(str(config_path), now=at(23, 45))
    assert code == 0
    assert "Nessun evento" in capsys.readouterr().out


def test_status_shows_next_action_and_lamps_on():
    state = {
        "started_at": at(17, 0).isoformat(),
        "window_start": at(18, 0).isoformat(),
        "bedtime": at(23, 0).isoformat(),
        "events_total": 6,
        "events_done": 2,
        "next_event": {
            "at": at(20, 15).isoformat(),
            "action": "off",
            "room": "cucina",
            "lamps": ["light.cucina"],
        },
        "lamps_on": ["light.soggiorno"],
    }
    text = format_status(state)
    assert "Simulazione in corso" in text
    assert "18:00" in text and "23:00" in text
    assert "20:15 spegni cucina" in text
    assert "light.soggiorno" in text
    assert "2/6" in text


def test_status_ignores_stale_state(tmp_path, capsys):
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    (state_dir / "state.json").write_text(
        '{"updated_at": "2000-01-01T00:00:00+00:00", "events_total": 6}', encoding="utf-8"
    )
    code = main(["--state-dir", str(state_dir), "status"])
    assert code == 0
    assert "Nessuna simulazione in corso" in capsys.readouterr().out
