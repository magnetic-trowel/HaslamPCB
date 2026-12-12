# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""realise: corridor drawing of planned bands, on hand-made plans (no planner, no KiCad)."""
from __future__ import annotations

import math

import numpy as np
from shapely.geometry import LineString, Point, box

from haslam.elastic.fixtures import toy
from haslam.elastic.model import ALL, Band, Body, Design, Drawn, NetSpec, PadShape, Plan, ViaSite
from haslam.elastic.realise import _Stage, _visible, _visible_batch, check, realise, stats


def test_batched_visibility_preserves_graph_and_edge_order():
    region = box(0, 0, 12, 10).difference(box(4, 3, 8, 7))
    extra = np.random.default_rng(36).uniform(0, (12, 10), size=(300, 2))
    stage = _Stage(region, 1, extra)
    pairs = np.triu_indices(len(stage.P), 1)
    for prune in (False, True):
        got = _visible(stage, prune)
        expected = _visible_batch(stage, prune, *pairs)
        for a, b in zip(got, expected):
            np.testing.assert_array_equal(a, b)


# ---- helpers ------------------------------------------------------------------------------------------------

def part(name, x, y, pads, theta=0.0, side="F"):
    """pads: [(dx, dy, w, h, net, layers)] rectangles, or (dx, dy, r, None, net, layers) round through pads."""
    ps = []
    for k, (dx, dy, w, h, net, layers) in enumerate(pads):
        shape = Point(dx, dy).buffer(w, 8) if h is None else box(dx - w / 2, dy - h / 2, dx + w / 2, dy + h / 2)
        ps.append(PadShape(name, str(k + 1), net, shape, layers, drill=0.8 if ALL in layers else 0.0))
    outline = box(*ps[0].shape.bounds).union(box(*ps[-1].shape.bounds)).envelope.buffer(0.2)
    return Body(name, (name,), ps, outline, x=x, y=y, theta=theta, side=side, part_poses={name: (0, 0, 0, "F")})


def design(bodies, nets, W=20.0, H=10.0, layers=("F.Cu", "B.Cu")):
    specs = {}
    for n, w in nets.items():
        specs[n] = NetSpec(n, w, 0.2, 0.2)
    for bi, b in enumerate(bodies):
        for pi, p in enumerate(b.pads):
            if p.net in specs:
                specs[p.net].pins.append((bi, pi))
    return Design(bodies=bodies, nets=specs, outline=box(0, 0, W, H), layers=list(layers), edge_clearance=0.3,
                  min_clearance=0.2, min_width=0.15)


def band(d, net, a, b, legs, vias=()):
    """legs: [(layer, [(x, y), ...])]; endpoints default to the pad centres when a leg's list is empty."""
    path = []
    for k, (layer, pts) in enumerate(legs):
        pts = list(pts)
        if k == 0:
            pts = [d.pad_point(*a)] + pts
        if k == len(legs) - 1 and a != b:
            pts = pts + [d.pad_point(*b)]
        path.append((layer, pts))
    length = sum(LineString(p).length for _, p in path if len(p) > 1)
    return Band(net, a, b, d.nets[net].width, legs=[], vias=list(vias), path=path, length=length)


def plan(*bands):
    return Plan(portals=[], bands=list(bands))


def pad_poly(d, bi, pi):
    return d.bodies[bi].place(d.bodies[bi].pads[pi].shape)


def band_tracks(dr, i):
    return [t for t in dr.tracks if t.get("band") == i]


def track_len(ts):
    return sum(math.hypot(t["b"][0] - t["a"][0], t["b"][1] - t["a"][1]) for t in ts)


def ends_on_pads(d, dr, i, a, b):
    ts = band_tracks(dr, i)
    pts = [Point(t["a"]) for t in ts] + [Point(t["b"]) for t in ts]
    return any(pad_poly(d, *a).covers(p) for p in pts) and any(pad_poly(d, *b).covers(p) for p in pts)


SMD = ("F.Cu",)


def two_pads(net="A", y=5.0, x0=2.0, x1=18.0, extra=()):
    return [part("P1", x0, y, [(0, 0, 1.0, 1.0, net, SMD)]), part("P2", x1, y, [(0, 0, 1.0, 1.0, net, SMD)]),
            *extra]


# ---- tests --------------------------------------------------------------------------------------------------

def test_simple_band():
    d = design(two_pads(), {"A": 0.25})
    p = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])]))
    dr = realise(d, p)
    assert dr.failed == [] and dr.tracks
    assert check(d, dr) == []
    assert ends_on_pads(d, dr, 0, (0, 0), (1, 0))
    assert abs(track_len(dr.tracks) - 16.0) < 1e-6
    assert len(dr.tracks) == 1        # collinear pieces merged
    s = stats(dr, p)
    assert s["drawn"] == 1 and s["failed"] == 0 and abs(s["length"]["F.Cu"] - 16.0) < 1e-6
    assert abs(s["detour"] - 1.0) < 1e-6 and s["necked_length"] == 0


def test_goes_around_other_net_pad():
    blk = part("X", 10.0, 5.0, [(0, 0, 1.0, 1.0, "B", SMD)])
    d = design(two_pads(extra=[blk, part("Y", 10, 9, [(0, 0, 0.5, 0.5, "B", SMD)])]), {"A": 0.25, "B": 0.25})
    p = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])]))
    dr = realise(d, p)
    assert dr.failed == []
    assert check(d, dr) == []
    L = track_len(dr.tracks)
    assert 16.0 < L < 16.8
    # it stays inside the corridor (default 1.5 mm half width)
    path = LineString([(2, 5), (18, 5)])
    assert all(path.distance(Point(t["b"])) <= 1.5 + 1e-6 for t in dr.tracks)


def gap_design(gap):
    """Two walls (bodies 4 and 5) leave a horizontal gap of `gap` mm at y=5; nets A and B cross it."""
    top = part("T", 10.0, 5.0 - gap / 2 - 2.0, [(0, 0, 2.0, 4.0, "W", SMD)])
    bot = part("U", 10.0, 5.0 + gap / 2 + 2.0, [(0, 0, 2.0, 4.0, "W", SMD)])
    pads = [part("L1", 2.0, 4.0, [(0, 0, 0.6, 0.6, "A", SMD)]), part("R1", 18.0, 4.0, [(0, 0, 0.6, 0.6, "A", SMD)]),
            part("L2", 2.0, 6.0, [(0, 0, 0.6, 0.6, "B", SMD)]), part("R2", 18.0, 6.0, [(0, 0, 0.6, 0.6, "B", SMD)])]
    d = design(pads + [top, bot], {"A": 0.2, "B": 0.2, "W": 0.2}, H=14.0)
    bands = [band(d, "A", (0, 0), (1, 0), [("F.Cu", [(10.0, 5.0)])]),
             band(d, "B", (2, 0), (3, 0), [("F.Cu", [(10.0, 5.0)])])]
    return d, plan(*bands)


def test_gap_fits_both():
    d, p = gap_design(1.2)        # 2 x 0.2 width + 3 x 0.2 clearance = 1.0
    dr = realise(d, p)
    assert dr.failed == []
    assert check(d, dr) == []
    assert {t["net"] for t in dr.tracks} == {"A", "B"}


def test_gap_fits_one_pushes_its_walls():
    d, p = gap_design(0.7)
    dr = realise(d, p, fallback=False)
    assert len(dr.failed) == 1
    assert check(d, dr) == []
    f = dr.failed[0]
    assert band_tracks(dr, f) == []                       # no partial copper
    assert {t["net"] for t in dr.tracks} == {p.bands[1 - f].net}
    assert len(dr.pushes) == 1
    push = dr.pushes[0]
    assert {push.a, push.b} == {4, 5}
    assert 0.2 <= push.mm <= 0.45                         # needs 1.0, has 0.7
    assert push.source == "realise" and push.layer == "F.Cu"
    assert abs(push.pa[0] - 10.0) < 1.1 and abs(push.pb[0] - 10.0) < 1.1


def fine_ic(x, y, pitch=0.65, n=5, theta=0.0):
    """A row of fine-pitch pads on the left side of a body: pad k has net Q{k}, the middle one net P."""
    pads = []
    for k in range(n):
        net = "P" if k == n // 2 else f"Q{k}"
        pads.append((0.0, (k - (n - 1) / 2) * pitch, 1.0, 0.35, net, SMD))
    return part("U1", x, y, pads, theta=theta)


def test_wide_net_necks_into_fine_pad():
    ic = fine_ic(15.0, 5.0)
    src = part("S", 3.0, 5.0, [(0, 0, 2.0, 2.0, "P", SMD)])
    nets = {"P": 1.0}
    nets.update({f"Q{k}": 0.2 for k in range(5) if k != 2})
    d = design([src, ic], nets)
    d.nets["P"].neck = 0.25
    p = plan(band(d, "P", (0, 0), (1, 2), [("F.Cu", [])]))
    dr = realise(d, p)
    assert dr.failed == []
    assert check(d, dr) == []
    assert ends_on_pads(d, dr, 0, (0, 0), (1, 2))
    s = stats(dr, p)
    # the full width must stop where its edge clears the neighbours' corners: about 1.0 mm from the pad centre
    assert 0.9 < s["necked_length"] < 1.2
    assert {t["width"] for t in dr.tracks} == {1.0, 0.25}
    full = sum(track_len([t]) for t in dr.tracks if t["width"] == 1.0)
    assert full > 10.0


def test_two_layers_with_via():
    a = part("P1", 3.0, 5.0, [(0, 0, 1.0, 1.0, "A", SMD)])
    b = part("P2", 17.0, 5.0, [(0, 0, 1.0, 1.0, "A", SMD)], side="B")     # its pad lands on B.Cu
    other = part("O", 10.0, 3.5, [(0, 0, 1.0, 1.0, "C", ("F.Cu",))], side="B")   # near the via, on B only
    d = design([a, b, other], {"A": 0.25, "C": 0.25})
    v = ViaSite("A", 10.0, 4.4, 0.6, 0.3)      # too close to O's pad: must be nudged
    p = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [(10.0, 4.4)]), ("B.Cu", [(10.0, 4.4)])], vias=[v]))
    dr = realise(d, p)
    assert dr.failed == []
    assert len(dr.vias) == 1
    vv = dr.vias[0]
    assert math.hypot(vv.x - 10.0, vv.y - 4.4) <= 0.6 + 1e-6 and (vv.x, vv.y) != (10.0, 4.4)
    assert check(d, dr) == []                 # the via is checked on both layers
    assert {t["layer"] for t in dr.tracks} == {"F.Cu", "B.Cu"}
    pts = {(round(t["a"][0], 6), round(t["a"][1], 6)) for t in dr.tracks} | \
          {(round(t["b"][0], 6), round(t["b"][1], 6)) for t in dr.tracks}
    assert (round(vv.x, 6), round(vv.y, 6)) in pts
    assert stats(dr, p)["vias"] == 1


TH = (ALL,)


def test_passes_under_smd_part_on_other_layer():
    a = part("J1", 2.0, 5.0, [(0, 0, 0.8, None, "A", TH)])
    b = part("J2", 18.0, 5.0, [(0, 0, 0.8, None, "A", TH)])
    smd = part("U", 10.0, 5.0, [(-1, 0, 1.2, 3.0, "C", SMD), (1, 0, 1.2, 3.0, "D", SMD)])
    d = design([a, b, smd], {"A": 0.25, "C": 0.25, "D": 0.25})
    p = plan(band(d, "A", (0, 0), (1, 0), [("B.Cu", [])]))
    dr = realise(d, p)
    assert dr.failed == [] and check(d, dr) == []
    assert abs(track_len(dr.tracks) - 16.0) < 1e-6      # straight under the part
    # on the part's own layer the same band must go around
    p2 = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])]))
    dr2 = realise(d, p2, corridor=3.0)
    assert dr2.failed == [] and check(d, dr2) == [] and track_len(dr2.tracks) > 16.2


def test_through_pad_blocks_both_layers():
    a = part("J1", 2.0, 5.0, [(0, 0, 0.8, None, "A", TH)])
    b = part("J2", 18.0, 5.0, [(0, 0, 0.8, None, "A", TH)])
    th = part("H", 10.0, 5.0, [(0, 0, 0.8, None, "C", TH)])
    d = design([a, b, th], {"A": 0.25, "C": 0.25})
    for layer in ("F.Cu", "B.Cu"):
        dr = realise(d, plan(band(d, "A", (0, 0), (1, 0), [(layer, [])])))
        assert dr.failed == [] and check(d, dr) == []
        assert track_len(dr.tracks) > 16.1


def test_plane_stub():
    a = part("C1", 5.0, 5.0, [(0, 0, 0.8, 0.8, "GND", SMD)])
    d = design([a], {"GND": 0.3})
    v = ViaSite("GND", 6.5, 5.0, 0.6, 0.3)
    bd = Band("GND", (0, 0), (0, 0), 0.3, vias=[v], path=[("F.Cu", [(5.0, 5.0), (6.5, 5.0)])], length=1.5)
    dr = realise(d, plan(bd))
    assert dr.failed == [] and len(dr.vias) == 1 and len(dr.tracks) == 1
    assert check(d, dr) == []


def test_bad_input_fails_without_raising():
    d = design(two_pads(), {"A": 0.25})
    outside = Band("A", (0, 0), (1, 0), 0.25, path=[("F.Cu", [(2, 5), (10, 40), (18, 5)])], length=60)
    no_vias = Band("A", (0, 0), (1, 0), 0.25, path=[("F.Cu", [(2, 5), (10, 5)]), ("B.Cu", [(10, 5), (18, 5)])])
    bad_pad = Band("A", (0, 7), (1, 0), 0.25, path=[("F.Cu", [(2, 5), (18, 5)])])
    bad_layer = Band("A", (0, 0), (1, 0), 0.25, path=[("In9.Cu", [(2, 5), (18, 5)])])
    empty = Band("A", (0, 0), (1, 0), 0.25)
    dr = realise(d, plan(outside, no_vias, bad_pad, bad_layer, empty), fallback=False)
    assert dr.failed == [0, 1, 2, 3]
    assert {t["band"] for t in dr.tracks} == {4}      # no path given: the straight line on a shared layer
    assert check(d, dr) == []
    dr = realise(d, plan(outside, no_vias, bad_pad, bad_layer, empty))   # fallbacks may rescue 0, never 1-3
    assert {1, 2, 3} <= set(dr.failed) and check(d, dr) == []
    assert check(d, dr) == []


def test_path_off_the_board_fails_with_edge_push():
    d = design(two_pads(y=5.0), {"A": 0.25}, H=10.0)
    # a corridor that runs beyond the board edge only: nowhere to draw
    bd = Band("A", (0, 0), (1, 0), 0.25, path=[("F.Cu", [(2, 5), (2, 12), (18, 12), (18, 5)])], length=30)
    dr = realise(d, plan(bd), corridor=1.0, fallback=False)
    assert dr.failed == [0] and dr.tracks == []
    assert len(dr.pushes) == 1 and dr.pushes[0].mm >= 0.05


def test_overlapping_bodies_do_not_raise():
    d = design(two_pads(extra=[part("X", 2.3, 5.0, [(0, 0, 1.0, 1.0, "B", SMD)])]), {"A": 0.25, "B": 0.25})
    dr = realise(d, plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])])))
    assert check(d, dr) == [] or dr.failed == [0]


def test_rotated_bodies():
    ic = fine_ic(14.0, 5.0, pitch=1.0, theta=30.0)
    src = part("S", 3.0, 5.0, [(0.5, 0, 0.6, 1.2, "P", SMD), (-0.5, 0, 0.6, 1.2, "Z", SMD)], theta=30.0)
    nets = {"P": 0.25, "Z": 0.25}
    nets.update({f"Q{k}": 0.2 for k in range(5) if k != 2})
    d = design([src, ic], nets)
    p = plan(band(d, "P", (0, 0), (1, 2), [("F.Cu", [])]))
    dr = realise(d, p)
    assert dr.failed == [] and check(d, dr) == []
    assert ends_on_pads(d, dr, 0, (0, 0), (1, 2))


def spread_toy(seed=0, **kw):
    """toy() with bodies on a grid and every net chained into straight two-pin bands on F.Cu."""
    d = toy(seed=seed, **kw)
    movable = [b for b in d.bodies if not b.fixed]
    minx, miny, maxx, maxy = d.outline.bounds
    cols = max(1, int(math.ceil(math.sqrt(len(movable) * 1.6))))
    rows = int(math.ceil(len(movable) / cols))
    for k, b in enumerate(movable):
        b.x = 6.0 + (maxx - 8.0) * ((k % cols) + 0.5) / cols
        b.y = 1.0 + (maxy - 2.0) * ((k // cols) + 0.5) / rows
    bands = []
    for n in sorted(d.nets):
        ns = d.nets[n]
        if ns.plane:
            continue
        for a, b in zip(ns.pins[:-1], ns.pins[1:]):
            bands.append(band(d, n, a, b, [("F.Cu", [])]))
    return d, plan(*bands)


def test_toy_is_legal_and_deterministic():
    d, p = spread_toy(seed=1)
    dr1 = realise(d, p)
    dr2 = realise(d, p)
    assert dr1.tracks == dr2.tracks and dr1.failed == dr2.failed
    assert [(v.x, v.y) for v in dr1.vias] == [(v.x, v.y) for v in dr2.vias]
    assert check(d, dr1) == []
    s = stats(dr1, p)
    assert s["drawn"] + s["failed"] == len(p.bands) and s["drawn"] > 0
    assert len([q for q in dr1.pushes if not getattr(q, "borrowed", False)]) <= s["failed"]
    for i in dr1.failed:
        assert band_tracks(dr1, i) == []


def test_order_override():
    d, p = gap_design(0.7)
    first = realise(d, p, order=[1, 0], fallback=False)
    assert first.failed == [0]
    second = realise(d, p, order=[0, 1], fallback=False)
    assert second.failed == [1]


def test_check_finds_violations():
    d = design(two_pads(extra=[part("X", 10.0, 5.5, [(0, 0, 1.0, 0.5, "B", SMD)])]), {"A": 0.25, "B": 0.25})
    dr = Drawn(tracks=[{"net": "A", "layer": "F.Cu", "a": [2.0, 5.0], "b": [18.0, 5.0], "width": 0.25},
                       {"net": "A", "layer": "F.Cu", "a": [10.0, 0.1], "b": [10.0, 2.0], "width": 0.25}],
               vias=[ViaSite("B", 5.0, 5.2, 0.6, 0.3)])
    kinds = {k[0] for k in check(d, dr)}
    assert kinds == {"clearance", "edge", "dangling"}


def test_same_net_bands_may_cross():
    pads = [part("P1", 2.0, 5.0, [(0, 0, 0.8, 0.8, "A", SMD)]), part("P2", 18.0, 5.0, [(0, 0, 0.8, 0.8, "A", SMD)]),
            part("P3", 10.0, 1.5, [(0, 0, 0.8, 0.8, "A", SMD)]), part("P4", 10.0, 8.5, [(0, 0, 0.8, 0.8, "A", SMD)])]
    d = design(pads, {"A": 0.3})
    p = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])]), band(d, "A", (2, 0), (3, 0), [("F.Cu", [])]))
    dr = realise(d, p)
    assert dr.failed == [] and check(d, dr) == []
    assert abs(track_len(dr.tracks) - 23.0) < 1e-6


def test_track_keepout_is_avoided():
    d = design(two_pads(), {"A": 0.25})
    d.keepouts = [(box(9.0, 3.0, 11.0, 6.0), ("F.Cu",), {"tracks"})]
    dr = realise(d, plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])])))
    assert dr.failed == [] and check(d, dr) == []
    assert track_len(dr.tracks) > 16.0
    # check() sees a straight track through it
    bad = Drawn(tracks=[{"net": "A", "layer": "F.Cu", "a": [2.0, 5.0], "b": [18.0, 5.0], "width": 0.25}])
    assert [k[0] for k in check(d, bad)] == ["keepout"]


def test_default_order_puts_wide_bands_first():
    d, p = gap_design(0.7)
    d.nets["B"].width = 0.25
    p.bands[1].width = 0.25
    dr = realise(d, p, fallback=False)
    assert dr.failed == [0]       # B is wider, drawn first; A no longer fits


def test_unplaceable_via_fails_its_band():
    a = part("P1", 3.0, 5.0, [(0, 0, 1.0, 1.0, "A", SMD)])
    b = part("P2", 17.0, 5.0, [(0, 0, 1.0, 1.0, "A", SMD)], side="B")
    wall = part("W", 10.0, 5.0, [(0, 0, 4.0, 4.0, "C", TH)])       # through copper: no via anywhere near
    d = design([a, b, wall], {"A": 0.25, "C": 0.25})
    v = ViaSite("A", 10.0, 5.0, 0.6, 0.3)
    p = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [(10.0, 5.0)]), ("B.Cu", [(10.0, 5.0)])], vias=[v]))
    dr = realise(d, p, fallback=False)
    assert dr.failed == [0] and dr.tracks == [] and dr.vias == []
    assert len(dr.pushes) == 1 and dr.pushes[0].mm >= 0.05
    assert (dr.pushes[0].a, dr.pushes[0].b) != (-1, -1)          # it names the wall that leaves no via room
    dr = realise(d, p)                     # a hop finds a via spot off the wall
    assert dr.failed == [] and check(d, dr) == [] and dr.stages[0] == "hopped"


def test_gap_fits_one_fallback_goes_around():
    d, p = gap_design(0.7)
    dr = realise(d, p)
    assert dr.failed == [] and check(d, dr) == []
    assert sorted(dr.stages.values()) in (["corridor", "widened"], ["corridor", "hopped"])
    s = stats(dr, p)
    assert s["stages"]["corridor"] == 1 and s["stages"]["failed"] == 0


def test_crossing_band_hops_over_drawn_copper():
    """Two nets whose straight bands cross on F.Cu; walls left and right of the crossing make going around
    impossible, so the second band must hop to B.Cu with two new vias."""
    pads = [part("L", 2.0, 5.0, [(0, 0, 0.8, 0.8, "A", SMD)]), part("R", 18.0, 5.0, [(0, 0, 0.8, 0.8, "A", SMD)]),
            part("T", 10.0, 0.9, [(0, 0, 0.8, 0.8, "B", SMD)]), part("U", 10.0, 9.1, [(0, 0, 0.8, 0.8, "B", SMD)])]
    d = design(pads, {"A": 0.4, "B": 0.25})
    p = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])]), band(d, "B", (2, 0), (3, 0), [("F.Cu", [])]))
    dr = realise(d, p)
    assert dr.failed == [] and check(d, dr) == []
    # one of the two crosses over by a hop (two new vias); with the other's lane kept, nothing is borrowed
    hop = [i for i, st in dr.stages.items() if st == "hopped"]
    assert len(hop) == 1 and dr.borrowed == []
    assert len(dr.vias) == 2 and dr.via_bands == hop * 2 and dr.via_origin == ["hop", "hop"]
    assert {t["layer"] for t in band_tracks(dr, hop[0])} == {"F.Cu", "B.Cu"}
    assert stats(dr, p)["added_vias"] == 2
    # without fallbacks the second band fails and leaves nothing
    dr2 = realise(d, p, fallback=False)
    assert dr2.failed == [1] and band_tracks(dr2, 1) == [] and dr2.vias == []


def test_pair_clearance_rules_are_honoured():
    """io.load attaches KiCad's rule resolution as design.pair_clearance(a, b); drawing and check use it."""
    blk = part("X", 10.0, 5.0, [(0, 0, 1.0, 1.0, "B", SMD)])
    d = design(two_pads(extra=[blk]), {"A": 0.25, "B": 0.25})
    d.pair_clearance = lambda a, b: 0.8 if {a, b} == {"A", "B"} else 0.2
    dr = realise(d, plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])])))
    assert dr.failed == [] and check(d, dr) == []
    pad = pad_poly(d, 2, 0)
    gap = min(LineString([t["a"], t["b"]]).distance(pad) - t["width"] / 2 for t in dr.tracks)
    assert gap >= 0.8 - 1e-6
    # the same copper fails a check under the stricter rule only
    d.pair_clearance = lambda a, b: 1.5
    assert {k[0] for k in check(d, dr)} == {"clearance"}


def test_hole_clearance_is_kept():
    """A through pad with a thin ring: the hole clearance (0.5 mm to the drill) reaches further than the copper
    clearance does, so the track must keep away from the hole."""
    th = part("H", 10.0, 5.0, [(0, 0, 0.45, None, "C", TH)])
    th.pads[0].drill = 0.8
    d = design(two_pads(extra=[th]), {"A": 0.25, "C": 0.25})
    d.hole_rules = {"hole_clearance_pth": 0.5, "hole_clearance_npth": 0.5, "hole_clearance_via": 0.5}
    dr = realise(d, plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])])))
    assert dr.failed == [] and check(d, dr) == []
    gap = min(LineString([t["a"], t["b"]]).distance(Point(10, 5)) - 0.4 - t["width"] / 2 for t in dr.tracks)
    assert gap >= 0.5
    bad = Drawn(tracks=[{"net": "A", "layer": "F.Cu", "a": [2.0, 5.0], "b": [9.0, 5.0], "width": 0.25},
                        {"net": "A", "layer": "F.Cu", "a": [9.0, 5.0], "b": [9.0, 3.0], "width": 0.25}])
    assert "hole_clearance" in {k[0] for k in check(d, bad)}


def test_thermal_spokes_stay_free():
    """A GND pad served by a pour: other nets pass it above, at its right and below; at most two sides may be
    taken, so the last band drawn must keep clear of the bottom spoke."""
    gnd = part("G", 10.0, 5.0, [(0, 0, 1.0, 1.0, "GND", SMD)])
    ends = []
    for n, (x0, y0, x1, y1) in {"S0": (3.0, 3.8, 17.0, 3.8), "S1": (3.0, 6.2, 17.0, 6.2),
                                "S2": (11.2, 4.5, 11.2, 5.5)}.items():
        ends += [part(f"{n}a", x0, y0, [(0, 0, 0.5, 0.5, n, SMD)]), part(f"{n}b", x1, y1, [(0, 0, 0.5, 0.5, n, SMD)])]
    d = design([gnd] + ends, {"GND": 0.3, "S0": 0.25, "S1": 0.25, "S2": 0.25})
    d.pours = [("GND", "F.Cu", box(0, 0, 20, 10))]
    d.pour_rules = {("GND", "F.Cu"): {"clearance": 0.2}}
    p = plan(*[band(d, n, (1 + 2 * k, 0), (2 + 2 * k, 0), [("F.Cu", [])]) for k, n in enumerate(["S0", "S1", "S2"])])
    dr = realise(d, p)
    assert dr.failed == [] and check(d, dr) == []
    # the band drawn last bends away from the pad
    last = max(("S0", "S1"), key=lambda n: track_len([t for t in dr.tracks if t["net"] == n]))
    assert track_len([t for t in dr.tracks if t["net"] == last]) > 14.0 + 1e-6
    # without the free spokes kept, the same plan leaves the pad starved
    straight = Drawn(tracks=[{"net": n, "layer": "F.Cu", "a": [x0, y0], "b": [x1, y1], "width": 0.25}
                             for n, (x0, y0, x1, y1) in {"S0": (3.0, 3.8, 17.0, 3.8), "S1": (3.0, 6.2, 17.0, 6.2),
                                                         "S2": (11.2, 4.5, 11.2, 5.5)}.items()])
    assert "starved" in {k[0] for k in check(d, straight)}


def test_fallback_leaves_the_gap_to_the_band_that_needs_it():
    """One layer. A gap at y=8 fits one band, both are planned through it; a far channel at the bottom only band A
    can reach. Whichever comes first, the gap goes to B and A goes round by the channel: a fallback leaves an
    undrawn band's lane alone while it has another way (no rip-up needed), and takes it only as the last resort."""
    top = part("T", 10.0, 3.825, [(0, 0, 2.0, 7.65, "W", SMD)])
    mid = part("M", 10.0, 12.925, [(0, 0, 2.0, 9.15, "W", SMD)])
    pads = [part("A1", 2.0, 12.0, [(0, 0, 0.6, 0.6, "A", SMD)]), part("A2", 18.0, 12.0, [(0, 0, 0.6, 0.6, "A", SMD)]),
            part("B1", 2.0, 4.0, [(0, 0, 0.6, 0.6, "B", SMD)]), part("B2", 18.0, 4.0, [(0, 0, 0.6, 0.6, "B", SMD)])]
    d = design(pads + [top, mid], {"A": 0.2, "B": 0.2, "W": 0.2}, H=20.0, layers=("F.Cu",))
    p = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [(10.0, 8.0)])]), band(d, "B", (2, 0), (3, 0), [("F.Cu", [(10.0, 8.0)])]))
    for order in ([0, 1], [1, 0]):
        dr = realise(d, p, order=order)
        assert dr.failed == [] and check(d, dr) == []
        assert dr.ripped == 0 and dr.stages[0] in ("widened", "hopped")
        assert max(max(t["a"][1], t["b"][1]) for t in band_tracks(dr, 0)) > 17.0     # A went round by the channel
        assert max(max(t["a"][1], t["b"][1]) for t in band_tracks(dr, 1)) < 9.0      # B through the gap
    assert stats(dr, p)["borrowed"] >= 0


def test_pour_island_is_stitched():
    """GND poured on both layers. Net S runs a U around a GND pad on F.Cu and a pad of net X closes the fourth
    side: the pad's F fill is an island. The stitch adds a GND via from that island down to the B fill."""
    g = part("G", 10.0, 5.0, [(0, 0, 1.0, 1.0, "GND", SMD)])
    th = part("J", 3.0, 8.0, [(0, 0, 0.8, None, "GND", TH)])                 # joins the main fills of both layers
    s1 = part("S1", 8.0, 7.2, [(0, 0, 0.6, 0.6, "S", SMD)])
    s2 = part("S2", 8.0, 2.8, [(0, 0, 0.6, 0.6, "S", SMD)])
    x = part("X", 8.0, 5.0, [(0, 0, 2.0, 3.0, "X", SMD)])        # too close to G for a track to pass between
    d = design([g, th, s1, s2, x], {"GND": 0.25, "S": 0.25, "X": 0.25})
    d.pours = [("GND", "F.Cu", box(0, 0, 20, 10)), ("GND", "B.Cu", box(0, 0, 20, 10))]
    d.pour_rules = {("GND", ly): {"clearance": 0.2, "min_thickness": 0.25, "connect": "thermal"}
                    for ly in ("F.Cu", "B.Cu")}
    bd = band(d, "S", (2, 0), (3, 0), [("F.Cu", [(12.0, 7.2), (12.0, 2.8)])])
    dr = realise(d, plan(bd), corridor=0.5)       # a narrow corridor keeps S on its U
    assert dr.failed == []
    assert dr.stitch["islands_before"] >= 1 and dr.stitch["islands_after"] == 0
    assert "stitch" in dr.via_origin
    assert check(d, dr) == [] or {k[0] for k in check(d, dr)} <= {"starved"}
    from haslam.elastic.realise import pour_report
    assert pour_report(d, dr)["GND"]["island_pads"] == []


# ---- the plan's sketch as room: order independence, lanes, vias, named pushes --------------------------------

def _copper(dr):
    return sorted((t["net"], t["layer"], tuple(round(v, 6) for v in t["a"] + t["b"]), t["width"])
                  for t in dr.tracks)


def test_two_bands_through_one_gap_same_copper_in_either_order():
    """Two bands planned side by side through one gap (and round one corner of its wall) are drawn the same,
    whichever is drawn first: each stays in its own room of the sketch, so neither takes the other's."""
    d, _p = gap_design(1.2)
    a = band(d, "A", (0, 0), (1, 0), [("F.Cu", [(10.0, 4.8)])])
    b = band(d, "B", (2, 0), (3, 0), [("F.Cu", [(10.0, 5.2)])])
    p = plan(a, b)
    d1 = realise(d, p, order=[0, 1])
    d2 = realise(d, p, order=[1, 0])
    assert d1.failed == [] and d2.failed == [] and check(d, d1) == [] and check(d, d2) == []
    assert _copper(d1) == _copper(d2)
    assert d1.stages == {0: "corridor", 1: "corridor"}


def test_corner_wrap_same_copper_in_either_order():
    """Two nets round one corner of a wall, planned in lanes (inner, outer): whichever comes first, both are drawn
    in their own corridors, the inner hugs the corner and the outer stays outside it at its planned distance (the
    taut lines may differ by a little where the two drafts meet, which redraws the later one)."""
    wall = part("W", 10.0, 3.0, [(0, 0, 4.0, 6.0, "W", SMD)])      # wall from y=0 to y=6, x 8..12
    pads = [part("A1", 6.0, 4.0, [(0, 0, 0.6, 0.6, "A", SMD)]), part("A2", 14.0, 4.0, [(0, 0, 0.6, 0.6, "A", SMD)]),
            part("B1", 4.0, 4.0, [(0, 0, 0.6, 0.6, "B", SMD)]), part("B2", 16.0, 4.0, [(0, 0, 0.6, 0.6, "B", SMD)])]
    d = design(pads + [wall], {"A": 0.2, "B": 0.2, "W": 0.2}, H=12.0)
    # inner A just below the wall (clearance 0.2 + half width 0.1), outer B one lane (0.4) and some slack further out
    a = band(d, "A", (0, 0), (1, 0), [("F.Cu", [(8.0 - 0.3, 6.3), (12.0 + 0.3, 6.3)])])
    b = band(d, "B", (2, 0), (3, 0), [("F.Cu", [(8.0 - 0.65, 6.75), (12.0 + 0.65, 6.75)])])
    p = plan(a, b)
    d1, d2 = realise(d, p, order=[0, 1]), realise(d, p, order=[1, 0])
    assert d1.failed == [] and d2.failed == [] and check(d, d1) == [] and check(d, d2) == []
    for dr in (d1, d2):
        assert dr.stages == {0: "corridor", 1: "corridor"}
        lowest_a = max(max(t["a"][1], t["b"][1]) for t in band_tracks(dr, 0))
        assert lowest_a < 6.0 + 0.3 + 0.05                   # the inner band hugs the wall
        lowest_b = max(max(t["a"][1], t["b"][1]) for t in band_tracks(dr, 1))
        assert 6.7 - 1e-6 < lowest_b < 6.8                   # the outer one at its lane


def test_fallback_never_enters_an_undrawn_bands_lane():
    """A and B run side by side; a tall stray pad of net X stands on each one's path (a plan that is wrong there),
    so both miss their corridors and fall back, A first. A's short way round X1 would cross B's planned copper; while
    B is still to be drawn, A takes the long way over the top instead, and B then goes round X2 below: nothing is
    borrowed."""
    d, _p = gap_design(1.2)
    xs = [part("X1", 6.0, 3.0, [(0, 0, 0.5, 3.7, "X", SMD)]), part("X2", 14.0, 7.0, [(0, 0, 0.5, 3.7, "X", SMD)])]
    d = design(list(d.bodies) + xs, {"A": 0.2, "B": 0.2, "W": 0.2, "X": 0.2}, H=14.0)
    a = band(d, "A", (0, 0), (1, 0), [("F.Cu", [(4.0, 4.8), (16.0, 4.8)])])
    b = band(d, "B", (2, 0), (3, 0), [("F.Cu", [(4.0, 5.2), (16.0, 5.2)])])
    p = plan(a, b)
    dr = realise(d, p, order=[0, 1])
    assert dr.failed == [] and check(d, dr) == []
    assert dr.stages[0] != "corridor" and dr.stages[1] != "corridor"
    assert dr.borrowed == []
    near_x1 = [t for t in band_tracks(dr, 0) if min(t["a"][0], t["b"][0]) < 6.3 and max(t["a"][0], t["b"][0]) > 5.7]
    assert near_x1 and all(max(t["a"][1], t["b"][1]) < 1.2 for t in near_x1)       # A went over X1, not under


def test_failed_band_leaves_no_vias_and_pushes_name_the_blocker():
    """One layer, two nets planned across each other between two walls: no way round, no via (one layer). The
    first drawn takes the crossing (borrowing the other's lane, recorded); the second fails, leaves no copper and
    no via, and its push names the band in its way and the two walls of the gap."""
    pads = [part("L", 0.9, 5.0, [(0, 0, 0.8, 0.8, "A", SMD)]), part("R", 19.1, 5.0, [(0, 0, 0.8, 0.8, "A", SMD)]),
            part("T", 10.0, 0.9, [(0, 0, 0.8, 0.8, "B", SMD)]), part("U", 10.0, 9.1, [(0, 0, 0.8, 0.8, "B", SMD)])]
    d = design(pads, {"A": 0.4, "B": 0.25}, layers=("F.Cu",))
    p = plan(band(d, "A", (0, 0), (1, 0), [("F.Cu", [])]), band(d, "B", (2, 0), (3, 0), [("F.Cu", [])]))
    dr = realise(d, p, order=[0, 1])
    assert dr.failed == [1] and band_tracks(dr, 1) == [] and dr.vias == [] and check(d, dr) == []
    assert [e["lane_of"] for e in dr.borrowed] == [1]
    q = [q for q in dr.pushes if getattr(q, "band", None) == 1]
    assert len(q) == 1 and q[0].blockers == [0] and q[0].blocker_nets == ["A"]
    assert q[0].source == "realise" and q[0].layer == "F.Cu" and q[0].mm > 0.05
    assert (q[0].a, q[0].b, q[0].pa) != (-1, -1, q[0].pb)       # not the blind default choke


def test_failed_band_via_is_taken_back():
    """A band whose via fits but whose leg does not leaves no via: a band of another net planned past that via
    site draws in its own room."""
    a = part("P1", 3.0, 5.0, [(0, 0, 1.0, 1.0, "A", SMD)])
    box_ = [part(f"K{k}", 17.0 + dx, 5.0 + dy, [(0, 0, w, h, "K", TH)])
            for k, (dx, dy, w, h) in enumerate([(0, -1.0, 2.2, 0.4), (0, 1.0, 2.2, 0.4), (-1.0, 0, 0.4, 2.2),
                                               (1.0, 0, 0.4, 2.2)])]
    b = part("P2", 17.0, 5.0, [(0, 0, 0.6, 0.6, "A", ("B.Cu",))])      # boxed in by through copper: no way in
    s1, s2 = part("S1", 10.5, 1.0, [(0, 0, 0.6, 0.6, "S", SMD)]), part("S2", 10.5, 9.0, [(0, 0, 0.6, 0.6, "S", SMD)])
    d = design([a, b, s1, s2] + box_, {"A": 0.25, "S": 0.25, "K": 0.25})
    v = ViaSite("A", 10.0, 5.0, 0.6, 0.3)
    fa = band(d, "A", (0, 0), (1, 0), [("F.Cu", [(10.0, 5.0)]), ("B.Cu", [(10.0, 5.0)])], vias=[v])
    sb = band(d, "S", (2, 0), (3, 0), [("F.Cu", [])])
    dr = realise(d, plan(fa, sb), order=[0, 1])
    assert dr.failed == [0] and dr.vias == [] and band_tracks(dr, 0) == []
    assert 1 not in dr.failed and check(d, dr) == []


def test_neck_keeps_the_current_width():
    """A rail with a known current necks into a fine pad no narrower than its current needs."""
    from haslam.physics.width import trace_width
    ic = fine_ic(15.0, 5.0)
    src = part("S", 3.0, 5.0, [(0, 0, 2.0, 2.0, "P", SMD)])
    d = design([src, ic], {"P": 0.6, "Q0": 0.2, "Q1": 0.2, "Q3": 0.2, "Q4": 0.2})
    d.nets["P"].neck = 0.15
    d.nets["P"].current = 0.25
    need = trace_width(0.25, 0.035, 10.)
    p = plan(band(d, "P", (0, 0), (1, 2), [("F.Cu", [])]))
    dr = realise(d, p)
    assert dr.failed == [] and check(d, dr) == []
    assert min(t["width"] for t in dr.tracks) >= min(0.6, max(0.15, need)) - 1e-9


def test_exposed_pad_via_inside_unless_refused_or_priced():
    from haslam.elastic.io import _slot_place
    b = part("U", 5., 5., [(0, 0, 4., 4., "V", ("F.Cu",))])
    d = design([b], {"V": .3})
    ns = d.nets["V"]
    for policy in [{"via_in_pad": False}, {"via_in_pad": True, "price_per_via_in_pad": 1.}]:
        d.power_policy = policy
        centre, size, _, strap = _slot_place(d, b, 0, ns, [])
        assert b.pads[0].shape.distance(Point(centre)) > size/2 and strap > 0
    for policy in [None, {"via_in_pad": True}]:    # an exposed pad's thermal via is the default
        d.power_policy = policy
        assert _slot_place(d, b, 0, ns, [])[3] == 0
