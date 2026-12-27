# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Task spec 13: the pin types and names of the board's schematic are in every task input."""
import json
import re
import shutil
from pathlib import Path

import pytest

from haslambench import cli, prepare, tools

FIXTURE = Path(__file__).parent / "fixtures" / "given_copper.kicad_pcb"


def _have(fn):
    try:
        return bool(fn())
    except Exception:  # noqa: BLE001 - not installed
        return False


def _task(tmp_path, name, pins):
    d = tmp_path / "src" / name
    d.mkdir(parents=True)
    # an import: no pad carries a pin type or name
    (d / "board.kicad_pcb").write_text(re.sub(r'\s*\((?:pintype|pinfunction) "[^"]*"\)', "", FIXTURE.read_text()))
    if pins is not None:
        (d / "pintypes.json").write_text(json.dumps(dict(refs=pins)))
    (entry, fetched), = cli._local_boards(tmp_path / "src", "board.kicad_pcb", [name])
    rec = prepare.prepare_board(entry, fetched, tmp_path / "tasks", kinds=("route", "place-fixed"))
    return rec, {k: (tmp_path / "tasks" / name / k / "input" / "board.kicad_pcb").read_text() for k in ("route", "place-fixed")}


pytestmark = pytest.mark.skipif(not _have(tools.kicad_python), reason="KiCad 10 not installed")


def test_the_schematics_pins_are_in_the_input(tmp_path):
    rec, bare = _task(tmp_path, "bare", None)
    assert "schematic_pins" not in rec and not any("(pintype" in t for t in bare.values())
    rec, got = _task(tmp_path, "pins", {"U1": {"1": dict(type="power_in", name="VIN"), "99": dict(type="input", name="X")}})
    assert rec["schematic_pins"]["pads"] >= 1 and rec["schematic_pins"]["unmatched"] == ["U1"]
    for k, t in got.items():   # the only difference between the two tasks
        assert '(pintype "power_in")' in t and '(pinfunction "VIN")' in t, k
        assert re.sub(r'\s*\((?:pintype|pinfunction) "[^"]*"\)', "", t) == bare[k]
    shutil.rmtree(tmp_path / "src" / "pins")
    rec, same = _task(tmp_path, "none", {"R99": {"1": dict(type="input", name="A")}})
    assert rec["schematic_pins"]["pads"] == 0 and same == bare   # nothing to write: the files of the task without
