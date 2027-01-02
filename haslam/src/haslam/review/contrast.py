# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact physical contrasts for an agent reviewing the same operating state."""
from .trade import _diagnostic, _changed_signs, interval, direction


# Display conversions only. Compare unrounded samples in original units.
DIMENSIONS = {
    "probe_W": ("dc_uW",1e6), "layout_W": ("layout_uW",1e6),
    "loss_W": ("net_loss_uW",1e6), "drop_V": ("net_drop_uV",1e6),
    "rise_K": ("net_rise_K",1.),
    "max_drop_V": ("drop_uV",1e6), "board_rise_K": ("board_K",1.),
    "j_eff_A_mm2": ("j_eff_A_mm2",1.),
    "drive_resistance_ohm": ("loop_mohm",1e3), "drive_area_mm2": ("loop_mm2",1.),
    "magnetic_V": ("magnetic_uV",1e6), "mutual_nH": ("mutual_pH",1e3),
    "drive_copper_nH": ("drive_copper_nH",1.), "copper_partial_nH": ("copper_partial_pH",1e3),
    "shared_V": ("shared_uV",1e6), "shared_ohm": ("shared_uohm",1e6),
    "sense_V": ("sense_uV",1e6), "coupled_pF": ("coupling_fF",1e3),
    "contact_sense_V": ("contact_sense_uV",1e6), "contact_drop_V": ("contact_drop_uV",1e6),
    "contact_loss_W": ("contact_loss_uW",1e6), "contact_j_eff_A_mm2": ("contact_j_eff_A_mm2",1.),
    "charge_W": ("charging_uW",1e6), "pulse_W": ("pulse_uW",1e6),
    "land_warnings": ("reflow_flags",1.), "land_delta_K": ("reflow_K",1.),
    "uncovered_mm": ("uncovered_mm",1.), "area_mm2": ("exposed_mm2",1.),
    "injection_rms_A": ("injection_uA",1e6),
    "source_moment_rms_A_mm2": ("moment_A_mm2",1.),
    "linked_source_moment_rms_A_mm2": ("linked_moment_A_mm2",1.),
    "contact_rise_K": ("contact_K",1.), "coupled_tracking_pF": ("tracking_fF",1e3),
    "linked_layout_W": ("linked_layout_uW",1e6), "switching_W": ("switching_uW",1e6),
}


def caption(name):
    prefix,sep,tail = name.partition("/")
    label,factor = DIMENSIONS.get(prefix,(prefix,1.))
    return label+sep+tail, factor


def span(values, factor):
    v = [float(f"{x*factor:.5g}") for x in (min(values),max(values))]
    return v if v[0]!=v[1] else v[0]


def candidates(result):
    baseline = result["baseline"]
    records = result["records"]
    denied = result["unresolved"]
    # Show only independent physical observations when a separate signed
    # quantity is unresolved. Never rescue missing geometry or loads.
    ok, caveats = {},{}
    for key,r in records.items():
        flags = {}
        if key in denied:
            flags["withheld"] = denied[key]
            if r.get("placement_locks"):
                flags["placement_locks"]=r["placement_locks"]
            partial = _diagnostic(result,key)
            if partial:
                flags["independent_readings_only"] = True
                if partial["unresolved_signed"]:
                    flags["sign_uncertain"] = {caption(a)[0]:span(v,caption(a)[1])
                                              for a,v in partial["unresolved_signed"].items()}
                ok[key] = set(partial["diagnostic_only"])
        else:
            ok[key] = set(r["samples"])
        if changes := _changed_signs(records[baseline],r):
            flags["polarity_changed"] = changes
        if r.get("closure_sensitive"):
            flags["check_component_closure"] = r["closure_sensitive"]
        if r["missing"]:
            flags["missing"] = r["missing"]
        for signal in ("contact_limits","fill_precision","land_warnings","return_concerns"):
            if r.get(signal):
                flags["inspect_"+signal] = True
        if empty:=r.get("refill_evidence",{}).get("empty_zone_layers"):
            flags["editor_asserted_empty_layers"]=len(empty)
        if r.get("ideal_branches"):
            flags["ideal_contact_only"] = sorted(r["ideal_branches"])
        if flags:
            caveats[key] = flags
    return [baseline,*sorted(set(records)-{baseline})],ok,caveats


def contrasts(result):
    """Use all alternative labels and keep uncertainty separate from preferences."""
    keys,ok,flags = candidates(result)
    records = result["records"]
    axes = set.union(set(),*ok.values())
    preferred = result["prefer"]
    rows = {}
    separated,leaders = {},{}
    signed = {}
    suppressed = []
    complete = not result["unresolved"] and not any(r.get("fill_precision") for r in records.values())
    for a in sorted(axes,key=lambda k:(k!=preferred,k)):
        family = a.partition("/")[0]
        if a!=preferred:
            if family not in DIMENSIONS:
                suppressed.append(a)
                continue
            # Show the carrier at every declared operating corner. Keep harmonics
            # and the complete set of physical axes in the saved report.
            if (family in ("injection_rms_A","source_moment_rms_A_mm2","linked_source_moment_rms_A_mm2")
                    and a.split("/")[3:4]!=["1"]):
                suppressed.append(a)
                continue
        name,factor = caption(a)
        if name in rows:
            raise ValueError("ambiguous display axis")
        raw = [interval(records[k],a) if a in ok.get(k,()) else None for k in keys]
        if not any(raw):
            continue
        flags_axis = {}
        for k,v in zip(keys,raw):
            if not v:
                continue
            sign = records[k].get("signed",{}).get(a)
            if sign:
                signed.setdefault(name,{})[k] = span(sign,factor)
            if raw[0] and k!=keys[0]:
                d = direction(v,raw[0])
                if d in ("lower","higher"):
                    flags_axis.setdefault(d,[]).append(k)
        if flags_axis:
            separated[name] = flags_axis
        rows[name] = [span(v,factor) if v else None for v in raw]
        # Unavailable estimates cannot be used as a reason to prefer any row.
        if (complete and all(raw) and len(keys)>1 and
                not any(a in f.get("polarity_changed",()) for f in flags.values())):
            lead = [k for i,k in enumerate(keys) if all(j==i or max(raw[i])<min(x) for j,x in enumerate(raw))]
            if lead:
                leaders[name] = lead[0]
    from .complements import additions
    extra = additions(result)
    if extra:
        for item in extra["alternatives"]:
            for label in ("lower","higher","polarity_changes"):
                item[label] = [caption(m)[0] for m in item[label]]
    builds={k:records[k].get("build") for k in keys}
    build=builds[keys[0]]
    context = dict(build=build if all(v==build for v in builds.values()) else {"by_layout":builds},
                   heat_coverage=dict(
                       board=[k for k in keys if "board_rise_K" in ok.get(k,())],
                       single_net=[k for k in keys if any(a.startswith("rise_K/") for a in ok.get(k,()))],
                       scope="Listed layouts have reported estimates. Missing heat is unknown. "
                             "Single-net heating excludes other nets and components."))
    if any(a.startswith("drive_copper_nH/") for a in axes):
        context["drive_scope"] = ("Drive copper nH is a partial inductance from DC sheet and barrel currents. "
                                  "It excludes component paths and high-frequency redistribution.")
    if any(a.startswith("copper_partial_nH/") for a in axes):
        context["magnetic_scope"] = ("Copper partial uses sheet and barrel currents alone. "
                                     "Mutual adds ideal pad and component paths. Never sum the two. "
                                     "A disagreement calls for checking the return and package paths.")
    if "blank" in result:
        context["blank"] = result["blank"]
    if taps:=records[keys[0]].get("tap_roles"):
        context["tap_roles"] = taps
    metal = {}
    for k in keys[1:]:
        if changes:=records[k].get("metal_change"):
            metal[k] = {n:("same" if row.get("unchanged") else
                            [float(f"{row[a]:.5g}") for a in ("added_mm2","removed_mm2")]
                            if "unknown" not in row else "unknown") for n,row in changes.items()}
    if metal:
        context["metal_vs_input"] = dict(by_choice=metal,
                units="Saved planar copper [added, removed] mm². Check fill, holes, stack and vias separately.")
    return dict(order=keys,baseline=keys[0],measurements=rows,vs_input=separated,**context,
                preferred=result.get("recommended"),complements=extra,
                only_separated_minimum=leaders,retained=result["frontier"],missing=result.get("missing",[]),
                signed=signed,not_shown=len(suppressed),flags=flags,
                scope="First column is the input. Compare lower magnitudes one quantity at a time. "
                      "Intervals span numerical samples. Diagnostics on withheld rows do not support ranking. "
                      "Check signs, native rules, unmeasured effects and higher harmonics. Null is unknown. "
                      "A minimum on one probe does not resolve other costs or verify an operating limit.")
