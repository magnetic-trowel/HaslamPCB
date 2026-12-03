# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The reflow land-balance judge (haslam.route.tombstone physics half) and the balancing neck pass (pad_balance)."""
import math
import shutil
from pathlib import Path

import pytest

from haslam.route import tombstone as TS

A = TS.attachment
P0603 = dict(size="0603", kind="C", pad_w=0.9, pad_l=0.95)
BENCH = Path(__file__).resolve().parents[2] / "tools/research/routing/power_width_bench/boards/buck_tssop"


def tr(w, paths=None):
    a = A(tracks=1 if w else 0, track_w_mm=w)
    if paths is not None:
        a["paths"] = paths
    return a


def test_fin_constants_1oz_on_1_6mm():
    env = TS.Env()
    assert env.lam * 1e3 == pytest.approx(5.48, abs=0.05)        # decay length, width-free
    assert env.gf == pytest.approx(2.49, abs=0.02)                # W/(m K): 2.49 mW/K per mm of width
    assert env.track_g([(1.5, 0)]) == pytest.approx(3 * env.track_g([(0.5, 0)]))


def test_symmetric_lands_balance_and_sign():
    assert TS.balance(tr(0.2), tr(0.2), P0603)["dt"] == pytest.approx(0.0, abs=1e-12)
    r = TS.balance(tr(1.5), tr(0.2), P0603)
    assert r["dt"] > 0            # the land on more copper is held back towards the board: it melts later
    assert TS.balance(tr(0.2), tr(1.5), P0603)["dt"] == pytest.approx(-r["dt"])


def test_dt_grows_with_width_and_ramp_sublinearly():
    d = [TS.balance(tr(w), tr(0.2), P0603)["dt"] for w in (0.5, 1.0, 2.0, 4.0)]
    assert d == sorted(d)
    assert d[3] < 3 * d[1]        # the part's body and the board under the land cap the asymmetry
    d1 = TS.balance(tr(1.5), tr(0.2), P0603, TS.Env(ramp=1.0))["dt"]
    d3 = TS.balance(tr(1.5), tr(0.2), P0603, TS.Env(ramp=3.0))["dt"]
    assert d3 == pytest.approx(3 * d1)


def test_allowed_dt_scales_with_torque_ratio():
    env = TS.Env()
    assert TS.allowed_dt("0805", "C", env) == pytest.approx(TS.PASTY_K)
    assert TS.allowed_dt("0402", "C", env) == pytest.approx(TS.PASTY_K * (1.0 / 2.0) ** 2)
    assert TS.torque_ratio("0201", "C") == pytest.approx(49, rel=0.02)     # hv-and-manufacturing-physics table


def test_short_neck_conductance_between_its_width_and_the_track():
    env = TS.Env()
    wide, narrow = env.track_g([(1.5, 0)]), env.track_g([(0.25, 0)])
    necked = env.track_g([(0.25, 0.5), (1.5, 0)])
    assert narrow < necked < wide
    assert env.track_g([(0.25, 50), (1.5, 0)]) == pytest.approx(narrow, rel=1e-3)   # a long neck is the thin track


def test_cut_path():
    assert TS.cut_path([(1.5, 2.0), (1.0, 3.0)], 0.3, 2.5) == [(0.3, 2.0), (0.3, 0.5), (1.0, 2.5)]
    assert TS.cut_path([(1.5, 0.0)], 0.3, 1.0) == [(0.3, 1.0), (1.5, 0.0)]      # the last piece runs on


def test_judges_by_name_and_where_they_differ():
    a, b = tr(1.0), tr(0.2)
    assert TS.judge_by("ratio", a, b, 0.9) == TS.judge(a, b, 0.9)
    assert TS.judge(a, b, 0.9) is not None
    assert TS.judge_by("physics", a, b, 0.9, P0603, TS.Env(ramp=2.0)) is None    # 1 mm into an 0603 MLCC at 2 K/s
    p0402 = dict(size="0402", kind="C", pad_w=0.54, pad_l=0.64)
    assert TS.judge(tr(0.5), tr(0.15), 0.54) is None                  # under the pad width: ratio never looks
    assert TS.judge_physics(tr(0.5), tr(0.15), p0402) is not None     # physics: 0402 tolerates 0.5 K
    with pytest.raises(ValueError):
        TS.judge_by("nope", a, b, 0.9)


def test_neck_rise_and_verdict():
    assert TS.neck_rise(0.25, 1.0, 0.0) == 0.0
    # a long piece at its IPC ampacity rises the limit; a short one far less (its ends sink the heat)
    i = TS.ipc_amps(0.25, 0.035)
    assert TS.neck_rise(0.25, 100.0, i) == pytest.approx(TS.RISE_K, rel=1e-3)
    assert TS.neck_rise(0.25, 0.5, i) < 0.1 * TS.RISE_K
    assert not TS.neck_ok(0.2, 0.5, 3.0)       # 430 A/mm^2: over the fusing density


def test_plan_neck_balances_or_reports():
    heavy = tr(1.5, [[(1.5, 5.0)]])
    assert TS.plan_neck(tr(0.5, [[(0.5, 5.0)]]), tr(0.4), P0603, [(0.5, 5.0)]) == dict(ok=True)
    env = TS.Env()
    n = TS.plan_neck(heavy, tr(0.2), dict(P0603), [(1.5, 5.0)], env=env)
    assert TS.NECK_FLOOR["0603"] <= n["w"] < 1.5 and 0 < n["len"] <= 3.0
    assert abs(n["dt"]) <= 0.9 * n["allow"] + 1e-9
    # the neck it returns is the shortest that balances
    shorter = TS.balance(dict(heavy, paths=[TS.cut_path([(1.5, 5.0)], TS.NECK_FLOOR["0603"], n["len"] - 0.25)]),
                         tr(0.2), P0603, env)
    assert abs(shorter["dt"]) > 0.9 * n["allow"]
    p0402 = dict(size="0402", kind="C", pad_w=0.54, pad_l=0.64)
    h = TS.plan_neck(tr(1.0, [[(1.0, 5.0)]]), tr(0.2), p0402, [(1.0, 5.0)], amps=3.0)
    assert "hazard" in h and "physics width verdict" in h["hazard"]


def test_widen_path_keeps_a_land_width_entry():
    p = TS.widen_path([(0.2, 5.0)], 1.5, 2.0, 0.9)
    assert p == [(0.9, TS.ENTRY_OFFSET_MM), (1.5, 2.0 - TS.ENTRY_OFFSET_MM), (0.2, 3.0)]
    # never narrower than before; a terminal piece (len 0) stays
    assert TS.widen_path([(2.0, 1.0), (0.4, 0.0)], 1.0, 1.0, 0.9) == [(2.0, TS.ENTRY_OFFSET_MM), (2.0, 0.7),
                                                                        (0.4, 0.0)]


def test_variants_and_remedy_margin():
    env = TS.Env(ramp=3.0)
    assert len(TS.variants(env, P0603)) == 2 and len(TS.variants(env, P0603, board_known=False)) == 4
    h, l_ = tr(1.5, [[(1.5, 5.0)]]), tr(0.2, [[(0.2, 5.0)]])
    r = TS.plan_remedy(h, l_, P0603, env, heavy_path=[(1.5, 5.0)], light_path=[(0.2, 5.0)])
    assert r["kind"] in ("neck", "widen", "combo")
    assert r["dt"] <= TS.MARGIN * r["allow"] + 1e-9
    # the result holds in the low-conductivity body variant too
    hh = dict(h, paths=[TS.cut_path([(1.5, 5.0)], *r["neck"])]) if r["neck"] else h
    ll = dict(l_, paths=[TS.widen_path([(0.2, 5.0)], *r["widen"], P0603["pad_w"])]) if r["widen"] else l_
    low = dict(P0603, k_body=TS.K_BODY_LOW["C"])
    assert abs(TS.balance(hh, ll, low, env)["dt"]) <= TS.MARGIN * r["allow"] + 1e-9


def test_remedy_widens_when_the_heavy_land_cannot_be_necked():
    env = TS.Env(ramp=3.0)
    h, l_ = tr(1.2, [[(0.6, 5.0)], [(0.6, 5.0)]]), tr(0.2, [[(0.2, 5.0)]])     # the net passes through the land
    r = TS.plan_remedy(h, l_, P0603, env, heavy_path=None, light_path=[(0.2, 5.0)])
    assert r["kind"] == "widen" and r["neck"] is None
    assert "hazard" in TS.plan_remedy(h, l_, P0603, env, heavy_path=None, light_path=[(0.2, 5.0)],
                                      legal=lambda w, ln: False)
    assert "hazard" in TS.plan_remedy(h, tr(0.0), P0603, env)


def test_declared_process(tmp_path):
    import json
    from haslam.route import pad_balance as PB
    pcb = tmp_path / "b.kicad_pcb"
    pro = tmp_path / "b.kicad_pro"
    pro.write_text(json.dumps({"text_variables": {}}))
    assert PB.declared_process(pcb)[0] == TS.RAMP_K_S == 3.0
    pro.write_text(json.dumps({"text_variables": {"HASLAM_REFLOW_RAMP": "1.2", "HASLAM_REFLOW_PASTY_K": "3"}}))
    assert PB.declared_process(pcb)[:2] == (1.2, 3.0)
    op = {"requirements": {"assembly": {"reflow_ramp_k_s": 0.8}}}
    assert PB.declared_process(pcb, op)[0] == 0.8


def _board_with(tmp_path, heavy, light):
    """buck_tssop with C7's pad 2 fed by `heavy` and pad 1 by `light`: lists of (width, length mm) segments run
    straight out along the part's axis (more lists: more tracks, the next one turned 90 degrees)."""
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W
    src = tmp_path / "b.kicad_pcb"
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        shutil.copy(BENCH / f"buck_tssop.{ext}", tmp_path / f"b.{ext}")
    b = load(src)
    fp = next(f for f in b.footprints if f.ref == "C7")
    pads = sorted(fp.pads, key=lambda p: p.number)
    (x1, y1), (x2, y2) = (pads[0].x, pads[0].y), (pads[1].x, pads[1].y)
    d = math.dist((x1, y1), (x2, y2))
    ux, uy = (x2 - x1) / d, (y2 - y1) / d
    layer = next(ly for ly in pads[0].layers if ly.endswith(".Cu"))
    segs = []
    for pad, (cx, cy), sgn, tracks in ((pads[1], (x2, y2), 1, heavy), (pads[0], (x1, y1), -1, light)):
        for k, pieces_ in enumerate(tracks):
            dx, dy = (sgn * ux, sgn * uy) if k == 0 else (-uy, ux)
            p = (cx, cy)
            for w, ln in pieces_:
                q = (p[0] + dx * ln, p[1] + dy * ln)
                segs.append(W.track_sexpr(pad.net, layer, w, p, q, locked=False))
                p = q
    src.write_text(W._insert(src.read_text(), segs))
    return src, pads


@pytest.mark.skipif(not (BENCH / "buck_tssop.kicad_pcb").exists(), reason="bench board missing")
def test_pad_balance_remedies_a_wide_track(tmp_path):
    from haslam.board.kicad_file import load
    from haslam.route import pad_balance as PB
    src, pads = _board_with(tmp_path, [[(1.5, 4), (1.5, 4)]], [[(0.2, 4), (0.2, 4)]])
    edits, rows = PB.plan(src, dict(legal=False))
    row = next(r for r in rows if r["ref"] == "C7")
    assert row["physics"] and row["action"] in ("neck", "widen", "combo") and row["amps"] == 0.0
    assert row["dt_after"] <= TS.MARGIN * row["allow"] + 1e-9
    removed, added = PB.copper_delta(edits)
    assert removed + added == pytest.approx(row["cost_mm2"], rel=0.1, abs=0.05)
    dst = tmp_path / "o.kicad_pcb"
    dst.write_text(PB.write(src.read_text(), edits))
    shutil.copy(tmp_path / "b.kicad_pro", tmp_path / "o.kicad_pro")
    b2 = load(dst)
    hv = [t for t in b2.tracks if t.net == pads[1].net]
    lt = [t for t in b2.tracks if t.net == pads[0].net]
    assert all(t.width <= 1.5 + 1e-9 for t in hv) and all(t.width >= 0.2 - 1e-9 for t in lt)
    # the light land's entry is no wider than the land; every piece end meets another piece or a pad
    land_w = min(pads[0].size)
    for t in lt:
        if math.dist(t.start, (pads[0].x, pads[0].y)) < 1e-6 and row.get("widen"):
            assert t.width <= land_w + 1e-9
    _e2, rows2 = PB.plan(dst, dict(legal=False))
    r2 = next(r for r in rows2 if r["ref"] == "C7")
    assert r2["physics"] is None and abs(r2["dt"]) <= TS.MARGIN * r2["allow"] + 1e-6


@pytest.mark.skipif(not (BENCH / "buck_tssop.kicad_pcb").exists(), reason="bench board missing")
def test_pad_balance_widens_when_the_net_passes_through(tmp_path):
    from haslam.route import pad_balance as PB
    src, _pads = _board_with(tmp_path, [[(1.5, 4)], [(1.5, 4)]], [[(0.2, 4), (0.2, 4)]])
    edits, rows = PB.plan(src, dict(legal=False))
    row = next(r for r in rows if r["ref"] == "C7")
    assert row["physics"] and row["action"] == "widen" and row["neck"] is None
    assert {e["kind"] for e in edits if e["ref"] == "C7"} == {"widen"}


def test_remedy_patch_when_the_light_land_has_no_track():
    env = TS.Env(ramp=3.0)
    h = tr(1.5, [[(1.5, 5.0)]])          # heavy_path None: not to be necked (a pour, a pass-through)
    patches = [(("toe", w, ln), TS.patch_path(0.9, w, ln), w * ln) for w in TS.PATCH_W for ln in TS.PATCH_L]
    r = TS.plan_remedy(h, tr(0.0), P0603, env, patches=patches)
    assert r["kind"] == "patch" and r["patch"][0] == "toe" and r["dt"] <= TS.MARGIN * r["allow"] + 1e-9
    # the patch's entry is no wider than the land; nothing balances when every placement is blocked
    assert TS.patch_path(0.9, 2.0, 1.0)[0][0] == 0.9
    assert "hazard" in TS.plan_remedy(h, tr(0.0), P0603, env, patches=patches, legal_patch=lambda k: False)


@pytest.mark.skipif(not (BENCH / "buck_tssop.kicad_pcb").exists(), reason="bench board missing")
def test_pad_balance_patches_a_land_without_a_track(tmp_path):
    from haslam.board.kicad_file import load
    from haslam.route import pad_balance as PB
    src, pads = _board_with(tmp_path, [[(1.5, 4)], [(1.5, 4)]], [])
    edits, rows = PB.plan(src, dict(legal=False))
    row = next(r for r in rows if r["ref"] == "C7")
    assert row["physics"] and row["action"] == "patch" and row["patch"]
    dst = tmp_path / "o.kicad_pcb"
    dst.write_text(PB.write(src.read_text(), edits))
    shutil.copy(tmp_path / "b.kicad_pro", tmp_path / "o.kicad_pro")
    new = [t for t in load(dst).tracks if t.net == pads[0].net]
    assert len(new) == 2
    entry = next(t for t in new if math.dist(t.start, (pads[0].x, pads[0].y)) < 1e-6)
    assert entry.width <= min(pads[0].size) + 1e-9
    _e2, rows2 = PB.plan(dst, dict(legal=False))
    r2 = next(r for r in rows2 if r["ref"] == "C7")
    assert r2["physics"] is None and abs(r2["dt"]) <= TS.MARGIN * r2["allow"] + 1e-6


def test_board_thickness_source(tmp_path):
    from haslam.route import pad_balance as PB
    pcb = tmp_path / "b.kicad_pcb"
    pcb.write_text("(kicad_pcb (version 20240108)\n\t(general\n\t\t(thickness 0.8)\n\t)\n)\n")
    env, src = PB._board_env(None, 3.0, None, pcb)
    assert src == "board setup" and env.board == pytest.approx(0.8e-3)
    pcb.write_text("(kicad_pcb)\n")
    env, src = PB._board_env(None, 3.0, None, pcb)
    assert env.board == pytest.approx(1.6e-3) and "default" in src
