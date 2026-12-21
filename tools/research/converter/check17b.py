# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Replay distinct copper as each independent campaign finishes."""
from time import sleep
import sys
from pathlib import Path
from audit17 import read,save,select,worker,timed,ProcessPoolExecutor
from report17 import analyze
from collections import Counter


def run(root,n):
    (root/'checks').mkdir(exist_ok=True)
    names = []
    clocks = []
    plan = []
    for name in read(root/'manifest.json'):
        while not (root/name/'timing.json').exists():
            sleep(12)
        names.append(name)
        tasks = select(root,names)
        if tasks[:len(plan)]!=plan:
            raise ValueError('changed campaigns')
        todo = tasks[len(plan):]
        plan = tasks
        print(name,len(todo),flush=True)
        def measure():
            with ProcessPoolExecutor(n) as pool:
                return Counter(pool.map(worker,[(root,j) for j in todo]))
        status,clock = timed(measure)
        clocks.append(dict(name=name,counts=status,**clock))
        save(root/'audit-clock.json',dict(batches=clocks,wall_s=sum(x['wall_s'] for x in clocks),
                peak_RSS_MiB=max(x['peak_RSS_MiB'] for x in clocks)))
        print(status,clock,flush=True)
    save(root/'check-plan.json',plan)
    analyze(root)


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
