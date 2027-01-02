# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh author and router replication of R18 before portfolio evaluation."""
from argparse import ArgumentParser
from pathlib import Path
import csv
import run18
import runusage19


SEEDS=frozenset((29021,65413))
R18="8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98"


def main(args):
    run18.SEEDS=runusage19.SEEDS=SEEDS
    if args.task=="usage":
        run18.setup()
        run18.base.inputs(args.root)
        rows=list(runusage19.check(args.root,R18))
        with (args.root/"usage.csv").open("x",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        return
    if args.task=="run" and args.digest!=R18:
        raise ValueError("unexpected R18 wheel digest")
    run18.main(args)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="task",required=True)
    sub.add_parser("usage").add_argument("root",type=Path)
    for name in ("prepare","collect","run"):
        p=sub.add_parser(name)
        p.add_argument("root",type=Path)
        if name=="run":
            p.add_argument("cad",type=Path)
            p.add_argument("base",type=Path)
            p.add_argument("--current",type=Path)
            p.add_argument("--digest",default=R18)
            p.add_argument("--workers",type=int,default=4)
            p.add_argument("--resume",action="store_true")
            p.add_argument("slots",nargs="+",choices=run18.base.ORDER)
        else:
            p.add_argument("spool",type=Path)
            p.add_argument("arm",choices=("common","paired") if name=="prepare" else
                           ("common","retry"))
    main(parser.parse_args())
