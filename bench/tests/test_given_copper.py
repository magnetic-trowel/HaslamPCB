# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a task gives (task spec 12): prepare strips the copper pours and copper graphics on a net, and keeps rule
areas, keepouts, net-less copper, copper on a net no pad carries and antenna radiator copper (kicad_scripts/antenna_rules.py).

fixtures/given_copper.kicad_pcb: a chip antenna AE1 fed from U1 on Net-(AE1-Pad1), an RF output /RF_OUT to a U.FL
connector J1, and one of each kind of board copper (uuids: c* radiators, d* stripped, b* given)."""
import shutil
from pathlib import Path

import pytest

from haslambench import tools
from haslambench.kicad_scripts import antenna_rules as ar

FIXTURE = Path(__file__).parent / "fixtures" / "given_copper.kicad_pcb"
RADIATORS = ("c0000000-0000-0000-0000-000000000001", "c0000000-0000-0000-0000-000000000002")
STRIPPED = {"d0000000-0000-0000-0000-000000000001": "feed pour on the antenna's net (joins AE1 and U1)",
            "d0000000-0000-0000-0000-000000000002": "feed pour on /RF_OUT (joins U1 and J1)",
            "d0000000-0000-0000-0000-000000000003": "GND plane",
            "d0000000-0000-0000-0000-000000000004": "locked GND pour",
            "d0000000-0000-0000-0000-000000000005": "VCC polygon"}
GIVEN = ("b0000000-0000-0000-0000-000000000001", "b0000000-0000-0000-0000-000000000002",
         "b0000000-0000-0000-0000-000000000003", "b0000000-0000-0000-0000-000000000004",
         "b0000000-0000-0000-0000-000000000005", "b0000000-0000-0000-0000-000000000006",   # on net '-1': no pad
         "e0000000-0000-0000-0000-000000000001")
LOCKED = "d0000000-0000-0000-0000-000000000004"


# --- antenna_rules: pure Python ---

@pytest.mark.parametrize("fp,connector,want", [
    (dict(ref="AE1", lib="", name="X", value=""), False, True),
    (dict(ref="ANT2", lib="", name="X", value=""), False, True),
    (dict(ref="U6", lib="easyeda2kicad", name="ANT-SMD_L3.2-W1.6", value=""), False, True),
    (dict(ref="E1", lib="RF_Antenna", name="Johanson_2450AT18x100", value=""), False, True),
    (dict(ref="U3", lib="", name="QFN-32", value="2450AT18A100"), False, True),
    (dict(ref="J1", lib="Connector_Coaxial", name="U.FL", value="Antenna"), True, False),   # a jack radiates nothing
    (dict(ref="R1", lib="Resistor_SMD", name="R_0402", value="10k"), False, False),
    (dict(ref="U1", lib="Package_DFN_QFN", name="QFN-32", value="ANTARES"), False, False),
])
def test_antenna_part(fp, connector, want):
    assert bool(ar.antenna_part(fp, connector=connector)) is want


@pytest.mark.parametrize("net,want", [
    ("/RF_OUT", True), ("ANT", True), ("/radio/LORA_ANT", True), ("Net-(AE1-Pad1)", True), ("Net-(U5-Pad3)", False),
    ("GND", False), ("RF_GND", False), ("/ANT_GND", False), ("VCC", False), ("", False), ("MY_NET", True),
    # supply rails are DC: not by an RF word in the name, not by an antenna's pad (an active antenna's bias)
    ("3.3V_RF", False), ("/RF/+3V3", False), ("+3.3V", False), ("VBAT", False),
])
def test_rf_net(net, want):
    assert bool(ar.rf_net(net, antenna_refs={"U5x"}, antenna_nets={"MY_NET", "+3.3V"})) is want


def test_rail_names_mirror_haslam_roles():
    roles = pytest.importorskip("haslam.circuit.roles")
    for name in ("GND_NET", "PWR_NET", "NEG_PWR_NET", "RF_NET"):
        assert getattr(ar, name).pattern == getattr(roles, name).pattern, name


def test_radiator_needs_an_open_end():
    assert ar.radiator("/RF_OUT", 0) and ar.radiator("/RF_OUT", 1)
    assert not ar.radiator("/RF_OUT", 2)            # a feed line between two pads
    assert not ar.radiator("GND", 1)                # a ground pour is the method's plane


# --- the strip on a board: needs KiCad 10 ---

def _have(fn):
    try:
        fn()
        return True
    except tools.ToolError:
        return False


kicad = pytest.mark.skipif(not _have(tools.kicad_python), reason="KiCad 10 not installed")


@kicad
@pytest.mark.parametrize("keep_locked", [False, True])
def test_strip_keeps_what_is_given(tmp_path, keep_locked):
    src = tmp_path / "in.kicad_pcb"
    shutil.copy2(FIXTURE, src)
    dst = tmp_path / "out.kicad_pcb"
    res = tools.run_ops("strip-routing", src, dst, *(["--keep-locked"] if keep_locked else []))
    text = dst.read_text()
    for u, what in STRIPPED.items():
        assert (u in text) is (keep_locked and u == LOCKED), what
    for u in GIVEN + RADIATORS:
        assert u in text, u
    g = res["given_copper"]
    assert g["zones_removed"] == (3 if keep_locked else 4) and g["graphics_removed"] == 1, g
    assert [r["uuid"] for r in g["radiators_kept"]] == list(RADIATORS), g
    assert "open end" in g["radiators_kept"][0]["why"] and "AE1" in g["radiators_kept"][0]["why"]


@kicad
def test_given_copper_reports_without_saving(tmp_path):
    res = tools.run_ops("given-copper", FIXTURE)
    assert res["zones_removed"] == 4 and res["graphics_removed"] == 1 and len(res["radiators_kept"]) == 2, res


@kicad
def test_placement_strip_gives_the_same(tmp_path):
    res = tools.run_ops("strip-placement", FIXTURE, tmp_path / "out.kicad_pcb")
    text = (tmp_path / "out.kicad_pcb").read_text()
    assert all(u not in text for u in STRIPPED) and all(u in text for u in GIVEN + RADIATORS)
    assert res["given_copper"]["zones_removed"] == 4, res


@kicad
def test_human_pours_score_on_an_outline_that_does_not_close(tmp_path):
    """Edge.Cuts with a 25 um gap at a corner do not chain into an outline (GetBoardPolygonOutlines fails); KiCad
    fills and checks against the outline it infers, as it did for the human layout that qualified the board. Score
    v16 judges the human's pours by that fill: none is refused for want of an outline."""
    text = FIXTURE.read_text()
    rect = ('(gr_rect (start 100 100) (end 150 120) (stroke (width 0.1) (type solid)) (fill no) (layer "Edge.Cuts") '
            '(uuid "e0000000-0000-0000-0000-000000000001"))')
    assert rect in text
    edges = [((100, 100), (150, 100)), ((150, 100.025), (150, 120)), ((150, 120), (100, 120)), ((100, 120), (100, 100))]
    lines = "\n\t".join(f'(gr_line (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (stroke (width 0.1) (type solid)) '
                        f'(layer "Edge.Cuts") (uuid "e0000000-0000-0000-0000-00000000001{i}"))' for i, (a, b) in enumerate(edges))
    ref = tmp_path / "ref.kicad_pcb"
    ref.write_text(text.replace(rect, lines))
    inp, dst = tmp_path / "in.kicad_pcb", tmp_path / "dst.kicad_pcb"
    tools.run_ops("strip-routing", ref, inp)
    res = tools.run_ops("transplant-routing", ref, inp, dst, ref, "--zones")
    assert res["n_zone_problems"] == 0 and res["zones_added"] == 4, res
