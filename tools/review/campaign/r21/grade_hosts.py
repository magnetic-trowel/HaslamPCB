# SPDX-License-Identifier: GPL-3.0-or-later
"""Export disjoint host-recovery readiness and finite-volume sensitivities."""
import csv
from pathlib import Path
import sys
import grade21
import grade_anchors
import grade_audit
import gates12 as g
import lock10 as l


def host_rows(root):
    plan=root.parent/"plan"
    board=root.name.split("-")[-1]
    expected=("b6b445a3f1ed2e37d8a3c564aa84ff03f6215c3d4f0818d379b6e1a61435a6d5"
              if board=="camera" else grade21.HEADER)
    if l.digest(g.pin(plan))!=expected:raise ValueError("wrong host plan")
    anchors=list(grade_anchors.read(root))
    support=root/"support"/(board+".json")
    trace=None
    ledger=g.frozen(root,root/"audit.json")
    if support.exists():
        q=g.readpacket(support)
        if (q["program"]!=l.sha(g.__file__) or q["fieldplan"]!=expected or
                q["lock"]!=l.digest([r for _,r in ledger])):
            raise ValueError("unsupported topology trace")
        trace=q["trace"]
    for row,rec in ledger:
        y=g.readpacket(root/rec["job"]/"native.json")
        anchor=[a for a in anchors if a["job"]==rec["job"] and a["arm"]==rec["arm"] and a["seed"]==rec["seed"]]
        if y["job"]!=rec["job"] or not anchor or any(a["sha256"]!=row["files"][l.PCB] for a in anchor):
            raise ValueError("unbound candidate")
        n=y["result"]
        held=[a["ref"] for a in anchor if not a["anchor_pass"]]
        body=[a["ref"] for a in anchor if a["outside"]]
        yield dict(study=root.name,board=board,seed=rec["seed"],arm=rec["arm"],job=rec["job"],
                   pcb_sha256=row["files"][l.PCB],native_sha256=l.sha(root/rec["job"]/"native.json"),
                   strict=n["strict"],as_saved_clean=n["submitted_clean"],mechanical=n["geometry"]["feasible_2d"],
                   anchor_pass=not held,moved=" ".join(held),outside=" ".join(body),
                   validated_pitches=" ".join(str(t["pitch"]) for t in trace if rec["job"] in t["passed"]) if trace else None,
                   support_sha256=l.sha(support) if trace else None)


def export(work,out):
    mount=work.parent/"mount/clean"
    camera=mount/"independent-mount-camera"
    video=work/"independent-host-video"
    refit=work/"independent-refit-video"
    with (out/"host-gates.csv").open("w",newline="") as f:
        for i,r in enumerate(row for path in (camera,video,refit) for row in host_rows(path)):
            if i==0:
                writer=csv.DictWriter(f,fieldnames=list(r))
                writer.writeheader()
            writer.writerow(r)
    grade_audit.export(mount,out/"mount-contact.csv",[camera.name])
    grade_audit.export(work,out/"host-contact.csv",[video.name])


if __name__=="__main__":
    export(*[Path(p).resolve() for p in sys.argv[1:]])
