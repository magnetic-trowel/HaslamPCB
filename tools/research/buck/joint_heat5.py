# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative two-layer heat transfer for the joint switching experiment."""
import numpy as np
import shapely as sh
from scipy.sparse import csr_matrix
from haslam.em.mesh import Mesh,Via
from haslam.em.thermal import Thermal
from mount5 import load,layers_of


def board_model(path,assembly,contacts,pitch=.1,h=40.,plating=.020,cache=None):
    board = load(path)
    layers = layers_of(board.stackup)
    if (len(layers)!=2 or len(board.outline)!=1 or pitch<=0 or h<=0
            or not np.isfinite([pitch,h,plating]).all() or plating<=0):
        raise ValueError("expected two layers, one outline and positive cooling")
    poly = board.outline[0]
    x,y,u,v = poly.bounds
    nx,ny = round((u-x)/pitch),round((v-y)/pitch)
    if not poly.equals(poly.envelope) or not np.allclose([x+pitch*nx,y+pitch*ny],[u,v]):
        raise ValueError("use rectangular board and integral grid size")
    mesh = Mesh(x,y,nx,ny,pitch,layers)
    mesh.vias = [Via(a.x,a.y,[0,1],0,a.drill,plating*.001) for a in board.vias]
    surface,depth = assembly[1][:2]
    n = len(surface.xyz)
    z = np.array([l.z+.5*l.t for l in layers])
    cells = nx*ny
    rows,cols,weights = [],[],[]
    junctions = {ref:set() for ref in contacts}
    grid = (x,y,nx,ny,pitch)
    previous = cache.get('overlap',{}) if cache is not None else {}
    overlaps = {}
    for j,(tri,pad) in enumerate(zip(surface.xyz*1000,surface.pads)):
        if np.ptp(tri[:,2])>1e-9:
            # A barrel triangle shares its heat between the two layers.
            a,b,c = tri.mean(0)
            iy,ix = mesh.cell(a,b)
            f = (c-z[1])/(z[0]-z[1])
            for layer,weight in enumerate((f,1-f)):
                rows.append(layer*cells+iy*nx+ix)
                cols.append(j)
                weights.append(weight)
            continue
        layer = int(np.argmin(abs(z-tri[0,2])))
        key = grid,tri.tobytes()
        if key in previous:
            iy,ix,fractions = previous[key]
        else:
            shape = sh.Polygon(tri[:,:2])
            x0,y0,x1,y1 = shape.bounds
            a,b = mesh.cell(x0,y0)
            c,d = mesh.cell(x1,y1)
            iy,ix = np.mgrid[max(0,a):min(ny,c+1),max(0,b):min(nx,d+1)]
            left,lower = x+ix*pitch,y+iy*pitch
            area = sh.area(sh.intersection(shape,sh.box(left,lower,left+pitch,lower+pitch)))
            mask = area>1e-14
            iy,ix,fractions = iy[mask],ix[mask],area[mask]/shape.area
        if cache is not None:
            overlaps[key] = iy,ix,fractions
        mesh.lab[layer,iy,ix] = 0
        rows.extend(layer*cells+iy*nx+ix)
        cols.extend([j]*len(ix))
        weights.extend(fractions)
        if pad>=0:
            ref = surface.electrodes[pad].name.split('.')[0]
            if ref in junctions:
                junctions[ref].update((layer,a,b) for a,b in zip(iy,ix))
    transfer = csr_matrix((weights,(rows,cols)),shape=(2*cells,n))
    if not np.allclose(transfer.sum(0),1.,rtol=0,atol=1e-8):
        raise ArithmeticError("copper outside thermal domain")
    if any(not pads or not np.isfinite(contacts[k]) or contacts[k]<=0
           for k,pads in junctions.items()):
        raise ValueError("need thermal resistance and pads for every component")
    links = [(sorted(pads),1/contacts[k],0.) for k,pads in junctions.items()]
    if cache is not None:
        cache['overlap'] = overlaps
        # A sub-grid edit can change overlap weights without changing a
        # single conductance. Keep the factor only on exact input equality.
        key = (grid,tuple((l.name,l.z,l.t) for l in layers),mesh.lab.tobytes(),
               tuple((v.x,v.y,tuple(v.layers),v.drill,v.plating) for v in mesh.vias),
               tuple(board.stackup.gaps),h,
               tuple((tuple(cells),g,ga) for cells,g,ga in links))
        if key==cache.get('thermal_key'):
            return cache['thermal'],transfer
    thermal = Thermal(mesh,board.stackup.gaps,h=h,junctions=links)
    if cache is not None:
        cache.update(thermal_key=key,thermal=thermal)
    return thermal,transfer
