# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sensitivity of the installed reviewer's decisions to opposing-face geometry.

Use the exact release Python and -I after the independent KiCad check:

    python -I driver8_face_rank.py host8-final

Read saved samples only. Hold every other physical axis and proposal fixed.
"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path


def load(path, expected=None):
    raw = path.read_bytes()
    if expected and sha256(raw).hexdigest()!=expected:
        raise ValueError("changed "+path.name)
    return json.loads(raw)


def redraw(records, reference, pairs, *, scale=None, ties=()):
    """Replace pair and aggregate overlap and plate values, leaving driver area unchanged."""
    result = deepcopy(records)
    for name,row in result.items():
        changed = set()
        for face in pairs:
            source,other = face["source"],face["opposite"]
            if scale is None and (name,source,other) not in ties:
                continue
            changed.add(source)
            victims = row["facing"][source]
            if scale is None:
                sample = records[reference]["facing"][source].get(other)
            else:
                data = face["layouts"][name]
                sample = dict(mm2=data["native_mm2"][scale],pF=data["native_pF"][scale])
            if sample and sample["mm2"]:
                victims[other] = sample
            else:
                victims.pop(other,None)
        for source in changed:
            victims = row["facing"][source]
            for tag,unit in (("overlap_mm2/","mm2"),("plate_pF/","pF")):
                axis = tag+source
                if scale is None and victims==records[reference]["facing"][source]:
                    row["samples"][axis] = records[reference]["samples"][axis]
                else:
                    row["samples"][axis] = [math.fsum(item[unit] for item in victims.values())]
        # rank() recomputes the full union, including measured zero on absent victims.
        for key in list(row["samples"]):
            if key.startswith(("facing_mm2/","facing_pF/")):
                del row["samples"][key]
    return result


def signals(trade, comparison):
    """Preserve categorical decisions and warnings separately from their magnitudes."""
    view = trade.decision(comparison)
    rows = trade.table(comparison)["rows"]
    compact = dict(recommended=comparison["recommended"],frontier=sorted(comparison["frontier"]),
                   dominance=comparison["dominated_by"],held=view.get("withheld",{}).get("choice"),
                   alternative=view.get("alternative",{}).get("choice"),
                   table_faces=sorted([name,r["source"],r["opposite"],r["change"]]
                                      for name,row in rows.items() for r in row.get("check_facing",[])))
    for key in ("primary","alternative"):
        item = view.get(key,{})
        compact[key+"_higher"] = sorted(item.get("higher_delta",{}))
        compact[key+"_faces"] = sorted([r["source"],r["opposite"],r["change"]]
                                      for r in item.get("check_facing",[]))
        compact[key+"_avoids"] = sorted(item.get("avoids",[]))
    return compact


def analyze(trade, comparison, native, errors):
    records,baseline = comparison["records"],comparison["baseline"]
    def rank(rows):
        return signals(trade,trade.rank(rows,baseline,prefer=comparison["prefer"]))
    original = signals(trade,comparison)
    if rank(records)!=original:
        raise ValueError("unable to reproduce the original ranking")
    pairs = native["pairs"]
    disputed = [(name,p["source"],p["opposite"]) for p in pairs for name,r in p["layouts"].items()
                if name!=baseline and (r["change"]!=r["native_change"] or r["change"]!=r["paired_change"])]
    def differences(**params):
        scenario = rank(redraw(records,baseline,pairs,**params))
        return {k:v for k,v in scenario.items() if v!=original[k]}
    changes = {f"native_{nm}_nm":differences(scale=i) for i,nm in enumerate(errors)}
    if disputed:
        changes["tie_disputed"] = differences(ties=disputed)
        if len(disputed)>1:
            for i,example in enumerate(disputed):
                changes[f"tie_{i}"] = differences(ties=[example])
    return dict(original=original,disputed=disputed,changes=changes)


def main():
    from haslam_review.review import trade,__version__
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("host",type=Path)
    p.add_argument("--partial",action="store_true")
    args = p.parse_args()
    prefix = "partial-" if args.partial else "native-"
    study = load(args.host/(prefix+"faces.json"))
    if study["pending"] and not args.partial:
        raise ValueError("missing native measurements")
    records,totals = {},{}
    for key,native in study["records"].items():
        if native["status"]!="checked":
            continue
        folder = args.host/key
        files = load(folder/"receipt.json",native["receipt_sha256"])["files"]
        if load(folder/"request.json",files["request.json"])["solver_version"]!=__version__:
            raise ValueError("use the original wheel for the decisions")
        comparison = load(folder/"trials/comparison.json",files["trials/comparison.json"])
        if any(r["board_sha256"]!=native["boards"][k]["sha256"] for k,r in comparison["records"].items()):
            raise ValueError("different native and comparison boards")
        row = records[key] = analyze(trade,comparison,native,study["errors_nm"])
        for name,delta in row["changes"].items():
            totals.setdefault(name,Counter())["cases"] += 1
            totals[name].update(delta.keys())
    data = dict(solver_version=__version__,records=records,changes=totals)
    path = args.host/(prefix+"face-rank.json")
    path.write_text(json.dumps(data,indent=1,sort_keys=True,allow_nan=False))
    print({k:dict(v) for k,v in totals.items()})


if __name__=="__main__":
    main()
