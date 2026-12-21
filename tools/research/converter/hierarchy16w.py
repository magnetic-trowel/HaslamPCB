# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Loaded refinement of a reusable library. Preserve parents and all objective axes."""
from time import perf_counter
from subprocess import SubprocessError
import shapely as sh
from attach16r import group,read,save,prune
from copper16w import build
from loss16w import attribute,write

ERRORS = (ValueError,ArithmeticError,MemoryError,SubprocessError,sh.errors.GEOSException)


def next_mode(seen,valid,zones):
    """Explore a wide return and compact alternatives, then mutate the loaded front."""
    seeds = ['wide+bridge+select','wide+bridge+pour+compact+knee','wide+bridge+pair+plane+pour','pour','wide+bridge+select+plane+turn',
             'wide+shove','wide+bridge+select+field','wide+bridge+pour']
    allowed = ['wide','bridge','select','knee','hottest','pair','shove','turn','field']
    if zones:
        allowed.extend(['plane','compact','pour','quiet'])
    def legal(s):
        return (s and s not in seen and set(s.split('+'))<=set(allowed)
                and len({'pair','select','knee','hottest'}.intersection(s.split('+')))<=1
                and not {'compact','plane'}<=set(s.split('+')) and not {'pour','quiet'}<=set(s.split('+')))
    for mode in seeds:
        if legal(mode):
            return mode
    if valid:
        front = sorted(prune(valid))
        axis = len(seen)%len(next(iter(valid.values())))
        front.sort(key=lambda k:valid[k][axis])
        for mode in front:
            parent = mode.split('+')
            for a in allowed:
                child = [k for k in parent if k!=a] if a in parent else parent+[a]
                if legal('+'.join(child)) and all(set(child)!=set(k.split('+')) for k in seen):
                    return '+'.join(child)
    return next((a for a in allowed if legal(a)),None)


def evolve(d,sites,hosts,banks,budget,cache,*,axes=(),seconds=None,tariffs=None,checkpoint=None):
    log = []
    routing = read(d/'input.json')['routing']
    for i,(h,bank) in enumerate(zip(hosts,banks,strict=True)):
        if not bank:
            continue
        start = perf_counter()
        site = sites[h['site']]
        for parent in sorted(bank,key=lambda k:(bank[k]['fast']['v'][0],k)):
            try:
                evidence = attribute(d,parent,site,h)
                write(d/f'host-{i}-copper',evidence)
                break
            except ERRORS as exc:
                log.append(dict(host=i,parent=parent,error=type(exc).__name__,stage='parent'))
        else:
            continue
        seen,valid = set(),{}
        if axes:
            from flow16x import Population,objectives,resources
            population = Population(parent,evidence,routing['pours']!='off',axes)
        for _ in range(budget):
            if seconds and perf_counter()-start>=seconds:
                break
            if axes:
                proposal = population.propose()
                if not proposal:
                    break
                parent,mode = proposal
                evidence = population.traces[parent]
            else:
                mode = next_mode(seen,valid,routing['pours']!='off')
            if not mode:
                break
            seen.add(mode)
            t = perf_counter()
            item = dict(host=i,parent=parent,mode=mode,status='unresolved')
            log.append(item)
            if checkpoint:
                checkpoint(log)
            try:
                item.update(build(d,parent,evidence,mode,h))
                key = item['key']
                trace = {} if axes else None
                rows = group(d,[key],sites,[h],cache=cache,trace=trace)['rows']
                if not rows or rows[0]['fast']['flags']:
                    item['status'] = 'no fit' if not rows else 'flagged'
                    continue
                x = rows[0]
                x['host'] = i
                if axes:
                    x['resources'] = resources(d,key,tariffs)
                    population.scores[key] = objectives(x['fast'],x['resources'],axes)
                    population.traces[key] = trace
                valid[mode] = x['fast']['v']
                bank[key] = x
                item['status'] = 'screened'
            except ERRORS as exc:
                item['error'] = type(exc).__name__
            finally:
                item['seconds'] = perf_counter()-t
                item['elapsed'] = perf_counter()-start
                if seconds and item['elapsed']>seconds:
                    if item['status']=='screened':
                        bank.pop(item['key'],None)
                    item['status'] = 'late'
    save(d/'power-trials.json',dict(trials=log,sheet_hits=cache.get('hits',0)))
