# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, placement-facing observations from a saved route, usable without the lab."""

from math import hypot


def number(value):
    return float(f"{value:.5g}")


def samples(row, key):
    return [number(v[key]) for v in (row, row.get("refinement", {})) if key in v]


def _loaded(row):
    """Localize extreme terminal span. Avoid assigning a branch current in parallel copper."""
    currents = row["injection_A"]
    terminals = {k:row["pad_V"][k] for k,i in currents.items() if i}
    high, low = max(terminals,key=terminals.get), min(terminals,key=terminals.get)
    out = dict(loss_W=samples(row,"loss_W"), drop_V=samples(row,"drop_V"),
               widest_voltage_span=[high,low], sheet_W={layer:number(w)
               for layer,w in row.get("sheet_loss_W",{}).items()})
    # Exact fixed-current differential for an infinitesimal conductance in
    # parallel. The old endpoint voltage is not a forecast for a finite edit.
    out["initial_saving_W_per_S"] = number((terminals[high]-terminals[low])**2)
    if row.get("vias"):
        x,y,layer,i,w = max(row["vias"],key=lambda x:x[4])
        out["costliest_barrel_segment"] = dict(at=[number(x),number(y)],layer=layer,
                                                abs_A=number(abs(i)),W=number(w))
    if row.get("mesh_peaks"):
        r = max(row["mesh_peaks"],key=lambda r:hypot(*r["J_A_mm2"]))
        out["inspect_near_mm"] = [r["layer"],*[number(x) for x in r["xy_mm"]]]
    if fine:=row.get("refinement"):
        if fine.get("same_mesh") or fine.get("error") or not fine.get("denser"):
            out["refinement_unconfirmed"] = True
    return out


def tap_role(row, spec):
    """Classify an observation under the declared load alone, without guessing circuit intent."""
    currents = row.get("injection_A")
    if not isinstance(currents,dict) or not currents:
        return None
    pins = [spec[k] for k in ("positive","negative")]
    loaded = [p for p in pins if currents.get(p)]
    role = ("unloaded_pair","tap_to_loaded_pad","loaded_pair")[len(loaded)]
    if len(loaded)==2 and {p for p,i in currents.items() if i}==set(pins):
        role = "end_to_end"
    return dict(role=role, loaded_pads=loaded, unloaded_pads=[p for p in pins if p not in loaded])


def _tap_feedback(taps,results):
    rows = {}
    for name,spec in taps:
        if not all(k in spec for k in ("net","positive","negative","sense_V")):
            continue
        row = results.get(spec["net"],{})
        role = tap_role(row,spec)
        if role:
            detail = rows[name] = dict(net=spec["net"], positive=spec["positive"],
                                        negative=spec["negative"],**role)
            fine = spec.get("refinement",{})
            if fine.get("sign_reversal"):
                detail["polarity_unresolved"] = True
            if spec.get("one_port"):
                detail["ideal_boundary"] = True
    return rows


def _coupling(row):
    fine = row.get("refinement",{})
    out = {k:samples(row,k) for k in ("drive_area_mm2","receiver_area_mm2","drive_resistance_ohm","drive_copper_nH",
            "magnetic_V","shared_V","mutual_nH","copper_partial_nH","shared_ohm") if k in row}
    legs = row.get("drive",{}).get("legs",[])
    out["drive_legs"] = [[leg["net"],leg["source"],leg["sink"],number(leg["resistance_ohm"])]
                         for leg in sorted(legs,key=lambda leg:-leg["resistance_ohm"])]
    if "receiver" in row:
        shared = {}
        for leg in row["receiver"]["legs"]:
            net = leg["net"]
            if net in row.get("shared_by_net_ohm",{}):
                shared[net] = dict(measure=[leg["source"],leg["sink"]],
                    ohm=[number(r["shared_by_net_ohm"][net]) for r in (row,fine)
                         if net in r.get("shared_by_net_ohm",{})])
        if shared:
            out["shared_copper"] = shared
            if any(len(e["ohm"])==2 and e["ohm"][0]*e["ohm"][1]<0 for e in shared.values()):
                out["term_polarity_uncertain"] = True
        else:
            out["no_common_net"] = not row.get("shared_by_net_ohm")
    if row.get("unverified_links"):
        out["check_external_links"] = True
    if any(r.get("closure_sensitive") for r in (row,fine)):
        out["check_component_closure"] = "Board-only and closed transfer differ in sign"
    if err:=row.get("copper_partial_error"):
        out["check_copper_partial_error"] = err
    for key in ("copper_partial_error","copper_partial_unresolved","error","sign_reversal","unrefined_legs","same_node_counts"):
        if fine.get(key):
            out["check_"+key] = fine[key]
    return out


def feedback(report, limit=3):
    """No solver rerun. The diagnostic view must retain missing and conditional evidence."""
    c = report["connectivity"]
    broken = [n for n in ("split_nets","possible_shorts","refill_required") if c.get(n)]
    if any(z.get("status")!="saved_unverified" for z in report.get("zone_layers",())):
        broken.append("incomplete fill")
    if broken:
        return dict(blocked=broken,step="Repair connections and refill the project before ranking physics.")
    tests = report.get("checks",{})
    out = {}
    for category, group in (("dc",report.get("results",{})), *tests.items()):
        for name,record in group.items():
            if not isinstance(record,dict):
                continue
            failed = record.get("error") or record.get("refinement",{}).get("error")
            if failed:
                out.setdefault("unresolved",{})[category+"/"+name] = failed
    rails = sorted(((n,r) for n,r in report.get("results",{}).items()
                    if r.get("injection_A") and "pad_V" in r and "loss_W" in r),
                   key=lambda p:-max(samples(p[1],"loss_W")))
    def trim(rows):
        return rows[:limit] if limit else rows
    if rails:
        out["dc"] = {n:_loaded(r) for n,r in trim(rails)}
        out["loaded_net_count"] = len(rails)
        out["dc_test"] = ("Keep a broad path between high and low potential contacts. Test a move or rotation "
                          "that clears both that path and its return. W/S is a local derivative at fixed currents. "
                          "Mesh peak positions are hints, not trace ratings.")
    if loops:=tests.get("loops"):
        out["loops"] = {n:_coupling(r) for n,r in trim(list(loops.items())) if "drive" in r}
        out["loop_count"] = len(loops)
        out["loop_test"] = ("Face the drive contacts toward each other. Give both legs room. "
            "Keep the receiver pair tight and its reference off the driven return path. "
            "Compare signed magnetic and common-net drops separately. Each drive leg lists net, from, to, ohms.")
    if taps:=tests.get("sense"):
        out["sense_V"] = {n:samples(r,"sense_V") for n,r in trim(list(taps.items())) if "sense_V" in r}
        out["sense_count"] = len(taps)
        roles = _tap_feedback(trim(list(taps.items())),report.get("results",{}))
        if roles:
            out["tap_roles"] = roles
            out["tap_test"] = ("For loaded pads compare their path and return drops. "
                "For an unloaded tap keep its branch out of force-current copper up to its intended "
                "landing. Check real contact extent, input current and polarity before relying on cancellation.")
    if "board" in tests.get("heat",{}):
        from .readback import heat_notice as notice
        out["temperature"] = notice(tests["heat"]["board"])
    if c.get("conditional_nets"):
        out["check_refill"] = sorted(c["conditional_nets"])
    if c.get("contact_limits") or c.get("fill_precision"):
        out["inspect_joins"] = True
    if out:
        out["scope"] = ("Coarse then refined samples where available. Single values and locations use the first mesh "
                        "unless specified. Re-route and remeasure each proposal. No AC or EMI compliance inference.")
    return out
