# SPDX-License-Identifier: GPL-3.0-or-later
"""Read back all supplemental return-width comparisons with no external libraries."""
import argparse
import csv
from collections import Counter
from math import isfinite
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from copper_readback20 import (AXES, BOARDS, GROUPS, PARENTS, SEEDS, compare, index,
                               loss_change, observation, require, validate_native)


def table(folder, name):
    with (folder / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def withheld(row):
    """A failed charge balance withholds world and reference outputs as well."""
    a, b, reference, other, world, residual = [float(row[k]) for k in (
        "direct_pF", "reciprocal_pF", "reference_pF", "other_pF", "world_pF", "residual_V")]
    require(all(isfinite(x) for x in (a, b, reference, other, world, residual))
            and residual >= 0 and abs(a-b) <= 1e-10, "invalid portable diagnostic")
    holds = [] if min(a, b) > 0 else ["victim_pF/" + row["receiver"]]
    if holds or world <= 0 or other < 0 or reference <= 0:
        holds += ["world_pF", "reference_pF"]
    return " | ".join(holds)


def signs(entries, original):
    """Audit diagnostics only. These never enter comparison intervals."""
    expected = {("indicators", s, "fit", lev, str(i)) for lev in ("coarse", "fine")
                for s in SEEDS for i in range(4)}
    probes = index(entries, expected, ("board", "seed", "parent", "level", "copy_index"))
    policy = {}
    for (b, s, p, level, i), row in probes.items():
        item = original[b, s, p]
        hold = original[b, s, p + "guarded"]
        require(item["saved"] == row["saved"] and hold["editor_hold"] ==
                "Unresolved projected charge on " + row["receiver"], "different primary sign hold")
        pitch = float(row["pitch_mm"])
        require(isfinite(pitch) and pitch > 0 and int(row["panels"]) > 0, "unsupported columns")
        identity = (row["source"], row["receiver"], row["reference"], row["report"], row["wheel"],
                    pitch if level == "coarse" else pitch * 2)
        require(all(identity) and policy.setdefault(s, identity) == identity, "changed diagnostic inputs")
        require(row["held_outputs"] == withheld(row), "inconsistent charge output holds")
    print("Checked", len(entries), "raw portable sign diagnostics")


def verify(primary, results):
    cases = {(b, s) for b in BOARDS for s in SEEDS}
    original = index(table(primary, "copper-trials.csv"),
                     {(b, s, a) for b, s in cases for a in GROUPS["all"]}, ("board", "seed", "arm"))
    log = index(table(results, "return-trials.csv"),
                {(b, s, p) for b, s in cases for p in PARENTS}, ("board", "seed", "family"))
    fields = table(results, "return-fields.csv")
    if (results / "portable-signs.csv").is_file():
        signs(table(results, "portable-signs.csv"), original)
    expected = set()
    for (b, s, p), row in log.items():
        held = original[b, s, p + "guarded"]
        intended = held["scheduled"] == "no trial" and held["editor_hold"].startswith("Unresolved projected charge on ")
        require(row["primary"] == held["scheduled"] and row["parent"] == original[b, s, p]["saved"],
                "different original")
        status = row["sensitivity"]
        require((status in ("saved", "held", "no trial")) if intended else status == "not attempted",
                "changed intervention set")
        if intended:
            require(row["previous_hold"] == held["editor_hold"] and row["assignment"], "lost original sign hold")
        if status not in ("saved", "held"):
            require(not row["child"], "unrequested substitution")
            continue
        change = float(row["other_metal_mm2"])
        require(isfinite(change) and change >= 0 and row["reference"] and int(row["resized"]) > 0
                and row["invalid_sign"] and row["forecast"] == "withheld", "different return role")
        if status == "saved":
            require(all(row[k] for k in ("child", "artifact", "job", "physical", "strict")),
                    "incomplete saved identity")
            expected.update((b, s, q, p + "guarded", k) for q in (p, p + "combined", p + "balanced") for k in AXES)
    records = index([dict(r, metric=r["axis"].partition("/")[0]) for r in fields],
                    expected, ("board", "seed", "before", "after", "metric"))
    repeated = {}
    for (b, s, old, new, key), cell in records.items():
        before = original[b, s, old]
        trial = log[b, s, new[:-7]]
        after = dict(trial, saved=trial["child"], scheduled="saved", usable=trial["strict"])
        # The independent cohort may bind another native job identifier on a
        # different matched support. Require the exact primary copper and rules.
        before = dict(before, job=cell["before_job"])
        require(cell["unit"] == AXES[key], "different display units")
        values, ids = {}, {}
        for label, name, arm in (("before", old, before), ("after", new, after)):
            result = observation(cell, label, arm, key)
            require(repeated.setdefault((b, s, name, key), result) == result, "inconsistent interval")
            values[name] = result
            if arm["usable"] == "True":
                ids[name] = arm["physical"]
        vote = compare(values, ids, [new] if new in ids else [], [old] if old in ids else [])
        require(vote == cell["independent"], "changed return direction")
        if key == "dc_W":
            loss_change(cell, values[old], values[new])
    if (results / "return-checks.csv").is_file():
        reports = table(results, "return-checks.csv")
        boards = {r["board"] for r in log.values() if r["sensitivity"] == "saved"}
        slots = {k: dict(r) for k, r in original.items() if k[0] in boards and r["job"]}
        for (b, s, p), r in log.items():
            if r["sensitivity"] == "saved":
                slots[b, s, p + "guarded"] = dict(r, arm=p + "guarded", saved=r["child"])
        for r in reports:
            k = r["board"], r["seed"], r["arm"]
            require(k in slots, "unregistered native offer")
            if not r["arm"].endswith("guarded"):
                slots[k]["job"] = r["job"]
        for r in fields:
            require(slots[r["board"], r["seed"], r["before"]]["job"] == r["before_job"],
                    "unmatched native report")
        validate_native(slots.values(), reports)
        print("Checked", len(reports), "supplemental native reports")
    print("Return attempts", dict(Counter(r["sensitivity"] for r in log.values())))
    print("Checked", len(fields), "supplemental directions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    verify(args.primary, args.results)
