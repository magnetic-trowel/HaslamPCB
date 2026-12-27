# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched M19n.17/18/19 prefixes, with separate local and global deliveries."""
import csv,sys
from pathlib import Path
from compare19n18 import report,read,save

ARMS=("m17","m18","m19")


def campaign(work,prior,receipts,base,prev,archive):
    report(work,prior,receipts,base,prev,archive,arms=ARMS)
    merged=work/"merged"
    out=merged/"checked"
    results=read(out/"results.json")
    with (out/"campaign.csv").open() as f:
        rows=list(csv.DictReader(f))
    for row in rows:
        folder=merged/row["run"]
        peer=[merged/(a+"-"+row["board"]+"-"+row["seed"]) for a in ARMS]
        parents=[read(merged/"receipts"/(p.name+".run.json"))["parent"] for p in peer]
        if len({read(p/k/"fitness.json")["output"] for p,k in zip(peer,parents)})!=1:
            raise ValueError("different parent copper")
        member=read(folder/row["tag"]/"member.json")
        row["operator"]="global"
        if member.get("local"):
            row["operator"]="incremental"
            if member["parent_sha"]==member["output"] or not (
                    member["local"]["changed_mm2"] or member["local"]["attempts"][-1]["vias"]):
                raise ValueError("unchanged local edit")
    with (out/"campaign.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for arm in ARMS:
        jobs=[r for r in rows if r["arm"]==arm]
        for op in ("global","incremental"):
            selected=[r for r in jobs if r["operator"]==op]
            ok=[r for r in selected if r["eligible"]=="True"]
            results["totals"][arm][op]=dict(count=len(selected),eligible=len(ok),
                matched=len({r["run"] for r in ok if r["within_route_cpu"]=="True"}))
    save(out/"results.json",results)


def challenge(folder):
    """Replay actual promotion against brute force at the finest host pitch."""
    from haslam.stage import promotion
    from compare19n16 import AXES
    with (folder/"campaign.csv").open() as f:
        rows=[r for r in csv.DictReader(f) if r["eligible"]=="True"]
    summary={}
    for board in sorted({r["board"] for r in rows}):
        series={}
        matched=set()
        for r in rows:
            if r["board"]!=board:
                continue
            k=r["run"]+"-"+r["tag"]
            probe=read(folder/(k+".probe.json"))
            if probe["pitches"]!=[.32,.24,.18,.14]:
                raise ValueError("incomplete ladder "+k)
            series[k]=[{a:probe["values"][a][i] for a in AXES} for i in range(4)]
            if any(series[k][1][a]!=float(r[a]) for a in AXES):
                raise ValueError("different layout "+k)
            if r["within_route_cpu"]=="True":
                matched.add(k)
        def check(keys):
            if not keys:
                return {}
            def front(i):
                pts={k:tuple(series[k][i].values()) for k in keys}
                return sorted(k for k,x in pts.items() if not any(
                    x!=y and all(b<=a for a,b in zip(x,y)) for y in pts.values()))
            gate=promotion.reliable({k:series[k][:2] for k in sorted(keys)},
                                    lambda k:series[k][2],lambda k:series[k][3])
            fine=front(3)
            return dict(coarse=front(1),fine=fine,retained=sorted(gate["front"]),
                        missed=sorted(set(fine)-set(gate["front"])),witnesses=gate["eliminated_by"])
        summary[board]=dict(full=check(series),matched=check(matched))
    save(folder/"challenge.json",summary)


if __name__=="__main__":
    if sys.argv[1]=="--challenge":
        challenge(Path(sys.argv[2]))
    else:
        campaign(*map(Path,sys.argv[1:]))
