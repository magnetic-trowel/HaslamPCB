# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the 0.5.11 compact area to a separate native post-union mask.

The earlier run may be a larger portfolio. Only match its exact default
edits. Never compare portfolio decisions across different option sets.
"""
import argparse
from collections import Counter
from pathlib import Path

import driver8 as d
from driver8_identity import rebind
from driver8_precision import precision, realized, stats
from fixtures8 import read, save, sha


def exchange(a,b):
    old,report = (read(folder/"request.json") for folder in (a,b))
    initial,card = (read(folder/"next.json") for folder in (a,b))
    ref,expected = rebind(old,initial,report)
    loops = report.get("checks",{}).get("loops",{})
    unpaired = sorted(k for k,v in loops.items() if "drive" in v and "receiver" not in v)
    if "roles" in expected and unpaired:
        expected["roles"]["drive_without_receiver"] = unpaired
    if mid := expected.get("trial",{}).get("limited_compact_additions"):
        ids = dict(zip(d.verified_variants(old),d.verified_variants(report),strict=True))
        mid["id"] = ids[mid["id"]]
    changes = {}
    for key,left,right in (("initial",ref,report),("card",expected,card)):
        if d._digest(left)!=d._digest(right):
            changes[key] = sorted(k for k in left.keys()|right.keys() if left.get(k)!=right.get(k))
    output = b/"output.json"
    decision = read(output).get("decision") if output.is_file() else None
    if decision and decision.get("drive_without_receiver",[])!=unpaired:
        changes["decision"] = ["drive_without_receiver"]
    return dict(issued=len(ref["assist"]["variants"]),changes=changes,unpaired=unpaired,
                initial_notice=bool(card.get("roles",{}).get("drive_without_receiver")),
                host_notice=bool(decision and decision.get("drive_without_receiver")),
                rounding=precision(report,card),realized=realized(b,card,report))


def common(before, after, a,b):
    """Require matching edit payloads, rule files, checks and saved CAD text."""
    if not after["rows"]:
        return []
    variants = [d.verified_variants(read(p/"request.json")) for p in (a,b)]
    compatible = []
    for name,right in after["rows"].items():
        left = before["rows"][name]
        for r0,r1 in ((left.get("native"),right.get("native")),(left["status"],right["status"])):
            if r0!=r1:
                raise ValueError("different native result at "+name)
        if name!="input" and variants[0][left["id"]]!=variants[1][right["id"]]:
            raise ValueError("different edit at "+name)
        for ext in (".kicad_pro",".kicad_dru"):
            if left["files"].get(ext)!=right["files"].get(ext):
                raise ValueError("rules changed at "+name)
        paths = [p/"trials"/name/d.BOARD for p in (a,b)]
        if any(p.exists() for p in paths):
            if d.native_text(paths[0])!=d.native_text(paths[1]):
                raise ValueError("different saved layout at "+name)
            compatible.append(name)
    return compatible


def observations(previous, ranked, names):
    """Keep the raw mm² samples as well as absolute changes. No pass threshold."""
    results = []
    for name,rows in ranked["metrics"].items():
        if name not in names:
            raise ValueError("missing matching saved layout")
        old = previous["records"][name]["samples"]
        for net,data in rows.items():
            for metric,(new,gross,corrected) in data.items():
                before = old[metric+"/"+net][0]
                results.append(dict(layout=name,net=net,metric=metric,old=before,new=new,
                                    native=corrected,primitive=gross,drill_effect=gross-corrected,
                                    old_abs=abs(before-corrected),new_abs=abs(new-corrected)))
    return results


def summarize(rows):
    items = [x for r in rows.values() for x in r["observations"]]
    axes = {}
    for axis in sorted({x["metric"] for x in items}):
        sample = [x for x in items if x["metric"]==axis]
        axes[axis] = dict(n=len(sample),changed=sum(x["old"]!=x["new"] for x in sample),
                          clipped=sum(x["primitive"]!=x["native"] for x in sample),
                          smaller_error=sum(x["new_abs"]<x["old_abs"] for x in sample),
                          larger_error=sum(x["new_abs"]>x["old_abs"] for x in sample),
                          old_abs=stats(x["old_abs"] for x in sample),new_abs=stats(x["new_abs"] for x in sample))
    return dict(starts=len(rows),issued=sum(x["issued"] for x in rows.values()),axes=axes,
                notices={name:sum(bool(x.get(name)) for x in rows.values())
                         for name in ("unpaired","initial_notice","host_notice")},
                matched_layouts=Counter(name for x in rows.values() for name in x["matched"]),
                changed_inputs={k:v["changes"] for k,v in rows.items() if v["changes"]})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("host",type=Path)
    p.add_argument("--before",type=Path,required=True)
    args = p.parse_args()
    jobs = d.plans()
    original,later = (d.checked_plan(folder,jobs) for folder in (args.before,args.host))
    if later.get("switches") or not later["host_next"]:
        raise ValueError("expected a public default release")
    evidence = args.host/"driver8-bores.json"
    ranked = args.host/"driver8-bores-rank.json"
    report = read(ranked)
    proof = read(evidence)
    if (report["evidence_sha256"]!=sha(evidence) or proof["plan_sha256"]!=sha(args.host/"plan.json")
            or proof["records"].keys()!=report["records"].keys()):
        raise ValueError("different geometry control")
    rows = {}
    for key,info in jobs.items():
        a,b = args.before/key,args.host/key
        before,after = (d.summarize(key,info,folder) for folder in (a,b))
        requested = read(Path("installed")/key/"checks.json").get("loops",{})
        measured = read(b/"request.json").get("checks",{}).get("loops",{})
        for name,loop in measured.items():
            if "drive" in loop and ("receiver" in loop)!=("receiver" in requested[name]):
                raise ValueError("receiver declaration and measured loop disagree")
        matched = common(before,after,a,b)
        comparison = b/"trials"/"comparison.json"
        data = []
        if key in proof["records"]:
            if proof["records"][key]["comparison_sha256"]!=sha(comparison):
                raise ValueError("changed comparison")
            data = observations(read(a/"trials"/"comparison.json"),report["records"][key]["100"],matched)
        elif comparison.exists() and any(r.get("facing") for r in read(comparison)["records"].values()):
            raise ValueError("incomplete coverage of switch nets")
        dc = {k:after[k] for k in ("loads_sha256","checks_sha256")}
        dc["board_sha256"] = after["parent"][".kicad_pcb"]
        rows[key] = dict(receipts=[before["receipt_sha256"],after["receipt_sha256"]],matched=matched,
                         dc_sha256=d._digest(dc),timing=after["timing"],
                         observations=data,**exchange(a,b))
    totals = summarize(rows)
    save(args.host/"driver8-clipping.json",dict(rank_sha256=sha(ranked),prior_menu=original.get("switches"),
                                                summary=totals,records=rows))
    print({k:v for k,v in totals.items() if k!="axes"},totals["axes"].get("area_mm2"))


if __name__=="__main__":
    main()
