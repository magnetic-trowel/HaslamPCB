# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reciprocal feedback pickup from the broadband five-port solution."""
import numpy as np
from scipy import sparse
from scipy.sparse.csgraph import dijkstra,connected_components
from scipy.spatial.distance import cdist
import shapely as sh
from fab11 import load,shape_board,Process
from package15b import require,network
from stage15 import ASSUMPTIONS
from noise16i import evaluate,transfer,score as original


def feedback(board,pads,height):
    # Shortest conductive path through FB lands, vias and routed strokes.
    # Split the graph at the closest points of touching shapes.
    shapes,points,layers = [],[],[]
    def add(g,z,p):
        shapes.append(g)
        points.append([p])
        layers.append(z)
    for k in ['R2.1',next(k for k,(n,_) in pads.items() if k.startswith('U1.') and n=='FB')]:
        g = pads[k][1]
        add(g,0,g.centroid.coords[0])
    for t in board.tracks:
        if t.net=='FB':
            add(sh.LineString([t.start,t.end]).buffer(t.width/2),int(t.layer=='B.Cu'),t.start)
    for v in board.vias:
        if v.net=='FB':
            add(sh.Point(v.x,v.y).buffer(v.size/2),2,(v.x,v.y))
    for k,(n,g) in pads.items():
        if n=='FB' and k!='R2.1' and not k.startswith('U1.'):
            add(g,0,g.centroid.coords[0])
    for i,g in enumerate(shapes):
        for j,b in enumerate(shapes[:i]):
            if layers[i]!=layers[j] and 2 not in (layers[i],layers[j]):
                continue
            if g.intersects(b):
                pt = g.intersection(b).representative_point().coords[0]
                points[i].append(pt)
                points[j].append(pt)
    ids,edges = {},{}
    for z,group in zip(layers,points):
        nodes = [ids.setdefault((*p,height*(1-l)),len(ids)) for p in group
                 for l in ([0,1] if z==2 else [z])]
        for i in nodes:
            for j in nodes:
                if i!=j:
                    edges[i,j] = 1.
    xyz = np.array(list(ids))
    require(edges,'missing sense routing')
    i,j = map(np.array,zip(*edges))
    G = sparse.csr_matrix((np.linalg.norm(xyz[i]-xyz[j],axis=1),(i,j)),shape=(len(ids),)*2)
    start,end = (ids[(*p[0],height)] for p in points[:2])
    distance,prev = dijkstra(G,indices=start,return_predecessors=True)
    require(np.isfinite(distance[end]),'open FB sense path')
    path = [end]
    while path[-1]!=start:
        path.append(prev[path[-1]])
    return xyz[path[::-1]]*.001


def virtual(mesh,pads):
    """Unit current from the lower divider ground to the package ground.
    Solve continuous piecewise-linear surface conduction on sheets and barrels.
    """
    ids = np.flatnonzero(np.asarray(mesh.nets)=='GND')
    faces = mesh.xyz[ids]
    xyz,inv = np.unique(faces.reshape(-1,3).round(11),axis=0,return_inverse=True)
    tri = inv.reshape(-1,3)
    u,v = faces[:,1]-faces[:,0],faces[:,2]-faces[:,0]
    n = np.cross(u,v)
    area = np.linalg.norm(n,axis=1)/2
    grad = np.cross(n[:,None,:],np.roll(faces,1,axis=1)-np.roll(faces,-1,axis=1))/(4*area[:,None,None]**2)
    local = grad @ grad.transpose(0,2,1)*(area/mesh.sheet[ids])[:,None,None]
    K = sparse.coo_matrix((local.ravel(),(np.repeat(tri,3,axis=1).ravel(),np.tile(tri,(1,3)).ravel())),
                          shape=(len(xyz),)*2).tocsr()
    top = xyz[:,2].max()
    def nearest(g):
        p = np.r_[np.array(g.centroid.coords[0])*.001,top]
        return np.linalg.norm(xyz-p,axis=1).argmin()
    a = nearest(pads['R2.2'][1])
    sinks = np.unique(tri[np.array([mesh.pads[i]>=0 and mesh.electrodes[mesh.pads[i]].name.startswith('U1.') for i in ids])])
    labels = connected_components(K,directed=False)[1]
    sinks = sinks[labels[sinks]==labels[a]]
    require(len(sinks),'no package ground return')
    free = labels==labels[a]
    free[sinks] = False
    p = np.zeros(len(xyz))
    b = np.zeros(len(xyz))
    b[a] = 1.
    if free[a]:
        p[free] = sparse.linalg.spsolve(K[free][:,free],b[free])
    require(np.isfinite(p).all() and np.max(abs((K @ p-b)[free]),initial=0)<1e-6,'return FEM residual')
    # Integrated virtual current vectors, SI ampere metres per unit drive.
    w = -np.einsum('ni,nij->nj',p[tri],grad)*(area/mesh.sheet[ids])[:,None]
    require(np.isclose(np.sum(np.sum(w*w,axis=1)*mesh.sheet[ids]/area),p[a],atol=1e-10),'return energy')
    terminal = (b-K @ p)[sinks] @ xyz[sinks]
    return ids,w,xyz[a],terminal,float(p[a])


def pickup(path,f,step=.00045,*,receiver=None,process=None):
    board = load(path)
    _,_,pads,_,_,_ = shape_board(path,process or Process(),board=board)
    mesh = f['domain'].mesh
    src = f['sources']
    ids,w,start,end,resistance = virtual(mesh,pads)
    path = feedback(board,pads,f['domain'].top)
    # Opposite orientation on FB. Close at the component and package.
    points = np.vstack((end,path[::-1],start))
    pieces = np.vstack([np.linspace(a,b,max(1,int(np.ceil(np.linalg.norm(b-a)/step))),endpoint=False)
                        for a,b in zip(points,points[1:])]+[start])
    area = src.volume/mesh.thickness
    centers = mesh.xyz.mean(axis=1)
    moments = src.factors[:,:3]*np.sqrt(area/mesh.sheet)[:,None,None]
    # Project the reciprocal vector potential once onto all diffusion modes.
    r = np.einsum('ij,ijk,i->k',w,moments[ids],mesh.sheet[ids]/area[ids])
    m = np.zeros_like(centers)
    probes = np.vstack((centers[ids],(pieces[1:]+pieces[:-1])/2))
    lengths = np.vstack((w,np.diff(pieces,axis=0)))
    radius = np.r_[area[ids]/(4*np.pi),np.zeros(len(pieces)-1)]
    if receiver is not None:
        receiver.update(probes=probes.tolist(),lengths=lengths.tolist(),radius=radius.tolist(),
                        top=float(f['domain'].top))
    for j in range(0,len(probes),128):
        sl = slice(j,j+128)
        d2 = cdist(probes[sl],centers,'sqeuclidean')
        kernel = 1e-7/np.sqrt(d2+area[None,:]/(4*np.pi)+radius[sl,None])
        m += kernel.T @ lengths[sl]
    mutual = np.einsum('ij,ijk->k',m,moments)
    return r,mutual,src.model,resistance,f['R'],f['L']


def currents(m,row,R,L):
    """Integrate all five port currents on the solved affine intervals."""
    from switch15 import segment
    h = np.arange(1,10)
    s = 2j*np.pi*h
    fs = row['frequency_Hz']
    fac = row['factors']
    circuit = dict(m,io=row['current_A'],L=row['effective_L_H'],dcr=m['dcr']*fac['winding'],
                   switch_factor=fac['switch'])
    if 'host_R' in row:
        R = R.copy()
        R[:2,:2] += np.array(row['host_R'])/(fac['copper']*row['stress'])
    I = np.zeros((len(h),5),complex)
    t = 0.
    events = row['events']
    for j,e in enumerate(events):
        F,P,*_ = segment(circuit,R*fac['copper']*row['stress'],L,row['vin'],e['a'],e['b'],row['stress'])
        x = np.r_[e['start'],1.]
        y = np.r_[events[(j+1)%len(events)]['start'],1.]
        rhs = np.exp(-s[:,None]*e['fraction'])*y-x
        sol = np.linalg.solve(F/fs-s[:,None,None]*np.eye(4),rhs[:,:,None])[:,:,0]
        I += (sol @ P.T)*np.exp(-s[:,None]*t)
        t += e['fraction']
    return I*(np.sqrt(2)*np.sinc(h*fs*ASSUMPTIONS['edge_s']))[:,None]


def voltage(circuit,probe,row,freq):
    r,m,model,_,R,L = probe
    rho = row['stress']*row['factors']['copper']
    s = 2j*np.pi*freq
    z = s[:,None]*model.tau/rho
    I = currents(circuit,row,R,L)
    I = np.vstack([I,I[[0,0]]])
    X = np.column_stack((I,(I @ model.g.T)*z/(1+z)))
    return rho*(X @ r),s*(X @ m)


def comparator(m,row,command,phases=128):
    """Current-mode sensitivity experiment. Sweep the relative phase of
    injected noise and limit the current command before the ramp crossing.
    """
    samples = np.fft.ifft(np.r_[0,command],phases).real*(np.sqrt(2)*phases)
    current = row['peak_A']
    slope = (current-row['min_A'])/row['events'][0]['fraction']
    require(slope>0,'missing comparator ramp')
    ref = row['events'][0]['fraction']
    guard = row['frequency_Hz']*ASSUMPTIONS['min_pulse_s']
    # First threshold crossing on a linear current ramp. Interpolate
    # between sample times, keeping the actual minimum pulse.
    t = np.linspace(guard,1-guard,phases+1)
    wave = np.interp((np.arange(phases)[:,None]+t*phases)%phases,
                     np.arange(phases+1),np.r_[samples,samples[0]])
    residual = current+slope*(t-ref)-np.clip(current+wave,0.,m['limit'])
    ix = np.argmax(residual>=0,axis=1)
    ix[~np.any(residual>=0,axis=1)] = phases
    prev = np.maximum(0,ix-1)
    vals = np.arange(phases)
    a,b = residual[vals,prev],residual[vals,ix]
    frac = np.divide(-a,b-a,out=np.zeros_like(a),where=b!=a)
    crossing = np.where(b<0,t[-1],t[prev]+np.clip(frac,0,1)*(t[ix]-t[prev]))
    return dict(edge_shift_s=float(max(abs(crossing-ref))/row['frequency_Hz']),
                duty_span=float(np.ptp(crossing)),clip_fraction=float(np.mean(current+samples>=m['limit'])))


def score(m,rows,field,probe,phases=128,*,plant=None):
    totals,samples = original(m,rows,field)
    c = network(m)
    for row,sample in zip(rows,samples):
        fs = row['frequency_Hz']
        freq = np.r_[np.arange(1,10)*fs,fs-c['target_Hz'],fs+c['target_Hz']]
        ground,magnetic = voltage(m if plant is None else plant,probe,row,freq)
        # Equivalent input from the lower divider lead, referenced to U1.
        disturbance = -(1-c['beta'])*(ground+magnetic)
        V,_ = transfer(m,field,2j*np.pi*freq)
        gain = V[:,1,:-2]/V[:,1,-1,None]
        drive = np.zeros_like(gain)
        h = np.r_[np.arange(1,10),1,1]
        t = 0.
        for e in row['events']:
            u = t+e['fraction']
            coef = (np.exp(-2j*np.pi*h*t)-np.exp(-2j*np.pi*h*u))/(2j*np.pi*h)
            drive += (np.sqrt(2)*coef*np.sinc(h*fs*ASSUMPTIONS['edge_s']))[:,None]*np.array(
                [e['b']*m['vo'],e['a']*row['vin']][:gain.shape[1]])
            t = u
        electric = np.sum(gain*drive,axis=1)
        combined = electric+disturbance
        command = combined[:9]*V[:9,1,-1]*c['gain']/(1+5j*np.arange(1,10))
        band = [0,9,10]
        sample.update(comparator(m,row,command,phases),electric_V=sample['noise_V'],
                      magnetic_V=float(max(abs(magnetic[band]))),ground_V=float(max(abs(ground[band]))),
                      noise_V=float(max(abs(combined[band]))),clock_V=float(abs(combined[0])),
                      harmonics_V=float(np.linalg.norm(combined[:9])),band_V=abs(combined[band]).tolist())
    for k in ('noise_V','clock_V','harmonics_V','magnetic_V','ground_V','electric_V','edge_shift_s','duty_span','clip_fraction'):
        totals[k] = max(s[k] for s in samples)
    return totals,samples
