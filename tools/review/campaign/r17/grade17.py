# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the unchanged paired R15 referee on R17 fixtures in a new process."""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r15"))
import grade15 as paired

CONTROL="852113352a4ce9f08fff27922d3009ef904e152e820187b6eb98474d0dc9fb0c"
TREATMENT="32850f7fe7bbb277a9541782d6cefa2a14af44b00438115a30cc64008755a205"
PLAN="5fc93363a0fcd9baf5756cccf57c44c3eac9b274c33ff53d3ad4a0c9bcbcfd2a"
HEADER="a6c02694712139569b7088ddbdffb609a2900328bb80efd7f4af2bdf44408a75"


def main():
    p=argparse.ArgumentParser()
    p.add_argument("step",choices=("primary","inventory"))
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--digest")
    a=p.parse_args()
    work=a.work.resolve()
    out=a.out.resolve()
    plan=work/"plan"
    if (paired.lock.sha(plan/"fieldplan.json")!=PLAN
            or paired.lock.digest(paired.gates12.pin(plan))!=HEADER):
        raise ValueError("changed R17 registration")
    # The R15 entry point calls the control wheel R14. Set registrations
    # before importing consumers that bind these module-level constants.
    paired.PLAN=PLAN
    paired.HEADER=HEADER
    paired.R14=CONTROL
    paired.FIRST.update(fit="R16",capacity="R17")
    paired.SECOND.update(hybrid="R16 revision",capacity2="R17 revision")
    if a.step=="primary":
        if a.digest!=TREATMENT:
            p.error("primary needs --digest for the frozen wheel")
        paired.main(work,out,a.digest)
    else:
        import grade_release15
        rows=list(grade_release15.build(work,out,False))
        path=work/"graded-cohorts.csv"
        with path.open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(len(rows),paired.lock.sha(path))


if __name__=="__main__":
    main()
