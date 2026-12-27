# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent finite-element loop extraction on the manufactured copper model."""
from audit19k import load,filled,Fields,evaluate
from loops19m import solve_loops
from haslam.stage.loopfields import compact
from bench19m import R,Pool,sys
import numpy as np
import json,traceback


def project(pcb,pitch=.8,cell=1.):
    b=load(pcb)
    metal=filled(pcb)
    f=Fields(b,metal,pitch)
    stack=b.stackup
    t=stack.cu_thickness
    z=np.cumsum([0]+[g+(a+c)/2 for g,a,c in zip(stack.gaps,t,t[1:])])
    pins={k:(*g.centroid.coords[0],0.) for pads in f.pads.values() for k,g,_ in pads}
    errors=[]
    def port(net,src):
        result=evaluate(net,b.tracks,b.vias,f.pads[net],metal.get(net,{}),src,
                dict(zip(stack.copper,t)),stack.thickness,dict.fromkeys(stack.copper,.001),
                pitch=pitch,z=dict(zip(stack.copper,z)),electrical_only=True,adaptive=True,loss_map='closed')
        moments=result['moments']
        residual=moments[:,3:].sum(axis=0)+sum(np.array(pins[k])*v for k,v in src.items())
        errors.append(float(np.linalg.norm(residual)))
        if errors[-1]>1e-4:
            raise ValueError((net,errors[-1],'open moment'))
        return compact(moments,cell),{k:v.real for k,v in result['pad_V'].items()}
    modes=solve_loops(pins,port,quick=False)
    return dict(modes=modes,closure=max(errors),pickup=max(m['pickup_uv'] for m in modes),
                ac=sum(m['ac_w'] for m in modes),gate=max(abs(g) for m in modes for g in m['gate_nh']))


def verify(job):
    seed,arm,pick,fine=job
    folder=R/str(seed)/arm/str(pick)
    out=folder/('refined.json' if fine else 'loop.json')
    try:
        if not out.exists():
            result=project(folder/'check/sun.kicad_pcb',.45,.65) if fine else project(folder/'check/sun.kicad_pcb')
            out.write_text(json.dumps(result))
        return job,json.loads(out.read_text())['pickup']
    except Exception:
        traceback.print_exc()
        return job,'error'


if __name__=='__main__':
    print(project(sys.argv[1])['pickup'])
