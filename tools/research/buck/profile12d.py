# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched direct timing and hotspot profiling on one board from each family."""
import cProfile
import pstats
from pathlib import Path
import sys
from time import perf_counter
from catalog9b import Choice
from fresh12 import write,solve
from kernel12d import warmup,magnetic
from run12 import read
from solve12d import stage,complete
from hierarchy12d import Hierarchy
from fab11 import Fabricated
from fresh12 import scenarios
import numpy as np


def measure(source,out,profile=False):
    warmup()
    results = {}
    for i,name in enumerate(('d007','i001','d100')):
        row = read(source/(name+'.json'))
        job = (source/(name+'.kicad_pcb'),row['sha'],row['stack'],Choice(**row['choice']))
        rec = {}
        for direct in (bool(i%2),not bool(i%2)):
            key = 'QR' if direct else 'optimized'
            pr = cProfile.Profile()
            if profile:
                pr.enable()
            start = perf_counter()
            if direct:
                truth = solve(job,True)
            else:
                stressed = stage(job,1)
                result = complete(job,stressed)
            rec[key] = perf_counter()-start
            if profile:
                pr.disable()
                pstats.Stats(pr).strip_dirs().sort_stats('cumtime').print_stats(18)
        rec['error'] = {k:max(abs(v['metrics'][k]-truth['results'][q]['metrics'][k])
                              for q,v in result['results'].items()) for k in ('loss_W','ripple_V','max_C')}
        mesh = Fabricated(job[0],job[-1],scenarios()[1][0]).mesh
        start = perf_counter()
        dense = magnetic(mesh)
        rec['dense_s'] = perf_counter()-start
        start = perf_counter()
        h = Hierarchy(mesh)
        rec['hierarchical_s'] = perf_counter()-start
        test = np.random.default_rng(1).normal(size=(len(dense),4))
        rec.update(payload_fraction=h.nbytes/dense.nbytes,compressed_blocks=h.compressed,
                   relative_product_error=float(np.linalg.norm(dense @ test-h @ test)/np.linalg.norm(dense @ test)))
        reduced = stage(job,1,kernel=Hierarchy)
        rec['hierarchy_error'] = {a:max(abs(v[a]-w[a]) for (_,v),(_,w) in
                                  zip(stressed['rows'],reduced['rows'],strict=True))
                                  for a in ('loss_W','ripple_V','max_C')}
        results[name] = rec
        print(name,rec,flush=True)
        write(out,results)


if __name__=='__main__':
    measure(Path(sys.argv[1]),Path(sys.argv[2]),'--profile' in sys.argv)
