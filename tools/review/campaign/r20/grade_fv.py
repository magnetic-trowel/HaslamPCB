# SPDX-License-Identifier: GPL-3.0-or-later
"""Indicators only. Secondary FV checks at .15 and .125 without changing the primary hold."""
from pathlib import Path
import shutil
import sys

import grade20
import grade_fv_active as fv
import gates12 as g
import lock10 as lock


def run(work, name):
    board="indicators"
    names=("human","both-indicators","independent-plane-indicators","edit-indicators",
           "independent-return-edit-indicators","independent-pooled-indicators")
    if name not in names or lock.sha(work/"plan/fieldplan.json")!=grade20.PLAN:
        raise ValueError("not the registered study")
    plan=work/"plan"
    pin=g.pin(plan)
    if lock.digest(pin)!=grade20.HEADER:
        raise ValueError("wrong referee")
    root=work/name
    expected=dict(fieldplan=grade20.PLAN,reference=lock.sha(fv.dc10.__file__),script=lock.sha(fv.__file__))
    for row,entry in g.frozen(root,root/"audit.json"):
        if row["board"]!=board:
            continue
        job=entry["job"]
        key=dict(expected,job=job)
        target=root/job/"fv-active.json"
        if target.exists():
            continue
        _,saved=g.entry(root,pin,row,entry)
        if saved is None:
            continue
        for donor in names:
            source=work/donor/job/target.name
            if source.is_file():
                if g.readpacket(source)["binding"]!=key:
                    raise ValueError("unbound diagnostic donor")
                shutil.copyfile(source,target)
                print("replayed",donor,job[:12],lock.sha(target),flush=True)
                break
    fv.study(root,plan,board)


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
