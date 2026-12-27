# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b.2 closed copper surface reference. Route dimensions in mm, field in SI."""
from dataclasses import replace
from time import perf_counter
from pathlib import Path
import numpy as np
from scipy import sparse,linalg
from shapely.geometry import box
from routes8 import route,CASES,F,mesh_route,relative


def variant(key):
    """Single local width edit per case. Preserve the terminals and stack."""
    r = route(key)
    layer,x,y,u,v,half = {
        'plane': (1,-1.6,0,1.2,.4,.6),
        'slot': (1,-1.6,0,1.2,.4,.2),
        'coupled': (1,-1.6,-.6,1.2,.4,.2),
        'transition': (0,-.4,0,.4,.4,.6),
        'buck_output': (1,2.,4.,9.1,.28,.5)
    }.get(key,(1,0,0,0,0,0))
    def edit(i,p):
        if key in ('buck_c1','buck_c4'):
            if i!=1 or p.area<15:
                return p
            if key=='buck_c1':
                return p.union(box(2.9,2.4,4.1,3.6))
            return p.difference(box(7.2,2.4,7.55,3.6)).difference(box(7.95,2.4,8.3,3.6))
        if i!=layer or not p.contains(box(x,y-.01,u,y+.01)):
            return p
        if half>v:
            return p.union(box(x,y-half,u,y+half))
        return p.difference(box(x,y+half,u,y+v+.01)).difference(box(x,y-v-.01,u,y-half))
    sheets = [(i,edit(i,p)) for i,p in r.sheets]
    if any(p.geom_type!='Polygon' or p.interiors or not p.is_valid for _,p in sheets):
        raise ValueError('invalid width edit')
    if sum(not p.equals(q) for (_,p),(_,q) in zip(sheets,r.sheets))!=1:
        raise ValueError('expected one changed polygon')
    for j,(a,p) in enumerate(sheets):
        if any(a==b and p.intersects(q) for b,q in sheets[:j]):
            raise ValueError('edit short')
    return replace(r,sheets=sheets)


def launch(root):
    from concurrent.futures import ThreadPoolExecutor
    from routes8 import run
    def simulate(k):
        r = variant(k)
        run(root/k,r,.2,window=8.,slow=r.buck,loss_band=1e9)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(simulate,CASES))


MU = 4e-7*np.pi


def shell(mesh):
    """Offset an arbitrary two-layer foil mesh into a closed exterior.

    Barrel vertices move toward the hole on the exposed faces and away
    from it on the laminate faces. Use the same miter at the foil landing.
    Pad end walls are ideal equipotentials. The launch remains a separate
    impressed loop, including its magnetic coupling but dissipating no power.
    """
    from mesh2 import Mesh,_edges,_key
    from field2 import geometry
    from shapely.geometry import Point
    xyz = mesh.xyz
    active = np.asarray(mesh.pads)<0
    keep = np.array([not n.startswith('launch') for n in mesh.nets]) & active
    pad_edges = {}
    for i in np.flatnonzero(~active):
        for a,b in _edges(xyz[i]):
            pad_edges[_key(a,b)] = mesh.pads[i]
    ids = np.flatnonzero(keep)
    _,_,normal = geometry(mesh)
    z = xyz[ids,:,2]
    lo,hi = z.min(),z.max()
    shift = {}
    wall = {}
    boundary = {}
    for i in ids:
        tri = xyz[i]
        for a,b in _edges(tri):
            boundary.setdefault(_key(a,b),[]).append(i)
        for vertex in tri:
            key = tuple(vertex)
            if abs(normal[i,2])>.999999:
                shift[key] = (.5 if vertex[2]==hi else -.5)*mesh.thickness[i]
            else:
                # Barrel generator winds each facet radially outward.
                wall.setdefault(key,{})[tuple(normal[i,:2].round(10))] = mesh.thickness[i]
    displacement = {}
    for k in shift.keys() | wall.keys():
        xy = np.zeros(2)
        if k in wall:
            sides = wall[k]
            xy = np.linalg.lstsq(np.array(list(sides)), -.5*np.array(list(sides.values())),
                                 rcond=1e-8)[0]
        displacement[k] = np.r_[xy,shift.get(k,0.)]
    delta = np.array([[displacement[tuple(a)] for a in tri] for tri in xyz[ids]])
    faces = list(xyz[ids]+delta)+list(xyz[ids]-delta)
    parents = list(ids)*2
    pads = [-1]*len(faces)
    for (a,b),adj in boundary.items():
        if len(adj)==2:
            continue
        if len(adj)!=1:
            raise ValueError('expected a two-manifold foil')
        i = adj[0]
        contact = pad_edges.get((a,b),-1)
        for j,e in enumerate(mesh.electrodes if contact<0 else ()):
            if e.shape.geom_type!='LineString':
                continue
            if (e.net==mesh.nets[i] and a[2]==b[2]==e.z and
                    max(e.shape.distance(Point(v[:2])) for v in (a,b))<1e-13):
                contact = j
        u,v = displacement[a],displacement[b]
        faces.extend([[a+u,b+v,b-v],[a+u,b-v,a-u]])
        parents.extend([i,i])
        pads.extend([contact,contact])
    # Reject open edges before adding independent port strips.
    edges = {}
    for tri in faces:
        for a,b in _edges(tri):
            key = _key(a,b)
            edges[key] = edges.get(key,0)+1
    if set(edges.values())!={2}:
        raise ValueError('open or nonmanifold conductor')
    feed = np.flatnonzero(~keep & active)
    faces.extend(xyz[feed])
    parents.extend(feed)
    pads.extend([-1]*len(feed))
    nets = tuple(mesh.nets[i] for i in parents)
    m = Mesh(np.array(faces),mesh.sheet[parents],mesh.thickness[parents],
             mesh.electrodes,tuple(pads),nets)
    return m,np.array(parents),len(ids)


def system(mesh,drives,grant=4096<<20,*,cache=None,band=max(F),project=None):
    from integrals import reserve
    from field2 import geometry,kernel,_volume_self
    from prism import constraints
    from diffusion import cycle_basis
    m,parent,n = shell(mesh)
    B,D,P,_,arms,_,area,_,_ = constraints(m,drives,1,band,grant)
    reserve(grant,(64<<20)+120*len(parent)**2+96*D.shape[1]**2)
    A,N = cycle_basis(D,P)
    X = sparse.hstack((sparse.csr_matrix(A),N),format='csr')
    if ((B[::3]+B[1::3]+B[2::3]) @ X).nnz:
        raise ArithmeticError('nonconserving face')
    W = [sum(sparse.diags(arms[:,i,a]) @ B[i::3] for i in range(3)) @ X
         for a in range(3)]
    keys = [tri.tobytes() for tri in m.xyz]
    prior = cache[0] if cache else {}
    match = np.array([prior.get(key,-1) for key in keys])
    G = kernel(m,geometry(m),changed=match<0 if cache else None)
    if cache:
        same = np.flatnonzero(match>=0)
        for j in range(0,len(same),64):
            a = same[j:j+64]
            G[np.ix_(a,same)] = cache[1][np.ix_(match[a],match[same])]
    if cache is not None:
        cache[:] = [dict(zip(keys,range(len(keys)))),G]
    # Aligned near-coincident planes require a singularity-resolved mutual integral.
    sep = m.xyz[:n]-m.xyz[n:2*n]
    ix = np.flatnonzero(np.max(abs(sep-sep[:,:1]),axis=(1,2))<1e-14)
    aligned = replace(m,xyz=m.xyz[ix],thickness=np.linalg.norm(sep[ix,0],axis=1))
    G[ix,ix+n] = G[ix+n,ix] = _volume_self(aligned,geometry(aligned),surfaces=True)
    # Local half-space boundary condition per exterior face.
    rho = m.sheet*m.thickness
    weights = np.sqrt(np.pi*MU*rho)/area
    weights[[name.startswith('launch') for name in m.nets]] = 0.
    if project is not None:
        return project(W,G,weights,match)
    L = 1e-7*sum((w.T @ G) @ w for w in W)
    R = sum(w.T @ sparse.diags(weights) @ w for w in W).toarray()
    linalg.cholesky(L)
    return R,L,W,weights,parent


def sweep(model,p,frequencies=F,*,direct=False):
    from loss8 import resistance
    if p not in (1,2) or not len(frequencies):
        raise ValueError('expected one drive and at most one 50 ohm load')
    R,L,W,weights,parent = model
    voltages = []
    losses = []
    if not direct:
        # L is definite even for lossless launches. No resistance floor.
        rates,V = linalg.eigh(R[p:,p:],L[p:,p:])
        if rates.min() < -1e-10*rates.max():
            raise ArithmeticError('negative loss mode')
        link_r,link_l = V.T @ R[p:,:p],V.T @ L[p:,:p]
    for f in frequencies:
        if not min(F)<=f<=max(F):
            raise ValueError('frequency outside band')
        a,b = (1+1j)*np.sqrt(f),2j*np.pi*f
        if direct:
            Z = a*R+b*L
            Y = -linalg.solve(Z[p:,p:],Z[p:,:p],assume_a='sym')
        else:
            factors = -(a*link_r+b*link_l)/(a*rates[:,None]+b)
            Y = V @ factors.real+1j*(V @ factors.imag)
        port = (a*R[:p]+b*L[:p]) @ np.vstack((np.eye(p),Y))
        drive = np.ones(p,complex)
        if p==2:
            drive[1] = -port[1,0]/(50+port[1,1])
        amps = np.r_[drive,Y @ drive]
        watts = weights*np.sqrt(f)*sum(abs(w @ amps)**2 for w in W)
        losses.append(np.bincount(parent,weights=watts))
        voltages.append(port @ drive)
    v = np.array(voltages).T
    heat = np.array(losses).T
    np.testing.assert_allclose(heat.sum(axis=0),resistance(v),rtol=1e-7)
    return v,heat


def ladder(mesh,drives,levels=9,count=22,grant=8192<<20,*,baseline=None):
    """Nested refinement. Freeze a low-cost estimate before the last steps."""
    from loss8 import resistance
    if type(levels)!=int or type(count)!=int or levels<1 or count<1:
        raise ValueError('invalid mesh policy')
    rows,cache = [],[]
    start = perf_counter()
    for j in range(levels):
        try:
            model = system(mesh,drives,grant,cache=cache)
        except MemoryError:
            if not rows:
                raise
            rows[-1]['limited'] = True
            break
        t = perf_counter()
        v,heat = sweep(model,len(drives))
        elapsed = perf_counter()-t
        R = resistance(v)
        step = relative(np.array(rows[-1]['R']),R) if rows else None
        rows.append(dict(faces=len(model[-1]),modes=len(model[0])-len(drives),
                         R=R.tolist(),X=v[0].imag.tolist(),step=step,
                         sweep=elapsed,seconds=perf_counter()-start))
        del model
        if baseline is not None and len(rows)>=2 and screen(baseline,rows)[0]:
            break
        if j+1<levels:
            score = np.max(heat/R,axis=1)
            marked = np.argsort(-score,kind='stable')[:count]
            mesh = mesh.refine(marked)
    return rows


def solve(r,span=.7,**options):
    start = perf_counter()
    mesh,d = mesh_route(r,span)
    prep = perf_counter()-start
    rows = ladder(mesh,d,**options)
    for row in rows:
        row['seconds'] += prep
    return rows


def rank_edit(baseline,r,span=.7):
    """Return -1 for lower loss, +1 for higher loss, 0 to defer to full analysis."""
    if len(baseline)<3:
        raise ValueError('prepare the baseline with solve(r,levels=3)')
    rows = solve(r,span,levels=3,baseline=baseline)
    if rows[-1].get('limited'):
        return 0,rows
    return screen(baseline,rows)[0],rows


def study(root):
    import json
    for k in CASES:
        for name,builder in [('base',route),('edit',variant)]:
            path = root/k/(name+'.json')
            rows = solve(builder(k))
            path.write_text(json.dumps(rows,indent=2))
            print(k,name,rows[-1]['faces'],round(rows[-1]['seconds'],2),
                  [round(row['R'][-1]*1000,1) for row in rows],flush=True)


def foil_pair():
    """Full end contacts on the separate M8b volume-filament benchmark."""
    from mesh2 import build,Copper,Contact
    from shapely.geometry import LineString
    bars = [Copper(str(i),i*.406e-3,box(0,-.4e-3,.004,.4e-3),18e-6)
            for i in range(2)]
    contacts = [Contact(b.net+str(j),b.net,b.z,LineString([(x,-.4e-3),(x,.4e-3)]))
                for b in bars for j,x in enumerate((0.,.004))]
    return build(bars,contacts,span=.4e-3),[[('00','01'),('11','10')]]


def diagnostics(root):
    import json
    from loss8 import resistance,tapered
    from routes8 import reference
    controls = root.parent/'.loss8'
    for k in CASES:
        original,edit = route(k),variant(k)
        sim = dict(slow=original.buck,window=8.,loss_band=1e9)
        def read(path,r,step):
            v,wall = reference(path,r,step,**sim)
            return dict(R=resistance(v).tolist(),X=v[0].imag.tolist(),
                        taper=resistance(tapered(path,len(v))).tolist(),seconds=wall)
        d = dict(fine=read(controls/'fine'/k,original,.1),
                 base=read(controls/k,original,.2),edit=read(root/k,edit,.2))
        (root/k/'ems.json').write_text(json.dumps(d,indent=2))
        print(k,np.round(np.array(d['edit']['R'])/d['base']['R']-1,3),flush=True)


def bridge_seed(root):
    """Independently remesh both members of the C1 edit at a finer starting span."""
    import json
    a,b = (solve(make('buck_c1'),.6) for make in (route,variant))
    if min(len(a),len(b))!=9:
        raise MemoryError('incomplete C1 control')
    print('C1 remeshed delta',np.array(b[-1]['R'])-a[-1]['R'])
    (root/'buck_c1'/'seed.json').write_text(json.dumps(dict(base=a,edit=b),indent=2))


def bridge(root):
    """Check the disputed bridge edit at the same fine resolution as the baseline."""
    import json
    from routes8 import run,reference
    from loss8 import resistance,tapered
    key = 'buck_c1'
    path = root/'fine'/key
    original = root.parent/'.loss8'/'fine'/key
    sim = dict(window=8.,slow=True,loss_band=1e9)
    if not path.exists():
        run(path,variant(key),.1,**sim)
    a,_ = reference(original,route(key),.1,**sim)
    b,_ = reference(path,variant(key),.1,**sim)
    base,edit = resistance(a),resistance(b)
    delta = resistance(tapered(path,1))-resistance(tapered(original,1))
    data = dict(R=edit.tolist(),delta=(edit-base).tolist(),taper=delta.tolist())
    print('C1 fine relative change',(edit-base)/base,'tapered delta',delta)
    (root/key/'bridge.json').write_text(json.dumps(data))


def check(root):
    """Independent frequency-by-frequency complex factorization on each starting mesh."""
    import json
    for k in CASES:
        m,d = mesh_route(route(k),.7)
        s = system(m,d)
        a,h = sweep(s,len(d))
        b,g = sweep(s,len(d),direct=True)
        np.testing.assert_allclose(h,g,rtol=1e-6,atol=1e-13)
        np.testing.assert_allclose(a,b,rtol=1e-8)
        print(k,relative(a[0].real,b[0].real))
    rows = ladder(*foil_pair(),levels=8)
    (root/'pair.json').write_text(json.dumps(rows,indent=2))
    print('foil pair',rows[-1])


def timing(root):
    """Cold mesh builds, warm imports. Compare cheap levels to a full ladder."""
    import json
    solve(route('plane'),levels=1)
    for k in CASES:
        path = root/k
        timings = {}
        for name,make in [('base',route),('edit',variant)]:
            r = make(k)
            original = json.loads((path/(name+'.json')).read_text())
            runs = [solve(r,levels=3) for _ in range(3)]
            full = solve(r)
            for first,second in zip(original,full):
                np.testing.assert_allclose(first['R'],second['R'],rtol=1e-7)
            if len(full)!=9:
                raise MemoryError('incomplete reference ladder')
            (path/(name+'.json')).write_text(json.dumps(full,indent=2))
            timings['full' if name=='base' else 'full_edit'] = full[-1]['seconds']
            for run in runs:
                np.testing.assert_allclose([x['R'] for x in run],
                                           [x['R'] for x in original[:3]],rtol=1e-7)
            timings[name] = [[row['seconds'] for row in run] for run in runs]
        (path/'timing.json').write_text(json.dumps(timings,indent=2))
        print(k,timings['full'],np.median(timings['base'],axis=0),flush=True)


def screen(before,after,margin=.04):
    """Rank a change only when two successive meshes separate across the band.

    The margin is a screening heuristic per candidate, not a certified bound.
    One baseline can serve many edits. An unresolved result retains both.
    """
    if not 0<margin<1 or min(len(before),len(after))<2:
        raise ValueError('two estimates and a fractional margin required')
    previous = 0
    for i,(left,right) in enumerate(zip(before[:3],after[:3]),1):
        x,y = (np.asarray(row['R']) for row in (left,right))
        if x.shape!=F.shape or y.shape!=F.shape or not np.isfinite([x,y]).all() or min(x.min(),y.min())<=0:
            raise ValueError('invalid loss estimate')
        direction = 0
        if np.all(x*(1+margin)<y*(1-margin)):
            direction = 1
        elif np.all(y*(1+margin)<x*(1-margin)):
            direction = -1
        if direction and previous==direction:
            return direction,i
        previous = direction
    return 0,i


def replay(root):
    """Time the actual early exit with a reused baseline and perturb the seed."""
    import json
    for k in CASES:
        case = root/k
        reference = json.loads((case/'base.json').read_text())
        changed = variant(k)
        trials = [rank_edit(reference,changed) for _ in range(3)]
        answer = screen(reference,json.loads((case/'edit.json').read_text()))
        if any((decision,len(rows))!=answer for decision,rows in trials):
            raise ArithmeticError('screen replay changed decision')
        seed = solve(route(k),.6,levels=3)
        other,mesh = rank_edit(seed,changed,.6)
        data = dict(answer=answer[0],alternate=other,alternate_levels=len(mesh),
                    seconds=[rows[-1]['seconds'] for _,rows in trials])
        (case/'replay.json').write_text(json.dumps(data))
        print(k,data,flush=True)


def report(root):
    import csv,json
    def read(path):
        return json.loads(path.read_text())
    results = []
    for k in CASES:
        folder = root/k
        a,b = [read(folder/(name+'.json')) for name in ('base','edit')]
        em = read(folder/'ems.json')
        clock = read(folder/'timing.json')
        live = read(folder/'replay.json')
        extra = read(folder/'bridge.json') if k=='buck_c1' else None
        full = np.array(a[-1]['R'])
        changed = np.array(b[-1]['R'])
        coarse = np.array(em['base']['R'])
        fine = np.array(em['fine']['R'])
        edited = np.array(em['edit']['R'])
        delta = changed-full
        target = edited-coarse
        # Differences share a grid and launch. Compare against paired taper changes.
        tail = np.array(em['edit']['taper'])-em['base']['taper']
        shift = max(row['step'] for row in a[-2:]+b[-2:])
        complete = all(len(x)==9 and not x[-1].get('limited') for x in (a,b))
        stable = complete and shift<=.04
        ref_grid = relative(coarse,fine)
        err = relative(full,fine)
        signs = []
        decision,depth = screen(a,b)
        if live['answer']!=decision:
            raise ValueError('screen history mismatch')
        for j,f in enumerate(F):
            def difference(level):
                return b[level]['R'][j]-a[level]['R'][j]
            drift = max(abs(difference(i)-delta[j]) for i in (-2,-3))
            resolved = (abs(delta[j])>drift and abs(target[j])>abs(tail[j]-target[j])
                        and min(abs(delta[j]/full[j]),abs(target[j]/coarse[j]))>.01)
            row = dict(route=k,Hz=int(f),base_ohm=full[j],edit_ohm=changed[j],
                       fine_edit_ems_ohm=extra['R'][j] if extra else '',
                       fine_delta_ems_ohm=extra['delta'][j] if extra else '',
                       fine_taper_delta_ohm=extra['taper'][j] if extra else '',
                       screen=decision,screen_levels=depth,
                       screen_edit_s=np.median(live['seconds']),alternate=live['alternate'],
                       full_edit_s=clock['full_edit'],
                       fine_ems_ohm=fine[j],base_ems_ohm=coarse[j],edit_ems_ohm=edited[j],
                       X_ohm=a[-1]['X'][j],fine_ems_X_ohm=em['fine']['X'][j],
                       error=abs(full[j]/fine[j]-1),edit_error=abs(changed[j]/edited[j]-1),
                       ems_grid=abs(coarse[j]/fine[j]-1),last_two_max=shift,stable=stable,
                       delta_ohm=delta[j],ems_delta_ohm=target[j],taper_delta_ohm=tail[j],
                       drift_ohm=drift,resolved=resolved,same_direction=delta[j]*target[j]>0,
                       faces=a[-1]['faces'],edit_faces=b[-1]['faces'],
                       base_step=a[-1]['step'],edit_step=b[-1]['step'],
                       penultimate_ohm=a[-2]['R'][j],edit_penultimate_ohm=b[-2]['R'][j],
                       full_s=clock['full'],ems_s=em['base']['seconds'])
            for i in (0,1,2):
                row['level'+str(i)+'_delta_ohm'] = difference(i)
                row['level'+str(i)+'_s'] = np.median(clock['base'],axis=0)[i]
                row['level'+str(i)+'_edit_s'] = np.median(clock['edit'],axis=0)[i]
            signs.append([d*target[j]>0 for d in (difference(0),difference(1),difference(2),delta[j])])
            results.append(row)
        print(k,len(a),len(b),np.round([err,ref_grid,shift],4),
              np.round([delta[-1]*1e3,target[-1]*1e3],2),np.sum(signs,axis=0))
    with (root/'buck-m8b2.csv').open('w',newline='') as out:
        writer = csv.DictWriter(out,fieldnames=list(results[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    actions = {fn.__name__:fn for fn in (launch,study,diagnostics,bridge,bridge_seed,
                                         check,timing,replay,report)}
    parser.add_argument('action',choices=actions)
    parser.add_argument('root',type=Path)
    opts = parser.parse_args()
    actions[opts.action](opts.root)
