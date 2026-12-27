# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Task spec 14: silkscreen-only footprints stay where the designer drew them, unlocked; parts are staged as before."""
from pathlib import Path

import pytest

from haslambench import cli, prepare, tools

FIXTURE = Path(__file__).parent / "fixtures" / "given_copper.kicad_pcb"
POSE = "(at 140.5 115.25 90)"


def _have(fn):
    try:
        return bool(fn())
    except Exception:  # noqa: BLE001 - not installed
        return False


def _fp(ref, layers, k, locked=False):
    shapes = "".join(f'''
    (fp_line (start -0.5 {j / 10}) (end 0.5 {j / 10}) (stroke (width 0.1) (type solid)) (layer "{ly}")
      (uuid "00000000-0000-4000-8{k}{j}0-000000000001"))''' for j, ly in enumerate(layers))
    return f'''
  (footprint "Any:{ref}" {"(locked yes)" if locked else ""} (layer "F.Cu") (uuid "00000000-0000-4000-8{k}90-000000000001") {POSE}
    (property "Reference" "{ref}" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "00000000-0000-4000-8{k}91-000000000001"))
    (property "Value" "" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "00000000-0000-4000-8{k}92-000000000001")){shapes}
  )'''


def _task(tmp_path, name, extra):
    d = tmp_path / "src" / name
    d.mkdir(parents=True)
    t = FIXTURE.read_text().rstrip().replace('(25 "Edge.Cuts" user)', '(25 "Edge.Cuts" user)\n\t\t(5 "F.SilkS" user "F.Silkscreen")\n'
                                             '\t\t(1 "F.Mask" user)\n\t\t(35 "F.Fab" user)', 1)
    assert t.endswith(")")
    (d / "board.kicad_pcb").write_text(t[:-1] + extra + "\n)\n")
    (entry, fetched), = cli._local_boards(tmp_path / "src", "board.kicad_pcb", [name])
    rec = prepare.prepare_board(entry, fetched, tmp_path / "tasks", kinds=("route", "place", "place-fixed"))
    return rec, {k: tmp_path / "tasks" / name / k / "input" / "board.kicad_pcb" for k in ("route", "place", "place-fixed")}


def _poses(p):
    return {r["ref"]: r for r in tools.run_ops("stats", p)["placement"]}


@pytest.mark.skipif(not _have(tools.kicad_python), reason="KiCad 10 not installed")
def test_artwork_stays_and_parts_are_staged(tmp_path):
    rec0, plain = _task(tmp_path, "plain", "")
    rec, got = _task(tmp_path, "art", _fp("ART", ["F.SilkS"], 1) + _fp("MODULE", ["F.SilkS", "F.Fab"], 5) + _fp("BODY", ["F.Fab"], 2)
                     + _fp("CUT", ["F.SilkS", "F.CrtYd"], 3) + _fp("COIL", ["F.SilkS", "F.Mask"], 4))
    for kind in ("place", "place-fixed"):
        at, was = _poses(got[kind]), _poses(plain[kind])
        assert (at["ART"]["x"], at["ART"]["y"], at["ART"]["rot"], at["ART"]["locked"]) == (140.5, 115.25, 90.0, False), kind
        assert all(at[r]["x"] != 140.5 for r in ("BODY", "MODULE", "CUT", "COIL")), kind
        assert rec["tasks"][kind]["artwork"] == 1 and "artwork" not in rec0["tasks"][kind]
        assert rec["tasks"][kind]["movable"] == rec0["tasks"][kind]["movable"] + 4
        assert set(was) <= set(at)


@pytest.mark.skipif(not _have(tools.kicad_python), reason="KiCad 10 not installed")
def test_artwork_does_not_shift_where_the_parts_are_staged(tmp_path):
    _, plain = _task(tmp_path, "plain", "")
    _, got = _task(tmp_path, "art", _fp("ART", ["F.SilkS"], 1))
    for kind in ("place", "place-fixed"):
        at = _poses(got[kind])
        assert at.pop("ART")["x"] == 140.5
        assert at == _poses(plain[kind])
    assert _poses(got["route"])["ART"]["x"] == 140.5
