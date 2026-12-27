# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen, refill, bind and solve M7 geometry candidates."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter
import numpy as np
from geometry7 import Layout,POP,PORT_KEY,Design,digest,inspect,render
from rules6 import Limits,corner,aggregate
from sweep6 import LINES


def prepare(path,d):
    path = Path(path)
    path.write_text(render(d),encoding='utf-8')
    inspect(path)
    cli = os.environ.get('HASLAM_KICAD_CLI','kicad-cli')
    out = path.with_suffix('.json')
    # KiCad rewrites the file, so only hash and solve the saved version.
    subprocess.run([cli,'pcb','drc','--refill-zones','--save-board','--format','json',
                    '-o',str(out),str(path)],check=True,capture_output=True,timeout=60)
    report = json.loads(out.read_text(encoding='utf-8-sig'))
    errors = [v for v in report['violations'] if v['severity']=='error']
    if errors or report['unconnected_items']:
        raise ValueError(('KiCad DRC',errors,report['unconnected_items']))
    return dict(design=asdict(d.snap()),digest=digest(path),vias=inspect(path),
                warnings=[v['type'] for v in report['violations']],ports=PORT_KEY)


def solve(path,evidence,mode='composed',full=False,lines=LINES,span=.9,*,cache=None):
    start = perf_counter()
    ports = tuple(tuple(tuple(pair) for pair in group) for group in evidence['ports'])
    job = Layout(path,span,mode,ports,evidence['digest'],cache=cache)
    if evidence['vias']!=job.vias:
        raise ValueError("via count mismatch")
    args = job.assembly[0]
    modes = len(args[0])-len(args[2])
    setup = perf_counter()-start
    rows,estimates = [],[]
    for v in lines:
        screen = job.point(v,'screen')
        row = job.point(v,'full',screen['state']) if full else screen
        if full and row['modes']!=modes or not full and row['modes']>=modes:
            raise ArithmeticError("tier mismatch")
        row.pop('state')
        if full:
            screen.pop('state')
            estimates.append(screen)
        rows.append(row)
    if digest(path)!=job.digest:
        raise ValueError("stale field evidence")
    result = dict(mode=mode,full=full,span=span,setup=setup,seconds=perf_counter()-start,
                  digest=job.digest,rows=rows)
    if full:
        result['estimates'] = estimates
    if mode!='isolated' and tuple(lines)==LINES:
        summary = aggregate([corner(r,POP,Limits()) for r in rows],POP)
        # Fixed BOM plus one synthetic process unit per drilled via.
        summary['objectives'][-1] += job.vias
        result.update(summary)
    return result
