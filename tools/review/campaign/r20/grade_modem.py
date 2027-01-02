# SPDX-License-Identifier: GPL-3.0-or-later
"""Regrade the exact Modem rows once under the isolated, pre-frozen mechanical witness."""
from pathlib import Path
import sys

import grade20

NEW_PLAN="25ded3efe0d4b658a32dc8045104a6768b621213a795274c0d188c524dd33d08"
NEW_HEADER="af0c9846a8b93684556b1291908243716014be68f1d120cb75fbe74ac327d43d"
BOARD="modem"


def launch(work,out):
    paired=grade20.primary.paired
    lock=paired.lock
    original=work.parent/"clean"
    if (work.name!="holes" or lock.sha(original/"plan/fieldplan.json")!=grade20.PLAN or
            lock.sha(work/"plan/fieldplan.json")!=NEW_PLAN or
            lock.digest(paired.gates12.pin(work/"plan"))!=NEW_HEADER):
        raise ValueError("unbound assessor")
    registration,diagnostic=(lock.read(d/"plan/fieldplan.json") for d in (original,work))
    if set(registration)!=set(diagnostic) or {k for k in diagnostic if diagnostic[k]!=registration[k]}!={"dc","field","native","sha256"}:
        raise ValueError("different study")
    primary=[x for x in paired.grade_registry.primary(original) if x["board"]==BOARD and x["sha256"]]
    eligible={(x["seed"],x["arm"]):x["sha256"] for x in primary}
    if len(eligible)!=len(primary):
        raise ValueError("repeated slot")
    root=work/("both-"+BOARD)
    root.mkdir(exist_ok=True)
    # Identical human FV is never imported from a different reviewer.
    import grade_queue
    rows=[]
    runs=work.parent/"runner/runs"
    for second in (False,True):
        for row in grade_queue.nominations(original,runs,BOARD,second):
            if not second or row["arm"]!="human":
                rows.append(row)
    if {(r["seed"],r["arm"]):r["files"][lock.PCB] for r in rows if r["arm"]!="human"}!=eligible:
        raise ValueError("changed candidates")
    if lock.sha(work/"plan/humans.json")!=lock.sha(original/"plan/humans.json"):
        raise ValueError("changed controls")
    import subprocess
    # Never reuse primary native packets across this change of assessor.
    order=[dict(board=BOARD,seed=r["seed"],arm=r["arm"],file=r["file"],sha256=r["files"][lock.PCB])
           for r in rows if r["arm"]!="human"]
    # Infrastructure replay and supply-plane sensitivity share exactly these grids.
    donors=[work/"independent-fit-modem"]
    for name,manifest,digest in (
            ("replay","runner/replay/modem.json","fb52df72b0de74a7749546d1ac51b615369728db47037f98561128ba3f123949"),
            ("plane","lead/planes/modem.json","013a7dc88a8d171161bb9c8bbb13f2fe6afe1189f2465341f08d53bcc95c26f9")):
        path=work.parent/manifest
        if lock.sha(path)!=digest:
            raise ValueError("sensitivity manifest changed")
        donor=work/("independent-"+name+"-modem")
        signed={(r["seed"],r["arm"]):r["files"][lock.PCB] for r,_ in
                paired.gates12.frozen(donor,donor/"audit.json") if r["arm"]!="human"}
        donors.append(donor)
        for row in lock.read(path):
            key=(row["seed"],row["arm"])
            if signed.pop(key,None)!=row["sha256"] or row["board"]!=BOARD:
                raise ValueError("unsigned sensitivity")
            if key[1]=="fit":
                if eligible.get(key)!=row["sha256"]:
                    raise ValueError("changed fit")
                continue
            arm={"raw":"replay","supply":"supply"}[key[1]]
            if (key[0],arm) in eligible:
                raise ValueError("duplicate sensitivity")
            eligible[key[0],arm]=row["sha256"]
            order.append(dict(row,arm=arm))
        if signed:
            raise ValueError("missing sensitivity")
    source=work/"modem.json"
    if source.exists() and lock.read(source)!=order:
        raise ValueError("changed input")
    lock.write(source,order)
    def call(script,*args):
        subprocess.run([sys.executable,"-u",str(paired.base/script),*map(str,args)],check=True)
    if not (root/"complete").exists():
        call("grade_queue.py",work,root.name,"--automatic",source,"--include-human",BOARD,"--workers",3,*(x for d in donors for x in ("--reuse",d)))
    if not (root/"heat.csv").exists():
        call("grade_heat.py",work,root.name,"--workers",1)
    call("grade_evidence.py",root/"intervals.csv",root)
    rows=paired.gates12.readpacket(root/"judgments.json")
    if rows["fieldplan"]!=NEW_HEADER or {(q["seed"],q["arm"]):q["file_sha"] for q in rows["records"] if q["arm"]!="human"}!=eligible:
        raise ValueError("changed readback")
    (root/"plates").mkdir(exist_ok=True)
    paired.grade_publish.copy(root,out/"npth-modem")
    (root/"exported").touch()


if __name__=="__main__":
    launch(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
