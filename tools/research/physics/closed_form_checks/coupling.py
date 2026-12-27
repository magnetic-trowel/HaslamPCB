# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""K_L, K_C, NEXT and FEXT of two tracks over a plane: boundary elements at finite copper thickness against thin strips."""
import numpy as np, math
from line2d import cmat
from haslam.physics import kernels as K
from nested import neu
C0=299792458.
print("crosstalk, own BEM. microstrip h.1 w.19 er4.3: D/h, KL,KC,NEXT,FEXT (t=0) | t=35um NEXT | Johnson | sqrt far form (h/D)^2")
def cc(h,w,D,er,t):
    c=[(0,w,h,t),(D,w,h,t)]; Ca=cmat(c,h,1.); Ce=cmat(c,h,er) if er>1 else Ca; L=np.linalg.inv(Ca)/C0**2
    return L[0,1]/L[0,0], -Ce[0,1]/Ce[0,0]
for h,w in ((.1,.19),(.2,.35),(1.5,.3)):
    for D in (2,3,4,6,10):
        if D*h<=w*1.05: continue
        kl,kc=cc(h,w,D*h,4.3,0); kl2,kc2=cc(h,w,D*h,4.3,.035); print(f"h{h} w{w} D/h {D}: {kl:.3f} {kc:.3f} {100*(kl+kc)/4:.2f}% {100*(kl-kc)/2:.2f}% | t35 {kl2:.3f} {kc2:.3f} {100*(kl2+kc2)/4:.2f}% {100*(kl2-kc2)/2:.2f}% | {100/(1+D*D):.1f}%")
print("mutual_polylines (n=4) vs exact Neumann with image, hot loop 4x2 at h over plane, victim trace 10 mm at distance d (edge) ")
def exact(Pa,Pv):
    A0=Pa;A1=np.roll(Pa,-1,0); f=np.array([1,1,-1.]); V0=Pv[:-1];V1=Pv[1:]
    return neu(A0,A1,V0,V1,1e-9).sum()-neu(A0*f,A1*f,V0,V1,1e-9).sum()
for h in (.2,1.5):
    a=np.array([(0,0,h),(4,0,h),(4,2,h),(0,2,h)],float)
    for d in (.2,.5,1,2,5,10,20):
        for nm,v in (("par",np.array([(-3,-d,h),(7,-d,h)],float)),("obl",np.array([(-3,-d-3,h),(2,-d,h),(8,-d-2,h)],float))):
            e=exact(a,v); m=K.mutual_polylines(a,v,closed_a=True); print(f"h{h} d{d} {nm}: exact {e:.4e} code {m:.4e} ({100*(m/e-1):+.0f}%)")
print("far decay exponent closed loop-closed loop over plane, h=.2 loops 2x2")
def sq(x,s,h): return np.array([(x-s/2,-s/2,h),(x+s/2,-s/2,h),(x+s/2,s/2,h),(x-s/2,s/2,h)],float)
pr=None
for r in (4,8,16,32,64):
    m=exact(sq(0,2,.2),np.vstack([sq(r,2,.2),sq(r,2,.2)[:1]])); 
    dip=.1*4*4*(1/r**3)*-1*(-9*4*.2*.2/r**2/2*-1) if 0 else None
    print(r,m, "exp", None if pr is None else math.log(abs(pr/m),2)); pr=m
