# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the copper comparisons from the five public CSVs using only Python.

Checks reported intervals, identities, directions and availability. Authenticating
the underlying CAD and solver receipts requires copper_results21.py and the archive.
"""
import argparse
import csv
import json
from collections import Counter
from itertools import combinations
from math import isclose, isfinite
from pathlib import Path
from statistics import median


import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from copper_roles21 import (ARMS as AUTOMATIC, BOARDS, COMPARISONS, FAMILIES, MENU_PAIRS,
                            PARENTS, POOLS as GROUPS, ROLES, SEEDS as STARTS)
SEEDS = tuple(map(str, STARTS))
PAIRS = set(COMPARISONS)
AXES = dict(dc_W="uW", max_drop_V="uV", sense_V="uV", concentration_A_mm2="A/mm2", loop_H="nH",
            thermal_rise_K="K", copper_mutual_H="pH", loop_area_mm2="mm2", shared_ohm="uohm",
            world_F="pF", source_F="pF", to_reference_F="pF", other_F="pF", victim_F="pF", heat_sensitivity="K")
DC = {"peec": 2, "wall": 4, "land": 4, "overlay_land": 4, "overlay_wall": 4}
COMPARE = set(MENU_PAIRS)


def require(test, detail):
    if not test:
        raise ValueError(detail)


def physical_pairs(rows):
    """One vote per ordered physical pair and metric within the same start."""
    pairs = {}
    for row in rows:
        if row["independent"] == "no pair":
            continue
        key = tuple(row[k] for k in ("board", "seed", "axis", "before_physical", "after_physical"))
        require(all(key), "missing paired identity")
        if key in pairs:
            require(pairs[key]["independent"] == row["independent"], "inconsistent alias direction")
        else:
            pairs[key] = row
    return list(pairs.values())


def metric(name):
    if name in ("dc_W", "max_drop_V", "sense_V"):
        return DC
    if name == "heat_sensitivity":
        return {"shown": 2}
    if name == "thermal_rise_K":
        return {"steady": 2}
    if name.endswith("_F"):
        n = 4 if name == "victim_F" else 2
        return {"panel": n, "coverage": n}
    return {"peec": 2}


def observation(row, side, arm, key):
    for field, source in (("file", "saved"), ("artifact", "artifact"), ("physical", "physical"),
                          ("job", "job"), ("strict", "strict"), ("used", "usable"), ("status", "scheduled")):
        require(row[side + "_" + field] == arm[source], (side, key, field))
    methods = metric(key)
    data, pitch = [], []
    for model, n in methods.items():
        prefix = model + "_" + side + "_"
        low, high = row[prefix + "low"], row[prefix + "high"]
        require(bool(low) == bool(high), (side, key, model))
        if not low:
            continue
        a, b = float(low), float(high)
        require(isfinite(a) and isfinite(b) and a <= b, "invalid interval")
        if model == "shown":
            require(row[side + "_contact"] in ("area", "area-split"), "missing thermal assumption")
        else:
            require(int(row[prefix + "samples"]) == n, (key, model, "sample count"))
        data.append((a, b))
    if arm["usable"] != "True":
        require(not data, "interval assigned to ineligible design")
        return None
    if len(data) != len(methods):
        return None
    for mesh in (["paired_mm", "fv_mm"] if "wall" in methods else ["paired_mm"]):
        levels = tuple(sorted(map(float, row[side + "_" + mesh].split())))
        if len(set(levels)) < 2:
            return None
        require(len(levels) == 2 and all(isfinite(k) and k > 0 for k in levels), "bad support")
        pitch.append(levels)
    shown = tuple(float(row[f"shown_{side}_{d}"]) for d in ("low", "high"))
    require(shown == data[0], "illustration differs from model")
    return tuple(pitch), tuple(data)


def joined(measurements):
    return all(measurements) and len({v[0] for v in measurements}) == 1


def compare(items, ids, left, right):
    if not left or not right:
        return "no pair"
    if {ids[a] for a in left} == {ids[a] for a in right}:
        return "same"
    if not joined([items[a] for a in (*left, *right)]):
        return "missing"
    votes = set()
    for i in range(len(items[left[0]][1])):
        x, y = [[items[k][1][i] for k in group] for group in (left, right)]
        # To win, at least one option's upper bound must beat every rival's lower bound.
        lower = any(all(a[1] < b[0] for b in y) for a in x)
        higher = any(all(b[1] < a[0] for a in x) for b in y)
        votes.add("lower" if lower else "higher" if higher else "overlap")
    return next(iter(votes)) if len(votes) == 1 else "mixed"


def relative_loss(start, end):
    changes = []
    for (lo, hi), (x, y) in zip(start[1], end[1]):
        if lo <= 0 or x < 0:
            return None, None
        changes.extend([100 * (x - hi) / hi, 100 * (y - lo) / lo])
    return min(changes), max(changes)


def loss_change(row, start, end):
    bounds = [row["dc_change_pct_" + x] for x in ("low", "high")]
    expected = ((None, None) if row["independent"] in ("no pair", "missing", "same")
                else relative_loss(start, end))
    if expected[0] is None:
        require(not any(bounds), "ratio without a supported positive baseline")
        return
    require(all(isclose(float(a), b, abs_tol=1e-10, rel_tol=1e-11) for a, b in
                zip(bounds, expected)), "different loss ratio")


def same_role(slots, ids, obs, axis, support=None):
    """Compare fixed interventions at equal opportunity, retaining all unavailable slots."""
    key = axis.partition("/")[0]
    shown = next(iter(metric(key)))
    for baseline, challenger in (("retry","capacity2"), ("retry","hybrid"), ("hybrid","capacity2")):
        for suffix in ("", *ROLES):
            left, right = challenger + suffix, baseline + suffix
            token = ""
            if left in ids and right in ids:
                token = slots[baseline]["parent_file"]
                require(slots[challenger]["parent_file"] == token, "unmatched starting route")
            result = compare(obs, ids, [left] if left in ids else [], [right] if right in ids else [])
            row = dict(board=slots[baseline]["board"], seed=slots[baseline]["seed"], role=suffix or "original",
                       left_family=challenger, right_family=baseline, common_fit_sha256=token,
                       axis=axis, unit=AXES[key], shown_method="area" if shown == "shown" else shown)
            for side, arm in (("left", left), ("right", right)):
                row[side] = arm
                row[side + "_artifact"] = slots[arm]["artifact"]
                row[side + "_physical"] = ids.get(arm, "")
                levels = (support or {}).get(arm, ("", "", ""))
                for suffix1, field in zip(("paired_mm", "fv_mm", "contact"), levels, strict=True):
                    row[side + "_" + suffix1] = field
                row[side + "_used"] = arm in ids
                bounds = obs[arm][1][0] if obs[arm] else (None, None)
                row[side + "_low"], row[side + "_high"] = bounds
            row["independent"] = result
            ratio = (relative_loss(obs[right], obs[left])
                     if key == "dc_W" and result not in ("no pair", "missing", "same") else (None, None))
            row["dc_change_pct_low"], row["dc_change_pct_high"] = ratio
            yield row


def check_leader(row, arms, values, ids):
    physical = {ids[a] for a in arms}
    require((int(row["eligible"]), int(row["distinct"])) == (len(arms), len(physical)), "group size")
    won = []
    if not arms:
        status = "empty"
    elif not joined([values[a] for a in arms]):
        status = "missing"
    elif len(physical) == 1:
        status = "unopposed"
    else:
        # A single leader must be lower than the entire distinct rival pool.
        for a in arms:
            rivals = [b for b in arms if ids[b] != ids[a]]
            if compare(values, ids, [a], rivals) == "lower":
                won.append(a)
        status = "separated" if won else "unresolved"
    require(status == row["status"] and won == row["leaders"].split(), "different individual leader")
    if not arms:
        show = "", "absent"
    elif won:
        show = won[0], "leader"
    elif len(physical) == 1:
        show = arms[0], "sole option"
    else:
        show = next((a for a in arms if a.endswith("combined")), arms[0]), "example"
    require(show == (row["illustration"], row["display"]), "different pictured layout")


def index(rows, expected, names):
    result = {tuple(r[k] for k in names): r for r in rows}
    require(len(result) == len(rows) and set(result) == expected, ("roster mismatch", names))
    return result


def validate_control(records, slots):
    """Check that each claimed legacy route matches its paired current editing receipt."""
    expected = {(p, r) for p in PARENTS for r in ROLES[:3]}
    for (p, role), item in index(records, expected, ("family", "role")).items():
        parent, child = slots[p], slots[p + role]
        old, new = item["R20_routes"], item["R21_routes"]
        require(parent["saved"] == item["parent"] and new == child["route"], "mismatched control")
        if parent["scheduled"] != "saved":
            require(not old and not new, "edited unavailable parent")
            decision = "no parent"
        elif old and new:
            decision = "same" if old == new else "different"
        else:
            decision = "both absent" if not old and not new else "missing"
        require(decision == item["status"], "wrong legacy decision")


def validate_forecast(row):
    expected = row["arm"].endswith("guarded") and row["scheduled"] in ("held", "saved")
    require(expected == bool(row["guard_profile"]), "missing or spurious forecast")
    if not expected:
        return
    if row["guard_profile"] == "return-widths":
        require(row["guard_accepted"] == "0" and row["guard_direction"] == "withheld" and
                not any(row.get(k) for k in ("guard_before_low_pF", "guard_before_high_pF",
                                             "guard_projected_low_pF", "guard_projected_high_pF")),
                "unsupported return-only prediction")
        return
    before, after = [tuple(float(row[f"guard_{k}_{end}_pF"]) for end in ("low", "high"))
                     for k in ("before", "projected")]
    pitch = list(map(float, row["guard_pitch_mm"].split()))
    require(len(pitch) == len(set(pitch)) == 2 and all(isfinite(p) and p > 0 for p in pitch),
            "unsupported electrostatic mesh")
    require(all(0 < x <= y and isfinite(y) for x, y in (before, after)), "invalid charge projection")
    vote = "lower" if after[1] < before[0] else "higher" if after[0] > before[1] else "overlap"
    require(vote == row["guard_direction"] and int(row["guard_accepted"]) > 0, "projection mismatch")


def common_witnesses(items, ids, left, right):
    """One saved drawing must beat every opposing drawing on all methods at once."""
    vote = compare(items, ids, left, right)
    if vote not in {"lower", "higher"}:
        return vote, []
    ours, theirs = (left, right) if vote == "lower" else (right, left)
    names = [k for k in ours if compare(items, ids, [k], theirs) == "lower"]
    return (vote if names else "varies by method"), names


def check_case(trials, fields, leaders, menus, parity, *, witnesses=None):
    records = index(trials, {(a,) for a in GROUPS["all"]}, ("arm",))
    slots = {a: records[a,] for a in GROUPS["all"]}
    validate_control(parity, slots)
    ids = {}
    for a, r in slots.items():
        validate_forecast(r)
        if a in PARENTS and r["scheduled"] in {"saved","anchor hold","native hold"}:
            require(len(r["anchor_receipt"])==64 and str(not bool(r["moved_refs"]))==r["anchor_pass"]
                    and (r["scheduled"]=="anchor hold")==bool(r["moved_refs"]), "unverified anchor decision")
            if r["scheduled"]=="saved":
                require(r["anchor_pass"]==r["original_strict"]=="True","inadmissible revision")
        if a.endswith("local") and r["scheduled"]=="saved":
            require(r["local_net"] and r["local_layer"].startswith("In")
                    and int(r["pours"])==1 and int(r["resize"])==int(r["tracks"])==0,
                    "different local edit shape")
            require(all(isfinite(float(r[k])) and float(r[k])>0 for k in
                        ("first_land_mm2","last_land_mm2","saved_gain_mm2","projected_gain_mm2")),
                    "no positive land or supply gain")
            require(float(r["saved_gain_mm2"])<=min(float(r["saved_fill_gain_mm2"]),
                        float(r["new_planar_mm2"]))+1e-8, "overlap counted twice")
            require(all(0<=float(r[k])<=.25 for k in ("saved_gnd_max_share","projected_gnd_max_share")),
                    "return displacement exceeded bound")
        ok = (r["submitted_clean"] == r["mechanical"] == "True" if a == "human"
              else r["strict"] == "True")
        require(str(ok) == r["usable"], "eligibility disagreement")
        if not ok:
            continue
        require(all(r[k] for k in ("physical", "saved", "artifact", "job")), "missing identity")
        ids[a] = r["physical"]
        if a == "human":
            continue
        require(r["submitted_clean"] == r["refill_clean"] == r["mechanical"] == "True", "native hold")
        if a in PARENTS:
            proposals = int(r["proposals"])
            used = sum(slots[k]["scheduled"] in ("held", "saved") for k in FAMILIES[a][1:])
            require(proposals >= used and (bool(r["replay_s"]) or not proposals and r["editor_hold"]),
                    "incomplete dry menu")
        else:
            family, = [p for p in PARENTS if a in FAMILIES[p]]
            require(r["parent"] == family and r["parent_file"] == slots[family]["saved"] and family in ids
                    and r["version"] == "0.19.0", "different parent or release")
    options = {k: [v for v in values if v in ids] for k, values in GROUPS.items()}
    axes = {r["axis"].partition("/")[0]: r["axis"] for r in fields}
    require(set(axes) == set(AXES), "missing axis")
    tests = index(fields, {(a, b, k) for a, b in PAIRS for k in axes.values()}, ("before", "after", "axis"))
    wins = index(leaders, {(g, k) for g in GROUPS for k in axes.values()}, ("group", "axis"))
    matches = index(menus, {(a, b, k) for a, b in COMPARE for k in axes.values()}, ("left", "right", "axis"))
    matched = []
    for metric_name, axis in axes.items():
        obs, support = {}, {}
        for old, new in sorted(PAIRS):
            row = tests[old, new, axis]
            require(row["unit"] == AXES[metric_name], ("different units", axis))
            for side, arm in (("before", old), ("after", new)):
                value = observation(row, side, slots[arm], metric_name)
                require(obs.setdefault(arm, value) == value, (arm, axis, "inconsistent measurement"))
                levels = tuple(row[side + "_" + part] for part in ("paired_mm", "fv_mm", "contact"))
                require(support.setdefault(arm, levels) == levels, "inconsistent supports")
            vote = compare(obs, ids, [new] if new in ids else [], [old] if old in ids else [])
            require(vote == row["independent"], (old, new, axis, "different pair judgment"))
            if metric_name == "dc_W":
                loss_change(row, obs[old], obs[new])
        for group, arms in options.items():
            check_leader(wins[group, axis], arms, obs, ids)
        for left, right in MENU_PAIRS:
            x, y = [{ids[a] for a in options[g]} for g in (left, right)]
            item = matches[left, right, axis]
            counts = tuple(int(item[k]) for k in ("left_distinct", "right_distinct", "shared"))
            require(counts == (len(x), len(y), len(x & y)), "different menu size")
            vote = compare(obs, ids, options[left], options[right])
            require(vote == item["independent"], (left, right, axis, "different menu judgment"))
            if witnesses is not None:
                result, names = common_witnesses(obs, ids, options[left], options[right])
                physical = list(dict.fromkeys(ids[n] for n in names))
                witnesses.append(dict(board=item["board"], seed=item["seed"], left=left, right=right,
                                      axis=axis, opportunity=vote, same_drawing=result,
                                      side=("left" if vote=="lower" else "right") if names else "",
                                      labels=" ".join(names), distinct=len(physical), physical=" ".join(physical)))
        matched.extend(same_role(slots, ids, obs, axis, support))
    return matched


def validate_areas(trials, changes):
    """Check the optional planar audit's coverage, drawing identities and area arithmetic."""
    slots = {(r["board"], r["seed"], r["arm"]): r for r in trials if r["usable"] == "True"}
    expected = {(b, s, p, p + suffix) for b, s, p in slots if p in PARENTS
                for suffix in ROLES if (b, s, p + suffix) in slots}
    seen, layers, origins = set(), {}, {}
    for r in changes:
        b, s, p, a = q = tuple(r[k] for k in ("board", "seed", "before", "after"))
        require(q in expected and all(slots[b, s, name]["artifact"] == r[side + "_artifact"]
                                      for side, name in (("before", p), ("after", a))), "different copper map")
        layer, net = r["layer"], r["net"]
        k = (q, layer, net)
        require(k not in seen and layer and net, "duplicate or missing area label")
        seen.add(k)
        layers.setdefault(q, set()).add(layer)
        original, edited, added, removed = [float(r[name + "_mm2"])
                                            for name in ("before", "after", "added", "removed")]
        trial = slots[b,s,a]
        if trial.get("local_layer")==layer and trial.get("local_net")==net:
            require(isclose(added,float(trial["new_planar_mm2"]),abs_tol=1.e-8),
                    "local gain disagrees with independent net-area union")
        require(all(isfinite(x) and x >= 0 for x in (original, edited, added, removed))
                and isclose(original + added, edited + removed, abs_tol=1e-10, rel_tol=1e-10)
                and removed <= original + 1e-10 and added <= edited + 1e-10, "invalid area balance")
        require(original == origins.setdefault((b, s, p, layer, net), original), "unequal parent area")
        require(r["function"] in {"supply","reference","source","receiver","other"}, "unknown probe role")
    require(set(layers) == expected, "missing area pairs")
    for faces in layers.values():
        require(faces == {"F.Cu", "B.Cu", "In1.Cu", "In2.Cu"}, "incomplete layer list")


def validate_native(trials, checks):
    """Audit the signed warning counts without confusing exclusions with disabled rules."""
    slots = {(r["board"], r["seed"], r["arm"]): r for r in trials if r["job"]}
    expected = {(*k, stage) for k in slots for stage in ("submitted", "saved", "refill")}
    indexed = index(checks, expected, ("board", "seed", "arm", "stage"))
    receipts = {}
    for (b, s, a, stage), r in indexed.items():
        entry = slots[b, s, a]
        require(all(r[name] == entry[name] for name in ("job", "saved", "artifact")),
                "different native identifiers")
        require(all(len(r[k]) == 64 for k in ("drc", "receipt")) and r["kicad"]
                and receipts.setdefault((b, s, a), r["receipt"]) == r["receipt"], "different evidence")
        require(int(r["opens"]) >= 0, "invalid open count")
        for key in ("warnings", "errors", "excluded_warnings", "excluded_errors"):
            types = [v.rsplit("=", 1) for v in r[key + "_by_type"].split()]
            require(all(k and int(v) > 0 for k, v in types) and len(dict(types)) == len(types)
                    and sum(int(v) for k, v in types) == int(r[key]), "different native category count")
        if entry["strict"] == "True":
            require(all(int(r[k]) == 0 for k in ("opens", "errors", "excluded_errors")),
                    "error or open on strict drawing")


def validate_replays(trials, parity, records):
    """Keep byte identity, dry UUID changes and realized physical equality distinct."""
    dims=("board","seed","family","role")
    source={tuple(r[k] for k in dims):r for r in parity}
    verified=index(records,set(source),dims)
    trials={(r["board"],r["seed"],r["arm"]):r for r in trials}
    count=differ=0
    for key,item in verified.items():
        old=source[key]
        require(all(old[k]==item[k] for k in old),"unmatched control replay")
        if item["status"]!="same":
            require(not item.get("R20_physical"),"control without matching routes")
            continue
        trial=trials[key[0],key[1],key[2]+key[3]]
        require(item["R21_dry"]==trial["staged"] and item["R21_saved"]==trial["saved"]
                and item["R20_physical"]==item["R21_physical"], "changed realized control")
        if trial["usable"]=="True":
            require(item["native_hold"]=="False" and trial["physical"]==item["R20_physical"],
                    "held or different realization")
        require(all(len(item[k])==64 for k in ("R20_dry","R20_saved","R20_drc","R20_refill",
                                              "R20_physical","R20_wheel","R21_wheel")),
                "incomplete control identity")
        different=item["R20_dry"]!=item["R21_dry"]
        require((int(item["identifier_changes"])>0)==different,"wrong UUID disclosure")
        count+=1
        differ+=int(different)
    print("Matched native controls",count,"with identifier changes",differ)


def validate_decisions(folder,trials,fields,*,diagnostics=None):
    """A queue is prospective. A held inspection suggestion is never a pick."""
    def load(name):
        with (folder / name).open(encoding="utf-8",newline="") as f:
            return list(csv.DictReader(f))
    decisions=load("decisions.csv")
    studies=("joint",*PARENTS,"prior")
    instances={(r["board"],r["seed"]) for r in trials}
    slots={(r["board"],r["seed"],r["arm"]):r for r in trials}
    indices=index(decisions,{(b,s,m) for b,s in instances for m in studies},("board","seed","study"))
    with (folder/"copper-lock21.json").open(encoding="utf-8") as f:
        locked=json.load(f)["decisions"]
    require({f"{b}-{s}":{m:indices[b,s,m]["seal"] for m in studies} for b,s in instances}==locked,
            "different pre-field decision receipts")
    outcomes={(r["board"],r["seed"],r["before"],r["after"],r["axis"]):r["independent"] for r in fields}
    def direction(b,s,before,after,axis):
        if before==after:
            return "same"
        direct=outcomes.get((b,s,before,after,axis))
        if direct:
            return direct
        reverse=outcomes[b,s,after,before,axis]
        return {"lower":"higher","higher":"lower"}.get(reverse,reverse)
    axes={b:{r["axis"] for r in fields if r["board"]==b} for b,_ in instances}
    eligible={}
    for (b,s,m),r in indices.items():
        group="R20" if m=="prior" else m
        names={slots[b,s,a]["representative"] for a in GROUPS[group] if slots[b,s,a]["representative"]}
        eligible[b,s,m]=names
        require(len(r["seal"])==len(r["binding"])==len(r["version"])==64, "missing decision receipt")
        require(len(names)==int(r["eligible"]), "wrong distinct assignment count")
        require(all(slots[b,s,n]["strict"]=="True" for n in names), "held board in menu")
        require(not r["anchor"] or r["anchor"] in names, "missing reference layout")
        require(float(r["total_s"])>=0, "invalid runtime")
        if r["diagnostic"]:
            lead,base=r["diagnostic"],r["diagnostic_against"]
            require(lead in names and base in names and len(names)>1 and r["handoff"],
                    "unbound DC diagnostic")
            if diagnostics is not None:
                for axis in sorted(axes[b]):
                    metric_name=axis.partition("/")[0]
                    diagnostics.append(dict(board=b,seed=s,study=m,status=r["status"],holds=r["holds"],
                                            scope="diagnostic only",lead=lead,against=base,
                                            lead_job=slots[b,s,lead]["job"],against_job=slots[b,s,base]["job"],
                                            axis=axis,portable=r.get("diagnostic_"+metric_name,""),
                                            independent=direction(b,s,base,lead,axis)))
        if r["choice"]:
            require(r["status"]=="screen_only" and not r["holds"] and r["choice"]==r["inspection"]
                    and len(names)>1 and r["choice"] in names, "unjustified screen choice")
            choices=[a for a in GROUPS[group] if slots[b,s,a]["representative"]==r["choice"]]
            require(r["choice_labels"].split()==choices, "wrong menu membership")
            trial=slots[b,s,r["choice"]]
            require(r["choice_physical"]==trial["physical"] and r["choice_job"]==trial["job"]
                    and len(r["report"])==len(r["handoff"])==64, "unbound selected board")
        else:
            require(r["status"]!="screen_only" or not r["inspection"], "lost decision")
    screen=load("screen.csv")
    expected={(b,s,m,n,k) for (b,s,m),names in eligible.items() for n in names
              if indices[b,s,m].get("queued") for k in ("dc_W","max_drop_V","concentration_A_mm2")}
    screens=index(screen,expected,("board","seed","study","layout","axis"))
    for (b,s,m,n,k),row in screens.items():
        item=slots[b,s,n]
        require((item["job"],item["physical"])==(row["job"],row["physical"])
                and row["queued"]==str(n in indices[b,s,m]["queued"].split()), "wrong screening member")
        low,high=float(row["low"]),float(row["high"])
        require(isfinite(low) and isfinite(high) and low<=high and row["unit"]==AXES[k], "bad screen value")
        if n!=row["parent"]:
            ref=screens[b,s,m,row["parent"],k]
            vote="lower" if high<float(ref["low"]) else "higher" if low>float(ref["high"]) else "overlap"
            require(row["forecast"]==vote and row["measured"]==direction(b,s,row["parent"],n,k),
                    "wrong measured screen direction")
    expected={}
    for b,s in instances:
        chosen={m:indices[b,s,m]["choice"] for m in studies}
        chosen["human"]="human"
        for left,right in combinations(chosen,2):
            new,old=chosen[left],chosen[right]
            if old and new:
                for k in axes[b]:
                    expected[b,s,left,right,k]=(new,old,direction(b,s,old,new,k))
    picks=index(load("queue-pairs.csv"),set(expected),("board","seed","left","right","axis"))
    for key,row in picks.items():
        require(expected[key]==(row["left_board"],row["right_board"],row["independent"]),
                "wrong comparison of pre-selected layouts")
    print("Sealed menus", len(indices), "first choices", sum(bool(r["choice"]) for r in decisions))


def verify(folder, boards=BOARDS, *, witnesses=None, diagnostics=None):
    cases = {(b, s) for b in boards for s in SEEDS}
    tables = []
    for name in ("trials", "fields", "leaders", "menus", "parity"):
        with (folder / ("copper-" + name + ".csv")).open(encoding="utf-8", newline="") as f:
            table = list(csv.DictReader(f))
        require({(r["board"], r["seed"]) for r in table} == cases, (name, "different starts"))
        tables.append(table)
    matches = []
    for board, seed in sorted(cases):
        rows = [[r for r in tab if (r["board"], r["seed"]) == (board, seed)] for tab in tables]
        matches.extend(check_case(*rows, witnesses=witnesses))
    trials, fields, leaders, menus, parity = tables
    if (folder / "decisions.csv").is_file():
        validate_decisions(folder,trials,fields, diagnostics=diagnostics)
    replays = folder / "copper-controls.csv"
    if replays.is_file():
        with replays.open(encoding="utf-8",newline="") as f:
            validate_replays(trials,parity,list(csv.DictReader(f)))
    native = folder / "copper-checks.csv"
    if native.is_file():
        with native.open(encoding="utf-8", newline="") as f:
            validate_native(trials, list(csv.DictReader(f)))
        print("Checked active, excluded and ignored native checks")
    changes = folder / "copper-area.csv"
    if changes.is_file():
        with changes.open(encoding="utf-8", newline="") as f:
            validate_areas(trials, csv.DictReader(f))
        print("Checked layer controls and modeled area balance")
    for b in boards:
        originals = [r for r in trials if r["board"] == b and r["arm"] == "human"]
        require(len({(r["physical"], r["saved"]) for r in originals}) == 1, "different human files")
    print("Checked assignments, contrasts, individual tests, menu tests, route pairs", *(len(t) for t in tables))
    print("R20 versus R21 copper", dict(Counter(r["status"] for r in parity)))
    parents = [r for r in trials if r["arm"] in PARENTS and r["usable"] == "True"]
    print("Eligible routes", len(parents), "of", len(cases) * len(PARENTS), "assigned")
    for step in ("direct_s", "replay_s"):
        times = [float(r[step]) for r in parents if r[step]]
        require(all(isfinite(t) and t >= 0 for t in times), step)
        print(step, len(times), "median seconds", round(median(times), 2) if times else "n/a")
    for mode in ROLES:
        edits = [r for r in fields if r["before"] in PARENTS and r["after"] == r["before"] + mode]
        for key in ("dc_W", "victim_F"):
            slots = [r for r in edits if r["axis"].partition("/")[0] == key]
            data = physical_pairs(slots)
            print(mode, key, "physical pairs", dict(Counter(r["independent"] for r in data)),
                  "unpaired slots", sum(r["independent"] == "no pair" for r in slots))
            if key == "dc_W":
                pairs = [r for r in data if r["dc_change_pct_low"]]
                if not pairs:
                    continue
                print("Median % change bounds over", len(pairs), "positive baseline pairs",
                      *(round(median(float(r["dc_change_pct_" + k]) for r in pairs), 2)
                        for k in ("low", "high")))
    return matches


def local_summary(folder):
    """A compact audit of each local request against the original and three controls."""
    def rows(name):
        with (folder / ("copper-"+name+".csv")).open(encoding="utf-8",newline="") as f:
            return list(csv.DictReader(f))
    trials={(r["board"],r["seed"],r["arm"]):r for r in rows("trials")}
    fields={(r["board"],r["seed"],r["before"],r["after"],r["axis"].partition("/")[0]):r
            for r in rows("fields")}
    for (board,seed,parent),base in trials.items():
        if parent not in PARENTS:
            continue
        local=parent+"local"
        child=trials[board,seed,local]
        loss=fields[board,seed,parent,local,"dc_W"]
        reason=next((r.get(k) for r in (child,base)
                     for k in ("local_hold","editor_hold","primary_hold","source_status")
                     if r.get(k) and r.get(k)!="measured"),"")
        row=dict(board=board,seed=seed,parent=parent,local=local,status=child["scheduled"],
                 usable=child["usable"],hold=reason if child["usable"]!="True" else "",source=base["saved"],edited=child["saved"],
                 parent_physical=base["physical"],child_physical=child["physical"],
                 job=child["job"],alias=child["alias"])
        for k in ("local_net","local_layer","vias","first_land_mm2","last_land_mm2",
                  "projected_gain_mm2","saved_gain_mm2","saved_fill_gain_mm2","new_planar_mm2","projected_gnd_cut_mm2","saved_gnd_cut_mm2",
                  "projected_gnd_max_share","saved_gnd_max_share"):
            row[k]=child.get(k)
        for side in ("before","after"):
            for bound in ("low","high"):
                row[side+"_"+bound+"_uW"]=loss["shown_"+side+"_"+bound]
        for bound in ("low","high"):
            row["dc_change_pct_"+bound]=loss["dc_change_pct_"+bound]
        for axis in AXES:
            row["vs_parent_"+axis]=fields[board,seed,parent,local,axis]["independent"]
        for suffix in ROLES[:-1]:
            row["vs_"+suffix+"_dc_W"]=fields[board,seed,parent+suffix,local,"dc_W"]["independent"]
        yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--matched", type=Path, help="Write every same-role comparison to a new CSV.")
    parser.add_argument("--local", type=Path, help="Write the local supply evidence to a new CSV.")
    parser.add_argument("--witnesses", type=Path, help="Write the saved drawings that separate on all methods.")
    parser.add_argument("--diagnostics", type=Path, help="Write advisory DC inspection leads separately.")
    args = parser.parse_args()
    witnesses,diagnostics = [],[]
    matches = verify(args.folder, witnesses=witnesses,diagnostics=diagnostics)
    for name, data in (("copper-witnesses.csv",witnesses), ("diagnostics.csv",diagnostics), ("copper-matched.csv",matches),
                       ("copper-local.csv",list(local_summary(args.folder)))):
        table = args.folder / name
        if table.is_file():
            with table.open(encoding="utf-8",newline="") as f:
                public = list(csv.DictReader(f))
            require(public==[{k: "" if v is None else str(v) for k,v in row.items()} for row in data],
                    "inconsistent " + name)
    if args.diagnostics and diagnostics:
        with args.diagnostics.open("x", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(diagnostics[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(diagnostics)
    if args.witnesses:
        with args.witnesses.open("x", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(witnesses[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(witnesses)
    if args.local:
        rows = list(local_summary(args.folder))
        with args.local.open("x", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    if args.matched:
        with args.matched.open("x", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(matches[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(matches)
