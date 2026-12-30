# SPDX-License-Identifier: GPL-3.0-or-later
"""Order proposals by stated priorities. Keep the full measured frontier accessible."""
from collections import defaultdict

from .concepts import priorities
from .trade import direction, interval, rank, _changed_signs


GOALS = {
    "loss": ("linked_layout_W","bank_layout_band_W","layout_W","probe_W","max_drop_V"),
    "thermal": ("board_rise_K","contact_rise_K","j_eff_A_mm2"),
    "pickup": ("magnetic_V","shared_V","mutual_nH","shared_ohm","coupled_pF"),
    "sensing": ("sense_V","contact_sense_V","shared_V"),
    "loop": ("drive_area_mm2","drive_resistance_ohm","drive_copper_nH","copper_partial_nH"),
    "routing": ("uncovered_mm","j_eff_A_mm2","max_drop_V"),
    "fabrication": ("via_count","drill_sizes","outer_imbalance_mm2"),
}


def fabrication(snapshot,row):
    """Only saved geometry. Never treat removing a return plane as a cost reduction."""
    from .fills import drill_mask
    import shapely as sh
    vias = snapshot.board.vias
    axes = row["samples"]
    axes.update(via_count=[len(vias)],drill_sizes=[len({v.drill for v in vias})])
    if row.get("issues"):
        return
    surfaces = defaultdict(list)
    cut = drill_mask(snapshot)
    for layer, items in snapshot._shapes.items():
        surfaces[layer].extend(p for _,p,_ in items)
    area = {layer:float(cut(layer,sh.union_all(polys)).area)
            for layer,polys in surfaces.items() if polys}
    row["metal_mm2"] = area
    if "F.Cu" in area and "B.Cu" in area:
        axes["outer_imbalance_mm2"] = [abs(area["F.Cu"]-area["B.Cu"])]


def objectives(axes,groups):
    return {g:[k for base in GOALS[g] for k in sorted(axes) if k.split("/")[0]==base]
            for g in groups}


def choose(records,baseline,goals,*,independent=True,prefer=None):
    """The first observable priority nominates. A user can name an exact probe."""
    goals = priorities(goals)
    elig = [r for r in records.values() if not r["issues"] and
            r["signature"]==records[baseline]["signature"]]
    axes = set.intersection(*(set(r["samples"]) for r in elig)) if elig else set()
    if prefer is not None and (not isinstance(prefer,str) or not prefer):
        raise ValueError("prefer must be a metric")
    requested = objectives(axes,goals)
    order = list(dict.fromkeys(k for group in requested.values() for k in group))
    axis = prefer or next(iter(order),None)
    if axis is None and elig:
        # A technical column for displaying the data. Never nominate on this fallback.
        if not axes:
            raise ValueError("no common measurement")
        fallback = min(axes)
    else:
        fallback = "probe_W"
    result = rank(records,baseline,prefer=axis or fallback,independent=independent)
    result["priorities"] = goals
    result["unobserved"] = [k for k,v in requested.items() if not v]
    if axis is None:
        result.update(recommended=None,prefer=None)
        for key in ("compared_to_parent","sign_changes"):
            result.pop(key,None)
    nominee = result.get("recommended")
    menu = result["menu"] = []
    result["verification_status"] = "needs independent evaluation" if nominee else "withheld"
    if nominee is None:
        return result
    eligible = result["records"]
    main = eligible[nominee]
    columns = list(dict.fromkeys([axis,*order,*[v[0] for v in objectives(axes,GOALS).values() if v]]))

    def offer(k,why):
        if len(menu)>=3 or any(r["id"]==k for r in menu):
            return
        values = eligible[k]
        spans = {a:interval(values,a) for a in columns}
        signs = _changed_signs(main,values)
        relative = {a:direction(span,interval(main,a)) for a,span in spans.items()}
        menu.append(dict(id=k,reason=why,ranges=spans,
                         lower=[a for a in relative if relative[a]=="lower"],
                         higher=[a for a in relative if relative[a]=="higher"],
                         overlap=[a for a in relative if relative[a]=="overlap"],
                         polarity_changes=signs,missing=values["missing"]))
    offer(nominee,axis)
    # Give each different concern a turn. A narrower mesh band or polarity
    # reversal alone cannot be advertised as a physical improvement.
    for metric in columns:
        frontier = result["frontier"]
        k = min(frontier,key=lambda i:(interval(eligible[i],metric)[1],eligible[i]["board_sha256"],i))
        if (direction(interval(eligible[k],metric),interval(main,metric))=="lower"
                and metric not in _changed_signs(main,eligible[k])):
            offer(k,metric)
    if not independent and baseline in result["frontier"]:
        offer(baseline,"unchanged")
    for k in sorted(result["frontier"],key=lambda i:(interval(eligible[i],axis)[1],
                                                    eligible[i]["board_sha256"],i)):
        if eligible[k]["board_sha256"]!=main["board_sha256"]:
            offer(k,"unresolved trade-off")
    return result


def delivery(result):
    """A compact view separates a test nomination from a verified, scoped recommendation."""
    verified = result.get("independent",{})
    nominee = result.get("nominee",result["recommended"])
    selected = nominee if verified.get("status")=="verified" and nominee==verified.get("nominee") else None
    return dict(nominee=nominee,recommended=selected,priorities=result["priorities"],
                unobserved=result["unobserved"],status=result["verification_status"],
                choices=result["menu"],retained=len(result["frontier"]),missing=result["missing"],
                withheld=result["unresolved"],independent={k:v for k,v in verified.items() if k!="axes"},
                step=("Use only for the checked probes. Inspect all warnings before release." if selected
                      else "Check the exact saved nominee with an independent native and field solver."
                      if nominee else "Resolve the missing evidence or blocked layouts."),
                scope="Lower magnitudes. Ranges span numerical samples. Use --variant all for the table, "
                      "or the full report for every candidate and unresolved trade-off.")
