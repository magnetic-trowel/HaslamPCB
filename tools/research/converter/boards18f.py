# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Physical routing for preset converters. Ball grid indices in row-major order."""
from pathlib import Path
from cell18b import parts,layout,DRIVES,field,read,require
from guards18c import measure
from board15 import load

LIB = read(Path(__file__).with_name('catalog18f.json'))
PARTS = {x['mpn']:x for x in LIB['entries']}


def lands(pkg):
    if pkg in ('DRL','DLC','uDFN6'):
        n,x,w,h = {'DRL':(3,.74,.67,.30),'DLC':(4,.65,.60,.25),'uDFN6':(3,.79,.53,.28)}[pkg]
        return [[i+1,x if i>=n else -x,.5*((2*n-i-1 if i>=n else i)-(n-1)/2),w,h] for i in range(n*2)]
    if pkg=='FC8':
        pts = [(-1,-2),(1,-2),(0,-1),(-1,0),(1,0),(0,1),(-1,2),(1,2)]
        return [[i+1,.312*x,.25*y,.25,.25] for i,(x,y) in enumerate(pts)]
    nx,ny,pitch = (2,3,.35) if pkg=='WLCSP6' else (3,2,.4)
    return [[i+1,(i%nx-(nx-1)/2)*pitch,(i//nx-(ny-1)/2)*pitch,.2,.2] for i in range(nx*ny)]


def bom(a,d):
    p = parts(0)
    del p['R2']
    if a.get('set_k') or 'PG' in a['pins']:
        p['R1'].update(value=str(a.get('set_k',100))+'k',pins={'1':'SET','2':'GND'} if 'SET' in a['pins']
                       else {'1':'OUT','2':'PG'})
    else:
        del p['R1']
    p['U1'] = dict(value=a['mpn'],package=a['package'],lands=lands(a['package']),body=[2.3,2.2],
                   pins={str(i):n for i,n in enumerate(a['pins'],1)})
    p['L1'].update(value=d['coil'],package=d['coil'])
    for k,c in [('C1',a['cin']),('C2',d['cout'])]:
        p[k].update(package='0603',value=f'{c:g}u')
    return p


def drives(a):
    # The physical supply pin is distinct from the enable strap.
    vi,gn,sw = {'DRL':(2,1,5),'DLC':(2,1,7),'uDFN6':(1,3,2),
                'FC8':(2,6,5),'WLCSP6':(3,1,4),'WLP6':(1,3,2)}[a['package']]
    mapping = {'U1.'+str(k):'U1.'+str(i) for k,i in zip([1,2,5],[vi,gn,sw])}
    return [[tuple(mapping.get(t,t) for t in edge) for edge in group] for group in DRIVES]


def inspect(path,p):
    b = load(path)
    require(set(p)=={f.ref for f in b.footprints},'BOM mismatch')
    for f in b.footprints:
        require(f.value==p[f.ref]['value'] and {a.number:a.net for a in f.pads}==p[f.ref]['pins'],'terminal mismatch')


def route(path,a,d,seed,parent):
    p = bom(a,d)
    pour = bool(seed%2)
    b = layout(path,seed,0,parent,devices=p,pour=dict(net='GND',radius=8) if pour else None)
    b['quality'] = measure(path,{'VIN','GND','SW','OUT'},pour)
    inspect(path,p)
    return b
