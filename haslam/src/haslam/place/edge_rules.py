# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom rules (.kicad_dru) on how far a part keeps from the board edge, as KiCad's DRC evaluates them.

Measured on KiCad 10.0.7 with one part and one rule per board (tests/test_place_edge_rules.py holds the table):
- `edge_clearance` is tested for copper and silkscreen only. A rule that asks it of a courtyard, a Fab shape or a
  footprint matches nothing: KiCad reports nothing, however close the part is.
- `courtyard_clearance` is tested between courtyards only, never against Edge.Cuts.
- `physical_clearance` is tested between a drawn courtyard and Edge.Cuts, from stroke edge to stroke edge, and between
  the footprint itself (type 'Footprint', its courtyard polygon) and the edge's stroke. It is reported as `clearance`.
- The last matching rule wins, and may ask less than an earlier one.

Rules of the first two kinds that name the edge or a courtyard, and rules this reader cannot evaluate, are not held by
the placement; `unheld` names each (a hazard) with the form KiCad does check."""
from __future__ import annotations

import re
from pathlib import Path

from haslam.board.transform import courtyard_layers
from haslam.route import rules as R

KINDS = ("edge_clearance", "physical_clearance", "courtyard_clearance")
_COURTYARD = re.compile(r"\b([FB])\.(?:CrtYd|Courtyard)\b", re.I)
_PART_LAYER = re.compile(r"\b[FB]\.(?:CrtYd|Courtyard|Fab)\b|\.Type\s*==\s*'Footprint'", re.I)
_EDGE = re.compile(r"Edge\.Cuts", re.I)
_BY_REF = re.compile(r"A\.(?:intersectsCourtyard|memberOfFootprint)\('[^']+'\)|A\.Reference\s*==\s*'[^']+'")
_ALL_PADS = re.compile(r"A\.Type\s*==\s*'[Pp]ad'")
_STROKES = {}


def _text(s):
    """A condition or layer clause with both of KiCad's names of a courtyard layer written one way."""
    return _COURTYARD.sub(lambda m: f"{m.group(1).upper()}.Courtyard", s or "")


def _calls(node):
    """The functions a compiled condition calls, in lower case."""
    if not isinstance(node, (tuple, list)) or not node:
        return set()
    out = {node[2].lower()} if isinstance(node, tuple) and node[0] == "call" else set()
    return out.union(*(_calls(x) for x in node if isinstance(x, (tuple, list))))


class _Rule:
    def __init__(self, i, rule, copper):
        self.i, self.name = i, rule.get("name") or "(unnamed)"
        self.condition, self.layer = _text(rule.get("condition")).strip(), _text(rule.get("layer")).strip()
        self.mins = {c["type"]: float(c["min"]) for c in rule.get("constraints") or []
                     if c.get("type") in KINDS and isinstance(c.get("min"), (int, float))}
        self.counts = str(rule.get("severity") or "error").lower() not in R.NON_ERROR
        self.on = R._layer_test(self.layer, copper)
        self.why = ""                   # why it cannot be evaluated here
        self.ast = None
        if self.condition:
            try:
                self.ast = R.compile_condition(self.condition)
            except ValueError as e:
                self.why = str(e)
            calls = _calls(self.ast)
            if calls & R.GEOMETRIC:
                self.why = "it asks where a part is"
            elif calls - set(R._KNOWN_FNS):
                self.why = "it calls " + ", ".join(sorted(calls - set(R._KNOWN_FNS)))

    def matches(self, kind, a, b, layer, ctx):
        """Whether KiCad applies the rule to items a and b (either way round), tested on `layer`."""
        if self.on is not None and not self.on(layer):
            return False
        if self.ast is None:
            return not self.why
        return any(R.truth(R.ev(self.ast, R.Ctx(x, y, layer, kind, False, ctx))) for x, y in ((a, b), (b, a)))


def _item(kind, layer, fp=None, **kw):
    it = dict(type=kind, own_layer=layer, layers=[layer], copper=False, connected=False, **kw)
    if fp is not None:
        it.update(ref=fp.ref, lib=fp.lib_id, value=fp.value)
    return it


def strokes(board):
    """(widest Edge.Cuts stroke, {(footprint uuid, courtyard layer as the file has it): widest stroke}) in mm, read
    from the board file: the loader keeps the shapes without their strokes. Cached per file version."""
    from haslam.board.kicad_file import _f, first, parse_board, value
    try:
        st = Path(board.path).stat()
    except (OSError, TypeError, AttributeError):
        return 0.0, {}
    key = (str(board.path), st.st_size, st.st_mtime_ns)
    if key not in _STROKES:
        edge, own = 0.0, {}

        def width(g):
            s = first(g, "stroke")
            return _f(value(s, "width") if s is not None else value(g, "width"), 0.0)
        for g in parse_board(Path(board.path).read_text(encoding="utf-8")):
            if type(g) is not list or not g:
                continue
            if str(g[0]).startswith("gr_") and value(g, "layer") == "Edge.Cuts":
                edge = max(edge, width(g))
            elif g[0] in ("footprint", "module"):
                uid = value(g, "uuid") or value(g, "tstamp")
                for s in g:
                    if type(s) is list and s and str(s[0]).startswith("fp_"):
                        ly = str(value(s, "layer"))
                        if ly == "Edge.Cuts":
                            edge = max(edge, width(s))
                        elif _COURTYARD.fullmatch(ly):
                            k = (uid, _text(ly))
                            own[k] = max(own.get(k, 0.0), width(s))
        _STROKES.clear()
        _STROKES[key] = (edge, own)
    return _STROKES[key]


def read(board):
    """The board's custom rules with a constraint of KINDS, in file order."""
    r = getattr(board, "rules", None)
    copper = list(board.stackup.copper) if getattr(board, "stackup", None) else ["F.Cu", "B.Cu"]
    out = [_Rule(i, x, copper) for i, x in enumerate((getattr(r, "custom", None) if r is not None else None) or [])]
    return [x for x in out if x.mins]


def _ctx(board):
    return R.Board(copper=[], settings={}, netclasses={}, nets=set(board.nets or ()))


def _last(rules, kind, pairs, ctx):
    """The rule KiCad ends with for (a, b, layer), or None."""
    return next((r for r in reversed(rules) if kind in r.mins and not r.why
                 and r.matches(kind, *pairs, ctx)), None)


def courtyard_need(board, rules):
    """{footprint uuid: (own side, other side)}: the distance in mm from the centre line of the drawn courtyard to that
    of the board edge that satisfies the physical_clearance rules; 0.0 where none asks."""
    phys = [r for r in rules if "physical_clearance" in r.mins]
    if not phys:
        return {}
    ctx, out = _ctx(board), {}
    edge = _item("Graphic", "Edge.Cuts")
    edge_w, own_w = strokes(board)
    for fp in board.footprints:
        near, far = (l[0] for l in courtyard_layers(fp))
        need = []
        for side, polys in ((near, fp.courtyard), (far, fp.courtyard_back)):
            ly, n = f"{side}.Courtyard", 0.0
            if polys:
                w = own_w.get((fp.uuid, ly), 0.0)
                for it, half in ((_item("Graphic", ly, fp), w / 2),
                                 (_item("Footprint", f"{near}.Cu", fp), 0.0)):
                    r = _last(phys, "physical_clearance", (it, edge, ly), ctx)
                    if r is not None and r.counts and r.mins["physical_clearance"] > 0:
                        n = max(n, r.mins["physical_clearance"] + edge_w / 2 + half)
            need.append(n)
        if any(need):
            out[fp.uuid] = tuple(need)
    return out


def _by_problem(r):
    """Whether Problem._rules reads the rule's edge_clearance itself: no condition, every pad, or one footprint."""
    return not r.layer and (not r.condition or _ALL_PADS.fullmatch(r.condition) or _BY_REF.fullmatch(r.condition))


def pad_edge(board, rules):
    """{footprint uuid: {pad index: mm}} for the pads whose copper an edge_clearance rule with any other condition decides
    (a net class, a net, a layer, a pad type); the rest keep what Problem._rules reads for their part or the board."""
    edges = [r for r in rules if "edge_clearance" in r.mins]
    if all(r.why or _by_problem(r) for r in edges):
        return {}
    ctx, out = _ctx(board), {}
    edge = _item("Graphic", "Edge.Cuts")
    for fp in board.footprints:
        for k, pad in enumerate(fp.pads):
            n = board.nets.get(pad.net) if pad.net else None
            nc = (getattr(n, "netclass", None) if n is not None else None) or "Default"
            for ly in (l for l in pad.layers or () if l.endswith(".Cu")):
                for l in (("F.Cu", "B.Cu") if ly == "*.Cu" else (ly,)):
                    it = dict(type="Pad", own_layer=l, layers=list(pad.layers), net=pad.net or "", netclass=nc,
                              constituents=nc.split(","), copper=True, connected=True, ref=fp.ref, lib=fp.lib_id,
                              pad_type={"smd": "SMD", "np_thru_hole": "NPTH, mechanical", "connect": "Edge connector"}.get(
                                  pad.kind, "Through-hole"), fab_property=pad.fab or "None", drilled=bool(pad.drill))
                    r = _last(edges, "edge_clearance", (edge, it, l), ctx)
                    if r is not None and not _by_problem(r):
                        own = out.setdefault(fp.uuid, {})
                        own[k] = max(own.get(k, 0.0), r.mins["edge_clearance"] if r.counts else 0.0)
    return out


def unheld(rules, default=0.0):
    """Hazards for the rules on a part's distance to the edge that the placement does not hold. One that only permits
    less than the board's own copper-to-edge clearance (`default`) is information: the placement keeps the stricter."""
    dead, unread = [], []
    for r in rules:
        if not r.counts:
            continue
        text = f"{r.condition} {r.layer}"
        if "edge_clearance" in r.mins and _PART_LAYER.search(text):
            dead.append((r, r.mins["edge_clearance"]))
        elif "courtyard_clearance" in r.mins and _EDGE.search(text):
            dead.append((r, r.mins["courtyard_clearance"]))
        elif r.why and ("edge_clearance" in r.mins and not _by_problem(r)
                        or "physical_clearance" in r.mins and (_EDGE.search(text) or _COURTYARD.search(text))):
            unread.append((r, max(v for k, v in r.mins.items() if k != "courtyard_clearance")))
    out = []
    for r, mm in dead:
        out.append(dict(
            code="edge_rule_matches_nothing", severity="warn", category="manufacturing", objects=[r.name],
            message=(f"Rule {r.name!r} asks for {mm:g} mm between parts and the board edge in a form KiCad never tests "
                     "(edge_clearance covers copper and silkscreen, courtyard_clearance only two courtyards): neither "
                     "KiCad's DRC nor the placement holds it."),
            evidence=dict(rule=r.name, min_mm=mm, condition=r.condition[:160]),
            fix=(f"Write it as (rule \"{r.name}\" (condition \"(A.Layer == 'F.Courtyard' || A.Layer == 'B.Courtyard') && "
                 f"B.Layer == 'Edge.Cuts'\") (constraint physical_clearance (min {mm:g}mm))); both then hold it.")))
    for r, mm in unread:
        permit = "physical_clearance" not in r.mins and mm <= default
        out.append(dict(
            code="edge_rule_not_held", severity="info" if permit else "warn", category="manufacturing", objects=[r.name],
            message=(f"Rule {r.name!r} on the distance to the board edge ({mm:g} mm) is not read by the placement: {r.why}."
                     + (f" It keeps the board's {default:g} mm there, which is stricter." if permit else "")),
            evidence=dict(rule=r.name, min_mm=mm, condition=r.condition[:160]),
            fix="Read the board's DRC for it, or name the parts by reference or library in the condition."))
    return out
