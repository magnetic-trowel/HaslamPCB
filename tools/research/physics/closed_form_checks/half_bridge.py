# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Overshoot closed form against a full half-bridge cell (body diode, load current) over the class priors."""
import sys,math,numpy as np; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import dr_switch_cell_budget as D
from haslam.physics import priors as PR
def pk(L,C,V,I,t): return D.peak_and_ring(*D.simulate(L*1e-9,C*1e-12,V,I,t*1e-9,8.),V)[0]/V-1
print("ODE L budget / closed-form L budget by load current; and ODE peak at the closed-form budget as a multiple of the allowed overshoot")
for cl,V,C,t in (("buck",5,100,1.5),("buck",12,100,1.5),("buck",24,100,1.5),("half_bridge",48,500,10),("GaN hb",48,100,1.5),("bridge_driver",12,200,5)):
    va=PR.v_abs_rating(V); a=(.85*va-V)/V; b=PR.hot_loop_budget("half_bridge" if "GaN" in cl else cl,V,None,t if "GaN" in cl else None).value
    out=[]
    for I in (.1,.5,1,2,5,10):
        lcap=V*t/I; g=np.geomspace(.05,max(b*6,1),45); prev=None; L=None
        for l in g:
            if pk(l,C,V,I,t)>a: L=l; break
        if L:
            lo,hi=L/ (g[1]/g[0]),L
            for _ in range(8):
                m=math.sqrt(lo*hi); lo,hi=(lo,m) if pk(m,C,V,I,t)>a else (m,hi)
            L=hi
        out.append(f"I{I}: {L/b if L else float('inf'):.2f} ({pk(b,C,V,I,t)/a:.1f}x)")
    print(cl,V,"V a %.3f L %.2f:"%(a,b),"  ".join(out),flush=True)
print("L I/t_i (evaluator's edge term) and the ODE's overshoot in V (12 V buck, C 100 pF, t 1.5 ns)")
for L in (.3,.6,1,1.5,2.5):
    print(L,"  ".join(f"I{I}: LI/t {L*I/1.5:.2f} ODE {12*pk(L,100,12,I,1.5):.2f}" for I in (.5,1,2,3,5)))
