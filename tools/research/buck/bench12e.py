# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Alternate old/new kernel order on held-out geometry seeds, including failures."""
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from time import perf_counter,process_time
import sys

import place10,maze10
from fresh12 import synthesize,build,write


def load_old(folder,name):
    spec = spec_from_file_location('control_'+name,folder/(name+'.py'))
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def study(folder,out,count=200):
    old = load_old(folder,'place10'),load_old(folder,'maze10')
    new = place10,maze10
    from collections import Counter
    results = {name:Counter() for name in ('M12d','M12e')}
    status = Counter()
    for i in range(-2,count):
        stage = 'integrated' if i%2 else 'discrete'
        d = synthesize(stage,i//2%6)
        parts = build(d)
        seed = 871000+i
        width = (.55,.65,.75,.85,1.)[i%5]
        paired = []
        for label,(placer,router) in ([('M12d',old),('M12e',new)][::1 if i%2 else -1]):
            def clock():
                return perf_counter(),process_time()
            start = clock()
            # Same placement objective and outline on both branches.
            pos = placer.place(parts,seed)
            mid = clock()
            try:
                value = router.route(parts,pos,seed,width,reserve=bool((i//2)%2 or i<0))
            except ValueError as exc:
                if not str(exc).startswith('unrouted '):
                    raise
                value = str(exc)
            end = clock()
            paired.append((pos,value))
            if i>=0:
                for j,kind in enumerate(('wall','cpu')):
                    results[label]['placement_'+kind] += mid[j]-start[j]
                    results[label]['routing_'+kind] += end[j]-mid[j]
        if paired[0]!=paired[1]:
            raise ValueError('placement, route or failure changed at '+str(seed))
        if i>=0:
            status[stage+('_failed' if isinstance(value,str) else '_routed')] += 1
    write(out,dict(matched=count,status=status,timings=results))


if __name__=='__main__':
    study(*map(Path,sys.argv[1:3]),*map(int,sys.argv[3:]))
