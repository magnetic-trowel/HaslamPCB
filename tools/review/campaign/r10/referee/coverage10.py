# SPDX-License-Identifier: GPL-3.0-or-later
"""Describe the checks that actually ran on distinct saved CAD artifacts."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

import lock10 as lock


def summarize(scores):
    seen={}
    for row in scores["candidates"]:
        # Repeated policy labels are not independent physics observations.
        key=row["case"],row["artifact_sha256"]
        body={k:row.get(k) for k in ("strict","axes","coverage","field_support","fv_pitches_mm","missing")}
        if key in seen and seen[key]!=body:
            raise ValueError("same project and excitation have inconsistent evidence")
        seen[key]=body

    counts=Counter()
    missing=Counter()
    for row in seen.values():
        missing.update((row["missing"] or {}).keys())
        if not row["strict"]:
            continue
        counts["native_clean"]+=1
        meshes=(row["field_support"] or {}).get("grids",())
        full=len({k[0] for k in meshes})>=2
        axes=row["axes"] or {}
        coverage=row["coverage"] or {}
        dc=axes.get("dc_W",{})
        peec=full and "peec" in dc
        fv=(len(set(row["fv_pitches_mm"] or ()))>=2 and
            {"land","wall","overlay_land","overlay_wall"}<=dc.keys())
        counts["peec_DC"]+=peec
        counts["FV_DC"]+=fv
        counts["both_DC"]+=peec and fv
        counts["two_field_grids"]+=full
        counts["heat_input"]+=bool(coverage.get("thermal"))
        counts["sense_input"]+=bool(coverage.get("sense"))
        counts["loop_input"]+=bool(coverage.get("loops"))
        counts["drive_input"]+=bool(coverage.get("drives"))
        counts["no_recorded_missing_checks"]+=not row["missing"]
        for tag in ("sense_V","loop_H","loop_area_mm2","copper_mutual_H","shared_ohm",
                    "concentration_A_mm2","thermal_rise_K","pulse_W","charge_W","victim_A","transfer_ohm"):
            counts[tag]+=full and any(name.split("/",1)[0]==tag and values for name,values in axes.items())
    return dict(labels=len(scores["candidates"]),distinct=len(seen),checks=dict(counts),
                missing=dict(missing),scope=(
           "Counts require at least one measurement in that family. Absence may mean no excitation. "
           "FV includes the equivalent land result when there is no explicit via. "
           "Two meshes do not prove convergence. These are imposed electrical probes, not compliance tests."))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("expected")
    a=p.parse_args()
    path=a.root/"scores.json"
    if lock.sha(path)!=a.expected:
        raise ValueError("changed score ledger")
    scores=lock.read(path)
    manifest=lock.read(a.root/"manifest.json")
    if not (scores["manifest_sha256"]==manifest["manifest_sha256"]==lock.digest(manifest["rows"])):
        raise ValueError("incorrect manifest")
    for r,s in zip(manifest["rows"],scores["candidates"],strict=True):
        if (any(s[k]!=v for k,v in r.items() if k!="lock") or
                lock.digest(r["lock"]["files"])!=s["artifact_sha256"] or
                r["job"]!=lock.digest(r["lock"])):
            raise ValueError("unmatched saved copy")
    result=summarize(scores)
    lock.write(a.out,dict(**result,source=a.expected,manifest=scores["manifest_sha256"]))
    print(result["distinct"],result["checks"],result["missing"])
