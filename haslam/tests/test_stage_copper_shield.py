# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace

import numpy as np
import pytest
import shapely as sh
from haslam.em.mesh import Layer, Mesh
from haslam.em.static import Stack
from haslam.stage import copper_shield as cs
from haslam.stage.copper_reserve import Reserve


def fixture():
    m = Mesh.over(
        0, 0, 6, 4, 0.25, [Layer("top", 0.235, 0.035), Layer("bottom", 0, 0.035)]
    )
    m.rect(0, "pulse", 0.5, 0.5, 5.5, 1.5)
    m.rect(0, "victim", 0.5, 2, 5.5, 2.5)
    m.rect(1, "g", 0, 0, 1.5, 4)
    m.rect(1, "g", 4.5, 0, 6, 4)
    m.rect(1, "g", 0, 3, 6, 4)
    x, y = m.centres()
    for k in range(2):
        m.terminal(str(k) + "a", k, mask=(abs(x - 1) < 0.5) & (abs(y - 1) < 0.5))
        m.terminal(str(k) + "b", k, mask=(abs(x - 5) < 0.5) & (abs(y - 1) < 0.5))
    m.part("0b", "1b")
    freqs = (5e5, 3e7)
    return SimpleNamespace(
        m=m,
        sw_net="pulse",
        stack=(Stack([0, 0.0002], [4.2]), [0.0002, 0]),
        f_fund=freqs[0],
        f_edge=freqs[1],
        lumped={v: list(m.lumped) for v in freqs},
        rscale={v: None for v in freqs},
        inj={v: {"0a": 1.0, "1a": -1.0} for v in freqs},
        source="fixture",
    )


def test_single_panel_exact_ratio_and_stale_field():
    w = fixture()
    a = cs.coupling(w, "victim")
    r = Reserve("g", "bottom", sh.box(0, 0, 1.5, 4), sh.box(0, 0, 6, 4), 0.2, 0.2, 1)
    q = cs.shield(w, a, r, price=0.5)
    assert q.intersects(r.fixed) and r.allowed.covers(q)
    with pytest.raises(ValueError):
        cs.shield(w, a, r, price=-1)
    c = (1, 6, 11)
    assert w.m.lab[c] == -1
    w.m.lab[c] = w.m.nets.index("g")
    b = cs.coupling(w, "victim")
    assert b.switch_F > a.switch_F and b.transfer_F < a.transfer_F
    assert (a.transfer_F - b.transfer_F) / (b.switch_F - a.switch_F) == pytest.approx(
        a.screening_F[c] / a.loading_F[c], rel=1e-5
    )
    with pytest.raises(ValueError):
        cs.shield(w, a, r, price=0.5)
    with pytest.raises(ValueError):
        cs.coupling(w, "pulse")


def test_image_and_closed_path():
    w = fixture()
    kernel = cs._poisson((100, 100), 1)
    assert np.all(kernel >= 0) and 0.99 < kernel.sum() < 1
    flux = cs.image_density(w, "bottom")
    assert flux[4, 12] > flux[14, 12]
    a = cs.measure(w, "victim")
    w.m.rect(1, "g", 0, 0, 6, 4)
    b = cs.measure(w, "victim")
    assert b["L_H"] < a["L_H"] and b["R_ohm"] < a["R_ohm"]
    assert b["switch_F"] > a["switch_F"] and b["transfer_F"] < a["transfer_F"]
    w.inj[w.f_edge] = {}
    with pytest.raises(ArithmeticError):
        cs.measure(w, "victim")


def test_frontier_keeps_tradeoffs_and_grid_reversals():
    a = dict.fromkeys(cs.METRICS, 2.0)
    b = dict(a, L_H=1.0)
    c = dict(a, L_H=0.5, switch_F=3.0)
    d = dict(b, L_H=1.5)
    trials = {"a": [a, a], "b": [b, b], "c": [c, c], "d": [a, d]}
    trials = {
        k: [dict(row, contract=str(i)) for i, row in enumerate(rows)]
        for k, rows in trials.items()
    }
    assert cs.frontier(trials) == ["b", "c", "d"]
    with pytest.raises(ValueError):
        cs.frontier({"x": [dict(a, contract="one")]})
    with pytest.raises(ValueError):
        cs.frontier(
            {"x": [dict(a, contract="one"), dict(a, contract="two", L_H=np.nan)]}
        )
    trials["b"][0]["contract"] = "other"
    with pytest.raises(ValueError, match="unmatched"):
        cs.frontier(trials)


def test_contract_changes_with_source_and_frequency():
    w = fixture()
    initial = cs._contract(w, "victim")
    w.inj[w.f_edge]["0a"] *= -1j
    assert initial != cs._contract(w, "victim")
    w.f_edge = w.f_fund
    with pytest.raises(ValueError):
        cs._contract(w, "victim")


def test_paired_port_mutual_and_power():
    w = fixture()
    m = w.m
    drives = [{"0a": 1.0, "0b": -1.0}, {"1a": -1.0, "1b": 1.0}]
    with pytest.raises(ValueError):
        cs.port_rl(m, drives, frequency_Hz=w.f_edge)
    m.lumped = []
    r, l = cs.port_rl(m, drives, frequency_Hz=w.f_edge)
    assert l[0, 1] < 0
    assert np.linalg.eigvalsh(l).min() > 0
    assert np.linalg.eigvalsh(r).min() > 0
    for sign in [-1, 1]:
        direct = {**drives[0], **{k: sign * v for k, v in drives[1].items()}}
        v = np.array([1, sign])
        a, b = cs.port_rl(m, [direct], frequency_Hz=w.f_edge)
        assert v @ l @ v == pytest.approx(b[0, 0], rel=1e-6, abs=1e-16)
        assert v @ r @ v == pytest.approx(a[0, 0], rel=1e-6)
    with pytest.raises(ArithmeticError, match="open"):
        cs.port_rl(m, [{"0a": 1.0, "1b": -1.0}], frequency_Hz=w.f_edge)
    with pytest.raises(ValueError):
        cs.port_rl(m, [{"0a": 1j}], frequency_Hz=w.f_edge)
