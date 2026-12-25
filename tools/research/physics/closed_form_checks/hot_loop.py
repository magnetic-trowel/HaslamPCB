# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Hot-loop inductance: haslam.physics.fastloop against nested filaments over an image plane."""
import math,numpy as np
from nested import loop
from haslam.physics import fastloop as FL, kernels as K
inf=float('inf')
def fast(P,w,h):
    H=[(*P[i],*P[(i+1)%len(P)],w,h) for i in range(len(P))]; return FL.loop_fast(H)
def rect(a,b,th=0.):
    c,s=math.cos(th),math.sin(th); return [(c*x-s*y,s*x+c*y) for x,y in ((0,0),(a,0),(a,b),(0,b))]
def oct_(a,b,c): return [(c,0),(a-c,0),(a,c),(a,b-c),(a-c,b),(c,b),(0,b-c),(0,c)]
def tri(a,b): return [(0,0),(a,0),(a,b)]
def lsh(a,b,c): return [(0,0),(a,0),(a,c),(c*1.5,c),(c*1.5,b),(0,b)]
print("convergence N (4x2, w.5,h.2):",[round(loop(rect(4,2),.5,.2,N),4) for N in (8,16,24)], "thick",[round(loop(rect(4,2),.5,.2,N,t=.035),4) for N in (8,16,24)])
print("wire check: rect 100x100 thin w.1 no plane:", loop(rect(100,100),.1,0,12,plane=False), "Grover 0.8*a*(ln(a/r_gmd)-.774)... :", .8*100*(math.log(100/(.25*.1))-1.4142+2-.8814+0)) 
E_=[]
for nm,P,area in (("rect 2x1",rect(2,1),2),("rect 4x1.5",rect(4,1.5),6),("rect 6x3",rect(6,3),18),("rect 12x5",rect(12,5),60),("oct 5x3 c1",oct_(5,3,1),0),("tri 4x3",tri(4,3),0),("L 6x5x2",lsh(6,5,2),0)):
    for w in (.2,.5,1.):
        if w>=1 and nm in("rect 2x1",): continue
        row=[]
        for h in (.1,.2,.5,1.5,inf):
            pl=h<inf; r0=loop(P,w,h if pl else 0,14,plane=pl); r1=loop(P,w,h if pl else 0,14,t=.035,plane=pl)
            f=fast(P,w,h); row.append(f"{r0:.3f}/{r1:.3f} {100*(f/r0-1):+.0f}/{100*(f/r1-1):+.0f}%"); E_.append((h,w,f/r0-1,f/r1-1))
        print(f"{nm:11} w{w:3} | "+" | ".join(row))
E_=np.array(E_)
for h in (.1,.2,.5,1.5,inf):
    for w in (.2,.5,1.):
        q=E_[(E_[:,0]==h)&(E_[:,1]==w)]; print(f"h{h} w{w}: err vs t0 {100*q[:,2].min():+.1f}..{100*q[:,2].max():+.1f}  vs t35 {100*q[:,3].min():+.1f}..{100*q[:,3].max():+.1f}")
