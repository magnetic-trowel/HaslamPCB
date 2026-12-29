# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Guard role permissions and independently check the thermal search direction."""
from copy import deepcopy
import json

import numpy as np
import pytest

from haslam.materials import K_CU
from haslam.review import assist, copper_balance, copper_hybrid, copper_spread, stage, trade
from haslam.review.summary import digest
from test_review_r9branch import scene
from test_review_r9switching import stimulus


def test_sheet_sensitivity_matches_direct_energy_difference():
    # One reference P1 triangle of area 1/2 with an independent linear
    # conductance matrix. Positive dK lowers p.T inv(K) p.
    tri = np.array([[[0., 0.], [1., 0.], [0., 1.]]])
    t = .035
    q = np.array([.2, .6, .1])
    stiffness = np.array([[2., -1., -1.], [-1., 1., 0.], [-1., 0., 1.]])
    matrix = stiffness + np.diag([.01, .02, .03])
    dc = np.linalg.solve(matrix, q)
    change = K_CU*1.e-3*t*.5*stiffness
    step = .0001
    direct = q @ (np.linalg.solve(matrix-step*change, q)-
                  np.linalg.solve(matrix+step*change, q))/(2*step)
    for rotation in ([0,1,2], [0,2,1], [1,2,0]):
        score = copper_spread._density(tri[:, rotation]+100., (dc[rotation]+31.)[None],
                                       np.array([.5]), t)[0]
        assert .5*score == pytest.approx(direct, rel=1.e-6, abs=1.e-10)
    assert copper_spread._density(tri, np.ones((1,3)), np.array([.5]), t)[0] == 0.


def test_compact_contrast_cannot_displace_existing_top_three():
    proposal = dict(id="a", kind="pulse-transfer", source="contact-channels", estimated_layout_W=1.)
    control = dict(id="b", kind="paired", estimated_layout_W=2.)
    old = dict(id="c", kind="paired")
    compact = dict(id="d", kind="pulse-compact", source=copper_balance.SOURCE, estimated_layout_W=.2)
    designer = dict(id="e", kind="projected")
    first = [proposal, control, old]
    for roles in (first, first+[designer], first+[dict(id="f",kind="safe",thermal_reserve=True)]):
        prior = copper_hybrid.prioritize(roles)
        new = copper_hybrid.prioritize([compact, *roles])
        assert new[:3] == prior[:3]
        assert new[3] == compact
        assert new[4:] == prior[3:]


def test_hold_exact_compact_subset_only(tmp_path):
    s, _, _ = scene(tmp_path)
    active = next(t for t in s.board.tracks if t.net=="V")
    other = next(t for t in s.board.tracks if t.net=="Z")
    g = {k:[dict(net="V"),dict(net="Z")] for k in ("vias","pours","tracks")}
    original = dict(width={"V":.4,"Z":.9}, tracks={active.uuid:.5,other.uuid:.8},
                    geometry=dict(g,pending=["Refill and compare contacts."]))
    keep = deepcopy(original)
    held = copper_balance._held(s, original, "V")
    assert held["tracks"] == {other.uuid:.8}
    assert held["width"] == {"Z":.9}
    assert all(held["geometry"][k] == [dict(net="Z")] for k in g)
    assert held["geometry"]["pending"] == original["geometry"]["pending"]
    assert original == keep


parametrize = pytest.mark.parametrize


@parametrize("thermal", [False, True])
def test_complete_island_request_and_operating_coverage(tmp_path, thermal):
    snap, original, _ = scene(tmp_path)
    loads = {n:q["injection_A"] for n,q in original["results"].items()}
    checks = stimulus()
    node = checks["switching"]["nodes"].pop("S")
    node.update(explore_width=True)
    checks["switching"]["nodes"]["V"] = node
    checks["compact_nets"] = ["V"]
    checks["loops"] = {"bypass":dict(drive=[["V","A.1","B.1"],["Z","D.1","C.1"]],
                                   external_links=[["B.1","D.1"],["C.1","A.1"]])}
    if thermal:
        checks["heat"] = dict(ambient_C=25., part_W={"A":.1}, h_W_m2K=10.)
    report = trade.measure(snap, loads, checks, .5)
    policy = assist.intent(snap, loads, checks)
    report["results"] = {n:snap.solve(n,d,pitch=.5,sections=True) for n,d in loads.items()}
    report["assist"] = assist.build(snap,report,loads,policy,pitch=.5,loops=checks["loops"])
    variants = report["assist"]["variants"]
    alt, = [v for v in variants if v.get("source") == copper_balance.SOURCE]
    assert variants.index(alt) == 3
    parent, = [v for v in variants if digest(v["edit"]) == alt["parent_edit_sha256"]]
    assert parent["edit"]["geometry"]["vias"] == alt["edit"]["geometry"]["vias"]
    assert parent["edit"]["geometry"]["tracks"] == alt["edit"]["geometry"]["tracks"]
    detail = alt["switch_trade"]
    assert 0 < detail["added_mm2"] < detail["full_added_mm2"]
    assert detail["full_conduction_W"] < detail["island_conduction_W"] < detail["held_conduction_W"]
    result = alt["switch_forecast"]
    assert result["carrier_area_mm2"] > 0 and result["linked_area_mm2"] > 0
    assert result["charge_W"] == alt["estimated_charge_W"]
    if thermal:
        assert result["board_rise_K"] >= result["contact_rise_K"]["A"] > 0
        assert detail["spreading_fraction"] > 0
    else:
        assert "heat_unavailable" in result and "board_rise_K" not in result
        assert "spreading_fraction" not in detail
    rows = assist.options(report)["trials"]
    assert next(r for r in rows if r["id"] == parent["id"])["compact_alternative"]["id"] == alt["id"]
    json.dumps(rows, allow_nan=False)
    assert not stage.stage(snap, report, alt["id"], tmp_path/"alternate")["refilled"]
