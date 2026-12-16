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
    result = dict(id=identity,digest=engine.digest,points={})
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


def sweep(path,routes=ROUTES):
    start = perf_counter()
    with Path(path).open('x',encoding='utf-8') as out:
        for route in routes:
            try:
                check_artwork(route)
                engine = Fixture(route)
            except (ValueError,ArithmeticError,MemoryError,TimeoutError) as exc:
                status = ('unsupported' if isinstance(exc,Unsupported) else
                          'unresolved' if isinstance(exc,(MemoryError,TimeoutError)) else
                          'invalid' if isinstance(exc,ValueError) else 'failed')
                for pop in POPS:
                    row = dict(id=route+'-'+pop,status=status,reason=str(exc),points={})
                    print(json.dumps(row),file=out,flush=True)
                continue
            for pop in POPS:
                row = evaluate(engine,pop)
                print(json.dumps(row,allow_nan=False,separators=(',',':')),file=out,flush=True)
                print(row['id'],row['status'],round(perf_counter()-start,2),flush=True)


if __name__=='__main__':
    import sys
    sweep(sys.argv[1])
