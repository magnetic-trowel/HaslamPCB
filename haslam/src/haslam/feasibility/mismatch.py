# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Are a benchmark task's rules the rules its design was drawn to?

`check(task_board, human, author)` compares, per rule (haslam.feasibility.stated.DIMS), three things:
- the value the task is judged by (the task's own project files);
- whether the design states that rule at all (`author`: the board as its author left it), and what its source file
  says (haslam.feasibility.stated.read_source);
- what the human copper does: how many nets it breaks the rule on, and the value it keeps instead.

Verdicts per rule:
- source_looser: the source file states a finer value than the task's. A fact, whatever the copper does.
- unstated_default: the task's value is KiCad's default, no file of the design sets it, and the human copper is
  finer. Nobody asked for the rule, and its own designer did not meet it.
- stated_not_used: the design states the rule, but its copper is habitually finer: the value most net pairs (or nets)
  keep lies below the rule. A decision, not a proof: the project file may be from another revision.
- stated_exception: most of the copper keeps the stated rule, but the places that do not share one finer value:
  a deliberate local choice, often at one connector. Reported for a decision, never corrected on its own.
- mistakes: the design states the rule, most of its copper keeps it, and the places that do not share no value:
  ordinary human errors. The rule stands.
- not_counted: KiCad counts no error for this rule on the human layout: the project ignores the check, or a custom
  rule (.kicad_dru) loosens it where the copper needs it. Pass the layout's DRC report to know the second.
- ok: the human copper keeps the rule.

Only copper a layout chooses is counted: tracks and vias against everything, pads of different parts against each
other; never two pads of one footprint (the package's pitch: finding pad_spacing_below_clearance), nor pads at the
board edge (connectors and castellations: fixed parts).

`correction` turns the mismatches into a change set for haslam.feasibility.overrides: the source's value, else the
value the human copper keeps, never finer than the board's fab builds, each with its reason, provenance, fab
class and `basis` (BASES). It only loosens: a source rule stricter than the task's is listed in the note.
`task_changes` leaves out what overrules a rule the design states: the rest are the design's own rules, which
haslambench prepare gives the benchmark task.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from shapely import STRtree
from shapely.geometry import Point

from haslam.board import kicad_file as K

from .core import TOL, _item, _kicad_skips, pad_copper, track_copper
from .design_rules import DEFAULTS, DIMS, EDGE_FLOOR, HOLE_FLOOR, read_source
from .rules import BoardRules
from .stated import stated_dims

CHECK = dict(clearance="clearance", track_width="track_width", via_diameter="via_diameter",
             via_drill="drill_out_of_range", annular="annular_width", edge_clearance="copper_edge_clearance",
             hole_clearance="hole_clearance", hole_to_hole="hole_to_hole")          # the KiCad check that counts each rule
# where a change's value comes from: the source file states it; no file of the design states the rule and the human
# copper keeps the value; the design states another value, which its copper does not keep
BASES = ("source", "human_copper", "human_copper_over_stated")
MISMATCH = ("source_looser", "unstated_default", "stated_not_used")


def _task_values(br):
    r = br.board.rules
    cs = [c.clearance for c in (r.netclasses or {}).values() if c.clearance is not None]
    return dict(clearance=max(min(cs) if cs else 0.0, r.clearance or 0.0), track_width=r.track_min or 0.0,
                via_diameter=r.via_min or 0.0, via_drill=r.via_drill_min or 0.0, annular=r.annular_min or 0.0,
                edge_clearance=r.edge_clearance or 0.0, hole_clearance=r.hole_clearance or 0.0,
                hole_to_hole=r.hole_to_hole or 0.0)


def _kept(tightest):
    """{key: its tightest value} -> (the value most keys keep, how many keep it). Values within the same
    micrometre are one value, given as the smallest of them, so a rule set to it admits them all."""
    c = Counter(round(v, 3) for v in tightest.values())
    if not c:
        return None, 0
    um, n = max(c.items(), key=lambda kv: (kv[1], kv[0]))
    return math.floor(min(v for v in tightest.values() if round(v, 3) == um) * 1e4 + 1e-3) / 1e4, n


def _summary(tightest, required):
    """The use of one rule: {who: (tightest value, the value required there)}."""
    below = {k: v for k, (v, req) in tightest.items() if v < req - TOL}
    kept, n = _kept({k: v for k, (v, _r) in tightest.items()})
    hab = sum(1 for v, req in tightest.values() if kept is not None and abs(v - kept) < TOL and v < req - TOL)
    vs = sorted(below.values())
    return dict(users=len(tightest), below=len(below), kept=kept, kept_by=n, kept_below=hab,
                min=round(vs[0], 4) if vs else None, median=round(vs[len(vs) // 2], 4) if vs else None,
                kept_among_below=_kept(below)[0], kept_among_below_by=_kept(below)[1], required=round(required, 4))


def _put(d, key, v, req):
    if key not in d or v - req < d[key][0] - d[key][1]:
        d[key] = (v, req)


def usage(br, human):
    """What the human layout `human` (a loaded board) does under the rules `br`: {dimension: _summary}."""
    copper, vals = br.copper, _task_values(br)
    items = pad_copper(human, copper) + track_copper(human, copper)
    out = {}
    # clearance: the tightest gap of each pair of nets, up to twice the rule (further apart, the rule did not act)
    reach = 2 * max([c.clearance or 0.0 for c in (br.board.rules.netclasses or {}).values()] + [vals["clearance"]])
    use = {}
    by = {}
    for n, it in enumerate(items):
        by.setdefault(it[1], []).append(n)
    for ns in by.values():
        geoms = [items[n][0] for n in ns]
        ia, ib = STRtree(geoms).query(geoms, predicate="dwithin", distance=reach)
        for a, b in zip(ia.tolist(), ib.tolist()):
            A, B = items[ns[a]], items[ns[b]]
            if a >= b or not A[2] or not B[2] or A[2] == B[2] or _kicad_skips(human, A, B) or \
                    (A[3] is not None and A[3] == B[3]):
                continue
            req = br.clearance(_item(br, human, A), _item(br, human, B), A[1])
            gap = A[0].distance(B[0])
            if gap > TOL and gap <= 2 * req:
                _put(use, tuple(sorted((A[2], B[2]))), gap, req)
    out["clearance"] = _summary(use, vals["clearance"])
    use = {}
    for t in human.tracks:
        if t.layer in copper and t.net:
            req = br._eval("track_width", br.track_item(t.net, t.layer), None, t.layer)
            _put(use, t.net, t.width, min(c.min or 0.0 for c in req))
    out["track_width"] = _summary(use, vals["track_width"])
    for dim, f in (("via_diameter", lambda v: v.size), ("via_drill", lambda v: v.drill),
                   ("annular", lambda v: (v.size - v.drill) / 2)):
        use = {}
        for v in human.vias:
            if v.net and v.type == "through" and v.drill:
                _put(use, v.net, f(v), vals[dim])
        out[dim] = _summary(use, vals[dim])
    # copper to the board edge: tracks and vias (pads belong to the parts)
    edges = [p.boundary for p in human.outline or [] if p is not None and not p.is_empty]
    use = {}
    e = vals["edge_clearance"]
    if edges:
        tree = STRtree(edges)
        for g, _l, net, fi, *_ in items:
            if fi is None and net:
                d = g.distance(edges[tree.nearest(g)])
                if TOL < d <= 2 * e:
                    _put(use, net, d, e)
    out["edge_clearance"] = _summary(use, e)
    # hole walls to copper of other nets, and to each other
    holes = [(v.x, v.y, v.drill, v.net, None) for v in human.vias if v.drill] + \
            [(p.x, p.y, p.drill, p.net, fi) for fi, fp in enumerate(human.footprints) if fp.on_board
             for p in fp.pads if p.drill and not p.slot and not any(p.offset or (0, 0))]
    pts = [Point(h[0], h[1]) for h in holes]
    for dim, geoms, meta in (("hole_clearance", [it[0] for it in items], [(it[2], it[3], 0.0) for it in items]),
                             ("hole_to_hole", pts, [(h[3], h[4], h[2] / 2) for h in holes])):
        req, use = vals[dim], {}
        if pts and req > 0:
            far = max(h[2] for h in holes) + 2 * req
            ia, ib = STRtree(geoms).query(pts, predicate="dwithin", distance=far)
            for a, b in zip(ia.tolist(), ib.tolist()):
                net, fi, r2 = meta[b]
                h = holes[a]
                if (dim == "hole_to_hole" and a >= b) or (h[4] is not None and h[4] == fi) or \
                        (dim == "hole_clearance" and (not net or net == h[3])):
                    continue
                gap = pts[a].distance(geoms[b]) - h[2] / 2 - r2
                if TOL < gap <= 2 * req:
                    key = tuple(sorted((h[3] or "", net or ""))) if dim == "hole_clearance" else (min(a, b), max(a, b))
                    _put(use, key, gap, req)
        out[dim] = _summary(use, req)
    return out


def class_sizes(br, human):
    """Net classes whose track width or via their own copper does not use: [dict(netclass, what, class_value, kept,
    nets, of, predefined)]. A class size is no DRC rule (the rules' minimums are), but routers lay it: a class left
    at 0.2 mm by a designer who drew every net at 0.09 mm makes the board needlessly tight. A net's width is the one
    most of its length has; `predefined`: the project lists the size among its predefined ones."""
    r = br.board.rules
    width, via = {}, {}
    for t in human.tracks:
        if t.net and t.layer in br.copper:
            width.setdefault(t.net, Counter())[round(t.width, 4)] += math.dist(t.start, t.end)
    for v in human.vias:
        if v.net and v.type == "through":
            via.setdefault(v.net, Counter())[(round(v.size, 4), round(v.drill, 4))] += 1
    out = []
    for what, use in (("track_width", width), ("via", via)):
        by = {}
        for net, c in use.items():
            by.setdefault(br.netclass(net), []).append(c.most_common(1)[0][0])
        for name, vs in sorted(by.items()):
            c = (r.netclasses or {}).get(name)
            own = c and (c.track_width if what == "track_width" else (c.via_diameter, c.via_drill))
            if "," in name or not own or (what == "via" and None in own):
                continue       # a composite class: its members are listed
            finer = [v for v in vs if (v < own - TOL if what == "track_width" else
                                       v[0] < own[0] - TOL and v[1] <= own[1] + TOL)]
            if 2 * len(finer) <= len(vs):
                continue
            kept, n = Counter(finer).most_common(1)[0]
            listed = (r.track_widths if what == "track_width" else r.via_sizes) or []
            pre = any(abs(w - kept) < TOL for w in listed) if what == "track_width" else \
                any(abs(a - kept[0]) < TOL and abs(b - kept[1]) < TOL for a, b in listed)
            out.append(dict(netclass=name, what=what, class_value=own, kept=kept, nets=n, of=len(vs), predefined=pre))
    return out


def _verdict(dim, task, stated, src, use):
    if src is not None and src < task - 1e-6:
        return "source_looser"
    if not use["below"]:
        return "ok"
    if stated is None and src is None and abs(task - DEFAULTS[dim]) < 1e-6:
        return "unstated_default"
    if use["kept_below"] * 2 > use["kept_by"]:
        return "stated_not_used"           # the value most users keep is one the rule forbids
    return "stated_exception" if use["below"] > 1 and use["kept_among_below_by"] * 2 > use["below"] else "mistakes"


def _counted_errors(report):
    """{KiCad check: errors} of a kicad-cli DRC report (JSON), or None without one."""
    if report is None or not Path(report).exists():
        return None
    return Counter(v.get("type") for v in json.loads(Path(report).read_text()).get("violations") or []
                   if v.get("severity") == "error")


def check(task_board, human, author=None, source=None, fab=None, human_drc=None):
    """The rule comparison of one task.
    task_board: the task's board, its project files beside it; human: the reference layout; author: the board as its
    author published it (default: human); source: the original design or project file, when there is one;
    human_drc: KiCad's DRC report of the human layout under the task's rules."""
    tb = K.load(task_board)
    br = BoardRules(tb, task_board, fab=fab)
    hb = tb if Path(human) == Path(task_board) else K.load(human)
    says = stated_dims(author or human)
    src = read_source(source) if source else None
    vals, use = _task_values(br), usage(br, hb)
    rules = {}
    errs = _counted_errors(human_drc)
    for dim in DIMS:
        sv = (src or {}).get("values", {}).get(dim)
        rules[dim] = dict(task=round(vals[dim], 5), stated_by=says.get(dim), source=sv,
                          source_text=(src or {}).get("text", {}).get(dim), human=use[dim],
                          verdict=_verdict(dim, vals[dim], says.get(dim), sv, use[dim]) if br.counted(CHECK[dim])
                          else "not_counted")
        if errs is not None and sv is None and use[dim]["below"] and not errs[CHECK[dim]]:
            rules[dim]["verdict"] = "not_counted"
    bad = [d for d in DIMS if rules[d]["verdict"] in MISMATCH]
    return dict(board=str(task_board), fab=br.prof["name"], layers=br.nlay,
                source=None if src is None else dict(format=src["format"], file=src["file"]), rules=rules,
                class_sizes=class_sizes(br, hb), mismatch=bad, broken_by_human=[d for d in bad if rules[d]["human"]["below"]])


# ----------------------------------------------------------------------------- the correction
_FAB_PARAM = dict(clearance="space", track_width="track")


def _finest(br, dim):
    if dim in _FAB_PARAM:
        return br.floor[_FAB_PARAM[dim]]
    if dim in ("via_diameter", "via_drill"):
        return br.floor["via"][dim == "via_drill"]
    return {"edge_clearance": EDGE_FLOOR, "hole_to_hole": HOLE_FLOOR}.get(dim, 0.0)


def _human_value(use):
    """The value the copper below the rule keeps: the one most of it shares, else (no value repeats) its median."""
    return use["kept_among_below"] if use["kept_among_below_by"] > 1 else math.floor(use["median"] * 1e4 + 1e-3) / 1e4


def correction(rep, task_board, provenance, decided_by, also=(), class_sizes=False, fab=None):
    """The change set (haslam.feasibility.overrides) that gives the task its design's own rules, or None when no
    rule is mismatched. `provenance`: where the source rules were read (repository file at the pinned commit);
    `also`: stated_exception rules the caller decided to loosen as well; class_sizes: also set the net classes to
    the predefined sizes their copper uses."""
    br = BoardRules(K.load(task_board), task_board, fab=fab)
    dims = [d for d in DIMS if d in rep["mismatch"] or d in also]
    val, why, basis = {}, {}, {}
    for d in dims:
        x = rep["rules"][d]
        use, src = x["human"], x["verdict"] == "source_looser"
        v = x["source"] if src else _human_value(use)
        low = _finest(br, d)
        clip = f"; raised from {v:g} to the finest the fab builds" if v < low else ""
        val[d] = v = round(max(v, low), 4)
        if v >= x["task"] - 1e-6:
            del val[d]
            continue
        how = f"the source states {x['source_text']} ({provenance})" if src else \
            (f"no file of the design states this rule: {x['task']:g} mm is KiCad's default" if not x["stated_by"]
             else f"{x['stated_by']} states {x['task']:g} mm but the design's copper does not keep it")
        basis[d] = BASES[0 if src else 2 if x["stated_by"] else 1]
        why[d] = how + (f"; the human copper is finer on {use['below']} of {use['users']} (tightest {use['min']:g}, "
                        f"most often {use['kept_among_below']:g} mm)" if use["below"] else
                        "; the human copper happens to keep the task's value") + clip
    out = []

    def add(rule, value, param, reason, basis, **kw):
        out.append(dict(rule=rule, value=value, **kw, basis=basis, reason=reason, finding="rule_mismatch",
                        **(br.label(param, tuple(value) if isinstance(value, list) else value) if param else
                           dict(fab=br.prof["name"], fab_class="standard", fab_cost="no surcharge")),
                        decided_by=decided_by))
    if "clearance" in val:
        add("clearance", val["clearance"], "space", why["clearance"], basis["clearance"])
    if "track_width" in val:
        w = val["track_width"]
        add("track_width", w, "track", why["track_width"], basis["track_width"], scope="board")
        kept = rep["rules"]["track_width"]["human"]["kept"]
        cw = max(kept or 0.0, w)
        if any((c.track_width or 0) > cw + 1e-6 for c in (br.board.rules.netclasses or {}).values()) and \
                not rep["rules"]["track_width"]["stated_by"]:
            add("track_width", cw, "track", "the net-class width is KiCad's default too; most nets of the human "
                                            f"copper are drawn {kept:g} mm wide", BASES[1])
    if {"via_diameter", "via_drill", "annular"} & set(val):
        r = rep["rules"]
        D, d = (val.get(k, r[k]["task"]) for k in ("via_diameter", "via_drill"))
        ring = val.get("annular", r["annular"]["task"])
        add("via", [round(max(D, d + 2 * ring), 4), d], "via",
            "; ".join(f"{k}: {why[k]}" for k in ("via_diameter", "via_drill", "annular") if k in val),
            "+".join(b for b in BASES if b in {basis[k] for k in ("via_diameter", "via_drill", "annular") if k in val}))
        # the change above lowers the net classes' via to the new minimum; the via the design lays may be larger
        # (and cheaper to drill)
        least, cls = out[-1]["value"], (br.board.rules.netclasses or {}).get("Default")
        kept = [r[k]["human"]["kept"] for k in ("via_diameter", "via_drill")]
        if cls and None not in kept and not r["via_diameter"]["stated_by"]:
            v = [max(a, min(b, c)) for a, b, c in zip(least, kept, (cls.via_diameter, cls.via_drill))]
            if v != least:
                add("netclass_via", v, "via", f"the rule above is the minimum; most nets of the human copper use "
                                              f"{kept[0]:g}/{kept[1]:g} mm vias", BASES[1],
                    scope="netclass:Default")
    for d in ("edge_clearance", "hole_clearance", "hole_to_hole"):
        if d in val:
            add(d, val[d], None, why[d], basis[d])
    for c in rep["class_sizes"] if class_sizes else ():
        if c["predefined"]:
            v = c["kept"]
            add("track_width" if c["what"] == "track_width" else "netclass_via", v if c["what"] == "track_width" else
                list(v), "track" if c["what"] == "track_width" else "via",
                f"the net class says {c['class_value']}, but {c['nets']} of the class's {c['of']} routed nets use "
                f"{v}, a size the project itself predefines ({provenance})", BASES[2], scope=f"netclass:{c['netclass']}")
    if not out:
        return None
    strict = [f"{d}: source {x['source']:g} against the task's {x['task']:g} ({x['source_text']})"
              for d, x in rep["rules"].items() if x["source"] is not None and x["source"] > x["task"] + 1e-6]
    return dict(changes=out, note="task rules corrected to the design's own (haslam.feasibility.mismatch). "
                + ("Source rules stricter than the task's, not applied: " + "; ".join(strict) if strict else
                   "No source rule is stricter than the task's."))


def task_changes(cs):
    """The part of a change set (`correction`) that is the benchmark task's rules by default: what the source states and
    what no file of the design states. A change that overrules a rule the design states (basis
    human_copper_over_stated) stays a choice (haslamres exp create --overrides). None when nothing is left."""
    keep = [c for c in cs["changes"] if BASES[2] not in c["basis"].split("+")]
    return dict(cs, changes=keep) if keep else None
