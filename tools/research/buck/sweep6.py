# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Enumerate the fixed M6 coupon. Stream one diagnostic per candidate."""
import json
from itertools import product
from time import perf_counter
from pathlib import Path
from coupon6 import Fixture,ROUTES
from field2 import Unsupported
from rules6 import check_artwork

LINES = (11.,13.,15.)
POPS = sorted(map(''.join,product('0AB',repeat=4)),key=lambda p:tuple(c!='0' for c in p))


def evaluate(engine,pop):
    identity = engine.route+'-'+pop
    result = dict(id=identity,digest=engine.digest,points={},lands='sheet-v1')
    if hasattr(engine,'span'):
        result['span_mm'] = engine.span
    if pop=='0000':
        return dict(result,status='invalid',reason='empty input bank')
    try:
        engine.configure(pop)
        for vin in LINES:
            pair = {}
            result['points'][str(int(vin))] = pair
            initial = None
            for level in ('screen','full'):
                row = engine.point(vin,level,initial)
                initial = row.pop('state')
                pair[level] = row
    except Unsupported as e:
        return dict(result,status='unsupported',reason=str(e))
    except (MemoryError,TimeoutError) as e:
        return dict(result,status='unresolved',reason=type(e).__name__+' '+str(e))
    except (ArithmeticError,ValueError) as e:
        return dict(result,status='failed',reason=str(e))
    return dict(result,status='solved')


def stream(task):
    route,pops,span = task
    try:
        check_artwork(route)
        engine = Fixture(route,span=span)
    except (ValueError,ArithmeticError,MemoryError,TimeoutError) as exc:
        status = ('unsupported' if isinstance(exc,Unsupported) else
                  'unresolved' if isinstance(exc,(MemoryError,TimeoutError)) else
                  'invalid' if isinstance(exc,ValueError) else 'failed')
        for pop in pops:
            yield dict(id=route+'-'+pop,status=status,reason=str(exc),points={})
        return
    for pop in pops:
        yield evaluate(engine,pop)


def batch(task):
    return list(stream(task))


def sweep(path,routes=ROUTES,workers=1,span=2.5):
    from concurrent.futures import ProcessPoolExecutor
    from contextlib import nullcontext
    from itertools import groupby
    if workers<1:
        raise ValueError("positive worker count required")
    start = perf_counter()
    tasks = [(route,POPS,span) for route in routes]
    if workers>1:
        # Keep occupancy groups together, splitting only large groups.
        tasks = []
        for route in routes:
            for _,group in groupby(POPS,key=lambda p:tuple(c!='0' for c in p)):
                pops = list(group)
                tasks.extend((route,pops[i:i+4],span) for i in range(0,len(pops),4))
    with Path(path).open('x',encoding='utf-8') as out, (
            ProcessPoolExecutor(workers) if workers>1 else nullcontext()) as pool:
        for rows in (pool.map(batch,tasks) if pool else map(stream,tasks)):
            for row in rows:
                print(json.dumps(row,allow_nan=False,separators=(',',':')),file=out,flush=True)
                print(row['id'],row['status'],round(perf_counter()-start,2),flush=True)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('path')
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--span',type=float,default=2.5)
    args = parser.parse_args()
    sweep(args.path,workers=args.workers,span=args.span)
