# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import numpy as np
import pytest

from haslam.stage import cycle


@pytest.mark.parametrize("k", [.1, .42, .8, .95])
@pytest.mark.parametrize("ripple", [0., .7, 3.9])
def test_average_matches_direct_waveform_quadrature(k, ripple):
    # Each row represents a different linear branch response.
    a, b, c = np.random.default_rng(2).normal(size=(3, 48))
    q = [v**2 for v in (a, b, a+b, c, a+c)]
    mean, pulse = cycle.average(q, 2., k, ripple)
    integral = 0.
    for s, weight in ((0, 1-k), (1, k)):
        # Two Gauss nodes integrate quadratic power exactly.
        for sign in (-1, 1):
            i = 2. + sign * ripple / np.sqrt(12)
            integral += weight/2 * (a*i + b*k*2 + c*(s*i-k*2))**2
    np.testing.assert_allclose(mean, (2*a + 2*k*b)**2, atol=1e-12)
    np.testing.assert_allclose(mean+pulse, integral, atol=1e-12)
    assert np.all(pulse >= 0)


def test_dcm_and_bad_basis_fail_closed():
    with pytest.raises(ValueError):
        cycle.average([1.]*5, 1., .5, 2.)
    with pytest.raises(ArithmeticError):
        cycle.average([1., 100., 1., 1., 1.], 1., .5, 0.)


def converter(kind):
    buck = kind == "buck"
    def part(ref, *nets):
        return NS(ref=ref, uuid=ref, pads=[NS(number=str(i), net=n) for i, n in enumerate(nets, 1)])
    parts = [part("ic", "v", "g", "sw", "v", "g"), part("coil", "sw", "o" if buck else "v"),
             part("cap", "v" if buck else "o", "g")]
    loop = [("ic", ["1" if buck else "3", "2"]), ("cap", ["1", "2"])]
    switches = dict(low="ic", high="ic" if buck else None)
    if not buck:
        switches["rectifier"] = "diode"
        parts.append(part("diode", "sw", "o"))
        loop.append(("diode", ["1", "2"]))
    return NS(footprints=parts), dict(controller="ic", inductor="coil", switches=switches, loop=loop, caps=["cap"],
                                      vin="v", vout="o", sw="sw", gnd="g", **{"class": kind})


@pytest.mark.parametrize("kind", ["buck", "boost"])
def test_terminal_balance_and_identity(kind):
    board, cell = converter(kind)
    a, b, c = cycle.paths(board, cell)
    for path in [a, b, c]:
        assert sum(path.values()) == 0
        assert "ic.4" not in path and "ic.5" not in path
    def currents(flow):
        return {n: sum(flow.get(f.ref+"."+p.number, 0) for f in board.footprints
                       for p in f.pads if p.net == n) for n in ("v", "o", "g", "sw")}
    assert currents(c) == dict(v=0, o=0, g=0, sw=0)
    assert currents(cycle.combine(a, b, 2, 1)) == (
        dict(v=-1, o=2, g=-1, sw=0) if kind == "buck" else dict(v=-2, o=1, g=1, sw=0))
    cell["loop"][0][1].append("5")
    with pytest.raises(ValueError, match="unambiguous"):
        cycle.paths(board, cell)


@pytest.mark.parametrize("kind", ["buck", "boost"])
def test_hot_power_balance_and_no_mutation(monkeypatch, kind):
    board, cell = converter(kind)
    buck = kind == "buck"
    refs = ["ic", "coil"] if buck else ["ic", "coil", "diode"]
    board.stackup = NS(gaps=[1.5])
    grid = NS(board=board, names=["F.Cu", "B.Cu"], active=None, pitch=.35)

    class Scene:
        missing = unknown = junctions = sinks = []
        rows = []
        q = np.array([.001])

        def __init__(self, *args, **kw):
            self.refs, self.grid = refs, grid

        def solve_sources(self, network):
            return dict(state="estimated", excess_K=1., total_W=float(self.q.sum() + self.p.sum() + 15*self.s.sum()))

    monkeypatch.setattr(cycle.thermal, "Scene", Scene)
    monkeypatch.setattr(cycle.thermal, "Thermal", lambda *args, **kw: object())
    monkeypatch.setattr(cycle.escape, "_current_width", lambda b, i, layer: i)
    exits = [dict(net=n, port=dict(w_mm=.2, layer="F.Cu")) for n in ("v", "o", "g")]
    plan = dict(parts={r: dict(source="model") for r in refs}, ambient=25, h=10)
    op = dict(V_in=12 if buck else 5, V_out=5 if buck else 12, I=1., f=1e6, L_ind=22e-6)
    dev = dict(ctrl="ic", ind="coil", rect=None if buck else "diode",
               edge={}, ron=.03, dcr=.05, alpha=.003, vf=.4)
    model = cycle.Cycle(NS(board=board, fills={}), exits, cell, plan)
    r = model.solve(plan, op, dev)
    assert r["state"] == "conditional" and not r["verified"]
    assert r["input_A"]*op["V_in"] == pytest.approx(op["V_out"] + r["total_W"], abs=1e-5)
    assert r["widths"]["o"]["narrow"]
    assert r["violations"] == ["thermal limit", "exit width"]
    assert plan["parts"]["ic"] == dict(source="model")
    assert model.solve(plan, op, dev, max_steps=1)["state"] == "nonconverged"
    assert model.solve(plan, dict(op, I=.001), dev)["state"] == "possible DCM"
    with pytest.raises(ValueError, match="independent"):
        model.solve(plan, dict(op, I_switch=9.), dev)
    with pytest.raises(ValueError, match="inductance"):
        model.solve(plan, dict(op, L_ind=float("nan")), dev)
    plan["parts"]["ic"]["source"] = "specified"
    with pytest.raises(ValueError, match="specified"):
        model.solve(plan, op, dev)


def test_launch_only_appends_on_correct_terminal(monkeypatch, tmp_path):
    from haslam.stage import cycle_moves as moves
    board, cell = converter("boost")
    coil = board.footprints[1]
    coil.side = "F"
    pad = coil.pads[1]
    pad.x, pad.y, pad.layers = 1., 2., ["F.Cu"]
    src = tmp_path / "input"
    src.write_text("unchanged")
    tracks = []
    monkeypatch.setattr(moves, "load", lambda p: board)
    monkeypatch.setattr(moves.writer, "stage", lambda s, d, name: d / name)
    monkeypatch.setattr(moves.writer, "append_items", lambda *a, **kw: tracks.extend(kw["tracks"]))
    monkeypatch.setattr(moves.escape, "lane_width", lambda b, n, i, l: .4232)
    exits = [dict(net="v", port=dict(w_mm=.3, design_current_A=4., x=42))]
    args = src, tmp_path/"out", exits, cell
    with pytest.raises(ValueError, match="cardinal"):
        moves.direct_launch(*args, (1, 1), amps=2., reach_mm=3.)
    _, new = moves.direct_launch(*args, (0, -1), amps=2., reach_mm=3.)
    assert tracks[0][:5] == ("v", "F.Cu", .424, (1., 2.), (1., -1.))
    assert new[0]["port"]["design_current_A"] == 4.
    assert exits[0]["port"]["x"] == 42 and src.read_text() == "unchanged"
