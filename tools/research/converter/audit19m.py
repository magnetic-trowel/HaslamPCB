# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent refilled sheet verification. Share identical picks between budgets."""
from bench19m import R,HOSTS,eligible,BUDGETS
from audit19k import validate
from results19l import clear
from results19k import read
from multiprocessing import Pool
from pathlib import Path
import sys,json,time


def audit(job):
    seed,arm,pick=job
    folder=R/str(seed)/arm/str(pick)
    val=validate((seed,arm+'/'+str(pick),.6))
    if (folder/'verified.json').exists() and not (folder/'opening.json').exists():
        (folder/'opening.json').write_text(json.dumps(clear(folder/'check/sun.kicad_pcb')))
    return val


def selected(seeds,arm):
    for i in seeds:
        selected=read(R/str(i)/arm/'history.json')['selected']
        for n in sorted(set(selected[str(c)] for c in BUDGETS)-{0}):
            yield i,arm,n


if __name__=='__main__':
    arm=sys.argv[1]
    remaining={i for i in HOSTS if eligible(i)}
    with Pool(int(sys.argv[2])) as pool:
        while remaining:
            ready={i for i in remaining if (R/str(i)/arm/'history.json').exists()}
            for row in pool.imap_unordered(audit,selected(sorted(ready),arm)):
                print(row,flush=True)
            remaining-=ready
            if not ready:
                time.sleep(5)
