# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Out-of-search counterfactual for existing power-path width operators."""
from pathlib import Path
from collections import Counter
from dataclasses import replace
import sys
from joint16 import read,save,parts,metrics,simulate,diagnostics
from board15 import Return,emit,load,nets_for
from evolve16d import tracks_of,obstacles,allocate
from shift16j import open_side,squares
from recover16e import checked
from field16l import adaptive_pair
from interference16j import score,pickup
from host16p import envelope
from stage15 import WIDTHS
from clearance16r import Fitter


def compare(d,key,job,folder):
    folder.mkdir(exist_ok=True,parents=True)
    data = read(d/(key+'.json'))
    model,a = data['model'],data['intent']
    r = read(d/(data['layout']+'.route'))
    p = parts(model)
    source = d/(key+'.kicad_pcb')
    board = load(source)
    ts = tracks_of(board)
    vs = [(v.x,v.y,v.net) for v in board.vias]
    bus = Return(**r['distribution_bus']) if r['pour'] and 'distribution_bus' in r else None
    spread = replace(bus,outline=r['thermal_outline']) if r.get('thermal_outline') else None
    angles = r.get('angles',{})
    obs = obstacles(p,r['pos'],angles,vs,bus)
    protected = read(d/'policy.json')['protected']
    limit = max(read(d/'input.json')['routing']['widths'] or WIDTHS)
    amps = dict(zip(ts,a['section_A'],strict=True))
    codes = {net:i for i,net in enumerate(sorted(nets_for(p)),1)}
    grid = lambda x:round((x-11)*10,5)
    out = dict(key=key,name=d.name)
    for mode in ('original','offset','combined'):
        tracks = ts
        work = Counter()
        if mode=='combined':
            tracks = allocate(ts,obs,vs,a['loads'],a['heat'],limit,.25,protected)
        if mode!='original':
            tracks = open_side(tracks,obs,limit,a['loads'],protected,work,amps)
            if tracks==ts:
                out[mode] = dict(status='unchanged')
                continue
        result = out[mode] = dict(work=work,squares=squares([t for t in tracks if t.net in a['loads']]))
        try:
            path = source
            if mode!='original':
                path = folder/(d.name+'-'+key+'-'+mode+'.kicad_pcb')
                lines = [(*map(grid,(*t.a,*t.b)),t.layer,codes[t.net],t.width) for t in tracks]
                vias = [(grid(x),grid(y),codes[n]) for x,y,n in vs]
                emit(path,p,r['pos'],r['stack'],(lines,vias),None,bus=bus,spread=spread,angles=angles)
            fit = Fitter(envelope(path,r,model))
            result['fits'] = [i for i,h in enumerate(job['hosts']) if fit.fit(job['sites'][h['site']],h)]
            f = checked(path,model,density=True)
            rows = simulate(model,f,[1.,1.25],True,retry_transition=True)
            extra,_ = score(model,rows,adaptive_pair(path,.24,single=True,backend='reverse'),pickup(path,f),256)
            result.update(status='solved',metrics=dict(metrics(rows),**extra,
                copper_W=max(x['copper_W'] for x in rows)),flags=diagnostics(model,rows,refinement=2)['flags'])
            del f
        except (ValueError,ArithmeticError,MemoryError) as exc:
            result.update(status='unresolved',reason=str(exc)[:140])
    return out


def alternative(d,key):
    """Emit a separate verified copper sibling. Never edit the routed parent."""
    from joint16 import file_hash
    from subprocess import SubprocessError
    from shapely.errors import GEOSException
    data = read(d/(key+'.json'))
    r = read(d/(data['layout']+'.route'))
    policy = read(d/'policy.json')
    protected = policy.get('protected',[])
    source = d/(r['name']+'.kicad_pcb')
    if file_hash(source)!=r['sha']:
        raise ValueError('stale offset parent')
    model = data['model']
    p = parts(model)
    b = load(source)
    ts = tracks_of(b)
    vs = [(v.x,v.y,v.net) for v in b.vias]
    angles = r.get('angles',{})
    bus = Return(**r['distribution_bus']) if r['pour'] and 'distribution_bus' in r else None
    spread = replace(bus,outline=r['thermal_outline']) if r.get('thermal_outline') else None
    obs = obstacles(p,r['pos'],angles,vs,bus)
    demand = data['intent']
    amps = dict(zip(ts,demand['section_A'],strict=True))
    limit = max(read(d/'input.json')['routing']['widths'] or WIDTHS)
    work = Counter()
    rank = None
    if policy.get('evaluation')=='portfolio':
        from portfolio16v import shoulder_score,physical
        rank = shoulder_score(p,r['pos'],angles,ts,demand,physical(data)['electric'])
    shifted = open_side(ts,obs,limit,demand['loads'],protected,work,amps,rank=rank)
    if ts==shifted:
        return dict(status='unchanged')
    codes = {net:i for i,net in enumerate(sorted(nets_for(p)),1)}
    grid = lambda x:round((x-11)*10,5)
    lines = [(*map(grid,(*t.a,*t.b)),t.layer,codes[t.net],t.width) for t in shifted]
    vias = [(grid(x),grid(y),codes[n]) for x,y,n in vs]
    name = 'shoulder-'+key
    path = d/(name+'.kicad_pcb')
    try:
        geometry = emit(path,p,r['pos'],r['stack'],(lines,vias),None,bus=bus,spread=spread,angles=angles)
    except (ValueError,ArithmeticError,GEOSException,SubprocessError):
        return dict(status='rejected',work=work)
    child = name+'-attached'
    save(d/(name+'.route'),dict(geometry,angles=angles,name=name,model=model,stack=r['stack'],
                                parent=r['name'],strategy='open_side',work=work,pour=r['pour'],
                                distribution_bus=r.get('distribution_bus')))
    save(d/(child+'.json'),dict(layout=name,model=model,attachment_only=True,parent=key))
    return dict(status='candidate',work=work,key=child)


if __name__=='__main__':
    root = Path(sys.argv[1])
    jobs = read(root/'manifest.json')
    if (root/'leaders.json').exists():
        tasks = sorted({(r['name'],r['id']) for r in read(root/'leaders.json').values()})
    else:
        tasks = []
        for name in jobs:
            j = read(root/name/'joint.json')
            tasks.append((name,min(j['front'],key=lambda k:j['records'][k]['metrics']['loss_W'])))
    results = []
    for name,key in tasks:
        results.append(compare(root/name,key,jobs[name],root/'widths'))
        save(root/'widths.json',results)
        print(name,key,flush=True)

    if (root/'leaders.json').exists():
        from attach16r import group
        loaded = {}
        for name,x in read(root/'leaders.json').items():
            d = root/x['name']
            change = loaded[name] = alternative(d,x['id'])
            job = jobs[x['name']]
            if change['status']=='candidate':
                rows = group(d,[change['key']],job['sites'],[job['hosts'][x['host']]],all_modes=True)['rows']
                if rows:
                    change['check'] = rows[0]['full']
        save(root/'offset-loaded.json',loaded)
