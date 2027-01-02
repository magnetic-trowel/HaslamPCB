# SPDX-License-Identifier: GPL-3.0-or-later
"""R21 independent assessment. One locked role table for initial and shared drafts."""
from pathlib import Path
import runpy
import sys

campaign=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(campaign/"r19"))
import grade19 as primary

PLAN="3abcb44fe0de09dc69fc93ddb56a8a897fcf7371a4d2a3c1a7440d516cd3385e"
HEADER="6e4bfc95431deae1f8842224a5088d822c9d4d27fa702eedfe257bf0b7d68fb2"
CONTROL="cf5e48d434718fb70b4603561d2205a70db3f6e833ef455627e1dda4d4c3077c"
TREATMENT="39fec84030fd4ff0b99d69a9f4171c092941846249c6a088b97fc63033ad0ab4"
EDITOR="f54b0845ef7017cce98314afecc4506573ec3769e0a29dc6646e6c31b7ab7e8f"
BOARDS=("camera","edge","socket","video")
SEEDS=(41843,79357)

primary.PLAN=PLAN
primary.HEADER=HEADER
primary.CONTROL=CONTROL
primary.TREATMENT=TREATMENT
primary.paired.grade_gates.AUTHOR_ARMS=frozenset(("raw","retry","capacity2"))
import grade_copper as copper
copper.BOARDS=BOARDS
copper.SEEDS=SEEDS
copper.PARENTS=("retry","capacity2","hybrid")
copper.ARMS=tuple(p+s for p in copper.PARENTS for s in ("","combined","balanced","guarded","local"))
copper.WHEELS={a:EDITOR for a in copper.ARMS if a not in copper.PARENTS}

def main():
    command=sys.argv[1]
    if command in ("primary","inventory"):
        primary.main(control_label="R20",treatment_label="R21",second_label="R21 coached Astra")
    elif command=="copper":
        _,_,work,out,board,seal=sys.argv
        if board not in BOARDS:
            raise ValueError("unknown circuit")
        copper.run(Path(work).resolve(),Path(out).resolve(),board,seal,workers=3)
    elif command in ("pool","coverage","join"):
        sys.argv.pop(1)
        if command=="coverage":
            sys.argv.extend(["--materialized",str(Path(__file__).with_name("grade_novel.py"))])
        runpy.run_path(str(campaign/"r19"/("grade_"+command+".py")),run_name="__main__")
    else:
        raise ValueError("unknown operation")


if __name__=="__main__":
    main()
