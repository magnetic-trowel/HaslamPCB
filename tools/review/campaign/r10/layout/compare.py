# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare equal-count native placement attempts by measured layout loss.

Supply paired inputs with --left ROOT ARM and --right ROOT ARM. Each ROOT contains
<board>-<seed>/<arm>/result.json. A rejected or open placement counts as
an attempt. This is a diagnostic on routed samples, never a blinded pick.
The fixture objective uses layout_W only for explicitly switched scenarios.
Report other finite axes independently, with their native labels and units.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median


def objective(path, row, axis):
    if axis!="fixture":
        return axis
    # A partial switching measurement must not silently fall back to DC.
    loads,checks = (json.loads((path.parent / f"{k}.json").read_bytes()) for k in ("loads","checks"))
    encoded = json.dumps([loads,checks],sort_keys=True,allow_nan=False).encode()
    if sha256(encoded).hexdigest()!=row["review_inputs_sha256"]:
        raise ValueError("study conditions changed")
    return "layout_W" if checks.get("switching",{}).get("nodes") else "probe_W"


def panel(arms, axis):
    keys = None
    data = {}
    counts = Counter()
    used = set()
    for root,arm in arms:
        route = Path(root).resolve(),arm
        if route in used:
            raise ValueError("the same attempt cannot be counted twice")
        used.add(route)
        rows = sorted(Path(root).glob(f"*/{arm}/result.json"))
        current = set()
        for path in rows:
            row = json.loads(path.read_text(encoding="utf-8"))
            if row["arm"]!=arm:
                raise ValueError("arm mismatch")
            if row.get("source_intact") is False:
                raise ValueError("an input changed during the trial")
            key = (row["name"],row["seed"],row["start_sha256"],row["budget_s"],row["rounds"],
                   row.get("pitch",.5),row.get("review_inputs_sha256"),
                   tuple(sorted((row.get("source_files") or {}).items())),
                   tuple(sorted(row.get("fixed",()))),objective(path,row,axis))
            if key in current:
                raise ValueError("duplicate start")
            current.add(key)
            results = data.setdefault(key,[])
            counts[row["status"]] += 1
            if row["status"]=="measured":
                if row["errors"] or row["opens"] or row["issues"]:
                    raise ValueError("unresolved measurements")
                samples = {k:v[-1] for k,v in row["samples"].items()}
                if key[-1] not in samples or not math.isfinite(samples[key[-1]]):
                    raise ValueError(f"missing measured {key[-1]}")
                results.append((arm,samples))
        if not current or keys is not None and keys!=current:
            raise ValueError("every arm must account for the same starts")
        keys = current
    return data,dict(counts)


def compare(left,right,axis="layout_W"):
    if len(left)!=len(right):
        raise ValueError("compare at equal numbers of attempts")
    a,ca = panel(left,axis)
    b,cb = panel(right,axis)
    if a.keys()!=b.keys():
        raise ValueError("different starts")
    rows = []
    axes = {}
    for key in sorted(a):
        if not a[key] or not b[key]:
            rows.append(dict(board=key[0],seed=key[1],eligible=[len(a[key]),len(b[key])]))
            continue
        metric = key[-1]
        def choose(items):
            return min(items,key=lambda pair:pair[1][metric])
        l,x = choose(a[key])
        r,y = choose(b[key])
        rows.append(dict(board=key[0],seed=key[1],choices=[l,r],axis=metric,**{metric:[x[metric],y[metric]]}))
        for k in sorted(x.keys() & y.keys()):
            if k in ("layout_W","probe_W","max_drop_V") or k.startswith(
                    ("drive_resistance_ohm/","drive_area_mm2/","node_pF/","coupled_pF/",
                     "pulse_W/","charge_W/","area_mm2/","sense_V/")):
                axes.setdefault(k,[]).append((x[k],y[k]))
    summary = {}
    for k,pairs in axes.items():
        ratios = [y/x-1 for x,y in pairs if x>0]
        summary[k] = dict(lower=sum(y<x for x,y in pairs), equal=sum(y==x for x,y in pairs),
                          higher=sum(y>x for x,y in pairs),
                          median_fraction=median(ratios) if ratios else None)
    return dict(selection=f"minimum reviewed {axis} per arm set from clean routed samples",
                caveat="Fine-grid point estimates only. Check uncertainty and independent verification.",
                starts=len(a),outcomes=[ca,cb],comparisons=summary,choices=rows)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("left","right"):
        parser.add_argument("--"+name,nargs=2,action="append",required=True,metavar=("ROOT","ARM"))
    parser.add_argument("--axis",choices=["layout_W","probe_W","fixture"],default="layout_W")
    args = parser.parse_args()
    print(json.dumps(compare(args.left,args.right,args.axis),allow_nan=False,sort_keys=True,indent=2))
