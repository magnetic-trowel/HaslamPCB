#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One row per connection of every recorded start of one board: what the placement shows, and whether it ended open.

Needs a run with every start recorded (experiment `starts-16`, haslam.joint.starts.unrecord on branch exp/starts-16).
Connection: a minimum-spanning-tree link over a net's pads at the placement (nets without a zone), or a pad of a net
with a zone. Open: the link's pads lie in different pieces of the net's copper on the finished board (`end`), and on
the board right after routing (`routed`); for a zone net, the stored diagnosis names the pad.

usage: open_links_extract.py BOARD OUTDIR [--log RUN/adapter.log.gz] [--pro board.kicad_pro]
"""
import argparse
import glob
import gzip
import io
import json
import lzma
import math
import os
import tarfile
import tempfile
import time
from pathlib import Path

import numpy as np
import shapely
from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.board.geom import arc_points
from haslam.place.legalize import _copper_sides, pad_shape
from shapely import STRtree
from shapely.geometry import LineString, Point

COLS = ("start zone net a b len deg tree pitch dens pins side cross cross_same rudy_max rudy_mean chan cover vias edge width "
        "cut1 cut2 cut4 exits trapped npair ninv xpair end routed ax ay bx by").split()
N = 64                                        # samples on a circle round a pad
NEAR = 2.0                                    # mm: neighbourhood of a pad for density


def unrecord(lines):
    got = {}
    for ln in lines:
        if ln.startswith("[start-record "):
            k, _, h = ln[14:].partition("] ")
            got.setdefault(int(k), []).append(h.strip())
    return {k: bytes.fromhex("".join(v)) for k, v in got.items()}


def geoms(B):
    """(footprint, pad, copper polygon, sides {0 front, 1 back}) of every pad on the board."""
    out = []
    for f in B.footprints:
        if f.on_board:
            for p in f.pads:
                sd = set(_copper_sides(p, f.side))
                if sd:
                    out.append((f, p, transform.place_geom(pad_shape(p), f.x, f.y, f.rot, f.side), sd))
    return out


def pieces(B, G):
    """pad uuid -> piece of its net's copper, zones left out; and the number of pieces per net that hold a pad."""
    cu = B.stackup.copper
    nodes = {}
    for f, p, g, _ in G:
        if p.net:
            ls = [x for x in p.layers if x.endswith(".Cu")]
            if p.kind == "thru_hole":
                ls = list(cu)
            if p.layer_shapes:                # a padstack: each layer its own copper
                for l in ls:
                    nodes.setdefault(p.net, []).append((("p", p.uuid), [l], transform.place_geom(pad_shape(p, l), f.x, f.y, f.rot, f.side)))
            else:
                nodes.setdefault(p.net, []).append((("p", p.uuid), ls, g))
    for t in B.tracks:
        pts = arc_points(t.start, t.mid, t.end) if t.mid else [t.start, t.end]
        g = LineString(pts).buffer(t.width / 2) if math.dist(pts[0], pts[-1]) > 1e-9 or t.mid else Point(pts[0]).buffer(t.width / 2)
        nodes.setdefault(t.net, []).append((("t", t.uuid), [t.layer], g))
    for v in B.vias:
        nodes.setdefault(v.net, []).append((("v", v.uuid), list(v.layers) or list(cu), Point(v.x, v.y).buffer(v.size / 2)))
    for net, d in (B.copper or {}).items():
        for l, ps in d.items():
            for i, g in enumerate(ps):
                nodes.setdefault(net, []).append((("c", (l, i)), [l], g))
    lab, n = {}, {}
    for net, it in nodes.items():
        par = list(range(len(it)))

        def root(i):
            while par[i] != i:
                par[i] = par[par[i]]
                i = par[i]
            return i
        for l in cu:
            ix = [i for i, x in enumerate(it) if l in x[1]]
            if len(ix) < 2:
                continue
            gs = [it[i][2] for i in ix]
            q = STRtree(gs).query(gs, predicate="dwithin", distance=1e-3)
            for i, j in zip(*q):
                if i < j:
                    par[root(ix[i])] = root(ix[j])
        first = {}
        for i, x in enumerate(it):            # one item on several layers is one conductor
            par[root(i)] = root(first.setdefault(x[0], i))
        ps = {x[0][1]: root(i) for i, x in enumerate(it) if x[0][0] == "p"}
        lab.update(ps)
        n[net] = len(set(ps.values()))
    return lab, n


def mst(P):
    n = len(P)
    D = np.hypot(*(P[:, None] - P[None]).transpose(2, 0, 1))
    d, par, left, out = D[0].copy(), np.zeros(n, int), np.ones(n, bool), []
    left[0] = False
    for _ in range(n - 1):
        j = int(np.argmin(np.where(left, d, np.inf)))
        left[j] = False
        out.append((int(par[j]), j, float(d[j])))
        m = left & (D[j] < d)
        d[m], par[m] = D[j][m], j
    return out


def order(pa, pb, eps=0.05):
    """For links between the same two parts: with how many others each is inverted."""
    a, b = np.array(pa), np.array(pb)
    u = b.mean(0) - a.mean(0)
    u = u / (np.hypot(*u) or 1.0)
    nrm = np.array([-u[1], u[0]])
    ta, tb = a @ nrm, b @ nrm
    da, db = ta[:, None] - ta[None], tb[:, None] - tb[None]
    return ((da * db < 0) & (abs(da) > eps) & (abs(db) > eps)).sum(1)


def crossings(S):
    """Boolean matrix of proper crossings of segments S (n,4)."""
    n = len(S)
    if not n:
        return np.zeros((0, 0), bool)
    a, b = S[:, None, :2], S[:, None, 2:]
    c, d = S[None, :, :2], S[None, :, 2:]

    def o(p, q, r):
        return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])
    return (o(a, b, c) * o(a, b, d) < 0) & (o(c, d, a) * o(c, d, b) < 0)


def rows(B, k, end, routed, bad):
    """Rows of one start: features from the placed board B, labels from the pad pieces `end`, `routed` and the diagnosed pads `bad`."""
    G = geoms(B)
    R = B.rules
    nc = R.netclasses.get("Default")
    tw = max(getattr(nc, "track_width", None) or .2, R.track_min or 0)
    cl = max(getattr(nc, "clearance", None) or .15, R.clearance or 0)
    via = max(getattr(nc, "via_diameter", None) or .6, R.via_min or 0)
    L = max(1, len(B.stackup.copper))
    inner = max(0, L - 4)                     # signal layers besides front and back: two of the inner ones are planes
    back = 1 if L > 1 else 0
    XY = np.array([(p.x, p.y) for _, p, _, _ in G])
    poly = [g for _, _, g, _ in G]
    fid = np.array([id(f) for f, _, _, _ in G])
    zoned = {z.net for z in B.zones if z.net} | {z for z in bad["zoned"]}
    nets = {}
    for i, (_, p, _, _) in enumerate(G):
        if p.net:
            nets.setdefault(p.net, []).append(i)
    nets = {n: v for n, v in nets.items() if len(v) > 1}
    nid = {n: i for i, n in enumerate(nets)}
    pn = np.array([nid.get(p.net, -1 - i) for i, (_, p, _, _) in enumerate(G)])
    # what blocks a track's centre line on each side: other nets' pads grown by clearance + half a track, the edge, no-track areas
    trees = {s: ([i for i, g in enumerate(G) if s in g[3]]) for s in (0, 1)}
    tr = {s: STRtree([poly[i] for i in ix]) for s, ix in trees.items()}
    allt = STRtree(poly)
    out = shapely.union_all(B.outline) if B.outline else None
    inside = out.buffer(-((R.edge_clearance or 0) + tw / 2)) if out is not None and not out.is_empty else None
    kos = {s: shapely.union_all([z.outline for z in B.keepouts if z.tracks and (("F.Cu", "B.Cu")[s] in z.layers or "*.Cu" in z.layers)] or [shapely.Polygon()]) for s in (0, 1)}
    need = cl + tw / 2

    def blocked(pts, nets_of, s, grow=need):
        g = shapely.points(pts)
        b = np.zeros(len(pts), bool)
        q = tr[s].query(g, predicate="dwithin", distance=grow)
        if len(q[0]):
            o = np.array(trees[s])[q[1]]
            m = pn[o] != nets_of[q[0]]
            b[q[0][m]] = True
        if inside is not None:
            b |= ~shapely.covers(inside, g)
        if not kos[s].is_empty:
            b |= shapely.contains(kos[s], g)
        return b
    # links
    A, Bx, net, ln, zone, tree = [], [], [], [], [], {}
    for n, v in nets.items():
        T = mst(XY[v])
        tree[n] = sum(t[2] for t in T)
        if n in zoned:
            dn = np.hypot(*(XY[v][:, None] - XY[v][None]).transpose(2, 0, 1)) + np.eye(len(v)) * 1e9
            for i, j in enumerate(v):
                A.append(j); Bx.append(v[int(dn[i].argmin())]); ln.append(float(dn[i].min())); net.append(n); zone.append(1)
        else:
            for i, j, d in T:
                A.append(v[i]); Bx.append(v[j]); ln.append(d); net.append(n); zone.append(0)
    if not A:
        return []
    A, Bx, ln, zone = np.array(A), np.array(Bx), np.array(ln), np.array(zone)
    nn = np.array([nid[x] for x in net])
    S = np.hstack([XY[A], XY[Bx]])
    sidea = [G[i][3] for i in A]
    sideb = [G[i][3] for i in Bx]
    change = np.array([not (a & b) for a, b in zip(sidea, sideb)])
    lay = np.array([2 if len(a) == 2 and len(b) == 2 else 3 if not (a & b) else min(a & b) for a, b in zip(sidea, sideb)])
    sig = np.flatnonzero(zone == 0)
    X = crossings(S[sig]) & (nn[sig][:, None] != nn[sig][None])
    cross, csame = np.zeros(len(A)), np.zeros(len(A))
    cross[sig] = X.sum(1)
    csame[sig] = (X & (lay[sig][:, None] == lay[sig][None]) & (lay[sig] < 2)[:, None]).sum(1)
    # pads that end a connection
    E = np.unique(np.r_[A, Bx])
    pos = {int(e): i for i, e in enumerate(E)}
    ang = np.arange(N) * 2 * math.pi / N
    ring = np.c_[np.cos(ang), np.sin(ang)]
    cut = {}
    pitch = tw + cl
    exits = None
    inX = S[sig]
    for r in (1.0, 2.0, 4.0):
        # a circle r outside the pad's own half size, so that it leaves the pad
        hs = np.array([max(poly[e].bounds[2] - poly[e].bounds[0], poly[e].bounds[3] - poly[e].bounds[1]) / 2 for e in E]) + r
        pts = (XY[E][:, None] + hs[:, None, None] * ring[None]).reshape(-1, 2)
        own = np.repeat(pn[E], N)
        cap = np.zeros(len(E))
        fr = {}
        for s in (0, 1)[:1 + back]:
            f = ~blocked(pts, own, s).reshape(len(E), N)
            run = np.where(f.all(1), 0, (f & ~np.roll(f, 1, 1)).sum(1))
            # a free arc of length l holds 1 + floor(l / pitch) tracks: l / pitch + 1/2 on average
            cap += f.sum(1) * (2 * math.pi * hs / N) / pitch + .5 * run
            fr[s] = np.where(f.all(1), N, f.sum(1)) / N
        cap += inner * 2 * math.pi * hs / pitch
        ia = np.hypot(*(inX[None, :, :2] - XY[E][:, None]).transpose(2, 0, 1)) < hs[:, None]
        ib = np.hypot(*(inX[None, :, 2:] - XY[E][:, None]).transpose(2, 0, 1)) < hs[:, None]
        # below: no arc free on any side still has to be a finite ratio, half a track is the smallest space counted
        cut[r] = (ia ^ ib).sum(1) / np.maximum(cap, .5)
        if r == 1.0:
            exits = np.array([max((fr[s][i] for s in G[e][3] if s in fr), default=0) for i, e in enumerate(E)])
    # via spots on 3 rings of 16 directions
    vs = np.zeros(len(E))
    for d in (.0, .3, .7):
        hs = np.array([max(G[e][1].size) / 2 for e in E]) + via / 2 + d
        pts = (XY[E][:, None] + hs[:, None, None] * ring[None, ::4]).reshape(-1, 2)
        own = np.repeat(pn[E], N // 4)
        ok = np.ones(len(pts), bool)
        for s in (0, 1)[:1 + back]:
            ok &= ~blocked(pts, own, s, via / 2 + cl)
        vs += ok.reshape(len(E), -1).sum(1)
    vs[[len(G[e][3]) == 2 for e in E]] = 48
    # pad gap within the part, distance to other parts' pads, density
    gap, chan, dens = np.full(len(E), 5.), np.full(len(E), 5.), np.zeros(len(E))
    ep = [poly[e] for e in E]
    q = allt.query(ep, predicate="dwithin", distance=5.0)
    dist = shapely.distance(np.array(ep, object)[q[0]], np.array(poly, object)[q[1]])
    for i, j, d in zip(q[0], q[1], dist):
        e = E[i]
        if j == e or not (G[j][3] & G[e][3]):
            continue
        if fid[j] == fid[e]:
            gap[i] = min(gap[i], d)
        elif pn[j] != pn[e]:
            chan[i] = min(chan[i], d)
    disc = shapely.buffer(shapely.points(XY[E]), NEAR)
    q = allt.query(disc, predicate="intersects")
    m = q[1] != E[q[0]]
    np.add.at(dens, q[0][m], shapely.area(shapely.intersection(np.array(disc, object)[q[0][m]], np.array(poly, object)[q[1][m]])) / (math.pi * NEAR ** 2))
    chan = np.maximum(0, tw + 2 * cl - chan) / (tw + 2 * cl)
    edge = shapely.distance(out.boundary, np.array(ep, object)) if inside is not None else np.full(len(E), 5.)
    trap = np.zeros(len(E), bool)
    for i, e in enumerate(E):
        t = [s for s in G[e][3] if s <= back]
        g = poly[e]
        trap[i] = bool(t) and all(g.intersection(kos[s]).area > .5 * g.area or (inside is not None and not inside.intersects(g)) for s in t)
    # demand against space, 2 mm cells, both L routes of a link half each
    x0, y0 = XY.min(0) - 1
    c = 2.0
    nx, ny = ((XY.max(0) + 1 - (x0, y0)) / c).astype(int) + 1
    U = np.zeros((nx, ny))

    def walk(p, q):
        n = max(1, int(math.dist(p, q) / .25))
        t = (np.arange(n) + .5) / n
        return ((p[0] + (q[0] - p[0]) * t - x0) / c).astype(int), ((p[1] + (q[1] - p[1]) * t - y0) / c).astype(int), math.dist(p, q) / n
    paths = {}
    for i in sig:
        a, b = S[i, :2], S[i, 2:]
        w = [walk(a, (b[0], a[1])), walk((b[0], a[1]), b), walk(a, (a[0], b[1])), walk((a[0], b[1]), b)]
        paths[i] = (np.concatenate([z[0] for z in w]), np.concatenate([z[1] for z in w]))
        for z in w:
            np.add.at(U, z[:2], .5 * z[2])
    ns = 1 + back + inner
    used = np.zeros((nx, ny))
    for g, (px, py) in zip(G, XY):
        used[int((px - x0) / c), int((py - y0) / c)] += g[2].area * (ns if len(g[3]) == 2 else 1)
    U = U * pitch / np.maximum(c * c * ns - used, .1 * c * c * ns)
    # straight-line cover by foreign pads on the better of the two sides
    cover = np.zeros(len(A))
    pp, oo, wh = [], [], []
    for i in range(len(A)):
        n = max(2, min(200, int(ln[i] / .1)))
        t = (np.arange(n) + .5) / n
        pp.append(S[i, None, :2] * (1 - t)[:, None] + S[i, None, 2:] * t[:, None]); oo.append(np.full(n, nn[i])); wh.append(np.full(n, i))
    pp, oo, wh = np.concatenate(pp), np.concatenate(oo), np.concatenate(wh)
    cv = [np.bincount(wh, blocked(pp, oo, s)) / np.bincount(wh) for s in (0, 1)[:1 + back]]
    cover = np.minimum.reduce(cv)
    # pin order between two parts
    npair, ninv, xpair = np.zeros(len(A)), np.zeros(len(A)), np.zeros(len(A))
    grp = {}
    where = {int(s): j for j, s in enumerate(sig)}
    for i in sig:
        fa, fb = fid[A[i]], fid[Bx[i]]
        if fa != fb:
            grp.setdefault((min(fa, fb), max(fa, fb)), []).append((i, fa < fb))
    for v in grp.values():
        if len(v) > 1:
            pa = [S[i, :2] if o else S[i, 2:] for i, o in v]
            pb = [S[i, 2:] if o else S[i, :2] for i, o in v]
            ix = [i for i, _ in v]
            npair[ix], ninv[ix] = len(v) - 1, order(pa, pb)
            jx = [where[int(i)] for i in ix]
            xpair[ix] = X[np.ix_(jx, jx)].sum(1)
    ea, eb = np.array([pos[int(i)] for i in A]), np.array([pos[int(i)] for i in Bx])
    npad = {id(f): len(f.pads) for f in B.footprints}
    res = []
    name = [f"{f.ref}.{p.number}" for f, p, _, _ in G]
    for i in range(len(A)):
        a, b, n = int(A[i]), int(Bx[i]), net[i]
        both = (ea[i], eb[i]) if not zone[i] else (ea[i],)
        ws = B.rules.netclasses.get(B.nets[n].netclass) if n in B.nets else None
        pz = paths.get(i)
        if zone[i]:
            e = r = int(name[a] in bad["pads"])
        else:
            ua, ub = G[a][1].uuid, G[b][1].uuid
            e, r = int(end[ua] != end[ub]), int(routed[ua] != routed[ub])
        res.append([k, int(zone[i]), n, name[a], name[b], ln[i], len(nets[n]), tree[n], min(gap[j] for j in both), max(dens[j] for j in both),
                    max(npad[fid[a]], npad[fid[b]]), int(change[i]), cross[i], csame[i], U[pz].max() if pz else 0, U[pz].mean() if pz else 0,
                    max(chan[j] for j in both), cover[i], min(vs[j] for j in both), min(edge[j] for j in both),
                    (getattr(ws, "track_width", None) or tw), *(max(cut[q][j] for j in both) for q in (1., 2., 4.)), min(exits[j] for j in both),
                    int(any(trap[j] for j in both)), npair[i], ninv[i], xpair[i], e, r, *S[i]])
    return [[round(float(x), 4) if isinstance(x, (float, np.floating)) else int(x) if isinstance(x, np.integer) else x for x in q] for q in res]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--log")
    ap.add_argument("--pro")
    ap.add_argument("--starts", type=int, default=99)
    a = ap.parse_args()
    log = a.log or glob.glob(os.path.expanduser(f"~/haslam-baselines/boards/{a.board}/runs/*.2f17956f.a0/adapter.log.gz"))[0]
    pro = Path(a.pro or os.path.expanduser(f"~/haslam-boards/boards/{a.board}/board.kicad_pro"))
    R = unrecord(gzip.open(log, "rt", errors="replace"))
    res, chk = [], []
    t0 = time.time()
    for k in sorted(R)[:a.starts]:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            t = tarfile.open(fileobj=io.BytesIO(lzma.decompress(R[k])))
            got = {}
            for key, f in (("placed", "it00/placed.kicad_pcb"), ("routed", "it00/routed.kicad_pcb"), ("end", "end/board.kicad_pcb")):
                p = td / f"{key}.kicad_pcb"
                p.write_bytes(t.extractfile(f).read())
                if pro.exists():
                    (td / f"{key}.kicad_pro").write_bytes(pro.read_bytes())
                got[key] = load(str(p))
            rep = json.load(t.extractfile("end/report.json"))
        f = rep["final"]
        bl = f.get("blocked") or {}
        zoned = {z.net for q in ("end", "routed") for z in got[q].zones if z.net and not z.teardrop}
        bad = dict(zoned=zoned, pads={p for q in ("blocked", "congestion", "stranded") for i in bl.get(q) or [] for p in i.get("pads") or []})
        nd = sum(len(bl.get(q) or []) for q in ("blocked", "congestion", "stranded"))
        ndz = sum(i.get("net") in zoned for q in ("blocked", "congestion", "stranded") for i in bl.get(q) or [])
        pe, ne = pieces(got["end"], geoms(got["end"]))
        pr, nr = pieces(got["routed"], geoms(got["routed"]))
        res += rows(got["placed"], k, pe, pr, bad)
        chk.append(dict(start=k, un=f["unconnected"], er=f["errors"], ini=(rep.get("initial") or {}).get("unconnected"), pieces=sum(v - 1 for n, v in ne.items() if n not in zoned),
                        pieces_routed=sum(v - 1 for n, v in nr.items() if n not in zoned), diag=nd, diag_zone=ndz))
    os.makedirs(a.out, exist_ok=True)
    json.dump(dict(board=a.board, cols=COLS, rows=res, check=chk, sec=time.time() - t0), gzip.open(f"{a.out}/{a.board}.json.gz", "wt"))
    print(a.board, len(R), "starts", len(res), "rows", round(time.time() - t0), "s", [(c["un"], c["pieces"], c["diag_zone"], c["ini"], c["pieces_routed"]) for c in chk][:6])


if __name__ == "__main__":
    main()
