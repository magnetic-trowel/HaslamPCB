# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M4.6 differential tests against branch equations and prior adaptive controls."""
from dataclasses import replace
from itertools import combinations
from time import perf_counter
from bench4 import peak
import numpy as np
from shapely.geometry import box
from shapely import affinity
from broadband import BAND,GRANT
from cases45 import CASES
from coupons2 import transition,over_plane,notched_plane,tee
from design45 import Engine,front,search
from mesh2 import Contact,build,topology
from network46 import Passive,solve
from prism import extrude
from qualify45 import read_control,oracle,audit
from thermal46 import HeatEngine,prism_sources,audited_front


def reference(args,hz):
    """Unit port drives. Direct constrained solve, no eigenmodes."""
    R,L,D,P,_,_ = args
    A = np.block([[R+2j*np.pi*hz*L,-D.T],[D,np.zeros((len(D),len(D)))]])
    rhs = np.vstack((np.zeros((len(R),P.shape[1])),P))
    y = np.linalg.solve(A,rhs)
    return P.T @ y[len(R):],y[:len(R)]


def integrate(mesh,d,i):
    """Independent physical quadrature at edge midpoints and depth Gauss nodes."""
    B,_,_ = topology(mesh)
    n = len(mesh.xyz)
    cut = d*B.shape[1]
    flux = (B @ i[:cut].reshape(d,-1).T).T.reshape(d,n,3)
    z = np.zeros((d+1,n),complex)
    z[1:d,np.asarray(mesh.pads)<0] = i[cut:].reshape(d-1,-1)
    a,b,c = mesh.xyz.transpose(1,0,2)
    area = np.linalg.norm(np.cross(b-a,c-a),axis=1)/2
    power = np.zeros((d,n))
    for point in ((a+b)/2,(b+c)/2,(a+c)/2):
        j = flux[:,:,None,:] @ ((point[:,None]-mesh.xyz)/2)
        power += (abs(j)**2).sum(axis=(2,3))/3
    for u in (.5-.5/np.sqrt(3),.5+.5/np.sqrt(3)):
        power += abs(((1-u)*z[:-1]+u*z[1:])*mesh.thickness/d)**2/2
    return (power*mesh.sheet*d/area).ravel()


def coupons():
    rng = np.random.default_rng(4601)
    pair = [[('T0','T1'),('P1','P0')]]
    for angle in [None,*rng.uniform(-50,50,3)]:
        yield str(angle),over_plane(angle),pair
    yield 'notch',notched_plane(),pair
    cu,pins = over_plane(33)
    cu = [replace(a,shape=affinity.rotate(a.shape,37,origin=(0,0))) for a in cu]
    pins = [replace(a,shape=affinity.rotate(a.shape,37,origin=(0,0))) for a in pins]
    yield 'diagonal',(cu,pins),pair
    cu,pins = over_plane()
    island = box(.002,-.001,.004,.001).difference(box(.0024,-.0006,.0036,.0006))
    cu[1] = replace(cu[1],shape=cu[1].shape.difference(island))
    yield 'floating island',(cu,pins),pair
    cu,pins = over_plane()
    for x in (.0008,.0052):
        gap = box(x-.0005,-.0005,x+.0005,.0005).difference(box(x-.0003,-.0003,x+.0003,.0003))
        gap = gap.difference(box(x-.00006,-.001,x+.00006,.001)).difference(
            box(0,-.00006,.006,.00006))
        cu[1] = replace(cu[1],shape=cu[1].shape.difference(gap))
    pads = [Contact('P'+str(k),'P',0.,box(x-.00018,-.00018,x+.00018,.00018))
            for k,x in enumerate((.0008,.0052))]
    yield 'relief',(cu,pins[:2]+pads),pair
    for width in rng.uniform(.00006,.0002,2):
        cu,pins = over_plane()
        cut = box(.002,-.001,.004,-width/2).union(box(.002,width/2,.004,.001))
        cu[0] = replace(cu[0],shape=cu[0].shape.difference(cut))
        yield 'neck'+str(width), (cu,pins),pair
    cu,pins,vias = transition(8)
    yield 'via',(cu,pins,vias),[[('A0','A1')]]
    yield 'array',(cu,pins,[replace(vias[0],xy=(0.,y),radius=.0001)
                            for y in (-.00022,.00022)]),[[('A0','A1')]]


def check_mesh(fixture,pairs,rank=None):
    m = build(*fixture,span=.0012)
    assembly = extrude(m,pairs,3,band=BAND,grant=GRANT,assembly=True)
    cells = prism_sources(assembly,12)
    errors = []
    for hz in (0.,5e5,8.3e6,71e6,375e6,990e6):
        z,j = reference(assembly[0],hz)
        direct = integrate(m,3,j[:,0])
        np.testing.assert_allclose(direct.sum(),z[0,0].real,rtol=1e-8)
        estimate = cells.ac(hz,[1.])
        errors.append(abs(direct-estimate).sum()/direct.sum())
        if rank is not None:
            for values,power in zip(rank,(direct,estimate)):
                values.append([power.sum(),max(power/cells.volume)])
    if max(errors)>.01:
        raise ArithmeticError(errors)
    return max(errors)


def board():
    cu,p = tee(False)
    other = replace(cu[0],net='P',z=.0004)
    ret = [replace(x,name='P'+x.name[1:],net='P',z=.0004) for x in p]
    # Asymmetric return clearance next to one capacitor.
    other = replace(other,shape=other.shape.difference(box(.0034,.0007,.0038,.0013)))
    mesh = build([*cu,other],p+ret,span=.0013)
    drives = [[('T0','T'+k),('P'+k,'P0')] for k in ('1','2')]
    return mesh,extrude(mesh,drives,3,band=BAND,grant=GRANT,assembly=True)


PINS = (('bus','p1'),('bus','p2'))
DRIVE = ('bus','0')


def bank(c,r):
    package = Passive('mount','mount',(('p1','a'),('p2','b')),((.001,0),(0,.002)),
                      ((6e-10,2e-10),(2e-10,9e-10)),((0,0),(0,0)),BAND)
    return [package]+[Passive(name,node,((node,'0'),),((ri,),),((3e-10,),),((1/ci,),),
                              BAND,((4e-9,((.003,),)),),.002)
                      for name,node,ci,ri in zip(('C1','C2'),'ab',c,r)]


def check_banks():
    mesh,assembly = board()
    model = prism_sources(assembly,12)
    _,heat = HeatEngine().solve(CASES['offset'],'final',15.)
    bins = np.array([1,2,5,25,96,225,586,1345])
    hz = heat.harmonic_Hz[bins]
    amps = heat.bank_A[bins]
    controls = [reference(assembly[0],f) for f in hz]
    rng = np.random.default_rng(4602)
    ref,fast = {},{}
    err = []
    choices = [(rng.uniform(2,20,2)*1e-6,rng.uniform(.002,.014,2)) for _ in range(12)]
    choices += [(c[::-1],r[::-1]) for c,r in choices]+[(choices[0][0]*1.00001,choices[0][1])]
    for temp in (20.,90.):
        for k,(c,r) in enumerate(choices):
            s = 2j*np.pi*hz
            esr = (1+.002*(temp-20))*(r[:,None]+.003*s/(s+2.5e8))
            cap = esr+3e-10*s+1/(c[:,None]*s)
            expected = np.zeros(len(model.xyz))
            losses = np.zeros(3)
            currents = []
            for j,(z,J) in enumerate(controls):
                mount = np.diag([.001,.002])+s[j]*1e-10*np.array([[6,2],[2,9]])
                v = z+mount+np.diag(cap[:,j])
                ratio = (v[1,1]-v[0,1])/(v[0,0]+v[1,1]-v[0,1]-v[1,0])
                i = amps[j]*np.array([ratio,1-ratio])
                currents.append(i)
                expected += integrate(mesh,3,J @ i)
                losses += np.r_[np.vdot(i,mount @ i).real,abs(i)**2*esr[:,j].real]
            run = solve(model,PINS,bank(c,r),DRIVE,hz,amps,temperatures=dict(C1=temp,C2=temp))
            parts = np.array([run.watts[key].sum() for key in ('mount','C1','C2')])
            err.extend([abs(run.copper-expected).sum()/expected.sum(),
                        max(abs(parts/losses-1)),np.max(abs(run.amps['copper']-currents))])
            ref[k] = [expected.sum()+losses.sum(),max(losses[1:])]
            fast[k] = [run.copper.sum()+parts.sum(),max(parts[1:])]
        for keys in [list(ref),*combinations(ref,2)]:
            if front({k:fast[k] for k in keys})!=oracle({k:ref[k] for k in keys}):
                raise ArithmeticError(("bank front mismatch",keys))
        print('bank',temp,front(fast),max(err),flush=True)
    if not max(err)<.001:
        raise ArithmeticError(err)


def benchmark(paths):
    control = read_control(*paths)
    lines = (11.,13.,15.)
    for cls in (Engine,HeatEngine):
        cls().score(CASES['nominal'],'screen')
    times = {Engine:[],HeatEngine:[]}
    worst = np.zeros(5)
    spectral = 0.
    for k in range(3):
        for cls in list(times)[::1 if k%2==0 else -1]:
            t = perf_counter()
            run = search(CASES,lines,engine=cls())
            times[cls].append(perf_counter()-t)
            exact = {i:np.max([control[i,v]['values'] for v in lines],axis=0) for i in CASES}
            audit(exact,run)
            if cls is HeatEngine:
                for i,levels in run['records'].items():
                    for rows in levels.values():
                        for v,row in rows.items():
                            y = np.asarray(row['values'])
                            worst = np.maximum(worst,abs(y/control[i,v]['values']-1))
                            spectral = max(spectral,abs(row['spectral_residual_W'])/y[2])
    for cls,v in times.items():
        print(cls.__name__,v,flush=True)
    print('front',run['front'],'relative errors',worst,'spectral',spectral,'MiB',peak()/2**20)
    if not (max(worst)<.01 and spectral<.01 and
            np.median(times[HeatEngine])<2*np.median(times[Engine])):
        raise ArithmeticError("M4.6 qualification failed")


def mesh_fronts():
    records = {}
    for name,fixture,pairs in coupons():
        records[name] = ([],[])
        print(name,check_mesh(fixture,pairs,records[name]),flush=True)
    # Compare like drives. Via transitions are a different electrical task.
    vias = {'via','array'}
    for group in (set(records)-vias,vias):
        for j in range(6):
            base,fast = [{k:records[k][i][j] for k in group} for i in range(2)]
            result = audited_front(fast,base,.001)
            if result['front']!=oracle(base) or not set(oracle(base))<=set(result['retained']):
                raise ArithmeticError(("mesh frontier",j,result,oracle(base)))
            print('mesh',j,front(fast),result['front'],len(result['retained']),flush=True)


if __name__=='__main__':
    import sys
    mesh_fronts()
    check_banks()
    benchmark(sys.argv[1:])
