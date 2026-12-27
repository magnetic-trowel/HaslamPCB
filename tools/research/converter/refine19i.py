# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Mesh and quadrature sensitivity on selected designs after KiCad import."""
from audit19i import ROOT,independent,load,Pool
from field19i import unpack,score,response,HEAT
import numpy as np
import json,sys


def sheet(xy,watts,pitch):
    """Insulated edges, effective one-ounce spreader, 24 W/m²K total."""
    from scipy.fft import dctn,idctn
    from scipy.ndimage import gaussian_filter
    size=np.rint(np.array([112.,82.])/pitch).astype(int)
    heat=np.zeros(size)
    np.add.at(heat,tuple((xy/pitch).astype(int).T),watts)
    heat=gaussian_filter(heat,1.5/pitch)
    lx,ly=[4*np.sin(np.pi*np.arange(n)/(2*n))**2 for n in size]
    eigen=.035e-3*390*(lx[:,None]+ly)+24e-6*pitch**2
    rise=idctn(dctn(heat,norm='ortho')/eigen,norm='ortho')
    np.testing.assert_allclose(24e-6*pitch**2*rise.sum(),watts.sum())
    return float(rise.max())


def refine(job):
    seed,m=job
    folder=ROOT/str(seed)/m
    p=folder/'sun.kicad_pcb'
    b=load(p)
    detail=score(b,*unpack(b),{},as_built=True)
    model=response(b,detail,[],.125)
    modes=[]
    for pitch in (.5,.25):
        modes.append(sheet(model.source,model.power,pitch))
    result=dict(watts=independent(p,.3)['watts'],heat=modes,
                coupling=.1*np.sqrt(model.noise(np.zeros((1,2)))[0]))
    (folder/'refined.json').write_text(json.dumps(result))
    return seed,m,result


if __name__=='__main__':
    with Pool(3) as pool:
        for r in pool.imap_unordered(refine,[(seed,m) for seed in sys.argv[1:] for m in 'ghi']):
            print(r,flush=True)
