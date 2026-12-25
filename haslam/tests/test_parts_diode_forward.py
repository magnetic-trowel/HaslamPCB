# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A diode's forward drop from its library record at the current it carries (haslam.parts.board.forward_V, haslam.excite.heat)."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import dc as DC, heat as H
from haslam.excite.beliefs import lookup
from haslam.parts import board, library

RECORD = dict(params=dict(vf_V=dict(typ=.45, max=.5, cond="IF = 1.0 A, 25 C")),
              curves=dict(vf_vs_if=dict(points=[[.1, .3], [1., .44], [2., .54]]), vf_vs_if_125C=dict(points=[[.1, .2], [2., .4]]),
                          vf_vs_if_m40C=dict(points=[[.1, .1], [2., .1]]), vf_vs_if_model_125C=dict(points=[[.1, .01], [2., .01]])))


def test_the_drop_is_the_curves_at_the_current_and_the_printed_maximum_above_it():
    assert board.forward_V(RECORD) == pytest.approx([.2 + .2 * .9 / 1.9, .45, .5])            # at its own 1 A: the printed typical one
    assert board.forward_V(RECORD, .1) == pytest.approx([.2, .3, .5])                         # cold and model curves have no say
    assert board.forward_V(RECORD, .01) == pytest.approx([.2, .3, .5])                        # below the curve: its first point
    assert board.forward_V(RECORD, 2.) == pytest.approx([.4, .54, .6])                        # above the printed current the maximum rises along
    assert board.forward_V(dict(params=dict(vf_V=dict(max=.5, cond="IF 1 A")))) == .5         # nothing but a maximum
    assert board.forward_V(dict(params=dict(vf_V=dict(max=.5, typ=.4, cond=""))), 3.) == [.4, .4, .5]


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


def test_a_stated_drop_wins_and_an_unnamed_diode_keeps_the_class_range():
    got = _drops({"D1": "B340A D_SMA", "D2": "D"}, {"D1": 1.}, {"parts": {"D1": {"V_f_V": [.35, .42]}}})
    assert (got["D1"].lo, got["D1"].hi, got["D1"].source) == (.35, .42, "intent") and "D2" not in got
    got = _drops({}, {})
    assert (got["D1"].lo, got["D1"].typ, got["D1"].hi, got["D1"].source) == (*H.V_F, "prior")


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
    assert f"ends at {last:.3g} A; its drop there is taken at {2 * last:.3g} A, which is too low" in above and "which is too high" in below
    assert lookup("B340A D_SMA", 2 * last)["vf_V"][0] == lookup("B340A D_SMA", last)["vf_V"][0]          # and that is what is done
    # a board record: a printed drop and no curve
    assert "ASSUMED: no curve" in src("MBR0540", 2.) and "too low" in src("MBR0540", 2.) and "ASSUMED" not in src("MBR0540")
    # a family: whichever member does not reach the current is named
    got = src("1N4148W", .5)
    assert "AMBIGUOUS" in got and got.count("ASSUMED") >= 1
    pl, bd, _ = _plan()
    p = next(p for p in H.params(bd, pl, {}, {}, {"D1": "B340A"}, {"D1": 2 * last}) if p.name == "V_f_V")
    assert "ASSUMED" in p.basis
