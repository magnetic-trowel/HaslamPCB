# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mutation benchmark for the return-path critic (ideas PC29-PC31): faults DRC cannot see, planted in a routed board.

Each operator edits the copper model in memory and names the site, the finding kinds that should appear there and a
label of what the fault costs; each has a benign twin that should change nothing. A slot's label is mu0 l / (2 ln(4 l /
g)) (docs/topics/physics/fields-si-emi.md section 2), reduced for the trace's height and a plane behind as the critic
does; a missing return via's is the plane-pair spreading inductance to the nearest one left. So the benchmark tests
whether a fault is seen where it is, not its size: sizes are held to field solves in test_physics_return_path.py. A
mutant whose label is under the critic's own floor (dV/V < DV_INFO) is equivalent: it is run and listed, not scored.

  slot         a 12 x 0.6 mm void across a fast trace, in its nearest reference     void or hop
  antipad_row  ten antipads that merge into a slot across the trace                 void or hop
  foreign      a foreign track through the plane under the trace, with clearance    void or hop
  del_return   the return vias within return_within_mm of a layer change deleted    return_via
Twins: the slot where no judged net runs; the row with copper webs, crossed at a web; one more ground via; the trace split
in two collinear pieces. The prototype's fifth operator, exchanging the nets of two inner planes, is left out: it has no
label (both outer layers keep a reference one dielectric away), and the prototype counted any change as a detection.

    python haslam/tests/plane_mutants.py BOARD [--sites 4] [--seed 1] [--fills FILLS.pickle]      (KiCad refills)
"""
from __future__ import annotations

import copy
import math
import random

from shapely import affinity
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from haslam.physics import return_path as R

SLOT = (12.0, 0.6)                      # mm: length, width
ROW = dict(n=10, pitch=0.8)             # mm: vias at 0.8 mm pitch
MERGED, WEBBED = 0.9, 0.6               # mm: antipad diameters, over and under the pitch
FOREIGN = (10.0, 0.6)                   # mm: length; a 0.2 mm track with 0.2 mm clearance each side
NEAR = 1.0                              # mm: a finding this near the site is the mutant's


def slot_nh(length, width):
    """nH a slot adds to the return of a low trace crossing its middle, with no other plane behind it."""
    return R.MU0 * 1e6 * length / (2 * max(math.log(4 * length / width), 1.0))


def cut(fills, layer, geom):
    return {n: {ly: ([p for g in ps for p in _polys(g.difference(geom))] if ly == layer else ps)
                for ly, ps in per.items()} for n, per in fills.items()}


def _polys(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]


def with_(board, **kw):
    b = copy.copy(board)
    for k, v in kw.items():
        setattr(b, k, v)
    return b


def _at(findings, pos, kinds, net=None, r=NEAR):
    return [f for f in findings if f["kind"] in kinds and math.dist(f["at"], pos) <= r and net in (None, f["net"])]


class Bench:
    def __init__(self, board, brief, fills, sites=4, seed=1):
        self.board, self.brief, self.fills, self.n = board, brief, fills, sites
        self.rng = random.Random(seed)
        self.edges, _ = R.net_edges(brief)
        self.cu = R.Copper(board, brief, fills)
        self.base = R.analyze(board, brief, fills)["findings"]
        self.rows = []

    def run(self):
        self.under_traces()
        self.del_return()
        self.twins()
        return self.rows

    def _judge(self, op, board, fills, pos, net, label_nh, kinds):
        """One mutant: detected when a finding of `kinds` on `net` is at the site that the original did not have."""
        f = R.analyze(board, self.brief, fills)["findings"]
        hit = len(_at(f, pos, kinds, net)) > len(_at(self.base, pos, kinds, net))
        dv = R.dv(label_nh * 1e-9, self.edges[net]["t_r_ns"])
        here = _at(f, pos, kinds, net)
        self.rows.append(dict(op=op, net=net, at=[round(c, 2) for c in pos], label_nH=round(label_nh, 3),
                              label_dv=round(dv, 4), equivalent=dv < R.DV_INFO, detected=hit,
                              l_x_nH=max((x["l_x_nH"] for x in here), default=None),
                              kind=here[0]["kind"] if here else None))

    def sites(self):
        """(track, mid point, unit direction, reference layer) of straight judged tracks over solid reference copper."""
        ts = [t for t in self.board.tracks if t.net in self.edges and t.mid is None and t.layer in self.cu.cu
              and math.dist(t.start, t.end) > 3.0 and self.cu.neighbors(t.layer)]
        self.rng.shuffle(ts)
        seen = set()
        for t in ts:
            ref = self.cu.neighbors(t.layer)[0][1]
            g = self.cu.layer_ref[ref]
            mid = ((t.start[0] + t.end[0]) / 2, (t.start[1] + t.end[1]) / 2)
            ang = math.degrees(math.atan2(t.end[1] - t.start[1], t.end[0] - t.start[0]))
            foot = self.place(box(-1.5, -SLOT[0] / 2 - 1, 1.5, SLOT[0] / 2 + 1), mid, ang)
            if t.net in seen or g.is_empty or foot.difference(g).area > 0.15 * foot.area \
                    or not g.contains(Point(mid).buffer(1.0)) or _at(self.base, mid, ("void", "hop"), r=6):
                continue
            seen.add(t.net)
            yield t, mid, ang, ref

    @staticmethod
    def place(g, pos, ang):
        return affinity.translate(affinity.rotate(g, ang, origin=(0, 0)), *pos)

    @staticmethod
    def row(d, shift=0.0):
        n, p = ROW["n"], ROW["pitch"]
        return unary_union([Point(0, (i - (n - 1) / 2) * p + shift).buffer(d / 2) for i in range(n)])

    def under_traces(self):
        for k, (t, mid, ang, ref) in enumerate(self.sites()):
            if k >= self.n:
                break
            # an even row centred on the trace has a web under it; shifted half a pitch, an antipad
            shapes = dict(slot=(box(-SLOT[1] / 2, -SLOT[0] / 2, SLOT[1] / 2, SLOT[0] / 2), slot_nh(*SLOT)),
                          antipad_row=(self.row(MERGED, ROW["pitch"] / 2), slot_nh(ROW["n"] * ROW["pitch"], ROW["pitch"])),
                          foreign=(box(-FOREIGN[1] / 2, -FOREIGN[0] / 2, FOREIGN[1] / 2, FOREIGN[0] / 2), slot_nh(*FOREIGN)))
            h = self.cu.neighbors(t.layer)[0][0]
            behind = self.cu.nearest_ref(t.layer, Point(mid), skip=ref)
            for op, (g, nh) in shapes.items():
                across, along = g.bounds[3] - g.bounds[1], g.bounds[2] - g.bounds[0]
                if behind:
                    nh = 1e9 * R.backed_slot_l(nh * 1e-9, across / 2, across / 2, self.cu.planes_between(ref, behind[1]))
                nh = 1e9 * R._parallel(nh * 1e-9, R.aperture_l(across, along, h))
                self._judge(op, self.board, cut(self.fills, ref, self.place(g, mid, ang)), mid, t.net, nh, ("void", "hop"))
            self._twin("webbed_row", self.board, cut(self.fills, ref, self.place(self.row(WEBBED), mid, ang)))
            a, b = copy.copy(t), copy.copy(t)
            a.end = b.start = mid
            b.uuid = f"{t.uuid}-2"
            self._twin("split_track", with_(self.board, tracks=[x for x in self.board.tracks if x is not t] + [a, b]),
                       self.fills)

    def del_return(self):
        """Delete every return via (and only vias: a through pad stays) that serves a layer change of a judged net."""
        by_net = {}
        for o in self.board.vias:
            by_net.setdefault(o.net, []).append(o)
        done = 0
        bad = {f.get("via") for f in self.base}
        vs = [v for v in self.board.vias if v.net in self.edges and v.uuid not in bad]
        self.rng.shuffle(vs)
        for v in vs:
            if done >= self.n:
                break
            refs = self.refs_of(v)
            if len(refs) != 2 or refs[0][1] != refs[1][1] or refs[0][0] == refs[1][0]:
                continue
            (la, net), (lb, _) = refs
            t, r = self.cu.planes_between(la, lb), v.size / 2
            reach = R.return_within_mm(t, r, max(self.edges[v.net]["t_r_ns"], 1e-3)) if t < 5 else R.RETURN_MM[1]
            gone = [o for o in by_net.get(net, ()) if math.dist((o.x, o.y), (v.x, v.y)) <= max(reach, 3.0)]
            left = [math.dist((o.x, o.y), (v.x, v.y)) for o in by_net.get(net, ()) if o not in gone
                    and la in o.layers and lb in o.layers]
            left += [math.dist((p.x, p.y), (v.x, v.y)) for f in self.board.footprints for p in f.pads
                     if p.net == net and p.kind == "thru_hole" and la in p.layers and lb in p.layers]
            if not gone:
                continue
            nh = R.plane_pair_l(t, min(left, default=R.RAY_MM), r) * 1e9
            self._judge("del_return", with_(self.board, vias=[o for o in self.board.vias if o not in gone]), self.fills,
                        (v.x, v.y), v.net, nh, ("return_via",))
            done += 1

    def refs_of(self, v):
        used = {t.layer for t in self.board.tracks if t.net == v.net
                and min(math.dist(t.start, (v.x, v.y)), math.dist(t.end, (v.x, v.y))) <= v.size / 2 + 1e-3}
        out = []
        for ly in sorted((u for u in used if u in self.cu.cu), key=self.cu.cu.index):
            nb = self.cu.neighbors(ly)
            net = self.cu.ref_net_at(nb[0][1], Point(v.x, v.y).buffer(v.size / 2 + R.VIA_REACH_MM)) if nb else None
            if net:
                out.append((nb[0][1], net))
        return out

    def _twin(self, op, board, fills):
        got = R.analyze(board, self.brief, fills)["findings"]

        def n(fs):
            return sum(1 for f in fs if f["severity"] == "warn"), len({(f["kind"], f["net"]) for f in fs})
        self.rows.append(dict(op=op, twin=True, false_alarm=n(got) != n(self.base)))

    def twins(self):
        judged = {}
        for t in self.board.tracks:
            if t.net in self.edges:
                judged.setdefault(t.layer, []).append(LineString([t.start, t.end]))
        done = tries = 0
        layers = [ly for ly in self.cu.cu if not self.cu.layer_ref[ly].is_empty]
        while layers and done < self.n and tries < 400:
            tries += 1
            ly = self.rng.choice(layers)
            g = self.cu.layer_ref[ly]
            x0, y0, x1, y1 = g.bounds
            pos = self.rng.uniform(x0, x1), self.rng.uniform(y0, y1)
            slot = self.place(box(-SLOT[1] / 2, -SLOT[0] / 2, SLOT[1] / 2, SLOT[0] / 2), pos, 0)
            zone = slot.buffer(2.0)
            if slot.difference(g).area > 0.15 * slot.area \
                    or any(s.intersects(zone) for s in (x for v in judged.values() for x in v)) \
                    or any(zone.contains(Point(v.x, v.y)) for v in self.board.vias if v.net in self.edges):
                continue
            self._twin("far_slot", self.board, cut(self.fills, ly, slot))
            done += 1
        gnd = sorted(self.cu.gnd)
        if self.board.vias and gnd and layers:
            p = self.cu.layer_ref[layers[0]].representative_point()
            v = copy.copy(self.board.vias[0])
            v.uuid, v.net, v.x, v.y, v.layers = "twin", gnd[0], p.x, p.y, list(self.cu.cu)
            self._twin("add_via", with_(self.board, vias=self.board.vias + [v]), self.fills)


def summary(rows):
    """{op: [detected, scored, equivalent]} and {twin: [false alarms, runs]}."""
    ops, twins = {}, {}
    for r in rows:
        if r.get("twin"):
            c = twins.setdefault(r["op"], [0, 0])
            c[0] += r["false_alarm"]
            c[1] += 1
        else:
            c = ops.setdefault(r["op"], [0, 0, 0])
            c[2 if r["equivalent"] else 1] += 1
            c[0] += r["detected"] and not r["equivalent"]
    return dict(mutants=ops, twins=twins)


def main(argv=None):
    import argparse
    import json
    import pickle

    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("--sites", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--fills")
    a = ap.parse_args(argv)
    b = load(a.board)
    if a.fills:
        with open(a.fills, "rb") as f:
            fills = pickle.load(f)
    else:
        from haslam.route.critical_recheck import fills_of
        fills = fills_of(a.board)
    rows = Bench(b, build(b), fills, a.sites, a.seed).run()
    print(json.dumps(dict(summary(rows), rows=rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
