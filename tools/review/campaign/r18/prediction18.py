# SPDX-License-Identifier: GPL-3.0-or-later
"""Prospective geometry-screen directions and generating axes, before copper edits."""
from argparse import ArgumentParser
from collections import Counter
from results18 import SEEDS,BOARDS,Path,read,records,eligible,direct,write
from options14 import stamp

TESTS={"relative_feed_cost":"dc_W","grown_feed":"dc_W","density_cost":"concentration_A_mm2",
       "drive_fan_mm2":"loop_H/transient","preview_pickup_nH":"copper_mutual_H/transient",
       "victim_exposure_mm":"victim_F","preview_rise_K":"thermal_rise_K","heat_interaction":"thermal_rise_K"}


def rows(root,b,s):
    cohort=records(root/"grade"/("both-"+b),s,SEEDS)
    old,new=cohort["fit"],cohort["capacity2"]
    job=root/"runner/runs"/f"{b}-{s}"
    planfile=job/"capacity2/layout.json"
    if not planfile.is_file():
        return
    plan=read(planfile)["placement"]
    key=plan.get("exit_plan",{}).get("evolved")
    if not key:
        return
    a=plan["alternatives"][0]
    c,=[v for v in plan["alternatives"] if v["id"]==key]
    evolution=plan["evolution"]
    drivers=[g["drivers"][key] for g in evolution["generations"] if key in g["drivers"]]
    if len(drivers)!=1 or a["place"]!=read(job/"fit/decision.json")["place"]:
        raise ValueError("wrong ancestry")
    for name,q in (("fit",old),("capacity2",new)):
        if eligible(q) and q["file_sha"]!=stamp(job/name/"board.kicad_pcb"):
            raise ValueError("substitution")
    for k,test in TESTS.items():
        group="electric" if test=="victim_F" else "axes"
        start,end=(v["estimates"].get(k) for v in (a,c))
        direction="unknown" if None in (start,end) else "lower" if start>end else "higher" if start<end else "equal"
        full="held"
        if eligible(old) and eligible(new):
            if group=="electric":
                test,=[key for key in old["measurements"]["paired"][group] if key.startswith(test+"/")]
            full=direct(new,old,group,test)
        state=("no prediction" if direction not in ("lower","higher") else
               "unresolved" if full not in ("lower","higher") else
               "confirmed" if direction==full else "reversed")
        yield dict(board=b,seed=s,driver=drivers[0],prediction=k,start=start,end=end,
                   direction=direction,reference=test,full=full,outcome=state)


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    data=[r for b in BOARDS for s in SEEDS for r in rows(args.root,b,s)]
    write(args.out,data)
    print(Counter(r["driver"] for r in data if r["prediction"]=="grown_feed"))
    for test in TESTS:
        print(test,Counter(r["outcome"] for r in data if r["prediction"]==test))
