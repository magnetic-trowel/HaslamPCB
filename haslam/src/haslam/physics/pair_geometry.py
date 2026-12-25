# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Width and gap of a controlled-impedance pair (or the width of one line) from the board's own stackup.

    pair_geometry(stackup, layer, planes, zdiff, gap, min_width)  -> Geometry, or NoGeometry with the reason
    for_board(board, brief)                                       -> one row per high-speed pair (stated or derived)
    hazards(rows)                                                 -> haslam.hazards entries

Where each number comes from:
- target and window: a net class named for an impedance ("USB_90R", "DIFF100"), else the interface the circuit shows
  (haslam.circuit.roles.ZDIFF, each with its source). A pair with neither has no target and gets nothing.
- cross-section: the board's stackup (haslam.board.stackup when it states none: JLCPCB's build, marked assumed), JLCPCB's
  solder mask and etch profile (its impedance calculator's guide, read 2026-12-25), solved by haslam.physics.line2d.
- gap: the clearance the pair's class already holds, which gives the narrowest pair and asks no second spacing. The
  width is then the only unknown.
- a reference: a pair has an impedance only over copper that is there along its whole length. An inner layer kept for a
  plane is that; the far side of a two-layer board, which the other tracks cut, is not. Two-layer boards therefore get a
  hazard with what they would need, never a width.

A width or a gap the design states is reported, never replaced. Lengths mm, impedances ohm.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from haslam import materials as MAT
from haslam.board import stackup as ST

from . import line2d as L2

MIL = 0.0254
# JLCPCB's impedance calculator guide (jlcpcb.com/help/article/user-guide-to-the-jlcpcb-impedance-calculator):
MASK = (1.2 * MIL, 0.6 * MIL, 3.8)      # solder mask on the laminate, on the copper, its permittivity
ETCH = 0.7 * MIL                        # a track's top is this much narrower than its base
WIDTH_TOL = 0.2                         # JLCPCB's finished width tolerance, of the width, without impedance control
GRID = 0.001                            # mm: KiCad's display resolution
CLASS_OHMS = re.compile(r"(?:^|[^0-9])(\d{2,3})\s*_?(?:R|OHMS?)(?![A-Z0-9])|(?:DIFF|ZDIFF|DP)_?(\d{2,3})(?![0-9])", re.I)


@dataclass
class Geometry:
    layer: str
    width: float
    gap: float | None
    z: float                            # ohm, at the rounded width
    z_etch: tuple                       # ohm, at WIDTH_TOL wider and narrower (the gap giving way)
    height: float                       # dielectric to the plane
    plane: str
    delay_ps_mm: float
    ok = True


@dataclass
class NoGeometry:
    layer: str
    reason: str
    ok = False


def stated_stackup(st):
    """(stackup, whether it is assumed): the board's own, or the fab's build where nobody entered one."""
    if st.source != "file":
        return (st if st.source == "assumed" else ST.fab_default(st.copper, st.thickness)), True
    u = ST.untouched_default(st.gaps, st.er, st.thickness)
    if u is None:
        return st, False
    return ST.fab_default(st.copper, u[1], st.cu_thickness if ST.edited_copper(st.cu_thickness) else None), True


def cross_section(st, layer, planes):
    """{below, above, top_plane, t, mask, etch, plane} (haslam.physics.line2d.Section) of a track on `layer` over the
    nearest of `planes` (layer names), or None when there is no plane on either side."""
    cu = list(st.copper)
    i = cu.index(layer)

    def walk(gaps, step):
        out = []
        for k in gaps:
            out.append((st.gaps[k], st.er[k]))
            other = cu[k] if step < 0 else cu[k + 1]
            if other in planes:
                return out, other
        return out, None
    up, down = walk(range(i - 1, -1, -1), -1), walk(range(i, len(cu) - 1), 1)
    sides = [s for s in (up, down) if s[1]]
    if not sides:
        return None
    near = min(sides, key=lambda s: sum(d for d, _ in s[0]))
    far, far_plane = down if near is up else up
    t = st.cu_thickness[i]
    above = tuple([(far[0][0] + t, far[0][1])] + far[1:]) if far else ()
    return dict(below=tuple(near[0][::-1]), above=above, top_plane=bool(far and far_plane), t=t,
                mask=None if far else MASK, etch=ETCH, plane=near[1])


def section(env, width, gap, pour_gap=None):
    e = {k: v for k, v in env.items() if k != "plane"}
    return L2.Section(w=width, gap=gap, pour_gap=pour_gap, **e)


def pair_geometry(st, layer, planes, target, gap, min_width, pour_gap=None):
    """The width at which a pair with `gap` (None: one line) on `layer` has impedance `target`.

    st: haslam.board.model.Stackup. planes: the layers kept as reference planes. min_width: the narrowest track the board
    allows. pour_gap: clearance of ground poured on the pair's own layer, None without one."""
    env = cross_section(st, layer, set(planes))
    if env is None:
        return NoGeometry(layer, "no reference plane: no inner layer next to it is kept as one")
    h = sum(d for d, _ in env["below"])
    of = lambda w, g: L2.solve(section(env, w, g, pour_gap))      # noqa: E731
    z_max = of(min_width, gap)[0]
    if z_max < target:
        return NoGeometry(layer, f"the narrowest track ({min_width:g} mm) over {h:.3g} mm of dielectric already gives "
                                 f"{z_max:.0f} ohm, below {target:g}")
    w = L2.width_for(section(env, min_width, gap, pour_gap), target, min_width, max(8 * h, 4 * min_width))
    if w is None:
        return NoGeometry(layer, f"no width up to {8 * h:.2g} mm reaches {target:g} ohm at a gap of {gap} mm")
    w = max(min_width, round(w / GRID) * GRID)
    z, eeff = of(w, gap)
    d = WIDTH_TOL * w
    etch = tuple(round(of(w + s * d, None if gap is None else max(gap - s * d, gap / 10))[0], 1) for s in (1, -1))
    return Geometry(layer, round(w, 4), gap, round(z, 1), etch, round(h, 4), env["plane"],
                    round(eeff ** 0.5 / MAT.C0_MM_NS * 1e3, 3))


def impedance_of(st, layer, planes, width, gap, pour_gap=None):
    """The impedance of a given width and gap (gap None: one line) on `layer`, or None without a plane."""
    env = cross_section(st, layer, set(planes))
    return round(L2.impedance(section(env, width, gap, pour_gap)), 1) if env else None


def surface_delay(st):
    """ps/mm of an outer track without a plane: half its field in the laminate, half in air."""
    return ((st.er[0] + 1) / 2) ** 0.5 / MAT.C0_MM_NS * 1e3


# --------------------------------------------------------------------------------------------- targets
def class_ohms(netclass):
    """The impedance a net class is named for, or None ('USB_90R' -> 90)."""
    m = CLASS_OHMS.search(netclass or "")
    z = float(m.group(1) or m.group(2)) if m else None
    return z if z and 40 <= z <= 150 else None


def target_of(interface, netclass=""):
    """(ohm, low, high, source) of a pair, or None."""
    from haslam.circuit.roles import ZDIFF, ZDIFF_SRC
    row = ZDIFF.get(interface) if interface in _fast() else None
    z = class_ohms(netclass)
    if z and z >= 70:                                    # below that the name states a single-ended impedance
        tol = (row[2] - row[1]) / 2 / row[0] if row else 0.10            # the fab's own +-10 % without an interface
        return z, round(z * (1 - tol), 1), round(z * (1 + tol), 1), f"net class '{netclass}'"
    return (*row, ZDIFF_SRC[interface]) if row else None


def _fast():
    from haslam.route.pairs import HS_INTERFACES
    return HS_INTERFACES


def name_pairs(names):
    """[(positive, negative, interface)] of the high-speed pairs net names alone show: they differ in the polarity
    mark (+/-, P/N, P/M) and name an interface (haslam.circuit.roles.name_iface)."""
    from haslam.circuit.roles import name_iface
    by = {n.upper(): n for n in names}
    out, seen = [], set()
    for up, n in sorted(by.items()):
        for i in range(len(up) - 1, -1, -1):
            for o in {"P": "NM", "+": "-"}.get(up[i], ""):
                m = by.get(up[:i] + o + up[i + 1:])
                if m is None or m in seen or n in seen:
                    continue
                kinds = [name_iface(x.rsplit("/", 1)[-1].upper()) for x in (n, m)]
                if kinds[0] == kinds[1] and kinds[0][0] in _fast() and kinds[0][1] != "ls":
                    out.append((n, m, kinds[0][0]))
                    seen |= {n, m}
    return out


def matters_from_mm(interface, delay_ps_mm):
    """The length from which the mismatch acts at all: the edge is still rising when the reflection is back,
    t_r / (2 x delay) (docs/topics/rules/si-fundamentals.md); None for an interface without a known edge."""
    from haslam.circuit.edges import interface_edge
    e = interface_edge(interface)
    return round(e["t_r_ns"] * 1e3 / (2 * delay_ps_mm), 1) if e and delay_ps_mm else None


# --------------------------------------------------------------------------------------------- a whole board
def reference_layers(board):
    """(layers kept as planes, whether that is assumed): inner layers with net zones over at least half the board, else
    the inner layers next to the outer ones, which the default flow makes planes (haslam.route.ref_planes)."""
    inner = list(board.stackup.copper)[1:-1]
    whole = sum(p.area for p in board.outline or [])
    area = {l: sum(z.outline.area for z in board.zones if z.net and l in z.layers and z.outline is not None) for l in inner}
    got = {l for l, a in area.items() if whole and a >= 0.5 * whole}
    return (got, False) if got else ({inner[0], inner[-1]} if inner else set(), True)


KICAD_PAIR = (0.2, 0.25)                # mm: the pair width and gap of KiCad's own Default class, which nobody chose


def stated_pair(rules, netclass, why=()):
    """What the design says of a pair's geometry: (width, gap), either None where it says nothing; (0, 0) when a custom
    rule on the pair says it (KiCad's rule engine then knows, this function does not)."""
    if any(".kicad_dru" in x for x in why):
        return 0, 0
    c, d = rules.netclasses.get(netclass), rules.netclasses.get("Default")
    if c is None:
        return None, None
    w, g = c.diff_pair_width, c.diff_pair_gap
    if w and g and (abs(w - KICAD_PAIR[0]) > 1e-6 or abs(g - KICAD_PAIR[1]) > 1e-6):
        return w, g
    if d is not None and c is not d and c.track_width and c.track_width != d.track_width:
        return c.track_width, None
    return None, None


def for_board(board, brief=None):
    """A row per high-speed pair with a target: {p, n, interface, target, window, source, netclass, layer, gap, stated
    ({width, gap, z} the rules give, z None when they leave it open), derived (a Geometry as a dict) or reason,
    matters_from_mm, assumed [what of the stackup and planes no file states]}. Outer layers only, where pairs leave
    their pins."""
    from haslam.route import pairs as PR
    if brief is None:
        from haslam.circuit import brief as B
        brief = B.build(board)
    st, assumed = stated_stackup(board.stackup)
    planes, planes_assumed = reference_layers(board)
    rules, layer = board.rules, st.copper[0]
    memo, rows = {}, []
    for pr in PR.detect(board, brief):
        nc = board.nets[pr.p].netclass or "Default"
        t = target_of(pr.interface, nc)
        if t is None:
            continue
        z, lo, hi, why = t
        c = rules.netclasses.get(nc) or rules.netclasses.get("Default")
        gap = max((c.clearance if c else 0) or 0.0, rules.clearance or 0.0) or CLEARANCE
        row = dict(p=pr.p, n=pr.n, interface=pr.interface, target=z, window=[lo, hi], source=why, netclass=nc, layer=layer,
                   gap=gap, assumed=(["stackup"] if assumed else []) + (["planes"] if planes_assumed and planes else []))
        w, s = stated_pair(rules, nc, pr.why)
        if w is not None:
            both = w and s
            row["stated"] = dict(width=w or None, gap=s or None, z=impedance_of(st, layer, planes, w, s) if both else None)
        key = (z, gap)
        if key not in memo:
            memo[key] = pair_geometry(st, layer, planes, z, gap, max(rules.track_min or 0.0, TRACK))
        g = memo[key]
        if g.ok:
            row.update(derived=asdict(g), matters_from_mm=matters_from_mm(pr.interface, g.delay_ps_mm))
        else:
            row.update(reason=g.reason, matters_from_mm=matters_from_mm(pr.interface, surface_delay(st)))
        rows.append(row)
    return rows


CLEARANCE = 0.2                      # mm: KiCad's own class clearance, for a board that has no class at all
TRACK = 0.09                         # mm: the narrowest track JLCPCB builds on multilayer 1 oz (dfm-fab-limits.md)


def hazards(rows):
    """One haslam.hazards entry per kind: rules that miss the target, rules that say nothing, no reference."""
    from haslam import hazards as H
    out = []
    name = lambda r: f"{r['p']}/{r['n']}"                                    # noqa: E731

    def note(rs):
        a = sorted({x for r in rs for x in r["assumed"]})
        return f" ({' and '.join(a)} assumed)" if a else ""

    def want(rs):
        seen = {}
        for r in rs:
            g = r["derived"]
            seen.setdefault((r["target"], g["width"], g["gap"]), g)
        return "; ".join(f"{t:g} ohm on {g['layer']}: width {w:g} mm, gap {s:g} mm" for (t, w, s), g in sorted(seen.items()))
    ev = lambda rs: dict(pairs=len(rs), target_ohm=[r["target"] for r in rs[:8]], window_ohm=[r["window"] for r in rs[:8]],      # noqa: E731
                         target_source=sorted({r["source"] for r in rs}), matters_from_mm=[r.get("matters_from_mm") for r in rs[:8]],
                         source="haslam.physics.pair_geometry")
    known = [r for r in rows if r.get("derived")]
    off = [r for r in known if (r.get("stated") or {}).get("z") and not r["window"][0] <= r["stated"]["z"] <= r["window"][1]]
    open_ = [r for r in known if not r.get("stated")]
    none = [r for r in rows if r.get("reason") and not r.get("stated")]
    if off:
        out.append(H.make("pair_impedance_off", "info", "electrical",
                          f"The width and gap the rules give {len(off)} differential pair(s) miss their impedance on the outer "
                          f"layer{note(off)}.", objects=[name(r) for r in off],
                          evidence=dict(ev(off), rule=[r["stated"] for r in off[:8]]),
                          fix=f"If the rule was not chosen on purpose: {want(off)}."))
    if open_:
        out.append(H.make("pair_impedance_unstated", "info", "electrical",
                          f"{len(open_)} differential pair(s) have an impedance target and no width or gap rule: they get the "
                          f"class's track width{note(open_)}.", objects=[name(r) for r in open_],
                          evidence=dict(ev(open_), derived=[r["derived"] for r in open_[:8]]),
                          fix=f"Give the pairs a net class with {want(open_)}, and order the board with impedance control."))
    if none:
        why = sorted({r["reason"] for r in none})
        out.append(H.make("pair_no_impedance", "info", "electrical",
                          f"{len(none)} differential pair(s) cannot have their impedance on this stackup: {'; '.join(why)}. No width "
                          "is proposed.", objects=[name(r) for r in none], evidence=ev(none),
                          fix="Keep the pairs short (their edge decides the length from which the mismatch acts), pour ground "
                              "under and beside them, or take a stackup with a plane next to the outer layer."))
    return out
