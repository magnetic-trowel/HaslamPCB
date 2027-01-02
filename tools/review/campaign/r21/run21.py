# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared Astra sketches, independent paired Astra revisions, and a routed challenger."""
import argparse
from pathlib import Path
import run18
import run20


SEEDS=frozenset((41843,79357))
CONTROL="cf5e48d434718fb70b4603561d2205a70db3f6e833ef455627e1dda4d4c3077c"


def main(a):
    run18.SEEDS=SEEDS
    run18.CONTROL=CONTROL
    run18.draft.evolve=run20.pressure
    run18.setup()
    jobs,cases=run18.base.sealed(a.root)
    for row in cases:
        _,checks,_,_=run18.pilot.inputs(Path(row["data"]))
        if not checks.get("heat",{}).get("part_W"):
            raise ValueError("missing heat declaration")
    if a.task=="run":
        if set(a.slots)&{"capacity","capacity2"}:
            import treatment21
            treatment21.install(a)
        return run18.run(a)
    if a.task=="prepare":
        if a.arm=="common":
            return run18.base.questions(a.root,a.spool/"common","common")
        panel=run18.base.inputs(a.root)
        if a.arm=="retry":
            run18.draft.prompts(a.root,a.spool,panel)
        else:
            import treatment21
            treatment21.questions(a,panel)
        return run18.draft.validate(a.root,panel)
    if a.arm!="common":
        run18.draft.validate(a.root,run18.base.inputs(a.root))
    run18.seed10.collect(a.root/a.arm,a.spool/a.arm)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="task",required=True)
    for name in ("prepare","collect","run"):
        p=sub.add_parser(name)
        p.add_argument("root",type=Path)
        p.add_argument("--current",type=Path)
        p.add_argument("--digest")
        if name=="run":
            p.add_argument("cad",type=Path)
            p.add_argument("base",type=Path)
            p.add_argument("--workers",type=int,default=2)
            p.add_argument("--resume",action="store_true")
            p.add_argument("slots",nargs="+",choices=run18.base.ORDER)
        else:
            p.add_argument("spool",type=Path)
            p.add_argument("arm",choices=("common","retry","capacity2"))
    main(parser.parse_args())
