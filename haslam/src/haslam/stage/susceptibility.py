# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""First-order adjoint transfer on the refilled copper, independent of FFT current flow."""
import math
import numpy as np
from scipy.spatial.distance import cdist
from .operating import operating


def currents(board,fills,bd,patterns,pitch,hz):
    # Separate quadratures. Remove only circuit roundoff in balanced nets.
    grouped={}
    for i,j in enumerate(patterns):
        for pad,v in j.items():
            if pad not in bd.net_of and abs(v)>1e-10:
                raise ValueError("unknown current terminal "+pad)
            if pad in bd.net_of:
                row=grouped.setdefault(bd.net_of[pad],{})
                row.setdefault(pad,np.zeros(4))[2*i:2*i+2]=(v.real,v.imag)
    drive={}
    for net,row in grouped.items():
        q=np.array(list(row.values()))
        if abs(q).max()<1e-10:
            continue
        if abs(q.sum(axis=0)).max()>1e-7:
            raise ValueError(f"unbalanced adjoint {net}")
        for col in q.T:
            col[np.argmax(abs(col))]-=math.fsum(col)
            if abs(col).max()<1e-10:
                col[:]=0.
        if q.any():
            drive[net]=dict(zip(row,q))
    from haslam.physics.incremental import quadratures
    with quadratures():
        field=operating(board,fills,drive,np.full(4,.25),pitch=pitch,hz=hz,elements=True)
    shared={}
    vectors=[[],[]]
    for net,row in drive.items():
        z=0j
        for i in (0,1):
            v=field["potentials"].get((net,i),{})
            if v:
                z+=(1j**i)*sum((x[2]+1j*x[3])*v[k] for k,x in row.items() if x[2] or x[3])
        shared[net]=z
        for i in (0,1):
            parts=[]
            for j in (0,1):
                panel=field["panels"].get((net,2*i+j))
                if panel is not None:
                    pts,flow=panel
                    parts.append(flow*1j**j)
            if parts:
                vectors[i].append((pts,sum(parts)))
    if not all(vectors):
        raise ValueError("no resolved sheet current for source or victim")
    return shared,[(np.vstack(x),np.vstack(y)) for x,y in (zip(*v) for v in vectors)]


def compress(points,current,width,origin):
    # Preserve integrated vector current within each local patch. The
    # grouping frame follows the copper, independent of the FFT window.
    if width<=0 or not math.isfinite(width):
        raise ValueError("invalid patch width")
    bins=np.floor((points-origin)/[width,width,.001]).astype(np.int64)
    _,ids=np.unique(bins,axis=0,return_inverse=True)
    ids=ids.ravel()
    w=np.linalg.norm(current,axis=1)
    total=np.bincount(ids,w)
    keep=total>0
    centers=np.array([np.bincount(ids,x*w)[keep]/total[keep] for x in points.T]).T
    q=np.array([np.bincount(ids,x.real)+1j*np.bincount(ids,x.imag) for x in current.T]).T
    return centers,q[keep]


def mutual(a,b,radius):
    """Regularized partial inductance in nH. Adjoint product has no conjugate."""
    if not math.isfinite(radius) or radius<=0:
        raise ValueError("invalid magnetic kernel radius")
    x,u=a
    y,v=b
    total=[]
    rhs=np.ascontiguousarray(np.column_stack((v.real,v.imag)))
    for i in range(0,len(x),128):
        kernel=cdist(x[i:i+128],y,'sqeuclidean')
        kernel+=radius**2
        np.sqrt(kernel,out=kernel)
        np.reciprocal(kernel,out=kernel)
        potential=kernel @ rhs
        total.append(np.sum(u[i:i+128]*(potential[:,:3]+1j*potential[:,3:])))
    return .1*complex(math.fsum(z.real for z in total),math.fsum(z.imag for z in total))


def pairs(board,intent=None,components=None):
    from haslam.excite import evaluate as e
    from haslam.circuit import brief as B
    from haslam.board import pinfacts
    pinfacts.apply(board,(intent or {}).get("pins"))
    board.stackup,_,_=e.assume_stackup(board)
    brief,intent=e.S.resolved_legs(B.build(board,facts=intent or None),intent or {})
    bd=e.M.build(board,brief,intent)
    bd.controller_evidence=components or {}
    src=e.S.add_all(bd,brief,intent=intent)
    P,_=e.ledger_for(bd,brief,src,intent)
    observers=e.O.observers(bd,brief,src)
    for s in src:
        if s.kind!="cell":
            continue
        sw=next(x["sw"] for x in brief["structures"] if x["id"]==s.meta["cell"])
        for o in observers:
            if o.kind=="victim":
                yield bd,s,o,sw,P[s.name]


def patterns(bd,s,o,hz):
    c=bd.circuit
    adj=c.src("susceptibility:adj",o.a,o.b,o.pa,o.pb,kind="adjoint")
    c.sources.pop()
    sol=c.solve(hz,[s,adj])
    from haslam.excite.circuit import G_LEAK
    for row in sol.values():
        # The circuit places a numerical shunt from every node to ground.
        # Remove its residual injection before solving isolated metal nets.
        j=row["J"]
        for net in {bd.net_of.get(p) for p in j}:
            keys=[p for p in j if bd.net_of.get(p)==net]
            residual=sum(j[p] for p in keys)
            if abs(residual)>G_LEAK*sum(map(abs,row["V"].values()))+1e-7:
                raise ValueError("unexplained injection imbalance")
            j[max(keys,key=lambda p:abs(j[p]))]-=residual
    return (sol[s.name]["J"],sol[adj.name]["J"]),sol[adj.name]["V"]

def column(board,fills,sw,pitch,phase=(0,0)):
    from haslam.em.kicad import BoardMesh
    from haslam.em.static import Electrostatic
    from haslam.excite.capacitive import stack_of
    from haslam.excite.evaluate import board_window
    win=tuple(v+pitch*d for v,d in zip(board_window(board),phase*2))
    bm=BoardMesh(board.path,win,pitch,nsub=2,b=board,fills=fills)
    stack,z=stack_of(bm,board.stackup)
    cols,its=Electrostatic(bm.m,stack,z).capacitance([sw])
    if max(its)>=2000:
        raise ArithmeticError("unconverged electric field")
    return {n:-q for n,q in cols[sw].items() if n!=sw}


def electric(col,v,sw,hz):
    # Unit swing imposed at the switch node. Adjoint voltage across each
    # mutual capacitor converts displacement current to receiver voltage.
    return 2j*math.pi*hz*sum(c*(v[n]-v[sw]) for n,c in col.items() if n in v)


def stress_patterns(bd,s,o,hz,ratio):
    from dataclasses import replace
    from copy import copy
    clone=copy(bd)
    clone.circuit=copy(bd.circuit)
    def change(e):
        if e.kind!="C" or not e.par.get("C"):
            return e
        return replace(e,z=lambda w:e.z(w)+(1/ratio-1)/(1j*w*e.par["C"]))
    clone.circuit.elems=[change(e) for e in bd.circuit.elems]
    return patterns(clone,s,o,hz)


def point(board,fills,bd,s,o,sw,P,pitch,col,case):
    from copy import copy
    hz,cap,thickness=case
    if min(case)<=0 or not all(map(math.isfinite,case)):
        raise ValueError("invalid sensitivity case")
    b=copy(board)
    b.stackup=copy(board.stackup)
    b.stackup.cu_thickness=[t*thickness for t in board.stackup.cu_thickness]
    j,v=stress_patterns(bd,s,o,hz,cap)
    z,raw=currents(b,fills,bd,j,pitch,hz)
    origin=np.minimum(*(x.min(axis=0) for x,y in raw))
    a,c=[compress(x,y,pitch,origin) for x,y in raw]
    m=mutual(a,c,pitch*.45)
    magnetic=2j*math.pi*hz*m*1e-9
    conductive=sum(z.values())
    displacement=electric(col,v,sw,hz)
    scale=2/math.pi*abs(math.sin(math.pi*P["D"].typ))
    risk=scale*(abs(conductive+magnetic)*P["I"].typ+abs(displacement)*P["V"].typ)
    def xy(x):
        if not np.isfinite(x):
            raise ArithmeticError("invalid transfer")
        return [float(x.real),float(x.imag)]
    return dict(hz=hz,cap=cap,thickness=thickness,magnetic_ohm=xy(magnetic),
                shared_ohm=xy(conductive),by_net={n:xy(r) for n,r in z.items()},
                magnetic_nH=xy(m),electric_V_per_V=xy(displacement),risk_V=float(risk),
                sheet_elements=[len(x) for x,y in raw],patches=[len(a[0]),len(c[0])])


def extract(board,fills,pitch,*,intent=None,components=None,stress=True,phase=(0,0)):
    if pitch<=0 or not math.isfinite(pitch):
        raise ValueError("invalid extraction pitch")
    result={}
    columns={}
    for bd,s,o,sw,P in pairs(board,intent,components):
        if sw not in columns:
            columns[sw]=column(board,fills,sw,pitch,phase)
        f=P["f_sw"]
        cases=[(f.typ,1.,1.)]
        if stress=="factorial":
            from itertools import product
            cases.extend(product((min(f.lo,.95*f.typ),max(f.hi,1.05*f.typ)),(.9,1.1),(.9,1.1)))
        elif stress:
            cases.extend([(min(f.lo,.95*f.typ),.9,1.1),(max(f.hi,1.05*f.typ),1.1,.9)])
        key=s.name+" -> "+o.name
        result[key]=[point(board,fills,bd,s,o,sw,P,pitch,columns[sw],case) for case in cases]
    return result
