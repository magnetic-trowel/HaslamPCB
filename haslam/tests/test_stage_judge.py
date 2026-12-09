# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PST17 judge-speed helpers (tools/research/power): space mapping and the learned screen on synthetic data."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "research" / "power"))
import space_mapping as SM  # noqa: E402
import surrogate as S  # noqa: E402


def _rows(n_groups=4, n=12, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for g in range(n_groups):
        scale = 10 ** rng.uniform(-3, -1)
        for i in range(n):
            R = rng.uniform(2, 8)
            L = rng.uniform(1, 4)
            nv = rng.choice([4, 8, 12])
            cost = scale * R * (1 - 0.01 * nv) * math.exp(rng.normal(0, 0.03))
            rows.append(dict(key=f"g{g}|{i}", group=f"r|b{g}|c", board=f"b{g}", human=False,
                             copper=dict(margin=1.0, sw_scale=1.0, n_vias=float(nv), bias=0.0), moved={},
                             x={"log_quote_R": math.log10(R * 1.3), "log_quote_L": math.log10(L), "cp.n_vias": nv},
                             y={"cost_W": cost, "L_loop_nH": 0.9 * L}))
    return rows


def test_surrogate_ranks_and_lobo():
    rows = _rows()
    m = S.fit(rows, "cost_W", "ridge")
    g = [r for r in rows if r["group"] == "r|b0|c"]
    assert S._rho(m.predict(g), [r["y"]["cost_W"] for r in g]) > 0.8
    res = S.lobo(rows, "cost_W", kinds=("ridge", "bag"))
    assert res["overall"]["ridge"]["groups"] == 4 and res["overall"]["ridge"]["mean"] > 0.8
    assert len(S.screen(m, g, 3)) == 3
    assert S.fit(rows, "cost_W", "bag").spread(g).shape == (len(g),)


def test_space_mapping_finds_best_with_shifted_coarse():
    rng = np.random.default_rng(1)
    c = rng.uniform(0, 2, 30)
    fine = 0.5 + 0.8 * c + rng.normal(0, 0.01, 30)     # affine-shifted coarse model
    sm = SM.SpaceMap(c[:, None], rng.uniform(0, 1, (30, 3)), prior=(1.0,))
    calls = 0
    while True:
        nxt = sm.ask(1)
        if not nxt:
            break
        sm.tell(nxt[0], fine[nxt[0]])
        calls += 1
    assert int(np.argmin(fine)) in sm.judged and calls < 30
    assert abs(sm.b[0] - 0.8) < 0.3
    assert SM.next_candidates(c[:, None], np.zeros((30, 1)), {}, k=2) == list(np.argsort(c)[:2])


def test_simulate_group():
    res = SM.simulate_group([r for r in _rows() if r["group"] == "r|b1|c"])
    assert res["n"] == 12 and 1 <= res["calls_at_stop"] <= 12


def test_full_view_counts_only_the_stage_parts_junctions():
    from haslam.stage import terms as T
    ob = lambda ref, u: dict(id="temp.junction", values=[100.0], u=[u], scope=dict(kind="heat", part=ref),
                             reference=dict(value=125.0))
    ev = dict(cells=[], observations=[ob("U1", 0.4), ob("U9", 2.1)])
    assert T.limit_u(T.full_view(ev, "cell:buck:U1", parts={"U1", "L1"}))["temp.junction"] == 0.4
    assert T.limit_u(T.full_view(ev, "cell:buck:U1"))["temp.junction"] == 2.1     # no board to read: every part


def test_cost_counts_the_stage_parts_loss_at_their_temperature_over_ambient():
    """loss.part at the junction temperature over the same part at ambient (scope loss_at_ambient) is layout watts for the
    stage's own parts only; a part elsewhere, or a loss.part without the ambient value (an older evaluator), adds nothing."""
    from haslam.stage import terms as T
    lp = lambda ref, w, amb: dict(id="loss.part", values=[w], u=[0.0], reference=dict(value=None),
                                  scope=dict(kind="part_loss", part=ref, **({"loss_at_ambient": [amb]} if amb is not None else {})))
    cu = dict(id="loss.copper", values=[0.010], u=[0.1], scope=dict(kind="dc_loss"), reference=dict(value=0.1))
    ev = dict(cells=[], observations=[cu, lp("U1", 0.300, 0.290), lp("L1", 0.050, 0.048), lp("U9", 1.0, 0.5),
                                      lp("C1", 0.001, None)])
    v = T.full_view(ev, "cell:buck:U1", parts={"U1", "L1", "C1"})
    assert T.cost_W(v) == pytest.approx(0.010 + 0.010 + 0.002)
    assert T.cost_W(T.full_view(dict(cells=[], observations=[cu]), "cell:buck:U1", parts={"U1"})) == pytest.approx(0.010)
