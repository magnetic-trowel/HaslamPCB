# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplementary same-brief placement study using the unchanged primary assessor."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

from grade_copper import SEEDS, HEADER, PLAN, g, lock, paired
from grade_join import receipts


def study(work,out,board,seal):
    source=work.parent/"runner/recovery"/(board+".json")
    if (lock.sha(source)!=seal or lock.sha(work/"plan/fieldplan.json")!=PLAN
            or lock.digest(g.pin(work/"plan"))!=HEADER):
        raise ValueError("unbound case")
    rows=lock.read(source)
    expected={}
    for q in rows:
        key=q["seed"],q["arm"]
        f=source.parent/"runs"/(board+"-"+str(key[0]))/key[1]/"board.kicad_pcb"
        if (key in expected or q["board"]!=board or key[0] not in SEEDS or
                key[1] not in ("fit","retry","capacity2") or Path(q["file"])!=f or
                lock.sha(f)!=q["sha256"] or lock.read(f.with_name("result.json"))["sha256"]!=q["sha256"]):
            raise ValueError("unbound trial")
        expected[key]=q["sha256"]

    def call(script,*args):
        subprocess.run([sys.executable,"-u",str(paired.base/script),*map(str,args)],check=True)
    name="independent-recovery-"+board
    root=work/name
    if not (root/"complete").exists():
        call("grade_queue.py",work,name,"--automatic",source,"--include-human",board,
             "--workers","3","--reuse",work/("both-"+board))
    if not (root/"heat.csv").exists():
        call("grade_heat.py",work,name,"--reuse",work/"human","--workers",1)
    call("grade_evidence.py",root/"intervals.csv",root)
    records=receipts(root,board)
    generated={k:r["file_sha"] for k,r in records.items() if k[1]!="human"}
    if (generated!=expected or lock.sha(source)!=seal or
            set(records)-set(generated)!={(s,"human") for s in SEEDS}):
        raise ValueError("changed supplementary identity")
    (root/"plates").mkdir(exist_ok=True)
    paired.grade_publish.copy(root,out/name)
    (root/"exported").touch()


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("seal")
    a=p.parse_args()
    study(a.work.resolve(),a.out.resolve(),"dimmer",a.seal)
