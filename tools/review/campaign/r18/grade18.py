# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the unchanged paired R15 referee on R18 fixtures in a new process."""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r15"))
import grade15 as paired

CONTROL="f5be8d7a8b0620eb5521f0f10751e6f6400e03a8416037848a87cddb383d5ef1"
TREATMENT="8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98"
PLAN="352d855ff43be4309f858dd33e69c999cd9982fb4820f01dfd914b1f927b055a"
HEADER="66319ce1799c1c32d215c9fe9f226432cb3521a236f626b9394ac44b295e08bc"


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
        raise ValueError("changed R18 registration")
    # The R15 entry point calls the control wheel R14. Set registrations
    # before importing consumers that bind these module-level constants.
    paired.PLAN=PLAN
    paired.HEADER=HEADER
    paired.R14=CONTROL
    paired.FIRST.update(fit="R17",capacity="R18")
    paired.SECOND.update(hybrid="R17 evolution",capacity2="R18 evolution")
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
