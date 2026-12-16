# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M5 flux-coordinate solver vs adaptive current-coordinate integration."""
from bench4 import peak
import numpy as np
from scipy.optimize import brentq
from scipy.integrate import quad
from broadband import observe
from cases45 import CASES,objectives
from cycle45 import operating_point
from electro5 import fixture,verify
from parts5 import Scenario


def audit(case,vin,temps):
    e = case(capacity=1)
    e.local_C,e.copper_C = temps[4:],temps[:4]
    _,heat = e.solve(CASES['nominal'],'screen',vin)
    model = heat.cells.model
    b = e.device(model,vin)
    x,data,_ = operating_point(model,vin,.05,circuit=b)
    # Map only the initial state by numerical integration. LSODA advances
    # actual current with dI/dt=V/L(I), independent of the inverse flux law.
    def residual(i):
        return quad(b.differential_nH,0,i,points=[2.1,3.2])[0]/b.choke-x[6]
    initial = x[:-1].copy()
    initial[6] = brentq(residual,0.,4.4)
    w = b.cycle(initial,x[-1],b.load,.5,1e-9,diffusion=model)
    control = observe(b,x,w,model)
    observed = np.r_[data[:5],data[7:9]]
    target = np.r_[objectives(control),control['valley'],control['peak']]
    delta = abs(observed/target-1)
    drift = max(abs(w[1:,-1]-initial))
    print('adaptive',vin,delta,drift,flush=True)
    if not (max(delta)<.001 and drift<.0005):
        raise ArithmeticError("adaptive check failed")


if __name__=='__main__':
    board = fixture()
    for case in (Scenario(),Scenario(.8,True,450,15.)):
        for vin in (11.,13.,15.):
            row = verify(board,vin,level='final',engine=case)
            print(case,vin,row['state'][4:],row['surface'].max(),row['watts'],
                  row['valley_A'],row['peak_A'],row['start_delta_K'],peak()/2**20,
                  row['ripple_V'],row['pair_ohm'],row['individual_W'],flush=True)
            if vin==15.:
                audit(case,vin,row['state'])
