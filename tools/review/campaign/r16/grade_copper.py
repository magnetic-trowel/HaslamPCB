# SPDX-License-Identifier: GPL-3.0-or-later
"""Frozen R16 copper cohort. Keep post-placement studies and all diagnostics separate."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

from grade16 import paired, HEADER, PLAN
from grade_installed_run import BOARDS, validate
import gates12 as g
import lock10 as lock

REGISTRATION="4a8ba6483d704340725220f606fa36a49419faed03399dfaf833e8320e8fcf26"


def register(work,board):
    manifests=work.parent/"copper/full"
    reg=manifests/"registration.json"
    if lock.sha(reg)!=REGISTRATION or lock.read(reg)["fieldplan_sha256"]!=PLAN:
        raise ValueError("changed copper study")
    spec,=[r for r in lock.read(reg)["rows"] if r["board"]==board]
    src=manifests/(board+".json")
    if lock.sha(src)!=spec["manifest_sha256"] or spec["seed"]!=23017:
        raise ValueError("unexpected choices")
    rows=lock.read(src)
    if ([r["arm"] for r in rows]!=spec["roles"] or any(
            r["board"]!=board or r["seed"]!=23017 or lock.sha(Path(r["file"]))!=r["sha256"]
            for r in rows)):
        raise ValueError("changed edit")
    parent=work.parent/"runner/runs"/(board+"-23017")/"capacity"
    if (rows[0]["arm"]!="capacity" or rows[0]["sha256"]!=lock.sha(parent/"board.kicad_pcb")
            or rows[0]["sha256"]!=lock.read(parent/"result.json")["sha256"]):
        raise ValueError("different seed or parent")
    return src


def run(work,out,board):
    src=register(work,board)
    name="edit-"+board
    root=work/name
    if work.name=="installed":
        validate(work)
        if board not in BOARDS:
            raise ValueError("wrong cohort")
    elif work.name!="grade" or lock.digest(g.pin(work/"plan"))!=HEADER:
        raise ValueError("unknown study")
    hold=board in BOARDS and work.name=="grade"

    def call(script,*args):
        subprocess.run([sys.executable,"-u",str(paired.base/script),*map(str,args)],check=True)

    if not (root/"complete").is_file():
        call("grade_queue.py",work,name,"--automatic",src,"--workers","2",
             *(["--until","native"] if hold else []))
    if hold:
        return
    if not (root/"heat.csv").exists():
        call("grade_heat.py",work,name,"--reuse",work/"human","--workers",1)
    call("grade_evidence.py",root/"intervals.csv",root)
    if src!=register(work,board):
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
    p.add_argument("board",choices=(*BOARDS,"sampler","tone"))
    a=p.parse_args()
    run(a.work.resolve(),a.out,a.board)
