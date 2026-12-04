# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""cprice.victim_rc: C of a parallel R||C victim node is read as the SERIES-equivalent -1/(w X); wrong unless w R C >> 1."""
import math, numpy as np
from types import SimpleNamespace
from haslam.excite.circuit import Circuit
from haslam.em import cprice as CP
from scipy.integrate import solve_ivp
for R,C,te in [(29e3,6e-12,1e-9),(29e3,6e-12,8e-9),(1e3,5e-12,5e-9),(1e3,5e-12,50e-9),(100.0,10e-12,5e-9),(10e3,10e-12,200e-9),(50.0,3e-12,1e-9)]:
    c=Circuit("GND")
    c.z("R","N","GND",lambda w:R); c.z("C","N","GND",lambda w:1/(1j*w*C))
    o=SimpleNamespace(name="o",a="GND",b="N",pa=None,pb=None)
    Rv,Cv=CP.victim_rc(c,o,te)
    V=3.3; Cm=20e-15
    g_code=CP.edge_gain(V,te,Rv,Cv)
    g_true_formula=CP.edge_gain(V,te,R,C)       # the module's own formula with the true node values
    # independent: ODE of ramp V/te through Cm into R||C (peak during the edge)
    sol=solve_ivp(lambda t,v:[(Cm*V/te - v[0]/R)/(C+Cm)],[0,te],[0.0],rtol=1e-9,atol=1e-15)
    g_ode=sol.y[0,-1]/Cm
    print(f"R={R:g} C={C*1e12:g}pF te={te*1e9:g}ns wRC={R*C/te:.3g}: victim_rc -> R={Rv:.4g}, C={Cv*1e12:.4g} pF (true {C*1e12:g}); gain V/F code {g_code:.4g} vs formula(true R,C) {g_true_formula:.4g} vs ODE {g_ode:.4g}; code/true {g_code/g_ode:.3g}")
