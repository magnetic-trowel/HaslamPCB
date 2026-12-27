# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Three switching supplies on a common 12 V host. Synthetic verification only."""
import argparse
import json
from pathlib import Path

import numpy as np

from haslam.physics.diffusion import reduce
from haslam.stage.interfaces import SCHEMA, evaluate

NX, NY = 6, 4
N = NX*NY
PORTS = ["5 V buck", "3.3 V buck", "24 V boost"]
# Source-facing pads, each with a return on the opposite side of the module.
PAIRS = ((3, N+4), (16, N+15), (20, N+19))
POWER = np.array([11., 7., 14.])  # input W
CROSSOVER = 2*np.pi*np.array([25e3, 60e3, 12e3])
CAP = np.array([22., 47., 10.])*1e-6
ESR = np.array([5., 8., 12.])*1e-3
ESL = np.array([1.1, 1.5, 2.])*1e-9
BAND = 2e6
CONTACTS = (((3,.65),(4,.35)), ((16,.6),(15,.4)), ((20,.8),(19,.2)))


def branches():
    """10 mm copper spans, 35 µm foil. L values are fixture assumptions."""
    # The ideal supply is the small-signal reference node, numbered -1.
    yield -1,6,.012,18e-9
    yield -1,N+12,.006,8e-9
    for layer in range(2):
        for k in range(N):
            x,y=k%NX,k//NX
            for step in (1,NX):
                if (step==1 and x==NX-1) or k+step>=N:
                    continue
                # Omit several horizontal return edges to simulate a slot.
                if layer and step==1 and x==2 and y in (1,2):
                    continue
                width=(8. if layer else (3. if step==1 else 1.5))
                r=1.72e-8*.010/(35e-6*width*.001)
                yield layer*N+k,layer*N+k+step,r,(2.+6./width)*1e-9


def thermal_links():
    for k in range(N):
        # Air path plus two edge contacts to a chassis.
        yield k,-1,.002+(0.09 if k in (0,18) else 0.)
        if k%NX<NX-1:
            yield k,k+1,.036
        if k+NX<N:
            yield k,k+NX,.028


def electrical_band():
    edges=list(branches())
    incidence=np.zeros((2*N,len(edges)))
    terminals=np.zeros((2*N,3))
    for j,(a,b,_,_) in enumerate(edges):
        if a>=0:
            incidence[a,j]=1.
        incidence[b,j]=-1.
    for j,(a,b) in enumerate(PAIRS):
        terminals[a,j]=1.
        terminals[b,j]=-1.
    r,l=np.array([e[2:] for e in edges]).T
    z=reduce(r,np.diag(l),incidence,terminals,BAND,64<<20).ports
    return dict(band_Hz=BAND,R_ohm=z.R.tolist(),L_H=z.L.tolist(),tau_s=z.tau.tolist(),
                g_sqrt_ohm=z.g.tolist(),reduction=dict(order=3,max_error_V=1e-6),samples=[])


def thermal_band():
    b=np.zeros((N,3))
    for j,patch in enumerate(CONTACTS):
        for k,weight in patch:
            b[k,j]=weight
    g=np.zeros((N,N))
    for a,c,k in thermal_links():
        g[a,a]+=k
        if c>=0:
            g[c,c]+=k
            g[a,c]-=k
            g[c,a]-=k
    return dict(band_Hz=2.,G_W_K=g.tolist(),C_J_K=(.28*np.eye(N)).tolist(),contacts=b.tolist(),
                reduction=dict(order=4,max_error_K=.01),samples=[])


def polar(a):
    return dict(real=a.real.tolist(),imag=a.imag.tolist())


def unpack(q):
    return np.array(q["real"])+1j*np.array(q["imag"])


def spec():
    e,t=electrical_band(),thermal_band()
    # DC is a stated mean current. Nonzero frequencies are small perturbations.
    e["samples"].append(dict(frequency_Hz=0,injection_A=polar(POWER/12)))
    t["samples"].append(dict(frequency_Hz=0,heat_W=polar(np.array([1.,.9,1.3]))))
    for f in sorted(set(np.geomspace(10.,BAND,41).tolist()+[400e3,600e3,1.2e6])):
        s=2j*np.pi*f
        y=-POWER/(144*(1+s/CROSSOVER))+1/(ESR+s*ESL+1/(s*CAP))
        for phase in (np.zeros(3),2*np.pi*np.arange(3)/3):
            amps=np.array([.18,.13,.27])*np.exp(1j*phase)
            e["samples"].append(dict(frequency_Hz=f,injection_A=polar(amps),load_S=polar(np.diag(y))))
    for f in np.geomspace(.0001,2.,25).tolist():
        t["samples"].append(dict(frequency_Hz=f,heat_W=polar(np.array([.11,.15j,-.08]))))
    return dict(schema=SCHEMA,ports=PORTS,source="Synthetic 12 V host, 35 um Cu, 10 mm grid, ideal bias source",
                electrical=e,thermal=t)


def stamp(a,i,j,y):
    if i>=0:
        a[i,i]+=y
    if j>=0:
        a[j,j]+=y
    if i>=0 and j>=0:
        a[i,j]-=y
        a[j,i]-=y


def electrical_full(f,amps):
    """Full nodal solution. Keep the three capacitor nodes and separate returns."""
    s=2j*np.pi*f
    system=np.zeros((2*N+3,2*N+3),complex)
    rhs=np.zeros((2*N+3,3),complex)
    for i,j,r,l in branches():
        stamp(system,i,j,1/(r+s*l))
    for k,(i,j) in enumerate(PAIRS):
        c=2*N+k
        stamp(system,i,c,1/(ESR[k]+s*ESL[k]))
        stamp(system,c,j,s*CAP[k])
        if f:
            stamp(system,i,j,-POWER[k]/144*CROSSOVER[k]/(CROSSOVER[k]+s))
        rhs[i,k],rhs[j,k]=amps[k],-amps[k]
    x=np.linalg.solve(system,rhs)
    transfer=np.array([x[i]-x[j] for i,j in PAIRS])
    return transfer.sum(axis=1),np.diag(transfer),float(np.max(abs(system@x-rhs)))


def thermal_full(f,watts):
    """Retain each edge heat flow, the ambient links and all board node rises."""
    links=list(thermal_links())
    a=np.zeros((N,len(links)))
    feed=np.zeros((N,3),complex)
    for k,(u,v,_) in enumerate(links):
        a[u,k]=1
        if v>=0:
            a[v,k]=-1
    for j,patch in enumerate(CONTACTS):
        for node,w in patch:
            feed[node,j]=watts[j]*w
    system=np.block([[2j*np.pi*f*.28*np.eye(N),a],
                     [a.T,-np.diag([1/h for _,_,h in links])]])
    rhs=np.vstack([feed,np.zeros((len(links),3))])
    x=np.linalg.solve(system,rhs)
    transfer=np.array([sum(w*x[node] for node,w in patch) for patch in CONTACTS])
    return transfer.sum(axis=1),np.diag(transfer),float(np.max(abs(system@x-rhs)))


def compare(deck):
    result=evaluate(deck)
    checks={}
    for key,drive,reference in (("electrical","injection_A",electrical_full),
                                ("thermal","heat_W",thermal_full)):
        records=result[key]
        error=residual=miss=0.
        for sample,row in zip(deck[key]["samples"],records["samples"],strict=True):
            freq=sample["frequency_Hz"]
            full,solo,r=reference(freq,unpack(sample[drive]))
            error=max(error,float(max(abs(full-unpack(row["full"])))))
            residual=max(residual,r)
            miss=max(miss,float(max(abs(solo-full))))
            if freq==0:
                dc=full.real.tolist()
                isolated=solo.real.tolist()
        checks[key]=dict(samples=len(records["samples"]),max_error=error,max_residual=residual,
                         dc=dc,dc_self_only=isolated,max_omitted_interaction=miss,
                         full=records["full_states"],projected=records["reduced_states"],
                         max_projection_error=max(row["max_abs_error"] for row in records["samples"]),
                         used=records["used"])
        if error>1e-9 or residual>1e-9:
            raise ValueError("full network mismatch: "+key)
    return checks


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save-interface",type=Path)
    args=parser.parse_args()
    deck=spec()
    if args.save_interface:
        args.save_interface.write_text(json.dumps(deck,indent=2,allow_nan=False)+"\n")
    print(json.dumps(compare(deck),indent=2,allow_nan=False))
