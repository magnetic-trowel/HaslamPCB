# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare a longer prefix against exactly the same hosts, seeds and first deliveries."""
from pathlib import Path
import csv
import sys
from compare19n20 import compare,read,save,ARMS,AXES
from replay19n20 import frontier,replay


BOARDS=("north","right","boost5","buck6","buck5","wide","shift","display")


def eligible(folder):
    with (folder/"campaign.csv").open() as f:
        return {r["run"]+"-"+r["tag"]:r for r in csv.DictReader(f)
                if r["eligible"]=="True" and r["within_route_cpu"]=="True"}


def extend(work,base,seeds):
    names=set()
    added={}
    for board in BOARDS:
        for seed in seeds:
            for arm in ARMS:
                name=f"{arm}-{board}-{seed}"
                path=Path("receipts")/(name+".run.json")
                parent,child=read(base/path),read(work/path)
                if (any(parent[k]!=child[k] for k in ("inputs","parent","seed","arm","board")) or
                        child["slots"][:2]!=parent["slots"] or child["slots"][2]["cpu"]<=parent["cpu"]):
                    raise ValueError("changed or uncharged checkpoint "+name)
                names.add(name)
                slot=child["slots"][2]
                added[name+"-"+slot["tag"]]=dict(cpu=child["cpu"]-parent["cpu"],
                    operator=slot["local"].get("proposal",{}).get("mode","legacy" if slot["local"] else "global"),
                    field=slot["local"].get("proposal",{}).get("field",False))
    compare(work,BOARDS,seeds,count=3)
    folder=work/"checked"
    replay(folder,work/"receipts")
    old={k:r for k,r in eligible(base/"checked").items() if r["run"] in names}
    new=eligible(folder)
    if not old.keys()<=new.keys():
        raise ValueError("lost previous matched receipt")
    def score(r):
        return tuple(float(r["fine."+a]) for a in AXES)
    if any(score(new[k])!=score(r) for k,r in old.items()):
        raise ValueError("changed prior objectives")
    summary={}
    for arm in ARMS:
        before=[r for r in old.values() if r["arm"]==arm]
        after=[r for r in new.values() if r["arm"]==arm]
        opportunities=[k for k in added if k.startswith(arm+"-")]
        summary[arm]=dict(short=len({r["run"] for r in before}),long=len({r["run"] for r in after}),
            short_slots=len(before),long_slots=len(after),
            added_cpu=sum(added[k]["cpu"] for k in opportunities),
            added_eligible=sum(read(folder/(k+".check.json"))["eligible"] for k in opportunities),
            added_matched=sum(k in new for k in opportunities))
    transitions={}
    for b in BOARDS:
        def group(rows):
            return {k:score(r) for k,r in rows.items() if r["board"]==b}
        a=frontier(group(old))
        z=frontier(group(new))
        displaced={k:[j for j,w in z.items() if v!=w and all(i<=h for i,h in zip(w,v))]
                   for k,v in a.items() if k not in z}
        if not all(displaced.values()):
            raise ValueError("missing strict dominance witness")
        transitions[b]=dict(before=sorted(a),after=sorted(z),displaced=displaced,
                            new_vectors=len(set(z.values())-set(a.values())))
    save(folder/"extension.json",dict(summary=summary,added=added,transitions=transitions))
    print(summary)


if __name__=="__main__":
    extend(Path(sys.argv[1]),Path(sys.argv[2]),list(map(int,sys.argv[3:])))
