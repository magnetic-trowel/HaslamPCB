# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched cold timings. Dense control does not use the fast cycle decomposition."""
from pathlib import Path
import sys
from time import perf_counter
from stress11 import jobs,read,write,decode,Stage
from adaptfab11 import Coupled,geometry,run_points


def timing(out,boards):
    plan = read(out/'plan.json')
    results = []
    for n,(name,index) in enumerate([('p00-0',1),('p07-1',0),('i00-000-0',0),('i00-003-1',1)]):
        j = boards[name]
        s = plan['stages'][index]
        process,cards = decode(s)
        archive = read(out/f'{name}.{index}.sweep')
        if archive['sha']!=j[1] or archive['stage']!=s:
            raise ValueError('stale sweep')
        row = dict(board=name,index=index)
        for ref in (bool(n%2),not bool(n%2)):
            start = perf_counter()
            if ref:
                domain,assembly = geometry(j,process)
                solver = Coupled(domain,domain.thermal(True,.6),j[-1],assembly,True)
                rows = run_points(solver,cards)[0]['points']
                row['direct'] = perf_counter()-start
                saved = archive['reference']
                del solver,assembly,domain
            else:
                solver = Stage(j,process,cards[:4])
                rows = [r for c in cards for r in solver.solve(c)]
                row['fast'] = perf_counter()-start
                saved = [r for v in archive['fast'] for r in v['points']]
                del solver
            row['reference_delta' if ref else 'screen_delta'] = {
                k:max(abs(a[k]-b[k]) for a,b in zip(rows,saved,strict=True))
                for k in ('loss_W','ripple_V','max_C','headroom_A')}
        print(row,flush=True)
        results.append(row)
    write(out/'timing.json',results)


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    timing(out,{j[0].stem:j for j in jobs(discrete,integrated)})
