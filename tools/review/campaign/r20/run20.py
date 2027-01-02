# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh author and router replication of R19 vs R20 on identical multilayer inputs."""
from argparse import ArgumentParser
from pathlib import Path
import csv
import run18
import runusage20


SEEDS=frozenset((37217,81533))
R19="e41e5e70f340e168388e292bc1d7a077fec3657e00d9961788e2e626a19b494c"
_original=run18.draft.evolve


def pressure(root,key,job,slot):
    """Supply identical measured pressure in both revision arms."""
    if slot not in ("hybrid","capacity2"):
        raise ValueError("invalid slot")
    return _original(root,key,job,"capacity2")


def main(args):
    run18.SEEDS=runusage20.SEEDS=SEEDS
    run18.CONTROL=runusage20.CONTROL=R19
    run18.draft.evolve=pressure
    if args.task=="stats":
        import runpy,sys
        sys.argv=["runstats18.py",str(args.root),"--out",str(args.root/"primary.json")]
        runpy.run_module("runstats18",run_name="__main__")
        return
    if args.task=="usage":
        run18.setup()
        run18.base.inputs(args.root)
        rows=list(runusage20.check(args.root,args.digest))
        with (args.root/"usage.csv").open("x",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        return
    run18.setup()
    jobs,cases=run18.base.sealed(args.root)
    if len(jobs)!=5:
        raise ValueError("unregistered panel")
    for row in cases:
        _,checks,_,_=run18.pilot.inputs(Path(row["data"]))
        if not checks.get("heat",{}).get("part_W"):
            raise ValueError("missing heat declaration")
    if args.task=="run":
        run18.run(args)
        return
    if args.task=="prepare":
        if args.arm=="common":
            run18.base.questions(args.root,args.spool/"common","common")
        else:
            panel=run18.base.inputs(args.root)
            run18.draft.prompts(args.root,args.spool,panel)
            run18.draft.validate(args.root,panel)
        return
    if args.arm!="common":
        run18.draft.validate(args.root,run18.base.inputs(args.root))
    run18.seed10.collect(args.root/args.arm,args.spool/args.arm)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="task",required=True)
    sub.add_parser("stats").add_argument("root",type=Path)
    u=sub.add_parser("usage")
    u.add_argument("root",type=Path)
    u.add_argument("digest")
    for name in ("prepare","collect","run"):
        p=sub.add_parser(name)
        p.add_argument("root",type=Path)
        if name=="run":
            p.add_argument("cad",type=Path)
            p.add_argument("base",type=Path)
            p.add_argument("--current",type=Path)
            p.add_argument("--digest")
            p.add_argument("--workers",type=int,default=4)
            p.add_argument("--resume",action="store_true")
            p.add_argument("slots",nargs="+",choices=run18.base.ORDER)
        else:
            p.add_argument("spool",type=Path)
            p.add_argument("arm",choices=("common","paired") if name=="prepare" else
                           ("common","retry"))
    main(parser.parse_args())
