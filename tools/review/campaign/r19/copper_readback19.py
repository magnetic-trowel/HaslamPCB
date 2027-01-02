# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the copper comparisons from the four public CSVs using only Python.

Checks reported intervals, identities, directions and availability. Authenticating
the underlying CAD and solver receipts requires copper_results19.py and the archive.
"""
import argparse
import csv
from collections import Counter
from itertools import combinations
from math import isclose, isfinite
from pathlib import Path
from statistics import median


BOARDS = ("pfet", "sensors", "dimmer", "bridge")
SEEDS = ("29021", "65413")
PARENTS = ("fit", "retry", "hybrid", "capacity2")
FAMILIES = {p: (p, p + "combined", p + "balanced") for p in PARENTS}
AUTOMATIC = sum(FAMILIES.values(), ())
GROUPS = dict(human=("human",), Astra=("retry",), R18=("fit", *FAMILIES["capacity2"]),
              R19=AUTOMATIC, all=("human", *AUTOMATIC), **FAMILIES)
PAIRS = set().union(*(set(combinations(v, 2)) for v in FAMILIES.values()))
PAIRS.update(("human", k) for k in AUTOMATIC)
AXES = dict(dc_W="uW", max_drop_V="uV", sense_V="uV", concentration_A_mm2="A/mm2", loop_H="nH",
            thermal_rise_K="K", copper_mutual_H="pH", loop_area_mm2="mm2", shared_ohm="uohm",
            world_F="pF", source_F="pF", to_reference_F="pF", other_F="pF", victim_F="pF", heat_sensitivity="K")
DC = {"peec": 2, "wall": 4, "land": 4, "overlay_land": 4, "overlay_wall": 4}
COMPARE = {("R19", r) for r in ("R18", "Astra", "human", *PARENTS)}
COMPARE.update(("R18", r) for r in ("human", "Astra", "retry"))
COMPARE.update((l, r) for l in PARENTS for r in ("human", "retry") if l != r)
COMPARE.update({("capacity2", "fit"), ("capacity2", "hybrid"), ("hybrid", "fit")})


def require(test, detail):
    if not test:
        raise ValueError(detail)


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


def same_role(slots, ids, obs, axis):
    """Compare fixed interventions at equal opportunity, retaining all unavailable slots."""
    key = axis.partition("/")[0]
    shown = next(iter(metric(key)))
    for baseline, challenger in combinations(PARENTS, 2):
        for suffix in ("", "combined", "balanced"):
            left, right = challenger + suffix, baseline + suffix
            token = ""
            if left in ids and right in ids:
                token = slots["fit"]["saved"]
                require(bool(token) and all(p == "fit" or slots[p]["parent_file"] == token
                                            for p in (baseline, challenger)), "unmatched starting route")
            result = compare(obs, ids, [left] if left in ids else [], [right] if right in ids else [])
            row = dict(board=slots["fit"]["board"], seed=slots["fit"]["seed"], role=suffix or "original",
                       left_family=challenger, right_family=baseline, common_fit_sha256=token,
                       axis=axis, unit=AXES[key], shown_method="area" if shown == "shown" else shown)
            for side, arm in (("left", left), ("right", right)):
                row[side] = arm
                row[side + "_artifact"] = slots[arm]["artifact"]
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


def check_case(trials, fields, leaders, menus):
    records = index(trials, {(a,) for a in GROUPS["all"]}, ("arm",))
    slots = {a: records[a,] for a in GROUPS["all"]}
    ids = {}
    for a, r in slots.items():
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
            require(int(r["proposals"]) == 4, "incomplete dry menu")
        else:
            family, = [p for p in PARENTS if a in FAMILIES[p]]
            require(r["parent"] == family and r["parent_file"] == slots[family]["saved"] and family in ids
                    and r["version"] == "0.16.0", "different parent or release")
    options = {k: [v for v in values if v in ids] for k, values in GROUPS.items()}
    axes = {r["axis"].partition("/")[0]: r["axis"] for r in fields}
    require(set(axes) == set(AXES), "missing axis")
    tests = index(fields, {(a, b, k) for a, b in PAIRS for k in axes.values()}, ("before", "after", "axis"))
    wins = index(leaders, {(g, k) for g in GROUPS for k in axes.values()}, ("group", "axis"))
    matches = index(menus, {(a, b, k) for a, b in COMPARE for k in axes.values()}, ("left", "right", "axis"))
    matched = []
    for metric_name, axis in axes.items():
        obs = {}
        for old, new in sorted(PAIRS):
            row = tests[old, new, axis]
            require(row["unit"] == AXES[metric_name], ("different units", axis))
            for side, arm in (("before", old), ("after", new)):
                value = observation(row, side, slots[arm], metric_name)
                require(obs.setdefault(arm, value) == value, (arm, axis, "inconsistent measurement"))
            vote = compare(obs, ids, [new] if new in ids else [], [old] if old in ids else [])
            require(vote == row["independent"], (old, new, axis, "different pair judgment"))
            if metric_name == "dc_W":
                loss_change(row, obs[old], obs[new])
        for group, arms in options.items():
            check_leader(wins[group, axis], arms, obs, ids)
        for left, right in COMPARE:
            x, y = [{ids[a] for a in options[g]} for g in (left, right)]
            item = matches[left, right, axis]
            counts = tuple(int(item[k]) for k in ("left_distinct", "right_distinct", "shared"))
            require(counts == (len(x), len(y), len(x & y)), "different menu size")
            vote = compare(obs, ids, options[left], options[right])
            require(vote == item["independent"], (left, right, axis, "different menu judgment"))
        matched.extend(same_role(slots, ids, obs, axis))
    return matched


def verify(folder, boards=BOARDS, recovery=False):
    cases = {(b, s) for b in boards for s in SEEDS}
    tables = []
    for name in ("trials", "fields", "leaders", "menus"):
        with (folder / ("copper-" + name + ".csv")).open(encoding="utf-8", newline="") as f:
            table = list(csv.DictReader(f))
        require({(r["board"], r["seed"]) for r in table} == cases, (name, "different starts"))
        tables.append(table)
    matches = []
    for board, seed in sorted(cases):
        rows = [[r for r in tab if (r["board"], r["seed"]) == (board, seed)] for tab in tables]
        matches.extend(check_case(*rows))
    trials, fields, leaders, menus = tables
    for b in boards:
        originals = [r for r in trials if r["board"] == b and r["arm"] == "human"]
        require(len({(r["physical"], r["saved"]) for r in originals}) == 1, "different human files")
    print("Checked assignments, contrasts, individual tests and menu tests", *(len(t) for t in tables))
    skipped = {(r["board"], r["seed"], r["arm"]) for r in trials if r["source_status"] == "not assigned"}
    require(skipped == ({("dimmer", s, "hybrid") for s in SEEDS} if recovery else set()), "changed assignment")
    parents = [r for r in trials if r["arm"] in PARENTS and r["usable"] == "True"]
    print("Eligible routes", len(parents), "of", len(cases) * len(PARENTS) - len(skipped), "assigned")
    print("Generation and report replay in seconds, medians",
          *(round(median(float(r[key]) for r in parents), 2) for key in ("direct_s", "replay_s")))
    for mode in ("combined", "balanced"):
        edits = [r for r in fields if r["before"] in PARENTS and r["after"] == r["before"] + mode
                 and (r["board"], r["seed"], r["before"]) not in skipped]
        for key in ("dc_W", "victim_F"):
            data = [r for r in edits if r["axis"].partition("/")[0] == key]
            print(mode, key, dict(Counter(r["independent"] for r in data)))
            if key == "dc_W":
                pairs = [r for r in data if r["dc_change_pct_low"]]
                print("Median % change bounds over", len(pairs), "positive baseline pairs",
                      *(round(median(float(r["dc_change_pct_" + k]) for r in pairs), 2)
                        for k in ("low", "high")))
    return matches


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--recovery", action="store_true", help="Check the separate Dimmer recovery.")
    parser.add_argument("--matched", type=Path, help="Write every same-role comparison to a new CSV.")
    args = parser.parse_args()
    matches = verify(args.folder, ("dimmer",) if args.recovery else BOARDS, args.recovery)
    if args.matched:
        with args.matched.open("x", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(matches[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(matches)
