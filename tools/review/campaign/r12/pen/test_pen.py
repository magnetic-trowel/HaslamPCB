# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline checks, no native CAD or model calls."""
import importlib.util
import json
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("pen_binds", Path(__file__).with_name("binds.py"))
binds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(binds)


def panel(path):
    inventory, pins = [], {}
    for name in ("a","b","c","d","e","f","g"):
        d = path/"data"/name
        d.mkdir(parents=True)
        inventory.append(dict(name=name,data="/nonportable/source",seeds=[8087,25229]))
        hashes = {}
        for item in ("start.kicad_pcb","human.kicad_pcb","fixed.json","loads.json",
                     "checks.json","roles.json","plan.json"):
            p=d/item
            p.write_text("fixture "+name)
            hashes[item] = binds.digest(p)
        pins[name]={"inputs":hashes}
    (path/"public.json").write_text(json.dumps(inventory))
    (path/"pins.json").write_text(json.dumps(pins))
    return inventory


def test_relocate_but_do_not_replace_board_data(tmp_path):
    panel(tmp_path)
    first=binds.cohort(tmp_path)
    assert first[0]["data"] == str(tmp_path/"data/a")
    assert len(first)==7
    (tmp_path/"data/c/start.kicad_pcb").write_text("changed")
    with pytest.raises(ValueError,match="seal mismatch"):
        binds.cohort(tmp_path)


def test_project_sidecars_are_not_implicit(tmp_path):
    panel(tmp_path)
    (tmp_path/"data/b/start.kicad_dru").write_text("new project settings")
    with pytest.raises(ValueError,match="unsealed"):
        binds.cohort(tmp_path)


def test_no_duplicate_subjects(tmp_path):
    inv=panel(tmp_path)
    inv[1]=inv[0]
    (tmp_path/"public.json").write_text(json.dumps(inv))
    with pytest.raises(ValueError,match="duplicate"):
        binds.cohort(tmp_path)
