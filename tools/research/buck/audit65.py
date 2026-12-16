# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M6.5a paired edit timings and independent mesh sensitivity experiment."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import numpy as np
from coupon6 import Fixture,PCB
from optimize6 import read,frontier,evaluate,Limits
from sweep6 import evaluate as simulate,LINES

# Freeze sparse, mixed and dense banks before refinement.
SAMPLE = ('thin-000A','wide-000A','wide-B00B','wide-B0AA','wide-BAAA','wide-AAAA')


def refinement(records,span=.8):
    coarse,fine,screen = {},{},{}
    jobs = {}
    for key in SAMPLE:
        route,pop = key.split('-')
        if route not in jobs:
            jobs[route] = Fixture(route,span=span)
        job = jobs[route]
        raw = simulate(job,pop)
        if raw['status']!='solved':
            raise ArithmeticError(raw.get('reason'))
        coarse[key] = evaluate(records[key],'full',Limits())
        fine[key] = evaluate(raw,'full',Limits())
        screen[key] = evaluate(raw,'screen',Limits())
        err = max(max(abs(np.array(x['screen']['metrics'])/x['full']['metrics']-1))
                  for x in raw['points'].values())
        print(key,'faces',len(job.assembly[1][0].xyz),'max relative',err,
              'full',fine[key]['objectives'],'change',
              np.subtract(fine[key]['objectives'],coarse[key]['objectives']),flush=True)
        if err>=.01:
            raise ArithmeticError("refined screen error")
    for rows in (coarse,fine,screen):
        print('front',frontier(rows),flush=True)
    for rows in (coarse,screen):
        if (frontier(rows)!=frontier(fine) or
                any(rows[k]['status']!=fine[k]['status'] for k in fine)):
            raise ArithmeticError("mesh or tier changed sampled ranking")


def mesh_screen(records,span=.8):
    """Explore the whole refined grid, then check disputed cases directly."""
    from sweep6 import POPS
    from rules6 import aggregate,corner
    coarse,fine = {},{}
    limits = Limits()
    for name in ('thin','wide'):
        job = Fixture(name,span=span)
        for pop in POPS:
            if pop=='0000':
                continue
            key = name+'-'+pop
            coarse[key] = evaluate(records[key],'full',limits)
            job.configure(pop)
            rows = [job.point(v,'screen') for v in LINES]
            fine[key] = aggregate([corner(r,pop,limits) for r in rows],pop)
            print(key,fine[key]['status'],*fine[key]['objectives'],flush=True)
    before,after = set(frontier(coarse)),set(frontier(fine))
    disputed = {k for k in fine if coarse[k]['status']!=fine[k]['status']
                or 'unresolved' in (coarse[k]['status'],fine[k]['status'])}
    print('refined screen',len(after),'lost',sorted(before-after),
          'added',sorted(after-before),'guard checks',sorted(disputed),flush=True)
    from optimize6 import dominates
    witnesses = {k for k in after for lost in before-after
                 if dominates(fine[k]['objectives'],fine[lost]['objectives'])}
    for key in sorted(disputed | (before^after) | witnesses):
        name,pop = key.split('-')
        job = Fixture(name,span=span)
        raw = simulate(job,pop)
        direct = evaluate(raw,'full',limits)
        peak = max((entry['value'],ref,c['vin']) for c in direct['corners']
                   for ref,entry in c['checks'].items() if ref.endswith('_rms_A'))
        print('refined full',key,direct['status'],peak,flush=True)
        if (direct['status']!=fine[key]['status'] or
                any(max(abs(np.array(p['screen']['metrics'])/p['full']['metrics']-1))>=.01
                    for p in raw['points'].values())):
            raise ArithmeticError("refined tier disagreement")
        fine[key] = direct
    from optimize6 import review_set
    print('mixed refined front',frontier(fine))
    print('cross-mesh review',review_set(coarse,fine))


def close_calls(span):
    """Measure the mesh-sensitive dominance witness and guarded currents."""
    from optimize6 import dominates
    job = Fixture('wide',span=span)
    pair = {}
    controls = {}
    for pop in ('ABAA','BABA','0B0B','0BB0','BB00'):
        job.configure(pop)
        if pop in ('ABAA','BABA'):
            raw = simulate(job,pop)
            controls[raw['id']] = raw
            pair[pop] = {}
            for tier in ('screen','full'):
                result = evaluate(raw,tier,Limits())
                pair[pop][tier] = result['objectives']
                print(span,pop,tier,result['status'],*result['objectives'],flush=True)
        else:
            s = job.point(11.,'screen')
            f = job.point(11.,'full',s['state'])
            print(span,pop,'11 V RMS',s['metrics'][8],f['metrics'][8],flush=True)
    for tier in ('screen','full'):
        a,b = pair['ABAA'][tier],pair['BABA'][tier]
        print(span,tier,'BABA dominates ABAA',dominates(b,a),
              'pickup delta uV',(b[2]-a[2])*50000,flush=True)
    # A raw reversal must not leak into a published decision.
    from optimize6 import audited_front
    verified = audited_front(controls,Limits())
    if verified!=['wide-BABA']:
        raise ArithmeticError(("refined direct dominance changed",verified))
    print('audited pair',verified)


def timings(records):
    # Alternate order after JIT warmup. Identical geometry, models and
    # final step. Baseline keeps M6 Anderson mixing without new predictors.
    from joint5 import Joint
    from loop5 import DesignLoop
    from audit_loop5 import route
    warm = Fixture('thin')
    warm.configure('A000')
    warm.point(11.,'screen')
    elapsed = []
    layouts = []
    for i,key in enumerate(SAMPLE):
        name,pop = key.split('-')
        job = Fixture(name)
        job.configure(pop)
        by = {}
        for baseline in ((False,True) if i%2 else (True,False)):
            job.configure(pop)
            rows = [job.point(v,'screen',reuse=not baseline) for v in LINES]
            by[baseline] = [r['seconds'] for r in rows]
            for r in rows:
                full = records[key]['points'][str(int(r['vin']))]['full']
                np.testing.assert_allclose(r['metrics'],full['metrics'],rtol=.01,atol=0)
        print(key,'screen and baseline seconds',by[False],by[True],flush=True)
        times = np.array([by[False],by[True]]).T
        elapsed.extend(times)
        layouts.append(times.sum(axis=0))
    print('median corner, layout',np.median(elapsed,axis=0),np.median(layouts,axis=0))
    with TemporaryDirectory() as tmp:
        p = Path(tmp)/PCB.name
        loop = DesignLoop()
        route(p,(.601,.4))
        loop.update(p)
        edits = []
        for width in (.60101,.60102,.60103,.61,.4):
            from unittest.mock import patch
            from diffusion import reduce
            previous = loop._job.board
            prior = loop._cache.copy()
            prior.pop('thermal_key',None)
            route(p,(width,.4))
            loop.update(p)
            with patch('diffusion.cycle_field',reduce):
                t = perf_counter()
                Joint(p,cache=prior)
                baseline = perf_counter()-t
            t = perf_counter()
            fresh = Joint(p)
            dt = perf_counter()-t
            updated = loop._job
            hit = previous is updated.board
            edits.append((loop.setup,baseline,dt))
            print('width',width,'thermal reuse',hit,'updated, prior, fresh',*edits[-1],flush=True)
            if (updated.board.A!=fresh.board.A).nnz or (updated.transfer!=fresh.transfer).nnz:
                raise ArithmeticError("thermal update mismatch")
            np.testing.assert_allclose(updated.assembly[0][1],fresh.assembly[0][1],
                                       rtol=1e-12,atol=1e-22)
            a,b = updated.base,fresh.base
            hz = np.r_[0.,np.geomspace(5e5,b.model.band,20)]
            np.testing.assert_allclose(a.model.impedance(hz),b.model.impedance(hz),
                                       rtol=1e-8,atol=1e-12)
            current = np.exp(1j*np.arange(len(b.model.R)))
            for f in hz[::5]:
                np.testing.assert_allclose(a.ac(f,current),b.ac(f,current),
                                           rtol=1e-7,atol=1e-13)
        print('median edit seconds',np.median(edits,axis=0))


if __name__=='__main__':
    import sys
    records = read(sys.argv[1])
    if '--timings' in sys.argv:
        timings(records)
    elif '--mesh-screen' in sys.argv:
        mesh_screen(records)
    elif '--close' in sys.argv:
        for span in (.8,.65):
            close_calls(span)
    else:
        refinement(records)
