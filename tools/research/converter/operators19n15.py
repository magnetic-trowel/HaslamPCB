# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched CPU profile and operator validation on routed sheets."""
import json,time,sys
from pathlib import Path
from statistics import median
import numpy as np
import shapely as sh
from haslam.board.kicad_file import load
from haslam.physics.peec import Green
from haslam.stage import polygon,susceptibility


def inputs(f,prev):
    k=f.stem
    p=prev/k.split('_')[0]/(k.split('_',1)[1]+'.kicad_pcb') if '_' in k else f.with_suffix('.kicad_pcb')
    return load(p),{n:{l:list(sh.from_wkb(v)) for l,v in ls.items()} for n,ls in json.load(open(f)).items()}


def check(f,prev):
    b,fs=inputs(f,prev)
    list(susceptibility.pairs(b))
    mesh,_=polygon.geometry(b,fs,1.)
    args=mesh,.00026,b.stackup.er[0],3<<30
    full=Green(*args,reduced=False)
    small=Green(*args)
    rng=np.random.default_rng(1471)
    q=rng.normal(size=len(full.faces))
    v=rng.normal(size=(len(mesh.xyz),6))
    def solve(g):
        return g.electric(q),g.magnetic(v)
    refs=solve(full)
    err=[np.linalg.norm(a-r)/np.linalg.norm(r) for a,r in zip(solve(small),refs)]
    assert max(err)<1e-11
    s=[[],[]]
    for i in (0,1,1,0,1,0,0,1):
        start=time.process_time()
        for _ in range(6):
            solve((full,small)[i])
        s[i].append((time.process_time()-start)/6)
    sizes=[g.far.nbytes+g.charge_far.nbytes for g in (full,small)]
    return dict(electric=err[0],magnetic=err[1],cpu=list(map(median,s)),spectrum_bytes=sizes)



def paired(f,prev):
    """Time the complete coupled extraction with both implementations."""
    from unittest.mock import patch
    from functools import partial
    from haslam.physics import peec
    b,fs=inputs(f,prev)
    rows=[]
    timings=[]
    for flag in (False,True):
        start=time.process_time()
        with patch.object(peec,"Green",partial(Green,reduced=flag)):
            rows.append(polygon.extract(b,fs,1.0)["rows"])
        timings.append(time.process_time()-start)
    assert rows[0].keys()==rows[1].keys()
    errors=[]
    for k,v in rows[0].items():
        for key in ("risk_V","z","electric"):
            errors.append(np.linalg.norm(np.subtract(rows[1][k][key],v[key]))/max(np.linalg.norm(v[key]),1e-25))
    return dict(cpu=timings,error=max(errors),rows=rows)


if __name__=="__main__":
    prev,out=map(Path,sys.argv[1:3])
    for f in sorted(out.glob("*_*.fills")):
        if "--solve" in sys.argv:
            f.with_suffix(".paired.json").write_text(json.dumps(paired(f,prev)))
            continue
        result=check(f,prev)
        print(f.stem,result,flush=True)
        f.with_suffix(".profile.json").write_text(json.dumps(result))
