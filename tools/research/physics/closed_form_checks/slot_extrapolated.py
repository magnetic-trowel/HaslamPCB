# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""slot table at two pitches + extrapolation to zero pitch (error is linear in p)"""
from slot import solve
from haslam.physics import return_path as RP
import math
for (h,w) in ((.1,.2),(.2,.4),(.5,.5),(1.5,.4)):
  for l,g in ((2,.4),(5,.4),(5,1.2),(10,.4),(10,1.2),(16,2.)):
    r=[]
    for p in (.2,.1):
        X=36;Y=28; a=20
        a0,_=solve(X,Y,p,h,w,None,a); a1,_=solve(X,Y,p,h,w,(l+1e-6,g+1e-6,0),a); r.append(a1-a0)
    d=2*r[1]-r[0]; f=RP.slot_l(l/2,l/2,4.5)*1e9+RP.lprime(w,h)*1e6*g; fe=.4*math.pi*l/(2*math.log(4*l/g))
    print(f"h{h} w{w} {l}x{g}: {r[0]:.3f} {r[1]:.3f} -> {d:.3f} | code {f:.3f} ({100*(f/d-1):+.0f}%) | page formula {fe:.3f} ({100*(fe/d-1):+.0f}%)",flush=True)
