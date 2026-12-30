# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize separately recorded passive-cell sensitivity without primary credit."""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import median
import argparse
import json
import split12 as s
import balance12 as b
from warm12 import g,l


def build(root, results, additions, baseline):
    proof=g.readpacket(baseline)
    # Revalidate primary identities, mesh hashes and the complete unchanged
    # secondary analysis before inspecting any tertiary support.
    assert proof==s.plain(b.build(root,results))
    support={}
    more={}
    solved=[]
    for job,grid in proof["probes"].items():
        for h,old in grid.items():
            if old["status"]=="solved":
                support[job,h]=old
                continue
            if old.get("reason")!="cell would join disconnected substrate":
                continue
            name=f"probe-{h}.json"
            delta=g.readpacket(additions/job/name)
            assert delta["script"]==l.sha(s.__file__) and delta["area"]==l.sha(results/job/name)
            for key in ("primary","job","pitch_mm","grid","board"):
                assert delta[key]==old[key]
            more.setdefault(job,{})[h]=delta
            if delta["status"]=="passive split solved":
                assert delta["split_cells"]>0 and delta["added_nodes"]>0
                assert max(delta["relative_area"],delta["relative_faces"])<=1e-6
                assert max(max(delta[k]["relative_energy"],delta[k]["relative_residual"])
                           for k in ("area_weighted","equal_supported"))<=1e-6
                solved.append(delta)
                support[job,h]=delta
    records=proof["records"]
    groups=defaultdict(list)
    for r in records:
        if r["chosen"]:
            groups[r["board"],r["seed"]].append(r)
        for key,scope in r["scopes"].items():
            pair=[(r["job"],str(h)) for h in scope["pitches"]]
            scope["includes_split"]=False
            if scope["secondary"] is None and len(pair)==2 and all(k in support for k in pair):
                scope["includes_split"]=True
                scope["secondary"]=b.interval([support[k] for k in pair])
    directions=[]
    for group in groups.values():
        for left,right in combinations(sorted(group,key=lambda r:r["arm"]),2):
            for key in ("nominal","nominated","paired","all"):
                row=b.compare(left,right,key)
                if row and any(r["scopes"][key]["includes_split"] for r in (left,right)):
                    directions.append(row)
    gaps=Counter(d.get("reason",d["status"])for m in more.values()for d in m.values())
    summary=dict(attempted=sum(gaps.values()),solved=len(solved),outcomes=dict(gaps))
    if solved:
        summary.update(max_relative_area=max(q["relative_area"]for q in solved),
                       max_relative_faces=max(q["relative_faces"]for q in solved),
                       max_relative_dc=max(q["dc"]["relative_total_error"]for q in solved),
                       max_relative_heat=max(q[k]["relative_energy"]for q in solved
                                            for k in ("area_weighted","equal_supported")),
                       max_relative_residual=max(q[k]["relative_residual"]for q in solved
                                            for k in ("area_weighted","equal_supported")))
    return dict(precedence="tertiary passive split sensitivity only",primary=proof["primary"],
                preceding_summary=l.sha(baseline),program=l.sha(__file__),split=l.sha(s.__file__),
                records=records,additional_probes=more,new_pairs=directions,summary=summary)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for arg in ("root","results","additions","baseline","out"):
        parser.add_argument(arg,type=Path)
    q=parser.parse_args()
    doc=build(q.root,q.results,q.additions,q.baseline)
    g.save(q.out,doc)
    print(json.dumps(doc["summary"],sort_keys=True))
