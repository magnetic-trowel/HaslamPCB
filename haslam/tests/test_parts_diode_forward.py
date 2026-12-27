# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A diode's forward drop from its library record at the current it carries (haslam.parts.board.forward_V, haslam.excite.heat)."""
import math
from types import SimpleNamespace as NS

import pytest

from haslam.excite import dc as DC, heat as H
from haslam.excite.beliefs import lookup
from haslam.parts import board, library

RECORD = dict(params=dict(vf_V=dict(typ=.45, max=.5, cond="IF = 1.0 A, 25 C")),
              curves=dict(vf_vs_if=dict(points=[[.1, .3], [1., .44], [2., .54]]), vf_vs_if_125C=dict(points=[[.1, .2], [2., .4]]),
                          vf_vs_if_m40C=dict(points=[[.1, .1], [2., .1]]), vf_vs_if_model_125C=dict(points=[[.1, .01], [2., .01]])))


def _between(a, b, i, i0, i1):
    """A drop between two curve points: logarithmic in the current, as a junction's."""
    return a + (b - a) * math.log(i / i0) / math.log(i1 / i0)


def test_the_drop_is_the_curves_at_the_current_and_the_printed_maximum_as_far_above_it_as_at_its_own():
    warm = lambda i: _between(.2, .4, i, .1, 2.)
    assert board.forward_V(RECORD) == pytest.approx([warm(1.), .45, .5])                      # at its own 1 A: the printed typical one
    assert board.forward_V(RECORD, .1) == pytest.approx([.2, .3, .36])                        # cold and model curves have no say
    assert board.forward_V(RECORD, .5) == pytest.approx([warm(.5), (t := _between(.3, .44, .5, .1, 1.)), t + .06])
    assert board.forward_V(RECORD, 2.) == pytest.approx([.4, .54, .6])                        # above the printed current the maximum rises along
    assert board.forward_V(RECORD, 5.) == board.forward_V(RECORD, 2.)                         # past the end: held


@pytest.mark.parametrize("n, fits", [(1.3, 1.3), (.6, 1.), (3., 2.)])
def test_below_its_first_point_a_curve_goes_on_as_the_junction_law_with_an_ideality_from_1_to_2(n, fits):
    V = lambda i, n: n * .0256926 * math.log1p(i / 1e-7)
    r = dict(params=dict(vf_V=dict(max=2., cond="IF 1 A")), curves=dict(vf_vs_if=dict(points=[[.1 * 1.2 ** k, V(.1 * 1.2 ** k, n)] for k in range(14)])))
    got = board.forward_V(r, .001)
    got, first = got[1] if isinstance(got, list) else got, V(.1, n)
    assert got == pytest.approx(first - fits * .0256926 * math.log(100), abs=.002)             # far above Is a decade costs n VT ln 10


def test_a_printed_drop_alone_falls_no_less_than_an_ideal_junction():
    r = dict(params=dict(vf_V=dict(max=.5, typ=.4, cond="IF 1 A")))
    lo, typ, hi = board.forward_V(r, .1)
    step = .0256926 * math.log(10)
    assert (lo, typ, hi) == pytest.approx((.4 - 2 * step, .4 - step, .5 - step), abs=.001)
    assert board.forward_V(dict(params=dict(vf_V=dict(max=.5, cond="IF 1 A")))) == .5         # nothing but a maximum, at its own current
    assert board.forward_V(dict(params=dict(vf_V=dict(max=.5, typ=.4, cond=""))), 3.) == [.4, .4, .5]


@pytest.mark.parametrize("text, full", [("1N5817", "1N5817G"), ("MBR0540", "MBR0540T1G")])
def test_a_full_records_curve_comes_before_a_board_records_one_printed_drop(text, full):
    r = library.load(library.ROOT / "diode" / f"{full}.json")
    for i in (.12, .3):
        assert lookup(text, i)["vf_V"][:3] == pytest.approx([(v := board.forward_V(r, i))[1], v[0], v[2]])
    assert lookup(text)["vf_V"][0] == r["params"]["vf_V"]["max"]                              # without a current: the printed one, as before


@pytest.mark.parametrize("text", ["1N5819", "B5819", "BAT46W"])
@pytest.mark.parametrize("amps", [None, .03, .1, .2])
def test_a_familys_typical_drop_lies_among_its_members(text, amps):
    v = [board.forward_V(library.load(p), amps) for p in board.full(text)[0]]
    v = [x if isinstance(x, list) else [x] * 3 for x in v]
    typ, lo, hi, _ = lookup(text, amps)["vf_V"]
    assert len(v) > 1 and min(x[1] for x in v) <= typ <= max(x[1] for x in v)
    assert (lo, hi) == (min(x[0] for x in v), max(x[2] for x in v))


def test_every_diode_record_gives_an_ordered_drop_that_rises_with_the_current():
    for path in (library.ROOT / "diode").glob("*.json"):
        r = library.load(path)
        got = [board.forward_V(r, i) for i in (None, .001, .1, 1., 10.)]
        got = [v if isinstance(v, list) else [v] * 3 for v in got]
        assert all(0 < a <= b <= c < 5 for a, b, c in got), path.name
        assert got[1][1] <= got[2][1] <= got[3][1] <= got[4][1] and got[1][2] <= got[4][2], path.name


def _plan(cell_A=2.):
    cell = dict(id="c", cls="buck", src="cell:c", vin="VIN", vout="5V", sw="SW", ctrl="U1", rect="D1", ind="L1")
    pl = DC.Plan()
    pl.volts = {"VIN": 12., "5V": 5.}
    pl.feeds = {"5V": dict(kind="cell", cell=cell, ref="U1"), "VIN": dict(kind="linear", ref="D2", rin="VRAW", out=["D2.1"], inp=["D2.2"], gnd=[])}
    return pl, NS(part_kind={"D1": ("diode",), "D2": ("diode",)}, net_of={}), {"cell:c": {"I_A": cell_A, "D": .4}}


def _drops(text, amps, intent=None):
    pl, bd, _ = _plan()
    return {p.subject[5:]: p for p in H.params(bd, pl, {}, intent or {}, text, amps) if p.name == "V_f_V"}


def test_the_heat_band_takes_the_recorded_drop_at_the_current_each_diode_carries():
    got = _drops({"D1": "B340A D_SMA", "D2": "SS34 D_SMA"}, {"D1": 1., "D2": .3})
    for ref, name, i in (("D1", "B340A D_SMA", 1.), ("D2", "SS34 D_SMA", .3)):
        assert (got[ref].typ, got[ref].lo, got[ref].hi) == lookup(name, i)["vf_V"][:3] and got[ref].source == "part_table"
    assert got["D1"].typ < lookup("B340A D_SMA")["vf_V"][0]


def test_a_stated_drop_wins():
    got = _drops({"D1": "B340A D_SMA", "D2": "D"}, {"D1": 1.}, {"parts": {"D1": {"V_f_V": [.35, .42]}}})
    assert (got["D1"].lo, got["D1"].hi, got["D1"].source) == (.35, .42, "intent")


def test_a_diode_no_record_names_gets_the_range_of_its_kind_and_is_asked_for():
    """A feed diode without a record silently took 0.4 V: no ledger row, no question, and a silicon rectifier at half its loss."""
    def drops(kind, amps):
        pl, bd, _ = _plan()
        bd.part_kind = {r: ("diode", kind) for r in ("D1", "D2")}
        return {p.subject[5:]: p for p in H.params(bd, pl, {}, {}, {"D1": "D", "D2": "D"}, amps) if p.name == "V_f_V"}
    amps = {"D1": 1., "D2": .3}
    schottky, silicon, unknown = drops("schottky", amps), drops("rectifier", amps), drops(None, amps)
    for ref in ("D1", "D2"):
        s, p, u = schottky[ref], silicon[ref], unknown[ref]
        assert s.typ < .6 < .75 < p.typ < 1.1                                                 # two populations
        assert (u.lo, u.hi) == (min(s.lo, p.lo), max(s.hi, p.hi)) and s.typ < u.typ < p.typ   # one range over both
        for x in (s, p, u):
            assert x.source == "prior" and "ASSUMED" in x.basis and f"state parts.{ref}.V_f_V" in x.basis and x.lo < x.typ < x.hi
    assert drops("schottky", {"D1": .1, "D2": .1})["D1"].typ < schottky["D1"].typ
    one, two = silicon["D1"], drops("bridge", amps)["D1"]                                     # a bridge conducts through two in series
    assert (two.lo, two.typ, two.hi) == pytest.approx((2 * one.lo, 2 * one.typ, 2 * one.hi))


def test_only_a_drop_the_record_gives_is_no_question():
    source = lambda text, i: _drops({"D1": text}, {"D1": i})["D1"]
    p = source("B340A D_SMA", 1.)
    assert p.source == "part_table" and "state parts" not in p.basis
    for text, i, fix in (("SS14", .05, "state parts.D1.V_f_V)"), ("1N5819", .1, "state parts.D1.V_f_V or its full part number)")):
        p = source(text, i)                                                                   # below its curve; a family of three
        assert p.source == "prior" and fix in p.basis


def _buck_heat(V_f, vo, recorded=(), I=1., ron=.1, C=2e-10):
    pl, bd, _ = _plan()
    pl.volts, pl.feeds = {"VIN": 12., "5V": vo}, {"5V": pl.feeds["5V"]}
    cv = {"cell:c": dict(I_A=I, D=vo / 12, V_V=12., t_i_s=5e-9, C_sw_F=C, f_sw_Hz=5e5)}
    bd.circuit = NS(elems=[])
    return H.part_heat(bd, pl, cv, {("heat:U1", "R_on_ohm"): ron, ("heat:D1", "V_f_V"): V_f}, {}, recorded=recorded)


def test_an_assumed_efficiency_caps_no_recorded_loss():
    """12 V to 1.2 V at 1 A through an SS14: 0.489 W in the diode, of which the efficiency prior left 0.360 W, and less still at the high corner."""
    for V_f in (.543, .55):
        assert _buck_heat(V_f, 1.2)["D1"] == pytest.approx(V_f * .9)
    cap = (1 / DC.ETA[0] - 1) * 1.2
    wild = dict(ron=.3, C=1.3e-8)
    held = _buck_heat(.55, 1.2, **wild)
    assert (held["U1"], held["D1"]) == pytest.approx((cap, .55 * .9))                          # guessed switch losses are still held, not the diode's
    r_on, edges = {("heat:U1", "R_on_ohm")}, {("cell:c", k) for k in ("V_V", "t_i_s", "C_sw_F", "f_sw_Hz")}
    edge = 12. * 5e-9 * 5e5 + 1.3e-8 * 144 * 5e5
    assert _buck_heat(.55, 1.2, r_on, **wild)["U1"] == pytest.approx(.3 * .1 + cap)            # each recorded one stands, the other is held
    assert _buck_heat(.55, 1.2, r_on | edges, **wild)["U1"] == pytest.approx(.3 * .1 + edge)


def test_the_heat_band_tells_the_cap_which_inputs_are_recorded(tmp_path, monkeypatch):
    import hotloop_fixtures as F
    from haslam.excite import evaluate as E
    seen, real = [], H.part_heat
    monkeypatch.setattr(H, "part_heat", lambda *a, recorded=(), **k: seen.append(recorded) or real(*a, recorded=recorded, **k))
    ev = E.evaluate(str(F.write_dc_board(tmp_path)), pitch=1., nsub=1, fills=F.dc_fills(), n_corners=2, scope="losses", cells=False, drc=False, log=lambda m: None)
    stated = {(r["subject"], r["name"]): r["source"] != "prior" for r in ev["ledger"]}
    assert seen and all((k in seen[0]) == v for k, v in stated.items() if k[0].startswith("heat:"))
    cell = next(k[0] for k in stated if k[1] == "C_sw_F")
    for q in ("V_V", "t_i_s", "C_sw_F", "f_sw_Hz"):
        assert any(k[1] == q and k[0].endswith(cell) for k in seen[0]) == stated[cell, q]
    assert ("heat:U1", "R_on_ohm") in seen[0]


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("text, full", [("SS14", "SS14"), ("1N4007", "1N4007G")])
def test_a_boards_diode_dissipates_its_curves_drop_times_its_current(tmp_path, sign, text, full):
    """A whole evaluation of a board: J1, a series diode, 0.5 A out of J2, on a rail above and below ground."""
    import test_evaluator_ground_truth as G
    from haslam.board import kicad_file
    from haslam.excite import evaluate as E
    pad = lambda n, x, y, k, net: G._pad(n, x, y, k, net, pt="passive")
    fps = [G._fp(r, "Conn_01x02", G.HDR, x, 10, [pad("1", 0, 0, k, net), pad("2", 0, 4, 1, "GND")], n)
           for n, (r, x, k, net) in enumerate((("J1", 5, 2, "VIN"), ("J2", 25, 3, "OUT")), 1)]
    k, a = ((3, "OUT"), (2, "VIN"))[::sign]
    pads = [pad("1", 1.5 * sign, 0, *k), pad("2", -1.5 * sign, 0, *a)]                         # pad 1: the cathode
    fps.append(G._fp("D1", text, "Diode_SMD:D_SMA", 15, 10, pads, 3))
    segs = [G._seg((5, 14), (25, 14), 2., 1), G._seg((5, 10), (13.5, 10), 1., 2), G._seg((16.5, 10), (25, 10), 1., 3)]
    p = G._board(tmp_path, ["GND", "VIN", "OUT"], fps, segs)
    rail = lambda src, **k: dict(V_V=5. * sign, source=src, **k)
    intent = dict(nets=dict(VIN=rail("J1", kind="external"), OUT=rail("D1", **{"from": "VIN"})), parts=dict(J2=dict(I_A=.5)))
    ev = E.evaluate(str(p), b=kicad_file.load(p, rules=False), pitch=.5, fills={}, n_corners=2, drc=False, cells=False, scope="losses", log=lambda m: None, intent=intent)
    c = library.load(library.ROOT / "diode" / f"{full}.json")["curves"]["vf_vs_if"]["points"]
    (i0, v0), (i1, v1) = next((a, b) for a, b in zip(c, c[1:]) if a[0] <= .5 <= b[0])
    assert ev["part_power_W"]["D1"] == pytest.approx(.5 * _between(v0, v1, .5, i0, i1), rel=1e-3)
    row = next(r for r in ev["ledger"] if r["name"] == "V_f_V")
    assert row["source"] == "part_table" and "0.5 A" in row["basis"]


def test_the_current_is_the_cells_inductor_current_and_what_the_rail_draws(monkeypatch):
    pl, bd, cv = _plan()
    monkeypatch.setattr(DC, "injections", lambda dcp, cv: {"D2.1": .7, "D2.2": -.7})
    assert H.rectified_A(bd, pl, cv) == {"D1": 2., "D2": .7}


def test_a_drop_read_where_the_record_does_not_reach_says_so():
    """Above the end of its curve the drop read is too low: the reader of the ledger must see that it is assumed."""
    src = lambda text, i=None: lookup(text, i)["vf_V"][3]
    first, last = (library.load(library.ROOT / "diode" / "B340A-13-F.json")["curves"]["vf_vs_if"]["points"][k][0] for k in (0, -1))
    assert not any("ASSUMED" in src("B340A D_SMA", i) for i in (None, first, 1., last))
    above, below = src("B340A D_SMA", 2 * last), src("B340A D_SMA", first / 2)
    assert f"ends at {last:.3g} A; its drop there is taken at {2 * last:.3g} A, which is too low" in above and "exponential law" in below
    assert lookup("B340A D_SMA", 2 * last)["vf_V"][0] == lookup("B340A D_SMA", last)["vf_V"][0]          # and that is what is done
    # a board record: a printed drop and no curve
    assert "ASSUMED: no curve" in src("B0530WS", 2.) and "too low" in src("B0530WS", 2.) and "ASSUMED" not in src("B0530WS")
    # a family: whichever member does not reach the current is named
    got = src("1N4148W", .5)
    assert "AMBIGUOUS" in got and got.count("ASSUMED") >= 1
    pl, bd, _ = _plan()
    p = next(p for p in H.params(bd, pl, {}, {}, {"D1": "B340A"}, {"D1": 2 * last}) if p.name == "V_f_V")
    assert "ASSUMED" in p.basis
