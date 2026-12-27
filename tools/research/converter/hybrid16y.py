# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Select complementary feasible starts and schedule competing layout edits."""
from collections import defaultdict
from time import perf_counter
import numpy as np
from attach16r import read,save,group,Fitter,envelope,prune,require
from copper16w import build
from hierarchy16w import ERRORS
from flow16x import resources,EXTRA,objectives

# Local fronts steer parent choice. The complete host archive is never
# truncated by these projections.
POOLS = dict(power=(0,2),noise=(4,6,7,8,9),regulation=(1,3,5),
             material=(0,10,11),balanced=(0,1,2,4,6))
MODES = dict(power=['wide+bridge+select','wide+bridge+pour+compact+knee','wide+bridge+pair+plane+pour',
                    'wide+bridge+select+plane+turn','bridge+knee','flow+shove'],
             noise=['flow+shield+quiet+compact','pour','wide+bridge+shield+quiet+compact+knee',
                    'lean+shield','flow+field+turn','cluster+flow+shield+quiet+compact'],
             regulation=['wide+pair','flow+bridge+knee','wide+bridge+select+field','flow+knee','wide+shove'],
             material=['flow+bridge','lean+shield','flow+shield+quiet','lean+shove','bridge','wide'],
             balanced=['wide+bridge+pour','bridge+knee+wide+shield','flow+cluster','wide+shove','flow+field'])
ZONES = {'plane','quiet','compact','pour'}


def compatible(d,archive,sites,hosts,count,diverse=False):
    """Exact occupied-envelope tests precede field assembly. Match per host."""
    loss = 'cycle_loss_W' if 'cycle_loss_W' in archive.get('axes',()) else 'loss_W'
    candidates = sorted(archive['ranked'],key=lambda k:archive['records'][k]['metrics'][loss])
    masks,layouts = {},{}
    groups = defaultdict(list)
    for k in candidates:
        groups[archive['records'][k]['layout']].append(k)
    fits = [set() for _ in hosts]
    for g,keys in groups.items():
        r = read(d/(g+'.route'))
        env = envelope(d/(g+'.kicad_pcb'),r,read(d/(keys[0]+'.json'))['model'])
        fit = Fitter(env)
        layouts[g] = r
        masks[g] = env['occupied']
        for i,h in enumerate(hosts):
            if fit.fit(sites[h['site']],h):
                fits[i].add(g)
    selected = {}
    for i,available in enumerate(fits):
        chosen = []
        while available and len(chosen)<count:
            if not chosen:
                key = next(k for k in candidates if archive['records'][k]['layout'] in available)
            else:
                # Rank equally by objective and occupied-shape novelty.
                def novelty(g):
                    return min(1-masks[g].intersection(masks[old]).area/
                               masks[g].union(masks[old]).area for old in chosen)
                axis = ['noise_V','max_C',loss][(len(chosen)-1)%3]
                def best(g):
                    return min(groups[g],key=lambda k:archive['records'][k]['metrics'][axis])
                rank = sorted(available,key=lambda g:(archive['records'][best(g)]['metrics'][axis],g))
                diversity = sorted(available,key=lambda g:(-novelty(g),g))
                if diverse and len(chosen)>=2:
                    from shared16aa import distance
                    diversity = sorted(available,key=lambda g:(-min(distance(layouts[g],layouts[a]) for a in chosen),g))
                    rank = diversity
                key = best(min(rank,key=lambda g:rank.index(g)+diversity.index(g)))
            name = archive['records'][key]['layout']
            available.remove(name)
            chosen.append(name)
            selected.setdefault(key,[]).append(i)
    return selected


class League:
    def __init__(self,scores,zones):
        self.scores = dict(scores)
        self.roots = sorted(scores,key=lambda k:(scores[k][0],k))
        self.scale = np.maximum(np.abs(scores[self.roots[0]]),1e-15)
        self.zones = zones
        self.tried = set()
        self.successes = defaultdict(int)
        self.history = defaultdict(list)
        self.pulls = defaultdict(int)
        self.pending = [('power',0),('noise',0),('power',1),('balanced',1)]
        self.blocked = set()
        self.pools = POOLS
        # Weighted archives retain the rated and pessimistic losses between
        # the original host vector and the five fabrication/pickup metrics.
        if len(self.scale)==14:
            self.pools = dict(POOLS,power=(0,2,7,8),noise=(4,6,9,10,11),material=(0,12,13))
        self.best = self.coverage()

    def coverage(self):
        # Single axes and equal-regret combinations share fixed reference
        # scales. A new entrant earns only previously unattained improvement.
        v = np.array(list(self.scores.values()))
        z = (v-self.scores[self.roots[0]])/self.scale
        return np.r_[z.min(0),[z[:,cols].max(1).min() for cols in self.pools.values()]]

    def parents(self,pool):
        cols = list(self.pools[pool])
        vectors = {k:np.asarray(v)[cols].tolist() for k,v in self.scores.items()}
        front = sorted(prune(vectors))
        axis = self.pulls[pool]%len(cols)
        front.sort(key=lambda k:vectors[k][axis])
        return list(dict.fromkeys(front+self.roots))

    def propose(self,remaining):
        times = [s for values in self.history.values() for s,_ in values]
        typical = np.median(times) if times else 0.
        options = []
        for pool,modes in MODES.items():
            parents = self.parents(pool)
            for j,mode in enumerate(modes):
                if not self.zones and ZONES.intersection(mode.split('+')):
                    continue
                history = self.history[mode]
                duration = np.median([t for t,_ in history]) if history else typical
                if duration>remaining and times:
                    continue
                sources = self.roots+parents if (pool,j) in self.pending and pool!='balanced' else parents
                if 'bridge' in mode:
                    sources = sorted(sources,key=lambda k:k in self.blocked)
                key = next((k for k in sources if (k,mode) not in self.tried),None)
                if key is None:
                    continue
                n = len(history)
                gain = sum(g for _,g in history)
                bonus = np.sqrt(np.log(2+len(times))/(1+n))
                probability = (1+self.successes[mode])/(2+n)
                score = (gain/(1+n)+bonus*probability)/max(.001,duration,typical*.5)/(1+self.pulls[pool])**.5
                options.append((pool,j,key,mode,score))
        while self.pending:
            pair = self.pending.pop(0)
            if any(x[:2]==pair for x in options):
                picked = next(x for x in options if x[:2]==pair)
                break
        else:
            if not options:
                return None
            picked = max(options,key=lambda x:x[-1])
        pool,_,parent,mode,_ = picked
        self.tried.add((parent,mode))
        self.pulls[pool] += 1
        return pool,parent,mode

    def observe(self,mode,duration,key=None,vector=None):
        gain = 0.
        if key is not None:
            self.successes[mode] += 1
            self.scores[key] = vector
            now = self.coverage()
            gain = float(np.maximum(0,self.best-now).sum())
            self.best = now
        self.history[mode].append((duration,gain))
        return gain


def evolve(d,sites,hosts,banks,budget,cache,*,seconds=None,tariffs=None,checkpoint=None,adaptive=False,shared=False):
    log = []
    adaptive = adaptive or shared
    stops = []
    carry = 0.
    zones = read(d/'input.json')['routing']['pours']!='off'
    for i,(bank,h) in enumerate(zip(banks,hosts,strict=True)):
        start = perf_counter()
        traces = {}
        seen = set()
        ledger = None
        if shared:
            from shared16aa import Ledger,Shared
            ledger = Ledger()
        scores = {}
        for k,x in bank.items():
            trace = x.pop('_trace',None)
            if not trace:
                continue
            traces[k] = trace
            r = read(d/(read(d/(k+'.json'))['layout']+'.route'))
            seen.add(r['copper'])
            cost = resources(d,k,tariffs,ledger)
            if shared:
                if cost is None:
                    x['resources'] = resources(d,k,tariffs)
                    continue
                ledger.accept()
            x['resources'] = cost
            scores[k] = objectives(x['fast'],x['resources'])
        if not scores:
            continue
        if shared:
            league = Shared(scores,zones)
        elif adaptive:
            from search16z import Adaptive
            league = Adaptive(scores,zones)
        else:
            league = League(scores,zones)
        allowance = seconds+carry if seconds is not None else None
        for _ in range(budget):
            remaining = float('inf') if allowance is None else allowance-(perf_counter()-start)
            if remaining<=0:
                break
            move = league.propose(remaining)
            if not move:
                break
            pool,parent,mode = move
            t = perf_counter()
            item = dict(host=i,parent=parent,mode=mode,pool=pool,status='unresolved')
            log.append(item)
            if checkpoint:
                checkpoint(log)
            accepted = vector = None
            try:
                item.update(build(d,parent,traces[parent],mode,h,reduce=adaptive))
                k = item['key']
                r = read(d/(read(d/(k+'.json'))['layout']+'.route'))
                cost = resources(d,k,tariffs,ledger) if shared else None
                if (cost is None if shared else r['copper'] in seen):
                    item['status'] = 'duplicate'
                    continue
                seen.add(r['copper'])
                item['build_s'] = perf_counter()-t
                trace = {}
                info = group(d,[k],sites,[h],cache=cache,trace=trace)
                item['field_s'] = info['extraction_s']
                if not info['rows']:
                    item['status'] = 'no fit'
                    continue
                x, = info['rows']
                if x['fast']['flags']:
                    item['status'] = 'flagged'
                    continue
                if shared:
                    ledger.accept()
                x.update(host=i,resources=cost or resources(d,k,tariffs))
                vector = objectives(x['fast'],x['resources'])
                accepted = k
                bank[k] = x
                traces[k] = trace
                item['status'] = 'screened'
            except ERRORS as exc:
                item['error'] = type(exc).__name__
                if adaptive and isinstance(exc,ValueError) and str(exc) in ('connectivity or DRC failure','unchanged','no explicit alternate path'):
                    item['reason'] = str(exc)
            finally:
                item.update(seconds=perf_counter()-t,elapsed=perf_counter()-start)
                if item['status']=='no fit' and 'bridge' in mode:
                    league.blocked.add(parent)
                    if ('regulation',0) not in league.pending:
                        league.pending.insert(0,('regulation',0))
                if allowance is not None and item['elapsed']>allowance:
                    if accepted:
                        del bank[accepted]
                    accepted = None
                    item['status'] = 'late'
                item['reward'] = league.observe(mode,item['seconds'],accepted,vector)
        if adaptive:
            carry = max(0.,allowance-(perf_counter()-start)) if allowance else 0.
            stops.append(dict(host=i,reason=league.reason,carry_s=carry))
    save(d/'power-trials.json',dict(trials=log,stops=stops,sheet_hits=cache.get('hits',0)))


def _host_worker(d,sites,h,bank,budget,cache,tariffs,journal,deadline,adaptive=False,shared=False):
    """Isolate native mesh code. A pending trial never enters the committed bank."""
    import os
    original = set(bank)
    def publish(log,complete=False):
        extra = {k:x for k,x in bank.items() if k not in original}
        tmp = journal.with_suffix('.tmp')
        save(tmp,dict(added=extra,log=log,complete=complete,hits=cache.get('hits',0)))
        os.replace(tmp,journal)
    remaining = deadline-perf_counter()
    if remaining<=0:
        publish([],True)
        return
    evolve(d,sites,[h],[bank],budget,cache,seconds=remaining,tariffs=tariffs,checkpoint=publish,adaptive=adaptive,shared=shared)
    publish(read(d/'power-trials.json')['trials'],True)


def merge(i,bank,record):
    for x in bank.values():
        x.pop('_trace',None)
    for k,x in record['added'].items():
        bank[k] = dict(x,host=i)
    log = [dict(r,host=i) for r in record['log']]
    if not record['complete'] and log:
        log[-1]['status'] = 'late'
    return log


def bounded(d,sites,hosts,banks,budget,cache,seconds,tariffs=None,adaptive=False,shared=False):
    """Return completed progress even if a C extension ignores the deadline."""
    from multiprocessing import get_context
    from tempfile import TemporaryDirectory
    from pathlib import Path
    logs = []
    carry = 0.
    base = hits = cache.get('hits',0)
    for i,(h,bank) in enumerate(zip(hosts,banks,strict=True)):
        if not bank:
            continue
        with TemporaryDirectory(dir=d) as folder:
            journal = Path(folder)/'progress.json'
            deadline = perf_counter()+seconds+carry
            worker = get_context('spawn').Process(target=_host_worker,
                args=(d,sites,h,bank,budget,cache,tariffs,journal,deadline,adaptive,shared))
            worker.start()
            worker.join(max(0.,deadline-perf_counter())+.5)
            if worker.is_alive():
                worker.terminate()
                worker.join()
            elif worker.exitcode:
                raise RuntimeError('hybrid worker exited unexpectedly')
            record = read(journal) if journal.exists() else dict(added={},log=[],complete=False,hits=base)
            if adaptive or shared:
                carry = max(0.,deadline-perf_counter())
            hits += record['hits']-base
            logs.extend(merge(i,bank,record))
            if not record['complete'] and not record['log']:
                logs.append(dict(host=i,status='late',stage='startup'))
    save(d/'power-trials.json',dict(trials=logs,sheet_hits=hits))
