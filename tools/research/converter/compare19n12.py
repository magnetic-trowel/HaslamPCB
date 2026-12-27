# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Replay signed transfer, native convergence and the projected Pareto audit."""
import csv
import json
import math
import sys
from pathlib import Path
import numpy as np
from compare19n8 import front


def read(path):
    return json.loads(path.read_text())


def compare(folder):
    rows=[]
    checks=[]
    for directory in sorted(p for p in folder.iterdir() if (p/"rank.json").exists()):
        prediction=read(directory/"rank.json")
        archive=read(directory/"final.json")
        keys=sorted(archive["front"])
        if set(keys)!=set(prediction["scores"]):
            raise ValueError("incomplete archive")
        criteria=[]
        for k in keys+["human"]:
            raw=read(directory/(k+".dense.json"))
            ref=max((x for x in raw["observations"] if x["id"]=="pickup.peak"),key=lambda x:x["values"][0])
            z=complex(*ref["transfer"]["fund"]["z"])
            fields=[]
            for pitch in (.56,.4,.3):
                path=directory/(k+f".{pitch}.native.json")
                if not path.exists():
                    continue
                data=read(path)
                group=list(data["rows"].values())
                fields.append([q["risk_V"] for g in group for q in g])
                if len(group)!=1:
                    raise ValueError("board benchmark requires one pair")
                q=group[0][0]
                r=complex(*q["shared_ohm"])
                m=complex(*q["magnetic_ohm"])
                np.testing.assert_allclose(sum(complex(*v) for v in q["by_net"].values()),r,atol=1e-14)
                rows.append(dict(board=directory.name,tag=k,pitch=pitch,seconds=data["seconds"],
                    FFT_mohm=abs(z)*1e3,native_mohm=abs(r+m)*1e3,complex_error_mohm=abs(z-r-m)*1e3,
                    shared_mohm=abs(r)*1e3,magnetic_mohm=abs(m)*1e3,
                    displacement_uV_per_V=abs(complex(*q["electric_V_per_V"]))*1e6,
                    nominal_mV=q["risk_V"]*1e3,worst_mV=max(fields[-1])*1e3))
            if k=="human":
                continue
            count=3 if k in prediction["phases"] else 2
            u=np.asarray(fields[:count])
            assert len(u)==count
            exposure=np.max(np.maximum(u[:-1],u[1:])+np.abs(np.diff(u,axis=0)))
            base=archive["bounds"][k]
            peak=base["pickup.peak"][1]
            if k in prediction["phases"]:
                values=[]
                for i in range(4):
                    phase=read(directory/(k+f".phase{i}.json"))
                    assert phase["verified"]
                    values.append(max(o["values"][0] for o in phase["rows"]))
                np.testing.assert_allclose(values,prediction["phases"][k])
                peak=max(peak,2*max(values)-min(values))
            v=[base["loss.copper"][1],base["loop_nH"][1],peak,exposure]
            np.testing.assert_allclose(v,[prediction["scores"][k][a] for a in
                ("loss.copper","loop_nH","pickup.peak","fundamental_V")],rtol=1e-10,atol=1e-14)
            criteria.append(v)
        matrix=np.asarray(criteria)
        indices=front(matrix,matrix)
        assert {keys[i] for i in indices}==set(prediction["front"])
        assert {prediction["balanced"],prediction["quiet"]}<=set(prediction["front"])
        print(directory.name,len(keys),len(indices),prediction["balanced"],prediction["quiet"])
        for path in directory.glob("*.json"):
            if not any(s in path.name for s in (".phase",".signed")):
                continue
            data=read(path)
            assert data["verified"]
            for obs in data["rows"]:
                for band,t in obs["transfer"].items():
                    w=t.get("work_ohm")
                    if not w:
                        continue
                    z=complex(*t["z"])
                    reconstructed=sum(complex(*w[key]) for key in ("magnetic","shared","redistribution"))
                    checks.append(dict(board=directory.name,file=path.name,band=band,transfer_ohm=abs(z),
                                       residual_ohm=abs(z-reconstructed)))
    if not checks:
        raise ValueError("no signed observations")
    for fname,values in (("native.csv",rows),("closure.csv",checks)):
        with (folder/fname).open("w",newline="") as f:
            out=csv.DictWriter(f,fieldnames=list(values[0]))
            out.writeheader()
            out.writerows(values)
    print(len(checks),max(x["residual_ohm"] for x in checks))


if __name__=="__main__":
    compare(Path(sys.argv[1]))

def reciprocity(path,pitch=.4):
    """Cross-check signed work using swapped ports and direct circuit injection."""
    from haslam.board.kicad_file import load
    from haslam.route.critical_recheck import fills_of
    from haslam.stage import susceptibility as su
    from scipy.sparse.linalg import spsolve
    from scipy.integrate import quad
    from scipy.spatial.distance import cdist
    b=load(path)
    fills=fills_of(path)
    bd,s,o,sw,P=next(su.pairs(b))
    f=P["f_sw"].typ
    j,v=su.patterns(bd,s,o,f)
    cols=su.column(b,fills,sw,pitch)
    adj=su.electric(cols,v,sw,f)
    circuit=bd.circuit
    w=2*math.pi*f
    rhs=np.zeros(len(circuit.nodes),complex)
    for n,c in cols.items():
        if n in circuit.nodes:
            rhs[circuit.nodes[n]]+=1j*w*c
            rhs[circuit.nodes[sw]]-=1j*w*c
    state=np.r_[0j,spsolve(circuit._Y(w)[0],rhs[1:])]
    direct=state[circuit.nodes[o.b]]-state[circuit.nodes[o.a]]
    np.testing.assert_allclose(adj,direct,rtol=1e-7,atol=1e-13)
    z,vec=su.currents(b,fills,bd,j,pitch,f)
    zr,_=su.currents(b,fills,bd,j[::-1],pitch,f)
    delta=abs(sum(z.values())-sum(zr.values()))
    origin=np.minimum(*(x.min(axis=0) for x,y in vec))
    a,c=[su.compress(x,y,pitch,origin) for x,y in vec]
    radius=pitch*.45
    m=su.mutual(a,c,radius)
    # Independent potential via the Gaussian transform of the Green
    # function. Sum signed dot products by log-distance, splitting each
    # between adjacent bins for linear interpolation in log r.
    x,u=a
    y,t=c
    bins=8192
    histogram=np.zeros(bins+1,complex)
    extent=np.linalg.norm(np.ptp(np.vstack([x,y]),axis=0))+radius
    step=math.log(extent/radius)/bins
    for i in range(0,len(y),128):
        distance=cdist(y[i:i+128],x)
        pos=np.log(np.hypot(distance,radius)/radius).ravel()/step
        ids=pos.astype(int)
        weights=(t[i:i+128] @ u.T).ravel()
        for ix,q in [(ids,1-(pos-ids)),(ids+1,pos-ids)]:
            histogram+=np.bincount(ix,q*weights.real,minlength=bins+1)
            histogram+=1j*np.bincount(ix,q*weights.imag,minlength=bins+1)
    d2=(radius*np.exp(step*np.arange(bins+1)))**2
    def integrate(a):
        return quad(lambda t:float(np.exp(-d2*t*t) @ a),0,np.inf,epsabs=1e-11,limit=200)[0]
    alt=.2/math.sqrt(math.pi)*complex(integrate(histogram.real),integrate(histogram.imag))
    return dict(electric_error=abs(direct-adj),reciprocal_ohm=delta,
                gaussian_error_nH=abs(m-alt),magnetic_nH=abs(m))
