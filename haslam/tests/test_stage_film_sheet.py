# SPDX-License-Identifier: GPL-3.0-or-later
from math import sqrt, tanh
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

from haslam.materials import RHO_CU_OHM_MM
from haslam.stage.film_sheet import FilmSheet
from haslam.stage.neighbor import balanced
from haslam.stage.neck_profile import attach_retry, check_retry


def strip(h, refine=False):
    return FilmSheet(box(0, 0, 6, 1), {"a": box(0, 0, 1, 1), "b": box(5, 0, 6, 1)},
                     thickness_mm=.035, pitch_mm=h, refine=refine)


@pytest.mark.parametrize("rho", [1e-5, 1e-4, 1e-3])
def test_transfer_length(rho):
    # Transmission line contact resistance for full-width contacts of length one.
    sheet = RHO_CU_OHM_MM / .035
    length = sqrt(rho / sheet)
    expected = 1000 * sheet * (4 + 2 * length / tanh(1 / length))
    errors = []
    for h, refine in ((.25, False), (.125, False), (.0625, True)):
        a, b = strip(h, refine).solve([dict(a=1, b=-1), dict(a=-2, b=2)], rho=rho)
        errors.append(abs(a["loss_mW"] - expected))
        assert b["loss_mW"] == pytest.approx(4 * a["loss_mW"])
        assert b["drop_mV"] == pytest.approx(2 * a["drop_mV"])
        assert a["contact_mW"] + a["copper_mW"] == pytest.approx(a["loss_mW"])
        assert a["peak_A_mm2"] >= a["rms_A_mm2"] > 0
    assert errors[2] < errors[1] < errors[0]
    assert errors[2] < .001 * expected


@pytest.mark.parametrize("amps", [dict(a=1), dict(a=0, b=0), dict(a=1, b=-2),
                                  dict(a=np.nan, b=0)])
def test_unsupported_drive(amps):
    with pytest.raises(ValueError):
        list(strip(.25).solve([amps], rho=1e-4))


def test_outside_and_overlapping():
    for x in (.5, 3.5):
        with pytest.raises(ValueError):
            FilmSheet(box(0, 0, 4, 1), {"a": box(0, 0, 1, 1), "b": box(x, 0, x+1, 1)},
                      thickness_mm=.035, pitch_mm=.125)


def test_retry_contract():
    old = dict(phase_stress=dict(results=[]), output_stress=dict(results=[]),
               dc_screen=dict(results=[dict(net=k, state="nominal", loss_W=.1, drop_mV=1,
                                            rise_K=1) for k in ("drive", "return")]))
    move = ("neck", ("drive",), 4, {"margin_mm": .1})
    record = {}
    attach_retry(record, old, move, [dict(net="return")], move)
    assert record["obligations"] == ["drive", "return"]
    assert record["retry_profile"][3]["recheck_paths"] == record["affected_paths"]
    assert "recheck_paths" not in move[3]
    with pytest.raises(ValueError):
        check_retry(record, old, dict(old, dc_screen=dict(results=[])))
    assert record["obligations"]
    check_retry(record, old, old)
    assert not record["obligations"]


def test_unpriced_neighbor_stays_pending():
    old = {k: dict(results=[]) for k in ("phase_stress", "output_stress", "dc_screen")}
    record = {}
    attach_retry(record, old, ("neck", ("a",), 2, {}), [dict(net="b")], None)
    with pytest.raises(ValueError, match="unpriced"):
        check_retry(record, old, old)


def test_state_maximum_does_not_pool_rails():
    def rail(k):
        return SimpleNamespace(solve=lambda w: (np.array([sum(k/w)]), -k[None]/w**2),
                               loads=np.array([[1., -2., 1.]]))
    def drops(w):
        return np.array([w[0], .1, 10., .1]), np.array([[1., 0.]] + [[0., 0.]]*3)
    c = SimpleNamespace(x=[0, 1], total=4, low=1, slew=np.array([2.]), drops=drops,
                        rails=[rail(np.array(k)) for k in ([4., 1.], [1., 4.])])
    assert balanced(c)[0] > 2.1
    assert balanced(c, state_drop=True)[0] <= 2.00001


def test_terminal_scope_survives_reference_change():
    from haslam.stage.film_sheet import terminal_changes

    loads = {"a": .1, "b": 1., "c": -1.1}
    old = {"a": 1., "b": 5., "c": 0.}
    new = {"a": 11.5, "b": 14., "c": 10.}
    assert [x["delta_mV"] for x in terminal_changes(old, new, loads)] == [.5, -1.]
    with pytest.raises(ValueError):
        terminal_changes(old, dict(new, d=0.), loads)


def test_floating_contact_and_off_grid_boundary():
    pads = {"a": box(.13, .13, .84, .89), "b": box(5.1, .1, 5.9, .9),
            "floating": box(2.7, .25, 3.1, .75)}
    sheet = FilmSheet(box(0, 0, 6, 1), pads, thickness_mm=.035, pitch_mm=.2)
    row, = sheet.solve([dict(a=1., b=-1., floating=0.)], rho=.0001)
    v = row["terminal_mV"]
    assert v["a"] > v["floating"] > v["b"]


@pytest.mark.parametrize("field", ["loss_W", "drop_mV", "rise_K"])
def test_retry_cannot_hide_regression(field):
    from copy import deepcopy

    parent = dict(phase_stress=dict(results=[]), output_stress=dict(results=[]),
                  dc_screen=dict(results=[dict(net=k, state="nominal", loss_W=.1, drop_mV=1,
                                               rise_K=1) for k in ("a", "b")]))
    record = {}
    attach_retry(record, parent, ("neck", ("a",), 2, {}), [dict(net="b")], None)
    trial = deepcopy(parent)
    trial["dc_screen"]["results"][0][field] *= .5
    trial["dc_screen"]["results"][1][field] *= 1.001
    with pytest.raises(ValueError, match="regression"):
        check_retry(record, parent, trial)
    assert record["obligations"] == ["a", "b"]


def test_split_and_lead_resistance():
    from haslam.stage.film_sheet import share_current

    pads = {"left": box(0, 0, 1, 1), "right": box(5, 0, 6, 1), "load": box(2.5, 0, 3.5, 1)}
    sheet = FilmSheet(box(0, 0, 6, 1), pads, thickness_mm=.035, pitch_mm=.125)
    groups = dict(left="p", right="p", load="q")
    zero = dict.fromkeys(pads, 0.)
    loads = [dict(p=3, q=-3), dict(p=-3, q=3)]
    a, b = share_current(sheet, groups, zero, loads, rho=.0001)
    assert a["land_A"]["left"] == pytest.approx(1.5)
    assert b["land_A"]["left"] == pytest.approx(-1.5)
    assert a["total_mW"] == pytest.approx(b["total_mW"])
    c, _ = share_current(sheet, groups, dict(zero, left=.001), loads, rho=.0001)
    assert 0 < c["land_A"]["left"] < 1.5
    assert c["total_mW"] > a["total_mW"]
    with pytest.raises(ValueError):
        list(share_current(sheet, {}, zero, loads, rho=.0001))


def test_contact_rms_uses_interface_power():
    row, = strip(.125).solve([dict(a=1., b=-1.)], rho=.0001)
    assert sum(x*x for x in row["rms_contact_A_mm2"].values()) * .1 == pytest.approx(
        row["contact_mW"])


def test_contact_identity_and_hidden_rms():
    from haslam.stage.neighbor import audit

    before = {(h, 0): ([[2., 1., 1.], [2., 1., 1.]], 4.) for h in (.25, .125)}
    after = {k: ([[1., 1., 1.], [1., 1., 1.]], 3.) for k in before}
    old = {k: {"a": 2., "b": 1.} for k in before}
    new = {k: {"a": 1., "b": 1.01} for k in before}
    def compare():
        return audit(before, after, path_limit_K=10., board_limit_K=10.,
                     contact_rms=(old, new))
    assert compare()["reasons"] == ["individual contact RMS"]
    assert compare()["contact_changes"][0]["delta_A_mm2"]["b"] == pytest.approx(.01)
    del new[.125, 0]["b"]
    with pytest.raises(ValueError):
        compare()
