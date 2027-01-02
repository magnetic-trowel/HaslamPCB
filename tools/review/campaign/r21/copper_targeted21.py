# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit supplemental matched fields from the exported grader and copper tables."""
from argparse import ArgumentParser
import csv
from itertools import combinations
import math
from pathlib import Path

from copper_readback21 import AXES, compare, metric, relative_loss, require
from copper_rail_readback21 import FV, close, table
from copper_refined_readback21 import levels
from copper_roles21 import FAMILIES, POOLS

# Each support belongs to a particular group. No direction can combine separate groups.
GROUPS = {
    ("independent-combined1-socket", "79357"):
        ("socket", "paired", (.225, .25), ("human", "retry", "retrycombined")),
    ("independent-combined2-socket", "41843"):
        ("socket", "paired", (.2125, .25),
         ("human", "capacity2", "capacity2combined", "hybrid", "hybridcombined")),
    ("edit-video", "41843"): ("video", "all", (.1125, .1875), FAMILIES["hybrid"]),
    ("edit-video", "79357"): ("video", "all", (.1125, .1875), FAMILIES["retry"] + FAMILIES["hybrid"]),
    ("edit-socket", "41843"): ("socket", "FV only", (), POOLS["all"]),
    ("edit-socket", "79357"): ("socket", "FV only", (), POOLS["all"]),
}
DC_AXES = {"dc_W", "max_drop_V", "sense_V"}
FACTORS = {"uW":1e6, "uV":1e6, "A/mm2":1, "nH":1e9, "K":1,
           "pH":1e12, "mm2":1, "uohm":1e6, "pF":1e12}


def inputs(path):
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            key = r["study"], r["seed"]
            if key not in GROUPS or r["group"] not in {"axes", "electric", "supplement-only"}:
                continue
            if r["study"] == "edit-video" and r["arm"] == "human":
                continue
            if r["group"] == "supplement-only":
                require(r["key"] == "thermal_rise_K" and r["method"] in {"area", "area-split"},
                        "unknown supplementary heat check")
                r = dict(r, key="heat_sensitivity")
            yield key, r


def bind(row, trial, loss, scope, pitches):
    """Bind each measurement to the exact saved board, admissibility and contact study."""
    require(trial["usable"] == "True" and row["nominee"] == "True" and
            row["job"] == trial["job"] == loss["job"] and
            row["pcb_sha256"] == trial["saved"] == loss["saved"] and
            row["artifact"] == trial["artifact"] and len(trial["physical"]) == 64 and
            row["contact_sha256"] == loss["contact_receipt"] and
            len(loss["contact_receipt"]) == len(loss["load_sha256"]) == 64,
            "different supplemental job or artifact")
    if row["arm"] == "human":
        require(row["human_as_saved"] == trial["submitted_clean"] == trial["mechanical"] == "True"
                and scope != "all", "human must be mechanically sound on original fill")
    else:
        require(row["strict"] == trial["strict"] == "True", "held automated candidate")
    require(levels(row["fv_mm"]) == levels(loss["contact_mm"]) and row["fv_complete"] == "True",
            "different refinement or missing FV")
    if scope != "FV only":
        require(row["scope"] == scope and levels(row["pitches_mm"]) == pitches,
                "wrong mesh or field support")
    return (pitches, levels(row["fv_mm"]), loss["phases"], loss["load_sha256"], scope)


def interval(row, base, model, count, loss):
    if base == "heat_sensitivity":
        require(row["group"] == "supplement-only" and row["method"] == model
                and all(0 <= float(row[k]) < math.inf for k in ("grid_span", "contact_span")),
                "unbound heat check")
    else:
        require(row["group"] == ("electric" if base.endswith("_F") else "axes") and
                row["method"] == model and int(row["count"]) == count,
                "different method or sample count")
    lo, mid, hi = (float(row[k]) * FACTORS[AXES[base]] for k in ("low", "median", "high"))
    require(0 <= lo <= mid <= hi and math.isfinite(hi), "invalid interval")
    if base == "dc_W" and (model != "peec" or row["study"] == "edit-video"):
        require(close(lo, float(loss[model+"_low_uW"])) and close(hi, float(loss[model+"_high_uW"])),
                "inconsistent shared DC measurement")
    return lo, hi


def make(folder, path, *, groups=GROUPS):
    trials, losses = [{(r["board"], r["seed"], r["arm"]): r for r in table(folder, name)}
                      for name in ("trials", "refined-loss")]
    wanted = {}
    for r in table(folder, "fields"):
        side = (r["board"], r["seed"], r["before"], r["after"])
        wanted.setdefault(side, {})[r["axis"]] = r
    source = {}
    for key, row in inputs(path):
        if key not in groups:
            continue
        board, scope, pitches, roles = groups[key]
        arm = row["arm"]
        require(arm in roles and row["board"] == board, "unexpected comparison group member")
        name = (board, key[1], arm)
        support = bind(row, trials[name], losses[name], scope, pitches)
        data = source.setdefault(key, {})
        require(data.setdefault("support", support) == support, "mismatched loads or mesh phases")
        token = (arm, row["key"], row["method"])
        require(token not in data, "duplicate measurement")
        data[token] = row
    for key, (board, scope, pitches, roles) in groups.items():
        study, seed = key
        data = source.get(key, {})
        require({t[0] for t in data if t != "support"} == set(roles), "missing selected cohort")
        support = data["support"]
        ids = {a: trials[board, seed, a]["physical"] for a in roles}
        for old, new in combinations(roles, 2):
            rows = wanted[board, seed, old, new]
            require({k.partition("/")[0] for k in rows} == set(AXES), "incomplete metric roster")
            for axis, primary in rows.items():
                base = axis.partition("/")[0]
                if scope == "FV only" and base not in DC_AXES:
                    continue
                models = {k:4 for k in FV} if scope == "FV only" else metric(base)
                if base == "heat_sensitivity":
                    models = {model:None for model in ("area","area-split")
                              if any((a,axis,model) in data for a in (old,new))}
                record = dict(study=study, board=board, seed=seed, scope=scope,
                              peec_mm=" ".join(map(str, pitches)),
                              fv_mm=" ".join(map(str, support[1])), load_sha256=support[3],
                              axis=axis, unit=AXES[base], methods=" ".join(models),
                              before=old, after=new, primary=primary["independent"])
                obs = {}
                for side, arm in (("before", old), ("after", new)):
                    trial = trials[board, seed, arm]
                    loss = losses[board, seed, arm]
                    record[side+"_job"] = trial["job"]
                    record[side+"_file"] = trial["saved"]
                    record[side+"_contact"] = loss["contact_receipt"]
                    values = []
                    for model, n in models.items():
                        r = data.get((arm, axis, model))
                        if r is not None:
                            limits = interval(r, base, model, n, loss)
                            values.append(limits)
                            record[f"{model}_{side}_low"], record[f"{model}_{side}_high"] = limits
                    obs[arm] = (support, tuple(values)) if models and len(values) == len(models) else None
                direction = compare(obs, ids, [new], [old])
                record["supplemental"] = direction
                bounds = ("", "")
                if base == "dc_W" and direction not in {"missing", "same"}:
                    bounds = relative_loss(obs[old], obs[new])
                record["change_pct_low"], record["change_pct_high"] = bounds
                yield record


def write_or_verify(folder, path, write=False):
    rows = list(make(folder, path))
    keys = list(dict.fromkeys(k for r in rows for k in r))
    if write:
        with (folder / "copper-targeted.csv").open("x", newline="", encoding="utf-8") as f:
            out = csv.DictWriter(f, fieldnames=keys)
            out.writeheader()
            out.writerows(rows)
    require(table(folder, "targeted") ==
            [{k: str(r[k]) if r.get(k) is not None else "" for k in keys} for r in rows],
            "changed targeted comparison")
    print(len(rows), "supplemental comparisons on explicitly separate supports")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--contacts", type=Path, help="independent contact-intervals.csv")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    write_or_verify(a.folder, a.contacts or a.folder.resolve().parent / "data/contact-intervals.csv", a.write)
