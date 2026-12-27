# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent analytic and dense tests of the polygon PEEC operators."""
import math
import numpy as np
from scipy.integrate import dblquad
from shapely.geometry import Point,box,LineString
from haslam.physics import peec,surface_field as sf,surface_mesh as sm


def strip(length,width,thickness):
    # Integrate the longitudinal direction in closed form. Split the
    # residual transverse rectangle into two Duffy triangles at the pole.
    def integrand(v,u):
        total=0.
        for y,z in ((u,v*u),(v*u,u)):
            r=math.hypot(y*width,z*thickness)
            along=length*math.asinh(length/r)-math.hypot(length,r)+r
            total+=u*(1-y)*(1-z)*along
        return total
    return 8e-7*dblquad(integrand,0.,1.,lambda _:0.,lambda _:1.,epsabs=1e-13)[0]


def bus(span,angle=0):
    from shapely.affinity import rotate
    def turn(shape):
        return rotate(shape,angle,origin=(0.,0.))
    copper=[sm.Copper('bus',0,turn(box(0,0,.004,.001)))]
    ends=[sm.Contact(k,'bus',0,turn(LineString([(x,0),(x,.001)]))) for k,x in (('a',0),('b',.004))]
    return sm.build(copper,ends,span=span)


def check(span):
    mesh=bus(span)
    g=peec.Green(mesh,span*.26,1.,1<<30)
    model=peec.Coupled(mesh,g,{})
    freq=10.
    z,_=model.solve(freq,[{'a':1,'b':-1}])
    r=z[0,0].real
    l=z[0,0].imag/(2*math.pi*freq)
    disk=sm.build([sm.Copper('d',0,Point(0,0).buffer(.002,quad_segs=32))],span=span)
    op=peec.Green(disk,.26*span,1.,1<<30)
    cap,_=peec.capacitance(disk,op,'d')
    return dict(span=span,faces=len(mesh.xyz),R=r/(4*1.72e-8/35e-6)-1,
                L=l/strip(.004,.001,35e-6)-1,C=cap['d']/(8*8.8541878128e-12*.002)-1)


def dense(span):
    # Direct branch-space KKT, independently assembled with dense surface
    # integration, no far grid, projection, Krylov solve or charge fit.
    mesh=bus(span)
    B,D,_=sm.topology(mesh)
    geo=sf.geometry(mesh)
    c,a,_=geo
    arms=(c[:,None]-mesh.xyz)/2
    var=np.sum(arms*arms,axis=(1,2))/12
    g=sf.kernel(mesh,geo)
    m=sf._volume(mesh,geo,g)
    L=sf._flux(B,m,arms,var)
    hz=500000.
    rho=mesh.sheet*mesh.thickness
    R=sf._mass(B,arms,var,sf.skin_ratio(mesh.thickness,rho,hz).real*mesh.sheet/a).toarray()
    active=D.toarray()[:-1]
    Z=R+2j*math.pi*hz*L
    rhs=np.zeros(len(Z)+len(active))
    rhs[len(Z):len(Z)+2]=[1,-1]
    x=np.linalg.solve(np.block([[Z,-active.T],[active,np.zeros((len(active),)*2)]]),rhs)
    ref=x[len(Z)]-x[len(Z)+1]
    op=peec.Green(mesh,span*.26,1.,1<<30)
    z,sol=peec.Coupled(mesh,op,{}).solve(hz,[{'a':1,'b':-1}])
    return dict(Z_error=abs(z[0,0]/ref-1),current_error=np.linalg.norm(sol[0][1]-x[:len(Z)])/np.linalg.norm(x[:len(Z)]))


if __name__=='__main__':
    for step in (.0008,.0004,.0002,.0001):
        print(check(step),flush=True)
    print(dense(.0004))

def coupon(name,span):
    from shapely.affinity import rotate
    copper=[]
    ends=[]
    holes=[]
    def sheet(net,z,g,start,stop):
        copper.append(sm.Copper(net,z,g))
        for a,line in ((net+'+',start),(net+'-',stop)):
            if line is not None:
                ends.append(sm.Contact(a,net,z,LineString(line)))
    lo,hi=-.00025,.00025
    x=.0015
    if name=="via":
        sheet('p',0,box(-x,-.0004,.0004,.0004),[(-x,-.0004),(-x,.0004)],None)
        sheet('p',.0005,box(-.0004,-.0004,x,.0004),None,[(x,-.0004),(x,.0004)])
        holes=[sm.Barrel('p',(0.,0.),0,.0005,.000145,sides=12)]
    else:
        sheet('p',0,box(-x,lo,x,hi),[(-x,lo),(-x,hi)],[(x,lo),(x,hi)])
        if name=='pair':
            sheet('q',0,box(-x,.0005,x,.001),[(-x,.0005),(-x,.001)],[(x,.0005),(x,.001)])
        else:
            g=box(-x,-.001,x,.001)
            if name=="slot":
                g=g.difference(rotate(box(-.0001,-.0008,.0001,.0008),33,origin=(0.,0.)))
            sheet('q',.0005,g,[(-x,-.001),(-x,.001)],[(x,-.001),(x,.001)])
    return sm.build(copper,ends,holes,span=span)


def reference(mesh,hz):
    # Eliminate KCL constraints by an orthonormal null space. No
    # accelerated kernel or projected iterative solve in this path.
    from scipy.linalg import null_space
    B,D,_=sm.topology(mesh)
    c,a,n=geo=sf.geometry(mesh)
    arms=(c[:,None]-mesh.xyz)/2
    var=np.sum(arms**2,axis=(1,2))/12
    m=sf._volume(mesh,geo,sf.kernel(mesh,geo))
    L=sf._flux(B,m,arms,var)
    ratio=sf.skin_ratio(mesh.thickness,mesh.sheet*mesh.thickness,hz).real
    Z=sf._mass(B,arms,var,mesh.sheet*ratio/a).toarray()+2j*math.pi*hz*L
    rhs=np.zeros(len(D.indptr)-1)
    rhs[:2]=[1,-1]
    if len(mesh.electrodes)==4:
        rhs[2:4]=[-1,1]
    d=D.toarray()
    flow=np.linalg.lstsq(d,rhs,rcond=None)[0]
    loops=null_space(d)
    branch=flow-loops @ np.linalg.solve(loops.T @ Z @ loops,loops.T @ Z @ flow)
    return branch @ Z @ branch,branch


def run_coupons():
    for name in ('pair','plane','slot','via'):
        for h in (.0006,.0004,.00028):
            mesh=coupon(name,h)
            drive={'p+':1.,'p-':-1.}
            if name!='via':
                drive.update({'q+':-1.,'q-':1.})
            g=peec.Green(mesh,h*.26,1.,1<<30)
            z,r=peec.Coupled(mesh,g,{}).solve(5e5,[drive])
            ref,current=reference(mesh,5e5)
            print(name,h,len(mesh.xyz),z[0,0],abs(z[0,0]/ref-1),
                  np.linalg.norm(r[0][1]-current)/np.linalg.norm(current),flush=True)


if __name__=='__main__':
    run_coupons()

def spice_pair(exe,count=16):
    """External independent two-strip circuit. Parallel filaments.
    Integrate mutual inductance over the actual cross sections, without
    any calls to the surface kernel or extracted matrices."""
    from pathlib import Path
    import tempfile,subprocess
    a,w,t,d=.003,.0005,35e-6,.00075
    centers=np.r_[np.arange(count)*w/count,d+np.arange(count)*w/count]
    w/=count
    u,b=np.polynomial.legendre.leggauss(36)
    u=(u+1)/2
    b=b*(1-u)/2
    L=strip(a,w,t)
    R=1.72e-8*a/(w*t)
    lines=[]
    for i,x in enumerate(centers):
        node='a' if i<count else 'c'
        lines.extend([f"R{i} {node} b{i} {R}",f"L{i} b{i} 0 {L}"])
        for j,y in enumerate(centers[:i]):
            mutual=0.
            for sign in (-1,1):
                r=np.hypot(x-y+sign*w*u[:,None],t*u)
                mutual+=4e-7*np.sum(b[:,None]*b*(a*np.arcsinh(a/r)-np.hypot(a,r)+r))
            lines.append(f"K{i}_{j} L{i} L{j} {mutual/L}")
    branches="\n".join(lines)
    for freq in (10000.,500000.):
        net=f"""Independent pair
I1 0 a AC 1
{branches}
Rload c 0 0.01
.control
ac lin 1 {freq} {freq}
wrdata result.dat v(a) v(c)
quit
.endc
.end
"""
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp,'test.cir').write_text(net)
            subprocess.run([exe,'-b','test.cir'],cwd=tmp,check=True,capture_output=True)
            _,x,y,_,p,q=np.loadtxt(Path(tmp,'result.dat'))
        for h in (.0004,.0002,.0001):
            m=coupon('pair',h)
            g=peec.Green(m,h*.26,1.,1<<30)
            z,_=peec.Coupled(m,g,{}).solve(freq,[{'p+':1.,'p-':-1.},{'q+':1.,'q-':-1.}],
                                              [('q+','q-',.01)])
            print(count,freq,h,abs(z[0,0]/complex(x,y)-1),abs(z[1,0]/complex(p,q)-1),flush=True)


if __name__=='__main__':
    import os
    if os.environ.get('NGSPICE'):
        spice_pair(os.environ['NGSPICE'])

def audit(folder,baseline):
    """Replay four mesh levels and a separate change of far-field resolution."""
    import json,csv
    from haslam.stage import convergence as cv,robust_return
    def read(path):
        return json.loads(path.read_text())
    def peak(r):
        return max(x["risk_V"] for x in r["rows"].values())
    rows=[]
    report={}
    for d in sorted(folder.iterdir()):
        if not d.is_dir() or not (baseline/d.name/'rank.json').exists():
            continue
        rank=read(baseline/d.name/'rank.json')
        runs={}
        screen={}
        alternate={}
        for k in sorted({"human",rank["balanced"],rank["quiet"]}):
            data=[read(d/f"{k}.{h}.json") for h in cv.SPANS]
            runs[k]=data
            old=[read(baseline/d.name/f"{k}.{h}.native.json")["rows"] for h in (.56,.4,.3)]
            screen[k]=robust_return.upper(old)
            extra=read(d/f"{k}.0.52.audit.json")
            alternate[k]=peak(extra)
            deep=d/f"{k}.0.38.json"
            finer=peak(read(deep)) if deep.exists() else None
            if finer is not None:
                band=cv.interval(data)
                assert band["low_V"]<=finer<=band["high_V"]
            rows.append(dict(board=d.name,layout=k,screen_uV=screen[k]*1e6,
                **{f"uV_{x['span']}":peak(x)*1e6 for x in data},
                audit_uV=peak(extra)*1e6,grid_percent=100*abs(peak(extra)/peak(data[2])-1),
                change_percent=100*abs(peak(data[3])/peak(data[2])-1),
                deep_uV=None if finer is None else finer*1e6,
                seconds=sum(x["seconds"] for x in data),faces=data[-1]["faces"],
                **{key:max(row[key] for x in data+[extra] for row in x["rows"].values())
                   for key in ("kcl","residual","charge_error")}))
        report[d.name]=cv.compare(runs,screen)
        for a,b in report[d.name]["separated"]:
            assert alternate[a]<alternate[b] and peak(runs[a][-1])<peak(runs[b][-1])
    (folder/"decisions.json").write_text(json.dumps(report,indent=2))
    with (folder/"comparison.csv").open('w',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return rows,report


def replay(baseline,folder):
    from compare19n6 import fills_of,load
    from haslam.stage import convergence as cv,polygon
    import json
    for path in baseline.glob("*/rank.json"):
        d=folder/path.parent.name
        d.mkdir(parents=True,exist_ok=True)
        rank=json.loads(path.read_text())
        for tag in sorted({"human",rank["balanced"],rank["quiet"]}):
            pcb=path.parent/(tag+".kicad_pcb")
            board=load(pcb)
            fills=fills_of(pcb)
            for h in cv.SPANS:
                (d/f"{tag}.{h}.json").write_text(json.dumps(polygon.extract(board,fills,h)))
            if tag==rank["quiet"]:
                (d/f"{tag}.0.38.json").write_text(json.dumps(polygon.extract(board,fills,.38)))
            alt=polygon.extract(board,fills,.52,ratio=.19)
            (d/f"{tag}.0.52.audit.json").write_text(json.dumps(alt))
    return audit(folder,baseline)
