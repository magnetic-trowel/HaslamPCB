# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage registered alternatives through objective-free support selection."""
import argparse
import subprocess
import sys
from pathlib import Path
from grade16 import paired, PLAN, HEADER
from grade_installed_run import validate
import gates12 as g
import lock10 as lock


def main(work,board):
    if work.name=="installed":
        validate(work)
    elif work.name!="grade" or lock.sha(work/"plan/fieldplan.json")!=PLAN or lock.digest(g.pin(work/"plan"))!=HEADER:
        raise ValueError("unexpected primary")
    else:
        paired.PLAN=PLAN
        paired.HEADER=HEADER
    import grade_alternate
    actual=grade_alternate.verify(work,work.parent/"runner/alternate-cost.csv")
    manifest=work.parent/"runner/alternate"/(board+".json")
    rows=lock.read(manifest)
    saved={(x["board"],x["seed"],x["arm"]):x["sha256"] for x in rows}
    if len(saved)!=len(rows) or saved!={k:v for k,v in actual.items() if k[0]==board and v}:
        raise ValueError("unexpected alternatives")
    primary=work/("both-"+board)
    if not (primary/"history/fv/0000.json").exists():
        raise ValueError("wait for primary FV")
    subprocess.run([sys.executable,"-u",str(paired.base/"grade_queue.py"),str(work),
        "independent-"+board,"--automatic",str(manifest),"--reuse",str(primary),
        "--workers","2","--until","support"],check=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("work",type=Path)
    parser.add_argument("board")
    args=parser.parse_args()
    main(args.work.resolve(),args.board)
