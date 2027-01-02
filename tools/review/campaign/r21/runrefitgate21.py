# SPDX-License-Identifier: GPL-3.0-or-later
"""Require a distinct digest-bound native and physical receipt for each Video refit."""
import csv
from pathlib import Path
import sys
from run18 import read,sha


def rows(directory,grade):
    receipts={}
    for p in grade.glob("*/native.json"):
        r=read(p)["result"]
        receipts.setdefault(r["saved_sha256"],[]).append((p,r))
    for candidate in read(directory/"video.json"):
        pcb=Path(candidate["file"])
        if sha(pcb)!=candidate["sha256"]:
            raise ValueError("changed refit")
        (audit,r),=receipts[sha(pcb)]
        g=r["geometry"]
        row=dict(board=candidate["board"],seed=candidate["seed"],arm=candidate["arm"],
                 sha256=sha(pcb),native_packet_sha256=sha(audit),strict=r["strict"],
                 primary_credit=False,mechanical=g["feasible_2d"],
                 changed_anchors=len(g["changed_anchors"]),issues=";".join(r["issues"]))
        for check in ("original","saved","refill"):
            row[check+"_errors"]=sum(r[check]["errors"].values())
            row[check+"_opens"]=r[check]["opens"]
        yield row


if __name__=="__main__":
    directory,grade=map(Path,sys.argv[1:])
    report=list(rows(directory,grade))
    with (directory/"gates.csv").open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=report[0])
        writer.writeheader()
        writer.writerows(report)
    for r in report:
        print(r["seed"],r["arm"],r["strict"],r["mechanical"],r["issues"])
