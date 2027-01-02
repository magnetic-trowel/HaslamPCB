# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplementary plane or infrastructure replay study with explicitly pinned assessor."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

import grade20
from grade20 import BOARDS
from grade_copper import SEEDS, HEADER, PLAN, g, lock, paired
import grade_join


def study(work,out,board,seal,replay=False,npth=False,native_only=False):
    header,plan=HEADER,PLAN
    if npth:
        from grade_modem import NEW_PLAN,NEW_HEADER
        if board!="modem" or work.name!="holes" or lock.sha(work.parent/"clean/plan/fieldplan.json")!=PLAN:
            raise ValueError("mechanical diagnostic must stay separate")
        plan=grade_join.PLAN=NEW_PLAN
        header=grade_join.HEADER=NEW_HEADER
    source=work.parent/("runner/replay" if replay else "lead/planes")/(board+".json")
    if (lock.sha(source)!=seal or lock.sha(work/"plan/fieldplan.json")!=plan
            or lock.digest(g.pin(work/"plan"))!=header):
        raise ValueError("unbound case")
    rows=lock.read(source)
    expected={}
    for q in rows:
        key=q["seed"],q["arm"]
        f=Path(q["file"])
        if (key in expected or q["board"]!=board or key[0] not in SEEDS or
                key[1] not in (("raw",) if replay else ("fit","supply")) or not f.is_absolute() or
                lock.sha(f)!=q["sha256"]):
            raise ValueError("unbound trial")
        expected[key]=q["sha256"]
    if not replay and any((s,"fit") not in expected for s,a in expected):
        raise ValueError("unpaired supply")
    for (s,role),digest in expected.items():
        if replay:
            raw=work.parent/"runner/runs"/f"{board}-{s}"/"raw/result.json"
            held=lock.read(raw)
            if held.get("failure")!="TimeoutExpired" or held.get("failed_stage")!="place" or held.get("sha256"):
                raise ValueError("not an infrastructure timeout")
        elif role=="fit":
            fit=work.parent/"runner/runs"/f"{board}-{s}"/"fit"
            if digest!=lock.read(fit/"result.json")["sha256"] or digest!=lock.sha(fit/"board.kicad_pcb"):
                raise ValueError("parent not original")

    def call(script,*args):
        subprocess.run([sys.executable,"-u",str(paired.base/script),*map(str,args)],check=True)
    name=("independent-replay-" if replay else "independent-plane-")+board
    root=work/name
    if not (root/"complete").exists():
        call("grade_queue.py",work,name,"--automatic",source,"--include-human",board,
             "--workers","2","--reuse",work/("both-"+board),
             *(["--reuse",work/"independent-fit-modem"] if npth else []),
             *(["--until","native"] if native_only else []))
    if native_only:
        return
    if not (root/"heat.csv").exists():
        call("grade_heat.py",work,name,"--reuse",work/"human","--workers",1)
    call("grade_evidence.py",root/"intervals.csv",root)
    records=grade_join.receipts(root,board)
    generated={k:r["file_sha"] for k,r in records.items() if k[1]!="human"}
    if (generated!=expected or lock.sha(source)!=seal or
            set(records)-set(generated)!={(s,"human") for s in SEEDS}):
        raise ValueError("changed supplementary identity")
    (root/"plates").mkdir(exist_ok=True)
    paired.grade_publish.copy(root,out/(("npth-" if npth else "")+name))
    (root/"exported").touch()


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("board", choices=BOARDS)
    p.add_argument("seal")
    p.add_argument("--replay",action="store_true")
    p.add_argument("--npth",action="store_true")
    p.add_argument("--native-only",action="store_true")
    a=p.parse_args()
    study(a.work.resolve(),a.out.resolve(),a.board,a.seal,a.replay,a.npth,a.native_only)
