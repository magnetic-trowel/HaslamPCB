# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Isolated, repeatable electrical-only benchmark. Run each stage in its own process."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from sys import argv
from board15 import file_hash
from campaign18g import PARTS,ports,register,read,save,timed,require
from project18h import extract_ports


def solve(job):
    path,b,stage = job
    require(file_hash(path)==b['layout']['sha'],'geometry changed')
    drives = ports(PARTS[b['template']['part']])
    if stage==3:
        from cell18b import field
        f = field(path,True,drives,electrical_only=True)
    else:
        f = extract_ports(path,drives,stage)
    return dict(f,R=f['R'].tolist(),L=f['L'].tolist())


def run(root,workers,stage):
    ledger = read(root/'control'/'ledger.json')
    jobs = [(root/'control'/b['board'],b,stage) for b in ledger.values() if 'board' in b]
    def bench():
        with ProcessPoolExecutor(workers,initializer=register) as pool:
            return {p.stem:x for (p,_,_),x in zip(jobs,pool.map(solve,jobs))}
    samples,clock = timed(bench)
    save(root/f'stage{stage}.json',dict(stage=stage,workers=workers,clock=clock,samples=samples))
    print(stage,len(samples),clock,flush=True)


if __name__=='__main__':
    run(Path(argv[1]),int(argv[2]),int(argv[3]))
