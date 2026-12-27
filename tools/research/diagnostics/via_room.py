#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Room for a via at connection ends that have none: what small legal moves of the parts round them give, and what they cost.

On the placements of a run with every start recorded (`starts-16`), for each connection whose worse end has fewer than
LOW of 48 legal via spots (open_links_extract.py's count and connections): move one part near that end at a time, by at
most the lane one via needs or by a quarter turn, up to MOVES times. Legality is the placer's (haslam.place.exact, its
silk, protection-order and zone rules). Locked parts, panel connectors, parts at one pose in every start and parts off
the placement grid stay. A move is refused if a physics term rises by more than the evaluator can tell apart, ratsnest
crossings rise, or another end loses its room. Nothing is routed.

usage: via_room.py BOARD ROWS_DIR OUTDIR [--starts 0,1] [--strict-length] [--lane 1.0]
"""
import argparse
import collections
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
from haslam.place import clusters, crossings, edge_check, escape_band, zones
from haslam.place.exact import ExactModel, OrderGuard
from haslam.place.legalize import _copper_sides, pad_shape
from haslam.place.pipeline import _net_kinds
from haslam.place.problem import Problem
from haslam.place.state import State
from haslam.place.stubs import make_brief, make_terms
from open_links_extract import unrecord

LOW, GAIN, MOVES = 4, 4, 3
# change of a term's utilization the evaluator cannot tell apart: 90th percentile over physics-preserving transformations
SAME = {"decap": .018, "commutation": .018, "connector_chain": .001}
RING = np.array([(math.cos(a), math.sin(a)) for a in np.arange(16) * math.pi / 8])


class Spots:
    """Legal via spots round pads: 16 directions at 3 distances, clear on both outer sides."""

    def __init__(self, P, st):
        B, R = P.board, P.board.rules
        nc = R.netclasses.get("Default")
        tw = max(getattr(nc, "track_width", None) or .2, R.track_min or 0)
        self.cl = max(getattr(nc, "clearance", None) or .15, R.clearance or 0)
        self.via = max(getattr(nc, "via_diameter", None) or .6, R.via_min or 0)
        self.need = self.via / 2 + self.cl
        self.P, self.st, self.lib = P, st, {}
        self.two = len(B.stackup.copper) > 1
        out = shapely.union_all(B.outline)
        self.inside = out.buffer(-((R.edge_clearance or 0) + tw / 2))
        ko = [z.outline for z in B.keepouts if z.tracks and any(q in z.layers for q in (("F.Cu", "B.Cu", "*.Cu") if self.two else ("F.Cu", "*.Cu")))]
        self.ko = shapely.union_all(ko) if ko else None
        shapely.prepare(self.inside)
        nets, self.at, self.pads, part, sides = {}, {}, [], [], []
        for q in P.parts:
            lo = len(self.pads)
            for k, p in enumerate(q.fp.pads):
                sd = set(_copper_sides(p, q.fp.side)) if q.fp.on_board else set()
                if sd:
                    self.pads.append((q.i, k, p))
                    part.append(q.i)
                    sides.append(((0 in sd), (1 in sd)))
            self.at[q.i] = slice(lo, len(self.pads))
        self.part, self.sides = np.array(part), np.array(sides).reshape(-1, 2)
        self.net = np.array([nets.setdefault(p.net, len(nets)) if p.net else -1 - i for i, (_, _, p) in enumerate(self.pads)])
        self.hs = np.array([max(p.size) / 2 for _, _, p in self.pads])
        self.poly = np.empty(len(self.pads), object)
        self.box, self.xy = np.zeros((len(self.pads), 4)), np.zeros((len(self.pads), 2))
        for q in P.parts:
            self.place(q.i)

    def place(self, i):
        """Take part i's pads from the state."""
        s = self.at[i]
        if s.start == s.stop:
            return
        x, y, rot, side = self.st.pose(i)
        if (i, rot) not in self.lib:
            g = np.empty(s.stop - s.start, object)
            g[:] = [transform.place_geom(pad_shape(p), 0., 0., rot, side) for _, _, p in self.pads[s]]
            self.lib[i, rot] = g, np.array([k for _, k, _ in self.pads[s]])
        g, k = self.lib[i, rot]
        self.poly[s] = shapely.transform(g, lambda c: c + (x, y))
        self.box[s] = shapely.bounds(self.poly[s])
        self.xy[s] = self.st.pins_xy(i)[k]

    def count(self, e, only=None):
        """Spots of pad e; `only`: a mask of the pads that count as obstacles."""
        if self.sides[e].all():
            return 48
        c = self.xy[e]
        pts = np.concatenate([c + (self.hs[e] + self.via / 2 + d) * RING for d in (.0, .3, .7)])
        r = self.hs[e] + self.via / 2 + .7 + self.need
        b = self.box
        m = (b[:, 0] < c[0] + r) & (b[:, 2] > c[0] - r) & (b[:, 1] < c[1] + r) & (b[:, 3] > c[1] - r) & (self.net != self.net[e])
        if not self.two:
            m &= self.sides[:, 0]
        if only is not None:
            m &= only
        g = shapely.points(pts)
        ok = shapely.covers(self.inside, g)
        if self.ko is not None:
            ok &= ~shapely.contains(self.ko, g)
        if m.any() and ok.any():
            ok[ok] = (shapely.distance(g[ok][:, None], self.poly[m][None]) > self.need).all(1)
        return int(ok.sum())

    def near(self, box):
        """Pads whose spots a pad inside `box` can touch."""
        r = self.hs + self.via / 2 + .7 + self.need
        return (self.xy[:, 0] > box[0] - r) & (self.xy[:, 0] < box[2] + r) & (self.xy[:, 1] > box[1] - r) & (self.xy[:, 1] < box[3] + r)


def rebuild(board, brief, severity):
    """Problem and State of a finished placement, and the movable parts that are off its grid."""
    odd = any(abs((f.rot or 0) % 90) > 1e-6 for f in board.footprints)
    best = None
    for f in (1, .5):
        P = Problem.build(board, grid=None if best is None else best[0].g * f, net_kinds=_net_kinds(brief), angle_step=15.0 if odd else None,
                          severity=severity, custom_pad_copper=True)
        st, off = State(P), set()
        for i in P.mov:
            p = P.parts[i]
            st.X[i], st.Y[i] = P.grid_of(p.x0, p.y0)
            st.K[i] = min(range(len(p.rots)), key=lambda k: abs((p.rots[k].rot - p.rot0 + 180) % 360 - 180))
            x, y, r, _ = st.pose(i)
            if math.hypot(x - p.x0, y - p.y0) > 1e-3 or abs((r - p.rot0 + 180) % 360 - 180) > 1e-3:
                off.add(i)
        if best is None or len(off) < len(best[2]):
            best = P, st, off
        if not off:
            break
    return best


def physics(terms, poses):
    """{term: value}: utilization per structure, cost of the kinds that have no structure."""
    bd = terms.breakdown(poses)
    out = {(d["kind"], str(d["id"])): float(d["util"]) for d in bd}
    kinds = {k for k, _ in out}
    out.update({(k, ""): float(v) for k, v in terms.total_by_kind(poses).items() if k not in kinds})
    return out


def worse(a, b):
    """Terms of b above a by more than the evaluator can tell apart."""
    return [k for k in b if b[k] > a.get(k, 0.) * (1 + SAME.get(k[0], 0.)) + 1e-6]


def start(board, k, rows, fixed_refs, strict, lane):
    brief, _ = make_brief(board)
    for sev in ("strict", "level_c"):
        P, st, off = rebuild(board, brief, sev)
        M = ExactModel(P, st)
        # a part off the grid is a part the placer pinned: it stays, at its input pose
        if off:
            uu = {P.parts[i].uuid for i in off}
            board = edge_check.with_poses(board, {P.parts[i].uuid: (P.parts[i].x0, P.parts[i].y0, P.parts[i].rot0, P.parts[i].side) for i in off})
            for f in board.footprints:
                if f.uuid in uu:
                    f.locked = True
            P, st, off2 = rebuild(board, brief, sev)
            M = ExactModel(P, st)
        bad = M.check()
        if not bad:
            break
    rep = dict(start=k, severity=sev, grid=P.g, off_grid=len(off), movable=len(P.mov), parts=len(P.parts))
    if bad:
        return dict(rep, skipped=collections.Counter(f["type"] for f in bad))
    edge = set(edge_check.edge_parts(board))
    may = {i for i in P.mov if P.parts[i].ref not in fixed_refs and P.parts[i].uuid not in edge and i not in (off2 if off else ())}
    try:
        from haslam.excite.beliefs import board_facts
        from haslam.physics import feeds
        inj = feeds.pad_currents(board, board_facts(None, None) or None)
    except Exception as e:                        # noqa: BLE001 - as the placer: no plan, reported
        inj, rep["feeds_error"] = {}, f"{type(e).__name__}: {e}"
    terms, src = make_terms(board, brief, barrier=0.0, u_sat=3.0, power_pull="i2r", power_feeds=inj, distribution=True)
    rep["terms"] = src
    uuid = {p.i: p.uuid for p in P.parts}
    tp = set(terms.parts())
    poses = {p.uuid: st.pose(p.i) for p in P.parts}
    phys0 = physics(terms, poses)
    S = Spots(P, st)
    guard = OrderGuard(P, st, clusters.protection_order(P, brief))
    Z = zones.build(P)
    zc = lambda i: Z.part(i, int(st.X[i]), int(st.Y[i]), int(st.K[i])) if Z is not None else 0.
    pins = crossings._Pins(P, st)
    pins.frozen = {n.i for n in P.nets if n.kind in ("ground", "power") and len(n.pins) > 40}
    X = crossings.Crossings(P, pins)
    x0, hp0 = X.total, st.hpwl()
    # the stored connections
    byname = collections.defaultdict(list)
    for e, (_, _, p) in enumerate(S.pads):
        byname[p.net].append(e)
    links, lost, differ = [], 0, 0
    for r in rows:
        q = []
        for x, y in ((r["ax"], r["ay"]), (r["bx"], r["by"])):
            c = byname.get(r["net"]) or []
            d = [math.hypot(S.xy[e][0] - x, S.xy[e][1] - y) for e in c]
            q.append(c[int(np.argmin(d))] if c and min(d) < 2e-3 else None)
        if None in q:
            lost += 1
            continue
        links.append((q[0], q[1], r))
    ends = sorted({e for a, b, _ in links for e in (a, b)})
    cur = dict((e, S.count(e)) for e in ends)
    first = dict(cur)
    differ = sum(min(cur[a], cur[b]) != r["vias"] for a, b, r in links)
    isend = np.zeros(len(S.pads), bool)
    isend[ends] = True
    movable = np.isin(S.part, sorted(may))
    kind = {n.name: (n.kind if n.kind in ("ground", "power") else "signal") for n in P.nets}
    w, c = escape_band._track_and_clearance(board)
    banded = {q.i for q in P.parts if escape_band.package(q.fp, kind, w, c) is not None}
    step = lane * (S.via + 2 * S.cl) / P.g        # the lane one via needs, in cells
    netw = {n.i: n.weight for n in P.nets}
    phys = phys0
    log = collections.Counter()
    taken = []

    def local_wl(nets):
        return sum(netw[j] * (max(pins.nx[j]) - min(pins.nx[j]) + max(pins.ny[j]) - min(pins.ny[j])) for j in nets if len(pins.nx[j]) > 1)

    def put(i, pose):
        st.X[i], st.Y[i], st.K[i] = pose
        S.place(i)

    def improve(e, budget):
        """Best acceptable single move for end e: (new spots, move) or None."""
        nonlocal phys
        c0 = cur[e]
        ctr = S.xy[e]
        r = S.hs[e] + S.via / 2 + .7 + S.need
        b = S.box
        m = (b[:, 0] < ctr[0] + r) & (b[:, 2] > ctr[0] - r) & (b[:, 1] < ctr[1] + r) & (b[:, 3] > ctr[1] - r) & movable
        own = int(S.part[e])
        cand = []
        for i in sorted(set(S.part[m].tolist()) | ({own} & may)):
            old = (int(st.X[i]), int(st.Y[i]), int(st.K[i]))
            tr = {(old[0] + round(step * f * dx / math.hypot(dx, dy)), old[1] + round(step * f * dy / math.hypot(dx, dy)), old[2])
                  for f in (.25, .5, .75, 1.) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy}
            rots = P.parts[i].rots
            tr |= {(old[0], old[1], j) for j in range(len(rots)) if j != old[2] and abs((rots[j].rot - rots[old[2]].rot) % 90) < 1e-6}
            for t in sorted(tr - {old}):
                put(i, t)
                n = S.count(e)
                if n > c0:
                    cand.append((n, i, t, old))
            put(i, old)
        res = "no move adds a spot" if not cand else None
        rank = []
        for n, i, t, old in cand:
            st.X[i], st.Y[i], st.K[i] = t
            nets = pins.refresh(i)
            wl = local_wl(nets)
            st.X[i], st.Y[i], st.K[i] = old
            pins.refresh(i)
            rank.append((-min(n - c0, budget), wl - local_wl(nets), i, t, old, n))
        why = collections.Counter()
        for g, dw, i, t, old, n in sorted(rank):
            if strict and dw > 1e-9:
                why["length"] += 1
                continue
            if M.findings_at(i, *t, first=True):
                why["exact"] += 1
                continue
            if len(M.silk_findings(i, *t)) > len(M.silk_findings(i)):
                why["silk"] += 1
                continue
            if guard.count_at(i, *t) > guard.count(i):
                why["order"] += 1
                continue
            z = zc(i)
            bx = S.box[S.at[i]]
            put(i, t)
            if zc(i) > z + 1e-9:
                put(i, old)
                why["zone"] += 1
                continue
            by = S.box[S.at[i]]
            hull = [min(bx[:, 0].min(), by[:, 0].min()), min(bx[:, 1].min(), by[:, 1].min()), max(bx[:, 2].max(), by[:, 2].max()), max(bx[:, 3].max(), by[:, 3].max())]
            aff = np.flatnonzero(S.near(hull) & isend)
            new = {int(f): S.count(int(f)) for f in aff}
            if any(v < cur[f] and (v < LOW) for f, v in new.items()):
                put(i, old)
                why["another end"] += 1
                continue
            nets = pins.refresh(i)
            if X.trial(nets) > 0:
                why["crossings"] += 1
            else:
                np_ = {**poses, uuid[i]: st.pose(i)}
                ph = physics(terms, np_) if uuid[i] in tp else phys
                if not worse(phys0, ph):
                    X.commit()
                    M.set_pose(i, *t)
                    poses[uuid[i]] = st.pose(i)
                    phys = ph
                    cur.update(new)
                    return n, i, old, t, round(dw, 4), why
                why["physics"] += 1
            X.revert()
            put(i, old)
            pins.refresh(i)
        return (None, res or max(why, key=why.get), why)

    low = [(a, b, r) for a, b, r in links if min(first[a], first[b]) < LOW]
    out = []
    for a, b, r in sorted(low, key=lambda q: (-min(first[q[0]], first[q[1]]), q[2]["net"], q[2]["a"], q[2]["b"])):
        v0 = min(first[a], first[b])
        goal = v0 + GAIN
        back = []
        fail = None
        for e in (a, b):
            n = 0
            while cur[e] < goal and n < MOVES and fail is None:
                q = improve(e, goal - cur[e])
                if q[0] is None:
                    fail = q[1]
                else:
                    back.append(q)
                    n += 1
            if cur[e] < goal and fail is None:
                fail = "three moves were not enough"
        if fail is not None:                  # an end without its gain keeps no move
            for q in reversed(back):
                _, i, old, *_ = q
                M.set_pose(i, *old)
                S.place(i)
                X.trial(pins.refresh(i))
                X.commit()
                poses[uuid[i]] = st.pose(i)
            if back:
                phys = physics(terms, poses)
                cur.update((e, S.count(e)) for e in ends)
        else:
            taken += back
        log[fail or "gained"] += 1
        e = min((a, b), key=lambda q: first[q])
        out.append(dict(net=r["net"], a=r["a"], b=r["b"], open=r["end"], v0=v0, fail=fail, moves=len(back) if fail is None else 0, e=int(e), ab=[int(a), int(b)],
                        band=int(S.part[e]) in banded, length=r["len"]))
    # what is left for the ends at their first pose, once other parts are gone
    final = {e: S.count(e) for e in ends}
    st0 = {}
    for q in taken:
        st0.setdefault(q[1], q[2])
    end_pose = {i: (int(st.X[i]), int(st.Y[i]), int(st.K[i])) for i in st0}
    for i, p in st0.items():
        put(i, p)
    imm = ~movable
    for o in out:
        a, b = o.pop("ab")
        o["v1"] = min(final[a], final[b])
        mine = S.part == S.part[o["e"]]
        o["own"], o["own_fixed"] = S.count(o["e"], mine), S.count(o["e"], mine | imm)
        del o["e"]
    for i, p in end_pose.items():
        put(i, p)
    M = ExactModel(P, st)
    ph1 = physics(terms, poses)
    rel = [(k[0], ph1[k] / phys0[k] - 1 if phys0[k] > 1e-9 else 0.) for k in phys0 if abs(ph1[k] - phys0[k]) > 1e-9]
    return dict(rep, links=len(links), lost=lost, differ=differ, low=out, why=log, moved=len(st0), moves=len(taken),
                shift_mm=[round(math.hypot(end_pose[i][0] - st0[i][0], end_pose[i][1] - st0[i][1]) * P.g, 3) for i in st0], turned=sum(end_pose[i][2] != st0[i][2] for i in st0),
                exact=len(M.check()), hpwl=[hp0, st.hpwl()], crossings=[x0, crossings.count(P, st)], terms_total=[terms.total({p.uuid: (p.x0, p.y0, p.rot0, p.side) for p in P.parts}), terms.total(poses)],
                changed=[[k, round(v, 6)] for k, v in rel], worse=[list(k) for k in worse(phys0, ph1)], below=sum(final[e] < LOW <= first[e] for e in ends), lane_mm=S.via + 2 * S.cl)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board")
    ap.add_argument("rows")
    ap.add_argument("out")
    ap.add_argument("--starts", default="0,1")
    ap.add_argument("--strict-length", action="store_true")
    ap.add_argument("--lane", type=float, default=1.0)
    a = ap.parse_args()
    d = json.load(gzip.open(f"{a.rows}/{a.board}.json.gz"))
    R = [dict(zip(d["cols"], r)) for r in d["rows"]]
    # parts at one pose in every start: the task's fixed parts and those the placer pins
    seen = collections.defaultdict(lambda: collections.defaultdict(set))
    for r in R:
        for n, x, y in ((r["a"], r["ax"], r["ay"]), (r["b"], r["bx"], r["by"])):
            seen[n.rsplit(".", 1)[0]][r["start"]].add((n, round(x, 2), round(y, 2)))
    ns = len({r["start"] for r in R})
    fixed = {ref for ref, v in seen.items() if ns > 2 and len(v) > 2 and len(set.intersection(*v.values())) > 0}
    log = glob.glob(os.path.expanduser(f"~/haslam-baselines/boards/{a.board}/runs/*.2f17956f.a0/adapter.log.gz"))[0]
    pro = Path(os.path.expanduser(f"~/haslam-boards/boards/{a.board}/board.kicad_pro"))
    rec = unrecord(gzip.open(log, "rt", errors="replace"))
    res = []
    for k in sorted(set(map(int, a.starts.split(","))) & set(rec)):
        t0 = time.process_time()
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "placed.kicad_pcb"
            p.write_bytes(tarfile.open(fileobj=io.BytesIO(lzma.decompress(rec[k]))).extractfile("it00/placed.kicad_pcb").read())
            if pro.exists():
                p.with_suffix(".kicad_pro").write_bytes(pro.read_bytes())
            board = load(str(p))
        try:
            q = start(board, k, [r for r in R if r["start"] == k and not r["zone"]], fixed, a.strict_length, a.lane)
        except Exception as e:                    # noqa: BLE001 - counted as a failure in the summary
            import traceback
            q = dict(start=k, error=f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-1500:])
        q["cpu"] = round(time.process_time() - t0, 1)
        res.append(q)
        print(a.board, k, {x: q[x] for x in q if x not in ("low", "changed", "shift_mm", "trace")}, q.get("trace", ""), flush=True)
    os.makedirs(a.out, exist_ok=True)
    json.dump(dict(board=a.board, starts=res), open(f"{a.out}/{a.board}.json", "w"))


if __name__ == "__main__":
    main()
