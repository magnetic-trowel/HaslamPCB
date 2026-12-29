# SPDX-License-Identifier: GPL-3.0-or-later
"""When a copper join depends on the coordinate lattice, measure both versions."""
from copy import copy
import math

import shapely as sh

# KiCad stores board coordinates in integer nanometres. Opposite rounding of
# two points can change their separation by at most one grid cell diagonal.
NM = 1e-6
CELL = math.sqrt(2)*NM


def _topology(g):
    return sh.get_num_geometries(g), int(sum(sh.get_num_interior_rings(sh.get_parts(g))))


def probe(shapes):
    """Return a sensitivity copy only. Never alter saved connectivity or fill."""
    if len(shapes)<2:
        return None
    tree = sh.STRtree(shapes)
    # Isolated islands are unaffected by a change in overlay precision.
    groups = set()
    for i,g in enumerate(shapes):
        for j in tree.query(g,predicate="dwithin",distance=CELL):
            if i < j:
                groups.update((i,int(j)))
    if not groups:
        return None
    touching = [shapes[i] for i in sorted(groups)]
    exact = sh.union_all(touching)
    snapped = sh.union_all(touching,grid_size=NM)
    left,right = _topology(exact),_topology(snapped)
    # Small changes of vertex position are expected. A change of connectivity,
    # hole count, or length beyond the sum of endpoint displacements is not.
    delta = snapped.length-exact.length
    if left==right and abs(delta)<=CELL*max(sh.get_num_coordinates(exact),sh.get_num_coordinates(snapped)):
        return None
    replacement = [g for i,g in enumerate(shapes) if i not in groups]
    replacement.extend(g for g in sh.get_parts(snapped) if g.area>0)
    detail = dict(grid_mm=NM,components=[int(left[0]),int(right[0])],holes=[left[1],right[1]],
                  boundary_mm=[exact.length,snapped.length],area_change_mm2=snapped.area-exact.area)
    return replacement,detail


def inspect(fills):
    variants, alerts = {},[]
    for net, layers in fills.items():
        if not net:
            continue
        for layer, polygons in layers.items():
            try:
                result = probe(polygons)
            except sh.errors.GEOSException:
                alerts.append(dict(net=net,layer=layer,error="could not check fill overlay precision"))
                continue
            if result:
                other, detail = result
                variants.setdefault(net,dict(layers))[layer] = other
                alerts.append(dict(net=net,layer=layer,**detail))
    return variants,alerts


def measure(snapshot, net, injection, pitch, film):
    """Use identical terminals and conductors except for the alternate fill union."""
    alt = copy(snapshot)
    alt.fills = {**snapshot.fills,net:snapshot.grid_variants[net]}
    try:
        trial = alt.solve(net,injection,pitch=pitch,film=film)
    except (sh.errors.GEOSException,ArithmeticError,ValueError) as exc:
        return dict(error=str(exc))
    return {key:trial[key] for key in ("error","drop_V","loss_W","rise_K",
                                       "concentration_W_A2_mm4","j_eff_A_mm2") if key in trial}


def notice(report, out, limit=3):
    alerts = report["connectivity"].get("fill_precision")
    if not alerts:
        return
    examples = alerts[:limit or None]
    out["fill_precision"] = dict(count=len(alerts),examples=examples,
        action="Inspect near-coincident same-net fill edges. Copper union changes at 1 nm precision. "
               "Compare both DC solves and regenerate the join before relying on a ranking.")
    for net in sorted({a["net"] for a in examples}):
        row = report["results"].get(net,{})
        if "grid_check" in row:
            fine = row.get("refinement",{})
            out["fill_precision"].setdefault("loss_W",{})[net] = [
                [v.get("loss_W"),v.get("grid_check",{}).get("loss_W")] for v in (row,fine) if v]
