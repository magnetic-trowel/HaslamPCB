# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Conservative allocation of solved sheet and barrel Joule loss to routed features."""
from collections import Counter,defaultdict
from math import dist
from pathlib import Path
import sys,csv
import shapely as sh
import numpy as np
from board15 import load,saved_fills,shape_board,Process
from attach16r import Contact,Fitter,envelope,verify_pose,checked,group
from feedback16r import Network
from broad15b import simulate
from joint16 import read,save,require,file_hash


def allocation(path,mesh,watts):
    board = load(path)
    _,_,pads,_,_,_ = shape_board(path,Process(),board=board)
    xyz = mesh.xyz*1000
    require(len(watts)==len(xyz) and np.isfinite(watts).all() and min(watts)>-1e-10,'invalid surface power')
    layers = ('F.Cu','B.Cu')
    barrel = np.ptp(xyz[:,:,2],axis=1)>1e-8
    side = np.where(xyz[:,0,2]>xyz[:,:,2].max()/2,0,1)
    nets = np.asarray(mesh.nets)
    rows = []
    shapes = defaultdict(list)
    def add(net,layer,g,kind,ref,**kw):
        i = len(rows)
        rows.append(dict(net=net,layer=layer,kind=kind,id=ref,mW=0. if net in nets else None,**kw))
        if g is not None:
            shapes[net,layer].append((g,i))
        return i
    for key,(n,g) in sorted(pads.items()):
        add(n,'F.Cu',g,'pad',key,a=g.centroid.coords[0])
    for i,v in enumerate(board.vias):
        pt = v.x,v.y
        key = f'V{i+1}'
        for l in layers:
            add(v.net,l,sh.Point(pt).buffer(v.size/2,quad_segs=4),'ring',key,a=pt,width=v.size)
        add(v.net,'through',None,'via',key,a=pt,width=v.drill,index=i)
    for i,t in enumerate(board.tracks):
        add(t.net,t.layer,sh.LineString([t.start,t.end]).buffer(t.width/2,quad_segs=8),
            'track',f'T{i+1}',a=t.start,b=t.end,width=t.width,length=dist(t.start,t.end),index=i)
    for i,(n,l,g) in enumerate(saved_fills(path)):
        add(n,l,g,'fill',f'P{i+1}',area=g.area)
    for n in sorted(set(nets)):
        mask = nets==n
        for j,l in enumerate(layers):
            ids = np.flatnonzero(mask & ~barrel & (side==j))
            if not len(ids):
                continue
            poly = sh.polygons(xyz[ids,:,:2])
            area = sh.area(poly)
            require(np.all(area>0),'degenerate triangle')
            remaining = poly.copy()
            tree = sh.STRtree(poly)
            for g,i in shapes[n,l]:
                ix = tree.query(g,predicate='intersects')
                if len(ix):
                    left = sh.difference(remaining[ix],g)
                    frac = (sh.area(remaining[ix])-sh.area(left))/area[ix]
                    rows[i]['mW'] = max(0.,float(1000*watts[ids[ix]]@frac))
                    remaining[ix] = left
            # Keep simplification residuals visible instead of scaling tracks.
            i = add(str(n),l,None,'mesh remainder',str(n)+'-'+l)
            rows[i]['mW'] = float(1000*watts[ids]@(sh.area(remaining)/area))
        for face in np.flatnonzero(mask & barrel):
            center = xyz[face,:,:2].mean(axis=0)
            row = min((r for r in rows if r['kind']=='via' and r['net']==n),key=lambda r:dist(center,r['a']))
            require(dist(center,row['a'])<row['width'],'unassigned barrel')
            row['mW'] += float(watts[face]*1000)
    require(abs(sum(r['mW'] or 0 for r in rows)-1000*watts.sum())<1e-6,'copper partition mismatch')
    return rows


def attribute(d,key,site,h,reference=None):
    data = read(d/(key+'.json'))
    m = data['model']
    r = read(d/(data['layout']+'.route'))
    path = d/(r['name']+'.kicad_pcb')
    require(file_hash(path)==r['sha'],'changed route')
    env = envelope(path,r,m)
    fit = Fitter(env).fit(site,h)
    require(fit,'parent has no fit')
    pads,xy,pose = fit
    verify_pose(env,site,h,pose)
    f = checked(path,m,density=True)
    require(f['cycles']==f['modes'],'incomplete diffusion basis')
    contact = Contact(f['thermal'],pads)
    f.update(host_network=Network(contact,h,xy,True),capture_copper=[],record_ports=True,record_moment=True)
    from interference16j import pickup,voltage,currents
    from package15b import drives
    receiver = {}
    probe = pickup(path,f,receiver=receiver)
    if reference is None:
        from feedback16r import evaluate
        from field16l import adaptive_pair
        f['capture_cases'] = []
        aux = adaptive_pair(path,.24,single=True,backend='reverse'),probe
        full = evaluate(m,f,contact,h,xy,aux,True,network=f['host_network'])
        reference = dict(pose=pose,full=full)
        cases = f['capture_cases']
    else:
        cases = simulate(dict(m,lines=m['lines'][::-1]),f,[1.,1.25],True,retry_transition=True)
    require(reference['pose']==pose and not reference['full']['flags'],'unchecked operating point')
    split = reference['full']['loss_split']
    return partition(path,r,key,m,f,probe,receiver,pose,split,cases)


def partition(path,r,key,m,f,probe,receiver,pose,split,cases):
    from interference16j import currents,voltage
    from package15b import drives
    match = [i for i,c in enumerate(cases) if (c['vin'],c['current_A'],c['stress'])==
             (split['vin_V'],split['load_A'],split['stress'])]
    require(match,'no matching worst operating point')
    i = match[0]
    w = f['capture_copper'][i]
    require(abs(w.sum()-split['copper_W'])<1e-8,'reference mismatch')
    row = cases[i]
    fs = row['frequency_Hz']
    R,L = f['R'],f['L']
    ground,magnetic = voltage(m,probe,row,fs*np.r_[1:10,1,1])
    injections = Counter()
    for pairs,I in zip(drives(m['kind']),currents(m,row,R,L)[0],strict=True):
        for a,b in pairs:
            injections[a] += I
            injections[b] -= I
    receiver.update(fs=fs,initial=[float((ground[0]+magnetic[0]).real),float((ground[0]+magnetic[0]).imag)],
                    currents={k:[v.real,v.imag] for k,v in injections.items()})
    spectrum = currents(m,row,R,L)
    tones = {}
    for j,pairs in enumerate(drives(m['kind'])):
        for a,b in pairs:
            for name,sign in ((a,1),(b,-1)):
                tones.setdefault(name,np.zeros(9,complex))[:] += sign*spectrum[:,j]
    encode = lambda v:np.stack([v.real,v.imag],axis=-1).tolist()
    receiver.update(tones={k:encode(v) for k,v in tones.items()},background=encode((ground+magnetic)[:9]))
    rows = allocation(path,f['domain'].mesh,w)
    totals = Counter()
    for r0 in rows:
        if r0['mW'] is not None:
            totals[r0['net']+' '+r0['kind']] += r0['mW']
    return dict(key=key,sha=r['sha'],pose=pose,split=split,receiver=receiver,totals=totals,rows=rows)


def write(out,result):
    save(out.with_suffix('.json'),result)
    with out.with_suffix('.csv').open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=['id','net','kind','layer','a','b','length','width','area','mW','index','proposal'])
        writer.writeheader()
        for r in result['rows']:
            proposal = ('outside power model' if r['mW'] is None else
                        'check shared contact' if r['kind']=='pad' else
                        'compare parallel drill and wider landing' if r['kind'] in ('via','ring') else
                        'compare expansion and stitch sites' if r['kind']=='fill' else
                        'audit geometry simplification' if r['kind']=='mesh remainder' else
                        'compare wider launch and offset' if r['length']<=r['width'] else
                        'test widening, parallel corridor and shorter endpoints')
            writer.writerow(dict(r,proposal=proposal))


def audit(source,out,role='boost-efficiency'):
    x = read(source/'leaders.json')[role]
    j = read(source/'holdout.json')[x['name']]
    h = x['condition']
    result = attribute(source/x['name'],x['id'],j['sites'][h['site']],h,dict(pose=x['pose'],full=dict(flags=[],loss_split=x['loss_split'])))
    out.mkdir(parents=True,exist_ok=True)
    write(out/role,result)
    print(result['totals'])


if __name__=='__main__':
    audit(Path(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
