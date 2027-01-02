# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent installed-layer side study. No changes to the original packets or status."""
import argparse
from pathlib import Path
import time
from types import SimpleNamespace
from grade16 import paired, CONTROL, PLAN
import gates12 as g
import lock10 as lock
import run10

PLAN2="e096998a284e8cdda8b9e330383c14b1fa19c8610b97d2c9f433d517e5331707"
HEADER2="904063689d6ee02f5b8b0ed162f51c7728d119d4213eab31fc79388526eb6b08"
BOARDS=("bipolar","mixer")


def validate(work):
    if work.name!="installed" or lock.sha(work/"plan/fieldplan.json")!=PLAN2:
        raise ValueError("independent plan required")
    other=work.parent/"grade/plan/fieldplan.json"
    if lock.sha(other)!=PLAN or lock.digest(g.pin(work/"plan"))!=HEADER2:
        raise ValueError("registration mismatch")
    study,primary=lock.read(work/"plan/fieldplan.json"),lock.read(other)
    if {k for k,v in study.items() if primary.get(k)!=v}!={"native","dc","field","sha256"}:
        raise ValueError("unexpected plan difference")
    if study.keys()!=primary.keys():
        raise ValueError("changed axes")
    paired.PLAN=PLAN2
    paired.HEADER=HEADER2
    paired.grade14.CONTROL=CONTROL
    paired.FIRST.update(fit="R15 installed",capacity="R16 installed",raw="Astra installed")
    paired.SECOND.update(hybrid="R15 rev. installed",capacity2="R16 rev. installed",
                         retry="Astra rev. installed")


def stage(work,digest):
    opts=SimpleNamespace(work=work,runs=work.parent/"runner/runs",digest=digest)
    seen=set()
    while paired.grade_gates.batch(opts):
        jobs={}
        for done in sorted((work/"batches").glob("*/done")):
            root=done.parent/"audit"
            for row,rec in g.frozen(root,root/"audit.json"):
                job=rec["job"]
                if row["board"] not in BOARDS or job in seen:
                    continue
                seen.add(job)
                if not (root/job/"dc.json").exists() and g.readpacket(root/job/"native.json")["result"]["strict"]:
                    jobs[job]=(row,rec,root)
        if not jobs:
            time.sleep(20)
        for row,rec,root in jobs.values():
            print(run10.job(row,rec,root,"dc"),flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--digest",required=True)
    p.add_argument("--alternate",action="store_true")
    p.add_argument("--board",choices=BOARDS)
    a=p.parse_args()
    work=a.work.resolve()
    validate(work)
    if not a.alternate:
        stage(work,a.digest)
    for b in ([a.board] if a.board else BOARDS):
        if a.alternate:
            import grade_alternate
            manifest=work.parent/"runner/alternate"/(b+".json")
            actual=grade_alternate.verify(work,work.parent/"runner/alternate-cost.csv")
            advertised={k:v for k,v in actual.items() if k[0]==b and v}
            rows=lock.read(manifest)
            saved={(r["board"],r["seed"],r["arm"]):r["sha256"] for r in rows}
            if saved!=advertised or len(rows)!=len(saved):
                raise ValueError("changed alternate cohort")
            if not (work/("independent-"+b)/"exported").exists():
                grade_alternate.one(work,a.out,b,manifest)
        elif not (work/("both-"+b)/"exported").exists():
            paired.run(work,b,a.out)


if __name__=="__main__":
    main()
