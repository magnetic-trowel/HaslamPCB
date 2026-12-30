# SPDX-License-Identifier: GPL-3.0-or-later
"""Publish a secondary thermal summary without modifying the frozen judgments."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import median
import json
import warm12 as w
from warm12 import g, l


def interval(rows):
    values = [v[k]["rise_K"] for v in rows for k in ("area_weighted", "equal_supported")]
    return dict(low=min(values), median=median(v["area_weighted"]["rise_K"] for v in rows),
                high=max(values), contact_span=max(abs(v["area_weighted"]["rise_K"]
                                               - v["equal_supported"]["rise_K"]) for v in rows),
                grid_span=abs(rows[0]["area_weighted"]["rise_K"]-rows[1]["area_weighted"]["rise_K"]))


def covered(r):
    return r["strict"] if r["arm"] != "human" else r["submitted_human"]


def compare(a, b, name):
    left, right = a["scopes"].get(name), b["scopes"].get(name)
    if not left or not right or not covered(a) or not covered(b):
        return None
    x,y = left.get("secondary"), right.get("secondary")
    if not x or not y or left["pitches"] != right["pitches"]:
        return None
    if a["artifact"] == b["artifact"]:
        sign="same"
    elif x["high"] < y["low"]:
        sign="lower"
    elif x["low"] > y["high"]:
        sign="higher"
    else:
        sign="overlap"
    return dict(board=a["board"],seed=a["seed"],scope=name,left=a["arm"],right=b["arm"],
                direction=sign,low=x["low"]-y["high"],high=x["high"]-y["low"],
                delta=x["median"]-y["median"])


def build(root, results):
    primary = g.readpacket(root/"judgments.json")
    by_job = {}
    scopes = defaultdict(list)
    records = []
    groups = defaultdict(list)
    tests = []
    for x in primary["records"]:
        job=x["job"]
        if job not in by_job:
            full={}
            for p in sorted((root/job).glob("probe-*.json")):
                if p.name.startswith("probe-changed"):
                    continue
                data=g.readpacket(p)
                k=str(data["pitch_mm"])
                if "terminal" not in data:
                    full[k]=dict(status="no primary terminal",original_error=data.get("terminal_error"))
                    continue
                d=g.readpacket(results/job/p.name)
                assert d["binding"]==w.code() and d["job"]==job and d["primary"]==l.sha(p)
                assert d["grid"]==data["mesh_sha256"] and d["pitch_mm"]==data["pitch_mm"]
                full[k]={kk:vv for kk,vv in d.items() if kk not in ("heater_contacts_mm2","binding")}
                if d["status"]=="solved":
                    tests.append(d)
            by_job[job]=full
        row=dict(board=x["board"],seed=x["seed"],arm=x["arm"],id=x["id"],chosen=x["chosen"],
                 job=job,strict=x["strict"],submitted_human=x.get("submitted_human"),artifact=x["artifact_sha"],scopes={})
        records.append(row)
        if x["chosen"]:
            groups[x["board"],x["seed"]].append(row)
        for name,v in x["measurements"].items():
            pitches=v["probe_mm"]
            probes=[by_job[job][str(k)] for k in pitches]
            info=dict(pitches=pitches,original_complete=v["complete"],original_missing=v["missing"],
                      original_thermal=v["axes"].get("thermal_rise_K"),secondary=None,
                      electrical_coverage=not(set(v["missing"])-{"thermal"}))
            if len(probes)==2 and all(pr["status"]=="solved" for pr in probes):
                info["secondary"]=interval(probes)
            row["scopes"][name]=info
    pairs=[]
    for items in groups.values():
        for u,v in combinations(sorted(items,key=lambda t:t["arm"]),2):
            for name in ("nominal","nominated","paired","all"):
                obs=compare(u,v,name)
                if obs:
                    pairs.append(obs)
    stats=Counter(d["status"] for job in by_job.values() for d in job.values())
    errors=Counter(d.get("original_error") for job in by_job.values() for d in job.values()
                   if d.get("original_error"))
    audit=dict(solved=len(tests),prior_gap=sum(t["original_rise_K"] is None for t in tests))
    if tests:
        audit.update(max_relative_area=max(t["area_relative"] for t in tests),
            max_relative_dc=max(t["dc"]["relative_total_error"] for t in tests),
            max_relative_net_L1=max(t["dc"]["relative_sum_net_error"] for t in tests),
            max_relative_heat=max(t[k]["relative_energy"] for t in tests for k in ("area_weighted","equal_supported")),
            max_relative_residual=max(t[k]["residual"] for t in tests for k in ("area_weighted","equal_supported")))
    return dict(code=w.code(),primary=primary["manifest"],fieldplan=primary["fieldplan"],precedence="supplemental only",
        summary=audit,coverage=dict(stats),original_errors=dict(errors),probes=by_job,records=records,pairs=pairs)


if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("root",type=Path)
    cli.add_argument("results",type=Path)
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    summary=build(args.root,args.results)
    g.save(args.out,summary)
    print(json.dumps(summary["summary"],sort_keys=True))
