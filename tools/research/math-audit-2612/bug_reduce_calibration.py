# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
from haslam.em import solve as S, reduce as RD
from haslam.em.mesh import Layer, Mesh, Network
def ms(l,pitch,nsub=2,w=0.5,h=0.2,t=0.035,gw=2):
    m=Mesh.over(0,-gw,l+2,gw,pitch,[Layer("T",h+t,t,nsub),Layer("G",0,t,nsub)])
    m.rect(1,"GND",0,-gw,l+2,gw); m.rect(0,"S",1,-w/2,1+l,w/2)
    X,Y=m.centres()
    near=(X<1+pitch)&(X>1)&(abs(Y)<w/2); far=(X>1+l-pitch)&(X<1+l)&(abs(Y)<w/2)
    m.terminal("s",0,mask=near);m.terminal("g",1,mask=near);m.terminal("se",0,mask=far);m.terminal("ge",1,mask=far)
    m.part("se","ge",R=0.05,L=2e-9,C=100e-9); return m
m=ms(6,0.25); net=Network(m); op=S.Operator(net)
logs=[]
red=RD.Reduced(op,[{"s":1.0,"g":-1.0}],log=logs.append)
red.build(3e8,fmin=1e3,tol=1e-3)
print("\n".join(logs[-8:]))
print("converged",red.converged,"est",red.estimated_error,"freqs",red.freqs,"basis",red.V.shape[1])
for f in (4e7,2.5e8,3e8,1e8):
    out,info=S.potentials(m,{"s":1.0,"g":-1.0},f,net=net,op=op,tol=1e-9)
    Zf=out["s"]-out["g"]; Zr=red.Z(f)[0,0]
    print(f"f={f:g} Zfull={Zf:.5g} Zred={Zr:.5g} rel={abs(Zr-Zf)/abs(Zf):.1e} iters {info['iters']}")
print("--- production-style start f0=(0, 1e7) (haslam.excite.wideband), finer mesh variants")
for (l,pitch,C) in [(6,0.25,100e-9),(10,0.25,1e-6),(6,0.125,10e-9)]:
    m=ms(l,pitch); m.lumped.clear(); m.part("se","ge",R=0.05,L=2e-9,C=C)
    net=Network(m); op=S.Operator(net); logs=[]
    red=RD.Reduced(op,[{"s":1.0,"g":-1.0}],log=logs.append)
    red.build(3e8,fmin=1e3,tol=1e-3,f0=(0.0,1e7))
    worst=0
    for f in np.logspace(3,np.log10(3e8),12):
        out,info=S.potentials(m,{"s":1.0,"g":-1.0},f,net=net,op=op,tol=1e-9)
        Zf=out["s"]-out["g"]; worst=max(worst,abs(red.Z(f)[0,0]-Zf)/abs(Zf))
    print((l,pitch,C),"converged",red.converged,"claimed",red.estimated_error,"true worst over 12 f",worst,"snapshots",[round(float(x)) for x in red.freqs],"calibration (f,true,est)",red.calibration)
