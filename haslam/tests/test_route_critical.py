# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.critical without KiCad: physics of routed loops, the Space's rules (the
bridge's effective rules), the grid router's exact legality, module routing, the writer,
the recheck's copper graph and the joint optimizer, on a synthetic board
(critical_fixtures). KiCad's own verdict is in test_route_critical_kicad.py."""
import math
from pathlib import Path

import pytest
from shapely.geometry import LineString

import critical_fixtures as F
from haslam.physics import fastloop as FL
from haslam.route import critical_write as W
from haslam.route.critical_grid import Anchor
from haslam.route.critical_physics import Loop, drop_width, ipc2221_width, r_track


# ----------------------------------------------------------------------------- physics
def test_ipc2221_and_drop_widths():
    assert ipc2221_width(1.0) == pytest.approx(0.30, abs=0.01)       # high-current.md: 1 A, 10 K, 1 oz
    assert ipc2221_width(5.0) == pytest.approx(2.77, abs=0.05)
    w = drop_width(1.0, 50.0, 0.033)
    assert r_track(50.0, w) * 1.0 == pytest.approx(0.033, rel=1e-9)  # the width meets the budget exactly


def test_loop_series_equals_fastloop():
    H = [(0, 0, 4, 0, 1.0, 0.2), (4, 0, 4, 2, 1.0, 0.2), (4, 2, 0, 2, 1.0, 0.2), (0, 2, 0, 0, 1.0, 0.2)]
    lp = Loop()
    for x0, y0, x1, y1, w, h in H:
        lp.strip((x0, y0), (x1, y1), w, h)
    assert lp.value() == pytest.approx(FL.loop_fast(H, []), rel=1e-12)


def _via_loop(n_pairs, h=0.2, w=0.5):
    lp = Loop()
    lp.strip((0, 0), (4, 0), w, h)
    ka, kb = {}, {}
    for i in range(n_pairs):
        a, b = f"a{i}", f"b{i}"
        lp.strip((4, 0), (4, 0.7 * i), w, h, a)
        lp.vert(4, 0.7 * i, h, 0.0, 0.15, a)
        lp.vert(0, 0.7 * i, 0.0, h, 0.15, b)
        lp.strip((0, 0.7 * i), (0, 0), w, h, b)
        ka[a] = kb[b] = 1.0
    lp.kcl(ka)
    lp.kcl(kb)
    return lp


def test_parallel_return_vias_lower_the_loop_and_obey_kcl():
    l1 = _via_loop(1).value()
    l2, sh = _via_loop(2).value(shares=True)
    assert 0 < l2 < l1
    assert sh["a0"] + sh["a1"] == pytest.approx(1.0) and sh["b0"] + sh["b1"] == pytest.approx(1.0)
    assert sh["a0"] > sh["a1"]                    # the nearer via carries more


def test_loop_falls_with_width_and_plane_height():
    def rect(w, h):
        lp = Loop()
        lp.path([(0, 0), (5, 0), (5, 3), (0, 3), (0, 0)], w, h)
        return lp.value()
    assert rect(1.0, 0.2) < rect(0.3, 0.2)
    assert rect(0.5, 0.1) < rect(0.5, 0.4) < rect(0.5, 1.5) < rect(0.5, math.inf)


# ----------------------------------------------------------------------------- the space
@pytest.fixture(scope="module")
def routed(tmp_path_factory):
    s = F.session(tmp_path_factory.mktemp("crit"))
    s.route()
    return s


def test_space_uses_the_bridges_effective_rules(tmp_path):
    s = F.session(tmp_path)
    sp, eff = s.space, s.space.eff
    for net in ("VIN", "GND", "+3V3"):
        w = eff.track_width(net, "F.Cu")
        assert sp.width_limits(net, "F.Cu") == (w.min, max(w.opt, w.min), w.max)
        v = eff.via(net)
        assert sp.via_size(net) == (v.diameter, v.drill)
        assert sp.same_net_via_pitch(net) == eff.same_net_via_pitch(net)
    # a pad's requirement is its clearance class, as effective.Rules.pad_clearance reads it
    pad = next(it for it in sp.pads if it.owner == ("U2", "8"))
    c = eff.pad_clearance("GND", "F.Cu", "U2", "8")
    assert sp.need(pad, "GND", "track", "F.Cu") == c.track
    assert sp.need(pad, "GND", "via", "F.Cu") == c.via
    assert sp.need(pad, "+3V3", "track", "F.Cu") is None          # same net: no clearance


def test_same_net_vias_keep_hole_to_hole_through_both_drills(tmp_path):
    """A second via of the net 1.5 um inside the pitch was accepted (`pitch - TOL`), and an
    existing via with a larger drill was held to the class drill's pitch."""
    from haslam.route.critical_grid import Grid
    s = F.session(tmp_path)
    sp, gr = s.space, s.router
    net = "+3V3"
    D, d = sp.via_size(net)
    pitch = sp.same_net_via_pitch(net)
    x, y = next((x, y) for x in range(101, 140) for y in range(101, 130)
                if not any(sp.via_violations(net, x + dx, y) for dx in (0.0, pitch + 0.01, pitch + 0.2)))
    v = sp.add_via(net, x, y)
    assert sp.via_violations(net, x + pitch - 0.0015, y, ignore=()) and not sp.via_violations(net, x + pitch + 0.01, y)
    sp.remove([v])
    big = sp.add_via(net, x, y, size=D + 0.2, drill=d + 0.2)
    assert sp.via_violations(net, x + pitch + 0.05, y)            # 0.1 mm more drill: 0.1 mm further
    assert not sp.via_violations(net, x + pitch + 0.11, y)
    g = Grid(x - 1.0, y - 0.025, x + 1.0, y + 0.025, 0.05)
    ok = gr.via_allowed(g, net, sp.cu)
    for i in range(g.nx):
        cx, cy = g.xy(i, 0)
        if abs(cy - y) < 1e-6 and ok[0, i]:
            assert math.dist((cx, cy), (x, y)) - big.drill / 2 - d / 2 >= pitch - d


def test_set_pose_moves_the_bare_layer_barrels_of_pth_pads(tmp_path):
    """A PTH pad with no ring on B.Cu (remove_unused_layers) is a barrel obstacle there; it
    stayed at the old pose when a joint move set the part's pose."""
    from haslam.board.kicad_file import load
    from haslam.route import constraints as CN
    from haslam.route.critical_space import Space
    p = F.write_board(tmp_path)
    b = load(p)
    info = F.synth_info(b)
    for pd in info["pads"]:
        if pd["ref"] == "J1":
            pd["layers"] = ["F.Cu"]
    sp = Space(load(p), info, plan=CN.plan(info, p, {}))
    j1 = next(f for f in sp.board.footprints if f.ref == "J1")
    barrels = [it for it in sp.items["B.Cu"] if it.owner and it.owner[0] == "J1"]
    assert len(barrels) == 2
    x0 = [it.geom.centroid.x for it in barrels]
    old = (j1.x, j1.y, j1.rot, j1.side)
    sp.set_pose(j1.uuid, old, (j1.x + 3.0, j1.y, j1.rot, j1.side))
    for it, x in zip(barrels, x0):
        assert abs(it.geom.centroid.x - x - 3.0) < 1e-6 and abs(it.hole[0].x - it.pos[0]) < 1e-6
    hit = sp.query("B.Cu", (j1.x + 3.0, j1.y - 1.0, j1.x + 3.0, j1.y - 1.0), 0.1)
    assert any(it in barrels for it in hit)


def test_grid_route_is_exactly_legal(tmp_path):
    s = F.session(tmp_path)
    sp, gr = s.space, s.router
    a = sp.terminal(_uuid(s, "C3"), ["1"])
    b = sp.terminal(_uuid(s, "U2"), ["8"])
    rt = gr.connect("+3V3", [Anchor(a.geom, a.layers, (a.x, a.y))], [Anchor(b.geom, b.layers, (b.x, b.y))], 0.3,
                    ["F.Cu"], via=False)
    assert rt is not None and rt.segs
    for l, p, q in rt.segs:
        assert not sp.track_violations("+3V3", l, rt.width, p, q)
    # ends on the pads
    assert a.geom.distance(LineString([rt.segs[0][1], rt.segs[0][2]])) < 1e-6
    # a width that cannot pass between the IC's pins on the way out is refused or detours legally
    rt2 = gr.connect("+3V3", [Anchor(a.geom, a.layers, (a.x, a.y))], [Anchor(b.geom, b.layers, (b.x, b.y))], 2.5,
                     ["F.Cu"], via=False)
    if rt2 is not None:
        for l, p, q in rt2.segs:
            assert not sp.track_violations("+3V3", l, rt2.width, p, q)


def _uuid(s, ref):
    return next(f.uuid for f in s.board.footprints if f.ref == ref)


def test_session_routes_every_module_legally(routed):
    s = routed
    status = {m.kind: m.status for m in s.modules}
    assert status == {"cell": "routed", "decap": "routed", "crystal": "routed", "chain": "routed"}
    sp = s.space
    for it in sp.routed:
        others = [x for x in sp.routed if x is not it]
        l = next(iter(it.layers))
        if it.kind == "track":
            a, b = it.geom.coords[0], it.geom.coords[-1]
            assert not sp.track_violations(it.net, l, it.width, a, b, ignore=others), it.owner
        else:
            assert not sp.via_violations(it.net, it.geom.x, it.geom.y, ignore=others + [it]), it.owner
    cell = next(m for m in s.modules if m.kind == "cell")
    assert cell.physics["unit"] == "nH" and 0 < cell.physics["value"] < 50
    # the hot loop's VIN hop is as wide as its terminals allow, never narrower than the class
    vin = next(rt for k, rt in cell.hops.items() if rt is not None and rt.net == "VIN")
    assert vin.width >= sp.width_limits("VIN", "F.Cu")[1]


def test_protection_order_connector_protector_ic(routed):
    s = routed
    ch = next(m for m in s.modules if m.kind == "chain")
    T = ch.spec["_T"]
    refs = [s.ctx.fp[t.fp].ref for t in T]
    assert refs.index("J1") < refs.index("D1") < refs.index("U1")
    assert ch.hops.get("hop0") is not None              # connector -> TVS is a routed hop


def test_crystal_and_decap_vias_reach_the_ground_pour(routed):
    s = routed
    for kind in ("crystal", "decap"):
        ms = [m for m in s.modules if m.kind == kind]
        vias = [it for m in ms for it in m.copper if it.kind == "via"]
        assert vias, kind
        for v in vias:
            assert s.space.zone_covers(v.net, "B.Cu", v.geom.x, v.geom.y)


def test_rails_size_from_current_and_skip_light_rails(routed):
    rails = {r["net"]: r for r in routed.rails if "design_A" in r}
    assert rails["+3V3"]["routed"] is False                  # 20 mA of ATtiny: the class width carries it
    assert rails["+3V3"]["design_A"] < rails["+3V3"]["rating_A"]   # loads with margin, capped by the source
    assert rails["VIN"]["design_A"] >= 1.0


# ----------------------------------------------------------------------------- writer
def test_writer_appends_locked_copper_and_transplants(routed, tmp_path):
    s = routed
    out = tmp_path / "out.kicad_pcb"
    nt, nv = s.write(out)
    items = W.routing(out)
    assert len(items) == nt + nv and all(r["locked"] for r in items)
    # transplant onto the input: input + routing, nothing else
    dst = tmp_path / "t.kicad_pcb"
    n = W.transplant(out, s.path, dst)
    assert n == nt + nv
    assert len(W.routing(dst)) == n                      # and the transplant reads back
    assert dst.read_text().replace("", "").count("(footprint") == s.path.read_text().count("(footprint")
    # unlock, remove
    W.edit(out, tmp_path / "u.kicad_pcb", unlock="all", remove=[items[0]["uuid"]])
    r2 = W.routing(tmp_path / "u.kicad_pcb")
    assert len(r2) == len(items) - 1 and not any(r["locked"] for r in r2)


def test_guard_zones_are_dropped(routed, tmp_path):
    s = routed
    a = tmp_path / "a.kicad_pcb"
    W.append_items(s.path, a, zones=[("GND", "B.Cu", [[(110, 110), (115, 110), (115, 115), (110, 115)]],
                                      W.GUARD_PREFIX + "cell")])
    assert W.GUARD_PREFIX in a.read_text()
    W.edit(a, tmp_path / "b.kicad_pcb", drop_guards=True)
    assert W.GUARD_PREFIX not in (tmp_path / "b.kicad_pcb").read_text()


# ----------------------------------------------------------------------------- recheck
def test_board_physics_reads_the_routed_copper(routed, tmp_path):
    from haslam.route.critical_recheck import board_physics
    out = tmp_path / "out.kicad_pcb"
    routed.write(out)
    ph = board_physics(out, brief=routed.brief, fills=None)
    cell = next(v for k, v in ph.items() if k.startswith("cell:"))
    assert cell["open_hops"] == 0 and cell["value"] > 0
    # the unrouted input: every hop open, and its loop estimated on straight hops
    ph0 = board_physics(routed.path, brief=routed.brief, fills=None)
    cell0 = next(v for k, v in ph0.items() if k.startswith("cell:"))
    assert cell0["open_hops"] >= 1
    # a crystal without tracks reads 0 ppm and a surge chain a straight strip: both say they are open
    kinds = [k for k, v in ph0.items() if isinstance(v, dict) and v.get("kind") in ("crystal", "chain")]
    assert {ph0[k]["kind"] for k in kinds} == {"crystal", "chain"}
    assert all(ph0[k]["open_hops"] >= 1 for k in kinds)
    done = {m.id for m in routed.modules if m.status == "routed"}
    assert all(ph[k]["open_hops"] == 0 for k in kinds if k in done and ph[k]["kind"] == "chain")


def test_removing_copper_never_wins_an_equal_rank(routed, tmp_path):
    from haslam.board.kicad_file import load
    from haslam.joint.scorecard import Scorecard, accept, open_ids
    from haslam.route.critical_recheck import board_physics
    out = tmp_path / "out.kicad_pcb"
    routed.write(out)

    def card(strip):
        b = load(out)
        if strip:
            b.tracks, b.vias = [], []
        ph = board_physics(b, brief=routed.brief, fills=None)
        return Scorecard(unconnected=5, modules={k: v.get("u") for k, v in ph.items() if not k.startswith("_")},
                         open_modules=open_ids(ph), method="board_physics")
    full, bare = card(False), card(True)
    assert len(bare.open_modules) > len(full.open_modules)
    keep, why = accept(full, bare)
    assert not keep and "open" in why


# ----------------------------------------------------------------------------- joint
def test_joint_moves_are_legal_and_improve_the_routed_loop(tmp_path):
    from haslam.board.kicad_file import load
    from haslam.route.critical import Session
    from haslam.route.critical_joint import Legality, optimize_modules
    p = F.write_board(tmp_path)
    b = load(p)
    s = Session(p, info=F.synth_info(b), board=b, log=lambda *a: None)
    poses, copper, rep = optimize_modules(b, s.brief, terms=None, locked=set(), session=s, time_s=120)
    cell = next(m for m in rep["modules"] if m["kind"] == "cell")
    assert cell["value"] <= cell["value0"]
    assert all(m["value"] is None or m["value"] > 0 for m in rep["modules"])   # never chases a negative L
    leg = Legality(s)        # the session's space now holds the final poses
    for u, pose in poses.items():
        assert pose[3] == next(f.side for f in b.footprints if f.uuid == u)
    assert copper


@pytest.mark.parametrize("kind", ["hole", "pad_nopin"])
def test_joint_moves_keep_hole_clearance_to_holes_and_keepout_pads(tmp_path, kind):
    """A pad 0.05 mm from an NPTH hole (or a keepout pad of another part) passed the joint
    move's legality: holes were tested for overlap only, keepout pads not at all."""
    from shapely.geometry import Point
    from haslam.route.critical_joint import Legality
    from haslam.route.critical_space import Item
    s = F.session(tmp_path)
    sp = s.space
    leg = Legality(s)
    f = next(fp for fp in s.board.footprints if fp.ref == "C3")
    from shapely.ops import unary_union
    assert leg.ok(f.uuid, leg.poses[f.uuid]) == (True, "")
    x0, y0, x1, y1 = unary_union([it.geom for it in sp.pads_by_fp[f.uuid] if it.kind == "pad"]).bounds
    ob = Item(kind, None, list(sp.cu), Point(x1 + 0.05 + 0.4, (y0 + y1) / 2), 0.4, None, owner="H1")
    ob.hole = (ob.geom, 0.4)
    for l in sp.cu:
        sp.items[l].append(ob)
    sp.invalidate()
    good, why = leg.ok(f.uuid, leg.poses[f.uuid])
    assert not good and kind in why


def test_heatsink_mount_keeps_right_angles(tmp_path):
    from haslam.route.critical_joint import candidates, heatsink_mount
    s = F.session(tmp_path)
    f = next(fp for fp in s.board.footprints if fp.ref == "J1")
    f.lib_id = "Package_TO_SOT_THT:TO-220-3_Vertical"
    assert heatsink_mount(f)
    m = next(x for x in _mods(s) if x.kind == "chain")
    for c in candidates(s, m, f.uuid, (f.x, f.y, f.rot, f.side), right_angles=True):
        assert c[2] % 90.0 == pytest.approx(0.0, abs=1e-9) or c[2] % 90.0 == pytest.approx(90.0, abs=1e-9)


def _mods(s):
    from haslam.route.critical_modules import modules_from_brief
    return modules_from_brief(s.brief)


# ----------------------------------------------------------------------------- guards, plane cover
def test_guards_cover_the_ground_plane_under_the_cell(routed):
    from shapely.geometry import Point, Polygon
    g = routed.guards()
    cell = next(m for m in routed.modules if m.kind == "cell")
    mine = [x for x in g if x[3].startswith(W.GUARD_PREFIX + cell.id)]     # merged guards keep the first name
    assert mine and all(x[0] == "GND" and x[1] == "B.Cu" for x in mine)
    poly = Polygon(mine[0][2][0])
    for t in cell.spec["_T"]:                            # the hot loop's terminals are under it
        assert poly.contains(Point(t.x, t.y))
    assert poly.area < 0.25 * 40 * 30                    # the loop's hull, not the board


def test_recheck_flags_a_perforated_plane(routed, tmp_path):
    from shapely.geometry import box
    from haslam.route.critical_recheck import board_physics, recheck
    out = tmp_path / "out.kicad_pcb"
    routed.write(out)
    gz = next(z for z in routed.board.zones if z.net == "GND" and "B.Cu" in z.layers)
    whole = {"GND": {"B.Cu": [gz.outline]}}
    ph = board_physics(out, brief=routed.brief, fills=whole)
    cid = next(k for k in ph if k.startswith("cell:"))
    assert ph[cid]["plane_cover"] == pytest.approx(1.0)
    # another net's track on B.Cu slices the plane under the hot loop
    T = next(m for m in routed.modules if m.kind == "cell").spec["_T"]
    cx = sum(t.x for t in T) / len(T)
    ys = [t.y for t in T]
    cut = gz.outline.difference(box(cx - 0.4, min(ys) - 5, cx + 0.4, max(ys) + 5))
    stage = {cid: dict(u=ph[cid]["u"], plane_cover=ph[cid]["plane_cover"])}
    rc = recheck(out, routed.brief, stage, fills={"GND": {"B.Cu": [cut]}})
    assert cid in rc["retweak"] and rc["modules"][cid]["cover_routed"] < 0.9
    assert rc["modules"][cid]["value"] >= ph[cid]["value"]       # and the loop does not get better
    assert recheck(out, routed.brief, stage, fills=whole)["retweak"] == []


def test_overlapping_alternatives_stay_physical():
    """Two return paths leaving one pad side by side (their closed-form mutual exceeds the
    self terms): the loop stays positive and no path carries reverse current."""
    lp = Loop()
    lp.path([(4, 0.5), (4, 3), (0, 3), (0, 0)], 1.0, 0.2)   # forward path, series
    lp.strip((0, 0), (0.5, 0.8), 0.6, 0.2, "va")           # surface stub to a via down
    lp.vert(0.5, 0.8, 0.2, 0.0, 0.15, "va")
    lp.strip((0, 0), (0.25, 0.35), 1.4, 0.2, "lat")         # wide surface return, nearly on top of it
    lp.strip((0.25, 0.35), (4, 0.5), 1.4, 0.2, "lat")
    lp.vert(3.5, 0.2, 0.0, 0.2, 0.15, "vb")                # via up at the far end
    lp.strip((3.5, 0.2), (4, 0.5), 0.6, 0.2, "vb")
    lp.kcl({"va": 1.0, "lat": 1.0})
    lp.kcl({"vb": 1.0, "lat": 1.0})
    val, sh = lp.value(shares=True)
    assert 0 < val < 50 and all(x > -1e-9 for x in sh.values())
    assert sh["va"] + sh["lat"] == pytest.approx(1.0) and sh["vb"] + sh["lat"] == pytest.approx(1.0)


# ----------------------------------------------------------------------------- regressions
def test_decap_on_the_far_side_routes_through_a_via(tmp_path):
    s = F.session(tmp_path, back=("C3",))           # IC on top, its decap on the bottom
    s.route()
    m = next(x for x in s.modules if x.id == "decap:U2:+3V3")
    rt = next(v for k, v in m.hops.items() if k.startswith("rail:"))
    assert m.status == "routed" and rt is not None and len(rt.vias) == 1
    assert {l for l, _, _ in rt.segs} == {"F.Cu", "B.Cu"}
    sp = s.space
    # the IC's ground pin reaches the pour the capacitor sits in
    gv = [it for it in m.copper if it.kind == "via" and it.net == "GND"]
    tG = sp.terminal(next(f.uuid for f in s.board.footprints if f.ref == "U2"), ["4"])
    assert gv and min(it.geom.distance(tG.geom) for it in gv) < 1.5
    for it in m.copper:
        others = [x for x in sp.routed if x is not it]
        if it.kind == "track":
            l = next(iter(it.layers))
            assert not sp.track_violations(it.net, l, it.width, it.geom.coords[0], it.geom.coords[-1], ignore=others)
        else:
            assert not sp.via_violations(it.net, it.geom.x, it.geom.y, ignore=others + [it])


def test_move_margin_keeps_grid_moves_legal_and_small():
    import random
    from haslam.route.critical_grid import _margin
    rnd = random.Random(1)
    res = 0.05
    for _ in range(4000):
        R = rnd.uniform(0.05, 1.0)
        m = _margin(R, res)
        a = (rnd.uniform(-1, 1), rnd.uniform(-1, 1))
        dx, dy = rnd.choice([(1, 0), (0, 1), (1, 1), (1, -1)])
        b = (a[0] + dx * res, a[1] + dy * res)
        p = (rnd.uniform(-1.5, 1.5), rnd.uniform(-1.5, 1.5))
        if math.dist(a, p) >= R + m and math.dist(b, p) >= R + m:      # both cells free
            assert LineString([a, b]).distance(__import__("shapely").geometry.Point(p)) >= R - 1e-12
    assert _margin(0.3, res) < 0.005            # a flat 0.71 cell (35 um) closes 0.5 mm-pitch gaps


def test_far_decaps_are_skipped_not_failed(tmp_path):
    s = F.session(tmp_path, decap_max_mm=0.5)
    s.route()
    for m in s.modules:
        if m.kind == "decap":
            assert m.status == "skipped" and not m.copper


def test_mixed_plane_heights_give_a_finite_loop():
    def loop(h_last):
        lp = Loop()
        for (a, b), h in zip((((0, 0), (4, 0)), ((4, 0), (4, 2)), ((4, 2), (0, 2)), ((0, 2), (0, 0))),
                             (0.2, 0.2, 0.2, h_last)):
            lp.strip(a, b, 0.5, h)
        return lp.value()
    v = loop(math.inf)                        # one strip over no plane
    assert math.isfinite(v) and v > loop(0.2)


def test_recheck_survives_degenerate_decap_loops(routed, tmp_path, monkeypatch):
    from haslam.route import critical_recheck as RC
    out = tmp_path / "out.kicad_pcb"
    routed.write(out)
    monkeypatch.setattr(RC.Loop, "value", lambda self, shares=False: 0.0)
    ph = RC.board_physics(out, brief=routed.brief, fills=None)
    for k, v in ph.items():
        if k.startswith("decap:"):
            assert "error" not in v and v.get("value") is None


def test_quote_rejects_nonphysical_values(routed, monkeypatch):
    from haslam.route import critical_modules as CM
    cell = next(m for m in routed.modules if m.kind == "cell")
    monkeypatch.setattr(CM, "_cell_value", lambda ctx, m: (-1.0, {}))
    assert CM.quote(routed.ctx, cell, store=False) is None
    assert any("rejected" in n for n in cell.notes)


def test_guard_zones_avoid_other_nets_and_outrank_planes():
    from types import SimpleNamespace as NS
    from shapely.geometry import Polygon, box
    from haslam.route.critical_recheck import guard_zones
    gnd = NS(net="GND", layers=["B.Cu"], outline=box(0, 0, 20, 20), name="", priority=0)
    vcc = NS(net="+3V3", layers=["B.Cu"], outline=box(8, 8, 12, 12), name="", priority=1)
    top = NS(net="VIN", layers=["F.Cu"], outline=box(0, 0, 20, 20), name="", priority=3)
    g = guard_zones(NS(zones=[gnd, vcc, top]), box(5, 5, 15, 15), "GND", "B.Cu", "haslam-crit:x")
    assert g and all(z[0] == "GND" and z[1] == "B.Cu" and z[4] == 2 for z in g)   # above both B.Cu zones
    for z in g:
        poly = Polygon(z[2][0])
        assert poly.intersection(vcc.outline).area == 0 and poly.within(gnd.outline.buffer(1e-9))


def test_retweak_watches_only_routed_modules():
    from types import SimpleNamespace as NS
    from haslam.route.critical_recheck import routed_stage
    sess = NS(modules=[NS(id="a", status="routed"), NS(id="b", status="skipped"), NS(id="c", status="partial")])
    assert set(routed_stage({"a": 1.0, "b": 2.0, "c": 0.5, "d": 0.1}, sess)) == {"a", "c"}


def test_run_retries_the_bridge_when_it_returns_nothing(tmp_path, monkeypatch):
    import shutil
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.route import bridge as BR
    from haslam.route import critical
    src = F.write_board(tmp_path / "in")
    monkeypatch.setattr(pcbnew_io, "export_dsn", lambda path, dsn, *a, **k: F.synth_info(load(path)))
    calls = []

    def fake_route(inp, out, seed=0, time_s=0.0, workdir=None, opts=None, log=None, task_input=None):
        assert Path(task_input) == Path(src)      # its copper alone is the input's; `inp` carries ours
        calls.append(time_s)
        if len(calls) == 1:
            return dict(status="no_session")      # Freerouting killed at its deadline
        assert W.GUARD_PREFIX in Path(inp).read_text()      # the bridge sees the guards
        shutil.copy(inp, out)
        return dict(status="routed")
    monkeypatch.setattr(BR, "route", fake_route)
    out = tmp_path / "out" / "board.kicad_pcb"
    rep = critical.run(src, out, time_s=300, log=lambda *a: None)
    assert len(calls) == 2 and calls[1] > 0.5 * calls[0] and rep["bridge"]["status"] == "routed"
    assert W.GUARD_PREFIX not in out.read_text() and len(W.routing(out)) == rep["critical"]["tracks"] + rep["critical"]["vias"]


def test_overlapping_guards_merge_into_one_layer_of_pours():
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import merge_guards
    a = ("GND", "B.Cu", [list(box(0, 0, 4, 4).exterior.coords)], "haslam-crit:cell:a", 1)
    b = ("GND", "B.Cu", [list(box(3, 3, 7, 7).exterior.coords)], "haslam-crit:crystal:b", 1)
    c = ("GND", "In1.Cu", [list(box(0, 0, 2, 2).exterior.coords)], "haslam-crit:cell:a", 3)
    g = merge_guards([a, b, c])
    bl = [Polygon(z[2][0]) for z in g if z[1] == "B.Cu"]
    for i, p in enumerate(bl):                       # no two pieces on one layer overlap
        for q in bl[i + 1:]:
            assert p.intersection(q).area < 1e-9
    assert unary_union(bl).area == pytest.approx(16 + 16 - 1)
    assert [z[4] for z in g if z[1] == "In1.Cu"] == [3]


def test_joint_never_moves_locked_parts(tmp_path):
    from haslam.board.kicad_file import load
    from haslam.route.critical import Session
    from haslam.route.critical_joint import optimize_modules
    p = F.write_board(tmp_path)
    b = load(p)
    s = Session(p, info=F.synth_info(b), board=b, log=lambda *a: None)
    keep = {f.uuid for f in b.footprints if f.ref in ("C1", "U1", "C3", "Y1")}
    poses, copper, rep = optimize_modules(b, s.brief, terms=None, locked=keep, session=s, time_s=60)
    assert not set(poses) & keep


def test_corridor_failure_is_reported_not_hidden(tmp_path, monkeypatch):
    from haslam.route import constraints as CN
    def boom(*a, **k):
        raise RuntimeError("no spokes today")
    monkeypatch.setattr(CN, "thermal_corridors", boom)
    s = F.session(tmp_path)
    assert any("thermal corridors unavailable" in n for n in s.report()["space_notes"])


def test_castellated_pad_anchors_keep_each_layers_copper(tmp_path):
    """A pad number with a through-hole pad and an SMD twin on F.Cu: a route may end on the
    twin only on F.Cu (a B.Cu end there was a dangling track in KiCad's DRC)."""
    from shapely.geometry import Point
    from haslam.route.critical_modules import anchor
    s = F.session(tmp_path, twin=True)
    j1 = next(f for f in s.board.footprints if f.ref == "J1")
    t = s.space.terminal(j1.uuid, ["1"])
    assert set(t.layers) == {"F.Cu", "B.Cu"} and len(t.items) == 2
    twin = Point(j1.x + 1.9, j1.y - 1.0)                  # inside the SMD twin only
    a = anchor(t)
    assert a.geom_on("F.Cu").contains(twin) and not a.geom_on("B.Cu").contains(twin)
    for l in t.layers:                                     # a stub start lies on that layer's copper
        assert a.geom_on(l).distance(Point(a.centre_on(l))) < 1e-9
    gr = s.router
    grid = gr.window([a])
    cost = gr.cost_layer(grid, "VIN", "B.Cu", 0.25)[None]
    ks = gr._cells(grid, a, 0, cost, grid.nx * grid.ny, "B.Cu")
    xs = [grid.xy(int(k % grid.nx), int(k // grid.nx)) for k in ks]
    assert xs and all(not twin.buffer(0.3).contains(Point(p)) for p in xs)


def test_chain_tail_is_left_to_the_bridge(tmp_path):
    s = F.session(tmp_path)                            # default: no locked copper after the protector
    s.route()
    ch = next(m for m in s.modules if m.kind == "chain")
    T = ch.spec["_T"]
    refs = [s.ctx.fp[t.fp].ref for t in T]
    k = refs.index("D1")
    assert ch.hops.get("hop0") is not None                         # connector -> protector, routed
    assert all(f"hop{j}" not in ch.hops for j in range(k, len(T) - 1))   # nothing after the protector
    assert any("after the protector" in n for n in ch.notes)


def _blocked_session(tmp_path, monkeypatch, kind, prefix):
    """A session whose same-layer routes for `kind` modules' hops tagged `prefix` all fail (no room
    on the shared layer), recording those modules' route_hop calls as (tag, via)."""
    from haslam.route import critical_modules as CM
    calls = []
    real = CM.route_hop

    def fake(ctx, m, tag, *a, **kw):
        if m.kind != kind:
            return real(ctx, m, tag, *a, **kw)
        calls.append((tag, bool(kw.get("via"))))
        if tag.startswith(prefix) and not kw.get("via"):
            return None
        return real(ctx, m, tag, *a, **kw)
    monkeypatch.setattr(CM, "route_hop", fake)
    s = F.session(tmp_path)
    s.route()
    return s, calls


def test_crystal_traces_never_fall_back_to_a_via(tmp_path, monkeypatch):
    """crystals-clocks.md XTAL-DMIN (Espressif): no vias on the clock input/output traces. A
    crystal hop with no same-layer route is left to the bridge, not routed through a via."""
    s, calls = _blocked_session(tmp_path, monkeypatch, "crystal", "xt:")
    assert any(t.startswith("xt:") for t, _ in calls)
    assert not [t for t, v in calls if t.startswith("xt:") and v]
    m = next(m for m in s.modules if m.kind == "crystal")
    assert m.status in ("partial", "failed")
    assert any("no vias on crystal traces" in n for n in m.notes)


def test_connector_to_tvs_hop_never_takes_a_via(tmp_path, monkeypatch):
    """interfaces/usb2.md "ESD path order, 0 vias"; emc-placement.md: no via or stub before the
    TVS. Hop 0 (connector -> TVS) with no same-layer route asks for same-side placement."""
    s, calls = _blocked_session(tmp_path, monkeypatch, "chain", "hop0")
    assert ("hop0", False) in calls and ("hop0", True) not in calls
    ch = next(m for m in s.modules if m.kind == "chain")
    assert any("connector->TVS needs same-side placement" in n for n in ch.notes)


def test_bare_ctx_options_fall_back_to_the_session_defaults():
    """critical-net-routing.md: decap_max_mm 10 mm, chain_tail off; a Ctx built without the
    Session's merge (excite.dc) must route the same."""
    from types import SimpleNamespace

    from haslam.board.model import Board
    from haslam.route.critical import DEFAULTS
    from haslam.route.critical_modules import Ctx, _opt
    ctx = Ctx(None, None, {}, Board(path="x.kicad_pcb", version=20250114, footprints=[], nets={}))
    assert _opt(ctx, "decap_max_mm") == DEFAULTS["decap_max_mm"] == 10.0
    assert _opt(ctx, "chain_tail") is DEFAULTS["chain_tail"] is False
    assert _opt(SimpleNamespace(opts={"decap_max_mm": 4.0}), "decap_max_mm") == 4.0


def _rail_islands(tmp_path, reach):
    from shapely.ops import unary_union
    s = F.session(tmp_path, rails="all", rail_complete_mm=reach)
    s.route()
    sp = s.space
    out = []
    for r in s.rails:
        if not (r.get("routed") and r.get("items")):
            continue
        net = r["net"]
        f = next(f for f in s.board.footprints if f.ref == r["source"])
        st = sp.terminal(f.uuid, [p.number for p in f.pads if p.net == net])
        comp = sp.component(net, [(st.geom, st.layers)])
        ids = {id(x) for x in comp}
        geo = unary_union([x.geom.buffer(x.r) if x.r > 0 else x.geom for x in comp])
        out += [it.owner for it in sp.pads if it.net == net and it.kind == "pad" and id(it) not in ids
                and geo.distance(it.geom) <= 20.0]
    return out, s


def test_routed_rails_leave_no_nearby_islands(tmp_path):
    """A routed rail joins the rest of its net's pads within reach itself: Freerouting left
    such islands unrouted rather than join the middle of a fixed track (bipolar supply)."""
    left, _ = _rail_islands(tmp_path / "a", 0.0)
    assert left                                          # without it, the FB pin's island stays
    left, s = _rail_islands(tmp_path / "b", 20.0)
    assert not left
    sp = s.space
    for it in sp.routed:                                 # and the joins are exactly legal
        others = [x for x in sp.routed if x is not it]
        if it.kind == "track":
            l = next(iter(it.layers))
            assert not sp.track_violations(it.net, l, it.width, it.geom.coords[0], it.geom.coords[-1], ignore=others)


def test_critical_nets_join_their_nearby_pads(tmp_path):
    """A pad of a critical net next to its critical copper (a VIN pull-up beside the buck's
    input capacitor) is joined by the critical stage, not left as an island beside a fixed
    track."""
    def joined(reach, d):
        s = F.session(d, extra=[F.PULLUP], complete_mm=reach, rails="none")
        s.route()
        sp = s.space
        u1 = next(f.uuid for f in s.board.footprints if f.ref == "U1")
        vin = sp.terminal(u1, ["3"])
        r9 = sp.terminal(next(f.uuid for f in s.board.footprints if f.ref == "R9"), ["1"])
        comp = {id(x) for x in sp.component("VIN", [(vin.geom, vin.layers)])}
        return any(id(x) in comp for x in r9.items), s
    assert not joined(0.0, tmp_path / "a")[0]
    ok, s = joined(8.0, tmp_path / "b")
    assert ok and s.report()["completed"].get("VIN", 0) >= 1


def test_routes_that_wall_off_another_nets_pin_are_detected(tmp_path):
    """GridRouter.boxes_in: a route that encloses another net's unrouted pin is reported (the
    olimex converter's FB pin, walled in by a ground hop, was left unrouted by the bridge);
    one that passes at a distance is not."""
    from haslam.route.critical_grid import Route
    s = F.session(tmp_path)                      # nothing routed: the XTAL2 pin is free
    sp, gr = s.space, s.router
    u2 = next(f.uuid for f in s.board.footprints if f.ref == "U2")
    pin = next(it for it in sp.pads_by_fp[u2] if it.owner[1] == "3")
    x0, y0, x1, y1 = pin.geom.bounds
    m = 0.45
    ring = [(x0 - m, y0 - m), (x1 + m, y0 - m), (x1 + m, y1 + m), (x0 - m, y1 + m), (x0 - m, y0 - m)]
    rt = Route(net="GND", width=0.2, segs=[("F.Cu", a, b) for a, b in zip(ring[:-1], ring[1:])], vias=[], length=0.0)
    assert any(it is pin for it, _ in gr.boxes_in(rt))
    far = Route(net="GND", width=0.2, segs=[("F.Cu", (x0 - 1.4, y0 - 3.0), (x0 - 1.4, y1 + 3.0))], vias=[], length=6.0)
    assert not any(it is pin for it, _ in gr.boxes_in(far))


def test_islands_of_a_critical_net_are_joined(tmp_path):
    """Two decaps of one rail are two islands of fixed copper; the bridge left such a pair
    unjoined (noisecard +1V8), so the critical stage joins islands within island_mm."""
    from haslam.route.critical_rails import _islands
    s0 = F.session(tmp_path / "a", island_mm=0.0, complete_mm=0.0, rails="none")
    s0.route()
    assert len(_islands(s0.ctx, "+3V3")) >= 2
    s1 = F.session(tmp_path / "b", island_mm=20.0, complete_mm=0.0, rails="none")
    s1.route()
    assert len(_islands(s1.ctx, "+3V3")) == 1


# ----------------------------------------------------------------------------- brief fields
def _uuid_of(s, ref):
    return next(f.uuid for f in s.board.footprints if f.ref == ref)


def test_unowned_capacitors_are_not_paired(tmp_path):
    """caps_p < 0.5: the capacitor is not this IC's; the decap routes no pair to it."""
    s = F.session(tmp_path)
    d = next(x for x in s.brief["structures"] if x["kind"] == "decap" and x.get("ic") == _uuid_of(s, "U2"))
    c3 = _uuid_of(s, "C3")
    d["caps_p"] = {c3: 0.3}
    d["pin_caps"] = {}
    s.route()
    m = next(x for x in s.modules if x.id == d["id"])
    assert m.status == "skipped" and not m.copper


def test_power_path_routes_as_a_loop_sized_by_the_interval_bound(tmp_path):
    """A power_path module routes its loop like a cell, its widths from the upper bound of
    the excitation interval (capped by the terminals), and quotes it against the power-path
    budget."""
    s = F.session(tmp_path, kinds=("path",), rails="none")
    cell = next(x for x in s.brief["structures"] if x["kind"] == "commutation_cell")
    pp = dict(cell, id="path:test", kind="power_path", sw=None,
              excite={"V": 12.0, "I": 0.5, "I_belief": {"value": 0.5, "unit": "A", "interval": [0.2, 3.0]}})
    s.brief["structures"] = [pp]
    s.route()
    m = next(x for x in s.modules if x.id == "path:test")
    assert m.kind == "path" and m.status in ("routed", "partial") and m.copper
    assert m.physics.get("unit") == "nH" and m.physics.get("value", 0) > 0
    assert "load step" in m.physics.get("basis", "")
    vin = next(rt for rt in m.hops.values() if rt is not None and rt.net == "VIN")
    from haslam.route.critical_physics import ipc2221_width
    assert vin.width >= min(ipc2221_width(3.0), 1.0) - 1e-6     # sized for 3 A, not the 0.5 A point value


def test_rail_group_capacitors_stub_to_their_nearest_load(tmp_path):
    s = F.session(tmp_path, kinds=("rgroup",), rails="none")
    s.brief["structures"] = [dict(id="rg:+3V3", kind="rail_group", rail="+3V3", ground="GND",
                                  loads=[_uuid_of(s, "U2")], caps=[_uuid_of(s, "C3")], pairing="nearest_load",
                                  members_ref={}, priority=48.0, confidence=0.9)]
    s.route()
    m = next(x for x in s.modules if x.id == "rg:+3V3")
    assert m.kind == "rgroup" and m.status == "routed"
    sp = s.space
    tp = sp.terminal(_uuid_of(s, "U2"), ["8"])
    tr = sp.terminal(_uuid_of(s, "C3"), ["1"])
    assert s.ctx.connected("+3V3", tr, tp)


def test_weak_ground_islands_get_stitching_vias(tmp_path):
    """A ground pour piece holding pads, cut off on its layer and tied by no via, gets vias
    into the ground fill of another layer (exactly legal); the layer's largest piece and a
    piece already tied are left alone."""
    from shapely.geometry import box
    s = F.session(tmp_path)
    s.route()
    sp = s.space
    c2 = next(f for f in s.board.footprints if f.ref == "C2")
    g = sp.terminal(c2.uuid, ["2"]).geom.buffer(1.6)                 # an F.Cu island around C2's ground pad
    fills = {"GND": {"F.Cu": [g, box(101, 125, 112, 129)], "B.Cu": [box(100.5, 100.5, 139.5, 129.5)]}}
    before = [it for it in sp.routed if it.kind == "via"]
    n = s.stitch_ground(fills)
    new = [it for it in sp.routed if it.kind == "via" and it not in before]
    assert n == len(new) >= 1 and all(g.contains(v.geom) for v in new)
    for v in new:
        assert not sp.via_violations("GND", v.geom.x, v.geom.y, ignore=[v])
    assert s.stitch_ground(fills) == 0 or len(new) < 3              # tied now: no more than `want` barrels



def test_wide_loop_hops_are_trimmed_within_the_tolerance(tmp_path):
    """Hops wider than the loop needs are narrowed to the narrowest width whose loop stays
    within trim_tol of the wide one, never below the class width or the current's floor, and
    the narrowed copper stays exactly legal."""
    wide = F.session(tmp_path / "a", trim_tol=0.0).route()
    trim = F.session(tmp_path / "b", trim_tol=0.25).route()
    v0 = {m.id: m.physics.get("value") for m in wide.modules if m.kind in ("cell", "decap")}
    w0 = {(m.id, k): r.width for m in wide.modules for k, r in m.hops.items() if r is not None}
    narrowed = 0
    sp = trim.space
    for m in trim.modules:
        if m.kind not in ("cell", "decap") or v0.get(m.id) is None:
            continue
        assert m.physics["value"] <= v0[m.id] * 1.25 + 1e-9
        for k, rt in m.hops.items():
            if rt is None or not rt.segs:
                continue
            lay = rt.segs[0][0]
            mn, opt, mx = sp.width_limits(rt.net, lay)
            assert rt.width >= min(opt, w0[(m.id, k)]) - 1e-9
            assert rt.width >= (m.spec.get("_floor") or {}).get(k, 0.0) - 1e-9 or rt.width == w0[(m.id, k)]
            narrowed += rt.width < w0[(m.id, k)] - 1e-6
            tracks = [it for it in m.copper if it.kind == "track" and it.owner == (m.id, k)]
            assert tracks and {round(it.width, 9) for it in tracks} == {round(rt.seg_w(i), 9) for i in range(len(rt.segs))}
    assert narrowed >= 1
    for it in sp.routed:
        if it.kind == "track":
            others = [x for x in sp.routed if x is not it]
            a, b = it.geom.coords[0], it.geom.coords[-1]
            assert not sp.track_violations(it.net, next(iter(it.layers)), it.width, a, b, ignore=others), it.owner


def test_rail_branches_that_fit_only_the_class_width_are_left_to_the_bridge(tmp_path):
    """A rail branch routed at the class width has no drop physics over the general router's
    track and is a locked wall (suzyqboard: a 17 mm VBUS track between the USB connectors cut
    D- and CC): it is ripped up; a wider one stays; rails="all" keeps both."""
    from haslam.route.critical_modules import Module, anchor, route_hop
    from haslam.route.critical_rails import _class_only
    for mode, keep_narrow in (("auto", False), ("all", True)):
        s = F.session(tmp_path / mode, rails=mode)
        ctx, sp = s.ctx, s.space
        a = sp.terminal(_uuid(s, "C3"), ["1"])
        b = sp.terminal(_uuid(s, "U2"), ["8"])
        mn, opt, mx = sp.width_limits("+3V3", "F.Cu")
        for w, kept in ((opt, keep_narrow), (1.6 * opt, True)):
            m = Module(id=f"rail:test{w}", kind="rail", spec={}, parts=[])
            rt = route_hop(ctx, m, "br:x", "+3V3", [anchor(a)], [anchor(b)], [w], ["F.Cu"])
            assert rt is not None and m.copper
            n0 = len(sp.routed)
            ripped = _class_only(ctx, m, "br:x", rt, opt)
            assert ripped == (not kept)
            assert bool(m.copper) == kept and (len(sp.routed) == n0) == kept
            sp.remove(list(m.copper))


def test_every_join_is_at_a_centre_or_a_corner(tmp_path):
    """Freerouting joins a wire to a pad or via only at its centre and to another wire only
    at a corner (lambdakb: a decap stub KiCad saw connected was an open connection for the
    bridge). A track ending on another track's body splits that body there; one ending off a
    pad's centre gets a neck to it; both exactly legal; the owners' copper lists follow. (With
    rule D ends, pad_entry "centreline", no centre piece is added: translate.tie_pins ties them
    in the DSN; test_route_plan_rules.)"""
    s = F.session(tmp_path, corner_joins=False, pad_entry="centre").route()
    sp = s.space
    body = max((it for it in sp.routed if it.kind == "track" and it.net != "GND"), key=lambda it: it.geom.length)
    layer = next(iter(body.layers))
    mid = body.geom.interpolate(0.5, normalized=True)
    t1 = sp.add_track(body.net, layer, body.width, (mid.x, mid.y), (mid.x, mid.y), owner=body.owner)
    pad = next(p for p in sp.pads if p.net == body.net and layer in p.layers and p.pos is not None)
    x0, y0, x1, y1 = pad.geom.bounds
    off = (pad.pos[0] + 0.25 * (x1 - x0) * 0.5, pad.pos[1])
    t2 = sp.add_track(body.net, layer, 0.1, off, off, owner=body.owner)
    m = next(x for x in s.modules + list(getattr(s.ctx, "rail_modules", [])) if x.id == body.owner[0])
    m.copper += [t1, t2]
    rep = s.join_at_corners()
    assert rep["splits"] >= 1 and rep["necks"] >= 1 and rep["left"] == 0
    assert body not in sp.routed and body not in m.copper
    corners = {tuple(round(c, 6) for c in pt) for it in sp.routed if it.kind == "track" and it.net == body.net
               for pt in (it.geom.coords[0], it.geom.coords[-1])}
    assert (round(mid.x, 6), round(mid.y, 6)) in corners
    assert tuple(round(c, 6) for c in pad.pos) in corners
    for it in m.copper:
        assert it in sp.routed
    for it in sp.routed:
        if it.kind == "track" and it not in (t1, t2):
            others = [x for x in sp.routed if x is not it]
            a, b = it.geom.coords[0], it.geom.coords[-1]
            assert not sp.track_violations(it.net, next(iter(it.layers)), it.width, a, b, ignore=others), it.owner


def test_a_light_branch_never_inherits_the_trunk_current(tmp_path, monkeypatch):
    """When the trunk (to the farthest load) is left to the router, the other branches carry
    their own loads' current, not the rail's design current (suzyqboard: a 0 A pull-up got a
    10 mm, 3 A-wide track after the VBUS trunk was ripped)."""
    from haslam.route import critical_rails as CR
    calls = []
    real = CR._class_only

    def first_ripped(ctx, m, tag, rt, opt):
        calls.append(tag)
        if len(calls) == 1:
            return real(ctx, m, tag, rt, rt.width * 2.0)      # as if only the class width fitted
        return real(ctx, m, tag, rt, opt)
    monkeypatch.setattr(CR, "_class_only", first_ripped)
    s = F.session(tmp_path, rails="auto", extra=[F.PULLUP]).route()       # VIN: the buck and a pull-up
    checked = 0
    for r in s.rails:
        if not r.get("branches") or "design_A" not in r:
            continue
        loads = r["loads"]
        checked += len(r["branches"]) - 1
        for k, b in enumerate(r["branches"]):
            if k == 0 or "current_A" not in b:
                continue
            assert b["current_A"] <= max(loads[b["load"]], 0.05) + 1e-9, (r["net"], b)
    assert calls and checked >= 1


# ----------------------------------------------------------------------------- one objective with the placer
def test_modules_are_priced_against_the_place_terms(routed):
    """Every quoted module carries the allocation of the place terms' structure of its id
    (calibrated decap budgets, careful-layout clamps), so the module stage, the recheck and
    the placer optimize one objective."""
    by_id = {st.id: st for st in routed.terms.structs}
    n = 0
    for m in routed.modules:
        if m.physics.get("alloc") is None:
            continue
        sts = [st for i, st in by_id.items() if i == m.id or i.startswith(m.id + "#")]
        assert sts, m.id
        assert any(abs(m.physics["alloc"] - round(st.alloc.value, 4)) < 1e-6 for st in sts), m.id
        n += 1
    assert n >= 4


def test_decap_fallback_budget_is_per_pin_not_divided_again(tmp_path):
    """Without place terms, a decap's allocation is priors.decap_budget per power pin as the
    place terms read it; it was divided by the pin count a second time (canhw: u 13.9)."""
    from haslam.physics import priors as PR
    from haslam.route.critical_modules import allocation
    s = F.session(tmp_path, place_allocs=False)
    assert s.terms is None
    from haslam.route.critical_modules import modules_from_brief
    m = next(x for x in modules_from_brief(s.brief) if x.kind == "decap")
    m.spec = dict(m.spec, power_pins=["1", "2", "3", "4"])
    a = allocation(s.ctx, m)
    b = PR.decap_budget(s.ctx.volts(m.spec.get("rail")) or 3.3, s.ctx.npins(m.spec.get("ic")), 4,
                        function=m.spec.get("function"))
    assert abs(a.value - b.value) < 1e-9


def test_decap_spend_prices_pin_clusters_and_nearest_pin_caps():
    """decap_spend: a pin cluster's capacitors in parallel (each at its mean loop to the
    cluster's pins), a nearest_pin structure its capacitor's best loop; the worst u wins."""
    from types import SimpleNamespace as NS
    from haslam.physics import priors as PR
    from haslam.route.critical_modules import decap_spend
    B = lambda v: PR.Belief(v, "nH", "t")                                   # noqa: E731
    pairs = [("1", "a", 2.0), ("2", "a", 4.0), ("1", "b", 6.0), ("5", "c", 3.0)]
    ref = {"a": "C1", "b": "C2", "c": "C3"}.get
    cl = NS(id="d#0", alloc=B(2.0), info=dict(pins=["1", "2"]), labels=["C1", "C2"])
    npin = NS(id="d#C3", alloc=B(6.0), info=dict(pairing="nearest_pin", pins=["5"]), labels=["C3"])
    v, a, ex = decap_spend(pairs, [cl, npin], ref, B(1.0))
    assert abs(v - 1.0 / (1 / 3.0 + 1 / 6.0)) < 1e-3 and a.value == 2.0        # cluster: (2+4)/2 || 6
    assert {c["id"] for c in ex["clusters"]} == {"d#0", "d#C3"}
    v2, a2, _ = decap_spend(pairs, [], ref, B(1.0))
    assert v2 == 4.0 and a2.value == 1.0                                        # worst pin: 2 || 6 = 1.5 vs 4 vs 3


def test_cell_loops_through_every_owned_input_cap_in_parallel(tmp_path):
    """The hot loop through a second owned input capacitor counts in parallel, as in the
    place terms (haslam.physics.build._commutation); an unlikely capacitor does not."""
    from haslam.route.critical_modules import _cell_value, cell_variants
    s = F.session(tmp_path).route()
    m = next(x for x in s.modules if x.kind == "cell")
    v1, _ = _cell_value(s.ctx, m)
    T = m.spec["_T"]
    other = next(f.uuid for f in s.board.footprints if f.ref == "C3")            # a stand-in second input cap

    def term_of(c, net):                                                         # at the first cap's pads
        return T[0] if net == T[0].net else T[-1]
    spec = dict(m.spec, caps=[T[0].fp, other], caps_p={T[0].fp: 0.9, other: 0.9})
    assert len(cell_variants(spec, T, term_of)) == 2
    assert len(cell_variants(dict(spec, caps_p={T[0].fp: 0.95, other: 0.01}), T, term_of)) == 1
    m.spec = dict(m.spec, caps=[T[0].fp, other], caps_p={T[0].fp: 0.9, other: 0.9})
    v2, ex = _cell_value(s.ctx, m)
    assert ex["variants"] >= 1 and v2 <= v1 + 1e-9


def test_crystal_pulling_is_a_quarter_of_the_trace_capacitance(routed):
    """Each crystal net's trace capacitance adds to one load capacitor; C_L moves by C / 4."""
    from haslam.physics import priors as PR
    m = next(x for x in routed.modules if x.kind == "crystal")
    _, S = PR.crystal_budget(m.spec.get("f_Hz"))
    assert abs(m.physics["value"] - S * m.physics["c_trace_pf"] / 4.0) < 1e-3


def test_surge_via_runs_to_the_plane_under_the_protector(routed, tmp_path, monkeypatch):
    """The recheck's protector via is as long as the height of the plane under the protector
    (place terms' EsdComp), the board thickness only without a plane."""
    from haslam.route import critical_recheck as R
    from haslam.route.critical_modules import modules_from_brief
    dst = tmp_path / "b.kicad_pcb"
    routed.write(dst)
    from haslam.board.kicad_file import load
    rb = R.RoutedBoard(load(dst), fills=None, brief=routed.brief)
    spec = next(x for x in modules_from_brief(routed.brief) if x.kind == "chain").spec
    monkeypatch.setattr(rb, "h_at", lambda *a, **k: 0.2)
    v_thin, _ = R.chain_value(rb, spec)
    monkeypatch.setattr(rb, "h_at", lambda *a, **k: R.INF)
    v_none, _ = R.chain_value(rb, spec)
    assert v_thin < v_none


def test_joint_and_recheck_are_window_scoped(tmp_path):
    """optimize_modules(window=...) works only on the modules with a member part in the
    window and moves only parts inside it (no rails); board_physics / recheck with a window
    report only those modules (the haslam.joint loop re-places and re-routes locally)."""
    from shapely.geometry import box
    from haslam.board.kicad_file import load
    from haslam.route import critical_recheck as R
    from haslam.route.critical import Session
    from haslam.route.critical_joint import optimize_modules
    p = F.write_board(tmp_path)
    b = load(p)
    s = Session(p, info=F.synth_info(b), board=b, log=lambda *a: None)
    y1 = next(f for f in b.footprints if f.ref == "Y1")
    win = box(y1.x - 4, y1.y - 4, y1.x + 4, y1.y + 4)
    poses, copper, rep = optimize_modules(b, s.brief, locked=set(), session=s, time_s=60, window=win)
    ids = {m["id"] for m in rep["modules"]}
    assert ids and all(any(win.intersects(__import__("shapely").Point(f.x, f.y)) for f in b.footprints
                           if f.uuid in next(x for x in s.modules if x.id == i).parts) for i in ids)
    assert "cell:buck:U1" not in ids and "rails" not in rep
    for u in poses:
        f = next(f for f in b.footprints if f.uuid == u)
        assert win.intersects(__import__("shapely").Point(f.x, f.y))
    dst = tmp_path / "w.kicad_pcb"
    s.write(dst)
    ph = R.board_physics(dst, brief=s.brief, fills=None, window=win.bounds, rails=False)
    assert set(ph) <= ids | {"_rails"} and "_rails" not in ph


def test_decap_over_its_rail_plane_goes_into_the_plane(tmp_path, monkeypatch):
    """A decap whose rail is a plane under both the capacitor and the IC pin, more than
    decap_plane_mm away, gets a via into that plane instead of a surface track around the
    IC (canhw: 30+ locked stubs around an LQFP-100 took its signal escapes)."""
    from shapely.geometry import box
    from haslam.route import critical_modules as CM
    s = F.session(tmp_path)
    sp = s.space
    sp.zones.append(("+3V3", "B.Cu", box(100.5, 100.5, 139.5, 129.5), 0))
    monkeypatch.setattr(CM, "_rail_plane", lambda ctx, rail, a, b: "B.Cu" if rail == "+3V3" else None)
    s.route()
    m = next(x for x in s.modules if x.id == "decap:U2:+3V3")
    assert any("into the B.Cu +3V3 plane" in n for n in m.notes)
    assert not any(k.startswith("rail:") and v is not None for k, v in m.hops.items())
    vias = [it for it in m.copper if it.kind == "via" and it.net == "+3V3"]
    c3 = sp.terminal(_uuid(s, "C3"), ["1"])
    assert vias and min(v.geom.distance(c3.geom) for v in vias) < 1.5
    for v in vias:
        assert not sp.via_violations("+3V3", v.geom.x, v.geom.y, ignore=[v])


def test_pad_requirement_reads_net_conditions_against_another_net(tmp_path):
    """A pad's clearance from a routing class is read against a track of another net of the
    class: with the class representative on the pad's own net, a custom rule "A.Net != B.Net"
    never matched and the pad got the net class clearance (oasis: C2's +18V pad 0.15 instead
    of 0.2 mm, Freerouting routed 30 um inside it)."""
    from haslam.board.kicad_file import load
    from haslam.route import constraints as CN
    p = F.write_board(tmp_path)
    p.with_suffix(".kicad_dru").write_text(
        '(version 1)\n(rule "track to pad"\n  (condition "A.Type == \'pad\' && B.Type == \'track\' && A.Net != B.Net")\n'
        '  (constraint clearance (min 0.33mm))\n)\n')
    b = load(p)
    info = F.synth_info(b)
    plan = CN.plan(info, p, {})
    rc = next(rc for rc in plan.classes.values() if rc.rep)
    pad = next(pd for pd in info["pads"] if pd["net"] == rc.rep and "F.Cu" in pd["layers"])
    cls = plan.pin_class[(pad["comp"], pad["pin"])]
    tw, vw = plan.obstacle_classes[cls].values[(rc.name, "F.Cu")]
    assert tw >= 0.33 - 1e-9


def test_dense_ic_signal_pins_keep_escape_corridors(tmp_path):
    """escape_mm builds, for each signal pad of a dense IC, the strip from its outer end
    outward along its long axis; critical vias of other nets stay out of them and critical
    tracks pay to enter them (canhw: crit 18-21 unconnected -> 15 with 1.5 mm corridors)."""
    import math as _m
    s = F.session(tmp_path, escape_mm=1.5, escape_pins=8)
    esc = s.router.escapes
    u2 = next(f for f in s.board.footprints if f.ref == "U2")
    nets = {n for _, _, n in esc}
    assert "Net-(U2-XTAL1)" in nets and "Net-(U2-XTAL2)" in nets
    assert not nets & {"GND", "+3V3"}                                      # ground and rails are not escapes
    for g, l, n in esc:
        pad = next(it for it in s.space.pads_by_fp[u2.uuid] if it.net == n)
        c = g.centroid
        assert _m.dist((c.x, c.y), (u2.x, u2.y)) > _m.dist(pad.pos, (u2.x, u2.y))   # outward
        assert not g.intersects(pad.geom.buffer(-1e-3))                    # beyond the pad
    s.route()
    for it in s.space.routed:
        if it.kind == "via":
            assert not s.router.escape_hit(it.net, it.geom, it.r), it.owner


def test_pads_the_placement_starves_get_their_spokes_first(tmp_path, monkeypatch):
    """KiCad's DRC on the bare board names a starved thermal (paw3395: C11's GND pad):
    Session.thermal_spokes lays the missing spoke as a legal track of the pad's net from
    inside the pad into the zone's fill, before any module, so module copper keeps clear."""
    from shapely.geometry import box
    from haslam.board import pcbnew_io
    from haslam.route import drc
    s = F.session(tmp_path)
    pad = next(p for p in s.info["pads"] if p["ref"] == "J1" and p["number"] == "2")      # GND, through hole
    zone_uuid = next(z.uuid for z in s.board.zones if z.net == "GND")
    monkeypatch.setattr(drc, "run", lambda *a, **k: {"violations": [dict(
        type="starved_thermal", severity="error",
        description="Thermal relief connection to zone incomplete (layer B.Cu; zone min spoke count 2; actual 1)",
        items=[dict(uuid=zone_uuid), dict(uuid=pad["uuid"])])], "unconnected_items": []})
    monkeypatch.setattr(pcbnew_io, "zone_fills", lambda *a, **k: {"zones": [dict(
        uuid=zone_uuid, net="GND", layers={"B.Cu": [[list(box(100.5, 100.5, 139.5, 129.5).exterior.coords)]]})]})
    mods = s.thermal_spokes()
    assert len(mods) == 1 and mods[0].copper
    for it in mods[0].copper:
        assert it.net == "GND" and set(it.layers) == {"B.Cu"}
        a, b = it.geom.coords[0], it.geom.coords[-1]
        assert not s.space.track_violations("GND", "B.Cu", it.width, a, b, ignore=[it])
    s.pre_modules = mods
    s.route()
    assert s.modules[0].id == "spokes"


def test_writer_edits_kicad6_files_with_spaces_and_tstamps(tmp_path):
    """KiCad 6/7 files indent by two spaces and id items by (tstamp ...): rip-up and lock must see them."""
    src = tmp_path / "k6.kicad_pcb"
    src.write_text('(kicad_pcb (version 20211014) (generator pcbnew)\n'
                   '  (net 0 "")\n  (net 1 "A")\n'
                   '  (gr_poly (pts (xy 0 0) (arc (start 1 1) (mid 2 2) (end 3 3))) (layer "Edge.Cuts") (width 0.1) (tstamp 00000000-0000-0000-0000-00000000000e))\n'
                   '  (segment (start 0 0) (end 1 0) (width 0.2) (layer "F.Cu") (net 1) (tstamp 11111111-1111-1111-1111-111111111111))\n'
                   '  (segment (start 1 0) (end 2 0) (width 0.2) (layer "F.Cu") (net 1) (tstamp 22222222-2222-2222-2222-222222222222))\n'
                   '  (via (at 2 0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1) (tstamp 33333333-3333-3333-3333-333333333333))\n'
                   ')\n')
    items = W.routing(src)
    assert [(i["kind"], i["uuid"][:2]) for i in items] == [("segment", "11"), ("segment", "22"), ("via", "33")]
    dst = tmp_path / "out.kicad_pcb"
    W.edit(src, dst, remove=["11111111-1111-1111-1111-111111111111", "33333333-3333-3333-3333-333333333333"])
    text = dst.read_text()
    assert "1111" not in text and "3333" not in text and "2222" in text and "(arc (start 1 1)" in text


def test_recheck_pairs_an_unpaired_decap_with_its_nearest_power_pin(routed, tmp_path):
    """A nearest_pin decap's capacitor is priced at the IC power pin nearest it, as the
    module stage and the place terms pair it, not at power_pins[0] (helios U4: caps 0.9 mm
    from their pins were priced at pin 1, 6-8 mm away)."""
    from haslam.board.kicad_file import load
    from haslam.route import critical_recheck as R
    dst = tmp_path / "b.kicad_pcb"
    routed.write(dst)
    b = load(dst)
    rb = R.RoutedBoard(b, fills=None, brief=routed.brief)
    uid = {f.ref: f.uuid for f in b.footprints}
    s = dict(kind="decap", ic=uid["U2"], rail="+3V3", ground="GND", power_pins=["4", "8"], caps=[uid["C3"]],
             pairing="nearest_pin", pin_caps={})
    pairs, _ = R.decap_pairs(rb, s)
    assert [(p, c) for p, c, _ in pairs] == [("8", uid["C3"])]


def test_crystal_trace_capacitance_uses_the_dielectric_under_the_trace():
    """A bottom-side crystal trace is priced with the dielectric between it and its plane, not the
    top prepreg (er[0] for every layer)."""
    from haslam.route.critical_physics import dielectric_er
    cu = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    z = {"F.Cu": 0.0, "In1.Cu": 0.2, "In2.Cu": 1.4, "B.Cu": 1.6}
    er = [3.7, 4.6, 4.0]
    assert dielectric_er(cu, z, er, "F.Cu", "In1.Cu") == 3.7
    assert dielectric_er(cu, z, er, "B.Cu", "In2.Cu") == 4.0
    assert dielectric_er(cu, z, er, "B.Cu", None) == 4.0
    assert dielectric_er(cu, z, er, "F.Cu", "In2.Cu") == pytest.approx((3.7 * 0.2 + 4.6 * 1.2) / 1.4)
    assert dielectric_er(cu, z, [], "B.Cu", None) == 4.5   # Space's and KiCad's default, not 4.3


def test_rail_design_current_keeps_its_margin_without_a_source_rating(tmp_path, monkeypatch):
    """The design current is the loads' sum with a 3x margin, capped by the source's rating; a
    source without a rating (fuse, ferrite, diode) dropped the margin."""
    from haslam.route import critical_rails as CR
    s = F.session(tmp_path)
    monkeypatch.setattr(CR, "source_rating", lambda *a, **k: None)
    plan = CR.rail_plan(s.ctx)
    assert plan
    for r in plan:
        total = sum(r["loads"].values())
        assert r["design"] == pytest.approx(max(3.0 * total, total + 0.1))


def test_board_physics_names_a_module_kind_without_a_routed_value(monkeypatch):
    from types import SimpleNamespace as NS
    from haslam.route import critical_recheck as CR
    from haslam.route import critical_modules as CM
    from haslam.board.kicad_file import load
    from pathlib import Path
    b = load(Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb")
    monkeypatch.setattr(CM, "modules_from_brief", lambda brief, kinds: [NS(id="g1", kind="rgroup", spec={})])
    out = CR.board_physics(b, brief={"nets": {}, "parts": {}}, fills=None, terms={}, rails=False)
    assert out["g1"]["error"] == "no routed value for kind 'rgroup'"


# ----------------------------------------------------------------------------- IPC floor (audit)
def _cell(s, I):
    from haslam.route.critical_modules import modules_from_brief, route_module
    m = next(x for x in modules_from_brief(s.brief, ("cell",)) if x.kind == "cell")
    m.spec["excite"] = dict(I=I)
    return route_module(s.ctx, m)


def test_cell_hops_never_go_below_their_ipc_width(tmp_path):
    """The hop ladder ended at the class minimum: at 3 A the cell's GND hop was committed at
    0.97 mm against an IPC-2221 width of 1.37 mm, with nothing reported
    (critical-net-routing.md: never below IPC-2221 for the cell current)."""
    from haslam.route.critical_physics import ipc2221_width
    s = F.session(tmp_path, kinds=("cell",), rails="none")
    m = _cell(s, 3.0)
    w_ipc = ipc2221_width(3.0, t_mm=0.035)
    routed = {k: rt for k, rt in m.hops.items() if rt is not None}
    assert routed
    for k, rt in routed.items():
        assert rt.width >= w_ipc - 1e-3, (k, rt.net, rt.width)
    for k, rt in m.hops.items():                # a hop that does not fit is left out and says why
        if rt is None:
            assert any(k.replace("hop", "hop ") in n for n in m.notes), m.notes


def test_cell_hop_capped_by_rail_max_is_noted_and_flagged(tmp_path):
    s = F.session(tmp_path, kinds=("cell",), rails="none")
    m = _cell(s, 6.0)                                      # IPC 3.56 mm on 35 um, over the 3 mm cap
    assert any(f["flag"] == "rail_max_cap" and f["cap_mm"] >= 3.0 for f in m.flags)
    assert any("rail_max_mm" in n for n in m.notes)
    assert all(rt.width >= 3.0 - 1e-3 for rt in m.hops.values() if rt is not None)


def test_critical_copper_follows_the_intents_dT_and_drop_share(tmp_path):
    """The router sized copper at 10 K and 2 % whatever the intent said; the evaluator
    (haslam.excite.dc) scores against the intent's dT_max_K and drop_share."""
    from haslam.route import critical
    from haslam.route.critical_physics import ipc2221_width
    from haslam.route.critical_rails import drop_share
    o = critical.intent_opts({"schema": "haslam.intent/1",
                              "facts": {"requirements": {"dT_max_K": 30, "drop_share": 0.01}}})
    assert o == {"dT_max_K": 30.0, "drop_share": 0.01}
    assert critical.intent_opts({"requirements": {"dT_max_K": 20}}) == {"dT_max_K": 20.0}
    assert critical.intent_opts(None) == {}
    s = F.session(tmp_path, kinds=("cell",), rails="none", **o)
    assert drop_share(s.ctx) == 0.01
    m = _cell(s, 3.0)
    w30 = ipc2221_width(3.0, dT=30.0, t_mm=0.035)
    assert m.spec["_floor"] and all(abs(f - max(w30, 0.2)) < 0.25 for f in m.spec["_floor"].values())
    assert max(m.spec["_floor"].values()) < ipc2221_width(3.0, t_mm=0.035)


def test_rail_branches_never_go_below_their_ipc_width(tmp_path, monkeypatch):
    """Rail branches stepped down to the class width when the IPC width did not fit; now the
    ladder stops at IPC-2221 and a branch that cannot fit there is left to the general router
    with a note. A board with no room anywhere: route_hop routes nothing and records what it was
    offered. width_drop off: it raises the class width to the rail's drop width, which carries
    these branches (left to the general router at that width), not the ladder under test."""
    from haslam.route import critical_rails as CR
    from haslam.route.critical_physics import ipc2221_width
    monkeypatch.setattr(CR, "load_current", lambda ctx, u, net, cells, draws=None: 2.0)
    offered = []
    monkeypatch.setattr(CR, "route_hop", lambda ctx, m, tag, net, s, t, widths, *a, **k: offered.append(widths))
    from haslam.route import constraints as CN
    monkeypatch.setitem(CN.DEFAULTS, "width_drop", 0)
    s = F.session(tmp_path, kinds=(), rails="all")
    s.route()
    br = [b for r in s.rails for b in (r.get("branches") or []) if "current_A" in b and "via" not in b]
    assert br and offered
    lo = min(ipc2221_width(b["current_A"], t_mm=0.035) for b in br)
    assert min(min(w) for w in offered) >= lo - 1e-3
    assert all("IPC-2221 width" in b["note"] for b in br)


def test_rail_ladder_floor_and_cap_flag():
    from types import SimpleNamespace

    from haslam.route.critical_modules import Module
    from haslam.route.critical_rails import _branch_widths
    ctx = SimpleNamespace(opts={"rail_max_mm": 3.0})
    m, b = Module(id="r", kind="rail", spec={}, parts=[]), {}
    ws, floor = _branch_widths(ctx, m, "br:x", b, 1.0, 0.30, 0.9, 0.0, 0.2)
    assert floor == 0.30 and min(ws) >= 0.30 and max(ws) >= 0.9 and "capped" not in b
    ws, floor = _branch_widths(ctx, m, "br:y", b, 10.0, 7.19, 1.0, 0.0, 0.2)
    assert ws == [3.0] and floor == 3.0 and b["capped"]["cap_mm"] == 3.0 and "rail_max_mm" in m.notes[-1]


# ----------------------------------------------------------------------------- heat of capped copper (decide)
def test_via_current_reproduces_slva959_and_counts_vias():
    """One via's current: IPC-2221's internal curve on the barrel pi (d + t) t at 20 um plating
    reproduces TI SLVA959 Table 3-1 (8-16 mil rows) within 13 %; the count is the larger of
    I / I_via and IPC-2152's equal cross-section (binding above ~10 A)."""
    from haslam.route.critical_physics import via_current, vias_needed
    for mil, ti in ((8, 0.55), (10, 0.81), (12, 0.84), (16, 1.1)):
        assert via_current(mil * 0.0254) == pytest.approx(ti, rel=0.13), mil
    assert via_current(0.3, 0.025) > via_current(0.3, 0.020)        # plating matters (high-current.md)
    assert vias_needed(1.0, 0.3) == 2 and vias_needed(4.0, 0.3) == 5   # 0.81 A each
    assert vias_needed(4.0, 0.3, per_via_a=1.0) == 4                    # opts via_A: TI's one per amp
    assert vias_needed(20.0, 0.3) > 20.0 / via_current(0.3)            # equal cross-section binds


def test_track_rise_by_ipc2221_and_ipc2152():
    from haslam.route.critical_physics import ipc2152_dT, ipc2221_dT, ipc2221_width
    assert ipc2221_dT(1.0, ipc2221_width(1.0)) == pytest.approx(10.0, rel=1e-6)
    assert ipc2221_dT(10.0, 3.0) == pytest.approx(42.3, abs=0.5)      # 3 mm of 1 oz at 10 A
    assert ipc2152_dT(10.0, 3.0) == pytest.approx(64.7, abs=0.5)      # Brooks-Adam, KiCad's calculator
    assert ipc2152_dT(10.0, 3.0, 0.070) < ipc2152_dT(10.0, 3.0)


def test_heat_hazard_severity():
    from haslam.route.critical_physics import heat_hazard, ipc2221_width
    assert heat_hazard("c", 1.0, 0.5, 0.035, 10.0, ["+5V"]) is None
    hz = heat_hazard("c", 10.0, 3.0, 0.035, 10.0, ["+12V"], nominal_a=10 / 3)
    assert hz["severity"] == "warn" and hz["evidence"]["dT_ipc2221_K"] > 40 and hz["objects"] == ["+12V"]
    assert heat_hazard("c", 15.0, 3.0, 0.035, 10.0, ["+12V"])["severity"] == "block"   # 106-145 K
    w = ipc2221_width(2.0)
    assert heat_hazard("c", 2.0, w / 1.15, 0.035, 10.0, ["X"])["severity"] == "info"  # within the 1.2x gate


def test_capped_cell_hop_reports_its_rise_as_a_hazard(tmp_path):
    """The rail_max_mm cap left 10 A on a 3 mm hop (IPC-2221 wants 7.2 mm) with only a flag; now
    a hazard carries the rise, and the report gathers it at the top level."""
    s = F.session(tmp_path, kinds=("cell",), rails="none")
    m = _cell(s, 10.0)
    hz = [h for h in m.hazards if h["code"] in ("copper_below_ipc_width", "rail_left_narrow")]
    assert hz and all(h["severity"] in ("warn", "block") for h in hz)
    assert all(h["evidence"]["dT_ipc2221_K"] > 10.0 and h["category"] == "thermal" for h in hz)
    s.modules = [m]
    assert s.report()["hazards"]


def test_rail_left_to_the_router_narrow_is_a_hazard(tmp_path, monkeypatch):
    """A rail branch with no room at its IPC width goes to the general router at the class width:
    a hazard with its rise there."""
    from haslam.route import critical_rails as CR
    monkeypatch.setattr(CR, "load_current", lambda ctx, u, net, cells, draws=None: 2.0)
    monkeypatch.setattr(CR, "route_hop", lambda *a, **k: None)
    s = F.session(tmp_path, kinds=(), rails="all")
    s.route()
    hz = [h for r in s.rails for h in r.get("hazards", []) if h["code"] == "rail_left_narrow"]
    assert hz and all(h["severity"] in ("warn", "block") for h in hz)
    assert {h["code"] for h in s.report()["hazards"]} >= {"rail_left_narrow"}


def test_rail_over_cap_arm_tries_the_ipc_width_first():
    """A/B arm rail_over_cap (decide C2): above the cap the ladder starts at the IPC width and the cap
    is only its floor; off (the default) the cap is the only width."""
    from types import SimpleNamespace

    from haslam.route.critical_modules import Module
    from haslam.route.critical_rails import _branch_widths
    m, b = Module(id="r", kind="rail", spec={}, parts=[]), {}
    ws, floor = _branch_widths(SimpleNamespace(opts={"rail_max_mm": 3.0}), m, "br:y", b, 10.0, 7.19, 1.0, 0.0, 0.2)
    assert ws == [3.0]
    ws, floor = _branch_widths(SimpleNamespace(opts={"rail_max_mm": 3.0, "rail_over_cap": True}), m, "br:y", b,
                               10.0, 7.19, 1.0, 0.0, 0.2)
    assert ws[0] == pytest.approx(7.19, abs=1e-3) and floor == 3.0 and min(ws) == 3.0


def test_via_hazard_severity():
    from haslam.route.critical_physics import via_hazard
    assert via_hazard(4.0, 5, 5, 0.3, 0.02, 10.0, ["+5V"]) is None
    hz = via_hazard(4.0, 2, 5, 0.3, 0.02, 10.0, ["+5V"], nominal_a=4 / 3)
    assert hz["severity"] == "warn" and hz["code"] == "vias_below_current" and hz["evidence"]["vias_needed"] == 5
    assert via_hazard(10.0, 1, 13, 0.3, 0.02, 10.0, ["+12V"])["severity"] == "block"   # 10 A in one 0.3 mm barrel
    assert via_hazard(1.0, 0, 2, 0.3, 0.02, 10.0, ["+3V3"])["severity"] == "warn"      # none: the router's one
def test_text_writers_refuse_pre_kicad10_boards(tmp_path):
    """KiCad 9 rejects named nets and KiCad 6/7 a `(locked yes)` on a track: the writers that
    emit them refuse older boards; removing items stays allowed; both lock spellings read."""
    k9 = tmp_path / "k9.kicad_pcb"
    k9.write_text('(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")\n'
                  '\t(net 0 "")\n\t(net 1 "A")\n'
                  '\t(segment\n\t\t(start 0 0)\n\t\t(end 1 0)\n\t\t(width 0.2)\n\t\t(layer "F.Cu")\n\t\t(net 1)\n'
                  '\t\t(uuid "11111111-1111-1111-1111-111111111111")\n\t)\n)\n')
    k6 = tmp_path / "k6.kicad_pcb"
    k6.write_text('(kicad_pcb (version 20211014) (generator pcbnew)\n  (net 0 "")\n  (net 1 "A")\n'
                  '  (segment locked (start 0 0) (end 1 0) (width 0.2) (layer "F.Cu") (net 1) '
                  '(tstamp 22222222-2222-2222-2222-222222222222))\n)\n')
    out = tmp_path / "o.kicad_pcb"
    with pytest.raises(W.KiCadVersionError, match="KiCad 9 or older"):
        W.append_items(k9, out, tracks=[("A", "F.Cu", 0.2, (0, 0), (1, 1), None)])
    with pytest.raises(W.KiCadVersionError):
        W.transplant(k9, k9, out)
    with pytest.raises(W.KiCadVersionError):
        W.edit(k6, out, unlock="all")
    assert not out.exists()
    W.edit(k9, out, remove=["11111111-1111-1111-1111-111111111111"])
    assert "1111" not in out.read_text()
    assert [i["locked"] for i in W.routing(k6)] == [True] and [i["locked"] for i in W.routing(k9)] == [False]


def test_copper_hotter_than_nearby_parts_is_a_warning_and_past_the_laminate_a_block():
    """Copper heat hazards: block past FR-4's 130 C, warn past 105 C (parts rated 85-105 C nearby), at a
    50 C ambient, judged at the expected current."""
    from haslam.route.critical_physics import heat_hazard, ipc2221_dT, ipc2152_dT
    # find widths that put 2 A of 35 um copper at ~80 K (130 C) and ~65 K (115 C) above ambient
    def width_for(rise):
        lo, hi = 0.01, 20.0
        for _ in range(80):
            mid = (lo + hi) / 2
            if max(ipc2221_dT(2.0, mid), ipc2152_dT(2.0, mid)) > rise:
                lo = mid
            else:
                hi = mid
        return hi
    hot = heat_hazard("copper_below_ipc_width", 2.0, width_for(90), 0.035, 10.0, ["N"], w_ipc=width_for(90) * 1.1)
    warm = heat_hazard("copper_below_ipc_width", 2.0, width_for(65), 0.035, 10.0, ["N"], w_ipc=width_for(65) * 1.1)
    cool = heat_hazard("copper_below_ipc_width", 2.0, width_for(30), 0.035, 10.0, ["N"], w_ipc=width_for(30) * 1.1)
    assert hot["severity"] == "block"
    assert warm["severity"] == "warn" and warm["evidence"]["T_parts_warn_C"] == 105.0
    assert "105" in warm["message"]
    assert cool["severity"] == "info"


def test_work_mode_charges_the_module_stage(tmp_path):
    """The critical grid router's searches are counted work: in work mode the module stage (optimize_modules)
    advances the clock by its searches and expansions, so its deadline binds there and its time comes out of the
    attempt's budget. Before they were charged it advanced only by deadline polls, i.e. it was free."""
    from haslam import budget
    from haslam.board.kicad_file import load
    from haslam.route.critical import Session
    from haslam.route.critical_joint import optimize_modules
    p = F.write_board(tmp_path)
    b = load(p)
    s = Session(p, info=F.synth_info(b), board=b, log=lambda *a: None)
    c = budget.set_mode("work")
    try:
        t = c.now()
        optimize_modules(b, s.brief, terms=None, locked=set(), session=s, time_s=600)
        rep = c.report()
        assert rep["units"]["crit_search"] >= 1 and rep["units"]["crit_expansion"] > 0
        assert rep["charged_by_kind"]["crit_search"] == pytest.approx(rep["units"]["crit_search"] * budget.RATES["crit_search"])
        assert c.now() - t >= rep["charged_by_kind"]["crit_search"] + rep["charged_by_kind"]["crit_expansion"] > 0
    finally:
        budget.set_mode("time")


def test_module_clock_keeps_the_whole_stage_in_its_time(tmp_path):
    """clock=True: a stage whose time is already spent routes no module, no rails and no joins (the old clock
    covered only the move passes, so routing ran past it); with time, decaps and crystals go first."""
    from haslam.board.kicad_file import load
    from haslam.budget import now as clock_now
    from haslam.route.critical import Session
    from haslam.route.critical_joint import MODULE_CLOCK_RANK, optimize_modules
    p = F.write_board(tmp_path)
    b = load(p)
    s = Session(p, info=F.synth_info(b), board=b, log=lambda *a: None)
    poses, copper, rep = optimize_modules(b, s.brief, terms=None, locked=set(), session=s, time_s=5,
                                          clock=True, t_start=clock_now() - 10)
    assert rep["modules"] == [] and not poses and not copper
    assert "joins" not in rep["clock"]["skipped"]       # the corner joins always run (connectivity)
    assert len([x for x in rep["clock"]["skipped"] if x not in ("rails", "joins", "tighten")]) >= 1
    s = Session(p, info=F.synth_info(b), board=b, log=lambda *a: None)
    poses, copper, rep = optimize_modules(b, s.brief, terms=None, locked=set(), session=s, time_s=600, clock=True)
    assert rep["clock"]["skipped"] == [] and copper
    ranks = [MODULE_CLOCK_RANK.get(m["kind"], 1) for m in rep["modules"]]
    assert ranks == sorted(ranks)


def test_rails_start_nothing_past_their_deadline(tmp_path):
    """route_rails(deadline=...) (the clocked module stage): a rail is not started past the deadline; none is
    the old behaviour."""
    from haslam.budget import now as clock_now
    from haslam.route.critical_rails import route_rails
    s = F.session(tmp_path, rails="none")
    s.route()
    late = route_rails(s.ctx, mode="all", deadline=clock_now() - 1.0)
    assert late and all(r.get("clock") == "skipped" and not r.get("items") for r in late)
    assert getattr(s.ctx, "rail_deadline", None) is None
    s2 = F.session(tmp_path / "b", rails="none")
    s2.route()
    on_time = route_rails(s2.ctx, mode="all", deadline=None)
    assert [r["net"] for r in on_time] == [r["net"] for r in late] and not any(r.get("clock") for r in on_time)
    assert any(r.get("design_A") for r in on_time)       # these were planned and sized, not skipped


def test_stage_removes_project_files_the_board_has_none_of(tmp_path):
    """A .kicad_dru left in the staging dir by an earlier board must not judge the next one."""
    a, b = tmp_path / "a" / "x.kicad_pcb", tmp_path / "b" / "y.kicad_pcb"
    for p in (a, b):
        p.parent.mkdir()
        p.write_text("(kicad_pcb)\n")
    a.with_suffix(".kicad_dru").write_text("(version 1)\n")
    d = tmp_path / "stage"
    W.stage(a, d)
    assert (d / "board.kicad_dru").exists()
    W.stage(b, d)
    assert not (d / "board.kicad_dru").exists() and (d / "board.kicad_pcb").exists()


# ----------------------------------------------------------------------------- no stated minimum width
def _no_min_session(tmp_path):
    """The synthetic board with min_track_width 0 (no stated minimum), as on the 9 corpus boards
    where the module stage laid zero-width copper (chassis-soft M, 2026-11)."""
    import json
    from haslam.board.kicad_file import load
    from haslam.route.critical import Session
    p = F.write_board(tmp_path)
    pro = json.loads((tmp_path / "board.kicad_pro").read_text())
    pro["board"]["design_settings"]["rules"]["min_track_width"] = 0.0
    (tmp_path / "board.kicad_pro").write_text(json.dumps(pro))
    b = load(p)
    info = F.synth_info(b)
    info["settings"]["min_track"] = 0.0
    return Session(p, info=info, board=b, log=lambda *a: None)


def test_no_stated_minimum_floors_widths_at_the_narrowest_class(tmp_path):
    """The board states no minimum width: haslam fills that silence with the narrowest class width (the bridge's
    own neck then); a stated minimum is kept as it is."""
    s = _no_min_session(tmp_path)
    sp = s.space
    assert sp.eff.track_width("VIN", "F.Cu").min in (0.0, None)          # the board states none
    floor = min(w for rc in sp.plan.classes.values() for w in rc.widths.values())
    assert floor > 0
    for net in ("VIN", "GND", "+3V3", "Net-(U2-XTAL1)"):
        assert sp.width_limits(net, "F.Cu")[0] == floor
        assert sp.clamp_width(net, "F.Cu", 0.0) == floor
    t = F.session(tmp_path / "stated")
    mn = t.space.eff.track_width("VIN", "F.Cu").min
    assert mn > 0 and t.space.width_limits("VIN", "F.Cu")[0] == mn


def test_module_stage_never_lays_zero_width_copper(tmp_path, monkeypatch):
    """Every width ladder ends at the minimum (route_chain: [opt, min]); with no stated minimum
    that was 0, and a zero-width track always fits. Here every hop is asked for width 0 only:
    whatever the stage lays is at least the floor."""
    from haslam.route import critical_modules as CM
    real = CM.route_hop

    def zero_only(ctx, m, tag, net, sources, targets, widths, *a, **kw):
        return real(ctx, m, tag, net, sources, targets, [0.0], *a, **kw)
    monkeypatch.setattr(CM, "route_hop", zero_only)
    s = _no_min_session(tmp_path)
    s.route()
    tracks = [it for it in s.space.routed if it.kind == "track"]
    assert tracks
    for it in tracks:
        assert it.width >= s.space.width_limits(it.net, next(iter(it.layers)))[0] - 1e-9 > 0, it.owner


def test_the_copper_heat_hazards_start_from_the_stated_ambient():
    """route.critical_physics' heat and via hazards started at a fixed 50 C whatever the facts stated: 2 A on a 0.25 mm
    1 oz track (65 K rise) was a warning at 50 C but blocks at a stated 85 C (150 C > the laminate's 130 C)."""
    from types import SimpleNamespace as NS

    from haslam.route import critical_modules as CM
    from haslam.route.critical import intent_opts
    from haslam.route.critical_physics import T_AMB_MAX_C, heat_hazard
    opts = intent_opts({"requirements": {"thermal": {"T_amb_C": [-40, 85]}}})
    assert opts["T_amb_C"] == 85.0
    assert CM.t_amb(NS(opts=opts)) == 85.0 and CM.t_amb(NS(opts={})) == T_AMB_MAX_C
    assert heat_hazard("x", 2.0, 0.25, 0.035, 10, ["N"], t_amb=85.0)["severity"] == "block"
    assert heat_hazard("x", 2.0, 0.25, 0.035, 10, ["N"])["severity"] == "warn"


def test_cell_copper_is_sized_for_the_stated_current_and_rail_efficiency():
    """_excite_current read I_belief (a power path's), while facts.apply writes a cell's stated interval to
    excite.interval.I: a cell stated [0.3, 1.0] A was sized for its 0.55 A typical. _intent_converter left out the
    rail's eta: a 3.3 -> 5 V boost at 0.5 A out, eta 0.6, takes 0.5 x 5 / (3.3 x 0.6) = 1.263 A, not 0.947 A."""
    from types import SimpleNamespace as NS

    from haslam.route import critical_modules as CM
    assert CM._excite_current({"excite": {"I": 0.5477, "interval": {"I": [0.3, 1.0]}}}) == 1.0
    assert CM._excite_current({"excite": {"I": 0.5, "I_belief": {"interval": [0.2, 0.7]}}}) == 0.7
    assert CM._excite_current({"excite": {"I": 0.5}}) == 0.5
    spec = {"id": "cell:boost:U1", "class": "boost", "vin": "3V3", "rail": "5V", "vout": "5V", "controller": "uU1"}
    facts = {"cells": {"cell:boost:U1": {"I_out_A": [0.15, 0.5]}}, "nets": {"5V": {"eta": [0.6, 0.7]}}}
    ctx = NS(opts={"intent": facts}, brief={"parts": {"uU1": {"ref": "U1"}}, "structures": [spec]},
             nets={"3V3": {"volts": 3.3}, "5V": {"volts": 5.0}}, volts=lambda n: None)
    cc = CM._intent_converter(ctx, NS(id="cell:boost:U1", spec=spec))
    assert cc.I[2] == pytest.approx(0.5 * 5.0 / (3.3 * 0.6))


@pytest.mark.parametrize("pos", [(117.0, 106.0, 90.0), (124.0, 113.0, 0.0), (117.0, 114.0, 90.0)])
def test_the_rechecked_cell_through_two_caps_is_never_above_its_best_single_loop(tmp_path, pos):
    """A Loop of open branch elements read a cell through several input caps far above every single loop
    (obd-solar-4l U301: singles 8.8-13.9 nH, combined 91.4). cell_value now measures closed loops only and
    combines them (place_terms.loop_network): the result lies above zero and at most the best single loop."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route import critical_recheck as R
    x, y, rot = pos
    c9 = ("C9", "10uF", "Capacitor_SMD:C_0805_2012Metric", x, y, rot,
          [("1", "VIN", -0.95, 0.0, 1.0, 1.45, "smd", 0.0, "", "passive"),
           ("2", "GND", 0.95, 0.0, 1.0, 1.45, "smd", 0.0, "", "passive")], (1.7, 1.0))
    p = F.write_board(tmp_path, extra=[c9])
    b = load(str(p))
    br = build(b)
    s = next(x_ for x_ in br["structures"] if x_.get("kind") == "commutation_cell")
    uid = {f.ref: f.uuid for f in b.footprints}
    s = dict(s, caps=[uid["C1"], uid["C9"]], caps_p={uid["C1"]: 0.9, uid["C9"]: 0.9})
    v, ex = R.cell_value(R.RoutedBoard(b, fills=None, brief=br), s)
    assert ex.get("variants") == 2 and len(ex.get("loops_nH") or []) == 2
    assert 0.0 < v <= min(ex["loops_nH"]) + 1e-9


def test_routed_allocation_of_a_decap_without_place_terms_uses_the_rail_volts():
    """A decap module the place terms carry no structure for gets the E5 prior from its rail's volts; the routed
    recheck's allocation context must answer rail_volts as the module stage's does (it raised AttributeError)."""
    from types import SimpleNamespace
    from haslam.route.critical_modules import allocation
    from haslam.route.critical_recheck import _AllocCtx
    ctx = _AllocCtx(SimpleNamespace(fp={}), {"nets": {"+5V": {"role": "rail", "volts": 5.0}}}, None)
    m = SimpleNamespace(kind="decap", id="decap:U1:+5V", spec={"id": "decap:U1:+5V", "rail": "+5V", "ic": "U1",
                                                                "power_pins": ["1"]})
    a = allocation(ctx, m)
    assert a.value > 0
