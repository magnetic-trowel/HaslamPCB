# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the unchanged paired R15 referee on R19 fixtures in a new process."""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r15"))
import grade15 as paired

CONTROL="f5be8d7a8b0620eb5521f0f10751e6f6400e03a8416037848a87cddb383d5ef1"
TREATMENT="8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98"
PLAN="7c3835d237acc9101bd21d33a1b6c3ed1253f2ec2360f7b2b32aeed27482f92b"
HEADER="da6dd6c0facf031f6ef52d5a6fee9632a670978c8a22779dc36dfa37eefca622"


def main(control_label="R17",treatment_label="R18",second_label=None):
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
        raise ValueError("changed registration")
    # The R15 entry point calls the control wheel R14. Set registrations
    # before importing consumers that bind these module-level constants.
    paired.PLAN=PLAN
    paired.HEADER=HEADER
    paired.R14=CONTROL
    paired.FIRST.update(fit=control_label,capacity=treatment_label)
    paired.SECOND.update(hybrid=control_label+" evolution",capacity2=second_label or treatment_label+" evolution")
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
