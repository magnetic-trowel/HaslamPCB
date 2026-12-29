# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover matched FV evidence, keeping the original arms and scores immutable."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

import lock10 as lock
import run10
import score10


def observe(reference, measured, arm):
    before=reference["axes"]["dc_W"]
    after=measured["axes"]["dc_W"]
    if not all({"peec","land","wall","overlay_land","overlay_wall"}<=x.keys() for x in (before,after)):
        raise ValueError("insufficient support")
    return dict(arm=arm,direction=score10.compare_axis(after,before),
                change_fraction={k:x["median"]/before[k]["median"]-1 for k,x in after.items()})


def summarize(root,additional,expected):
    run10.independent()
    import ballot10,contact_grid10
    if lock.sha(additional/"secondary.json")!=expected:
        raise ValueError("wrong independent recheck")
    manifest=lock.read(root/"manifest.json")
    ballots=ballot10.paired(lock.read(root/"scores.json"),manifest)
    reports=lock.read(additional/"secondary.json")
    result={}
    for case,study in reports.items():
        plan=study["plan"]
        if plan!=lock.read(additional/(case+"-plan.json")) or plan["manifest"]!=manifest["manifest_sha256"]:
            raise ValueError("changed grid plan")
        cohort={r["job"] for rows in ballots.values() for r in rows if r["case"]==case and r["strict"]}
        if cohort!=set(study["measurements"]) or sorted(cohort)!=plan["jobs"]:
            raise ValueError("missing a layout")
        tested={}
        failures=Counter()
        maximum_kcl=maximum_energy=max_movement=seconds=0.
        for key in sorted(cohort):
            packet=lock.read(additional/(key+".json"))
            if (packet.pop("sha256")!=lock.digest(packet) or packet["code"]!=run10.fingerprint("dc")
                    or packet["job"]!=key or packet["program"]!=lock.sha(contact_grid10.__file__)
                    or packet["result"]["pitches_mm"]!=plan["pitches_mm"]):
                raise ValueError("changed solver or mesh")
            seconds+=packet["elapsed_s"]
            native,old,field=[contact_grid10.original(root,key,s) for s in ("native","dc","field")]
            failures["previous"]+=not old["complete"]
            dc=packet["result"]
            failures["supplement"]+=not dc["complete"]
            row=tested[key]=score10.metrics(native,dc,field)
            if row!=study["measurements"][key]["analysis"]:
                raise ValueError("score mismatch")
            maximum_kcl=max(maximum_kcl,row["fv"]["max_kcl"])
            maximum_energy=max(maximum_energy,row["fv"]["max_energy"])
            if old["complete"]:
                before=score10.finite_volume(old)["dc_W"]
                for k,v in before.items():
                    max_movement=max(max_movement,abs(row["fv"]["dc_W"][k]["median"]/v["median"]-1))
        directions={}
        chosen={(seed,arm):r["job"] for (_,seed,arm),rows in ballots.items()
                for r in rows if r["chosen"] and r["case"]==case}
        for (seed,arm),key in sorted(chosen.items()):
            if arm=="native":
                continue
            directions.setdefault(str(seed),[]).append(observe(tested[chosen[seed,"native"]],tested[key],arm))
        result[case]=dict(board=plan["board"],designs=len(cohort),incomplete=failures,
            previous=plan["previous"],pitches=plan["pitches_mm"],bound=plan["maximum_open_pitch_mm"],
            maximum_kcl=maximum_kcl,maximum_energy=maximum_energy,
            largest_relative_shift_on_complete_FV_medians=max_movement,worker_seconds=seconds,
            relative_to_native=directions)
    return dict(manifest=manifest["manifest_sha256"],recheck=expected,groups=result)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("root","additional","out"):
        p.add_argument(key,type=Path)
    p.add_argument("expected")
    a=p.parse_args()
    lock.write(a.out,summarize(a.root,a.additional,a.expected))
