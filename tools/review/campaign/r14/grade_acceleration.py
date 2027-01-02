# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary-only support selector, with explicit audited mesh provenance.

Never changes a primary study. The selector is gates12.checkset. 'program'
identifies that selector; 'acceleration' additionally binds this launcher,
the entire audit receipt and both specialized operator implementations.
"""
import argparse
from pathlib import Path
import time

import gates12 as g
import lock10 as l
import replay_support as replay
import scalar_claim as scalar

REPLAY="5d7304e53f9aed07926cc956eb57f4b17e4ad7b0926ae0928adcd91152a85e86"
SCALAR="d413ac2d15789fa1c845c4241ece2b1b88bf6136b89a417567cfdf5c282da446"


def select(plan,target,donors):
    if not target.name.startswith(("edit-","independent-")):
        raise ValueError("secondary studies only")
    if l.sha(replay.__file__)!=REPLAY or l.sha(scalar.__file__)!=SCALAR:
        raise ValueError("changed specialization")
    board,={r["board"] for r in l.read(target/"audit.json")}
    path=target/"support"/(board+".json")
    receipt=target/"acceleration.json"
    if path.exists():
        data=g.readpacket(path)
        audit=g.readpacket(receipt)
        if data["acceleration"]["receipt"]!=l.sha(receipt) or any(
                data[k]!=v for k,v in audit["decisions"].items()):
            raise ValueError("support receipt mismatch")
        return
    start=time.perf_counter()
    cpu=time.process_time()
    runner=replay.Replay(plan,board,scalar=True)
    for d in sorted(set(donors)):
        support=d/"support"/path.name
        if not (d/"complete").exists() or not support.is_file():
            continue
        if "acceleration" in g.readpacket(support):
            continue  # no chains of accelerated provenance
        runner.add(d,l.sha(support))
    audit=runner.run(target)
    audit.update(total_s=time.perf_counter()-start,total_cpu_s=time.process_time()-cpu)
    g.save(receipt,audit)
    data=dict(audit["decisions"],**audit["costs"])
    data["acceleration"]=dict(schema="r14.secondary.mesh/1",primary=False,
        receipt=l.sha(receipt),launcher=l.sha(__file__),replay=REPLAY,scalar=SCALAR,
        mesh_calls=audit["mesh_calls"],replays=audit["replays"])
    g.save(path,data)
    print(board,audit["replays"],"reused",audit["mesh_calls"],"new",round(audit["total_s"],1),"s")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    p.add_argument("target",type=Path)
    p.add_argument("donors",nargs="*",type=Path)
    a=p.parse_args()
    select(a.plan,a.target,a.donors)
