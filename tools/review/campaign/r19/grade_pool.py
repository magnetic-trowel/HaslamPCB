# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-registration common mesh audit, separate from both original studies."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

from grade_copper import BOARDS, paired, HEADER, PLAN, g, lock
from grade_join import receipts


def candidates(work,board):
    records={}
    for kind in ("both","edit"):
        root=work/(kind+"-"+board)
        if not (root/"complete").is_file():
            raise ValueError("incomplete source")
        if lock.read(root/"binding.json")["fieldplan_sha256"]!=PLAN:
            raise ValueError("changed plan")
        score=g.readpacket(root/"judgments.json")
        if score["fieldplan"]!=HEADER or score["manifest"]!=lock.read(root/"manifest.json")["manifest_sha256"]:
            raise ValueError("changed measurement")
        for r,_ in g.frozen(root,root/"audit.json"):
            if r["board"]!=board:
                raise ValueError("different circuit")
            if r["arm"]=="human":
                continue
            key=r["seed"],r["arm"]
            if key in records:
                if r["arm"] not in ("fit","retry","hybrid","capacity2") or r["files"]!=records[key]["files"]:
                    raise ValueError("different drafts")
            else:
                records[key]=r
    for key,r in sorted(records.items()):
        yield dict(board=board,seed=r["seed"],arm=r["arm"],file=r["file"],sha256=r["files"][lock.PCB])


def run(work,out,board):
    donors=[work/(x+"-"+board) for x in ("both","edit")]
    name="independent-pooled-"+board
    root=work/name
    src=work/(name+".json")
    rows=list(candidates(work,board))
    if src.exists() and rows!=lock.read(src):
        raise ValueError("changed candidates")
    if not src.exists():
        lock.write(src,rows)
    print("pooled",board,len(rows),lock.sha(src),flush=True)

    def call(script,*args):
        subprocess.run([sys.executable,"-u",str(paired.base/script),*map(str,args)],check=True)

    if not (root/"complete").is_file():
        call("grade_queue.py",work,name,"--automatic",src,"--include-human",board,"--workers","2",
             "--reuse",donors[0],"--reuse",donors[1])
    if not (root/"heat.csv").exists():
        call("grade_heat.py",work,name,"--reuse",donors[1],"--workers",1)
    call("grade_evidence.py",root/"intervals.csv",root)
    pooled=receipts(root,board)
    for study in donors:
        control=g.readpacket(study/"judgments.json")["records"]
        for r in control:
            k=r["seed"],r["arm"]
            if any(r[x]!=pooled[k][x] for x in ("case","artifact_sha","file_sha","strict")) or (
                    r["arm"]=="human" and r["submitted_human"]!=pooled[k]["submitted_human"]):
                raise ValueError("inconsistent paired identity")
    (root/"plates").mkdir(exist_ok=True)
    paired.grade_publish.copy(root,out/name)
    (root/"exported").touch()


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("board",choices=BOARDS)
    a=p.parse_args()
    run(a.work.resolve(),a.out,a.board)
