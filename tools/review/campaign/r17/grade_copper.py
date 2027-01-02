# SPDX-License-Identifier: GPL-3.0-or-later
"""Frozen R17 copper cohort. Keep post-placement studies and all diagnostics separate."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

from grade17 import paired, HEADER, PLAN, CONTROL, TREATMENT
import gates12 as g
import lock10 as lock

BOARDS=("buffer","light","logic","valve")
SEEDS=(19531,47221)
ARMS=("fit","r16combined","r17balanced")


def register(work,board,seal):
    manifests=work.parent/"copper/full"
    reg=manifests/(board+".registration.json")
    src=manifests/(board+".json")
    if lock.sha(reg)!=seal:
        raise ValueError("changed edit registration")
    spec=lock.read(reg)
    if (spec["board"]!=board or spec["fieldplan_sha256"]!=PLAN or
            lock.sha(src)!=spec["manifest_sha256"]):
        raise ValueError("unexpected copper study")
    rows=lock.read(src)
    slots=[(s,a) for s in SEEDS for a in ARMS]
    ledger=spec["rows"]
    if (spec["wheels"]!={"r16combined":CONTROL,"r17balanced":TREATMENT}
            or [(r["seed"],r["arm"]) for r in ledger]!=slots
            or any(r["board"]!=board for r in ledger)):
        raise ValueError("different menu")
    def key(r):
        return r["seed"],r["arm"],r["sha256"]
    if [key(r) for r in ledger if r["status"]=="saved"]!=[key(r) for r in rows]:
        raise ValueError("unaccounted edit")
    seen=set()
    for r in rows:
        key=(r["seed"],r["arm"])
        if (r["board"]!=board or key in seen or key[0] not in SEEDS or
                key[1] not in ARMS or lock.sha(Path(r["file"]))!=r["sha256"]):
            raise ValueError("unbound edit")
        seen.add(key)
        parent=work.parent/"runner/runs"/(board+"-"+str(key[0]))/"fit"
        if key[1]=="fit":
            if (r["sha256"]!=lock.sha(parent/"board.kicad_pcb")
                    or r["sha256"]!=lock.read(parent/"result.json")["sha256"]):
                raise ValueError("different draft")
        elif (key[0],"fit") not in seen:
            raise ValueError("unpaired child")
    return src


def run(work,out,board,seal):
    src=register(work,board,seal)
    name="edit-"+board
    root=work/name
    if (work.name!="grade" or lock.sha(work/"plan/fieldplan.json")!=PLAN
            or lock.digest(g.pin(work/"plan"))!=HEADER):
        raise ValueError("unknown study")
    control=work/("both-"+board)
    def call(script,*args):
        subprocess.run([sys.executable,"-u",str(paired.base/script),*map(str,args)],check=True)

    if not (root/"complete").is_file():
        call("grade_queue.py",work,name,"--automatic",src,"--workers","2",
             *(["--reuse",control] if (control/"complete").is_file() else []))
    if not (root/"heat.csv").exists():
        call("grade_heat.py",work,name,"--reuse",work/"human","--workers",1)
    call("grade_evidence.py",root/"intervals.csv",root)
    if src!=register(work,board,seal):
        raise ValueError("different trial")
    # Suppress the historical R14 placement panel. Copper plates come
    # from the registered copper-view generator, with the R16 parent label.
    (root/"plates").mkdir(exist_ok=True)
    paired.grade_publish.copy(root,out/name)
    (root/"exported").touch()


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("board",choices=BOARDS)
    p.add_argument("seal")
    a=p.parse_args()
    run(a.work.resolve(),a.out,a.board,a.seal)
