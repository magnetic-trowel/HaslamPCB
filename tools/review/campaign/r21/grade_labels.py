# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-render paired Camera plates with independently witnessed mechanical vetoes."""
import csv
from pathlib import Path
import sys

import grade21
import gates12 as g
import lock10 as l


def exclusions(work,root):
    with (work/"anchors.csv").open() as f:
        anchor_rows=list(csv.DictReader(f))
    holds={}
    for row,rec in g.frozen(root,root/"audit.json"):
        job=rec["job"]
        ids=row["board"],int(row["seed"]),row["arm"]
        seen=[q for q in anchor_rows if q["job"]==job and q["sha256"]==row["files"][l.PCB]
              and (q["board"],int(q["seed"]),q["arm"])==ids]
        if not seen:
            raise ValueError("missing anchor assessment "+job)
        if any(q["anchor_pass"]!="True" for q in seen):
            holds[ids]="Mount displaced"
        elif ids[-1]=="human" and any(q["outside"]=="True" for q in seen):
            holds[ids]="Body proxy held"
    return holds


def render(work,out):
    root=work/"both-camera"
    if not (root/"exported").exists():raise ValueError("unfinished")
    if l.sha(work/"plan/fieldplan.json")!=grade21.PLAN:raise ValueError("wrong study")
    holds=exclusions(work,root)
    p=grade21.primary.paired
    p.HEADER=grade21.HEADER
    p.FIRST.update(fit="R20",capacity="R21")
    p.SECOND.update(hybrid="R20 evolution",capacity2="R21 coached Astra")
    p.render(root,output=out/root.name,annotations=holds,
             subtitle="Diagnostic only   •   Displaced mounting holes veto the layout   •   Top copper in orange   •   Bottom in cyan")
    print(holds)


def supplementary(root,out):
    import grade_sensitivity
    p=grade21.primary.paired
    p.HEADER=p.gates12.readpacket(root/"judgments.json")["fieldplan"]
    p.FIRST.update(fit="R20",capacity="R21")
    p.SECOND.update(hybrid="R20 evolution",capacity2="R21 coached Astra")
    calls={}
    holds={}
    for r in grade_sensitivity.rows(root):
        k=r["board"],r["seed"],r["arm"],r["artifact"]
        if r["arm"]=="human" and not r["human_as_saved"]:
            holds[k[:3]]="Body proxy held"
        if r["group"] in ("axes","supplement-only"):
            calls.setdefault(k,{}).setdefault(r["key"],{})[r["method"]]=dict(r,median=float(r["median"]))
    area=bool(calls) and all("area" in axes.get("thermal_rise_K",{}) for axes in calls.values())
    heat="area" if area else "steady"
    status="   •   Human body proxy held" if root.name=="independent-matched-camera" else ""
    p.render(root,output=out/root.name,show_primary=True,supplemental=calls,annotations=holds,
             heat_method=heat,
             subtitle=f"Common meshes   •   PEEC and {heat} heat sensitivity{status}   •   Top orange, bottom cyan")


if __name__=="__main__":
    render(Path(sys.argv[1]),Path(sys.argv[2]))
