"""Controlli sui file dell'estensione Home Assistant (HACS)."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "presence_sim"


def load_json(relative_path: str):
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def key_tree(value):
    if isinstance(value, dict):
        return {key: key_tree(item) for key, item in value.items()}
    return None


def test_manifest_and_hacs_files():
    manifest = load_json("custom_components/presence_sim/manifest.json")
    assert manifest["domain"] == "presence_sim"
    assert manifest["config_flow"] is True
    assert manifest["requirements"] == []

    hacs = load_json("hacs.json")
    assert hacs["name"] == "Presence Sim"

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["version"] == manifest["version"]

    import presence_sim

    assert presence_sim.__version__ == manifest["version"]


def test_integration_has_required_files():
    for name in ("__init__.py", "config_flow.py", "const.py", "manager.py", "switch.py"):
        assert (INTEGRATION / name).is_file()
    strings = load_json("custom_components/presence_sim/strings.json")
    for section in ("config", "options", "entity"):
        assert section in strings


def test_italian_translation_has_all_keys():
    base = load_json("custom_components/presence_sim/strings.json")
    italian = load_json("custom_components/presence_sim/translations/it.json")
    assert key_tree(italian) == key_tree(base)
