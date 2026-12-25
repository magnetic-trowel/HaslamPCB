# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.pour_nets: which nets a design lets be poured, and every zone writer honouring it."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from shapely.geometry import box

from haslam.intent import facts as F
from haslam.route import pour_nets as PN
from haslam.route import ref_planes as R

LAYERS = ('(0 "F.Cu" signal) (1 "In1.Cu" signal) (2 "In2.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user)')


def _zone(net, layer, uid, name="z"):
    return (f'(zone (net "{net}") (layer "{layer}") (uuid "{uid}") (name "{name}") (hatch edge 0.5) '
            '(connect_pads (clearance 0.2)) (min_thickness 0.2) (fill (thermal_gap 0.2) (thermal_bridge_width 0.3)) '
            '(polygon (pts (xy 1 1) (xy 9 1) (xy 9 9) (xy 1 9))))')


def _pads(nets):
    return "".join(f'(pad "{i + 1}" smd rect (at {2 * i} 0) (size 1 1) (layers "F.Cu" "F.Mask") (net "{n}") '
                   f'(uuid "00000000-0000-0000-0000-0000000001{i:02d}"))' for i, n in enumerate(nets))


def _board(d, name="b", zones="", nets=("GND", "+5V", "/A[0]", "/A0"), stated=None, dru=None):
    p = Path(d) / f"{name}.kicad_pcb"
    p.write_text('(kicad_pcb (version 20260206) (generator "pcbnew") (general (thickness 1.6)) (paper "A4") '
                 f'(layers {LAYERS}) (setup) '
                 '(gr_rect (start 0 0) (end 20 20) (stroke (width 0.1) (type default)) (fill no) (layer "Edge.Cuts") '
                 '(uuid "00000000-0000-0000-0000-000000000001")) '
                 '(footprint "X:Y" (layer "F.Cu") (uuid "00000000-0000-0000-0000-000000000002") (at 5 5) '
                 f'(property "Reference" "J1" (at 0 0) (layer "F.SilkS")) {_pads(nets)}) {zones})\n')
    if stated is not None:
        F.sidecar(p).write_text(json.dumps({"schema": F.SCHEMA, "terms": [],
                                            "facts": {"requirements": {"pour_nets": stated}}}))
    if dru:
        p.with_suffix(".kicad_dru").write_text("(version 1)\n" + dru)
    return p


def test_a_board_that_states_nothing_has_no_limit(tmp_path):
    pn = PN.for_board(_board(tmp_path))
    assert not pn.limited and pn.allows("+5V", "In2.Cu") and pn.allows("GND")


def test_the_intent_list_is_complete_and_brackets_are_literal(tmp_path):
    pn = PN.for_board(_board(tmp_path, stated=["GND", "/A[0]"]))
    assert pn.allows("GND", "F.Cu") and pn.allows("/A[0]")
    assert not pn.allows("+5V", "F.Cu") and not pn.allows("/A0")
    assert "pour_nets" in pn.why_not("+5V")
    assert PN.for_board(_board(tmp_path, "w", stated=["+*", "GN?"])).allows("+5V")
    assert not PN.for_board(_board(tmp_path, "none", stated=[])).allows("GND")


def test_the_projects_disallow_zone_rule_is_read_per_layer(tmp_path):
    pn = PN.for_board(_board(tmp_path, dru='(rule "gnd only" (condition "A.NetName != \'GND\'") '
                                           '(constraint disallow zone))\n'))
    assert pn.allows("GND", "F.Cu") and not pn.allows("+5V", "F.Cu") and not pn.allows("+5V")
    pn = PN.for_board(_board(tmp_path, "l", dru='(rule "no inner" (layer "In2.Cu") (constraint disallow zone))\n'))
    assert not pn.allows("+5V", "In2.Cu") and pn.allows("+5V", "F.Cu") and pn.allows("+5V")
    # a rule on other items is no limit on pours
    assert not PN.for_board(_board(tmp_path, "t", dru='(rule "t" (constraint disallow track))\n')).limited


@pytest.mark.parametrize("bad", ["GND", [1], [""], {"GND": True}])
def test_check_facts_names_a_wrong_form(bad):
    with pytest.raises(F.FactsError, match="pour_nets"):
        F.check_facts({"requirements": {"pour_nets": bad}})


def test_no_power_plane_of_a_rail_that_may_not_be_poured(monkeypatch):
    monkeypatch.setattr(R, "rail_drops", lambda *a: ({"+5V": (0.5, False), "+3V3": (0.01, False)}, None))
    monkeypatch.setattr(R, "supply_headroom", lambda b, br, n: (0.05, "t"))
    monkeypatch.setattr(R, "routing_room", lambda b, nets, planes: dict(open=0.0, bin_mm=1.0, connections=1))
    monkeypatch.setattr(R, "_reference_changes", lambda *a: [])
    pick = lambda pours: R.plane_choice("b", None, {}, "GND", ["In1.Cu", "In2.Cu"], "choose", pours)[0]
    assert pick(None)["name"] == pick(PN.PourNets())["name"] == "gnd-pwr:+5V"
    assert pick(PN.PourNets(["GND", "+3V3"]))["name"] == "gnd-pwr:+3V3"
    assert pick(PN.PourNets(["GND"]))["planes"] == [("In1.Cu", "GND"), ("In2.Cu", "GND")]


def test_pre_route_pours_no_reference_that_is_not_allowed(tmp_path):
    p = _board(tmp_path, stated=["+5V"])
    brief = dict(nets={"GND": dict(role="ground", subrole="ground")})
    rep = R.pre_route(p, tmp_path / "w", dict(inner="adjacent"), log=lambda *_: None, brief=brief)
    assert rep["board"] is None and set(rep["skipped"]) == {"In1.Cu", "In2.Cu"}
    assert "pour_nets" in rep["skipped"]["In1.Cu"]


def test_an_added_pour_is_reported_and_a_given_one_is_not(tmp_path):
    u = "00000000-0000-0000-0000-0000000000a{}".format
    src = _board(tmp_path, "in", _zone("+5V", "F.Cu", u(1)), stated=["GND", "GDN"])
    out = _board(tmp_path, "out", _zone("+5V", "F.Cu", u(1)) + _zone("+5V", "In2.Cu", u(2)) + _zone("GND", "B.Cu", u(3)))
    hz = {h["code"]: h for h in PN.hazards(out, src)}
    assert hz["pour_on_disallowed_net"]["objects"] == ["+5V"]
    assert hz["pour_on_disallowed_net"]["evidence"]["layers"] == ["In2.Cu"]
    assert hz["pour_net_unknown"]["objects"] == ["GDN"]
    F.sidecar(src).unlink()
    assert PN.hazards(out, src) == []


def _pass(allowed):
    """A PowerCopper far enough to run grow_vector's candidate loop."""
    from haslam.route.power_copper import PowerCopper
    pc = PowerCopper.__new__(PowerCopper)
    seen = []
    items = [SimpleNamespace(net=n, kind="track", geom=box(0, 0, 1, 1), r=0.0) for n in ("GND", "+5V")]
    pc.sp = SimpleNamespace(cu=["F.Cu"], items={"F.Cu": items}, max_need=0.2, outline=box(0, 0, 9, 9),
                            edge_need=lambda n, *a: seen.append(n) or 99.0)
    pc.o = dict(victim_gap_max=0, antenna_gap=0, vector_out="tracks", max_width=1, current_margin=1, current_cap=5.0)
    pc.board = SimpleNamespace(outline=[box(0, 0, 9, 9)], footprints=[])
    pc.current, pc.pours, pc.stats, pc.log, pc.vector, pc.zones = {}, allowed, {}, lambda *_: None, [], []
    return pc, seen


def test_vector_zones_skip_a_barred_net_and_tracks_do_not():
    pc, seen = _pass(PN.PourNets(["GND"]))
    pc.grow_vector(nets={"GND", "+5V"}, out="zones")
    assert seen == ["GND"]
    pc, seen = _pass(PN.PourNets(["GND"]))
    pc.grow_vector(nets={"GND", "+5V"})
    assert seen == ["+5V", "GND"]                 # the limit is on zones: the net still gets its copper as tracks
