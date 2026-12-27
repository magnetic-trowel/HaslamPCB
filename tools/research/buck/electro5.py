# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M5 thermal experiment. Assumed test coupon, not a routed product."""
from dataclasses import replace
import numpy as np
from haslam.em.mesh import Layer, Mesh, Via
from haslam.em.thermal import Thermal, K_CU
from haslam.materials import barrel_area_mm2
from broadband import stage
from cases45 import CASES
from thermal46 import HeatEngine

# Top contact rectangles (mm), assumed internal-to-contact resistance (K/W).
CONTACTS = {'IC':(10.,6.,12.,8.,18.), 'L1':(14.,6.,18.,10.,24.),
            'Cin':(3.,6.,6.,9.,35.), 'Cout':(19.,6.,22.,10.,35.)}
SITES = dict(QH='IC',QL='IC',GH='IC',GL='IC',L1='L1',Cin='Cin',Cout='Cout')


def fixture(pitch=.1,h=10.,vias=True):
    """Shared thermal layers, four longitudinal test strips and spreading islands."""
    if pitch not in (.2,.1,.05) or not np.isfinite(h) or h<=0:
        raise ValueError("unsupported mesh or cooling")
    m = Mesh(0.,0.,round(24/pitch),round(16/pitch),pitch,
             [Layer('top',.4,.018),Layer('bottom',0.,.018)])
    def area(x,y,u,v):
        return (slice(round(y/pitch),round(v/pitch)),slice(round(x/pitch),round(u/pitch)))
    # Thermal masks only. Clear the electrical coupon on both layers.
    m.lab[1] = 0
    m.lab[1][area(5.8,7.8,10.2,9.8)] = -1
    for k,rect in enumerate([(1,4,6,7.8),(9,3,13,7.8),(13.4,5,18.4,11),
                             (18.8,4,23,12)],1):
        m.lab[0][area(*rect)] = k
    for layer in (0,1):
        for y in (8.,9.):
            m.lab[layer][area(6.,y,10.,y+.4)] = 5
    if vias:
        m.vias = [Via(x,y,[0,1],0,.25) for x in (10.5,11.5) for y in (5.5,6.5)]
    # Distribute the plated wall over intersected cells instead of pinning
    # its entire conductance to one grid point as the pitch shrinks.
    links = []
    angles = (np.arange(2048)+.5)*np.pi/1024
    for via in m.vias:
        radius = (via.drill+via.plating*1000)/2
        area_mm2 = barrel_area_mm2(via.drill,via.plating*1000)
        g = K_CU*area_mm2*1e-6/.000382
        path = np.stack([via.y+radius*np.sin(angles),via.x+radius*np.cos(angles)],axis=1)
        cells,counts = np.unique(np.floor(path/pitch).astype(int),axis=0,return_counts=True)
        for (j,i),count in zip(cells,counts):
            links.append(((0,j,i),(1,j,i),g*count/len(angles)))
    m.vias.clear()  # links already carry the full plated conductance
    junctions = []
    for x,y,u,v,r in CONTACTS.values():
        mask = np.zeros((m.ny,m.nx),bool)
        mask[area(x,y,u,v)] = True
        pads = list(zip(*np.nonzero(mask & (m.lab[0]>=0))))
        if not pads:
            raise ValueError("missing contact")
        junctions.append(([(0,j,i) for j,i in pads],1/r,0.))
    return Thermal(m,[.382],h=h,junctions=junctions,links=links)


def overlap(edges,grid):
    """Conservative fraction of each source interval landing in each thermal cell."""
    local = np.minimum(edges[1:,None],grid[1:])-np.maximum(edges[:-1,None],grid[:-1])
    weights = np.maximum(0.,local)/np.diff(edges)[:,None]
    if not np.allclose(weights.sum(1),1.,atol=1e-11,rtol=0):
        raise ValueError("source outside board")
    return weights


def transfer(board,assembly,heat):
    """Exact filament overlap in XY. Collapse foil depth onto the layer sheet."""
    m = board.m
    x = np.arange(m.nx+1)*m.pitch
    y = np.arange(m.ny+1)*m.pitch
    copper = np.zeros(board.shape)
    averages = []
    for k,(edges,z,length) in enumerate(assembly[1]):
        wx = overlap(np.array([6.,6.+length*1e3]),x)[0]
        wy = overlap(8.2+edges*1e3,y)
        w = heat.copper.reshape(4,len(edges)-1,len(z)-1)[k].sum(axis=1)
        layer = k%2
        copper[layer] += np.outer(w @ wy,wx)
        averages.append(np.outer(np.diff(edges) @ wy/np.ptp(edges),wx))
    _,_,parts = heat.deposit(SITES)
    j = np.array([parts[name] for name in CONTACTS])
    if (np.any(copper[m.lab<0]>1e-14) or
            abs(copper.sum()+j.sum()-heat.onboard)>1e-12):
        raise ArithmeticError("unmapped heat")
    return copper,j,averages


class LocalEngine(HeatEngine):
    def device(self,model,vin):
        b = stage(model,vin)
        ic,l,ci,co = self.local_C
        return replace(b,high=b.high*(1+.004*(ic-20)),low=b.low*(1+.004*(ic-20)),
                       winding=b.winding*(1+.00393*(l-20)),
                       rin=b.rin*(1+.002*(ci-20)),rout=b.rout*(1+.002*(co-20)))


def fixed_point(step,start,tol=.002,limit=24):
    state = np.asarray(start,float)
    for iteration in range(1,limit+1):
        if not np.all(np.isfinite(state) & (state>=-40) & (state<=150)):
            raise ArithmeticError("temperature outside synthetic range")
        updated,result = step(state)
        error = abs(updated-state).max()
        if error<tol and np.all((updated>=-40)&(updated<=150)):
            return dict(result,iterations=iteration,residual_K=float(error),state=updated)
        state = updated
    raise ArithmeticError("thermal feedback unresolved")


def coupled(board,vin=13.,ambient=25.,level='screen',start=25.,*,engine=LocalEngine):
    """Iterate the entire switching orbit with four strip and four part temperatures."""
    if not np.isfinite(ambient) or not -40<=ambient<=150:
        raise ValueError("ambient")
    e = engine(capacity=2)
    def step(t):
        e.copper_C,e.local_C = t[:4],t[4:]
        row,heat = e.solve(CASES['nominal'],level,vin)
        q,j,weights = transfer(board,e.assembly,heat)
        grid,parts = board.solve_j(q,j)
        rejected = board.h*board.p2*grid[[0,-1]].sum()
        if abs(rejected-heat.onboard)>1e-8:
            raise ArithmeticError("energy imbalance")
        strips = [(grid[k%2]*w).sum() for k,w in enumerate(weights)]
        return ambient+np.r_[strips,parts],dict(surface=grid+ambient,watts=heat.onboard,
                parts_W=j,copper_W=q.sum(),line_V=vin,ambient_C=ambient,level=level,
                thermal_balance_W=rejected-heat.onboard,electrical_balance_W=row['balance'],
                valley_A=row['valley_A'],peak_A=row['peak_A'],losses=heat.parts,
                ripple_V=row['values'][4],pair_ohm=row.get('pair_ohm'),
                individual_W=row.get('individual_W'),branch_rms_A=row.get('branch_rms_A'),
                model=type(e).__name__,hardware_validated=False,manufacturing_feasible=None)
    return fixed_point(step,np.full(8,start))


def verify(board,vin=13.,ambient=25.,level='screen',*,engine=LocalEngine):
    a,b = [coupled(board,vin,ambient,level,t,engine=engine) for t in (ambient,120.)]
    delta = max(np.max(abs(a[k]-b[k])) for k in ('state','surface'))
    if delta>.005 or abs(a['watts']-b['watts'])>1e-5:
        raise ArithmeticError("hot and cold starts disagree")
    return dict(a,start_delta_K=delta)
