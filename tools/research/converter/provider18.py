# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Separate packet and search provider for low-voltage DC flyback research."""
from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from math import isfinite,isclose
import re
from random import Random
from subprocess import SubprocessError
from time import perf_counter
from kit13 import save,read,digest
from catalog13 import require
from flyback18 import synthesize
from score18 import AXES,Project,evaluate
from island18 import route,field,parts,orient,barrier
from layout14 import file_hash
from pareto10 import prune

SCHEMA = 'haslam.flyback/1'
FAMILY = 'flyback18'
MODEL = Path(__file__).with_name('flyback18.json')
LIMITS = [
    'Research only. Equivalent switch, winding and control models, synthetic isolator and lands. No rated BOM.',
    'Stiff rails and DC copper. Capacitor ESR, magnetic core and switching energy are estimates.',
    'Damping, common-mode and commutation stress are screening proxies. No transient or EMI qualification.',
    'Projected corridor on two layers. No creepage, through-insulation, pollution, package or hipot qualification.',
    'No mains, hazardous-energy, safety isolation or fabrication approval.']


def example():
    return dict(vin_V=[18.,30.],vout_V=5.,rated_W=5.,ambient_C=25.,
        profile=[dict(fraction=.95,power_W=.1),dict(fraction=.05,power_W=5.)],
        corridor_mm=4.,input_type='dc',primary_return='PGND',secondary_return='SGND',
        isolation_review=dict(working_V=None,test_V=None,construction=None,evidence=None))


def create(brief,folder,*,demo=False,part=None):
    require(brief.strip(),'empty brief')
    project = dict(schema=SCHEMA,brief=brief,provider=FAMILY)
    if part:
        project['reference_family'] = part
    job = dict(project,id=digest(project),model=read(MODEL),request=example())
    if part:
        from bank18b import reference
        job['model'] = reference(job['model'],part)
        job['request']['host'] = dict(seam=[[40,10],[40,60]],ports={},keepouts=[])
        if part=='LT1615':
            job['request'].update(vin_V=[2.,4.3],vout_V=1.81,rated_W=.0905,
                profile=[dict(power_W=1.81*a/1000,fraction=f) for a,f in [(5,.8),(25,.15),(50,.05)]])
    folder.mkdir(exist_ok=False,parents=True)
    save(folder/'flyback-project.json',project)
    save(folder/'example.json',job)
    if not demo:
        host = job['request'].get('host')
        job['request'] = dict.fromkeys(example())
        if host:
            job['request']['host'] = host
        job['request']['isolation_review'] = example()['isolation_review']
    save(folder/'flyback.json',job)
    (folder/'ASSIGNMENT.md').write_text(
        '# Isolated flyback research\n\n'+brief+'\n\n'
        'Complete flyback.json in one submission. Preserve brief, schema and id. '
        'Use example.json for field names and units only. Provide a low-voltage DC input interval, '
        'regulated output voltage, rated output watts, steady ambient, and separate PGND and SGND. '
        'Give positive output watts and time fraction per load. Use one rated point if no profile is requested. '
        'Supply the requested copper-free corridor in mm. This geometry input cannot establish a safe distance. '
        'Record working voltage, test voltage, construction and evidence under isolation_review. Leave unknowns null. '
        'State model sources and assumptions in model.basis. Review core, winding, switch, clamp, '
        'rectifier, current limits, bias, effective capacitor and feedback data at the operating conditions. '
        'All synthetic defaults and all overrides remain research hypotheses. '
        'Do not use for mains, hazardous-energy or safety-rated work. '
        'The engine chooses the available winding, switching parameters, clamp and route.\n',encoding='utf8')
    if part:
        with (folder/'ASSIGNMENT.md').open('a',encoding='utf8') as note:
            note.write('Keep the reference model unchanged. Supply host.seam from y=10 to 60 mm, '
                'polygon keepouts and optional port centers J1, J2 in the local 60 by 50 mm frame '
                'with origin offset (10,10). The default host is an empty slot. '
                'Convert each output current to watts at the nominal voltage.\\n')
    return dict(project,id=job['id'],release=False,limitations=LIMITS)


def positive(x):
    return type(x) in (int,float) and isfinite(x) and x>0


def structure(value,reference,path='model'):
    if isinstance(reference,dict):
        require(isinstance(value,dict) and value.keys()==reference.keys(),'invalid fields in '+path)
        for k,x in reference.items():
            structure(value[k],x,path+'.'+k)
    elif isinstance(reference,list):
        require(isinstance(value,list) and value,'missing choices for '+path)
        for x in value:
            structure(x,reference[0],path)
    elif isinstance(reference,str):
        require(isinstance(value,str) and value.strip(),'missing '+path)
    else:
        require(positive(value),'expected finite positive '+path)


def validate(job):
    r,m = job['request'],job['model']
    part = m.get('family') if isinstance(m,dict) else None
    if part:
        from bank18b import reference,FAMILIES
        require(part in FAMILIES and m==reference(read(MODEL),part),'invalid reference family')
    else:
        if isinstance(m,dict) and 'fixed_pwm' in m:
            require(type(m['fixed_pwm'])==bool,'invalid fixed PWM flag')
            structure({k:v for k,v in m.items() if k!='fixed_pwm'},read(MODEL))
        else:
            structure(m,read(MODEL))
    require(isinstance(job['brief'],str) and job['brief'].strip(),'missing brief')
    require(not re.search(r'\b(?:non[ -]?isolated|mains|offline|off-line)\b|\d\s*V\s*AC\b',job['brief'],re.I),
            'only isolated low-voltage DC research is supported')
    for k in ('turns_primary','turns_secondary'):
        require(all(type(x)==int for x in m[k]),'integer turns required')
    require(0<m['controller']['max_duty']<1 and m['core']['fill_fraction']<=1 and
            m['feedback']['ctr_low']<=m['feedback']['ctr_high'],'invalid physical model ranges')
    require(isinstance(r,dict) and set(r)==(set(example())|({'host'} if part else set())),'missing or extra flyback requirements')
    require((r['input_type'],r['primary_return'],r['secondary_return'])==('dc','PGND','SGND'),
            'separate primary and secondary DC returns required')
    v = r['vin_V']
    require(isinstance(v,list) and len(v)==2 and all(positive(x) for x in v) and
            (2 if part=='LT1615' else 9)<=v[0]<=v[1]<=(15 if part=='LT1615' else 36),'outside input domain')
    require(positive(r['vout_V']) and r['vout_V']<=24 and positive(r['rated_W']) and r['rated_W']<=10,
            'outside research domain of positive output up to 24 V and 10 W')
    require(positive(r['corridor_mm']) and r['corridor_mm']<=9.8,'corridor incompatible with reference lands')
    require(type(r['ambient_C']) in (int,float) and isfinite(r['ambient_C']) and r['ambient_C']>-273.15,
            'invalid ambient')
    if part:
        from host18b import geometry
        geometry(r['host'],r['corridor_mm'])
    from validate13 import supported_quote
    for key,value in [('vin_V',v),('vout_nominal_V',r['vout_V'])]:
        require(supported_quote(key,value,job['brief']),'missing supporting units or inconsistent '+key)
    require(supported_quote('power_out_W',r['rated_W'],job['brief']) or
            supported_quote('current_out_A',r['rated_W']/r['vout_V'],job['brief']),
            'rated power or current must be supported by the brief')
    review = r['isolation_review']
    require(isinstance(review,dict) and review.keys()==example()['isolation_review'].keys(),'isolation review required')
    for key,val in review.items():
        require(val is None or (positive(val) if key.endswith('_V') else isinstance(val,str) and val.strip()),
                'invalid review input '+key)
    states = r['profile']
    require(isinstance(states,list) and states and all(isinstance(x,dict) and set(x)=={'fraction','power_W'}
            and positive(x['power_W']) and positive(x['fraction']) and x['power_W']<=r['rated_W'] for x in states)
            and isclose(sum(x['fraction'] for x in states),1,rel_tol=1e-10),'invalid weighted load states')
    for frac,n,prefix in re.findall(r'(\d+(?:\.\d+)?)\s*%\s+at\s+([0-9]*\.?[0-9]+)\s*(m?)W\b',job['brief']):
        watts = float(n)*(.001 if prefix else 1.)
        require(isclose(sum(x['fraction'] for x in states if isclose(x['power_W'],watts)),float(frac)/100),
                'operating profile contradicts original brief')
    for ma,frac in re.findall(r'(\d+(?:\.\d+)?)\s*mA\s*(?:(?:output|at)\s*)?(\d+(?:\.\d+)?)\s*%',job['brief'],re.I):
        actual = sum(x['fraction'] for x in states if isclose(x['power_W'],float(ma)*r['vout_V']/1000))
        require(isclose(actual,float(frac)/100),'current profile contradicts original brief')
    for frac in re.findall(r'(\d+(?:\.\d+)?)\s*%\s+(?:at\s+)?(?:full|rated)\b',job['brief'],re.I):
        actual = sum(x['fraction'] for x in states if isclose(x['power_W'],r['rated_W']))
        require(isclose(actual,float(frac)/100),'rated fraction contradicts original brief')
    for temp in re.findall(r'([-+]?\d+(?:\.\d+)?)\s*°?\s*C\s+ambient\b',job['brief'],re.I):
        require(isclose(r['ambient_C'],float(temp)),'ambient contradicts original brief')
    for gap in re.findall(r'(\d+(?:\.\d+)?)\s*mm\s+(?:planar |research )?(?:gap|corridor)',job['brief'],re.I):
        require(isclose(float(gap),r['corridor_mm']),'corridor size contradicts original brief')


def inspect(folder,packet=None):
    project = read(folder/'flyback-project.json')
    job = read(packet or folder/'flyback.json')
    issues,excluded,options = [],{},[]
    try:
        fields = {'provider','id','schema','brief','model','request'}
        if 'reference_family' in project:
            fields.add('reference_family')
            require(isinstance(job,dict) and isinstance(job.get('model'),dict)
                    and job['model'].get('family')==project['reference_family'],'reference family changed')
        require(isinstance(job,dict) and set(job)==fields
                and job['schema']==SCHEMA and job['provider']==FAMILY and job['id']==digest(project)
                and all(job.get(k)==v for k,v in project.items()),'wrong project or packet')
        validate(job)
        if job['model'].get('family'):
            import bank18b
            options,excluded = bank18b.synthesize(job)
        else:
            options,excluded = synthesize(job)
    except (ValueError,ArithmeticError,TypeError,IndexError) as exc:
        issues.append(str(exc))
    result = dict(provider=FAMILY,status='invalid' if issues else 'research_ready' if options else 'blocked',
                  issues=issues,eligible=len(options),excluded=excluded,limitations=LIMITS,release=False)
    if not issues:
        result.update(unresolved=[k for k,v in job['request']['isolation_review'].items() if v is None],
                      dielectric_review='independent review required',packet_sha256=digest(job))
    return result,job,options


def footprint_area(layout):
    boxes = []
    for k,p in parts().items():
        w,h = orient(p,layout['angles'].get(k,0))['body']
        x,y = layout['pos'][k]
        boxes.append((x-w/2,y-h/2,x+w/2,y+h/2))
    return (max(x[2] for x in boxes)-min(x[0] for x in boxes))*(max(x[3] for x in boxes)-min(x[1] for x in boxes))


def build(task):
    out,job,index,seed,width,stack,parent,loads,designs = task
    tag = f'f{index:05d}'
    path = out/(tag+'.kicad_pcb')
    start = perf_counter()
    try:
        layout = route(path,seed,job['request']['corridor_mm'],width,stack,loads,parent,job['request'].get('host'))
        routed = perf_counter()
        f = field(path,job['model'])
        proj = Project(f,False)
        ready = perf_counter()
        records = {}
        failures = Counter()
        for i,d in enumerate(designs):
            try:
                metrics,_ = evaluate(job,d,proj,footprint_area(layout))
                records[f'{tag}-{i}'] = dict(layout=tag,design=i,metrics=metrics)
            except ValueError as exc:
                failures[str(exc)] += 1
        return dict(status='evaluated',board=path.name,layout=layout,faces=f['faces'],records=records,
                    rejected=dict(failures),route_s=routed-start,field_s=ready-routed,
                    evaluation_s=perf_counter()-ready)
    except (ValueError,ArithmeticError,SubprocessError,MemoryError) as exc:
        return dict(status='unresolved',reason=str(exc)[:160])


def search(out,job,options,*,budget,seed,workers,widths=None,axes=None):
    widths = widths or [.6,1.,1.6,2.2,3.]
    require(budget>0 and workers>0 and seed>=0 and options,'invalid flyback search')
    require(all(positive(w) and .2<=w<=3 for w in widths),'invalid preferred widths')
    extended = job['model'].get('family')
    available = list(AXES)+(['excursion_V','bank_units'] if extended else [])
    axes = axes or available
    require(len(set(axes))==len(axes) and set(axes)<=set(available),'unsupported objective')
    axes = list(dict.fromkeys(['cycle_loss_W',*axes]))
    out.mkdir(parents=True,exist_ok=False)
    save(out/'flyback.json',job)
    records,ledger,scores = {},{},{}
    rng = Random(seed)
    designs = [x['design'] for x in options]
    ordered = sorted(options,key=lambda x:pilot_loss(job,x))
    start = perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        for offset in range(0,budget,8):
            parents = sorted(prune(scores))
            tasks = []
            for i in range(offset,min(offset+8,budget)):
                parent = None
                if parents and i%3:
                    col = i%len(axes)
                    elite = min(parents,key=lambda k:(scores[k][col],k)) if i%2 else rng.choice(parents)
                    parent = ledger[records[elite]['layout']]['layout']
                seed_option = ordered[0 if i%2==0 else rng.randrange(len(ordered))]
                loads = [max(x['moment'][j] for x in seed_option['points'])**.5 for j in range(3)]
                loads.extend([max(x['moment'][j] for x in seed_option['points']) for j in (3,6)])
                tasks.append((out,job,i,seed+i,rng.choice(widths),rng.choice(['standard','heavy']),parent,loads,designs))
            for task,b in zip(tasks,pool.map(build,tasks),strict=True):
                tag = f'f{task[2]:05d}'
                ledger[tag] = b
                for k,v in b.pop('records',{}).items():
                    records[k] = v
                    scores[k] = tuple(v['metrics'][a] for a in axes)
            save(out/'ledger.json',ledger)
    front = sorted(prune(scores),key=lambda k:(scores[k],k))
    result = dict(provider=FAMILY,release=False,status='research_candidates' if front else 'search_exhausted',
                  axes=axes,front=front,ranked=front+sorted(set(records)-set(front),key=lambda k:(scores[k],k)),
                  designs=designs,records=records,attempts=budget,seed=seed,seconds=perf_counter()-start,
                  packet_sha256=digest(job),limitations=LIMITS)
    if front and extended:
        from packet18b import retune
        selected = designs[records[front[0]]['design']]
        control = selected['control']
        tuned = retune(job,selected)
        save(out/'retuned.json',tuned)
        result['regulation'] = dict(control,scope='Averaged PI target. Pulse diagnostic separate from ranking. No IC qualification.',
            pulse_control=tuned['selected'],pulse_excursion_V=tuned['fine_25ns']['excursion_V'])
        save(out/'regulation.json',result['regulation'])
    elif front and job['model'].get('fixed_pwm'):
        result['regulation'] = dict(scope='Fixed PWM periodic solve only. Slope compensation and startup unverified.')
    elif front:
        from feedback18 import optimize
        control = optimize(job,designs[records[front[0]]['design']])
        result['regulation'] = regulation_summary(front[0],control)
        save(out/'regulation.json',control)
    result['search_seconds'] = result['seconds']
    result['seconds'] = perf_counter()-start
    save(out/'joint.json',result)
    return result


def pilot_loss(job,option):
    weights = Counter()
    for x in job['request']['profile']:
        weights[x['power_W']] += x['fraction']
    by = Counter()
    for row in option['points']:
        by[row['vin_V']] += weights[row['power_W']]*sum(row['parts_W'].values())
    return max(by.values())


def regulation_summary(key,control):
    return dict(candidate=key,settings=len(control['settings']),eligible=control['eligible'],
                axes=control['criteria'],recommended=control['recommended'],
                scope=control['scope'],evidence='regulation.json')


def response(out,result,selection=1):
    job,ledger = read(out/'flyback.json'),read(out/'ledger.json')
    require(result['packet_sha256']==digest(job),'changed flyback input')
    ids = result['ranked'] if selection=='all' else result['front']
    if type(selection)==int:
        ids = ids[:selection]
    choices = []
    for k in ids:
        x = result['records'][k]
        b = ledger[x['layout']]
        path = out/b['board']
        require(file_hash(path)==b['layout']['sha'],'changed board')
        distance = barrier(path,job['request']['corridor_mm'],job['request'].get('host'))
        choices.append(dict(id=k,board=b['board'],sha=b['layout']['sha'],barrier_mm=distance,
                            metrics=x['metrics'],design=result['designs'][x['design']]))
    extrema = {}
    if result['front']:
        for axis in result['axes']:
            key = min(result['front'],key=lambda k:result['records'][k]['metrics'][axis])
            m = result['records'][key]['metrics']
            extrema[axis] = dict(id=key,value=m[axis],cycle_efficiency=m['cycle_efficiency'])
    return dict(provider=FAMILY,status=result['status'],release=False,axes=result['axes'],choices=choices,
                best_by_axis=extrema,ranking='Minimum worst time-average loss, then selected axes in order.',
                alternatives=max(0,len(result['front'])-1),front_count=len(result['front']),
                evaluated=len(result['records']),limitations=LIMITS,model_basis=job['model']['basis'],
                regulation=result.get('regulation'),isolation_review=job['request']['isolation_review'],evidence=['flyback.json','joint.json','ledger.json'])
