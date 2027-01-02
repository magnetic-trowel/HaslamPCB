# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the unchanged paired R15 referee on R16 fixtures in a new process."""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r15"))
import grade15 as paired

CONTROL="5341f31d6f6d5d05f9d6c64f1c78836153d448c796a5d379435d25f7ef5176e0"
PLAN="d961d6b10bd77328afc827ebd1f97bc19d809407a6048fdd8743ad27bdf2893b"
HEADER="550c956a3b1fbf07600384cfff737a29bc7ee905485f53cf04a3ee6358a6e6b5"


def main():
    p=argparse.ArgumentParser()
    p.add_argument("step",choices=("primary","alternate","inventory"))
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--digest")
    p.add_argument("--boards-only",nargs="+")
    p.add_argument("--include-alternate",action="store_true")
    a=p.parse_args()
    work=a.work.resolve()
    out=a.out.resolve()
    plan=work/"plan"
    if (paired.lock.sha(plan/"fieldplan.json")!=PLAN
            or paired.lock.digest(paired.gates12.pin(plan))!=HEADER):
        raise ValueError("changed R16 registration")
    # The R15 entry point calls the control wheel R14. Set registrations
    # before importing consumers that bind these module-level constants.
    paired.PLAN=PLAN
    paired.HEADER=HEADER
    paired.R14=CONTROL
    paired.FIRST.update(fit="R15",capacity="R16")
    paired.SECOND.update(hybrid="R15 revision",capacity2="R16 revision")
    if a.step=="primary":
        if not a.digest:
            p.error("primary needs --digest for the frozen wheel")
        paired.main(work,out,a.digest)
    elif a.step=="alternate":
        import grade_alternate
        runner=work.parent/"runner"
        grade_alternate.run(work,out,runner/"alternate-cost.csv",runner/"alternate",a.boards_only)
    else:
        import grade_release15
        rows=list(grade_release15.build(work,out,a.include_alternate))
        path=work/"graded-cohorts.csv"
        with path.open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(len(rows),paired.lock.sha(path))


if __name__=="__main__":
    main()
