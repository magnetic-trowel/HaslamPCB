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
    assert TS.judge_by("physics", a, b, 0.9, P0603) is None          # 1 mm into an 0603 MLCC: in balance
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


@pytest.mark.skipif(not (BENCH / "buck_tssop.kicad_pcb").exists(), reason="bench board missing")
def test_pad_balance_necks_a_wide_track(tmp_path):
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W
    from haslam.route import pad_balance as PB
    src = tmp_path / "b.kicad_pcb"
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        shutil.copy(BENCH / f"buck_tssop.{ext}", tmp_path / f"b.{ext}")
    b = load(src)
    fp = next(f for f in b.footprints if f.ref == "C7")
    pads = sorted(fp.pads, key=lambda p: p.number)
    (x1, y1), (x2, y2) = (pads[0].x, pads[0].y), (pads[1].x, pads[1].y)
    ux, uy = (x2 - x1) / math.dist((x1, y1), (x2, y2)), (y2 - y1) / math.dist((x1, y1), (x2, y2))
    layer = next(ly for ly in pads[0].layers if ly.endswith(".Cu"))
    segs = [W.track_sexpr(pads[1].net, layer, 1.5, (x2, y2), (x2 + 4 * ux, y2 + 4 * uy), locked=False),
            W.track_sexpr(pads[1].net, layer, 1.5, (x2 + 4 * ux, y2 + 4 * uy), (x2 + 8 * ux, y2 + 8 * uy),
                          locked=False),
            W.track_sexpr(pads[0].net, layer, 0.2, (x1, y1), (x1 - 4 * ux, y1 - 4 * uy), locked=False)]
    src.write_text(W._insert(src.read_text(), segs))
    necks, rows = PB.plan(src)
    row = next(r for r in rows if r["ref"] == "C7")
    assert row["physics"] and row["action"] == "neck" and row["amps"] == 0.0
    assert len(necks) == 1
    out = PB.write(src.read_text(), necks)
    dst = tmp_path / "o.kicad_pcb"
    dst.write_text(out)
    shutil.copy(tmp_path / "b.kicad_pro", tmp_path / "o.kicad_pro")
    b2 = load(dst)
    narrow = [t for t in b2.tracks if t.net == pads[1].net and abs(t.width - row["neck_w"]) < 1e-6]
    assert len(narrow) == 1
    assert math.dist(narrow[0].start, (x2, y2)) < 1e-6           # from the pad's end to the cut
    wide = [t for t in b2.tracks if t.net == pads[1].net and t.width == 1.5]
    assert len(wide) == 2 and any(math.dist(w.start, narrow[0].end) < 1e-6 for w in wide)
    _n2, rows2 = PB.plan(dst)
    assert next(r for r in rows2 if r["ref"] == "C7")["physics"] is None
