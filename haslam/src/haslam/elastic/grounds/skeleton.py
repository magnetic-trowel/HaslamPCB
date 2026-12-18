# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ground skeleton (SPEC `skeleton[=VARIANT]`, default hyb+thin+guard): the ground net planned as real bands, so
its connectivity never rests on a pour's fill; the pour stays on the board as bonus copper that lowers impedance.

Variant flags ('+'-joined):
    tree     the ground net as an ordinary net (the planner's own spanning tree over its pads)
    rfs      return follows supply: a tree over the ground pad groups in which each part's ground joins the ground of
             the part that feeds it (the source of the rail it draws from, by the DC plan), a decoupling capacitor
             the ground of the IC it decouples, any other part the ground of the circuit it shares a net with; the
             components left are joined by Prim. Rooted at the source return. Each edge is sized by the return
             current of its subtree (power_copper.current_need) and carries a tension: decoupling branches HOT,
             current trunks 1, rest 0.3
    mst      the shortest tree instead (Prim over the pad groups, a part's own pins first, source returns joined),
             with the same current widths and tensions as rfs
    hyb      rfs for power parts only (more than 2 TRUNK_AMPS through their pads: their return to their feeder or the
             source return); everything else the shortest tree
    ring     close the cheapest loops (pairs of pad groups close in space, far apart along the tree)
    guard    loops placed where they protect the most pads from a single cut (greedy, about GUARD_SHARE of the
             groups); guard2: twice as many
    thin     branches (return current <= TRUNK_AMPS) at THIN width; only the trunk is wide
    classw   floor every edge's width at the net's own class width (default: the Default class, plus current)
    first / last   ground bands planned and drawn before / after every other band (default: the width order)

Hooks (haslam.elastic.grounds): `ground_tree` replaces the ground net's spanning tree; `ground_band` gives each
skeleton edge its width, tension and rank. Set-up clears the ground net's `plane` flag (planned as bands).

Measured (6 runs, 3 boards x 2 seeds, older planner): hyb+thin+guard took KiCad ground opens 27 -> 1 and starved
thermals 8 -> 3, signal opens 19 -> 23 (within seed noise), about +0.7 m of track and +40 vias per board; it needs
about 1.5x the time budget for signals to match. Variants measured and not kept here (they need engine hooks of
their own): 'pair' (ground cheaper under rail paths), 'layer' (ground priced up on the busy layer), 'partial'
(bands only to pads the pour fails): none helped.
"""
from __future__ import annotations

import math

import numpy as np

HOT, TRUNK, SUPPLY = 3.0, 1.0, 0.3
DEFAULT = "hyb+thin+guard"
TRUNK_AMPS = 0.1       # an edge carrying more return current than this is trunk
RING_SHARE = 0.15      # loops closed per pad group at most
RING_REACH = 10.0      # mm: a loop-closing band spans at most this
RING_GAIN = 3.0        # ... and saves at least this times its own length along the tree


THIN = 0.15            # mm: branch width with 'thin' (never under the board's minimum track)
GUARD_SHARE = 0.10     # 'guard': loops per pad group at most
GUARD_REACH = 20.0     # mm: longest loop-closing band
GUARD_MIN = 0.1        # pads protected per mm of loop band below which no more loops are added


def _ground_net(design):
    nets = set(design.plane_layers.values()) | {n for n, s in design.nets.items() if s.plane}
    if not nets:
        nets = {n for n in design.nets if n.upper() in ("GND", "GROUND", "0V", "VSS")}
    return nets


def _injections(design, notes):
    """{(body, pad): A} of the DC plan, positive into the copper; {} when unknown. io.load keeps the plan's per-pad
    currents (design.pad_currents); else it is built here."""
    pc = getattr(design, "pad_currents", None)
    if pc:
        inj = pc
    else:
        inj = _plan_injections(design, notes)
    tok = {}
    for bi, b in enumerate(design.bodies):
        for pi, p in enumerate(b.pads):
            if p.net:
                tok.setdefault(f"{p.ref}.{p.number}", []).append((bi, pi))
    out = {}
    for t, a in inj.items():
        ks = tok.get(t) or []
        for k in ks:
            out[k] = out.get(k, 0.0) + a / len(ks)
    return out


def _plan_injections(design, notes):
    try:
        from haslam.board.kicad_file import load as load_board
        from haslam.excite import dc as DC
        from haslam.excite.beliefs import board_facts
        from haslam.route import power_copper as PC
        board = load_board(design.source, rules=True)
        facts = board_facts(PC._operating(design.source), design.source)
        return DC.planned_injections(board, facts) or {}
    except Exception as e:      # noqa: BLE001 - no plan: geometry only
        notes.append(f"skeleton: no DC plan ({type(e).__name__}); structure by netlist only")
        return {}


class Skeleton:
    def __init__(self, design, variant):
        self.flags = set(variant.split("+"))
        self.nets = _ground_net(design)
        self.edge = {}           # (net, a, b) -> dict(width, tension, kind, amps)
        notes = getattr(design, "notes", [])
        self.inj = _injections(design, notes) if self.flags & {"rfs", "mst", "hyb"} else {}
        self.report = dict(variant=variant, nets=sorted(self.nets))
        self.base = self._class_widths(design)

    def _class_widths(self, design):
        """{net: its net class's track width} (the net's width in the Design is current-sized for the whole net; a
        skeleton edge is sized by its own current over the class width)."""
        out = {n: design.nets[n].width for n in self.nets if n in design.nets}
        try:
            from haslam.board.kicad_file import load as load_board
            board = load_board(design.source, rules=True)
            ncs = board.rules.netclasses if board.rules else {}
            for n in out:
                bn = board.nets.get(n)
                # the net's class sizes the whole net for its total current; a skeleton edge carries only its
                # subtree's return current, so the floor is the Default class unless 'classw' asks for the net's
                cls = (bn.netclass if bn else "Default") if "classw" in self.flags else "Default"
                nc = ncs.get(cls) or ncs.get("Default")
                w = getattr(nc, "track_width", None) if nc is not None else None
                if w:
                    # never under the net's resolved minimum width (haslam.route.legal_via: custom rules too)
                    from haslam.route.legal_via import BoardVias
                    out[n] = max(float(w), design.min_width, BoardVias.of(board, design.source).track(n)[1])
        except Exception:       # noqa: BLE001 - the net's own width
            pass
        return out

    # ---- hooks ---------------------------------------------------------------------------------------------
    def rank(self, band):
        if band.net in self.nets:
            return 0 if "first" in self.flags else 2 if "last" in self.flags else 1
        return 1

    def shape(self, design, bands):
        for bd in bands:
            e = self.edge.get((bd.net, tuple(bd.a), tuple(bd.b)))
            if e is None:
                if "partial" in self.flags and bd.net in self.nets:
                    bd.width = self.base.get(bd.net, bd.width)     # a band to a pad the pour may not reach
                continue
            bd.width = e["width"]
            bd.tension = e["tension"]

    def connect(self, design, name, groups, out):
        from ..plan import _tree
        if not self.flags & {"rfs", "mst", "hyb"}:
            _tree(design, name, groups, out)
            return
        edges = self._rfs(design, name, groups)
        if "ring" in self.flags:
            edges += self._ring(design, name, groups, edges)
        if self.flags & {"guard", "guard2"}:
            edges += self._guard(design, name, groups, edges)
        for a, b, info in edges:
            out.append((name, a, b))
            self.edge[(name, tuple(a), tuple(b))] = info

    # ---- structure -----------------------------------------------------------------------------------------
    def _rfs(self, design, name, groups):
        """[(pad a, pad b, info)] of the return-follows-supply tree over `groups` (lists of (body, pad))."""
        inj = self.inj
        G = len(groups)
        gof = {p: g for g, gr in enumerate(groups) for p in gr}
        pts = [np.array([design.pad_point(*p) for p in gr]) for gr in groups]
        parts = {}                                   # body -> [group]
        for g, gr in enumerate(groups):
            for bi, _pi in gr:
                parts.setdefault(bi, set()).add(g)
        gamp = np.array([sum(inj.get(p, 0.0) for p in gr) for gr in groups])
        # root: the group taking the most current back (the source return), else a connector's ground
        if (gamp < -1e-9).any():
            root = int(np.argmin(gamp))
        else:
            con = [g for g, gr in enumerate(groups) if any(design.bodies[b].name.upper().startswith("J")
                                                            for b, _ in gr)]
            root = con[0] if con else max(range(G), key=lambda g: len(groups[g]))
        self._root = root
        # nets per body (non-ground), and per net the bodies on it with their injection
        bnets, on_net = {}, {}
        for n, spec in design.nets.items():
            if n in self.nets:
                continue
            for bi, pi in spec.pins:
                bnets.setdefault(bi, set()).add(n)
                on_net.setdefault(n, {}).setdefault(bi, 0.0)
                on_net[n][bi] += inj.get((bi, pi), 0.0)

        def gdist(ga, gb):
            d = np.linalg.norm(pts[ga][:, None, :] - pts[gb][None, :, :], axis=2)
            i, j = np.unravel_index(np.argmin(d), d.shape)
            return float(d[i, j]), groups[ga][i], groups[gb][j]

        def bdist(ba, bb):
            return min((gdist(x, y) for x in parts[ba] for y in parts[bb]), key=lambda t: t[0])

        def npads(bi):
            return len(design.bodies[bi].pads)

        def feeder(bi):
            """The part that feeds bi's main supply: the source of the rail bi draws most from (None if none)."""
            best = None
            for n in bnets.get(bi, ()):
                a = on_net[n].get(bi, 0.0)
                if a < -1e-9:
                    src = max(on_net[n], key=on_net[n].get)
                    if src != bi and on_net[n][src] > 1e-9 and (best is None or a < best[0]):
                        best = (a, src)
            return best[1] if best else None

        def power(bi):
            return sum(abs(inj.get((bi, pi), 0.0)) for pi in range(len(design.bodies[bi].pads))) > 2 * TRUNK_AMPS

        # source returns: bodies whose ground pads take current back out of the copper
        returns = sorted({b for g in range(G) if gamp[g] < -TRUNK_AMPS for b, _ in groups[g]})
        parent = {}                                  # body -> (parent body, kind)
        hyb = "hyb" in self.flags
        for bi in sorted(parts) if "mst" not in self.flags else ():
            if hyb and not power(bi):
                continue                         # 'hyb': only power parts get a planned return; the rest Prim
            # a) the source of the rail it draws most from; a source without a ground pin (a pass transistor, a
            #    fuse) hands on to its own feeder
            src, seen = feeder(bi), {bi}
            while src is not None and src not in parts and src not in seen:
                seen.add(src)
                src = feeder(src)
            best = (0.0, src) if src is not None and src in parts and src != bi else None
            if best is not None:
                parent[bi] = (best[1], "supply")
                continue
            # a power part fed from nowhere the plan names (a converter after a lumped inductor or switch): its
            # return goes straight to the nearest source return, not through some neighbour's local ground
            if power(bi) and returns and bi not in returns:
                parent[bi] = (min(returns, key=lambda c: bdist(bi, c)[0]), "supply")
                continue
            # b) a decoupling/two-terminal part: the nearest IC on its other net; c) any part sharing a net
            cands = []
            for n in bnets.get(bi, ()):
                for bj in on_net[n]:
                    if bj != bi and bj in parts:
                        cands.append(bj)
            if cands:
                ics = [c for c in cands if npads(c) >= 3] or cands
                bj = min(set(ics), key=lambda c: bdist(bi, c)[0])
                kind = "decap" if npads(bi) == 2 and design.bodies[bi].name.upper().startswith("C") else "local"
                parent[bi] = (bj, kind)
        # union-find over groups: inside a part first (its own ground pins), then part -> parent
        uf = list(range(G))

        def find(x):
            while uf[x] != x:
                uf[x] = uf[uf[x]]
                x = uf[x]
            return x
        edges = []
        for bi, gs in sorted(parts.items()):
            gs = sorted(gs)
            for k in range(1, len(gs)):            # Prim inside the part
                d_, a, b = min((gdist(x, gs[k]) for x in gs[:k]), key=lambda t: t[0])
                if find(gof[a]) != find(gof[b]):
                    uf[find(gof[a])] = find(gof[b])
                    edges.append((a, b, "part"))
        # the source returns form the star point: joined to each other directly, nearest first
        for k in range(1, len(returns)):
            d_, a, b = min((bdist(x, returns[k]) for x in returns[:k]), key=lambda t: t[0])
            if find(gof[a]) != find(gof[b]):
                uf[find(gof[a])] = find(gof[b])
                edges.append((a, b, "star"))
        root_body = groups[root][0][0]
        order = sorted(parent, key=lambda b: (-abs(sum(gamp[g] for g in parts[b])), b))
        for bi in order:
            if bi == root_body:
                continue
            bj, kind = parent[bi]
            d_, a, b = bdist(bi, bj)
            if find(gof[a]) != find(gof[b]):
                uf[find(gof[a])] = find(gof[b])
                edges.append((a, b, kind))
        # join what is left: Prim from the root's component over the components
        while True:
            comps = {}
            for g in range(G):
                comps.setdefault(find(g), []).append(g)
            if len(comps) < 2:
                break
            rc = find(root)
            inside = comps[rc]
            best = None
            for c, gs in comps.items():
                if c == rc:
                    continue
                for x in inside:
                    for y in gs:
                        t = gdist(x, y)
                        if best is None or t[0] < best[0]:
                            best = t
            _d, a, b = best
            uf[find(gof[a])] = find(gof[b])
            edges.append((a, b, "join"))
        # subtree currents from the root
        adj = {g: [] for g in range(G)}
        for k, (a, b, _kind) in enumerate(edges):
            adj[gof[a]].append((gof[b], k))
            adj[gof[b]].append((gof[a], k))
        amps = np.zeros(len(edges))
        seen, stack, post = {root}, [(root, -1)], []
        while stack:
            g, ek = stack.pop()
            post.append((g, ek))
            for h, k in adj[g]:
                if h not in seen:
                    seen.add(h)
                    stack.append((h, k))
        sub = gamp.copy()
        for g, ek in reversed(post):
            if ek >= 0:
                amps[ek] = abs(sub[g])
                a, b, _ = edges[ek]
                other = gof[a] if gof[b] == g else gof[b]
                sub[other] += sub[g]
        from haslam.route.power_copper import current_need
        base = self.base.get(name, design.nets[name].width)
        out = []
        for k, (a, b, kind) in enumerate(edges):
            # a part's own ground pins are joined inside it (die, exposed pad): its pin-to-pin edges stay thin
            w = max(base, current_need(float(amps[k]))) if amps[k] > 0 and kind != "part" else base
            if "thin" in self.flags and amps[k] <= TRUNK_AMPS:
                w = max(design.min_width, THIN)          # branches at a thin width; only the trunk is wide
            ten = HOT if kind == "decap" else TRUNK if amps[k] > TRUNK_AMPS else SUPPLY
            out.append((a, b, dict(width=w, tension=ten, kind=kind, amps=float(amps[k]))))
        self.report.update(groups=G, root=f"{design.bodies[groups[root][0][0]].name}", edges=len(out),
                           kinds={k: sum(1 for *_x, i in out if i["kind"] == k) for k in
                                  ("part", "supply", "decap", "local", "star", "join")},
                           max_amps=round(float(amps.max()) if len(amps) else 0.0, 3),
                           trunk_edges=sum(1 for *_x, i in out if i["tension"] == TRUNK))
        self._tree_edges = [(gof[a], gof[b]) for a, b, _ in out]
        return out

    def _ring(self, design, name, groups, edges):
        """Loop-closing edges: pairs of groups close in space, far apart along the tree."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import shortest_path
        G = len(groups)
        gof = {p: g for g, gr in enumerate(groups) for p in gr}
        pts = [np.array([design.pad_point(*p) for p in gr]) for gr in groups]
        cen = np.array([p.mean(0) for p in pts])
        r, c, v = [], [], []
        for a, b, _i in edges:
            ga, gb = gof[a], gof[b]
            dd = float(np.linalg.norm(np.array(design.pad_point(*a)) - np.array(design.pad_point(*b)))) + 0.1
            r += [ga, gb]
            c += [gb, ga]
            v += [dd, dd]
        T = coo_matrix((v, (r, c)), shape=(G, G)).tocsr()
        D = shortest_path(T, directed=False)
        cand = []
        for i in range(G):
            for j in range(i + 1, G):
                d0 = float(np.linalg.norm(cen[i] - cen[j]))
                if d0 > RING_REACH or groups[i][0][0] == groups[j][0][0]:
                    continue
                dd = np.linalg.norm(pts[i][:, None, :] - pts[j][None, :, :], axis=2)
                a, b = np.unravel_index(np.argmin(dd), dd.shape)
                d = float(dd[a, b]) + 0.1
                if D[i, j] >= RING_GAIN * d:
                    cand.append((D[i, j] - d, d, i, j, groups[i][a], groups[j][b]))
        cand.sort(key=lambda x: -x[0])
        out = []
        n_max = max(1, int(RING_SHARE * G))
        for gain, d, i, j, a, b in cand:
            if len(out) >= n_max:
                break
            if D[i, j] < RING_GAIN * d:      # an earlier loop already closed this one
                continue
            out.append((a, b, dict(width=self.base.get(name, design.nets[name].width), tension=SUPPLY, kind="ring",
                                      amps=0.0)))
            # update tree distances through the new edge
            D = np.minimum(D, np.minimum(D[:, [i]] + d + D[[j], :], D[:, [j]] + d + D[[i], :]))
        self.report["ring_edges"] = len(out)
        return out


    def _guard(self, design, name, groups, edges):
        """Loops placed where they protect the most pads: each candidate band (u, v) covers the tree edges on the
        cycle it closes; a tree edge covered stops being a single point of failure for the pads behind it. Greedy on
        newly protected pads per mm of band; at most GUARD_SHARE of the groups, none under GUARD_MIN pads/mm."""
        G = len(groups)
        gof = {p: g for g, gr in enumerate(groups) for p in gr}
        pts = [np.array([design.pad_point(*p) for p in gr]) for gr in groups]
        root = getattr(self, "_root", 0)
        adj = {g: [] for g in range(G)}
        for k, (a, b, _i) in enumerate(edges):
            adj[gof[a]].append((gof[b], k))
            adj[gof[b]].append((gof[a], k))
        par, pedge, depth, order = {root: None}, {root: None}, {root: 0}, [root]
        for g in order:
            for h, k in adj[g]:
                if h not in par:
                    par[h], pedge[h], depth[h] = g, k, depth[g] + 1
                    order.append(h)
        behind = {g: len(groups[g]) for g in range(G)}
        for g in reversed(order):
            if par.get(g) is not None:
                behind[par[g]] += behind[g]
        weight = {pedge[g]: behind[g] for g in order if pedge[g] is not None}

        def cycle(i, j):
            out = set()
            while i != j:
                if depth.get(i, 0) >= depth.get(j, 0):
                    out.add(pedge[i]); i = par[i]
                else:
                    out.add(pedge[j]); j = par[j]
            return out
        cand = []
        for i in range(G):
            for j in range(i + 1, G):
                if i not in par or j not in par or groups[i][0][0] == groups[j][0][0]:
                    continue
                dd = np.linalg.norm(pts[i][:, None, :] - pts[j][None, :, :], axis=2)
                a, b = np.unravel_index(np.argmin(dd), dd.shape)
                d = float(dd[a, b]) + 0.5
                if d > GUARD_REACH:
                    continue
                cand.append((d, i, j, groups[i][a], groups[j][b], cycle(i, j)))
        covered, out = set(), []
        n_max = max(1, int((2 * GUARD_SHARE if "guard2" in self.flags else GUARD_SHARE) * G))
        while len(out) < n_max and cand:
            best = max(cand, key=lambda c: sum(weight.get(e, 0) for e in c[5] - covered) / c[0])
            gain = sum(weight.get(e, 0) for e in best[5] - covered)
            if gain / best[0] < GUARD_MIN:
                break
            covered |= best[5]
            cand.remove(best)
            out.append((best[3], best[4], dict(width=self.base.get(name, design.nets[name].width), tension=SUPPLY,
                                               kind="guard", amps=0.0)))
        tot = sum(weight.values())
        self.report.update(guard_edges=len(out),
                           guard_cover=round(sum(weight[e] for e in covered if e in weight) / tot, 3) if tot else None)
        return out



class Scheme:
    """The skeleton as a grounds scheme."""
    name = "skeleton"

    def __init__(self, design, value, opts):
        self.variant = value or DEFAULT

    def setup(self, design):
        from . import ground_net
        sk = Skeleton(design, self.variant)
        g = ground_net(design)
        if not sk.nets and g:
            sk.nets = {g}
        for n in sk.nets:
            if n in design.nets:
                design.nets[n].plane = False
        self.sk, self.nets = sk, set(sk.nets)
        return dict(variant=self.variant, nets=sorted(sk.nets))

    def tree(self, design, name, groups, out):
        if name not in self.sk.nets:
            return False
        self.sk.connect(design, name, groups, out)
        return True

    def band(self, design, band):
        e = self.sk.edge.get((band.net, tuple(band.a), tuple(band.b)))
        if e is None:
            return None
        return e["width"], e["tension"], self.sk.rank(band)

    def report(self, design):
        return dict(self.sk.report)


def make(design, name, value, opts):
    return Scheme(design, value, opts)
