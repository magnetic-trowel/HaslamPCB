# SPDX-License-Identifier: GPL-3.0-or-later
"""Advisory copper-pad distances to the saved board outline and its cutouts."""
from .anchors import mounting
import math

import shapely as sh

from haslam.board.geom import ARC_TOL
from haslam.board.transform import place_geom
from haslam.place.legalize import ARC_ERR, hole_shape, pad_shape


def _rule(rules):
    source = getattr(rules,"_edge_clearance_source",None)
    value = rules.edge_clearance if source else None
    out = dict(source=source,minimum_mm=value,
               severity=rules.severities.get("copper_edge_clearance"))
    if value is None or not math.isfinite(value):
        out.update(minimum_mm=None,uncertainty="No explicit copper-edge minimum in the saved input.")
    custom = [r["name"] for r in rules.custom if r["name"]=="(unreadable)" or
              any(c.get("type")=="edge_clearance" for c in r["constraints"])]
    if custom or rules.dru_rejected:
        out.update(setup_mm=out["minimum_mm"],minimum_mm=None,custom_count=len(custom),
                   uncertainty="Custom edge rules or an unreadable rules file need native review.")
    return out


def inspect(board, *, fixed=None):
    """Measure one worst land per pad. Through-hole faces share a witness.

    With a fixed set, check locked parts, footprint-owned Edge.Cuts and that
    additional set only. Never feed this information into placement scoring.
    """
    outline = sh.union_all(board.outline)
    rule = _rule(board.rules)
    summary = dict(rule=rule,checked=0,outside=0,below_minimum=None,advisory=True)
    alerts = []
    report = dict(summary=summary,alerts=alerts,exempt_castellated=0,
                  edge_arc_tolerance_mm=ARC_TOL,pad_arc_tolerance_mm=ARC_ERR,
                  scope="Saved pad copper against polygonal Edge.Cuts including cutouts. "
                        "Check curved edges, Margin graphics and custom exceptions in the editor.")
    if outline.is_empty or any("Edge.Cuts" in msg for msg in board.warnings):
        summary["uncertainty"] = "Missing or incomplete board outline."
        return report
    boundary = outline.boundary
    sh.prepare(outline)
    minimum = rule["minimum_mm"]
    if minimum is not None:
        summary["below_minimum"] = 0
    nearest = None
    for f in board.footprints:
        held = mounting(f) or f.locked or bool(f.edge_cuts) or (fixed is not None and f.ref in fixed)
        if fixed is not None and not held:
            continue
        for index,p in enumerate(f.pads):
            if p.kind=="np_thru_hole":
                continue
            if p.fab=="castellated":
                report["exempt_castellated"] += 1
                continue
            # Layer-specific padstack overrides can change size and offset.
            # Test the shared default land once, plus every override.
            layers = [l for l in p.layers if l.endswith(".Cu")]
            variants = [l for l in layers if l in p.layer_shapes]
            variants += [l for l in layers if l not in p.layer_shapes][:1]
            hole = hole_shape(p)
            worst = None
            for layer in variants:
                copper = pad_shape(p,layer)
                if hole is not None:
                    copper = copper.difference(hole)
                if copper.is_empty:
                    continue
                g = place_geom(copper,f.x,f.y,f.rot,f.side)
                gap = round(boundary.distance(g),6)
                order = (outline.covers(g),gap,layer)
                if worst is None or order<worst[0]:
                    worst = order,g
            if worst is None:
                continue
            (inside,gap,layer),shape = worst
            summary["checked"] += 1
            short = minimum is not None and gap<minimum
            if short:
                summary["below_minimum"] += 1
            if not inside:
                summary["outside"] += 1
            if inside and not short and (minimum is not None or nearest and nearest["clearance_mm"]<=gap):
                continue
            a,b = sh.shortest_line(shape,boundary).coords
            item = dict(ref=f.ref,pad=p.number,pad_index=index,layer=layer,fixed=held,
                        clearance_mm=gap,outside=not inside,
                        pad_xy_mm=[round(v,6) for v in a],edge_xy_mm=[round(v,6) for v in b])
            if not inside or short:
                alerts.append(item)
            else:
                nearest = item
    alerts.sort(key=lambda r:(not r["fixed"],not r["outside"],r["clearance_mm"],r["ref"],r["pad_index"]))
    if alerts or nearest:
        summary["witness"] = alerts[0] if alerts else nearest
    return report


def annotate_fixed(board,report,fixed,protected=()):
    """Compact placement witness, with all affected pads in the full report."""
    held = set(fixed)
    held.update(f.ref for f in board.footprints if mounting(f) or f.locked or f.edge_cuts or
                any(p.net in protected for p in f.pads))
    if not held:
        return report
    result = inspect(board,fixed=held)
    brief = result["summary"]
    if "witness" in brief or "uncertainty" in brief:
        report["fixed_pad_edges"] = result
        report["baseline"]["fixed_pad_edges"] = brief
    return report
