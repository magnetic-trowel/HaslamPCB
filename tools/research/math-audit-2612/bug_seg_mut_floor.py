# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduces: seg_mut's a2 floor (A2_NEAR=0.09 mm^2) applied to the distance to V's infinite LINE, not to the segment."""
import math, numpy as np
from haslam.physics import kernels as K
from haslam.physics.jit import PY, GAUSS
import haslam.physics.jit as J
INF=math.inf
sc=[np.zeros((512,3)) for _ in range(4)]
def neumann_poly(a,v,ca,cv,plane,n=60):
    x,w=np.polynomial.legendre.leggauss(n); t=0.5*(x+1); w=0.5*w
    def gp(pl,closed):
        pts=np.asarray(pl,float)
        if closed: pts=np.vstack([pts,pts[:1]])
        a_=pts[:-1]; d=pts[1:]-pts[:-1]
        return (a_[:,None,:]+t[None,:,None]*d[:,None,:]).reshape(-1,3),(w[None,:,None]*d[:,None,:]).reshape(-1,3)
    Pa,da=gp(a,ca); Pv,dv=gp(v,cv)
    m=((da@dv.T)/np.linalg.norm(Pa[:,None]-Pv[None],axis=-1)).sum()
    if plane:
        Pi=Pa*np.array([1,1,-1.]); di=da*np.array([-1,-1,1.])
        m+=((di@dv.T)/np.linalg.norm(Pi[:,None]-Pv[None],axis=-1)).sum()
    return 0.1*m
def poly3(P,closed,z):
    P=[(x,y,z) for x,y in P]
    return P if closed else [(P[0][0],P[0][1],0.0)]+P+[(P[-1][0],P[-1][1],0.0)]
sq=np.array([[0,0],[2,0],[2,1.5],[0,1.5]]); ln=np.array([[0,0],[3,0.5]])
cases=[(0.2,True,sq,False,ln*0.7,(3,0.4)),(0.2,False,ln,True,sq*0.8,(3,0.4)),(0.2,False,ln,False,ln*0.7,(3,0.4)),(1.5,False,ln,False,ln*0.7,(3,0.4)),(0.2,True,sq,True,sq*.8,(3,.4)),
       (0.2,False,np.array([[0,0],[5,0.]]),False,np.array([[0,0],[5,0.]]),(6,0.0)),   # two collinear traces end to end, 1 mm gap
       (0.2,False,np.array([[0,0],[5,0.]]),False,np.array([[0,0],[5,0.]]),(0,1.0)),   # parallel traces 1 mm apart
       (0.2,False,np.array([[0,0],[5,0.]]),False,np.array([[0,0],[5,0.]]),(5.5,0.2)),
       ]
for h,ca,PA,cv,PV,off in cases:
    PVo=PV+np.array(off)
    r60=abs(neumann_poly(poly3(PA,ca,h),poly3(PVo,cv,h),ca,cv,True,60)); r120=abs(neumann_poly(poly3(PA,ca,h),poly3(PVo,cv,h),ca,cv,True,120))
    PY.A2_NEAR=0.09
    got=PY.loop_mutual_core(PA,ca,h,PVo,cv,h,h,*GAUSS,*sc)
    PY.A2_NEAR=1e-12
    nofl=PY.loop_mutual_core(PA,ca,h,PVo,cv,h,h,*GAUSS,*sc)
    PY.A2_NEAR=0.09
    print(f"h={h} ca={ca} cv={cv} off={off}: kernel={got:.4e}  kernel(no floor)={nofl:.4e}  Neumann n60={r60:.4e} n120={r120:.4e}  kernel/ref={got/r120:.3f}")
