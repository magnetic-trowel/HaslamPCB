# SPDX-License-Identifier: GPL-3.0-or-later
"""Check which nets switch copper faces using matched native and DSN evidence.

Compare only authentic, equivalent native copies across releases. The
two geometry readers approximate arcs and plated openings differently.
Keep these deltas, including tiny ones. No predicted emissions or blanket
assumption that every opposing net is equally sensitive.
"""
import argparse
from collections import Counter,defaultdict
import math
from pathlib import Path
from statistics import median

from fixtures8 import read,save,sha
from host_score8 import evidence
from outcomes8 import csv_file
from selection_audit8 import frontier,scopes


def faces(cold):
    totals={}
    for src,row in cold.items():
        if row["area_mm2"] is None:
            raise ValueError("missing switch geometry")
        by_net=defaultdict(list)
        for f in row["opposing"]:
            by_net[f["to_net"]].append(f)
        totals[src]={}
        for victim,items in by_net.items():
            values=[f["plate_pF"] for f in items]
            totals[src][victim]=dict(mm2=math.fsum(f["area_mm2"] for f in items),
                                     pF=None if None in values else math.fsum(values))
    return totals


def measure(mapping,source,victim,unit):
    if source not in mapping:
        raise ValueError("unmeasured switch node")
    if victim not in mapping[source]:
        return 0.
    return mapping[source][victim][unit]


def decision(folder):
    name="trials/comparison.json"
    if read(folder/"receipt.json")["files"].get(name)!=sha(folder/name):
        raise ValueError("changed comparison evidence")
    return read(folder/name)


def change(base,trial):
    if None in (base,trial):
        return "unknown"
    if trial>base:
        return "new" if base==0 else "higher"
    if trial<base:
        return "absent" if trial==0 else "lower"
    return "same"


def compare(key,old,new,checked,opposing):
    # Include every victim seen by either reader, including disappearing ones.
    reported={k:r.get("facing",{}) for k,r in new["records"].items()}
    sources=set(opposing["input"])
    if (reported.keys()!=checked.keys() or opposing.keys()!=checked.keys() or
            old["records"].keys()!=checked.keys() or old["baseline"]!="input" or new["baseline"]!="input" or
            any(set(v)!=sources for group in (reported,opposing) for v in group.values())):
        raise ValueError("missing layout or compact surface")
    pairs=sorted({(src,v) for group in (reported,opposing) for board in group.values()
                  for src,values in board.items() for v in values})
    rows=[]
    extended=scopes(checked)[0]["extended"]
    samples={name:dict(v["sample"]) for name,v in checked.items()}
    for src,other in pairs:
        for unit in ("mm2","pF"):
            data={name:[measure(g[name],src,other,unit) for g in (reported,opposing)] for name in reported}
            if all(xs[1] is not None for xs in data.values()):
                axis=(src,other,unit)
                extended.append(axis)
                for name,(_,val) in data.items():
                    samples[name][axis]=[val]
            for name,(editor,dsn) in data.items():
                x,y=data["input"]
                row=dict(key=key,board=name,source=src,opposite=other,unit=unit,
                         editor=editor,reference=dsn,
                         abs_error=None if None in (editor,dsn) else abs(editor-dsn))
                if name!="input":
                    row.update(editor_direction=change(x,editor),reference_direction=change(y,dsn),
                               change_error=None if None in (editor,dsn,x,y) else abs((editor-x)-(dsn-y)))
                rows.append(row)
    # Frontier membership comes only from the independent measurements.
    result={}
    for level in ("fine","sampled"):
        members=set(frontier(samples,extended,level=="fine"))
        row=result[level]={"all":sorted(members)}
        for label,decision in (("before",old),("now",new)):
            kept=set(decision["frontier"])
            checked_next=decision.get("verification",{}).get("queue",[])
            row[label]=dict(visible=len(kept & members),
                            retained=len(members & (kept|{decision["baseline"]}|set(decision["unresolved"]))),
                            queue_retained=len(members & (kept|{decision["baseline"]}|set(decision["unresolved"])
                                                        |set(checked_next[:1]))),
                            missed=sorted(members-kept))
    return rows,result


def run(host,special,match,release,out):
    join=read(match)
    if join["failures"] or join["audit"]!=sha(host/"audit.json"):
        raise ValueError("missing matches")
    replay=read(release/"original-replay.json")
    if (replay["pending"] or replay["plans"]!=[sha(p/"plan.json") for p in (host,release)]
            or set(replay["records"])!=set(join["records"])):
        raise ValueError("different or incomplete replay")
    rows,fronts=[],{}
    for key,case in join["records"].items():
        if not case["selected"]:
            continue
        location=release/key
        proof=replay["records"][key]
        if proof["receipts"]!=[sha(p/key/"receipt.json") for p in (host,release)]:
            raise ValueError("changed receipt")
        original=decision(host/key)
        later=decision(location)
        checked={}
        opposing={}
        for name,record in case["rows"].items():
            a=record["original_sha256"]
            b=sha(location/"trials"/name/"board.kicad_pcb")
            pair=proof["layouts"][name]
            if (pair["before_sha256"]!=a or pair["after_sha256"]!=b
                    or original["records"][name]["board_sha256"]!=a
                    or later["records"][name]["board_sha256"]!=b
                    or not all(pair[k] for k in ("native","rules","locks","solids","edges"))):
                raise ValueError("unmatched release geometry")
            ref=checked[name]=evidence(key,name,record,host,special)
            path=(special/key/name if record["used"]["source"]=="separate"
                  else Path("checks")/key/record["branch"])/"audit.json"
            if ref["raw"]["audit_sha256"]!=sha(path):
                raise ValueError("unbound face measurements")
            opposing[name]=faces(read(path)["switch"]["compact"])
        group,fronts[key]=compare(key,original,later,checked,opposing)
        rows.extend(group)
    stats={"groups":len(fronts)}
    for unit in ("mm2","pF"):
        values=[r for r in rows if r["unit"]==unit]
        errors=[r["abs_error"] for r in values if r["abs_error"] is not None]
        moves=[r for r in values if r["board"]!="input"]
        changed=[r for r in moves if r["editor_direction"]!=r["reference_direction"]]
        stats[unit]=dict(observations=len(values),known=len(errors),median_abs=median(errors) if errors else None,
                         maximum_abs=max(errors,default=None),transitions=len(moves),mismatches=len(changed),
                         max_mismatch=max((r["change_error"] for r in changed if r["change_error"] is not None),default=None),
                         directions=dict(Counter(r["editor_direction"]+" to "+r["reference_direction"] for r in moves)))
    for kind in ("fine","sampled"):
        panels=[g[kind] for g in fronts.values()]
        stats[kind]=dict(total=sum(len(p["all"]) for p in panels),
                         **{f"{k}_{m}":sum(p[k][m] for p in panels)
                            for k in ("before","now") for m in ("visible","retained","queue_retained")})
    out.mkdir(parents=True)
    if rows:
        csv_file(out/"checks.csv",rows)
    save(out/"fronts.json",fronts)
    save(out/"summary.json",stats)
    print(stats)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("host","special","match","release","out"):
        p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
