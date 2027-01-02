# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-solve archived R16 pairs for matched ports. No new board credit."""
from pathlib import Path
from argparse import ArgumentParser
import local17 as loc
import results16 as old

if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    loc.BOARDS,loc.SEEDS,loc.HERE=old.BOARDS,old.SEEDS,old.HERE
    args.out.mkdir(exist_ok=True)
    for path in (args.root/"lead/own").glob("*-capacity*.json"):
        loc.pin(args.out/path.name,loc.read(path))
    for b in loc.BOARDS:
        for s in loc.SEEDS:
            print(b,s,loc.run(args.root,args.out,b,s,baseline="capacity",edition=16),flush=True)
    loc.grade(args.root,args.out,args.out/"matched.csv",baseline="capacity",edition=16)
