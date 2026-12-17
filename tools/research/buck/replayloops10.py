# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify saved board geometry and compare with a complex saddle-point solve."""
from pathlib import Path
from time import perf_counter
from tempfile import TemporaryDirectory
import numpy as np
from loops10 import sample,load,geometry,condition,extrude,write,from_board,field
from auditloops10 import read,error


def direct(path,drives):
    mesh,_ = geometry(path,(),(),drives=drives,span=1.4,inset=.05)
    args = extrude(condition(mesh),drives,1,band=30e6,eps_r=4.2,grant=2<<30,assembly=True)[0]
    r,l,d,p = args[:4]
    d = d.toarray() if hasattr(d,'toarray') else d
    n = len(d)
    f = 1e7
    system = np.block([[r+2j*np.pi*f*l,-d.T],[d,np.zeros((n,n))]])
    rhs = np.vstack([np.zeros((len(r),p.shape[1])),p])
    return p.T @ np.linalg.solve(system,rhs)[-n:]


def replay(out,count,span=1.4):
    rows = read(out,count)
    timings = []
    checks = {}
    with TemporaryDirectory() as wd:
        f = Path(wd)/'input.kicad_pcb'
        for k,r in rows.items():
            kind,index,side = k.split('-')
            i = int(index)
            head,_,groups,drives,blocks = sample(kind,i)
            f.write_text(head+'\n)')
            board = load(f)
            start = perf_counter()
            t,zones = from_board(board,groups,setback=1,width=(.25,.35,.45)[i%3],
                                 half=(.7,1.15)[int(side)],back=blocks)
            timings.append(perf_counter()-start)
            path = out/(k+'.kicad_pcb')
            saved = load(path)
            def segment(net,a,b):
                return (net,*sorted(tuple(round(x,5) for x in p) for p in (a,b)))
            def rounded(p):
                return tuple(float(f'{x:.6f}') for x in p)
            expected = [segment(n,rounded(a),rounded(b)) for n,lines in t.items() for line in lines
                        for a,b in zip(line.coords,line.coords[1:])]
            actual = [segment(s.net,s.start,s.end) for s in saved.tracks]
            if (sorted(actual)!=sorted(expected) or
                sorted((v.net,v.x,v.y) for v in saved.vias)!=sorted((n,x,y) for n,p in zones.items()
                                                                    for x,y in p.sites.values())):
                raise ValueError('geometry drift '+k)
            if i==0:
                runs = {}
                for fast in (side=='0',side!='0'):
                    v = field(path,drives,fast,span)
                    runs['screen_s' if fast else 'full_s'] = v['seconds']
                control = direct(path,drives)
                model = np.array(r['full']['real'])[2]+1j*np.array(r['full']['imag'])[2]
                r['contact'] = field(path,drives,False,inset=.075)
                checks[k] = dict(direct=float(np.linalg.norm(control-model)/np.linalg.norm(control)),
                                 contact=error(r,'contact','full'),**runs)
    write(out/f'replay-{span:g}.json',dict(plan_s=timings,checks=checks))


if __name__=='__main__':
    import sys
    replay(Path(sys.argv[1]),int(sys.argv[2]),float(sys.argv[3]) if len(sys.argv)>3 else 1.4)
