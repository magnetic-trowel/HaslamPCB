# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched terminal diagnostics even if a different test, such as FV, was withheld."""
from argparse import ArgumentParser
from pathlib import Path

from grade16 import HEADER
from grade_diagnostic import save
import gates12 as g
import grade_evidence
import lock10 as lock
from score10 import interval


def readout(root):
    study=g.readpacket(root/"judgments.json")
    if study["fieldplan"]!=HEADER or study["manifest"]!=lock.read(root/"manifest.json")["manifest_sha256"]:
        raise ValueError("different study")
    common=None
    for row in study["records"]:
        if not (row["strict"] or row["submitted_human"]):
            continue
        match=row["measurements"]["paired"]
        probes=grade_evidence.standalone(root,study,row)
        if not probes:
            raise ValueError("both terminal packets required")
        pitches=match["probe_mm"]
        if common is None:
            common=pitches
        if pitches!=common:
            raise ValueError("incompatible matched pitch")
        paths=[root/row["job"]/("probe-"+str(p)+".json") for p in pitches]
        points=[g.readpacket(path)["terminal"] for path in paths]
        results={}
        for key,methods in probes.items():
            results["axes",key,"peec"]=methods["peec"]
        if all("thermal" in q for q in points):
            results["axes","thermal_rise_K","steady"]=interval([q["thermal"]["rise_K"] for q in points])
        for loop in points[0]["loops"]:
            for key in ("copper_mutual_H","inductive_V","shared_V","shared_ohm"):
                values=[q["loops"][loop]["coupling"][key] for q in points]
                results["extra","signed_"+key+"/"+loop,"peec"]=interval(values)
        for (group,key,method),value in results.items():
            wrapped=match[group].get(key,{}).get(method)
            if wrapped is not None and wrapped!=value:
                raise ValueError("terminal evidence disagrees with "+key)
            yield dict(study=root.name,board=row["board"],seed=row["seed"],arm=row["arm"],
                       artifact=row["artifact_sha"],job=row["job"],pitch1=pitches[0],pitch2=pitches[1],
                       probe1=lock.sha(paths[0]),probe2=lock.sha(paths[1]),group="supplement-only",
                       key=key,method=method,also_reported=wrapped is not None,**value)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    for name in ("both-sampler","independent-sampler","edit-sampler"):
        save(list(readout(args.work/name)),args.out/name/"terminal-diagnostic.csv")
