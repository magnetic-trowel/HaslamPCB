# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Candidate fix for seg_mut's floor: floor the distance to the SEGMENT (rho^2 >= a2 - e^2, e = axial overshoot), compare on the t6 cases."""
import math, numpy as np
from haslam.physics.jit import PY, GAUSS
import bug_seg_mut_floor as T   # prints the baseline table again
def seg_mut_fix(ax, ay, az, bx, by, bz, cx, cy, cz, dx, dy, dz, a2, ng, gt, gw):
    ux,uy,uz=bx-ax,by-ay,bz-az; la=math.sqrt(ux*ux+uy*uy+uz*uz)
    wx,wy,wz=dx-cx,dy-cy,dz-cz; lv=math.sqrt(wx*wx+wy*wy+wz*wz)
    if la<1e-9 or lv<1e-9: return 0.0
    wx/=lv;wy/=lv;wz/=lv
    cs=(ux*wx+uy*wy+uz*wz)/la
    if -1e-12<cs<1e-12: return 0.0
    acc=0.0
    for q in range(ng):
        px=ax+gt[q]*ux-cx;py=ay+gt[q]*uy-cy;pz=az+gt[q]*uz-cz
        t0=px*wx+py*wy+pz*wz
        rho2=px*px+py*py+pz*pz-t0*t0
        e=max(-t0,t0-lv,0.0)
        rho2=max(rho2,a2-e*e,1e-18)
        rho=math.sqrt(rho2)
        acc+=gw[q]*(math.asinh((lv-t0)/rho)+math.asinh(t0/rho))
    return cs*la*acc
PY.seg_mut=seg_mut_fix
print("--- with the segment-distance floor")
for h,ca,PA,cv,PV,off in T.cases:
    PVo=PV+np.array(off)
    r=abs(T.neumann_poly(T.poly3(PA,ca,h),T.poly3(PVo,cv,h),ca,cv,True,120))
    got=PY.loop_mutual_core(PA,ca,h,PVo,cv,h,h,*GAUSS,*T.sc)
    print(f"h={h} ca={ca} cv={cv} off={off}: fixed={got:.4e} ref={r:.4e} ratio={got/r:.3f}")
