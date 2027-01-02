# SPDX-License-Identifier: GPL-3.0-or-later
"""Frozen R19 copper cohort. Keep post-placement studies and all diagnostics separate."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

from grade19 import paired, HEADER, PLAN, CONTROL, TREATMENT
import gates12 as g
import lock10 as lock

BOARDS=("sensors","dimmer","pfet","bridge")
SEEDS=(29021,65413)
PARENTS=("fit","retry","hybrid","capacity2")
ARMS=tuple(p+suffix for p in PARENTS for suffix in ("","combined","balanced"))
WHEELS={arm:TREATMENT for arm in ARMS if arm not in PARENTS}


def register(work,board,seal,recovery=False,return_wheel=None):
    if recovery and board!="dimmer":
        raise ValueError("recovery limited to dimmer")
    manifests=work.parent/"copper"/("recovery" if recovery else "return" if return_wheel else "full")
    reg=manifests/(board+".registration.json")
    src=manifests/(board+".json")
    if lock.sha(reg)!=seal:
        raise ValueError("changed edit registration")
    spec=lock.read(reg)
    if (spec["board"]!=board or spec["fieldplan_sha256"]!=PLAN or
            lock.sha(src)!=spec["manifest_sha256"]):
        raise ValueError("unexpected copper study")
    rows=lock.read(src)
    if return_wheel:
        if recovery or spec["return_wheel"]!=return_wheel:
            raise ValueError("unbound diagnostic editor")
        original=register(work,board,spec["primary_registration_sha256"])
        def preserved(slate):
            return [(r["seed"],r["arm"],r["sha256"]) for r in slate if not r["arm"].endswith("guarded")]
        if preserved(rows)!=preserved(lock.read(original)):
            raise ValueError("return diagnostic changed other submissions")
    slots=[(s,a) for s in SEEDS for a in ARMS]
    ledger=spec["rows"]
    if (spec["wheels"]!=WHEELS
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
        if recovery and key[1].startswith("hybrid"):
            raise ValueError("hybrid unavailable on recovery")
        runner=work.parent/("runner/recovery" if recovery else "runner")
        parent=runner/"runs"/(board+"-"+str(key[0]))/key[1]
        if key[1] not in WHEELS:
            if (r["sha256"]!=lock.sha(parent/"board.kicad_pcb")
                    or r["sha256"]!=lock.read(parent/"result.json")["sha256"]):
                raise ValueError("different draft")
        elif (key[0],next(p for p in PARENTS if key[1].startswith(p))) not in seen:
            raise ValueError("unpaired child")
    return src


def run(work,out,board,seal,recovery=False,workers=None,return_wheel=None):
    src=register(work,board,seal,recovery,return_wheel)
    name=("independent-recovery-edit-" if recovery else "independent-return-edit-" if return_wheel else "edit-")+board
    root=work/name
    if (work.name!="clean" or lock.sha(work/"plan/fieldplan.json")!=PLAN
            or lock.digest(g.pin(work/"plan"))!=HEADER):
        raise ValueError("unknown study")
    control=work/(("independent-recovery-" if recovery else "edit-" if return_wheel else "both-")+board)
    def call(script,*args):
        subprocess.run([sys.executable,"-u",str(paired.base/script),*map(str,args)],check=True)

    # The largest study runs like a primary cohort (still capped by the
    # referee's per-pitch field memory guard). Native checks stay serialized.
    if workers is None:
        workers=3 if board=="bridge" or recovery else 2
    if workers not in (2,3):
        raise ValueError("unsupported worker count")
    if not (root/"complete").is_file():
        call("grade_queue.py",work,name,"--automatic",src,"--include-human",board,"--workers",workers,
             *(["--reuse",control] if (control/"complete").is_file() else []))
    if not (root/"heat.csv").exists():
        # A derivative can share exactly the same control mesh and signed probe.
        # Reuse only completed, hash-matched secondary solves.
        reuse=["--reuse",control] if (control/"heat.csv").exists() else []
        call("grade_heat.py",work,name,"--reuse",work/"human",*reuse,"--workers",workers-1)
    call("grade_evidence.py",root/"intervals.csv",root)
    if src!=register(work,board,seal,recovery,return_wheel):
        raise ValueError("different trial")
    # Suppress the historical R14 placement panel. Copper plates come
    # from the registered copper-view generator, with explicit version and parent labels.
    (root/"plates").mkdir(exist_ok=True)
    paired.grade_publish.copy(root,out/name)
    (root/"exported").touch()


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("board",choices=BOARDS)
    p.add_argument("seal")
    p.add_argument("--recovery",action="store_true")
    a=p.parse_args()
    run(a.work.resolve(),a.out,a.board,a.seal,a.recovery)
