# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired whole-board projection summaries. Requires no external data."""
from pathlib import Path
import csv,sys,statistics
sets={}
for f in (sys.argv[1:] or ["main.csv","fine.csv"]):
    with Path(f).open() as s:
        for r in csv.DictReader(s):
            key=(r["pitch_mm"],r["phase_x"],r["phase_y"])
            t=sets.setdefault(key,{})
            if r["arm"] in t:
                prev=t[r["arm"]]
                for field in ("config_sha","board_sha","mesh_sha","status","signed_uohm"):
                    if prev[field]!=r[field]:raise ValueError("inconsistent duplicate")
                continue
            t[r["arm"]]=r
comparisons=[]
for k,m in sets.items():
    for name in ("r14-first","r14-forecast"):
        a,b=m.get("parent"),m.get(name)
        res=dict(pitch_mm=k[0],phase_x=k[1],phase_y=k[2],edit=name,
                 status="ok" if all(t and t["status"]=="ok" for t in (a,b)) else "held")
        if res["status"]=="ok":
            x,y=map(lambda z:float(z["signed_uohm"]),(a,b))
            res.update(parent_uohm=x,edit_uohm=y,delta_abs_uohm=abs(y)-abs(x))
            for field in ("front","back","via","other"):
                res["delta_signed_"+field+"_uohm"]=float(b[field+"_uohm"])-float(a[field+"_uohm"])
        comparisons.append(res)
if any(t["status"]=="ok" for t in comparisons):
    with Path("paired.csv").open("w") as out:
        writer=csv.DictWriter(out,fieldnames=max(comparisons,key=len).keys())
        writer.writeheader();writer.writerows(comparisons)
for p in sorted(set(k[0] for k in sets)):
    allrows=[r for k,m in sets.items() for r in m.values() if k[0]==p and r["status"]=="ok"]
    if not allrows:continue
    print(p,len(allrows),"worst_kcl_energy_replay",*[max(abs(float(r[key] or 0)) for r in allrows) for key in ("kcl","energy_relative","replay_error_uohm")],
          "reciprocity_max_uohm",max(abs(float(r["signed_uohm"])-float(r["reverse_uohm"])) for r in allrows),
          "branch_check_uohm",max(abs(float(r["signed_uohm"])-float(r["energy_uohm"])) for r in allrows),
          "max_KiB",max(int(r["peak_KiB"]) for r in allrows))
    for name in ("r14-first","r14-forecast"):
        t=[r for r in comparisons if r['pitch_mm']==p and r["status"]=="ok" and r["edit"]==name]
        if not t:continue
        vals=[r["delta_abs_uohm"] for r in t]
        print(name,len(t),"improved",sum(x<0 for x in vals),"range median",min(vals),max(vals),statistics.median(vals))
        for r in t:
            if name=="r14-first":
                print(" ",*(round(float(r[x]),5) for x in ("phase_x","phase_y","delta_abs_uohm","delta_signed_front_uohm","delta_signed_back_uohm","delta_signed_via_uohm")))
