# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Control for magnetic projection, heat quadrature and thermal resolution."""
from pathlib import Path
import sys
import numpy as np
from time import perf_counter
from coupled11 import Coupled,Hot,CARDS,extrude,cycle_field
from fab11 import Fabricated,BUILDS
from corners11 import jobs,write,digest


class Full:
    def __init__(self,assembly):
        self.field = cycle_field(*assembly[0])
        self.model = self.field.ports
        mesh,depth,self.B,_,_,_,_,self.weight,_ = assembly[1]
        if depth!=1:
            raise ValueError('single prism layer required')
        # Positive degree-two triangle quadrature, independently recover each
        # face current from all unprojected branch phasors at each sample.
        q = (np.eye(3)*.5+1/6) @ mesh.xyz
        self.basis = (q[:,:,None,:]-mesh.xyz[:,None,:,:])/2


class Quadrature(Hot):
    def joule(self,f,i,dc):
        s = self.s
        a = 2j*np.pi*f[:,None]*s.model.tau/self.a
        modal = (i @ s.model.g.T)*a/(1+a)
        currents = s.field.dc @ i.T-s.field.modes @ modal.T
        flux = s.B @ np.column_stack((s.field.dc @ dc,currents))
        flux = flux.reshape(-1,3,len(f)+1)
        heat = np.zeros(len(flux))
        for j in range(3):
            sample = s.basis[:,j].transpose(0,2,1) @ flux
            heat += np.sum(abs(sample)**2,axis=(1,2))/3
        return heat*s.weight*self.a


def check(j,i,card,vin):
    path,sha,_,d = j
    if digest(path)!=sha:
        raise ValueError('changed board')
    p = BUILDS[i]
    b = Fabricated(path,d,p)
    assembly = extrude(b.mesh,b.drives,1,band=78e6,eps_r=p.er,grant=4<<30,assembly=True)
    full = Full(assembly)
    result = {}
    for pitch in (1.5,.9,.6):
        start = perf_counter()
        m = b.thermal(True,pitch)
        solver = Coupled(b,m,d,assembly,True,sources=full,hot_model=Quadrature)
        point = solver.point(card,vin)
        point.pop('loop_args')
        result[str(pitch)] = dict(point,nodes=m.shape[1],seconds=perf_counter()-start)
    return dict(board=path.stem,sha=sha,index=i,card=card.label,vin=vin,results=result)


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    boards = {j[0].stem:j for j in jobs(discrete,integrated)}
    for k,i in [('p00-0',1),('i00-000-0',1),('p07-1',0)]:
        data = check(boards[k],i,CARDS[2],15)
        write(out/(k+'.resolution'),data)
        print(k,[x['max_C'] for x in data['results'].values()],flush=True)
