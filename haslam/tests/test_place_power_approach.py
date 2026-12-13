# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The power-approach placement term (haslam.place.power_room.ApproachTerm, WithApproach; setting power_approach)
and the local move-and-repair's pure parts (haslam.route.power_repair) on power_width_bench's obd_u301 board."""
from pathlib import Path

import pytest

from haslam.place import power_room as PR

REPO = Path(__file__).resolve().parents[2]
OBD = REPO / "tools/research/routing/power_width_bench/boards/obd_u301/obd_u301.kicad_pcb"


@pytest.fixture(scope="module")
def obd():
    if not OBD.exists():
        pytest.skip("power_width_bench boards not in this checkout")
    from haslam.board.kicad_file import load
    return load(OBD, rules=True)


def test_approach_term_pins_partners_and_parts(obd):
    ap = PR.ApproachTerm(obd, {})
    pins = {(o, n): (net, r2) for o, n, net, r2, _w in ap.pins}
    # the five small power pins of the bench diagnosis; the partner is the largest pad on the net
    assert pins[("U301", "13")] == ("VBAT", "C104") and pins[("U301", "17")] == ("VBAT", "C104")
    assert pins[("U301", "3")][1] == "L301" and pins[("U301", "18")][1] == "L301"
    assert pins[("U301", "4")][0] == "VBUS"
    # weights: class width over the widest class (VBAT 2.05 mm is 1)
    assert max(w for *_x, w in ap.pins) == pytest.approx(1.0)
    refs = {ap.u2r[u] for u in ap.parts()}
    assert {"U301", "L301", "C104"} <= refs
    assert all(c >= 0 for _p, _r, c in ap.costs({}))


def test_approach_agrees_with_face_partner(obd):
    """The placement term prices what P2 (face_partners) optimises: P2's poses cost less approach."""
    ap = PR.ApproachTerm(obd, {})
    ctx = PR.context(obd)
    mover = PR.Mover(ctx, dict(ctx.poses0), [])
    rep = {}
    PR.face_partners(ctx, mover, report=rep, nets={"VBAT"})       # C104 to U301's VBAT pins (one partner: fast)
    assert [r["partner"] for r in rep["partners"] if "cost_after" in r] == ["C104"]
    assert ap.value(mover.poses) < ap.value({})


def test_hot_loop_barrier_prices_only_growth_beyond_the_cap(obd):
    ap = PR.ApproachTerm(obd, {})
    assert ap.loops0 and ap.loop_excess({}) == 0.0
    name, mem = next((n, m) for n, m in ap.loops if n.startswith("cell:buck"))
    cap = next(r for r, _ in mem if r != "U301")
    x, y, r, s = ap.ctx.poses0[cap]
    ux, uy = ap.ctx.poses0["U301"][:2]
    far = {cap: (ux + 2.0 * (x - ux), uy + 2.0 * (y - uy), r, s)}     # twice as far from the IC
    assert ap.loop_excess(far) > 0.0


def test_with_approach_delta_matches_its_total(obd):
    from haslam.place.stubs import make_brief, make_terms
    brief, _src = make_brief(obd)
    phys, _t = make_terms(obd, brief)
    poses = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in obd.footprints}
    ap = PR.ApproachTerm(obd, poses)
    comb = PR.WithApproach(phys, ap, poses)
    assert comb.parts() >= ap.parts()
    u = ap.r2u["L301"]
    x, y, r, s = poses[u]
    new = {u: (x - 1.5, y + 0.5, r, s)}
    t0 = comb.total(poses)
    d = comb.delta(poses, [u], new)
    p1 = dict(poses)
    p1.update(new)
    assert d == pytest.approx(comb.total(p1) - t0, rel=1e-6, abs=1e-9)


def test_power_approach_is_off_by_default():
    from haslam.route.constraints import DEFAULTS
    assert DEFAULTS["power_approach"] == 0


def test_repair_gate():
    from haslam.route.power_repair import better
    loops = {"cell:buck:U1": 10.0}
    old = dict(unconnected=0, errors={}, neck_mm=10.0, loops=dict(loops), fails=["A", "B"])
    ok = dict(old, neck_mm=8.0)
    assert better(ok, old, loops, 0.5, 1.1)[0]
    assert not better(dict(ok, unconnected=1), old, loops, 0.5, 1.1)[0]
    assert not better(dict(ok, errors={"clearance": 1}), old, loops, 0.5, 1.1)[0]
    assert not better(dict(ok, loops={"cell:buck:U1": 11.5}), old, loops, 0.5, 1.1)[0]
    assert not better(dict(ok, fails=["A", "B", "C"]), old, loops, 0.5, 1.1)[0]
    assert not better(dict(ok, fails=["C"]), old, loops, 0.5, 1.1)[0]
    assert not better(dict(ok, fails=None), old, loops, 0.5, 1.1)[0]
    assert not better(dict(old, neck_mm=9.8), old, loops, 0.5, 1.1)[0]          # gain below min_gain
    assert better(dict(old, neck_mm=9.8, fails=["A"]), old, loops, 0.5, 1.1)[0]   # fewer failing nets counts


def test_strip_zones_drops_only_power_copper_zones(tmp_path):
    from haslam.route.power_repair import strip_zones
    src = tmp_path / "b.kicad_pcb"
    src.write_text('(kicad_pcb\n\t(version 20260206)\n\t(zone\n\t\t(net_name "GND")\n\t\t(name "haslam-pc:GND")\n\t)\n'
                   '\t(zone\n\t\t(net_name "GND")\n\t\t(name "pour")\n\t)\n)\n')
    n = strip_zones(src, tmp_path / "c.kicad_pcb")
    out = (tmp_path / "c.kicad_pcb").read_text()
    assert n == 1 and "haslam-pc:" not in out and '"pour"' in out


def test_necks_and_candidates_on_a_necked_vbat(obd, tmp_path):
    """A 0.2 mm VBAT track from U301.13 to C104 (class 2.05 mm): necks() names VBAT, and the first candidate is
    the partner move for VBAT's small pins."""
    from haslam.board import transform as T
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W
    from haslam.route.power_repair import candidates, necks
    fps = {fp.ref: fp for fp in obd.footprints}
    a = next(T.pad_xy(fps["U301"], p) for p in fps["U301"].pads if p.number == "13")
    b = next(T.pad_xy(fps["C104"], p) for p in fps["C104"].pads if p.net == "VBAT")
    dst = tmp_path / "necked.kicad_pcb"
    W.append_items(str(OBD), str(dst), tracks=[("VBAT", "F.Cu", 0.2, a, b, W.new_uuid(), False)])
    for ext in (".kicad_pro", ".kicad_dru"):        # the classes live in the project
        dst.with_suffix(ext).write_bytes(OBD.with_suffix(ext).read_bytes())
    nb = load(dst, rules=True)
    rows = necks(nb)
    assert rows and rows[0][0] == "VBAT" and rows[0][1] > 0.5
    c = candidates(nb, rows)
    assert c[0] == ("face", "VBAT", None)
    assert all(k == "push" and ref not in ("U301",) for k, _n, ref in c[1:])


def test_repair_judge_requires_current_verdict(tmp_path):
    from haslam.route.power_repair import judge_fails
    (tmp_path / "judge.json").write_text('{"fail": []}')
    with pytest.raises(RuntimeError):
        judge_fails("false", "board", tmp_path)
    with pytest.raises(RuntimeError):
        judge_fails("""echo '{{"fail": []}}' > {out}; exit 1""", "board", tmp_path)
    cmd = """echo '{{"fail": ["VIN"]}}' > {out}; exit 1"""
    assert judge_fails(cmd, "board", tmp_path) == ["VIN"]
    assert judge_fails(None, "board", tmp_path) is None


def test_indexed_approach_counts_overlaps_once():
    from shapely import STRtree, box, union_all
    fixed = [box(1, -1, 4, 1), box(3, -1, 6, 1), box(9, 3, 12, 4)]
    moving = [box(5, -1, 7, 1)]
    args = (None, {}, (0, 0), (1, 0), box(8, -1, 10, 1), "P")
    expected = PR._approach(*args, union_all(fixed + moving), 0)
    assert PR._approach(*args, STRtree(fixed), 0, moving) == pytest.approx(expected)
    assert PR._approach(*args, STRtree([]), 0) == pytest.approx(8)
