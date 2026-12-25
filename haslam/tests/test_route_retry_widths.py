# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Nets with a planned current: constraints.current_nets, bridge autorouter.current_net_widths_um,
distribution.rail_targets and ground_needs."""
import pytest

from haslam.route import bridge as B
from haslam.route.constraints import Plan, RoutingClass


def _plan(*classes, neck=0.127):
    p = Plan(copper=["F.Cu", "B.Cu"])
    p.min_width = p.neck_width = neck
    p.classes = {n: RoutingClass(n, list(nets), n, {"F.Cu": w, "B.Cu": w}, (0.6, 0.3)) for n, w, nets in classes}
    return p


def test_router_settings_send_each_current_net_with_its_need_name_encoded():
    p = _plan(("sig", 0.2, ["a"]), ("pwr", 1.2, ["V"]))
    assert "autorouter.current_net_widths_um" not in B.router_settings(p, dict(B.DEFAULT_OPTS))
    p.current_nets = {"+3V3": 0.6758, "GND": 0.3, "a,b:c%": 0.25}
    s = B.router_settings(p, dict(B.DEFAULT_OPTS))
    # net names percent-encoded where they would break the list (the fork decodes %25 %2C %3A)
    assert s["autorouter.current_net_widths_um"] == "+3V3:675.8,GND:300,a%2Cb%3Ac%25:250"
    p.neck_width = None          # no necked retry or start at all: nothing to list
    assert "autorouter.current_net_widths_um" not in B.router_settings(p, dict(B.DEFAULT_OPTS))


def test_rail_targets_need_is_the_drop_and_heat_width_within_the_target():
    from haslam.physics import distribution as D

    class Comp:
        hops = []

        def lengths(self, st):
            return [50.0]

        def net_currents(self):
            return {"V": 1.8}

    class S:
        kind = "distribution"
        comps = [Comp()]
        info = {"dV": 0.1, "dT": 10.0}

    class T:
        structs = [S()]
        st = None
        board = None                      # no stackup: the fab default, 35 um

        def total(self, poses):
            return 0.0

    t, need = D.rail_targets(T(), {})["V"]
    w_drop = 1.8 / (0.1 / (D.R_S * 50.0))
    assert need == pytest.approx(max(w_drop, D.ipc_width_mm(1.8, 10.0)))
    assert t >= need and D.rail_widths(T(), {}) == {"V": t}


def test_a_ground_needs_the_heat_width_of_the_current_the_plan_returns_through_it(monkeypatch):
    from types import SimpleNamespace as NS
    from haslam.excite import dc as DC
    from haslam.intent import facts as F
    from haslam.physics import distribution as D
    board = NS(path=None, footprints=[NS(ref="U1", pads=[NS(number="1", net="GND"), NS(number="2", net="VCC")]),
                                      NS(ref="J1", pads=[NS(number="1", net="GND"), NS(number="2", net="VCC")])])
    monkeypatch.setattr(F, "for_board", lambda path: ({}, None))
    monkeypatch.setattr(F, "facts_of", lambda doc: {})

    def inj(board, facts, sources=None, per_net=False):
        sources.update({"U1.1": {"prior"}, "J1.1": {"intent"}})
        return {"U1.1": 1.5, "J1.1": -1.5, "U1.2": -1.5, "J1.2": 1.5}
    monkeypatch.setattr(DC, "planned_injections", inj)
    need, assumed = D.ground_needs(board, {"GND"})["GND"]
    assert need == D.ipc_width_mm(1.5, DC.DT_MAX) and assumed


def test_needs_are_on_the_boards_own_outer_copper(monkeypatch):
    # half-ounce outer copper carries half the current per mm of width: the heat width doubles (IPC area w x t)
    from types import SimpleNamespace as NS
    from haslam.excite import dc as DC
    from haslam.intent import facts as F
    from haslam.physics import distribution as D
    assert D.outer_cu_mm(NS(stackup=NS(cu_thickness=[0.018, 0.035, 0.035, 0.018]))) == 0.018
    assert D.outer_cu_mm(NS(stackup=None)) == 0.035
    fp = [NS(ref="U1", pads=[NS(number="1", net="GND")]), NS(ref="J1", pads=[NS(number="1", net="GND")])]
    monkeypatch.setattr(F, "for_board", lambda path: ({}, None))
    monkeypatch.setattr(F, "facts_of", lambda doc: {})
    monkeypatch.setattr(DC, "planned_injections", lambda b, f, sources=None, per_net=False: {"U1.1": 0.6, "J1.1": -0.6})
    w1 = D.ground_needs(NS(path=None, footprints=fp, stackup=NS(cu_thickness=[0.035, 0.035])), {"GND"})["GND"][0]
    wh = D.ground_needs(NS(path=None, footprints=fp, stackup=NS(cu_thickness=[0.018, 0.018])), {"GND"})["GND"][0]
    assert abs(wh / w1 - 0.035 / 0.018) < 1e-9


def test_the_forks_necking_counts_go_to_the_runs_log(capsys):
    from haslam.route import freerouting as F
    F._print_necking("x Need-width retry: 3 connection(s) that failed at class width routed at their class's current "
                     "need, 1 fell to the neck width.\ny Start at need: 2 connection(s) of nets that needed a narrower "
                     "width before routed at their class's current need, 0 started at the neck width.\n"
                     "z Need-width retry by net (routed/failed): GND 3/1 (neck routed 1, out of time 0)\n"
                     "w Start at class width: 4 connection(s) of nets with a planned current that needed the neck "
                     "before, 0 started necked.\n")
    out = capsys.readouterr().out
    assert "need-width retry 3/1" in out and "start at need 2/0" in out
    assert "start at class width 4/0" in out
    assert "by net (routed/failed): GND 3/1 (neck routed 1, out of time 0)" in out
    F._print_necking("nothing")
    assert capsys.readouterr().out == ""


def test_a_grounds_need_is_also_its_width(monkeypatch):
    # a ground in a signal class (0.2 mm) whose return current needs 0.302 mm gets that width, as a rail gets its target
    from types import SimpleNamespace as NS
    import haslam.board.kicad_file as KF
    import haslam.circuit.brief as BR
    import haslam.physics.distribution as D
    import haslam.physics.place_terms as PT
    from haslam.route import constraints as C
    monkeypatch.setattr(C, "setting", lambda k, bp, o: 1.0)
    monkeypatch.setattr(KF, "load", lambda p: NS(footprints=[]))
    monkeypatch.setattr(BR, "build", lambda b: {"nets": {"GND": {"role": "ground"}, "V": {"role": "rail"}}})
    monkeypatch.setattr(PT, "Terms", lambda *a, **k: None)
    monkeypatch.setattr(D, "rail_targets", lambda T, poses: {"V": (0.5, 0.4)})
    monkeypatch.setattr(D, "ground_needs", lambda board, gnd: {"GND": (0.302, True)})
    widths, need, assumed = C.drop_targets("b.kicad_pcb", {}, ["F.Cu", "B.Cu"])
    assert widths["GND"] == {"F.Cu": 0.302, "B.Cu": 0.302} and widths["V"] == {"F.Cu": 0.5, "B.Cu": 0.5}
    assert need == {"V": 0.4, "GND": 0.302} and assumed == ["GND"]


def test_a_need_over_the_width_cap_is_said_per_layer(monkeypatch):
    # 5 A at 10 K asks for 2.77 mm on 35 um copper and 6.4 mm on 15.2 um: the 3 mm cap leaves the inner track short, and
    # the run must name the net, the layer, the need and the cap. A layer the net has a pour on carries it there.
    from types import SimpleNamespace as NS
    import haslam.board.kicad_file as KF
    import haslam.circuit.brief as BR
    import haslam.physics.distribution as D
    import haslam.physics.place_terms as PT
    from haslam import settings as S
    from haslam.route import constraints as C
    cu = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    board = NS(footprints=[], zones=[NS(net="GND", layers=["In1.Cu"])],
               stackup=NS(copper=cu, cu_thickness=[0.035, 0.0152, 0.0152, 0.035]))
    monkeypatch.setattr(S, "_NOTICES", {})
    monkeypatch.setattr(C, "setting", lambda k, bp, o: 1.0)
    monkeypatch.setattr(KF, "load", lambda p: board)
    monkeypatch.setattr(BR, "build", lambda b: {"nets": {"GND": {"role": "ground"}, "V": {"role": "rail"}}})
    monkeypatch.setattr(PT, "Terms", lambda *a, **k: None)
    w5 = D.ipc_width_mm(5.0, 10.0, 0.035)
    # a wide target (toward the pads) is no need: W's 9 mm target with a 0.4 mm need says nothing
    monkeypatch.setattr(D, "rail_targets", lambda T, poses, *a: {"V": (w5, w5), "W": (9.0, 0.4)})
    monkeypatch.setattr(D, "ground_needs", lambda board, gnd: {"GND": (w5, False)})
    C.drop_targets("b.kicad_pcb", {}, cu)
    got = {n["objects"][0]: n for n in S.notices() if n["code"] == "track_width_capped"}
    assert set(got) == {"V", "GND"}
    assert got["V"]["evidence"]["cap_mm"] == 3.0
    assert got["V"]["evidence"]["need_mm"] == pytest.approx({"In1.Cu": w5 * 0.035 / 0.0152, "In2.Cu": w5 * 0.035 / 0.0152}, abs=1e-3)
    assert set(got["GND"]["evidence"]["need_mm"]) == {"In2.Cu"}
    assert all(x in got["V"]["message"] for x in ("V", "6.37", "3 mm", "In1.Cu", "In2.Cu"))
    # GND has a pour on In1.Cu: the notice says so, says when it matters, and does not ask for a pour that is there
    m = got["GND"]["message"]
    assert "has a pour on In1.Cu" in m and "only if a track on In2.Cu has to carry it all" in m
    assert "carry it on a pour" not in m and got["GND"]["evidence"]["poured"] == ["In1.Cu"]
    assert "carry it on a pour" in got["V"]["message"] and got["V"]["evidence"]["poured"] == []
