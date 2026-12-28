# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the fresh joint host's matched cold observations. Print JSON only.

Use the campaign environment in r8fresh-joint. Read the fixed proposal slots
and input at the same excitation and operating point. No solves, selection,
independent-probe additions or scalar design objective.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import median

from driver8 import BOARD, expected_ids, files
from fixtures8 import read, sha


POWER = ("loss.swnode", "loss.loop_ac", "loss.loop", "loss.copper_ac", "loss.copper")
VOLTAGE = ("pickup.peak", "overshoot.peak")
OPTIONAL = ("cable_cm.v", "supply.peak", "drop.rail")
SUBTOTALS = {"switch_and_ac_uW": POWER[:2], "cell_terms_uW": POWER[:4],
             "cell_and_field_dc_uW": POWER}
MODES = ("held", "bridge", "follow")
# A named comparison uses both slots on the same start or is absent.
PAIRS = (("primary","input"), ("primary","alternative"), ("alternative","input"),
         ("primary","held"), ("held","alternative"), ("held","input"),
         ("bridge","follow")) + tuple(
             (a,b) for a in ("middle","bridge","follow") for b in ("primary","alternative","held","input"))


def charge_check(ev):
    """Check the saved one-turn-on term. Omitted mutuals cannot be recovered."""
    ob, = [r for r in ev["observations"] if r["id"]=="loss.swnode"]
    node, = ob["scope"]["to_nets"]
    cap = ev["capacitive"]
    terms = [v for a,_,v in cap["couplings"] if a == node]
    c = cap["world"][node]+sum(terms)
    points = ev["corners"][ob["scope"]["source"]]
    expected = [.5*c*p["V_V"]**2*p["f_sw_Hz"] for p in points]
    exact = sum(a==b for a,b in zip(expected,ob["values"],strict=True))
    return Counter(capacitances=1, exact_capacitances=int(c==ob["scope"]["C_sw_F"]),
                   powers=len(points), exact_powers=exact, retained_mutuals=len(terms),
                   above_10fF=sum(v>10e-15 for v in terms))


def slots(card, records):
    """Bind physical slots before inspecting results, regardless of the chosen ID."""
    first = card["trial"]
    labels = dict(input="input", primary="trial-01")
    if records["trial-01"]["id"] != first["id"]:
        raise ValueError("wrong primary")
    for role, key, name in (("alternative","without_compact_additions","trial-02"),
                            ("middle","limited_compact_additions","trial-03")):
        item = first.get(key)
        if item is None or name not in records:
            continue
        if records[name]["id"] != item["id"]:
            raise ValueError("changed "+role+" slot")
        labels[role] = name
    for name, row in records.items():
        kind = row.get("kind") or ""
        if not kind.startswith("switch-"):
            continue
        mode = kind.removeprefix("switch-")
        if mode not in MODES or mode in labels:
            raise ValueError("unexpected or repeated switch variant")
        labels[mode] = name
    if "middle" in labels and "held" in labels and labels["held"]==labels["middle"]:
        raise ValueError("held pour cannot be an intermediate")
    return labels


def vectors(ev):
    """One measured switching cell and one matched victim in this panel."""
    cell, = ev["cells"]
    n = ev["capabilities"]["plan"]["corners"]
    source = cell["source"]
    if n != len(ev["corners"][source]) or not n:
        raise ValueError("incomplete operating points")
    rows = {}
    for key in (*POWER, *VOLTAGE):
        ob, = [o for o in ev["observations"] if o["id"] == key]
        values = ob["values"]
        if (ob["unit"] != ("W" if key in POWER else "V")
                or any(ob.get(k) for k in ("invalid", "invalid_why", "implausible", "open"))
                or len(values) != n or not all(math.isfinite(v) for v in values)):
            raise ValueError("invalid or missing observation")
        if key == "loss.copper":
            # ac_W only reports point zero. Also require the DC-only evaluator branch.
            if (ob["scope"].get("kind") != "dc_loss" or ob["scope"].get("ac_W") != 0
                    or not ob.get("label","").startswith("copper dissipation (DC)")):
                raise ValueError("board copper observation must be DC only")
        elif ob["scope"]["source"] != source:
            raise ValueError("inconsistent cell")
        if key == "loss.loop_ac" and ob["scope"].get("R_from") != "cell window":
            raise ValueError("missing refined harmonic resistance")
        if key in POWER and min(values)<0:
            raise ValueError("negative power")
        rows[key] = ob
    result = {key+"_uW":[v*1e6 for v in rows[key]["values"]] for key in POWER}
    result.update({key+"_mV":[abs(v)*1e3 for v in rows[key]["values"]] for key in VOLTAGE})
    for name, terms in SUBTOTALS.items():
        # Sum inside a single mesh and operating point before taking extrema.
        result[name] = [math.fsum(rows[t]["values"][i] for t in terms)*1e6 for i in range(n)]
    result.update(C_sw_pF=[1e12*rows["loss.swnode"]["scope"]["C_sw_F"]],
                  R_loop_mohm=[1e3*rows["loss.loop_ac"]["scope"]["R_loop_ohm"]],
                  L_observer_nH=[1e9*rows["loss.loop"]["scope"]["L_loop_H"]],
                  L_window_nH=[cell["L_loop_nH"]])
    return result


def difference(a, b):
    """Compare two ranges over the same two pitches for one operating point."""
    direction = ("lower" if max(a)<min(b) else "higher" if min(a)>max(b) else "overlap")
    return dict(direction=direction, fine_delta=a[-1]-b[-1], coarse_delta=a[0]-b[0])


def compare(a, b):
    result = {}
    for key in a[0]:
        x, y = ([mesh[key] for mesh in layout] for layout in (a,b))
        if len(x)!=2 or len(y)!=2 or len({len(v) for v in x+y})!=1:
            raise ValueError("unaligned meshes or operating points")
        points = [difference(left, right) for left,right in zip(zip(*x),zip(*y))]
        result[key] = dict(points=points, worst=difference(list(map(max,x)),list(map(max,y))))
    return result


def summarize(rows):
    def stats(items):
        values = [r["fine_delta"] for r in items]
        reversals = sum(r["fine_delta"]*r["coarse_delta"]<0 for r in items)
        return dict(n=len(items), fine_delta=dict(min=min(values), median=median(values), max=max(values)),
                    directions=Counter(r["direction"] for r in items), mesh_sign_reversals=reversals)
    output = {}
    for key in sorted(set().union(*(r.keys() for r in rows))):
        metrics = [r[key] for r in rows if key in r]
        output[key] = dict(typical=stats([m["points"][0] for m in metrics]),
                           all_points=stats([p for m in metrics for p in m["points"]]),
                           worst=stats([m["worst"] for m in metrics]))
    return output


def extra_voltages(cold, a, b):
    """Compare each band's peak magnitude across the same available ports."""
    layouts = [[r["excitation"][str(h)] for h in cold.FIELD] for r in (a,b)]
    meshes = [ev for layout in layouts for ev in layout]
    readings = [{} for _ in meshes]
    for name in OPTIONAL:
        check = [cold.observe(ev,name) for ev in meshes]
        if not all(check) or any(v[0]!=check[0][0] for v in check):
            continue
        groups = [[r for r in ev["observations"] if r["id"]==name] for ev in meshes]
        if any(ob["unit"]!="V" or ob.get("implausible") or ob.get("invalid")
               for rows in groups for ob in rows):
            continue
        for result,rows in zip(readings,groups):
            result[name+"_mV"] = [max(map(abs,values))*1e3 for values in zip(*(o["values"] for o in rows))]
    return compare(readings[:2],readings[2:])


def identity(cold, data):
    """A missing drive or changed victim invalidates a complete paired subtotal."""
    fields = [cold.field_status(r["excitation"]) for r in data]
    issues = {issue for f in fields for issue in f["issues"]}
    if issues:
        return sorted(issues)
    if (len({f["excitation_sha256"] for f in fields}) != 1
            or any(not f["distinct_loop_mesh"] or not f["excitation_sha256"] for f in fields)
            or any(f["actual_pitch_mm"]!=fields[0]["actual_pitch_mm"] or
                   f["cell_pitch_mm"]!=fields[0]["cell_pitch_mm"] for f in fields)):
        return ["different excitation or unresolved grids"]
    for key in (*POWER, *VOLTAGE):
        readings = [cold.observe(r["excitation"][str(p)], key) for r in data for p in cold.FIELD]
        if not all(readings) or any(v[0]!=readings[0][0] for v in readings):
            return ["different or unavailable observer "+key]
    return []


def quality(cold, raw):
    """Keep reported numerical and physical cautions separate from comparisons."""
    samples = raw["excitation"]
    status = cold.field_status(samples)
    exposures, iters, notes, drops = {}, [], set(), []
    for h in cold.FIELD:
        ev = samples[str(h)]
        iters.extend(v["iters_max"] for v in ev.get("solver_stats",[]) if "iters_max" in v)
        drops.extend((v.get("window") or {}).get("dropped_injection") for v in ev["cells"])
        exposures[str(h)] = [dict(code=v["code"],severity=v["severity"],objects=v.get("objects"),
                                  rating_source=v.get("evidence",{}).get("V_abs_source"))
                              for v in ev.get("hazards",[])]
        for line in ev.get("notes",[]):
            if not line.startswith("mesh: loop inductances") and any(
                    t in line.lower() for t in ("converg","residual","unresolved","uncomputed","coarsen",
                                                "fail","tolerance","dropped","truncated")):
                notes.add(line)
    return dict(issues=status["issues"], hazards=exposures, solver_notes=sorted(notes),
                max_reported_iterations=max(iters,default=None), dropped_injection=drops)


def visibility(choice, short):
    """Count explicit axis mentions, without inferring any value from omission."""
    result = Counter(starts=1)
    result["displayed_"+str((short.get("alternative") or {}).get("choice"))] += 1
    for name,block in (("primary",short.get("primary")), ("decision",short), ("report",choice)):
        text = json.dumps(block)
        for term in ("drive_resistance_ohm","drive_area_mm2","plate_pF","area_mm2","overlap_mm2"):
            result[name+"_"+term] += int('"'+term+'/' in text)
    return result


def verified_panel(host, independent, cold):
    starts = read(Path("starts.json"))
    planned = read(host/"plan.json")
    checks, matches = (read(independent/n) for n in ("checks.json","matched.json"))
    if (matches["failures"] or matches["audit"] != sha(independent/"checks.json")
            or checks["plan"] != sha(host/"plan.json") or planned["starts_sha256"] != sha(Path("starts.json"))
            or planned["host_sha256"] != sha(host/"review_trials.py")
            or set(planned["keys"]) != starts.keys() or matches["records"].keys() != starts.keys()
            or checks["records"].keys() != starts.keys()):
        raise ValueError("incomplete panel or changed audit")
    sources = {Path(m.__file__).name:sha(Path(m.__file__)) for m in (cold, cold.evaluate)}
    for key, spec in starts.items():
        old, match = checks["records"][key], matches["records"][key]
        folder = host/key
        parent = files(Path("starts")/key/BOARD)
        if (spec["arm"]!="joint" or any(match[n]!=old[n] for n in ("selected","alternative"))
                or old["receipt_sha256"] != sha(folder/"receipt.json") or old["parent"] != parent
                or any(sha(folder/n)!=old["files"][n] for n in
                       ("request.json","next.json","output.json","trials/comparison.json"))):
            raise ValueError("changed decision "+key)
        choice = read(folder/"trials/comparison.json")
        if choice["recommended"]!=match["selected"] or choice["records"].keys()!=match["rows"].keys():
            raise ValueError("mismatched public choices")
        card, request = read(folder/"next.json"), read(folder/"request.json")
        kinds = {v["id"]:v["kind"] for v in request["assist"]["variants"]}
        ids = expected_ids(request,card,planned.get("switches"))
        if old["emitted"]!=ids or len(old["rows"])!=1+len(ids):
            raise ValueError("changed proposal order "+key)
        for i,uid in enumerate(ids,1):
            r = old["rows"][f"trial-{i:02d}"]
            if (r["id"],r["kind"])!=(uid,kinds[uid]):
                raise ValueError("changed proposal "+key+"/"+uid)
        labels = slots(card, old["rows"])
        data, public, checked, skipped = {}, {}, {}, {}
        for role, name in labels.items():
            if name not in match["rows"] or name in choice["unresolved"]:
                skipped[role] = choice["unresolved"].get(name) or [old["rows"][name]["status"]]
                continue
            public[role] = choice["records"][name]
            if name in checked:
                data[role] = checked[name]
                continue
            proof = match["rows"][name]
            target = independent/key/name
            raw = read(target/"stats.json")
            used = proof["used"]
            if (old["rows"][name]["verification_sha256"] != sha(target/"stats.json")
                    or used["source"]!="separate" or used["solids"] or used["edges"] or not used["same_rules"]
                    or raw["input_files"]!=files(folder/"trials"/name/BOARD) or raw["parent_files"]!=parent
                    or raw["input_files"][".kicad_pcb"]!=proof["original_sha256"]
                    or choice["records"][name]["board_sha256"]!=proof["original_sha256"]
                    or raw["input_sha256"]!=proof["original_sha256"] or raw["status"]!="done" or raw.get("error")
                    or files(target/BOARD)!={**raw["project_sha256"],".kicad_pcb":used["checked_sha256"]}
                    or raw["refilled_sha256"]!=used["checked_sha256"] or not raw["clean"]
                    or any(raw["sources"][k]!=v for k,v in sources.items())):
                raise ValueError("unbound evidence "+key+"/"+name)
            data[role] = checked[name] = raw
        if "input" not in data or any(cold.pair(r,data["input"]).get("unavailable") for r in data.values()):
            raise ValueError("incompatible source, contract or mesh "+key)
        short = read(folder/"output.json")["decision"]
        if short["recommended"]!=choice["recommended"]:
            raise ValueError("changed compact decision")
        yield key, data, public, labels, skipped, matches["audit"], visibility(choice,short)


def campaign(host, independent):
    import cold8 as cold
    from switch_proxies8 import proxy_rows, proxy_summary
    results, excluded, missing_middle, points = {}, {}, {}, {}
    roles, diagnostics, omitted = {}, {}, {}
    masks = defaultdict(dict)
    charges, stackups, visible = Counter(), Counter(), Counter()
    for key, data, public, labels, skipped, audit, mentions in verified_panel(host, independent, cold):
        roles[key] = labels
        if skipped:
            omitted[key] = skipped
        # Keep DC and geometry even if a switching measurement fails.
        for a,b in PAIRS:
            if a in data and b in data:
                masks[a+"_minus_"+b][key] = proxy_rows(cold, data, public, a, b)
        if not data["input"]["excitation"][str(cold.FIELD[0])]["cells"]:
            excluded[key] = ["no switching cell"]
            continue
        visible.update(mentions)
        by_slot = {labels[role]:raw for role,raw in data.items()}
        diagnostics[key] = {slot:quality(cold,r) for slot,r in by_slot.items()}
        if not {"primary","alternative"} <= data.keys():
            excluded[key] = ["no matched alternative"]
            continue
        defaults = [data[k] for k in ("input","primary","alternative")]
        if errors := identity(cold, defaults):
            excluded[key] = errors
            continue
        # A displayed middle and a named mode can refer to one physical
        # trial. Count it once. A bad extra must not remove matched defaults.
        measured, invalid = {}, {}
        for slot,r in by_slot.items():
            if slot not in ("input","trial-01","trial-02") and (errors := identity(cold,[*defaults,r])):
                invalid[slot] = errors
                continue
            samples = [r["excitation"][str(h)] for h in cold.FIELD]
            measured[slot] = [vectors(ev) for ev in samples]
            for ev in samples:
                charges.update(charge_check(ev))
        for role,slot in labels.items():
            if slot in invalid:
                omitted.setdefault(key,{})[role] = invalid[slot]
        if labels.get("middle") not in measured:
            missing_middle[key] = omitted.get(key,{}).get("middle",["no measured middle"])
        base = data["input"]["excitation"][str(cold.FIELD[-1])]
        stackups[base["stackup"]["source"]] += 1
        points[key] = base["corners"][base["cells"][0]["source"]]
        results[key] = {}
        for a,b in PAIRS:
            if labels.get(a) not in measured or labels.get(b) not in measured:
                continue
            label = a+"_minus_"+b
            effects = compare(measured[labels[a]],measured[labels[b]])
            effects.update(extra_voltages(cold, data[a], data[b]))
            results[key][label] = effects
            masks[label][key] = proxy_rows(cold, data, public, a, b, effects)
    if not results:
        raise ValueError("no comparable operating points")
    summaries = {label:summarize(rows) for label in masks
                 if (rows := [r[label] for r in results.values() if label in r])}
    return dict(starts=len(results)+len(excluded), matched=list(results), excluded=excluded,
                missing_middle=missing_middle, stackups=stackups, pitches_mm=cold.FIELD, charge_check=charges,
                roles=roles, diagnostics=diagnostics, omitted=omitted, switch_axis_mentions=visible,
                audit_sha256=audit, summary=summaries, records=results, operating_points=points, public_pairs=masks,
                proxies={k:proxy_summary(v) for k,v in masks.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", type=Path, default=Path("driver"))
    parser.add_argument("--independent", type=Path, default=Path("independent"))
    parser.add_argument("--details", action="store_true", help="include each operating point")
    args = parser.parse_args()
    report = campaign(args.host, args.independent)
    if not args.details:
        del report["records"]
        del report["operating_points"]
        del report["public_pairs"]
        del report["roles"]
        del report["diagnostics"]
    print(json.dumps(report, allow_nan=False, indent=1))
