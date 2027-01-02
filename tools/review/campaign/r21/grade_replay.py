# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay contact FV at both pitches from scratch and assert exact evidence."""
import csv
import sys
from pathlib import Path

import grade_audit as audit
from grade_contacts import fv,g,l,identity,plain


def verify(work):
    study=work/"human"
    pin=g.pin(work/"plan")
    seen=set()
    for row,rec in g.frozen(study,study/"audit.json"):
        job=rec["job"]
        if job in seen:continue
        seen.add(job)
        decision=g.readpacket(study/job/"native.json")
        if not decision["result"]["submitted_clean"]:
            continue
        key,_=identity(row,rec,study,work/"plan")
        receipt=g.readpacket(work/"contacts"/(l.digest(key)+".json"))
        if receipt["binding"]!=key or not receipt["axes"]:
            raise ValueError("missing packet")
        _,saved=g.entry(study,pin,row,rec)
        _,board,fills=saved
        cfg=fv.fields.inputs(row["data"],board)
        fresh=plain(fv.active_module().dc_study(board,fills,cfg,pitches=receipt["dc"]["pitches_mm"]))
        axes=plain(fv.score10.finite_volume(fresh))
        if receipt["axes"]!=axes or list(audit.methods(fresh))!=list(audit.methods(receipt["dc"])):
            raise ArithmeticError("FV audit mismatch "+job)
        yield dict(board=row["board"],job=job,sha256=key["pcb"],phase_digest=l.digest(list(audit.methods(fresh))),
                   axes_digest=l.digest(axes),seconds=fresh["seconds"])


if __name__=="__main__":
    with open(sys.argv[1],"w",newline="") as f:
        for i,record in enumerate(verify(Path.cwd())):
            if not i:
                writer=csv.DictWriter(f,fieldnames=list(record))
                writer.writeheader()
            writer.writerow(record)
            f.flush()

