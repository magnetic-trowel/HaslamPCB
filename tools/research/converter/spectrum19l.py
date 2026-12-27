# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reduced four-corner commutation model. Component RLCs are assumptions."""
import numpy as np
from field19i import network
from haslam.physics.copper_sheet import factor


def impedance(b,lines,width,vs,banks,harmonics=range(1,18)):
    pins={f.ref+'.'+p.number:(round(p.x*8)/8,round(p.y*8)/8,bool(p.drill))
          for f in b.footprints for p in f.pads}
    traces=np.array([q[0] for q in lines])
    def vectors(tr,amps):
        pts=np.asarray([q[2:] for q in tr])
        d=pts[:,1]-pts[:,0]
        count=np.maximum(1,np.ceil(np.linalg.norm(d,axis=1)/.65).astype(int))
        idx=np.arange(len(d)).repeat(count)
        offset=np.arange(len(idx))-(np.cumsum(count)-count)[idx]+.5
        v=d[idx]/count[idx,None]
        return np.c_[pts[idx,0]+offset[:,None]*v,np.take([.236,-1.305,-1.05],[tr[i][1] for i in idx]),amps[idx,None]*v]

    def basis(n,src):
        ix=np.where(traces==n)[0]
        holes=[(v['x'],v['y'],v['drill']) for v in vs if v['net']==n]
        holes.extend((round(p.x*8)/8,round(p.y*8)/8,p.drill)
                     for f in b.footprints for p in f.pads if p.net==n and p.drill)
        tr=[lines[i] for i in ix]
        a,r=network(tr,width[ix],holes,pins,src,basis=True)
        z=np.array([q[1] for q in tr])
        length=np.linalg.norm(np.subtract([q[2] for q in tr],[q[3] for q in tr]),axis=1)
        depth=np.take([.236,1.305,1.05],z)
        # Image-plane external strip L and length-scaled barrel L.
        L=np.r_[.2*length*np.log1p(4*depth/width[ix]),r[len(tr):]*1000]*1e-9
        return a,r,L,np.r_[np.where(z==2,.0152,.035),np.full(len(r)-len(tr),.025)]
    def matrix(data,hz):
        a,r,l,t=data
        scale=np.ones(len(r))
        for v in np.unique(t):
            scale[t==v]=factor(hz,float(v))
        return a.T@((r*scale+2j*np.pi*hz*l)[:,None]*a)
    modes=[]
    from audit19k import integrate
    fb=basis('FB',{'R6.2':np.ones(4),'U1.12':-np.ones(4)})
    def wire(n,mode,j):
        return vectors([t for t in lines if t[0]==n],mode[0][:sum(traces==n),j])
    victim=wire('FB',fb,0)
    for hi,lo,caps,rail,sw in banks:
        src={hi+'.'+str(i):np.ones(4)/3 for i in range(1,4)}
        src.update({lo+'.'+str(i):-np.ones(4)/4 for i in range(5,9)})
        bridge=basis(sw,src)
        src={c+'.1':np.eye(4)[i] for i,c in enumerate(caps)}
        src.update({hi+'.'+str(i):np.array([-.25,-.25,-.25,0.]) for i in range(5,9)})
        feed=basis(rail,src)
        returns=np.array([np.linalg.norm(np.subtract(pins[c+'.2'][:2],pins[lo+'.2'][:2])) for c in caps])
        C=10e-6 if rail=='BUS' else 22e-6
        duty=14.2/23 if rail=='BUS' else 13/14.2
        current=23*2.86*.94/14.2 if rail=='BUS' else 2.86
        switch=integrate(wire(sw,bridge,0),victim)
        mutual=np.array([switch+integrate(wire(rail,feed,j),victim) for j in range(3)])
        # Gate conductor with an image return. Separate unit-current sensitivity.
        gate=[]
        for n in ('GH'+sw[-1],'GL'+sw[-1]):
            nodes=[f.ref+'.'+p.number for f in b.footprints for p in f.pads if p.net==n]
            a=basis(n,{nodes[0]:np.ones(4),nodes[1]:-np.ones(4)})
            gate.append(integrate(wire(n,a,0),victim))
        pickup=0.
        loss=0.
        spectrum=[]
        for h in harmonics:
            hz=250000*h
            jw=2j*np.pi*hz
            bank=matrix(feed,hz)[:3,:3]
            # Series ESR, ESL, nominal dielectric and approximate plane spreading.
            bank+=np.diag(.004+.0002*returns+jw*(.8+.1*returns)*1e-9+1/(jw*C))
            inv=np.linalg.solve(bank,np.ones(3))
            sharing=inv/inv.sum()
            Z=1/inv.sum()+matrix(bridge,hz)[0,0]
            rms=np.sqrt(2)*current*np.sin(np.pi*h*duty)/(np.pi*h)
            pickup+=abs(jw*rms*(mutual@sharing)*1e-3)**2
            loss+=rms**2*Z.real
            spectrum.append([h,float(Z.real),float(Z.imag),np.abs(sharing).tolist()])
        modes.append(dict(ac_w=float(loss),pickup_uv=float(np.sqrt(pickup)),gate_nh=gate,spectrum=spectrum))
    return modes
