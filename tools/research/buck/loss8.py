# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b thin-foil MQS loss control. SI except for route span in mm."""
from time import perf_counter
import numpy as np
from scipy import linalg, sparse
from prism import constraints, geometry
from routes8 import F, mesh_route, relative

MU = 4e-7*np.pi


def slab(f, sheet, thickness):
    """Power-normalized even and odd diffusion impedances per square."""
    if not np.isfinite([f,sheet,thickness]).all() or min(f,sheet,thickness)<=0:
        raise ValueError('positive frequency and foil parameters required')
    x = .5*np.sqrt(2j*np.pi*f*MU*thickness/sheet)
    return sheet*x/np.tanh(x), sheet*x*np.tanh(x)



def panel_field(points, triangles):
    """Exact integral of (target-source)/distance**3 over constant-current panels.

    The normal part is the signed solid angle. Integrate the tangential
    gradient of 1/r by parts along the three edges.
    """
    a,b,c = triangles.transpose(1,0,2)
    normal = np.cross(b-a,c-a)
    normal /= np.linalg.norm(normal,axis=1)[:,None]
    r = [points[:,None]-v for v in (a,b,c)]
    d = [np.linalg.norm(x,axis=2) for x in r]
    num = np.einsum('ijk,jk->ij',r[0],np.cross(b-a,c-a))
    den = d[0]*d[1]*d[2]
    field = np.zeros_like(r[0])
    for i,edge in enumerate((b-a,c-b,a-c)):
        j = (i+1)%3
        den += d[i-1]*np.einsum('ijk,ijk->ij',r[i],r[j])
        length = np.linalg.norm(edge,axis=1)
        line = 2*np.arctanh(length/(d[i]+d[j]))
        field += line[:,:,None]*np.cross(edge/length[:,None],normal)
    field += 2*np.arctan2(num,den)[:,:,None]*normal
    return field


def proximity(mesh,current,normal):
    """Difference of face currents, 2 n cross H. Coplanar principal value is zero."""
    center,_,_ = geometry(mesh)
    result = np.zeros((len(center),3,current[0].shape[1]))
    # Only fold, feed and other-layer interactions can drive odd diffusion.
    for axis in np.unique(np.round(normal,12),axis=0):
        ids = np.flatnonzero(np.all(np.round(normal,12)==axis,axis=1))
        parallel = abs(normal @ axis)>1-1e-10
        heights = np.round(center @ axis,14)
        for h in np.unique(heights[ids]):
            src = np.flatnonzero(~parallel | (heights!=h))
            if not len(src):
                continue
            W = [M[src] for M in current]
            longitudinal = sum(axis[i]*W[i] for i in range(3))
            target = ids[heights[ids]==h]
            for start in range(0,len(target),96):
                t = target[start:start+96]
                field = panel_field(center[t],mesh.xyz[src])/(2*np.pi)
                dot = field @ axis
                for i in range(3):
                    result[t,i] = dot @ W[i]-field[:,:,i] @ longitudinal
    return result


def surface_energy(mesh,normal,W,H,area,cache):
    """External inductance of the two limiting face currents."""
    from dataclasses import replace
    from field2 import kernel,_volume_self
    n = len(area)
    shift = normal[:,None,:]*mesh.thickness[:,None,None]/2
    skins = replace(mesh,xyz=np.concatenate([mesh.xyz+shift,mesh.xyz-shift]))
    keys = [tri.tobytes() for tri in skins.xyz]
    changed = None
    if cache:
        prior,old = cache
        keep = np.array([prior.get(key,-1) for key in keys])
        changed = keep<0
    G = kernel(skins,geometry(skins),changed=changed)
    if cache:
        ix = np.flatnonzero(~changed)
        for start in range(0,len(ix),64):
            a = ix[start:start+64]
            G[np.ix_(a,ix)] = old[np.ix_(keep[a],keep[ix])]
    if cache is not None:
        cache[:] = [dict(zip(keys,range(2*n))),G]
    i = np.arange(n)
    G[i,i+n] = G[i+n,i] = _volume_self(mesh,geometry(mesh),surfaces=True)
    energy = 0.
    for a in range(3):
        total = W[a].toarray()
        diff = H[:,a] if H is not None else 0.
        J = np.vstack((total+diff,total-diff))*np.tile(area/2,2)[:,None]
        energy += J.T @ (G @ J)
    return energy*1e-7


def assemble(mesh, drives, band, grant=1800<<20, *, odd=True, barrels=True, cache=None):
    from diffusion import cycle_basis
    from integrals import reserve
    B,D,P,normal,arms,_,area,_,_ = constraints(mesh,drives,1,band,grant)
    reserve(grant,(64<<20)+352*D.shape[1]**2+160*len(area)**2)
    A,N = cycle_basis(D,P)
    X = sparse.hstack((sparse.csr_matrix(A),N),format='csr')
    # The RT0 current is exactly constant where the face divergence vanishes.
    if ((B[::3]+B[1::3]+B[2::3]) @ X).nnz:
        raise ValueError('requires edge contacts')
    W = [sum(sparse.diags(arms[:,i,a]/area) @ B[i::3]
             for i in range(3)) @ X for a in range(3)]
    H = proximity(mesh,W,normal) if odd else None
    external = surface_energy(mesh,normal,W,H,area,cache)
    copper = np.array([not name.startswith('launch') for name in mesh.nets])
    if not barrels:
        copper &= abs(normal[:,2])>.99
    terms = []
    for sheet,t in np.unique(np.stack((mesh.sheet,mesh.thickness),axis=1)[copper],axis=0):
        mask = copper & (mesh.sheet==sheet) & (mesh.thickness==t)
        even = sum(w.T @ sparse.diags(mask*area) @ w for w in W).toarray()
        diff = 0.
        if odd:
            U = (H[mask]*np.sqrt(area[mask,None,None])).reshape(-1,X.shape[1])
            diff = U.T @ U
        terms.append((sheet,t,even,diff,mask))
    linalg.cholesky(external)
    return external,terms,len(drives),W,H,area,band


def impedance(system, f, *, currents=False):
    external,terms,p,_,_,_,band = system
    if f>band:
        raise ValueError('outside assembly band')
    Z = 2j*np.pi*f*external
    for sheet,t,even,diff,_ in terms:
        a,b = slab(f,sheet,t)
        Z += a*even+b*diff
    Y = linalg.solve(Z[p:,p:],Z[p:,:p],assume_a='sym')
    z = Z[:p,:p]-Z[:p,p:] @ Y
    if currents:
        return z,np.vstack((np.eye(p),-Y))
    return z


def sweep(system, frequencies):
    """Drive port zero at 1 A RMS. Return loaded voltage and face losses in W."""
    _,terms,p,W,H,area,_ = system
    V = np.empty((p,len(frequencies)),complex)
    heat = np.zeros((len(area),len(frequencies)))
    for i,f in enumerate(frequencies):
        z,Y = impedance(system,f,currents=True)
        drive = np.ones(p,complex)
        if p==2:
            drive[1] = -z[1,0]/(50+z[1,1])
        elif p!=1:
            raise ValueError('expected one drive and at most one receiver')
        V[:,i] = z @ drive
        current = Y @ drive
        even = sum(abs(w @ current)**2 for w in W)
        diff = np.zeros_like(area) if H is None else np.sum(abs(H @ current)**2,axis=1)
        for sheet,t,_,_,mask in terms:
            a,b = slab(f,sheet,t)
            heat[mask,i] = area[mask]*(a.real*even[mask]+b.real*diff[mask])
    np.testing.assert_allclose(heat.sum(axis=0),resistance(V),rtol=1e-7,atol=1e-12)
    return V,heat


def solve(r, span, frequencies=F, **options):
    start = perf_counter()
    m,drives = mesh_route(r,span)
    v,_ = sweep(assemble(m,drives,max(frequencies),**options),frequencies)
    return v,dict(span=span,faces=len(m.xyz),seconds=perf_counter()-start)

def resistance(z):
    """Remove the power delivered to the 50 ohm receiver, referred to unit input."""
    r = z[0].real.copy()
    if len(z)==2:
        r -= abs(z[1])**2/50
    if not np.isfinite(r).all() or min(r)<=0:
        raise ArithmeticError('nonpositive dissipated power')
    return r


def launch(root,step=.2,jobs=1):
    """Generate independent FDTD traces. Concurrent jobs are for refinement only."""
    from concurrent.futures import ThreadPoolExecutor
    from routes8 import route,run,CASES
    def simulate(k):
        r = route(k)
        run(root/k,r,step,window=8.,slow=r.buck,loss_band=1e9)
    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(simulate,CASES))


def adaptive(r, frequencies=F, *, span=.5, tolerance=.04, levels=12,
             grant=4096<<20, audit=False):
    """Conforming local subdivision by worst normalized dissipation over the band.

    An audit takes one additional step after freezing the prediction.
    """
    if (not 0<tolerance<1 or type(levels)!=int or levels<1 or not 0<span<np.inf
            or np.ndim(frequencies)!=1 or not len(frequencies)
            or not np.isfinite(frequencies).all() or min(frequencies)<=0):
        raise ValueError('invalid refinement request')
    start = perf_counter()
    mesh,drives = mesh_route(r,span)
    return refine(mesh,drives,frequencies,tolerance,levels,grant,audit,start)


def refine(mesh,drives,frequencies,tolerance,levels,grant,audit,start):
    history = []
    stable = 0
    prediction = None
    cache = []
    for level in range(levels+int(audit)):
        try:
            v,heat = sweep(assemble(mesh,drives,max(frequencies),grant,cache=cache),frequencies)
        except (MemoryError,linalg.LinAlgError) as e:
            if not history:
                raise
            return prediction if prediction is not None else prev,history,type(e).__name__
        R = resistance(v)
        change = relative(resistance(prev),R) if history else None
        history.append(dict(faces=len(mesh.xyz),seconds=perf_counter()-start,
                            R=R.tolist(),change=change))
        if prediction is not None:
            return prediction,history,'stable' if change<=tolerance else 'unstable'
        stable = stable+1 if change is not None and change<=tolerance else 0
        if stable>=2 and level>=4:
            if not audit:
                return v,history,'stable'
            prediction = v
        elif level+1>=levels:
            return v,history,'limit'
        prev = v
        score = (heat/R).max(axis=1)
        order = np.argsort(-score,kind='stable')
        count = 1+np.searchsorted(np.cumsum(score[order]),.20*sum(score))
        marked = order[:min(40,max(12,count))]
        history[-1]['marked'] = marked.tolist()
        mesh = mesh.refine(marked)


def diffusion_control(cells):
    """Independent centered finite differences for H through the foil.

    Prescribe magnetic fields at the two surfaces. Recover complex power
    from one-sided, second order derivatives at the boundaries.
    """
    errors = []
    for thickness in (18e-6,20e-6):
        rho = 1.72e-8
        dz = thickness/cells
        for f in np.r_[5e5,1e7,F,3e9]:
            op = np.ones((3,cells-1),complex)
            op[1] = -2-2j*np.pi*f*MU*dz**2/rho
            H = np.zeros((cells+1,2),complex)
            H[0] = [-.5,.5]
            H[-1] = .5
            rhs = np.zeros_like(H[1:-1])
            rhs[0] -= H[0]
            rhs[-1] -= H[-1]
            H[1:-1] = linalg.solve_banded((1,1),op,rhs)
            def flux(y):
                return rho*y[0]*(3*y[0]-4*y[1]+y[2])/(2*dz)
            fd = flux(H)+flux(H[::-1])
            exact = np.array(slab(f,rho/thickness,thickness))
            errors.extend(abs(fd.real/exact.real-1))
            errors.extend(abs(fd/exact-1))
    return max(errors)


def predict(root,span,*,tight=False):
    """Freeze every prediction before reading any reference voltages."""
    import json
    from routes8 import route,CASES
    for k in CASES:
        (root/k).mkdir(parents=True,exist_ok=True)
        z,history,status = adaptive(route(k),span=span,audit=True,
                                    tolerance=.01 if tight else .04,levels=14 if tight else 12)
        result = dict(status=status,span=span,history=history,real=z.real.tolist(),
                      imag=z.imag.tolist(),frequencies=F.tolist())
        name = 'tight.json' if tight else 'model-'+str(span)+'.json'
        (root/k/name).write_text(json.dumps(result,indent=2))
        print(k,status,len(history),round(history[-1]['seconds'],2),flush=True)


def benchmark(root):
    """One sequential FDTD run per case and three warm adaptive solves."""
    import json
    from routes8 import route,run,reference,CASES
    solve(route('plane'),.65)
    for k in CASES:
        r = route(k)
        folder = root/'serial'/k
        sim = dict(window=8.,slow=r.buck,loss_band=1e9)
        if not r.buck:
            folder.mkdir(parents=True,exist_ok=True)
        elif not (folder/'seconds').exists():
            run(folder,r,.2,**sim)
        v,elapsed = reference(root/k,r,.2,**sim)
        if r.buck:
            check,elapsed = reference(folder,r,.2,**sim)
            np.testing.assert_allclose(check,v,rtol=1e-4,atol=1e-7)
        seconds = []
        saved = json.loads((root/k/'model-0.5.json').read_text())
        for _ in range(3):
            z,h,status = adaptive(r)
            seconds.append(h[-1]['seconds'])
            if status!='stable':
                raise ArithmeticError(status)
            np.testing.assert_allclose(z,np.array(saved['real'])+1j*np.array(saved['imag']))
        m,d = mesh_route(r,.5)
        for row in h[:-1]:
            m = m.refine(row['marked'])
        def variant(odd):
            system = assemble(m,d,max(F),4096<<20,odd=odd,barrels=False)
            return resistance(sweep(system,F)[0]).tolist()
        data = dict(openEMS=elapsed,adaptive=seconds,no_barrel=variant(True),
                    flat=variant(False))
        (folder/'bench.json').write_text(json.dumps(data,indent=2))
        print(k,data,flush=True)


def tapered(path,count):
    """Independent real sums on native time axes. Taper after the pulse ends."""
    def integrate(name):
        t,y = np.loadtxt(path/name,comments='%').T
        if t[-1]*.85<2.87e-9:
            raise ArithmeticError('pulse not captured')
        taper = (1+np.cos(np.pi*np.maximum(t/t[-1]-.85,0)/.15))/2
        theta = 2*np.pi*np.outer(F,t)
        return (t[1]-t[0])*np.sum((np.cos(theta)-1j*np.sin(theta))*y*taper,axis=1)
    return np.stack([integrate('v'+str(i)) for i in range(count)])/integrate('i0')


def volume_control(*, tight=False):
    """Parallel foil pair with full end electrodes, no artificial closing strip."""
    from diffusion import Bar,bars,reduce
    from mesh2 import Copper,Contact,build
    from shapely.geometry import box,LineString
    w,t,h,length = .8e-3,18e-6,.406e-3,.004
    conductors = [Bar(0,z,w,t) for z in (0.,h)]
    result = {}
    grids = () if tight else ((16,12),(32,24),(64,32),(96,40))
    for ny,nz in grids:
        # Eliminate the two reflection symmetries before diagonalization.
        args,_ = bars(conductors,length,[[1],[-1]],ny,nz,band=max(F),
                      grant=8192<<20,assembly=True)
        R,L,_,_,band,grant = args
        n = ny*nz//2
        block = L[:n].reshape(n,2,ny,nz)
        M = block[:,0]-block[:,1,:,::-1]
        M = (M[:,:ny//2]+M[:,ny//2:][:,::-1]).reshape(n,n)
        field = reduce(R[:n],M,np.ones((1,n)),np.ones((1,1)),band,grant)
        del args,R,L,block
        result[str(ny)+'x'+str(nz)] = field.ports.impedance(F)[:,0,0].real.tolist()
    sheets = [Copper(str(i),bar.z,box(0,-w/2,length,w/2),t)
              for i,bar in enumerate(conductors)]
    ends = [Contact(c.net+str(i),c.net,c.z,LineString([(x,-w/2),(x,w/2)]))
            for c in sheets for i,x in enumerate((0.,length))]
    m = build(sheets,ends,span=.4e-3)
    tol,levels = (.01,14) if tight else (.04,12)
    v,history,state = refine(m,[[('00','01'),('11','10')]],F,tol,levels,4096<<20,
                             True,perf_counter())
    result.update(resistance=resistance(v).tolist(),history=history,status=state)
    return result


def previous(key):
    import csv
    from pathlib import Path
    path = Path(__file__).resolve().parents[3]/'docs/research/physics/buck-m8b-routes.csv'
    with path.open() as f:
        rows = [d for d in csv.DictReader(f) if d['id']==key]
    def read(tag):
        z = [complex(float(d[tag+'_re_ohm']),float(d[tag+'_im_ohm'])) for d in rows]
        return np.array(z).reshape(-1,len(F))
    for group in np.array([float(d['Hz']) for d in rows]).reshape(-1,len(F)):
        np.testing.assert_equal(group,F)
    return resistance(read('peec')),read('fdtd')[0].real


def compare(root,key):
    import json
    from routes8 import reference,route
    r = route(key)
    def read(span,tight=False):
        name = 'tight.json' if tight else 'model-'+str(span)+'.json'
        record = json.loads((root/key/name).read_text())
        np.testing.assert_equal(record['frequencies'],F)
        if record['span']!=span:
            raise ValueError('stale model')
        v = np.array(record['real'])+1j*np.array(record['imag'])
        return v,record['history'],record['status']
    v,h,status = read(.5)
    alt,other_history,second = read(.65)
    strict,deep,deep_status = read(.5,True)
    sim = dict(window=8.,slow=r.buck,loss_band=1e9)
    coarse,cs = reference(root/key,r,.2,**sim)
    fine,fs = reference(root/'fine'/key,r,.1,**sim)
    check = tapered(root/'fine'/key,len(v))
    old,wide = previous(key)
    R,other,a,b,c = map(resistance,(v,alt,coarse,fine,check))
    stable = status=='stable'
    audited = status in ('stable','unstable')
    last = h[-2] if audited else h[-1]
    np.testing.assert_allclose(last['R'],R)
    for state,history in ((status,h),(second,other_history)):
        if state=='stable' and (len(history)<6 or
                max(row['change'] for row in history[-3:])>.04):
            raise ValueError('invalid refinement history')
    error = relative(R,b)
    grid = relative(a,b)
    tail = relative(c,b)
    seed = relative(other,R)
    gates = dict(model=stable and second=='stable' and seed<=.05,
                 strict=deep_status=='stable' and relative(resistance(strict),R)<=.05,
                 reference=grid<=.1 and tail<=.05,agreement=error<=.15)
    timings = root/'serial'/key/'bench.json'
    bench = json.loads(timings.read_text()) if timings.exists() else None
    print(key,*(round(100*x,2) for x in (relative(old,b),error,grid,tail,seed,
          h[-1]['change'],relative(v[0].imag,fine[0].imag),relative(resistance(strict),R))),
          round(last['seconds'],2),round(cs,2),round(fs,2),gates)
    for i,f in enumerate(F):
        yield dict(route=key,Hz=int(f),R_ohm=R[i],audit_ohm=h[-1]['R'][i] if audited else '',
                   reseed_ohm=other[i],openEMS_ohm=b[i],coarse_ohm=a[i],
                   tight_ohm=resistance(strict)[i],tight_status=deep_status,
                   tight_faces=deep[-2 if deep_status in ('stable','unstable') else -1]['faces'],
                   tapered_ohm=c[i],old_two_cell_ohm=old[i],prior_fdtd_drive_ohm=wide[i],
                   relative_error=abs(R[i]/b[i]-1),X_ohm=v[0,i].imag,
                   openEMS_X_ohm=fine[0,i].imag,levels=h.index(last)+1,faces=last['faces'],
                   adaptive_s=last['seconds'],audit_total_s=h[-1]['seconds'],
                   coarse_s=cs,fine_s=fs,status=status,reseed_status=second,
                   serial_adaptive_s=np.median(bench['adaptive']) if bench else '',
                   serial_coarse_s=bench['openEMS'] if bench else '',
                   ideal_barrel_ohm=bench['no_barrel'][i] if bench else '',
                   symmetric_ideal_barrel_ohm=bench['flat'][i] if bench else '',
                   **gates)


def report(root):
    import csv
    from routes8 import CASES
    records = [row for k in CASES for row in compare(root,k)]
    with (root/'buck-m8b-loss.csv').open('w',newline='') as f:
        table = csv.DictWriter(f,list(records[0]),lineterminator='\n')
        table.writeheader()
        table.writerows(records)


if __name__=='__main__':
    from pathlib import Path
    import argparse,json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['coarse','fine','controls','predict','report','bench','tight'])
    parser.add_argument('directory',type=Path)
    parser.add_argument('--jobs',type=int,default=1)
    opt = parser.parse_args()
    root = opt.directory
    root.mkdir(parents=True,exist_ok=True)
    if opt.action=='coarse':
        launch(root)
    elif opt.action=='fine':
        launch(root/'fine',.1,opt.jobs)
    elif opt.action=='tight':
        predict(root,.5,tight=True)
    elif opt.action=='bench':
        benchmark(root)
    elif opt.action=='predict':
        for span in (.5,.65):
            predict(root,span)
    elif opt.action=='controls':
        print({n:diffusion_control(n) for n in (128,256,512,1024,2048)})
        (root/'volume.json').write_text(json.dumps(volume_control(),indent=2))
        (root/'volume-tight.json').write_text(json.dumps(volume_control(tight=True),indent=2))
    else:
        report(root)
