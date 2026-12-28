# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Descriptive proxy checks for switch_corners8, paired within one start."""
from collections import Counter
from itertools import combinations
import statistics

from driver8 import directions


PAIRS = (("probe_uW","checked_probe_uW"), ("drop_mV","checked_drop_mV"),
         ("probe_uW","field_dc_uW"), ("probe_uW","loss.loop_ac_uW"),
         ("area_mm2","C_sw_pF"), ("overlap_mm2","C_sw_pF"), ("plate_pF","C_sw_pF"),
         ("gnd_plate_pF","gnd_mutual_pF"),
         ("plate_pF","loss.swnode_uW"), ("plate_edge_uW","loss.swnode_uW"),
         ("plate_pF","pickup.peak_mV"), ("drive_area_mm2","L_window_nH"),
         ("drive_resistance_mohm","R_loop_mohm"), ("drive_resistance_mohm","loss.loop_ac_uW"))


def rank_agreement(pairs):
    """Spearman correlation with midranks. No independence or calibration claim."""
    def ranks(values):
        ordered = sorted(values)
        return [ordered.index(v)+.5*(ordered.count(v)-1) for v in values]
    x, y = zip(*pairs)
    if len(set(x))>1 and len(set(y))>1:
        return statistics.correlation(ranks(x), ranks(y))
    return None


def within_board_order(rows):
    """Check the order of changes between route seeds of the same board."""
    count = Counter()
    for (key, x, y), (other, xx, yy) in combinations(rows, 2):
        # This panel is keyed by board-seed. The pairs share starts.
        board, sep, seed = key.rpartition("-")
        if not sep or not seed.isdigit() or board != other.rpartition("-")[0]:
            continue
        a, b = x["fine_delta"]-xx["fine_delta"], y["fine_delta"]-yy["fine_delta"]
        count["tie" if not a or not b else "same" if (a>0)==(b>0) else "opposite"] += 1
    return count


def plate_scale(points):
    """One transition per period. Keep voltage and rate at the same point."""
    return .5e-6*max(p["V_V"]**2*p["f_sw_Hz"] for p in points)  # µW/pF


def retained(samples, other):
    """Track sparse column changes. Never substitute zero for a missing mutual."""
    def column(ev):
        ob, = [o for o in ev["observations"] if o["id"]=="loss.swnode"]
        node, = ob["scope"]["to_nets"]
        return {b:v for a,b,v in ev["capacitive"]["couplings"] if a==node}
    left,right = ([column(ev) for ev in group] for group in (samples,other))
    changes = [dict(entered=sorted(x.keys()-y.keys()),left=sorted(y.keys()-x.keys()))
               for x,y in zip(left,right,strict=True)]
    result = dict(retained_mutual_changes=changes)
    if all("GND" in m for m in left+right):
        x,y = ([m["GND"] for m in group] for group in (left,right))
        sign = "lower" if max(x)<min(y) else "higher" if min(x)>max(y) else "overlap"
        result["gnd_mutual_pF"] = dict(direction=sign,fine_delta=(x[-1]-y[-1])*1e12)
    return result


def proxy_rows(cold, data, public, a, b, effects=None):
    first, second = public[a]["samples"], public[b]["samples"]
    signs = directions(second, first)
    checked = cold.pair(data[a],data[b])
    result = {}
    def put(name, sign, change):
        result[name] = dict(direction="same" if sign=="same samples" else sign, fine_delta=change)
    for name, axis, scale in (("probe_uW","probe_W",1e6), ("drop_mV","max_drop_V",1e3)):
        put(name,signs[axis],(first[axis][-1]-second[axis][-1])*scale)
    dc = [data[n]["dc"][str(cold.DC[-1])] for n in (a,b)]
    put("checked_probe_uW",checked["probe_W"],(dc[0]["sum_probe_loss_W"]-dc[1]["sum_probe_loss_W"])*1e6)
    left, right = (max(net["drop_V"] for net in r["nets"].values()) for r in dc)
    put("checked_drop_mV",checked["drop_V"],(left-right)*1e3)
    if checked.get("worst_loss.copper","unavailable")!="unavailable":
        peaks = [cold.observe(data[k]["excitation"][str(cold.FIELD[-1])],"loss.copper")[1] for k in (a,b)]
        put("field_dc_uW", checked["worst_loss.copper"], (peaks[0]-peaks[1])*1e6)
    result["higher_rails"] = sorted(n for n,v in checked["per_net"].items() if "higher" in v.values())
    result["higher_rail_deltas"] = {
        net:{name:(dc[0]["nets"][net][field]-dc[1]["nets"][net][field])*scale
             for field,name,scale in (("loss_W","loss_uW",1e6), ("drop_V","drop_mV",1e3))
             if checked["per_net"][net][field]=="higher"}
        for net in result["higher_rails"]}
    if all("land_warnings" in public[k] and public[k].get("lands_checked") for k in (a,b)):
        result["added_land_flags"] = sorted(set(public[a]["land_warnings"])-set(public[b]["land_warnings"]))
        result["removed_land_flags"] = sorted(set(public[b]["land_warnings"])-set(public[a]["land_warnings"]))
    for name in ("area_mm2","overlap_mm2","plate_pF","drive_area_mm2","drive_resistance_ohm"):
        keys = {k for k in first.keys()|second.keys() if k.startswith(name+"/")}
        if len(keys)==1:
            key, = keys
            if key in signs:
                scale = 1e3 if name=="drive_resistance_ohm" else 1.
                put(name.replace("_ohm","_mohm"),signs[key],(first[key][-1]-second[key][-1])*scale)
    if not effects:
        return result
    # The four measured circuits have a literal GND. Other boards need an explicit role.
    ground = [k for k in signs if k.startswith("facing_pF/") and k.endswith("/GND")]
    if len(ground)==1:
        key, = ground
        put("gnd_plate_pF", signs[key], first[key][-1]-second[key][-1])
    result.update(retained(*([data[n]["excitation"][str(h)] for h in cold.FIELD] for n in (a,b))))
    if "plate_pF" in result:
        ev = data[b]["excitation"][str(cold.FIELD[-1])]
        scale = plate_scale(ev["corners"][ev["cells"][0]["source"]])
        put("plate_edge_uW",result["plate_pF"]["direction"],scale*result["plate_pF"]["fine_delta"])
    result.update({k:q["worst"] for k,q in effects.items()})
    return result


def proxy_summary(records):
    out = {}
    for x,y in PAIRS:
        by_key = [(k,r[x],r[y]) for k,r in records.items() if x in r and y in r]
        rows = [(a,b) for _,a,b in by_key]
        if not rows:
            continue
        pairs = [(a["fine_delta"],b["fine_delta"]) for a,b in rows]
        item = out[x+"_vs_"+y] = dict(n=len(rows), spearman=rank_agreement(pairs),
            within_board_order=within_board_order(by_key),
            directions=Counter(a["direction"]+"_"+b["direction"] for a,b in rows))
        if (x,y) in (("plate_pF","C_sw_pF"), ("plate_edge_uW","loss.swnode_uW")):
            ratios = [a["fine_delta"]/b["fine_delta"] for a,b in rows
                      if a["direction"]==b["direction"] and a["direction"] in ("lower","higher")]
            if ratios:
                item["same_direction_ratio"] = dict(n=len(ratios), minimum=min(ratios),
                    median=statistics.median(ratios), maximum=max(ratios))
    return out
