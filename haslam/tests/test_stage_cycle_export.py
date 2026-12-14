# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
from types import SimpleNamespace as NS

import numpy as np
import pytest

from haslam.stage import cycle, cycle_export
from test_stage_cycle import converter


def fixture(kind="buck"):
    board, cell = converter(kind)
    for ref, rail in [("in", "v"), ("out", "o")]:
        board.footprints.append(NS(ref=ref, uuid=ref, pads=[
            NS(number="1", net=rail), NS(number="2", net="g")]))
    return board, cell, dict(feed={"in.1": 1., "in.2": 1.}, load={"out.1": 1., "out.2": 1.})


@pytest.mark.parametrize("kind", ["buck", "boost"])
def test_external_basis_returns_and_waveform(kind):
    board, cell, kw = fixture(kind)
    _, (a, b, c) = cycle_export.bind(board, cell, **kw)
    iin, io = (1., 3.) if kind == "buck" else (3., 1.)
    mean = cycle.combine(a, b, 3., 1.)
    assert [mean[k] for k in ("in.1", "in.2", "out.1", "out.2")] == [iin, -iin, -io, io]
    for state in (0, 1):
        currents = cycle.combine(mean, c, 1., 3*state-1)
        for key in ("in.1", "in.2", "out.1", "out.2"):
            assert currents[key] == mean[key]
        for net in ("v", "o", "g", "sw"):
            assert sum(currents.get(f.ref+"."+p.number, 0) for f in board.footprints
                       for p in f.pads if p.net == net) == 0


def async_board():
    board, cell, kw = fixture()
    cell["switches"].update(low="d", rectifier="d")
    cell["loop"] = [("ic", ["1", "3"]), ("d", ["1", "2"]), ("cap", ["1", "2"])]
    board.footprints.append(NS(ref="d", uuid="d", pads=[
        NS(number="1", net="sw"), NS(number="2", net="g")]))
    pad = board.footprints[0].pads[2]
    pad.kind = "smd"
    pad.uuid = "lead"
    tab = deepcopy(pad)
    tab.uuid = "tab"
    board.footprints[0].pads.append(tab)
    return board, cell, kw


@pytest.mark.parametrize("share", [0., .5, 1.])
def test_split_no_double_count_or_board_mutation(share):
    board, cell, kw = async_board()
    with pytest.raises(ValueError):
        cycle_export.bind(board, cell, **kw)
    split = {"ic.3": {"lead": share, "tab": 1-share}}
    _, (a, b, c) = cycle_export.bind(board, cell, split=split, **kw)
    mean = cycle.combine(a, b, 3., 1.)
    assert mean["ic.3"] == share and mean["ic.3~1"] == 1-share
    assert mean["d.1"] == 2 and mean["d.2"] == -2
    assert mean["coil.1"] == -3 and mean["coil.2"] == 3
    assert c["ic.3"] + c["ic.3~1"] == 1
    assert board.footprints[0].pads[-1].number == "3"


@pytest.mark.parametrize("weights", [{"lead": 1}, {"lead": 1, "tab": 1}, {"lead": -1, "tab": 2},
                                     {"lead": 0, "tab": np.nan}, {"alias": .5, "tab": .5}])
def test_invalid_splits(weights):
    board, cell, kw = async_board()
    with pytest.raises(ValueError, match="split"):
        cycle_export.bind(board, cell, split={"ic.3": weights}, **kw)


@pytest.mark.parametrize("feed", [{"in.1": 1}, {"in.1": 1, "in.2": -1},
                                  {"ic.4": 1, "in.2": 1}, {"out.1": 1, "in.2": 1},
                                  {"in.1": 1, "in.2": np.inf}, {"missing": 1}])
def test_endpoint_rejections(feed):
    board, cell, kw = fixture()
    with pytest.raises(ValueError):
        cycle_export.bind(board, cell, feed=feed, load=kw["load"])


def floor_args():
    dev = dict(ctrl="ic", ind="coil", rect="d", alpha=.003, ron=.06, ron_sync=.06, dcr=.08, vf=.4)
    op = dict(V_in=12., V_out=5., I=3., f=1e6)
    plan = dict(h=10., area=2300., ambient=25., parts={
        r: dict(source="model", W=.1) for r in ("ic", "coil", "d")})
    return plan, op, dev


@pytest.mark.parametrize("mode", ["buck", "async", "boost"])
def test_floor_is_lower_than_balanced_conduction(mode):
    plan, op, dev = floor_args()
    kind = "buck" if mode == "async" else mode
    if mode == "buck":
        dev["rect"] = None
    if mode == "boost":
        op.update(V_in=5., V_out=12.)
    r = cycle_export.cooling_floor(plan, kind, op, dev)
    assert r["state"] == "additional_cooling" and not r["verified"]
    assert r["minimum_extra_W_K"] == pytest.approx(r["floor_W"]/10 - .046)
    for i in np.linspace(op["I"]*op["V_out"]/op["V_in"], 2.99 if kind == "buck" else 12, 201):
        power = op["V_in"]*i - op["I"]*op["V_out"]
        winding = 3. if kind == "buck" else i
        switch = {"buck": 9., "async": 3*i, "boost": i*(i-3)}[mode]
        catch = {"buck": 0., "async": 3-i, "boost": 3.}[mode]
        loss = (winding**2*.08*(1+cycle.materials.ALPHA_CU*(25-cycle.materials.T_REF_C))
                + switch*.06*(1+.003*(25-cycle.heat.R_ON_T_REF_C)) + catch*.4)
        if power >= loss:
            assert power >= r["floor_W"] - 1e-10


@pytest.mark.parametrize("ron_sync", [.02, .06, .12])
def test_synchronous_floor_prices_each_switch(ron_sync):
    """Every balanced synchronous point with its own high- and low-side R_on loses at least the floor."""
    plan, op, dev = floor_args()
    dev.update(rect=None, ron_sync=ron_sync)
    r = cycle_export.cooling_floor(plan, "buck", op, dev)
    k = lambda alpha, ref: 1 + alpha*(25-ref)
    rw = .08*k(cycle.materials.ALPHA_CU, cycle.materials.T_REF_C)
    rh, rl = .06*k(.003, cycle.heat.R_ON_T_REF_C), ron_sync*k(.003, cycle.heat.R_ON_T_REF_C)
    io = op["I"]
    balanced = []
    for d in np.linspace(op["V_out"]/op["V_in"], .999, 2001):
        power = op["V_in"]*d*io - io*op["V_out"]
        loss = io**2*(rw + d*rh + (1-d)*rl)
        if power >= loss:
            balanced.append(power)
            assert power >= r["floor_W"] - 1e-10
    assert balanced and min(balanced) == pytest.approx(r["floor_W"], rel=1e-2 if rh >= rl else 1)


def test_cooling_unknowns_are_not_qualifications():
    plan, op, dev = floor_args()
    for invalid in (dict(sinks=[{}]), dict(unknown=["x"]), dict(h=0), dict(area=np.nan)):
        with pytest.raises(ValueError):
            cycle_export.cooling_floor(plan | invalid, "buck", op, dev)
    assert cycle_export.cooling_floor(plan | dict(h=1000), "buck", op, dev)["state"] == "not_ruled_out"


def test_contact_quadrature_matches_analytical_rms():
    class Sheet:
        @staticmethod
        def solve(samples, *args, **kwargs):
            a = np.array(samples)
            p = (a*a).sum(axis=1)
            return NS(volts=a, total_W=p, board_W=p, lead_W=0*a, contact_A=a,
                      rms_contact_A_mm2=abs(a)/2)
    point = dict(state="conditional", input_A=1., output_A=3., ripple_pp_A=.5)
    args = dict(specific=.001, groups=[0, 1, 2])
    basis = [[-1, 1, 0], [0, -1, 1], [0, -1, 1]]
    r = cycle_export.contact_probe(Sheet(), basis, point, **args)
    np.testing.assert_allclose(r["mean_A"], [-3, 2, 1])
    np.testing.assert_allclose(np.square(r["rms_A"]), (9+.25/12)*np.array([1., 2/3, 1/3]))
    assert r["total_W"] == pytest.approx(2*(9+.25/12))
    with pytest.raises(ValueError):
        cycle_export.contact_probe(Sheet(), np.ones((3, 2)), point, **args)


def test_split_sync_switch_outside_loop():
    board, cell, kw = fixture()
    pad = board.footprints[0].pads[2]
    pad.uuid, pad.kind = "lead", "smd"
    tab = deepcopy(pad)
    tab.uuid = "tab"
    board.footprints[0].pads.append(tab)
    _, (a, _, _) = cycle_export.bind(board, cell, split={"ic.3": {"lead": .1, "tab": .9}}, **kw)
    assert a["ic.3"] == .1 and a["ic.3~1"] == .9


def test_converter_balance_excludes_neighbor_power(monkeypatch):
    board, cell, kw = fixture()
    board.stackup = NS(gaps=[1.5])
    plan, op, dev = floor_args()
    dev.update(rect=None, edge={})
    plan["parts"].pop("d")
    plan["parts"]["neighbor"] = dict(source="model", W=2., slope=0.)
    op.update(L_ind=1e-4)

    class Scene:
        missing = unknown = junctions = sinks = []
        refs = ["ic", "coil", "neighbor"]

        def __init__(self, b, fills, plan, exits, **options):
            assert exits is None
            self.grid = NS(board=b, names=["top", "bot"], active=None, pitch=.35)
            self.q = np.array([.001*plan["injection"].get("in.1", 0.)**2])
            self.rows = [dict(state="nominal", loss_W=self.q.sum(), net="v")]

        def solve_sources(self, network):
            return dict(state="estimated", excess_K=2., copper_W=self.q.sum(),
                        total_W=self.q.sum()+self.p.sum(),
                        packages={k: dict(hot_W=w) for k, w in zip(self.refs, self.p)})

    monkeypatch.setattr(cycle.thermal, "Scene", Scene)
    monkeypatch.setattr(cycle.thermal, "Thermal", lambda *a, **kw: object())
    model = cycle_export.Export(board, {}, cell, plan, **kw)
    r = model.solve(plan, op, dev)
    assert r["state"] == "conditional" and not r["verified"]
    assert r["conversion_loss_W"] == pytest.approx(r["total_W"]-2)
    assert r["input_A"]*12 == pytest.approx(15+r["conversion_loss_W"], abs=1e-5)
    assert r["reference_rails_W"]["v"] == pytest.approx(.001*r["input_A"]**2)
    from haslam.stage import cycle_barrels
    with pytest.raises(ValueError, match="stale"):
        cycle_barrels.spectrum(model, dict(r, switching_Hz=2*op["f"]), "v")
    model.terminals["load"]["out.1"] = 2.
    with pytest.raises(ValueError, match="terminals"):
        model.solve(plan, op, dev)


def test_incomplete_feed_is_unsupported(monkeypatch):
    feeds = NS(feeds={"rail": {"cell": dict(src="cell:id", ctrl=None, ind="L", rect="D")}})
    monkeypatch.setattr(cycle.dc, "_nominal_plan", lambda *a, **kw: (None, feeds, {}))
    with pytest.raises(ValueError, match="identity"):
        cycle.device(None, {}, dict(id="id"), {})


def test_feed_offer_uses_hot_bound_and_signed_contacts():
    _, cell, _ = fixture()
    r = dict(state="conditional", input_A=1., mean_injection={"in.1": 1., "ic.1": -1.})
    path = dict(net="v", state="nominal", rise_K=9., rise_delta_K=.5)
    audit = dict(path=path, load_A=1., contacts=r["mean_injection"].copy())
    kw = dict(width_mm=.386, step_mm=.05)
    assert cycle_export.feed_offer(cell, [(r, audit)], **kw) is None
    hot = dict(audit, path=dict(path, rise_K=25.6))
    row = cycle_export.feed_offer(cell, [(r, audit), (r, hot)], **kw)
    assert not row["verified"] and row["full_output_width_mm"] == pytest.approx(.65)
    for bad in (dict(hot, load_A=2.), dict(hot, contacts={"in.1": -1.}),
                dict(hot, path=dict(path, rise_K=np.nan))):
        with pytest.raises(ValueError):
            cycle_export.feed_offer(cell, [(r, bad)], **kw)
