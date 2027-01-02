# SPDX-License-Identifier: GPL-3.0-or-later
"""Record retained reference work independently from design and model cost.

Do not sum across studies to estimate wall time. A solver packet can be
reused in many studies. Within one group count a physical artifact and
nominal pitch once, even when it has multiple opportunities.
"""
import argparse
from collections import defaultdict
import math
from pathlib import Path

from compare14 import eligible, paired, reference, support, validated, write


def positive(value):
    if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or value<=0:
        raise ValueError("missing timing or resource observation")
    return value


def inspect(study,records):
    artifacts=defaultdict(list)
    for r in records:
        if not (eligible(r) or reference(r)):
            continue
        artifacts[r["board"],r["artifact_sha"]].append(r)
    receipts=[]
    trials=[]
    for (board,artifact),group in sorted(artifacts.items()):
        grids={support(paired(r)) for r in group}
        fv={r["fv_seconds"] for r in group}
        if len(grids)!=1 or len(fv)!=1:
            raise ValueError("alias timing or mesh disagreement")
        claimed=grids.pop() or ()
        aux={support(r.get("measurements",{}).get("all",{})) for r in group
             if r["arm"]!="human"}
        if len(aux)>1:
            raise ValueError("multiple alternate mesh sets")
        alternate=next(iter(aux),None) or ()
        packets=group[0].get("fields",{})
        if any(r.get("fields",{})!=packets for r in group):
            raise ValueError("alias packet disagreement")
        screens={float(k):v for k,v in packets.items()}
        if len(screens)!=len(packets) or (set(claimed)|set(alternate))-set(screens):
            raise ValueError("unmatched field")
        for check in (claimed,alternate):
            if check and len({screens[k]["mesh"] for k in check})!=len(check):
                raise ValueError("one mesh reused for purported refinement")
        base=dict(study=study,board=board,artifact=artifact,labels=len(group),
                  human=any(r["arm"]=="human" for r in group),
                  strict=any(eligible(r) for r in group))
        trials.append(dict(**base,paired=len(claimed),generated=len(alternate),retained=len(screens),
                           fv_s=fv.pop(),fv_supported=all(r.get("fv_complete") for r in group)))
        for mm,q in sorted(screens.items()):
            nz,ny,nx=q["shape"]
            receipts.append(dict(**base,pitch_mm=positive(mm),paired=mm in claimed,generated=mm in alternate,
                            mesh=q["mesh"],layers=nz,rows=ny,cols=nx,
                            cpu_s=positive(q["cpu_s"]),wall_s=positive(q["elapsed_s"]),
                            worker_peak_KiB=positive(q["peak_kib"]),terminal_s=q["terminal_s"],
                            electric_s=q["electric_s"],terminal_error=bool(q["terminal_error"]),
                            electric_error=bool(q["electric_error"]),thermal_error=bool(q["thermal_error"]),
                            available_heat=bool(q.get("thermal")),energy=q["energy"],kcl=q["kcl"]))
    return trials,receipts


def statistics(study,trials,receipts):
    for b in sorted({v["board"] for v in trials}):
        designs=[r for r in trials if r["board"]==b]
        jobs=[r for r in receipts if r["board"]==b]
        d=dict(study=study,board=b,labels=sum(v["labels"] for v in designs),artifacts=len(designs),
               strict_artifacts=sum(v["strict"] for v in designs),
               with_fv=sum(v["fv_supported"] for v in designs),
               recorded_fv_s=math.fsum(v["fv_s"] for v in designs if v["fv_s"] is not None))
        for mode in ("paired","generated","retained"):
            here=[v for v in jobs if mode=="retained" or v[mode]]
            d[mode+"_probes"]=len(here)
            d[mode+"_artifacts"]=len({v["artifact"] for v in here})
            d[mode+"_cpu_s"]=math.fsum(v["cpu_s"] for v in here)
            d[mode+"_wall_sum_s"]=math.fsum(v["wall_s"] for v in here)
            d[mode+"_peak_KiB"]=max((v["worker_peak_KiB"] for v in here),default=None)
        yield d


def main(roots,out):
    if len({r.name for r in roots})!=len(roots):
        raise ValueError("duplicate study")
    trials,receipts,sums=[],[],[]
    for root in sorted(roots):
        d=validated(root/"judgments.json")
        t,p=inspect(root.name,d["records"])
        trials.extend(t)
        receipts.extend(p)
        sums.extend(statistics(root.name,t,p))
    out.mkdir()
    write(out/"work.csv",trials)
    if receipts:
        write(out/"probes.csv",receipts)
    write(out/"groups.csv",sums)
    for v in sums:
        if v["study"].startswith("both-"):
            print(v["study"],v["artifacts"],v["paired_probes"],round(v["paired_cpu_s"],1),
                  v["paired_peak_KiB"],"KiB")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("out",type=Path)
    p.add_argument("roots",type=Path,nargs="+")
    main(**vars(p.parse_args()))
