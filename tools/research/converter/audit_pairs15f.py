# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the strongest edge warning on each archived failed mesh."""
from pathlib import Path
import sys
import numpy as np
from kit13 import read,save
from board15 import StageBoard,file_hash,require
from package15b import drives
from adaptive15e import adapt
from broad15b import BAND
from energy15f import preflight,geometry_data,near,integrate
from strips15f import strips,shared


def measure(path,r):
    dr = drives(r['model']['kind'])
    mesh = adapt(lambda pitch:StageBoard(path,r['model']['kind'],pitch,True,repair_seams=True).mesh,
                 dr,BAND,4<<30,3.5)[0]
    warning = preflight(mesh)
    i,j = warning['pair']
    pair = mesh.xyz[[i,j]]
    require(i>=0 and np.ptp(pair[:,:,2])==0 and mesh.thickness[i]==mesh.thickness[j],
            'edge unsuitable for reference')
    foil = mesh.thickness[i]
    data = shared(pair)
    diag,args = geometry_data(mesh)
    tri,_,normal,area,_,length,unit,points,offset = args[:9]
    def directed(a,b):
        return near(a,b,True,tri,points,normal,area,length,unit,offset)
    original = (directed(i,j)+directed(j,i))*.5
    def high(order):
        x,w = np.polynomial.legendre.leggauss(order)
        return integrate(np.array([[i,j]]),tri,mesh.thickness,normal,area,length,unit,(x+1)/2,w/2)[0]
    return dict(foil_mm=foil*1000,diagonal=diag[[i,j]].tolist(),
                original=original,corrected=high(10),higher=high(20),sampled=strips(*data,foil,48,sampled=True),
                analytic32=strips(*data,foil,32),reference=strips(*data,foil,64),**warning)


if __name__=='__main__':
    folder,out = map(Path,sys.argv[1:3])
    for file in sorted(folder.glob('b?????.adaptive')):
        if 'failure' not in read(file):
            continue
        dest = out/(file.stem+'.strip')
        if dest.exists():
            continue
        r = read(file.with_suffix('.json'))
        path = file.with_suffix('.kicad_pcb')
        require(file_hash(path)==r['sha'],'changed control')
        save(dest,measure(path,r))
