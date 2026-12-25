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


def test_each_layers_width_is_for_its_own_copper(monkeypatch):
    # inner copper of 15.2 um against 35 um outside: the drop and the heat width fix a cross-section, so the inner width
    # is 35 / 15.2 times the outer one; the widening toward the feed width stops at the feed width on every layer
    from types import SimpleNamespace as NS
    import haslam.board.kicad_file as KF
    import haslam.circuit.brief as BR
    import haslam.physics.distribution as D
    import haslam.physics.place_terms as PT
    from haslam.route import constraints as C
    cu, tcu = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], [0.035, 0.0152, 0.035, 0.035]
    board = NS(footprints=[], stackup=NS(copper=cu, cu_thickness=tcu))

    def terms(amps, length, feed):
        t = NS(net="V")
        comp = NS(hops=[(t, t)], lengths=lambda st: [length], net_currents=lambda: {"V": amps})
        monkeypatch.setattr(D, "_feed_mm", lambda terms, t: feed)
        return NS(board=board, st=None, total=lambda poses: 0.0,
                  structs=[NS(kind="distribution", comps=[comp], info={"dV": 0.1, "dT": 10.0})])
    monkeypatch.setattr(C, "setting", lambda k, bp, o: 1.0)
    monkeypatch.setattr(KF, "load", lambda p: board)
    monkeypatch.setattr(BR, "build", lambda b: {"nets": {"GND": {"role": "ground"}, "V": {"role": "rail"}}})
    monkeypatch.setattr(D, "ground_needs", lambda board, gnd: {"GND": (0.302, False)})
    for amps, length in ((1.0, 100.0), (1.0, 5.0)):         # the drop sets the width, then the heat
        monkeypatch.setattr(PT, "Terms", lambda *a, **k: terms(amps, length, 0.0))
        widths, need, _ = C.drop_targets("b.kicad_pcb", {}, cu)
        w = max(D.RHO * length * amps / (0.1 * 0.035), D.ipc_width_mm(amps, 10.0, 0.035))
        assert widths["V"] == pytest.approx({l: w * 0.035 / t for l, t in zip(cu, tcu)})
        for l, t in zip(cu, tcu):                           # every layer holds the drop budget and the heat law
            assert D.RHO * length * amps / (widths["V"][l] * t) <= 0.1 + 1e-9
            assert widths["V"][l] >= D.ipc_width_mm(amps, 10.0, t) - 1e-9
        assert widths["GND"] == pytest.approx({l: 0.302 * 0.035 / t for l, t in zip(cu, tcu)})
        assert need == pytest.approx({"V": w, "GND": 0.302})        # the fork's one retry width: the outer copper's
        by_layer = C.drop_plan("b.kicad_pcb", {}, cu)[3]             # and the retry width per layer
        assert by_layer["V"] == pytest.approx({l: w * 0.035 / t for l, t in zip(cu, tcu)})
        assert by_layer["GND"] == pytest.approx({l: 0.302 * 0.035 / t for l, t in zip(cu, tcu)})
    monkeypatch.setattr(PT, "Terms", lambda *a, **k: terms(1.0, 100.0, 1.5))
    widths = C.drop_targets("b.kicad_pcb", {}, cu)[0]
    assert widths["V"] == pytest.approx({l: 1.5 for l in cu})        # each need is under the 1.5 mm pad: all reach it


def test_the_fork_gets_the_need_per_layer_where_the_copper_differs():
    # larus +5V: 0.354 mm on outer copper is 0.815 mm on 15.2 um; a net with one need on every layer is not listed
    from haslam.route import constraints as C
    cu = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    p = Plan(copper=cu)
    p.min_width = p.neck_width = 0.127
    p.classes = {"pwr": RoutingClass("pwr", ["+5:V", "GND"], "pwr", {l: 1.5 for l in cu}, (0.6, 0.3))}
    p.current_nets = {"+5:V": 0.354, "GND": 0.3}
    p.current_layer_nets = C.current_layer_nets(p, {
        "+5:V": {"F.Cu": 0.354, "In1.Cu": 0.815, "In2.Cu": 0.815, "B.Cu": 0.354}, "GND": {l: 0.3 for l in cu},
        "gone": {"F.Cu": 0.1, "In1.Cu": 0.2, "In2.Cu": 0.2, "B.Cu": 0.1}})
    s = B.router_settings(p, dict(B.DEFAULT_OPTS))
    assert s["autorouter.current_net_layer_widths_um"] == "+5%3AV:354/815/815/354"
    assert s["autorouter.current_net_widths_um"] == "+5%3AV:354,GND:300"        # unchanged, for a net without the other
    assert "autorouter.current_net_layer_widths_um" not in B.router_settings(p, dict(B.DEFAULT_OPTS, power_boards=False))
    p.current_layer_nets = {}
    assert "autorouter.current_net_layer_widths_um" not in B.router_settings(p, dict(B.DEFAULT_OPTS))


STATED = ('(stackup (layer "F.Cu" (type "copper") (thickness 0.035)) (layer "dielectric 1" (type "prepreg") (thickness 0.2) '
          '(epsilon_r 4.4)) (layer "In1.Cu" (type "copper") (thickness 0.0152)) (layer "dielectric 2" (type "core") '
          '(thickness 1.1) (epsilon_r 4.6)) (layer "In2.Cu" (type "copper") (thickness 0.0152)) (layer "dielectric 3" '
          '(type "prepreg") (thickness 0.2) (epsilon_r 4.4)) (layer "B.Cu" (type "copper") (thickness 0.035)))')


@pytest.mark.parametrize("stackup", ["", STATED])
def test_widths_on_assumed_copper_are_said_once_per_board(tmp_path, monkeypatch, stackup):
    # a 4-layer file without a stackup gets the fab's 35 / 15.2 um: the plan lists the nets those thicknesses size, by
    # layer, and the run says so in one notice. The same thicknesses stated in the file: same plan, nothing said.
    import critical_fixtures as F
    import haslam.physics.distribution as D
    from haslam import settings as S
    from haslam.board.kicad_file import load
    from haslam.route import bridge as B
    from haslam.route import constraints as C
    path = F.write_board(tmp_path)
    text = path.read_text().replace('"F.Cu" signal)', '"F.Cu" signal)\n(4 "In1.Cu" signal)\n(6 "In2.Cu" signal)', 1)
    path.write_text(text.replace("(setup", "(setup " + stackup, 1))
    board = load(path)
    assert board.stackup.cu_thickness == pytest.approx([0.035, 0.0152, 0.0152, 0.035])
    assert board.stackup.cu_source == ("file" if stackup else "assumed")
    monkeypatch.setattr(S, "_NOTICES", {})
    # +3V3 needs more than its 0.25 mm class everywhere, VIN on the inner copper only, GND nowhere
    monkeypatch.setattr(D, "rail_targets", lambda T, poses, t=0.035: {"+3V3": (0.0175 / t,) * 2, "VIN": (0.007 / t,) * 2})
    monkeypatch.setattr(D, "ground_needs", lambda board, gnd: {"GND": (0.05, False)})
    p = C.plan(F.synth_info(board), path, {})
    w = {n: p.classes[p.net_class[n]].widths for n in ("+3V3", "VIN", "GND")}
    assert w["+3V3"]["In1.Cu"] > w["+3V3"]["F.Cu"] >= 0.5 and w["VIN"]["In1.Cu"] > w["VIN"]["F.Cu"] == 0.25
    B.constraints.assumed_copper_notice(p)
    B.constraints.assumed_copper_notice(p)      # a second seed of the same board
    got = [n for n in S.notices() if n["code"] == "copper_thickness_assumed"]
    if stackup:
        assert not got and not p.copper_assumed and "copper_assumed" not in B.plan_summary(p)
        return
    inner, outer = dict(mm=0.0152, nets=["+3V3", "VIN"]), dict(mm=0.035, nets=["+3V3"])
    want = {"F.Cu": outer, "In1.Cu": inner, "In2.Cu": inner, "B.Cu": outer}
    assert {l: dict(a, nets=sorted(a["nets"])) for l, a in p.copper_assumed.items()} == want
    assert B.plan_summary(p)["copper_assumed"] == p.copper_assumed
    (n,) = got
    assert n["objects"] == ["+3V3", "VIN"] and n["severity"] == "warn" and n["evidence"]["layers"] == p.copper_assumed
    for part in ("assumed", "F.Cu, B.Cu at 35 um: +3V3", "In1.Cu, In2.Cu at 15.2 um", "Physical Stackup"):
        assert part in n["message"]
