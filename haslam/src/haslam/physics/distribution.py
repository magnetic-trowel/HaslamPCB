# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Place term (g) distribution: the track copper a rail needs to keep its loads within their drop budget,
from where its source and loads sit (docs/ideas/physics-first/power-distribution.md §1.2-1.3, PD1).

Physics. A track of width w and length d drops R_s I d / w (R_s = rho / t, the sheet resistance). Holding drop
dV over a load path needs w >= R_s I d / dV, so the copper is d w = R_s I d^2 / dV: quadratic in distance. With
separate paths per load (the optimum: a shared trunk costs as much or more, by up to 7 % on unequal branches) the
rail needs

    A = (R_s / dV) * E,    E = sum_{s, l} I_s I_l D(s, l)^2 / I_tot      (mm^2 of copper)

over its sources s and loads l (one source: E = sum_l I_l D_l^2), D the expected routed length of the hop
(straight distance stretched by 1 + c sqrt(d), the hop detour of place-terms §2a).

Allocation. Heat alone sets a width w_f (IPC-2221 for the rail's current, at least the net class's width) that
the router draws without being asked. The rail fits its budget at that width out to the crossover length
l* = w_f dV / (R_s I_tot). The term's spend is the rms routed length D_rms = sqrt(E / I_tot) against l*:

    u = D_rms / l* = (drop the rail would have at its free width) / (its drop budget)

the evaluator's drop utilisation of a free-width rail (drop.rail). Under 1 the free width already holds the drop;
over 1 the rail needs u^2 times the free width's copper (A = w_f l* u^2), which phi's barrier prices. Linear in
distance, the pull stays steady however far over budget a placement starts (a quadratic u sent stiff rails deep
into the annealer's log tail, where the term went flat: pdist-pd1, tinyllama). Stiff rails (low V, high I: a
1 V 5 A rail has l* ~ 23 mm) are pulled hard, while a 12 V 0.5 A rail (l* ~ 0.7 m) is left out: a rail whose u
cannot reach U_MIN anywhere on the board is not built at all.

Inputs, from the evaluator's own DC plan so placement prices the flows that the physics score judges
(haslam.excite.dc.planned_injections, per net, typical point, the board's operating facts): each rail net's
pads with their injected currents (positive in). A series part (ferrite, fuse, pass FET) joins the nets on its two
sides into one chain with one budget: a load's path runs through it (chains()). Rails only: ground returns are charged on the rail by halving
its budget when the board has no ground zone (critical_rails' rail/ground split: 1 %/1 %, or 1.6 %/0.4 % over
a ground pour), switch nodes belong to their converter module, and a rail with a zone of its own that spans its source and loads is a
sheet (drop logarithmic in distance, PD2: not priced here; spanning_zones). A zone that does not span them (a partial
pour, or a joint task's inherited pour after the parts moved) carries the part of the rail that lands on it: a hop is
priced as the track copper it still needs at the placement's poses, the direct track or the tracks from its two ends to
one piece of the rail's own pour, whichever is shorter (0 when both ends sit on the same piece; TransportComp.pours).
"""
from __future__ import annotations

import math

from . import priors as PR
from .structures import txy

RHO = 1.72e-5                  # ohm mm: copper at 20 C (build.CU_RHO_OHM_MM)
R_S = RHO / 0.035               # ohm per square: 1 oz (35 um) copper (the placement term's price)
U_MIN = 0.1                    # a rail whose u stays below this over the whole board is not priced
CONF = 0.7                     # structure confidence: the plan's currents are priors unless facts state them
GROUND_SHARE = {True: 0.8, False: 0.5}   # the rail's part of the rail + ground drop budget, by ground zone present
GOOD_SHARE = 0.25              # rail_widths: a rail is widened toward its feed width until it spends this share of its
#                                drop budget (4x its drop-floor width at most): the rest of the budget is margin


class TransportComp:
    """The rail's rms routed length D_rms = sqrt(E / I) (mm), E = sum over source-to-load paths of f (sum of the path's
    hop lengths D)^2. A path runs from a rail's source through any series parts (ferrite, fuse, pass FET) to a load;
    f is the current it carries (each net's loads share its sources' current in proportion, so sum f = I), and
    D = d (1 + c sqrt d) is the routed length estimate of a hop. One source and one net: E = sum_l I_l D_l^2."""

    kern = None

    def __init__(self, hops, paths, c_detour, pours=None):
        self.hops = list(hops)          # [(Term, Term)]
        self.paths = [(float(f), tuple(ix)) for f, ix in paths]   # [(A, hop indices)]
        self.c = float(c_detour)
        self.i_tot = sum(f for f, _ in self.paths)
        self.parts = tuple(sorted({t.i for h in self.hops for t in h}))
        # {net: array of the net's own pour pieces (zone outlines)}: a hop in such a net reaches the pour instead of
        # running its whole length as a track (module docstring)
        self.pours = {}
        if pours:
            import numpy as np
            import shapely
            for net, gs in pours.items():
                arr = np.array([g for g in gs if g is not None and not g.is_empty], dtype=object)
                if len(arr):
                    shapely.prepare(arr)
                    self.pours[net] = arr

    def _routed(self, d):
        return d * (1.0 + self.c * math.sqrt(d))

    def _reach(self, t, g, x, y):
        """Distances (mm) from a terminal at (x, y) to each pour piece of its net. A part that did not move keeps its
        terminals' poses, and a move is priced at its old and its new pose: each terminal remembers the answers at its
        last two poses."""
        memo = self.__dict__.setdefault('_memo', {})
        k = (t.i, t.lx, t.ly, t.net)
        seen = memo.get(k) or ()
        for hx, hy, d in seen:
            if hx == x and hy == y:
                return d
        import shapely
        d = shapely.distance(g, shapely.Point(x, y))
        memo[k] = ((x, y, d),) + tuple(seen[:1])
        return d

    def _hop(self, ta, tb, xa, ya, xb, yb):
        """Routed track length (mm) the hop needs: the direct track, or a track from each end to one piece of its
        net's pour, whichever is shorter."""
        D = self._routed(math.hypot(xa - xb, ya - yb))
        g = self.pours.get(tb.net) if self.pours else None
        if g is None or D == 0.0:
            return D
        da = self._reach(ta, g, xa, ya)
        db = self._reach(tb, g, xb, yb)
        for a, b in zip(da, db):
            D = min(D, self._routed(float(a)) + self._routed(float(b)))
        return D

    def value(self, st):
        return math.sqrt(self.energy(st) / self.i_tot) if self.i_tot > 0 else 0.0

    def energy(self, st):
        """E (A mm^2)."""
        return sum(f * L * L for (f, _), L in zip(self.paths, self.lengths(st)))

    def lengths(self, st):
        """Each path's routed length estimate (mm), in self.paths order."""
        D = []
        for ta, tb in self.hops:
            xa, ya = txy(st, ta)
            xb, yb = txy(st, tb)
            D.append(self._hop(ta, tb, xa, ya, xb, yb))
        return [sum(D[k] for k in ix) for _, ix in self.paths]

    def net_currents(self):
        """{net: A} the rail carries in each of its nets (the paths whose hops run in it)."""
        out = {}
        for f, ix in self.paths:
            for n in {self.hops[k][1].net for k in ix}:
                out[n] = out.get(n, 0.0) + f
        return out


def outer_cu_mm(board):
    """The thinnest outer copper (mm) of the board's stackup: a track's need must hold on the layer that carries least
    current per mm of width. A board whose file states no stackup has the fab's default (kicad_file's Stackup: 35 um
    outer, the JLC default)."""
    st = getattr(board, 'stackup', None)
    tc = list(getattr(st, 'cu_thickness', None) or [])
    return min(tc[0], tc[-1]) if tc else 0.035


def ipc_width_mm(i_a, dT, t_mm=0.035):
    """IPC-2221 external width (mm) that carries i_a at a dT rise: I = k dT^0.44 A^0.725, A in mil^2 (the
    evaluator's own law, haslam.excite.dc.K_IPC)."""
    from haslam.excite.dc import K_IPC
    if not (i_a > 0):
        return 0.0
    area_mil2 = (i_a / (K_IPC * dT ** 0.44)) ** (1.0 / 0.725)
    return area_mil2 / (t_mm / 0.0254) * 0.0254


def ipc_current_A(w_mm, dT, t_mm=0.035):
    """The current a width carries at a dT rise: ipc_width_mm's inverse."""
    return (w_mm / ipc_width_mm(1.0, dT, t_mm)) ** 0.725 if w_mm > 0 else 0.0


# the parts a DC plan without a current for them says something about: a resistor's or a chip's current is known or
# estimated. Of any other part (a transistor, diode, connector, fuse, module) no current in the plan means not modelled
LIGHT_KINDS = ('resistor', 'ic', 'capacitor', 'crystal', 'test_point')


def pad_shares(board, needs, floors, facts=None):
    """{net: {"REF-NUM": share}} for the nets of `needs` ({net: mm}, the width its whole current asks): what part of
    that width's current each light pad carries at most. The router lays a connection to light pads at the net's class
    width (`floors`: {net: mm}), not for the net's whole current (a charger's sense pin on its 15 A rail asked 3 mm
    like the shunt beside it).

    Light are the net's pads of least current, as many as one track of the class width carries together: however the
    router chains their tracks or lays them over one another, none is overloaded. Every other pad is whole.

    A pad's current is the evaluator's DC plan's at the top of its loads' intervals. The whole is the net's planned
    current, or what its need carries where that is less (a need capped at a track's widest): a width grows faster
    than its current, so a pad's share of the width is never under what its own current asks. Never light:
    - every pad of a net the plan has no current for, or whose stated or rated current is above the plan's;
    - a capacitor of a converter's loop, input or output: it carries ripple, which the DC plan does not have;
    - the switches and rectifiers of a converter: their current is pulsed, and its rms value, which heats, is above
      the average the plan has (sqrt(D) of the inductor's current against D);
    - a part of another kind than LIGHT_KINDS, or a current-sense shunt: a connector's current is the least known of
      a board, and one the plan does not have (a load switch it does not know) reads as none;
    - a surge clamp (TVS, varistor): its current is the surge's."""
    from haslam.excite import dc as DC
    from haslam.intent import facts as F
    if facts is None:
        doc, _ = F.for_board(getattr(board, 'path', None))
        facts = F.facts_of(doc) or {}
    amps, brief = DC.pad_current_tops(board, facts)
    dT = float((facts.get('requirements') or {}).get('dT_max_K') or DC.DT_MAX)
    t_cu = outer_cu_mm(board)
    parts = brief.get('parts') or {}
    kind = {p['ref']: p.get('kind') for p in parts.values()}
    heavy = {p['ref'] for p in parts.values() if p.get('kind') not in LIGHT_KINDS or p.get('subtype') == 'shunt'}
    heavy |= {parts[u]['ref'] for s in brief.get('structures') or [] if s.get('kind') == 'commutation_cell'
              for u in (s.get('switches') or {}).values() if u in parts and u != s.get('controller')}
    whole_ic = {parts[s['controller']]['ref'] for s in brief.get('structures') or []         # its switches are inside
                if s.get('kind') == 'commutation_cell' and s.get('controller') in parts and
                not any(u and u != s['controller'] for k, u in (s.get('switches') or {}).items() if k != 'rectifier')}
    live = {n for s in brief.get('structures') or [] if s.get('kind') == 'commutation_cell'
            for n in (s.get('rail'), s.get('vin'), s.get('vout'), s.get('sw'), s.get('sw2')) if n}
    live |= {n for n, d in (brief.get('nets') or {}).items()                # behind the stage's current-sense shunt
             if (d.get('source') or {}).get('via') in ('shunt', 'resistor') and d['source'].get('upstream') in live}
    pads, pulsed = {}, heavy
    for f in board.footprints:
        nets = {p.net for p in f.pads if p.net}
        if kind.get(f.ref) == 'capacitor' and nets & live:
            pulsed.add(f.ref)
        for p in f.pads:
            if p.net in needs and p.number:
                pads.setdefault(p.net, {})[f"{f.ref}-{p.number}"] = (f.ref, amps.get(f"{f.ref}.{p.number}", 0.0))
    out = {}
    for net, on in pads.items():
        whole = min(sum(a for _, a in on.values()) / 2, ipc_current_A(needs[net], dT, t_cu))
        if whole <= 0:
            continue
        got, total = {}, 0.0
        for a, k in sorted((a / whole, k) for k, (ref, a) in on.items()
                           if ref not in pulsed and not (a > 0 and ref in whole_ic)):
            total += a
            if total > floors[net] / needs[net]:
                break
            got[k] = a
        if got:
            out[net] = got
    return out


def _class_width(board, net):
    try:
        r = board.rules
        nc = r.netclasses.get(board.nets[net].netclass) or r.netclasses.get('Default')
        return float(nc.track_width or 0.0)
    except (AttributeError, KeyError, TypeError):
        return 0.0


def _flows(board):
    """{net: {"REF.NUM": A}} of the evaluator's DC plan under the board's operating facts, and the facts."""
    from haslam.excite import dc as DC
    from haslam.intent import facts as F
    doc, _ = F.for_board(getattr(board, 'path', None))
    facts = F.facts_of(doc) or {}
    try:
        inj = DC.planned_injections(board, facts, per_net=True)
    except TypeError:                   # an evaluator without per-net flows: series parts' flows on their upstream net
        inj = DC.planned_injections(board, facts)
    net_of = {(f.ref, p.number): p.net for f in board.footprints for p in f.pads}
    out = {}
    for tok, a in inj.items():
        ref, num = tok.rsplit('.', 1)
        n = net_of.get((ref, num))
        if n:
            out.setdefault(n, {})[tok] = float(a)
    return out, facts


def ground_needs(board, grounds):
    """{net: (need mm, assumed)} of the nets `grounds` (grounds, and switch nodes: nets with a current and no drop budget
    of their own): the heat width (ipc_width_mm at the board's dT_max_K, the
    distribution's rise, on its thinnest outer copper) of the current the evaluator's DC plan returns through each, the sum of what enters its
    copper, as power copper takes a ground's current (route.power_copper._plan_currents). `assumed`: some load
    current behind it is a class prior, not a stated fact or a curated part. {} without a plan."""
    from haslam.excite import dc as DC
    from haslam.intent import facts as F
    doc, _ = F.for_board(getattr(board, 'path', None))
    facts = F.facts_of(doc) or {}
    src = {}
    inj = DC.planned_injections(board, facts, sources=src, per_net=True)
    dT = float((facts.get('requirements') or {}).get('dT_max_K') or DC.DT_MAX)
    net_of = {f"{f.ref}.{p.number}": p.net for f in board.footprints for p in f.pads}
    amps, known = {}, {}
    for tok, a in inj.items():
        n = net_of.get(tok)
        if n in grounds:
            if a > 0:
                amps[n] = amps.get(n, 0.0) + float(a)
            known[n] = known.get(n, True) and (src.get(tok) or {"intent"}) <= {"intent", "part_table"}
    t_cu = outer_cu_mm(board)
    return {n: (ipc_width_mm(a, dT, t_cu), not known.get(n, False)) for n, a in amps.items() if a > 0}


def _terminals(ctx, toks, net):
    """({part index: (Term, A)} sources, {part index: (Term, A)} sinks): a part's pads of one sign on the net merge
    into one terminal at their centroid."""
    by = {}
    for tok, a in toks.items():
        ref, num = tok.rsplit('.', 1)
        i = ctx.part(ref)
        if i is None:
            continue
        k = by.setdefault((i, a > 0), [[], 0.0])
        k[0].append(num)
        k[1] += a
    out = ({}, {})
    for (i, pos), (nums, a) in by.items():
        t = ctx.term(i, ctx.pads(i, nums), net)
        if t is not None and abs(a) > 0:
            out[0 if pos else 1][i] = (t, abs(a))
    return out


def chains(ctx, flows, skip):
    """Rail chains of the DC plan: [dict(root, nets, I_A, hops, paths)]. A part that takes current from one priced
    net and gives it to another, and is a series element (haslam.excite.dc.SERIES: ferrite, fuse, diode, pass FET,
    ...; not a regulator), joins the two nets into one chain with one drop budget: its loads' paths run through it.
    A chain's root is a net with a source that is no such bridge (a regulator output, a connector)."""
    from haslam.excite import dc as DC
    nets = {}
    for net, toks in flows.items():
        if net in skip:
            continue
        src, snk = _terminals(ctx, toks, net)
        if src and snk:
            nets[net] = (src, snk)

    def series(i):
        p = ctx.parts.get(ctx.bv.parts[i].uuid) or {}
        return p.get('kind') in DC.SERIES
    bridge = {}                         # (net, sink part) -> downstream net where that part is a source
    fed = set()                         # (net, source part) fed through a bridge
    for na, (_, snk) in nets.items():
        for i in snk:
            if not series(i):
                continue
            for nb, (src, _) in nets.items():
                if nb != na and i in src:
                    bridge[(na, i)] = nb
                    fed.add((nb, i))
    out, owned = [], set()
    for root, (src, _) in sorted(nets.items()):
        own = {i: v for i, v in src.items() if (root, i) not in fed}
        if not own or root in owned:
            continue
        hops, hix, paths, members = [], {}, [], {root}

        def hop(ta, tb):
            k = (ta.i, ta.ks, tb.i, tb.ks)
            if k not in hix:
                hix[k] = len(hops)
                hops.append((ta, tb))
            return hix[k]

        def walk(net, t_in, f_in, path, seen):
            src_n, snk_n = nets[net]
            i_tot = sum(a for _, a in src_n.values())
            for j, (tj, a_j) in snk_n.items():
                f = f_in * a_j / i_tot
                p = path + (hop(t_in, tj),)
                nb = bridge.get((net, j))
                if nb is not None and nb not in seen:
                    members.add(nb)
                    walk(nb, nets[nb][0][j][0], f, p, seen | {nb})
                else:
                    paths.append((f, p))
        for i, (t, a) in own.items():
            walk(root, t, a, (), {root})
        owned |= members
        out.append(dict(root=root, nets=sorted(members), I_A=sum(a for _, a in own.values()), hops=hops,
                        paths=paths))
    return out


def spanning_zones(board, zones, flows, outline=None):
    """The nets whose own zones carry them at the board's poses: one zone outline of the net contains every pad the
    DC plan injects current at. A rail whose zone no longer spans its source and loads (the parts moved, the zone did
    not: a joint task's inherited pour) is routed with tracks, so it is priced as a track rail, not skipped as a
    sheet. A pad outside the board `outline` has no pose on the board yet (a place task stages its movable parts off
    the board): wherever the placer puts it, a zone carries it only if the zone covers every spot copper can take on
    the board (the outline less the board's copper-to-edge clearance). zones: [(net, layer, polygon)]
    (BoardView.zones); flows: {net: {"REF.NUM": A}} (_flows); outline: the board outline (BoardView.outline), None:
    every pad's pose counts as it is."""
    from shapely.geometry import Point
    at = {f"{f.ref}.{p.number}": (p.x, p.y) for f in board.footprints for p in f.pads}
    room = None
    if outline is not None and not outline.is_empty:
        edge = float(getattr(getattr(board, 'rules', None), 'edge_clearance', 0.0) or 0.0)
        room = outline.buffer(-edge) if edge > 0 else outline
        if room.is_empty:
            room = outline
    by = {}
    for net, _ly, g in zones or ():
        if g is not None and not g.is_empty:
            by.setdefault(net, []).append(g)

    def carries(g, xy):
        pt = Point(xy)
        if room is not None and not outline.covers(pt):
            return g.covers(room)            # staged off the board: carried wherever it lands only by a whole pour
        return g.covers(pt)

    out = set()
    for net, gs in by.items():
        pts = [at[t] for t, a in (flows.get(net) or {}).items() if a and t in at]
        if not pts or any(all(carries(g, xy) for xy in pts) for g in gs):
            out.add(net)
    return out


def build(ctx, Struct):
    """Distribution structures, one per priced rail (see the module docstring)."""
    board = ctx.t.board
    if board is None:
        return []
    from haslam.excite import dc as DC
    flows, facts = _flows(board)
    bv = ctx.bv
    req = facts.get('requirements') or {}
    p_drop = float(req.get('drop_share') or DC.DROP_SHARE)
    dT = float(req.get('dT_max_K') or DC.DT_MAX)
    zone_nets = {z[0] for z in (bv.zones or [])}
    gnd_zone = bool(zone_nets & ctx.gnd)
    sw = {n for n, r in ctx.nets.items() if (r or {}).get('role') == 'switch_node'}
    for s in (ctx.t.brief or {}).get('structures') or []:
        sw |= set(s.get('sw_nets') or [])
    x0, y0, x1, y1 = bv.bbox
    diag = math.hypot(x1 - x0, y1 - y0)
    c = ctx.t.knobs.detour('distribution')
    d_max = diag * (1.0 + c * math.sqrt(diag))
    skip = set(ctx.gnd) | sw | spanning_zones(board, bv.zones, flows, bv.outline)
    pours = {}
    for net, _ly, g in bv.zones or ():
        if net not in skip and g is not None and not g.is_empty:
            pours.setdefault(net, []).append(g)
    out = []
    for ch in chains(ctx, flows, skip):
        net = ch['root']
        v = ctx.net_volts(net) or next((ctx.net_volts(n) for n in ch['nets'] if ctx.net_volts(n)), None)
        if not v or v <= 0:
            continue
        i_tot = ch['I_A']
        dv = p_drop * v * GROUND_SHARE[gnd_zone]
        w_f = max(ipc_width_mm(i_tot, dT), _class_width(board, net), float(bv.track_min or 0.0))
        l_star = w_f * dv / (R_S * i_tot)
        if d_max * max(len(ix) for _, ix in ch['paths']) / l_star < U_MIN:
            continue
        comp = TransportComp(ch['hops'], ch['paths'], c, {n: pours[n] for n in ch['nets'] if n in pours})
        alloc_mm2 = w_f * l_star
        via = f" via {', '.join(ch['nets'][1:])}" if len(ch['nets']) > 1 else ''
        out.append(Struct(
            id=f'dist:{net}', kind='distribution', conf=CONF,
            alloc=PR.Belief(l_star, 'mm',
                            f'{net}{via}: {i_tot:.3g} A, drop {dv * 1e3:.3g} mV ({p_drop:.1%} of {v:g} V, rail share '
                            f'{GROUND_SHARE[gnd_zone]:g}); free width {w_f:.2f} mm holds it to l* = {l_star:.0f} mm '
                            f'(copper {alloc_mm2:.0f} mm2); spend: the rms routed source-to-load length'),
            comps=[comp], reduce='single', labels=[net],
            info=dict(net=net, nets=ch['nets'], I_A=i_tot, dV=dv, dT=dT, w_f_mm=w_f, l_star_mm=l_star)))
    return out


def _feed_mm(terms, t):
    """The width a terminal feeds: the widest of its pads' narrow sides (a pad's copper across the track's way in)."""
    p = terms.bv.parts[t.i]
    return max((min(float(p.pad_sx[k]), float(p.pad_sy[k])) for k in t.ks), default=0.0)


def rail_widths(terms, poses):
    """{net: mm}: the track width each priced rail's nets are planned at on this placement (the routing plan's target):
    rail_targets' first value."""
    return {n: t for n, (t, _) in rail_targets(terms, poses).items()}


def rail_targets(terms, poses):
    """{net: (target mm, need mm)}: rail_widths' target, and the width the net's current asks for: the drop width and
    the heat width on the board's thinnest outer copper (outer_cu_mm), without the widening toward the feed width (the routing plan's retry width, at which a connection
    that fails at the target is retried before the board minimum).

    The drop budget sets a floor, not the target. Least copper for a rail whose every load holds the drop budget dV,
    with one width per net: the same current density J in every net, J = dV / (R_s L_max), L_max the longest
    source-to-load path's routed length estimate (the budget spent evenly along the longest path: the area optimum for
    loads at equal distance and within a few % otherwise; docs/ideas/physics-first/power-distribution.md §1.2; Boyd,
    Vandenberghe, El Gamal 2001). A net needs I_net / J, and at least the heat width of its current.

    Where there is room, a current-carrying rail is better wider: its resistance falls, and its capacitance to the
    return plane is decoupling, not a cost. The target is the feed width, the width of the pads it feeds (the
    narrower end of its widest hop): copper carries the most current per mm2 there (power-copper.md §3, the R x area
    table), and a track much wider than its terminals pays a spreading toll at both ends. A net is widened only while
    it buys drop: at most to the width where it spends GOOD_SHARE of its budget. The router necks a track
    only where the target does not fit (the power-board neck policy); finish's power copper grows rails further into
    free space. Switch nodes (in their converter modules) and quiet or sensitive nets are not rails and keep their
    class width. `terms`: a haslam.physics.place_terms.Terms built with Knobs(distribution=True)."""
    terms.total(poses)                       # the term state at these poses
    t_cu = outer_cu_mm(getattr(terms, "board", None))   # the routed copper's own thickness (the term prices 1 oz, R_S)
    out = {}
    for s in terms.structs:
        if s.kind != 'distribution':
            continue
        comp, inf = s.comps[0], s.info
        L = max(comp.lengths(terms.st) or [0.0])
        if L <= 0:
            continue
        J = inf['dV'] * t_cu / (RHO * L)     # A per mm of width, on the board's thinnest outer copper
        feed = {}
        for ta, tb in comp.hops:
            n = tb.net
            feed[n] = max(feed.get(n, 0.0), min(_feed_mm(terms, ta), _feed_mm(terms, tb)))
        for net, a in comp.net_currents().items():
            w_drop = a / J                    # spends the whole budget along the longest path
            # better where there is room: toward the feed width, but no wider than where the net spends GOOD_SHARE of
            # its budget (beyond it, copper buys little drop and costs routing room: a 60 mA rail stays narrow)
            need = max(w_drop, ipc_width_mm(a, inf['dT'], t_cu))
            w = max(need, min(feed.get(net, 0.0), w_drop / GOOD_SHARE))
            t0, n0 = out.get(net, (0.0, 0.0))
            out[net] = (max(t0, w), max(n0, need))
    return out
