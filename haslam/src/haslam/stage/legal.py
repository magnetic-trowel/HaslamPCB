# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Legality contract of a synthesized stage (PST13, docs/topics/architecture/power-stage-human-parity.md).

A candidate is legal when KiCad itself, on the board as written (kicad-cli DRC with --refill-zones: KiCad's own
fill, not the synthesizer's raster), finds

- no net with more unconnected items than on the reference board (the human board the stage replaces): every
  stage net and every satellite net is one connected component wherever the reference has it so, and
- no DRC error type more often than on the reference.

`check` only reads; repairs are made by haslam.stage.copper.synthesize(repair=True), which calls `check` after each
attempt and records what it changed. The DRC report's item positions are returned (`unconnected`, `errors`) so a
repair can act where KiCad found the fault.
"""
from __future__ import annotations

from collections import defaultdict
import re
import tempfile
from pathlib import Path


def _net_of(desc):
    if "[" in desc and "]" in desc:
        return desc[desc.index("[") + 1:desc.index("]")]
    return None


def summarize(rep):
    """(error count per type, unconnected count per net, unconnected items, error items) of a DRC report."""
    by_type, by_net, unc, errs = {}, {}, [], []
    for v in rep.get("violations") or []:
        if v.get("severity") != "error":
            continue
        by_type[v.get("type")] = by_type.get(v.get("type"), 0) + 1
        errs.append(dict(type=v.get("type"), items=[dict(net=_net_of(it.get("description") or ""),
                                                         pos=((it.get("pos") or {}).get("x"), (it.get("pos") or {}).get("y")),
                                                         uuid=it.get("uuid"), description=it.get("description"))
                                                    for it in v.get("items") or []]))
    for u in rep.get("unconnected_items") or []:
        items = u.get("items") or []
        nets = {_net_of(it.get("description") or "") for it in items} - {None}
        net = sorted(nets)[0] if nets else None
        by_net[net] = by_net.get(net, 0) + 1
        unc.append(dict(net=net, items=[dict(pos=((it.get("pos") or {}).get("x"), (it.get("pos") or {}).get("y")),
                                             uuid=it.get("uuid"), description=it.get("description"))
                                        for it in items]))
    return by_type, by_net, unc, errs


def thermal_delta(rep, reference):
    """Match starved thermals by KiCad object identities and copper layer.

    A footprint can move or a spoke count can change without changing the
    affected pad and zone. Never identify a thermal by proximity, order in a
    report, or the excess of the total counts. Retain unmatched evidence if
    an old KiCad report omitted the object IDs.
    """
    def index(report):
        known, unknown = defaultdict(list), []
        for v in report.get("violations") or []:
            if v.get("type") != "starved_thermal" or v.get("severity") != "error":
                continue
            items = v.get("items") or []
            row = summarize({"violations": [v]})[3][0]
            row["description"] = v.get("description") or ""
            if not items or any(not (i.get("uuid") or "").strip("0-") for i in items):
                unknown.append(row)
                continue
            ids = tuple(sorted(i["uuid"] for i in items))
            layer = re.search(r"\blayer\s+([^;,()]+)", row["description"])
            known[ids, layer.group(1).strip() if layer else None].append(row)
        return known, unknown

    before, unpaired_before = index(reference or {})
    after, unpaired_after = index(rep)
    introduced, resolved, persistent = [], [], 0
    for key in dict.fromkeys((*before, *after)):
        prior, current = before[key], after[key]
        matched = min(len(prior), len(current))
        persistent += matched
        introduced.extend(current[matched:])
        resolved.extend(prior[matched:])
    if unpaired_before or unpaired_after:
        # An unidentified item could match any one of the remaining rows.
        unpaired_before.extend(resolved)
        unpaired_after.extend(introduced)
        introduced, resolved = [], []
    return dict(introduced=introduced, resolved=resolved, persistent=persistent,
                unidentified_before=unpaired_before, unidentified_after=unpaired_after)


def compare(rep, reference):
    """Legality of DRC report `rep` against `reference` (a report of the reference board)."""
    t1, n1, unc, errs = summarize(rep)
    t0, n0, _u0, _e0 = summarize(reference or {})
    new_errors = {t: c - t0.get(t, 0) for t, c in t1.items() if c > t0.get(t, 0)}
    unconnected_nets = sorted(n for n, c in n1.items() if c > n0.get(n, 0) and n is not None)
    if any(c > n0.get(None, 0) for n, c in n1.items() if n is None):
        unconnected_nets.append("")
    thermal = thermal_delta(rep, reference)
    errors = [e for e in errs if e["type"] in new_errors and e["type"] != "starved_thermal"]
    if "starved_thermal" in new_errors:
        errors.extend(thermal["introduced"] or thermal["unidentified_after"])
    return dict(ok=not new_errors and not unconnected_nets, unconnected_nets=unconnected_nets, new_errors=new_errors,
                unconnected=[u for u in unc if u["net"] in unconnected_nets],
                errors=errors, thermal_delta=thermal)


def check(board_path, cell, reference_drc, out_json=None, repairs=None):
    """KiCad's verdict on `board_path` against `reference_drc` (a DRC report dict of the reference board, or the path
    of its JSON). Returns dict(ok, unconnected_nets, new_errors, repairs, unconnected, errors, stage_nets_open):

    - unconnected_nets: nets with more unconnected items than on the reference (KiCad's fill and connectivity);
    - new_errors: {type: excess count} of error-level violations beyond the reference;
    - thermal_delta: introduced, resolved and persistent starved thermal evidence, even at equal counts;
    - unconnected / errors: the offending DRC items with net and position (for repairs);
    - stage_nets_open: which of the cell's stage nets (input rail, switch node, ground, output) are among them;
    - repairs: passed through (the list the caller's repair loop keeps), [] when none."""
    import json
    from haslam.route import drc
    if isinstance(reference_drc, (str, Path)):
        reference_drc = json.loads(Path(reference_drc).read_text())
    tmpdir = None
    if out_json is None:
        tmpdir = tempfile.TemporaryDirectory(prefix="haslam-legal-")
        out_json = Path(tmpdir.name) / "drc.json"
    try:
        rep = drc.run(str(board_path), str(out_json))
    finally:
        if tmpdir is not None:
            tmpdir.cleanup()
    res = compare(rep, reference_drc)
    stage = {n for n in (cell.get("vin") or cell.get("rail"), cell.get("sw"), cell.get("sw_out"),
                         cell.get("gnd"), cell.get("vout")) if n}
    res["stage_nets_open"] = [n for n in res["unconnected_nets"] if n in stage]
    res["repairs"] = list(repairs or [])
    return res


# the part checks and KiCad's severity of each when a project does not set one (kicad-cli 10 reports them as errors:
# tests/test_stage_legal.py test_part_conflicts_agree_with_kicad; haslam.place.problem.Problem.is_error alike)
KICAD_DEFAULT_SEVERITY = {"courtyards_overlap": "error", "pth_inside_courtyard": "error",
                          "npth_inside_courtyard": "error"}
AREA_EPS = 1e-6       # mm^2 of courtyard overlap that is one (haslam.place.exact: touching is legal)


def _part_shapes(fp):
    """({courtyard layer: geometry}, [(hole geometry, pad number, npth)]) of `fp` at its pose: the courtyards KiCad
    tests (deflated by its 5 um, haslam.board.transform.courtyard) and the drilled holes of its pads."""
    from shapely.ops import unary_union
    from haslam.board import transform
    from haslam.place.legalize import hole_shape
    cy = {}
    for which, layer in zip(("own", "opposite"), transform.courtyard_layers(fp)):
        polys = transform.courtyard(fp, which=which, deflate=transform.KICAD_COURTYARD_DEFLATE)
        if polys:
            g = unary_union(polys)
            if not g.is_empty:
                cy[layer] = g
    holes = [(transform.place_geom(hole_shape(p), fp.x, fp.y, fp.rot, fp.side), p.number, p.kind == "np_thru_hole")
             for p in fp.pads if p.drill]
    return cy, holes


def part_conflicts(board, parts=None, before=None):
    """KiCad's errors between two parts of `board`, from its geometry alone (no copper, no KiCad run): courtyards
    overlapping on a courtyard layer (courtyards_overlap) and a part's drilled hole in another part's courtyard
    (pth_inside_courtyard / npth_inside_courtyard, once per hole and part), each only where the board's project
    (else KiCad's default) makes it an error. `parts`: uuids; only pairs with one of them are checked (default
    all). `before`: a board of the same parts at other poses; a conflict it already has is not counted (the reference
    has it too). Returns [dict(type, refs, layer | pad)] in KiCad's counting: one item per report KiCad makes."""
    board_sev = getattr(board.rules, "severities", None) or {}   # the board's project rules; KiCad's default else
    on = {t for t, d in KICAD_DEFAULT_SEVERITY.items() if board_sev.get(t, d) == "error"}
    if not on:
        return []

    def find(b):
        fps = [f for f in b.footprints if f.on_board]
        sh = {f.uuid: _part_shapes(f) for f in fps}
        out = []
        for i, f in enumerate(fps):
            for g in fps[i + 1:]:
                if parts is not None and f.uuid not in parts and g.uuid not in parts:
                    continue
                (cf, hf), (cg, hg) = sh[f.uuid], sh[g.uuid]
                if "courtyards_overlap" in on:
                    for layer in sorted(set(cf) & set(cg)):
                        a, c = cf[layer], cg[layer]
                        if a.intersects(c) and a.intersection(c).area > AREA_EPS:
                            out.append(dict(type="courtyards_overlap", refs=(f.ref, g.ref), uuids=(f.uuid, g.uuid),
                                            layer=layer))
                for (holes, owner), (cy, other) in (((hf, f), (cg, g)), ((hg, g), (cf, f))):
                    for h, num, npth in holes:
                        kind = "npth_inside_courtyard" if npth else "pth_inside_courtyard"
                        if kind in on and any(h.intersects(c) for c in cy.values()):
                            out.append(dict(type=kind, refs=(owner.ref, other.ref), uuids=(owner.uuid, other.uuid),
                                            pad=num))
        return out

    def key(c):
        return c["type"], c["uuids"], c.get("layer"), c.get("pad")
    found = find(board)
    if before is not None and found:
        had = {key(c) for c in find(before)}
        found = [c for c in found if key(c) not in had]
    return [{k: v for k, v in c.items() if k != "uuids"} for c in found]
