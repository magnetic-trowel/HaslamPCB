# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Physical host attachment, reusable geometry and a compact default recommendation."""
from pathlib import Path
from time import perf_counter
from collections import defaultdict
import sys
import numpy as np
import shapely as sh
from shapely.affinity import affine_transform
from joint16 import read,save,require,vector,signature,file_hash,export
from module16q import validate
from host16p import envelope
from clearance16r import Fitter,targets
from boundary16q import fit as original
from feedback16r import evaluate,Contact
from field16l import adaptive_pair
from interference16j import pickup
from recover16e import checked
from surface16k import compress
from remap16q import FIELDS,control_fit
from pareto10 import prune


def prepare(request):
    """Only physical constraints come from the caller. Return the assumed defaults."""
    defaults = dict(sensitive_mm=None,tolerance_mm=0.,clearance_mm=0.,feed=4,sink=4,slot=3,foil_um=35.,cooling=40.)
    sites = []
    hosts = []
    for i,part in enumerate(request['hosts']):
        require(set(part)<=set(defaults)|{'anchors','free_mm','sensitive_mm'},'unknown host parameter')
        require({'anchors','free_mm'}<=part.keys(),'missing terminals or geometry')
        h = dict(defaults,**part)
        require(all(type(h[k]) is int and 0<=h[k]<8 for k in ('feed','sink','slot'))
                and min(h['foil_um'],h['cooling'])>0 and min(h['tolerance_mm'],h['clearance_mm'])>=0,
                'invalid sheet data')
        if h['sensitive_mm'] is not None:
            line = sh.LineString(h['sensitive_mm'])
            require(line.is_valid and len(line.coords)==2 and sh.box(0,0,79.999,69.999).covers(line),
                    'expected sensitive segment on 80 by 70 mm host')
        anchors = h.pop('anchors')
        h['site'] = i
        hosts.append(h)
        sites.append(dict(anchors=anchors,free_mm=h['free_mm'],cases=[h]))
    validate(sites)
    return sites,hosts


def verify_pose(env,site,h,pose):
    theta = np.deg2rad(pose['angle_deg'])
    a,b = np.cos(theta),np.sin(theta)
    transform = [a,-b,b,a,*pose['offset_mm']]
    free = sh.Polygon(h['free_mm'])
    victim = sh.LineString(h['sensitive_mm']) if h['sensitive_mm'] else free.boundary
    occupied = affine_transform(env['occupied'],transform)
    require(free.covers(occupied) and not occupied.intersects(victim)
            and min(occupied.distance(free.boundary),occupied.distance(victim))+1e-8>=h['clearance_mm'],
            'host collision on independent replay')
    for pin,xy in zip(sorted(env['ports']),targets(site)):
        point = affine_transform(env['ports'][pin],transform)
        require(point.distance(sh.Point(xy))<=h['tolerance_mm']+1e-8,'host polarity or position')


def fields(metrics):
    return ('cycle_loss_W',*FIELDS[1:],'cycle_high_W','loss_W') if 'cycle_loss_W' in metrics else FIELDS


def run_cases(m,field,contact,h,xy,aux,direct,network=None):
    try:
        row = evaluate(m,field,contact,h,xy,aux,direct,network=network)
    except ArithmeticError as exc:
        return dict(flags=[str(exc)],cases=0)
    except ValueError as exc:
        if str(exc) not in ('dropout or pulse limit','outside magnetic characterization','reverse limit',
                            'unresolved profile point','unresolved skipping','invalid DCM boundary'):
            raise
        return dict(flags=[str(exc)],cases=0)
    row['v'] = vector(row['metrics'],fields(row['metrics']))
    return row


def group(d,keys,sites,hosts,modern=True,audit=False,all_modes=False,*,accelerate=True,only_full=False,cache=None,trace=None,full_sample=False,capture=False,duty=None):
    """One extraction and one contact reduction per physical geometry."""
    start = perf_counter()
    records = {k:read(d/(k+'.json')) for k in keys}
    anchor = records[keys[0]]
    name = anchor['layout']
    route = read(d/(name+'.route'))
    m = anchor['model']
    path = d/(name+'.kicad_pcb')
    require(file_hash(path)==route['sha'],'stale physical layout')
    require(all(r['layout']==name and signature(r['model'])==signature(m)
                for r in records.values()),'incompatible field reuse')
    env = envelope(path,route,m)
    fitter = Fitter(env)
    placements = []
    for i,h in enumerate(hosts):
        site = sites[h['site']]
        fit = fitter.fit(site,h) if modern else original(env,site,h)
        if fit:
            placements.append((i,h,fit))
    geometry_s = perf_counter()-start
    if audit:
        for i,h,(_,_,pose) in placements:
            verify_pose(env,sites[h['site']],h,pose)
        if modern:
            fits = {i for i,_,_ in placements}
            for i,h in enumerate(hosts):
                if i not in fits:
                    require(not control_fit(env,sites[h['site']],h),'missed rigid feasible pose')
    result = dict(geometry_s=geometry_s,extraction_s=0.,rows=[],keys=keys,layout=name)
    if not placements:
        return result
    start = perf_counter()
    from surface16k import incremental
    reuse = cache is not None and not audit and not only_full and not all_modes
    field = checked(path,m,density=True,assembly=dict(kernel=incremental) if reuse else None)
    require(field['cycles']==field['modes'],'missing full modes')
    if trace is not None or capture:
        require((trace is None or len(keys)==len(hosts)==1) and not only_full,'single screen required')
        receiver = {}
    aux = adaptive_pair(path,.24,single=True,backend='reverse_cholesky' if accelerate else 'reverse'),pickup(path,field,receiver=receiver) if trace is not None or capture else pickup(path,field)
    contact = Contact(field['thermal'],placements[0][2][0])
    result['extraction_s'] = perf_counter()-start
    for k in keys:
        for i,h,(_,xy,pose) in placements:
            result['rows'].append(dict(key=k,host=i,pose=pose))
    for mode,order in [('fast',8),('control',16),('full',None)]:
        if only_full and mode!='full':
            continue
        if mode=='control' and not audit or mode=='full' and not all_modes:
            continue
        start = perf_counter()
        f = dict(field)
        if order:
            compress(f,order)
            if accelerate and mode=='fast':
                from broad15b import prepare_heat
                prepare_heat(f)
        result[mode+'_setup'] = perf_counter()-start
        # Keep a single host factor resident across compatible assignments.
        # The direct path rebuilds its own matrix for each comparison.
        shared = mode=='fast' and len(keys)>1 and route.get('intent',{}).get('portfolio')
        last,network = None,None
        work = sorted(result['rows'],key=lambda x:x['host']) if shared else result['rows']
        if full_sample and mode=='full':
            work = work[:1]
        for x in work:
            h = hosts[x['host']]
            xy = next(p[2][1] for p in placements if p[0]==x['host'])
            start = perf_counter()
            if (shared or (mode=='fast' and reuse)) and last!=x['host']:
                from feedback16r import Network
                network = Network(contact,h,xy,cache=cache)
                last = x['host']
            elif shared:
                result['reused'] = result.get('reused',0)+1
            if (trace is not None or capture) and mode=='fast':
                f.update(capture_cases=[],capture_copper=[])
            x[mode] = run_cases(records[x['key']]['model'],f,contact,h,xy,aux,mode!='fast',network)
            if (trace is not None or capture) and mode=='fast' and not x[mode]['flags']:
                from loss16w import partition
                evidence = partition(path,route,x['key'],records[x['key']]['model'],f,aux[1],dict(receiver),
                                     x['pose'],x[mode]['loss_split'],f['capture_cases'])
                if capture:
                    x['_trace'] = evidence
                if trace is not None:
                    trace.update(evidence)
            x[mode+'_s'] = perf_counter()-start
            if duty is not None and 'duty' not in x[mode]:
                from duty16aa import profile
                x[mode]['duty'] = profile(records[x['key']]['model'],f,contact,h,xy,aux[0],mode!='fast',**duty)
        del f
    return result


def recommend(values):
    if not values:
        return None
    keys = sorted(values)
    V = np.array([values[k] for k in keys])
    span = np.ptp(V,axis=0)
    normalized = (V-V.min(0))/np.where(span,span,1.)
    return keys[min(range(len(V)),key=lambda i:(max(normalized[i]),sum(normalized[i]),keys[i]))]


def challengers(banks):
    parents = set()
    for bank in banks:
        if bank:
            values = {k:x['fast']['v'] for k,x in bank.items()}
            parents.add(recommend({k:values[k] for k in prune(values)}))
            parents.add(min(values,key=lambda k:values[k][0]))
    return parents


def ranking(x,axes):
    from flow16x import objectives
    return objectives(x.get('full') or x['fast'],x.get('resources',{}),axes)


def confirm(d,sites,hosts,banks,axes=()):
    """Recheck successive recommendations with one extraction per shared winner."""
    while True:
        pending = defaultdict(list)
        for i,bank in enumerate(banks):
            vals = {k:ranking(x,axes) for k,x in bank.items()}
            key = recommend({k:vals[k] for k in prune(vals)})
            if key and 'full' not in bank[key]:
                pending[key].append(i)
        if not pending:
            return
        for key,ids in pending.items():
            checks = group(d,[key],sites,[hosts[i] for i in ids],all_modes=True,only_full=True)['rows']
            require(len(checks)==len(ids),'changed host fit during confirmation')
            for x in checks:
                bank = banks[ids[x['host']]]
                require(bank[key]['pose']==x['pose'],'changed placement during confirmation')
                if x['full']['flags']:
                    del bank[key]
                else:
                    bank[key]['full'] = x['full']


def attach(d,request,*,selection=1,limit=None,refine=0,extra=(),hybrid=False,seconds=None,adaptive=False,shared=False):
    hybrid = hybrid or adaptive or shared
    sites,hosts = prepare(request)
    require(type(refine) is int and refine>=0,'invalid refinement budget')
    from flow16x import EXTRA,resources
    tariffs = request.get('fabrication')
    require('fabrication_cost' not in extra or tariffs,'fabrication_cost requires stack quotes')
    require(set(extra)<=set(EXTRA+('input_harmonics_A','victim_harmonics_V','copper_mm3','drill_tools','fabrication_cost')) and len(extra)==len(set(extra)),'invalid loaded objectives')
    require(seconds is None or hybrid and np.isfinite(seconds) and seconds>0,'invalid hybrid duration')
    cache = {} if refine else None
    result = read(d/'joint.json')
    objectives = fields(dict.fromkeys(result['axes']))
    groups = defaultdict(list)
    ranked = result['ranked']
    if hybrid:
        from hybrid16y import compatible
        require(refine and read(d/'policy.json')['evaluation']=='portfolio','hybrid needs portfolio refinement')
        count = (4 if shared else 3) if limit in (None,'auto') else limit
        require(count>0,'invalid hybrid library size')
        eligible = compatible(d,result,sites,hosts,count,diverse=shared)
        ranked = list(eligible)
        save(d/'library.json',dict(keys=ranked,eligible=eligible,available=len(result['ranked'])))
    elif limit is not None:
        from portfolio16v import choose
        require((limit=='auto' or limit>0) and read(d/'policy.json')['evaluation']=='portfolio','invalid library request')
        ranked = choose(d,result,limit)
        save(d/'library.json',dict(keys=ranked,available=len(result['ranked'])))
    for k in ranked:
        groups[result['records'][k]['layout']].append(k)
    banks = [{} for h in hosts]
    order = groups
    if not hybrid and limit is None and groups and all('loading' in result['records'][k] for k in result['ranked']):
        from fusion16u import queue
        order = queue(d,result,groups)
    for name in order:
        if hybrid:
            for key in groups[name]:
                ids = eligible[key]
                try:
                    rows = group(d,[key],sites,[hosts[i] for i in ids],cache=cache,capture=True)['rows']
                except (ValueError,ArithmeticError,MemoryError,sh.errors.GEOSException):
                    continue
                for x in rows:
                    x['host'] = ids[x['host']]
                    if not x['fast']['flags']:
                        banks[x['host']][key] = x
            continue
        for x in group(d,groups[name],sites,hosts,cache=cache)['rows']:
            if not x['fast']['flags']:
                banks[x['host']][x['key']] = x
    # Check opponents of the leading candidates after the matched search.
    # A sibling must independently pass DRC, attachment, and loaded physics.
    from width16r import alternative
    parents = set() if hybrid else challengers(banks)
    siblings = {}
    for key in sorted(parents):
        change = siblings[key] = alternative(d,key)
        if change['status']=='candidate':
            try:
                child = group(d,[change['key']],sites,hosts,cache=cache)
            except (ArithmeticError,ValueError,MemoryError):
                change['status'] = 'unresolved'
                continue
            change['fits'] = []
            for x in child['rows']:
                if not x['fast']['flags']:
                    change['fits'].append(x['host'])
                    banks[x['host']][x['key']] = x
    save(d/'shoulders.json',siblings)
    if hybrid:
        from hybrid16y import evolve,bounded
        solver = bounded if seconds is not None else evolve
        solver(d,sites,hosts,banks,refine,cache,seconds=seconds,tariffs=tariffs,adaptive=adaptive,shared=shared)
    elif refine:
        from hierarchy16w import evolve
        evolve(d,sites,hosts,banks,refine,cache,axes=extra,tariffs=tariffs)
    if extra:
        costs = {}
        for bank in banks:
            for k,x in bank.items():
                if k not in costs:
                    costs[k] = x.get('resources') or resources(d,k,tariffs)
                x['resources'] = costs[k]
    if read(d/'policy.json')['evaluation']=='portfolio':
        confirm(d,sites,hosts,banks,extra)
    report = []
    for i,bank in enumerate(banks):
        front = prune({k:ranking(x,extra) for k,x in bank.items()})
        while front:
            key = recommend({k:ranking(bank[k],extra) for k in front})
            if bank[key].get('full'):
                break
            check = group(d,[key],sites,[hosts[i]],all_modes=True)['rows'][0]['full']
            if check['flags']:
                del bank[key]
            else:
                bank[key]['full'] = check
            front = prune({k:ranking(x,extra) for k,x in bank.items()})
        save(d/f'host-{i}.json',dict(candidates=bank,axes=(*objectives,*extra),front=sorted(front),host=hosts[i],site=sites[i]))
        if not front:
            report.append(dict(status='no_verified_fit'))
            continue
        keys = [key]+sorted(front-{key})
        chosen = keys if selection=='front' else list(bank) if selection=='all' else keys[:selection]
        choices = []
        for k in chosen:
            board = export(d,k)
            choices.append(dict(id=k,board=board['board'],resources=bank[k].get('resources'),pose=bank[k]['pose'],all_modes='full' in bank[k],metrics=(bank[k].get('full') or bank[k]['fast'])['metrics']))
            observation = bank[k].get('full') or bank[k]['fast']
            if 'duty' in observation:
                from profile17b import describe
                choices[-1]['profile'] = describe(observation['duty'])
        report.append(dict(status='research_candidates',recommended=key,alternatives=len(front)-1,
                           choices=choices,archive=f'host-{i}.json'))
    return dict(hosts=report,library_size=len(ranked),available=len(result['ranked']),release=False,assumed_sheet=hosts,
                axes=(*objectives,*extra),selection='Minimum worst normalized regret across the selected frontier axes.',
                limitations='Steady periodic model. Resistive host sheet, fixed ambient, four thermal contacts. No RF or hardware signoff.')


if __name__=='__main__':
    d,request,path = map(Path,sys.argv[1:])
    save(path,attach(d,read(request)))
