# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M3 pipeline pieces (haslam.stage.integrate) on synthetic inputs; opt-in hooks are no-ops by default."""
import json

import numpy as np
import pytest
from shapely.geometry import box

from haslam.route.critical_grid import Grid, stage_soft_cost
from haslam.route.hotloop import hard_zone
from haslam.stage import integrate as SI


def test_exchange_rate_takes_the_cheapest_leaner_member():
    objs = ["watts", "emission", "resources"]
    par = [dict(trial=1, values=[1.0, 0, 10.0]), dict(trial=2, values=[1.5, 0, 5.0]), dict(trial=3, values=[3.0, 0, 4.0]),
           dict(trial=4, values=[2.0, 0, 12.0])]
    assert SI.exchange_rate(par, objs, 1) == pytest.approx(0.1)          # (1.5 - 1) / (10 - 5)
    assert SI.exchange_rate(par, objs, 3) is None                         # the leanest member
    assert SI.exchange_rate(par, ["watts", "emission"], 1) is None        # no resources objective


def test_soft_cost_formula_and_own_net():
    g = Grid(0.0, 0.0, 2.0, 2.0, 0.5)
    item = dict(layer="F.Cu", net="GND", raster=np.full((4, 4), 0.02), x0=0.0, y0=0.0, pitch=0.5, mask=box(0, 0, 1, 1),
                clearance=0.2, lambda_W_per_mm2=0.01)
    c = stage_soft_cost(g, [item], "SIG", "F.Cu", 0.2)
    want = 0.02 * (0.2 + 0.4) / (0.01 * (0.2 + 0.2))
    i, j = g.ij(0.5, 0.5)
    assert c[j, i] == pytest.approx(want)
    i, j = g.ij(1.75, 1.75)
    assert c[j, i] == 0.0                                                  # outside the soft zone
    assert not stage_soft_cost(g, [item], "GND", "F.Cu", 0.2).any()       # its own net joins the pour
    assert not stage_soft_cost(g, [item], "SIG", "B.Cu", 0.2).any()
    assert not stage_soft_cost(g, [dict(item, lambda_W_per_mm2=None)], "SIG", "F.Cu", 0.2).any()


def test_hard_zone_holds_stage_copper_not_soft():
    assert hard_zone("haslam-pst:cell:buck:U1:vin")
    assert not hard_zone("haslam-pst:cell:buck:U1:spread")
    assert hard_zone("haslam-crit:x") and not hard_zone("GND pour") and not hard_zone(None)


def test_plan_stage_fields_default_empty():
    from haslam.route.constraints import Plan
    assert Plan(copper=["F.Cu"]).stage_soft == []


def test_module_files_by_board_id(tmp_path):
    root = tmp_path / "mods"
    (root / "board-a").mkdir(parents=True)
    (root / "board-a" / "cell_buck_U1.module.json").write_text(json.dumps({"schema": "haslam.module/1"}))
    task = tmp_path / "boards" / "board-a" / "tasks" / "joint" / "input.kicad_pcb"
    assert [f.name for f in SI.module_files(task, root)] == ["cell_buck_U1.module.json"]
    assert SI.module_files(tmp_path / "boards" / "board-b" / "x.kicad_pcb", root) == []


def test_stage_key_orders():
    good = dict(score=[0, 0, 0.010], cells={})
    worse = dict(score=[0, 0, 0.020], cells={})
    hard = dict(score=[1, 0, 0.001], cells={})
    k = lambda s, u=0, e=0, mode="tiebreak": SI.stage_key(None, u, e, mode=mode, score=s)[0]
    assert k(good) < k(worse)
    assert k(hard) < k(good, u=1)                      # tiebreak: completion first (plx/rank-physics order)
    assert k(good, u=1, mode="pst5") < k(hard, mode="pst5")   # pst5: hard physics before clean


def test_add_module_layouts_rigid_replaces(monkeypatch, tmp_path):
    from haslam.stage import macro
    (tmp_path / "a.module.json").write_text("{}")

    class Mac:
        layouts = ["own1", "own2"]
    m = Mac()
    monkeypatch.setattr(macro, "placer_layout", lambda P, mac, mod: "stage")
    P = type("P", (), {"parts": {}})()
    macro.add_module_layouts(P, [m], tmp_path)
    assert m.layouts == ["stage", "own1", "own2"]
    m.layouts = ["own1"]
    macro.add_module_layouts(P, [m], tmp_path, rigid=True)
    assert m.layouts == ["stage"]
