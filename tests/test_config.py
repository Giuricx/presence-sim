from __future__ import annotations

from datetime import time
from pathlib import Path

import pytest

from presence_sim.config import ConfigError, load_config, parse_config

EXAMPLE_CONFIG = Path(__file__).resolve().parents[1] / "config.example.toml"


def minimal_data():
    """Configurazione minima: 3 lampade, una per stanza."""
    return {
        "home_assistant": {"url": "http://homeassistant.local:8123"},
        "home": {
            "latitude": 45.4642,
            "longitude": 9.19,
            "timezone": "Europe/Rome",
            "bedtime": "23:30",
        },
        "rooms": [
            {"name": "salotto", "lamps": [{"entity_id": "light.salotto"}]},
            {"name": "cucina", "lamps": [{"entity_id": "light.cucina"}]},
            {"name": "camera", "lamps": [{"entity_id": "light.camera"}]},
        ],
    }


def test_minimal_config_with_three_lamps():
    config = parse_config(minimal_data())
    assert config.home_assistant_url == "http://homeassistant.local:8123"
    assert config.home.evening_start is None  # default: tramonto
    assert config.home.bedtime == time(23, 30)
    assert len(config.rooms) == 3
    room = config.rooms[0]
    assert room.name == "salotto"
    assert room.min_on_minutes == 30
    assert room.max_on_minutes == 90
    lamp = room.lamps[0]
    assert lamp.entity_id == "light.salotto"
    assert lamp.name == "salotto"  # nome ricavato dall'entity_id
    assert lamp.brightness is None
    assert config.seed is None


def test_room_options_and_explicit_evening_start():
    data = minimal_data()
    data["home"]["evening_start"] = "18:30"
    data["rooms"][0]["min_on_minutes"] = 45
    data["rooms"][0]["max_on_minutes"] = 120
    data["rooms"][0]["lamps"][0]["name"] = "Divano"
    data["rooms"][0]["lamps"][0]["brightness"] = 180
    data["seed"] = 123
    config = parse_config(data)
    assert config.home.evening_start == time(18, 30)
    assert config.rooms[0].min_on_minutes == 45
    assert config.rooms[0].max_on_minutes == 120
    assert config.rooms[0].lamps[0].name == "Divano"
    assert config.rooms[0].lamps[0].brightness == 180
    assert config.seed == 123


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda d: d.pop("home_assistant"), "home_assistant"),
        (lambda d: d["home_assistant"].update(url=""), "url"),
        (lambda d: d.pop("home"), "home"),
        (lambda d: d["home"].update(latitude=100), "latitude"),
        (lambda d: d["home"].update(longitude="est"), "longitude"),
        (lambda d: d["home"].update(timezone="Marte/Olympus"), "Fuso orario"),
        (lambda d: d["home"].update(bedtime="25:00"), "bedtime"),
        (lambda d: d["home"].pop("bedtime"), "bedtime"),
        (lambda d: d["home"].update(evening_start="sera"), "evening_start"),
        (lambda d: d.update(rooms=[]), "rooms"),
        (lambda d: d["rooms"][0].update(min_on_minutes=100, max_on_minutes=50), "max_on_minutes"),
        (lambda d: d["rooms"][0].update(min_on_minutes=0), "min_on_minutes"),
        (lambda d: d["rooms"][1].update(name="salotto"), "duplicata"),
        (lambda d: d["rooms"][1].update(lamps=[]), "lampada"),
        (lambda d: d["rooms"][1]["lamps"][0].update(entity_id="switch.cucina"), "light."),
        (lambda d: d["rooms"][1]["lamps"][0].update(entity_id="light.salotto"), "duplicata"),
        (lambda d: d["rooms"][1]["lamps"][0].update(brightness=300), "brightness"),
        (lambda d: d.update(seed="abc"), "seed"),
    ],
)
def test_invalid_config_is_rejected(mutate, expected):
    data = minimal_data()
    mutate(data)
    with pytest.raises(ConfigError) as error:
        parse_config(data)
    assert expected.lower() in str(error.value).lower()


def test_load_config_reports_missing_file(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "non-esiste.toml")


def test_load_config_reports_invalid_toml(tmp_path):
    path = tmp_path / "rotto.toml"
    path.write_text("[home\nbedtime = ", encoding="utf-8")
    with pytest.raises(ConfigError) as error:
        load_config(path)
    assert "TOML" in str(error.value)


def test_example_config_file_is_valid():
    config = load_config(EXAMPLE_CONFIG)
    assert len(config.rooms) == 3
    assert sum(len(room.lamps) for room in config.rooms) == 4
    assert config.home.evening_start is None
