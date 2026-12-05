# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Plane layer with priced cuts (SPEC `plane[=K][:hop=H][:iso=1][:merge=M][:relief=1][:ret=R][:top=keep|drop]`).

How a careful engineer lays out a 2-layer board: parts and nearly all routing on the parts' side (the routing
layer); the other side is the ground plane. A signal dips onto the plane only to hop over something, briefly, and
not under the return path of something fast or heavy.

Plane layer   grounds.plane_layer (the outer layer opposite most surface-mount pads); ground net grounds.ground_net.
              The plane is the net's pour on that layer as the board draws it (a partial pour stays partial). With
              no pour there, the whole outline is poured (a zone written by io.write).
Cut price     another net's band pays (K - 1) extra per mm inside the plane (`ground_field`), HOP per via
              (`ground_via_cost`; a hop is two vias), and the drawer's hop search K per mm (`ground_draw_cost`).
              Measured (2 seeds x 3 boards, older planner): K 3 -> 30 cuts the plane cut length 1.0-1.7x and the
              longest slot ~2.5x; signal opens moved within seed noise.
Stubs         a ground pad off the plane that no part-attached via serves gets a stub to a via in the plane
              (`ground_served`: never 'served' by a routing-layer pour alone).
Spokes        through ground pads keep their four thermal spokes on the plane clear of other nets (`ground_keep`,
              rebuilt every plan as the parts move).
Top pour      'keep' (default): the routing-layer ground pour is connected solid (pour_rules and the written zone,
              `ground_post_write`), so its pads need no spokes and cannot starve; 'drop': removed.
Price phys     `plane=phys[:rs=R][:floor=F][:dc=D]`: the flat K is replaced by what a cut breaks (`_Shadow`, `_phys`):
              floor + R x sum over other nets of tension x (1 + I / iref) / (1 + (d/h)^2) within 3h of their
              routing-layer paths (the HF return under each trace) + D x |J| / jref of the DC return (ground.solve
              every `solve` plans; its necks that would strand ground pads are closed to other nets), so a cut under
              quiet board is nearly free and one under a hot or heavy net's return costs that net's mm. iso=1 is on.
              The drawer's per-layer hop price: 1 + floor + R x the median price under a trace (or `draw`).
Options (opt-in; none of them helped clearly in the measured arms):
  iso=1       cuts that leave a fill piece holding ground off the main plane are searched again (`ground_dirty`) and
              their place priced ISO_PEN per mm (decays 0.8 per plan);
  merge=M     M per mm near another net's hop on the plane (two hops merging into one long slot);
  relief=1    the price falls toward RELIEF_FLOOR near routing-layer gaps that were overfull in the last plan, and the
              RELIEF_N worst bands through them are searched again;
  ret=R       R per mm under the routing-layer paths of fast (tension >= 3) and heavy (per ampere) nets, Gaussian
              RET_SIGMA wide (the return current's spread under its trace).
"""
from __future__ import annotations

import re

import numpy as np
import shapely
from shapely.geometry import LineString, Point

from ..model import ALL

DEFAULTS = dict(k=30.0, hop=10.0, top="keep", spokes=1.0, iso=0.0, iso_pen=100.0, merge=0.0, relief=0.0,
                relief_r=2.0, relief_floor=1.5, relief_n=8.0, ret=0.0, ret_i=1.0, ret_sigma=1.2,
                price="flat", rs=1.0, floor=0.5, dc=1.0, jref=0.05, iref=1.0, solve=1.0, draw=0.0)
PHYS = dict(iso=1.0)      # 'plane=phys' turns these on too (an isolated ground piece is never worth a cut)


def _seg_field(segs, w, sigma, xs, ys, kernel="gauss"):
    """Sum over segments of w * exp(-d^2 / 2 sigma^2) at points (xs, ys); kernel 'lorentz': w / (1 + (d / sigma)^2)
    for d < 3 sigma, else 0."""
    out = np.zeros(len(xs))
    if not len(segs) or not len(xs):
        return out
    s2 = 2.0 * sigma * sigma
    P = np.stack([xs, ys], 1)
    for k0 in range(0, len(segs), 64):
        S = segs[k0:k0 + 64]
        A, B = S[:, :2], S[:, 2:]
        AB = B - A
        L2 = np.maximum((AB ** 2).sum(1), 1e-12)
        t = np.clip(((P[:, None, :] - A[None]) * AB[None]).sum(2) / L2[None], 0, 1)
        Q = A[None] + t[..., None] * AB[None]
        d2 = ((P[:, None, :] - Q) ** 2).sum(2)
        if kernel == "lorentz":
            k = np.where(d2 < 9.0 * sigma * sigma, 1.0 / (1.0 + d2 / (sigma * sigma)), 0.0)
        else:
            k = np.exp(-d2 / s2)
        out += (k * w[k0:k0 + 64][None]).sum(1)
    return out


def _plane_segs(prev, plane, G):
    """[(band index, net, width, (x0, y0, x1, y1))] of other nets' planned legs on the plane layer."""
    out = []
    for i, b in enumerate(prev.bands if prev is not None else []):
        if b.net == G or not b.routed:
            continue
        for L, pts in b.path:
            if L != plane or len(pts) < 2:
                continue
            a = np.asarray(pts, float)
            for k in range(len(a) - 1):
                out.append((i, b.net, b.width, (*a[k], *a[k + 1])))
    return out


def _blocks(text, head="\t(zone"):
    """(start, end) of every top-level s-expression starting with `head` at a line start."""
    out = []
    i = 0
    while True:
        i = text.find("\n" + head, i)
        if i < 0:
            return out
        s = i + 1
        depth, j, instr = 0, s, False
        while j < len(text):
            ch = text[j]
            if ch == '"' and text[j - 1] != "\\":
                instr = not instr
            elif not instr:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        break
            j += 1
        out.append((s, j + 1))
        i = j


def zones_edit(dst, net, layers, mode):
    """Edit the written board: board zones of `net` on `layers` dropped (mode 'drop') or connected solid ('solid');
    the engine's own zones (named elastic:...) stay. Returns the number edited."""
    with open(dst) as f:
        text = f.read()
    edits = []
    for s, e in _blocks(text):
        z = text[s:e]
        if f'(net "{net}")' not in z and not re.search(rf'\(net \d+ "{re.escape(net)}"\)', z):
            continue
        lay = re.search(r'\(layers? ((?:"[^"]+"\s*)+)\)', z)
        zl = re.findall(r'"([^"]+)"', lay.group(1)) if lay else []
        if not zl or not all(L in layers for L in zl) or "elastic:" in z:
            continue
        if mode == "drop":
            edits.append((s, e, ""))
        else:
            z2 = re.sub(r"\(connect_pads(\s+(?:yes|no|thru_hole_only))?", "(connect_pads yes", z, count=1)
            edits.append((s, e, z2))
    for s, e, new in sorted(edits, reverse=True):
        text = text[:s] + new + text[e:]
    with open(dst, "w") as f:
        f.write(text)
    return len(edits)


class _ReturnField:
    """Extra per-mm price on the plane under the return paths of fast and heavy nets (the previous plan's paths
    on the routing layers, else straight pad-to-pad tree edges), Gaussian across."""

    def __init__(self, design, G, plane, p):
        self.d, self.G, self.plane, self.p = design, G, plane, p
        self.segs, self.w = np.zeros((0, 4)), np.zeros(0)

    def weight(self, net):
        ns = self.d.nets[net]
        if net == self.G or ns.plane:
            return 0.0
        return (1.0 if ns.tension >= 3 else 0.0) + self.p["ret_i"] * float(ns.current or 0.0)

    def update(self, prev):
        segs, ws = [], []
        if prev is not None and prev.bands:
            for b in prev.bands:
                w = self.weight(b.net)
                if w <= 0 or not b.routed:
                    continue
                for L, pts in b.path:
                    if L == self.plane or len(pts) < 2:
                        continue
                    a = np.asarray(pts, float)
                    for k in range(len(a) - 1):
                        segs.append((*a[k], *a[k + 1]))
                        ws.append(w)
        else:
            from ..plan import _bonded_groups, _tree
            for name, ns in self.d.nets.items():
                w = self.weight(name)
                if w <= 0 or len(ns.pins) < 2:
                    continue
                conns = []
                _tree(self.d, name, _bonded_groups(self.d, list(ns.pins)), conns)
                for _n, a, b in conns:
                    segs.append((*self.d.pad_point(*a), *self.d.pad_point(*b)))
                    ws.append(w)
        self.segs = np.asarray(segs, float).reshape(-1, 4)
        self.w = np.asarray(ws, float)

    def __call__(self, xs, ys):
        return _seg_field(self.segs, self.w, self.p["ret_sigma"], xs, ys)


class _Shadow:
    """price=phys: the high-frequency return of every other net's routing-layer path in the plane under it, as a
    per-mm price. A trace at height h over a plane returns in a strip I h / (pi (h^2 + d^2)) (the filament
    image; ground.py and fields-si-emi.md section 1), so the price at distance d is t_n / (1 + (d/h)^2) (peak 1 per
    unit weight, cut off at 3h, where ~80 % of the return has been counted), summed over nets. Weight t_n: the net's
    tension (the engine's own currency for one mm of that net) x (1 + its current / iref): a cut across the strip
    makes the return detour round the slot, and the inductance it adds (~ that of the detour's length) is paid at
    that net's price; a heavy net's di/dt scales with its current. Paths: the previous plan's bands off the plane
    layer, else straight pad-to-pad tree edges."""

    def __init__(self, design, G, plane, p):
        from ..ground import _layer_gap
        self.d, self.G, self.plane, self.p = design, G, plane, p
        self.h = _layer_gap(design)
        self.segs, self.w = np.zeros((0, 4)), np.zeros(0)
        self.typical = 0.0

    def weight(self, net):
        ns = self.d.nets[net]
        if net == self.G or ns.plane:
            return 0.0
        return float(ns.tension) * (1.0 + float(ns.current or 0.0) / max(self.p["iref"], 1e-9))

    def update(self, prev):
        segs, ws = [], []
        if prev is not None and prev.bands:
            for b in prev.bands:
                w = self.weight(b.net)
                if w <= 0 or not b.routed:
                    continue
                for L, pts in b.path:
                    if L == self.plane or len(pts) < 2:
                        continue
                    a = np.asarray(pts, float)
                    for k in range(len(a) - 1):
                        segs.append((*a[k], *a[k + 1]))
                        ws.append(w)
        else:
            from ..plan import _bonded_groups, _tree
            for name, ns in self.d.nets.items():
                w = self.weight(name)
                if w <= 0 or len(ns.pins) < 2:
                    continue
                conns = []
                _tree(self.d, name, _bonded_groups(self.d, list(ns.pins)), conns)
                for _n, a, b in conns:
                    segs.append((*self.d.pad_point(*a), *self.d.pad_point(*b)))
                    ws.append(w)
        self.segs = np.asarray(segs, float).reshape(-1, 4)
        self.w = np.asarray(ws, float)
        # the price directly under a typical trace (median over segment midpoints): the drawer's hop price
        if len(self.segs):
            mid = 0.5 * (self.segs[:, :2] + self.segs[:, 2:])
            self.typical = float(np.median(self(mid[:, 0], mid[:, 1])))

    def __call__(self, xs, ys):
        return _seg_field(self.segs, self.w, self.h, xs, ys, kernel="lorentz")


class Plane:
    name = "plane"

    def __init__(self, design, value, opts):
        p = dict(DEFAULTS)
        if value is not None and str(value).lower() == "phys":
            p["price"] = "phys"
            p.update(PHYS)
        elif value is not None:
            p["k"] = float(value)
        for k, v in opts.items():
            if k not in p:
                raise ValueError(f"plane: unknown option {k!r} (known: {', '.join(DEFAULTS)})")
            p[k] = v if isinstance(DEFAULTS[k], str) else float(v)
        self.p = p
        self.via_cost = p["hop"]
        self.state = dict(relief=(np.zeros((0, 2)), np.zeros(0)), merge=np.zeros((0, 4)), iso=np.zeros((0, 4)),
                          iso_w=np.zeros(0), keep=[], dirty=set(), iso_rounds=[])

    # -- set-up --------------------------------------------------------------------------------------------
    def setup(self, design):
        from . import ground_net, plane_layer
        p = self.p
        self.layer, self.G = plane_layer(design), ground_net(design)
        G, plane = self.G, self.layer
        rep = dict(layer=plane, net=G, k=p["k"], hop=p["hop"])
        if G is None:
            self.layer = None
            rep["note"] = "no ground net: nothing set"
            return rep
        self.nets = {G}
        design.nets[G].plane = True
        routing = [L for L in design.layers if L != plane]
        pours = list(getattr(design, "pours", None) or [])
        design.pour_rules = dict(getattr(design, "pour_rules", None) or {})
        self._zones = []
        if not any(n == G and L == plane for n, L, _g in pours):
            pours.append((G, plane, design.outline))
            self._zones = [(G, plane, [list(design.outline.exterior.coords)[:-1]], "elastic:ground-plane", 0,
                            design.min_width, {})]
            design.pour_rules[(G, plane)] = dict(name="elastic:ground-plane", clearance=0.0, min_thickness=0.25,
                                                 connect="thermal", priority=0)
            rep["plane_added"] = True
        design.plane_layers = {L: n for L, n in design.plane_layers.items() if L == plane or n != G}
        design.plane_layers[plane] = G
        top = sorted({L for n, L, _g in pours if n == G and L in routing})
        if p["top"] == "drop":
            pours = [(n, L, g) for n, L, g in pours if not (n == G and L in routing)]
            for L in routing:
                design.pour_rules.pop((G, L), None)
        else:
            for L in top:
                r = design.pour_rules.get((G, L))
                if r is not None:
                    design.pour_rules[(G, L)] = dict(r, connect="solid")
        design.pours = pours
        self._top = (tuple(top), "drop" if p["top"] == "drop" else "solid")
        self.area = shapely.union_all([g for n, L, g in pours if n == G and L == plane])
        shapely.prepare(self.area)
        self.ret = _ReturnField(design, G, plane, p)
        self.shadow = _Shadow(design, G, plane, p) if p["price"] == "phys" else None
        self.sheet, self.n_up = None, 0
        rep.update(plane_share=round(self.area.area / max(design.outline.area, 1e-9), 3), top_pour=list(top),
                   top_mode=self._top[1])
        return rep

    # -- hooks ---------------------------------------------------------------------------------------------
    def served(self, design, bi, pi):
        if self.layer is None:
            return None
        b = design.bodies[bi]
        pad = b.pads[pi]
        if pad.net != self.G or pad.through or self.layer in design.pad_layers(b, pad):
            return None            # on the plane layer: the engine's own test (over the pour or not)
        return [self.layer]        # a stub to a via in the plane

    def field(self, layer, xs, ys):
        xs, ys = np.asarray(xs, float).reshape(-1), np.asarray(ys, float).reshape(-1)
        if self.layer is None or layer != self.layer:
            return None
        p, st = self.p, self.state
        inside = shapely.contains_xy(self.area, xs, ys)
        if self.shadow is not None:
            f = self._phys(xs, ys)
        else:
            f = np.full(len(xs), p["k"] - 1.0)
        rp, rw = st["relief"]
        if p["relief"] > 0 and len(rp):
            rel = np.minimum(1.0, p["relief"] * _seg_field(np.hstack([rp, rp]), rw, p["relief_r"], xs, ys))
            f = (1 - rel) * f + rel * (p["relief_floor"] - 1.0)
        if p["ret"] > 0:
            f = f + p["ret"] * self.ret(xs, ys)
        if p["merge"] > 0 and len(st["merge"]):
            f = f + p["merge"] * _seg_field(st["merge"], np.ones(len(st["merge"])), 0.8, xs, ys)
        if p["iso"] and len(st["iso"]):
            f = f + p["iso_pen"] * _seg_field(st["iso"], st["iso_w"], 0.6, xs, ys)
        return np.where(inside, f, 0.0)

    def draw_cost(self, net, layer):
        if self.layer is None:
            return None
        if layer != self.layer or net == self.G:
            return 1.0
        if self.shadow is not None:
            # the drawer prices a hop per layer, not per point: the plan's price under a typical trace
            return self.p["draw"] if self.p["draw"] > 0 else 1.0 + self.p["floor"] + self.p["rs"] * self.shadow.typical
        return self.p["k"]

    def _phys(self, xs, ys):
        """price=phys, extra cost per mm (over the length itself) on the plane: floor + rs x the return shadow of
        the other nets above (`_Shadow`) + dc x the DC return current density there (ground.solve, |J| / jref,
        capped at 3)."""
        p = self.p
        f = p["floor"] + p["rs"] * self.shadow(xs, ys)
        st = self.sheet
        if p["dc"] > 0 and st is not None:
            for fi, F in enumerate(st.fills):
                J = st.J.get(fi)
                if F.layer != self.layer or F.net != self.G or J is None or F.tree is None or not len(J):
                    continue
                pts = shapely.points(np.stack([xs, ys], axis=1))
                qi, ti = F.tree.query_nearest(pts, max_distance=1.0, all_matches=False)
                add = np.zeros(len(xs))
                np.maximum.at(add, qi, np.minimum(J[ti] / p["jref"], 3.0))
                f = f + p["dc"] * add
        return f

    def keep(self, design):
        return self.state["keep"]

    def dirty(self, design):
        return self.state["dirty"]

    def update(self, design, prev):
        if self.layer is None:
            return
        p, st = self.p, self.state
        G, plane = self.G, self.layer
        if p["ret"] > 0:
            self.ret.update(prev)
        st["keep"] = self._spoke_keep(design) if p["spokes"] else []
        if self.shadow is not None:
            self.shadow.update(prev)
            self.n_up += 1
            if prev is not None and p["solve"] > 0 and (self.n_up - 1) % max(1, int(p["solve"])) == 0:
                from .. import ground
                try:
                    self.sheet = ground.solve(design, prev)
                except Exception as e:      # noqa: BLE001 - a price, never a failure
                    self.sheet_error = f"{type(e).__name__}: {e}"
            if self.sheet is not None:
                # necks of the sheet whose cut would strand ground pads: closed to other nets (hard rule)
                st["keep"] = st["keep"] + [(L, g) for L, g in self.sheet.keep if L == plane]
        st["dirty"] = set()
        if prev is None:
            return
        if p["relief"] > 0:
            pts, w = [], []
            for q in prev.portals:
                if q.layer != plane and q.over > 1e-6:
                    pts.append(((q.a[0] + q.b[0]) / 2, (q.a[1] + q.b[1]) / 2))
                    w.append(q.over)
            st["relief"] = (np.asarray(pts, float).reshape(-1, 2), np.asarray(w, float))
            hurt = []
            for b in prev.bands:
                if b.net != G and b.routed:
                    o = sum(prev.portals[q].over for L, ps in b.legs if L != plane for q in ps)
                    if o > 1e-6:
                        hurt.append((-o, b.net, tuple(b.a), tuple(b.b)))
            st["dirty"] |= {h[1:] for h in sorted(hurt)[:int(p["relief_n"])]}
        segs = _plane_segs(prev, plane, G) if (p["merge"] > 0 or p["iso"]) else []
        if p["merge"] > 0:
            st["merge"] = np.asarray([s_[3] for s_ in segs], float).reshape(-1, 4)
        if p["iso"]:
            bands, cut, n = self._isolated_cuts(design, prev, segs)
            st["iso_rounds"].append(n)
            st["dirty"] |= {(prev.bands[i].net, tuple(prev.bands[i].a), tuple(prev.bands[i].b)) for i in bands}
            old_w = st["iso_w"] * 0.8
            keep = old_w > 0.05
            new_ = np.asarray(cut, float).reshape(-1, 4)
            st["iso"] = np.concatenate([st["iso"][keep], new_])
            st["iso_w"] = np.concatenate([old_w[keep], np.full(len(new_), 1.0)])

    def zones(self, design):
        return list(getattr(self, "_zones", []))

    def post_write(self, dst):
        if self.layer is None or not self._top[0]:
            return 0
        return zones_edit(dst, self.G, self._top[0], self._top[1])

    def report(self, design):
        if self.layer is None:
            return dict(note="no ground net")
        out = dict(layer=self.layer, net=self.G, k=self.p["k"], hop=self.p["hop"], price=self.p["price"],
                   iso_rounds=self.state["iso_rounds"][-5:] if self.p["iso"] else None)
        if self.shadow is not None:
            out.update(rs=self.p["rs"], floor=self.p["floor"], dc=self.p["dc"], typical=round(self.shadow.typical, 2),
                       draw=round(self.draw_cost("", self.layer), 2), sheet_error=getattr(self, "sheet_error", None),
                       necks_kept=len(self.sheet.keep) if self.sheet is not None else None)
        return out

    # -- helpers -------------------------------------------------------------------------------------------
    def _spoke_keep(self, design):
        """Thermal spokes of through ground pads on the plane, as keep-clear rectangles [(layer, polygon)]."""
        from .. import realise
        return [(self.layer, r.buffer(0.05)) for e in realise._spokes(design).get(self.layer, [])
                if e["net"] == self.G for r in e["rects"]]

    def _isolated_cuts(self, design, prev, segs):
        """Plane fill after the previous plan's cuts: the bands whose cuts border a fill piece that holds ground
        (part-attached vias, ground pads on the plane, ground stub vias) but is not the main piece. Returns (band
        indices, [segment] of their cuts next to such pieces, number of such pieces)."""
        G, plane = self.G, self.layer
        pr = (getattr(design, "pour_rules", None) or {}).get((G, plane)) or {}
        pc = max(float(pr.get("clearance") or 0.0), design.nets[G].clearance)
        mt = float(pr.get("min_thickness") or 0.25)
        cuts = [g.buffer(pc, quad_segs=2) for g, n, _bi, _pi in design.copper_on(plane) if n != G]
        for _i, _n, w, (x0, y0, x1, y1) in segs:
            cuts.append(LineString([(x0, y0), (x1, y1)]).buffer(w / 2 + pc, quad_segs=2))
        for b in prev.bands:
            if b.net != G:
                cuts += [Point(v.x, v.y).buffer(v.size / 2 + pc, quad_segs=2) for v in b.vias]
        area = self.area.intersection(design.outline.buffer(-design.edge_clearance, join_style="mitre"))
        fill = area.difference(shapely.union_all(cuts)) if cuts else area
        fill = fill.buffer(-mt / 2, join_style="mitre").buffer(mt / 2, join_style="mitre")
        pieces = [q for q in getattr(fill, "geoms", [fill]) if q.area > 0.01]
        if len(pieces) < 2:
            return set(), [], 0
        nodes = []
        for b in design.bodies:
            nodes += [b.place(c.shape) for c in b.copper if c.net == G and ALL in c.layers]
            nodes += [b.place(q.shape) for q in b.pads if q.net == G and plane in design.pad_layers(b, q)]
        for b in prev.bands:
            if b.net == G:
                nodes += [Point(v.x, v.y).buffer(v.size / 2) for v in b.vias]
        main = max(pieces, key=lambda q: q.area)
        bad = [q for q in pieces if q is not main and any(q.intersects(nd) for nd in nodes)]
        if not bad:
            return set(), [], 0
        badu = shapely.union_all(bad)
        bands, out = set(), []
        for i, _n, w, (x0, y0, x1, y1) in segs:
            if LineString([(x0, y0), (x1, y1)]).distance(badu) < w / 2 + pc + mt + 0.05:
                bands.add(i)
                out.append((x0, y0, x1, y1))
        return bands, out, len(bad)


def make(design, name, value, opts):
    return Plane(design, value, opts)
