# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ground schemes for haslam.elastic: how ground is planned, drawn and written, selected by one SPEC.

    rep = grounds.apply(design, "vias,plane=30,local,retvias")    # after io.load, before loop.run
    plan, drawn, rep = loop.run(design, ground="auto")             # the same, done by the loop
    python -m haslam.elastic IN OUT --ground auto

SPEC. A comma list of terms `name[=value][:key=value...]`; 'none' (or '') installs nothing, so the engine runs exactly
as without this package; 'auto' picks a list per board (`choose`). Schemes (each its own module here):

    vias[=auto|all]      part-attached ground vias (io.add_ground_slots): a via and a strap beside a surface-mount
                         ground pad, copper of the part, moving with it; a pad counts as served only while its via
                         lands in its net's pour on another layer (else it joins the net like any pin). Default
                         value 'plane': every such pad off the plane layer (with `plane`), else 'auto'.
    plane[=K|phys]       the reference layer (the poured layer opposite most pads) is ground: another net pays K per
                         mm inside its pour (default 30), `hop` per via (default 10); the drawer pays K too. 'phys'
                         (what 'auto' uses): the price of a cut from physics only (grounds/plane.py docstring); pour
                         connection on the routing layer made solid (no spokes to starve); through ground pads' spokes
                         on the plane kept clear. Options :hop=, :iso=1 (cuts that isolate ground pieces are searched
                         again and priced out), :merge= (price near another net's hop), :relief=1 (the price falls
                         where the routing layer was overfull), :ret= (price under fast/heavy return paths).
    local                local ground groups per commutation cell and decoupling pair from the brief: short, wide,
                         high-tension ground bands planned and drawn first. Options :oneport, :keep.
    retvias              a ground via within 2 mm of every via of a hot or edge net, inside the drawer's fill model.
    skeleton[=VARIANT]   ground planned as real bands (default hyb+thin+guard); the pour is bonus copper.
    grid[=PITCH]         EXPERIMENTAL: a ground lattice (strips one way per layer, stitched) as pads of a ghost body.
    sheet                EXPERIMENTAL: the conducting-sheet model's price field (ground.solve) re-solved every plan.
    stage                converter stage modules (haslam.elastic.stages): their keep areas close the return layer under
                         each hot loop to other nets, their ground pads are served by their own copper. Added by itself
                         to any SPEC (also 'none') when the design holds a stage module; never chosen otherwise.

Hooks. A scheme is an object with any of the methods below; `install` composes the schemes' methods into attributes
on the Design, which the engine reads (an attribute that no scheme provides is not set, and the engine then does
what it did before any ground scheme existed):

    ground_nets          {net}: nets that pay no plane price (plan)
    ground_field         f(layer, xs, ys) -> extra cost per mm for another net's band (plan; summed over schemes)
    ground_keep          [(layer, polygon)] other nets may not enter (plan; rebuilt by ground_update every plan)
    ground_via_cost      via price, mm equivalent, for bands of other nets (plan; the largest asked)
    ground_served        f(body, pad) -> 'served' | 'skip' | [stub layers] | None: how a pad of a pour net joins
                         (plan; the first scheme with an answer). 'skip': it joins through its group only
    ground_tree          f(name, groups, out) -> bool: replaces the spanning tree of a net (plan)
    ground_conns         f(name) -> ([(net, a, b)], signature): extra connections of a net (plan)
    ground_band          f(band) -> None | (width, tension, rank): a band's own width, tension and order rank
                         (plan, relax, realise: rank 0 first, 1 default, 2 last)
    ground_links         f() -> [(pad a, pad b, tension, width)] pulled before any plan exists (relax)
    ground_seed_links    f() -> [(body a, body b, weight)] for the seed's connectivity graph (relax.seed)
    ground_update        f(design, prev plan): at the start of every plan (prices and keep-outs follow the bodies)
    ground_dirty         {(net, a, b)}: bands to search again this plan (set by ground_update)
    ground_draw_cost     f(net, layer) -> length factor of the drawer's hop search (realise)
    ground_dir           {layer: (wx, wy)}: direction-weighted step length (plan)
    ground_drawn         f(ctx, design, drawn) -> dict: after drawing (realise; return vias)
    ground_finish        f(design, drawn) -> dict: once, on the final drawing (loop)
    ground_zones         [zone tuples] io.write adds (as module copper zones)
    ground_post_write    f(dst) -> int: edits of the written board (io.write)
    ground_report        dict: what each scheme did (in the run report)
"""
from __future__ import annotations

import importlib

SCHEMES = {          # name -> module (each defines make(design, value, opts) -> scheme)
    "vias": "vias",
    "plane": "plane",
    "local": "local",
    "retvias": "local",
    "skeleton": "skeleton",
    "grid": "grid",
    "sheet": "sheet",
    "stage": "stage",
}
ORDER = ("stage", "vias", "plane", "local", "retvias", "skeleton", "grid", "sheet")   # install order (served: first answer)
HOOKS = ("field", "keep", "via_cost", "served", "tree", "conns", "band", "links", "seed_links", "update", "dirty",
         "draw_cost", "dir", "drawn", "finish", "zones", "post_write")


def parse(spec):
    """SPEC -> [(name, value or None, {key: value})] (module docstring). 'none' / '' / None -> []."""
    if spec is None:
        return []
    spec = str(spec).strip()
    if spec.lower() in ("", "none", "off"):
        return []
    out = []
    for term in spec.split(","):
        term = term.strip()
        if not term:
            continue
        head, *rest = term.split(":")
        name, _, val = head.partition("=")
        name = name.strip().lower()
        if name != "auto" and name not in SCHEMES:
            raise ValueError(f"unknown ground scheme {name!r} (known: auto, none, {', '.join(SCHEMES)})")
        opts = {}
        for r in rest:
            k, eq, v = r.partition("=")
            opts[k.strip().lower()] = v.strip() if eq else "1"
        out.append((name, val.strip() or None, opts))
    return out


def fmt(terms):
    """[(name, value, opts)] -> SPEC text."""
    out = []
    for name, val, opts in terms:
        t = name + (f"={val}" if val is not None else "")
        t += "".join(f":{k}={v}" for k, v in opts.items())
        out.append(t)
    return ",".join(out) or "none"


# ---- board facts and the automatic choice ----------------------------------------------------------------------

PLANE_SHARE = 0.6        # a ground pour covering this share of the board on the plane layer makes it a plane
ONE_SIDE = 0.9           # share of the parts' pads on one side for a free plane layer


def ground_net(design):
    """The ground net: the pour net with the most pins (a net called like ground if none pours)."""
    import re
    pour = {n for n, _L, _g in getattr(design, "pours", None) or [] if n in design.nets}
    pour |= {n for n in design.plane_layers.values() if n in design.nets}
    cands = sorted(pour, key=lambda n: (-len(design.nets[n].pins), n))
    named = [n for n in cands if re.search(r"gnd|ground|vss", n, re.I)]
    if named:
        return named[0]
    if cands:
        return cands[0]
    named = sorted((n for n in design.nets if re.search(r"gnd|ground|vss", n, re.I)),
                   key=lambda n: (-len(design.nets[n].pins), n))
    return named[0] if named else None


def plane_layer(design):
    """The ground plane layer: on 4+ layers the inner layer its ground net pours over PLANE_SHARE of the board
    (`inner_planes`), the one nearest the side with most surface-mount pads; else the outer copper layer opposite
    most surface-mount pads (ties: the last layer)."""
    count = {L: 0 for L in design.layers}
    for b in design.bodies:
        for p in b.pads:
            if not p.through:
                for L in design.pad_layers(b, p):
                    count[L] = count.get(L, 0) + 1
    # 4-layer support (2026-12): an inner ground plane is the plane (signals on both outer layers reference it)
    inner = inner_planes(design)
    if inner:
        top = count.get(design.layers[0], 0) >= count.get(design.layers[-1], 0)
        return min(inner, key=lambda L: design.layers.index(L) if top else -design.layers.index(L))
    outer = [design.layers[0], design.layers[-1]]
    return min(outer, key=lambda L: (count.get(L, 0), -design.layers.index(L)))


def inner_planes(design, net=None):
    """Inner layers (4+ copper layers) that the ground net (`net`, default ground_net) pours over PLANE_SHARE of
    the board, top to bottom. 4-layer support (2026-12)."""
    if len(design.layers) < 4:
        return []
    G = net or ground_net(design)
    if G is None:
        return []
    import shapely
    area = max(design.outline.area, 1e-9)
    out = []
    for L in design.layers[1:-1]:
        gs = [g for n, LL, g in getattr(design, "pours", None) or [] if n == G and LL == L]
        if gs and shapely.union_all(gs).intersection(design.outline).area / area >= PLANE_SHARE:
            out.append(L)
    return out


def facts(design):
    """What `choose` decides on: ground net, plane layer, the net's pour share on each layer, pad sides."""
    G = ground_net(design)
    P = plane_layer(design) if len(design.layers) >= 2 else None
    area = max(design.outline.area, 1e-9)
    share = {}
    import shapely
    for L in design.layers:
        gs = [g for n, LL, g in getattr(design, "pours", None) or [] if n == G and LL == L]
        share[L] = round(shapely.union_all(gs).intersection(design.outline).area / area, 3) if gs else 0.0
    side = {}
    for b in design.bodies:
        for p in b.pads:
            if not p.through:
                for L in design.pad_layers(b, p):
                    side[L] = side.get(L, 0) + 1
    tot = sum(side.values()) or 1
    one = max(side.values(), default=0) / tot
    return dict(net=G, plane_layer=P, pour_share=share, one_side=round(one, 3), layers=len(design.layers))


def choose(design):
    """The SPEC 'auto' stands for on this board, and why: (spec, why).

    - a 2-layer board with its parts on one side and a ground pour over most of the other layer: that layer is the
      plane (part-attached vias, priced cuts) with return vias. Local groups are left out there: with a via per
      ground pad into a solid plane they cost signal opens (19 against 7 on obd-solar, 7 against 2 on
      solar-small over 4 seeds) and did not lower the hot-loop inductance;
    - ground only partly poured or not at all (no plane to lean on): ground planned as bands (skeleton) with local
      groups (there they cut the hot-loop inductance 2-3x and signal opens 40 -> 16 over 4 seeds);
    - 4+ layers with an inner layer poured with ground over PLANE_SHARE: that layer is the plane, as above (parts
      on either side reach it by a via); a second such inner layer is priced too (`_more_planes`);
    - no ground net: nothing."""
    f = facts(design)
    if f["net"] is None or f["layers"] < 2:
        return "none", "no ground net or a single layer"
    # A two-terminal return has no tree to optimize. The skeleton overrides
    # the power seed width and can force a via detour that starves a rail.
    # Retain local loop handling and leave explicit schemes untouched.
    if not design.plane_layers and not getattr(design, "pours", None):
        from .skeleton import _ground_net
        returns = _ground_net(design) | {f["net"]}
        if all(len(design.nets[n].pins) == 2 and design.nets[n].power_limits for n in returns):
            return "local", "two-terminal power returns without pours use the power router"
    ps = f["pour_share"].get(f["plane_layer"], 0.0)
    # 4-layer support (2026-12): an inner ground plane is a plane whatever side the parts are on (vias reach it
    # from both outer layers); the same schemes as a 2-layer plane, on that layer
    if f["layers"] >= 4 and f["plane_layer"] in inner_planes(design, f["net"]):
        return (AUTO_PLANE, f"{f['plane_layer']} is {ps:.0%} {f['net']} pour, an inner layer of {f['layers']}: "
                            f"an inner plane")
    if f["layers"] == 2 and f["one_side"] >= ONE_SIDE and ps >= PLANE_SHARE:
        return (AUTO_PLANE, f"{f['plane_layer']} is {ps:.0%} {f['net']} pour, {f['one_side']:.0%} of the pads on the "
                            f"other side: a plane layer")
    return (AUTO_NOPLANE, f"{f['net']} pour covers {ps:.0%} of {f['plane_layer']} (< {PLANE_SHARE:.0%}) or parts on "
                          f"both sides: ground planned as bands")


AUTO_PLANE = "vias,plane=phys,retvias"   # plane=phys: the cut price from physics only (grounds/plane.py)
AUTO_NOPLANE = "skeleton=hyb+thin+guard,local"


# ---- install ----------------------------------------------------------------------------------------------------

def make(design, terms):
    """Scheme objects for parsed terms, in ORDER."""
    rank = {n: i for i, n in enumerate(ORDER)}
    out = []
    for name, val, opts in sorted(terms, key=lambda t: rank[t[0]]):
        mod = importlib.import_module(f".{SCHEMES[name]}", __name__)
        out.append(mod.make(design, name, val, opts))
    return out


def apply(design, spec="none", log=None):
    """Resolve SPEC ('auto' per board), set the schemes up on `design` and install their hooks. Returns the report
    (also design.ground_report). Applying twice is refused: the first schemes changed the design."""
    if getattr(design, "ground_schemes", None) is not None:
        return design.ground_report
    terms = parse(spec)
    why = None
    if any(t[0] == "auto" for t in terms):
        auto, why = choose(design)
        terms = [t for t in terms if t[0] != "auto"] + parse(auto)
    if any(getattr(b, "stage", None) is not None for b in design.bodies) and not any(t[0] == "stage" for t in terms):
        terms.append(("stage", None, {}))       # a stage module's keep areas and ground: whatever else is asked
    rep = dict(spec=fmt(terms), asked=str(spec), why=why, facts=facts(design) if terms or why else None, schemes={})
    design.ground_terms = list(terms)
    schemes = make(design, terms)
    for s in schemes:
        r = s.setup(design) if hasattr(s, "setup") else None
        rep["schemes"][s.name] = r or {}
    install(design, schemes)
    _more_planes(design, rep)
    design.ground_report = rep
    if log is not None:
        log(f"ground: {rep['spec']}" + (f" ({why})" if why else ""))
    return rep


def _more_planes(design, rep):
    """4-layer support (2026-12): inner ground planes besides the `plane` scheme's own layer (SIG / GND / GND / SIG)
    are planes too. The plane scheme prices one layer and turns the ground net's other pours into routing-layer
    fill; an inner layer poured whole is no routing layer, so another net pays design.plane_cost per mm inside its
    pour there (`ground_field`, which replaces the flat plane price on every layer) and in the drawer's hop search
    (`ground_draw_cost`). With plane=phys the scheme prices them in physics itself (each plane with the routing layers
    whose return it carries) and only the layers are marked here. Nothing changes on 2 layers or without a plane
    scheme."""
    plane = (rep.get("schemes") or {}).get("plane") or {}
    P, G = plane.get("layer"), plane.get("net")
    if P is None or G is None:
        return
    more = [L for L in inner_planes(design, G) if L != P]
    if not more:
        return
    if plane.get("more_planes"):
        # plane=phys prices them itself, in physics (plane.Plane._more_planes); they are plane layers all the same
        for L in more:
            design.plane_layers[L] = G
        rep["inner_planes"] = dict(plane=P, priced=more, price="phys", refs=plane["more_planes"])
        return
    import numpy as np
    import shapely
    areas = {}
    for L in more:
        u = shapely.union_all([g for n, LL, g in design.pours if n == G and LL == L])
        shapely.prepare(u)
        areas[L] = u
        design.plane_layers[L] = G
    k = float(design.plane_cost)
    base = getattr(design, "ground_field", None)

    def field(layer, xs, ys, _base=base):
        v = _base(layer, xs, ys) if _base is not None else None
        xs = np.asarray(xs, float).reshape(-1)
        out = np.zeros(len(xs)) if v is None else np.asarray(v, float).reshape(-1)
        if layer in areas:
            out = out + np.where(shapely.contains_xy(areas[layer], xs, np.asarray(ys, float).reshape(-1)), k - 1, 0.0)
        return out
    if base is not None:
        design.ground_field = field
    dc = getattr(design, "ground_draw_cost", None)
    if dc is not None:
        design.ground_draw_cost = lambda net, layer, _dc=dc: max(_dc(net, layer), k) if (
            layer in areas and net != G) else _dc(net, layer)
    rep["inner_planes"] = dict(plane=P, priced=more, k=k)


def _has(schemes, hook):
    return [s for s in schemes if getattr(s, hook, None) is not None]


def install(design, schemes):
    """Compose the schemes' hooks into the Design's ground_* attributes (module docstring)."""
    design.ground_schemes = list(schemes)
    if not schemes:
        return
    nets = set()
    for s in schemes:
        nets |= set(getattr(s, "nets", None) or ())
    if nets:
        base = set(design.plane_layers.values()) | {n for n, sp in design.nets.items() if sp.plane}
        design.ground_nets = base | nets
    fs = _has(schemes, "field")
    if fs:
        import numpy as np

        def field(layer, xs, ys, _fs=fs):
            out = np.zeros(len(np.asarray(xs).reshape(-1)))
            for s in _fs:
                v = s.field(layer, xs, ys)
                if v is not None:
                    out = out + np.asarray(v, float).reshape(-1)
            return out
        design.ground_field = field
    vc = [s.via_cost for s in _has(schemes, "via_cost") if s.via_cost]
    if vc:
        design.ground_via_cost = max(vc)
    sv = _has(schemes, "served")
    if sv:
        def served(bi, pi, _sv=sv):
            for s in _sv:
                h = s.served(design, bi, pi)
                if h is not None:
                    return h
            return None
        design.ground_served = served
    tr = _has(schemes, "tree")
    if tr:
        def tree(name, groups, out, _tr=tr):
            return any(s.tree(design, name, groups, out) for s in _tr)
        design.ground_tree = tree
    cn = _has(schemes, "conns")
    if cn:
        def conns(name, _cn=cn):
            out, sig = [], []
            for s in _cn:
                c, g = s.conns(design, name)
                out += list(c)
                if g:
                    sig.append((s.name, g))
            return out, tuple(sig)
        design.ground_conns = conns
    bd = _has(schemes, "band")
    if bd:
        def band(b, _bd=bd):
            for s in _bd:
                r = s.band(design, b)
                if r is not None:
                    return r
            return None
        design.ground_band = band
    lk = _has(schemes, "links")
    if lk:
        design.ground_links = lambda _lk=lk: [x for s in _lk for x in s.links(design)]
    sl = _has(schemes, "seed_links")
    if sl:
        design.ground_seed_links = lambda _sl=sl: [x for s in _sl for x in s.seed_links(design)]
    up, kp, dt = _has(schemes, "update"), _has(schemes, "keep"), _has(schemes, "dirty")
    if up or kp or dt:
        base_keep = list(getattr(design, "ground_keep", None) or [])

        def update(d, prev, _up=up, _kp=kp, _dt=dt):
            for s in _up:
                s.update(d, prev)
            keep = list(base_keep)
            for s in _kp:
                keep += list(s.keep(d) or [])
            d.ground_keep = keep or None
            dirty = set()
            for s in _dt:
                dirty |= set(s.dirty(d) or ())
            d.ground_dirty = dirty
        design.ground_update = update
    dc = _has(schemes, "draw_cost")
    if dc:
        def draw_cost(net, layer, _dc=dc):
            v = None
            for s in _dc:
                x = s.draw_cost(net, layer)
                if x is not None:
                    v = x if v is None else max(v, x)
            if v is None:
                return design.plane_cost if layer in design.plane_layers else 1.0
            return v
        design.ground_draw_cost = draw_cost
    dr = _has(schemes, "dir")
    if dr:
        dirs = {}
        for s in dr:
            dirs.update(s.dir or {})
        design.ground_dir = dirs
    dn = _has(schemes, "drawn")
    if dn:
        def drawn_hook(ctx, d, drawn, _dn=dn):
            return {s.name: s.drawn(ctx, d, drawn) for s in _dn}
        design.ground_drawn = drawn_hook
    fn = _has(schemes, "finish")
    if fn:
        def finish(d, drawn, _fn=fn):
            return {s.name: s.finish(d, drawn) for s in _fn}
        design.ground_finish = finish
    zs = _has(schemes, "zones")
    if zs:
        design.ground_zones = [z for s in zs for z in (s.zones(design) or [])]
    pw = _has(schemes, "post_write")
    if pw:
        def post_write(dst, _pw=pw):
            return sum(int(s.post_write(dst) or 0) for s in _pw)
        design.ground_post_write = post_write


def report(design):
    """The ground report with each scheme's own read-out (`scheme.report()`) at the current state."""
    rep = dict(getattr(design, "ground_report", None) or {})
    for s in getattr(design, "ground_schemes", None) or []:
        if hasattr(s, "report"):
            try:
                rep.setdefault("schemes", {})[s.name] = s.report(design)
            except Exception as e:      # noqa: BLE001 - a read-out never breaks a run
                rep.setdefault("schemes", {})[s.name] = dict(error=f"{type(e).__name__}: {e}")
    return rep
