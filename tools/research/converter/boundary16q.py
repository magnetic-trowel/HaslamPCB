# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Two-port host sheet, connector heat transfer and coupled thermal controls."""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from joint16 import require,digest,file_hash


def snapshot(out,key,record,f,rows):
    """Persist converged modal Joule loads separately from the ranked data."""
    mesh = f['thermal']
    loads = np.column_stack(f['capture_heat'])
    require(loads.shape==(mesh.K.shape[0],len(rows)),'heat capture count')
    target = [r['copper_W']+sum(r['component_W'].values()) for r in rows]
    require(np.allclose(loads.sum(0),target,atol=1e-8,rtol=1e-8),'heat transfer')
    path = out/(record['layout']+'.thermal.npz')
    if not path.exists():
        a = mesh.K.tocsc()
        np.savez_compressed(path,data=a.data,indices=a.indices,indptr=a.indptr,
                            points=mesh.tri.points)
    from interference16j import currents
    tones = np.array([currents(record['model'],r,f['R'],f['L'])[:,:2] for r in rows])
    np.savez_compressed(out/(key+'.heat.npz'),watts=loads,tones=tones,model=digest(record['model']),
                        sha=file_hash(out/(key+'.kicad_pcb')))


def load_system(d,layout,key,ref):
    with np.load(d/(layout+'.thermal.npz')) as z:
        A = sp.csc_matrix((z['data'],z['indices'],z['indptr']))
        points = z['points']
    with np.load(d/(key+'.heat.npz')) as z:
        require(str(z['model'])==ref['model'] and str(z['sha'])==ref['sha'],'stale loads')
        return A,points,z['watts'],z['tones']


def incidence(size,edges):
    i,j = np.array(edges).T
    idx = np.arange(len(i))
    return sp.csr_matrix((np.r_[np.ones(len(i)),-np.ones(len(i))],
                          (np.r_[idx,idx],np.r_[i,j])),shape=(len(i),size))


def sheet(host,ports,moments,direct=False):
    """80 x 70 mm plane with an edge slit and four distinct terminal contacts."""
    nx,ny = 17,15
    n = nx*ny
    edges = []
    for y in range(ny):
        for x in range(nx):
            i = x+y*nx
            if x+1<nx and not (x==host['slot']+5 and y<ny//2):
                edges.append((i,i+1))
            if y+1<ny:
                edges.append((i,i+nx))
    B = incidence(n,edges)
    lap = (B.T @ B).tocsc()
    thickness = host['foil_um']*1e-6
    ge = thickness/1.724e-8
    # Bilinear pad-to-sheet map. Terminal order J1.1, J1.2, J2.1, J2.2.
    E = np.zeros((n,4))
    for k,(x,y) in enumerate(np.array(ports)/5):
        i,j = int(x),int(y)
        require(0<=i<nx-1 and 0<=j<ny-1,'pad outside host')
        for a in range(2):
            for b in range(2):
                E[(j+b)*nx+i+a,k] = (1-abs(x-i-a))*(1-abs(y-j-b))
    P = E[:,[1,3]].copy()
    P[(host['feed']+3)*nx,0] -= 1
    P[(host['sink']+3)*nx+nx-1,1] -= 1
    P[:,1] *= -1
    if direct:
        # Gauge by mean potential. Assemble each resistor independently.
        G = np.zeros((n,n))
        for i,j in edges:
            G[i,i] += ge
            G[j,j] += ge
            G[i,j] -= ge
            G[j,i] -= ge
        V = np.linalg.solve(G+np.ones_like(G)*ge/n,P)
    else:
        V = np.vstack((np.zeros((1,2)),splu(lap[1:,1:]*ge).solve(P[1:])))
    R = P.T @ V
    # Dissipation includes the off-diagonal current moment, with half of
    # each segment's heat transferred to either end.
    D = B @ V
    watts = ge*np.einsum('ei,kij,ej->ek',D,moments,D)
    heat = .5*(abs(B).T @ watts)
    loss = np.einsum('ij,kij->k',R,moments)
    require(np.allclose(heat.sum(0),loss,atol=1e-10) and watts.min()>-1e-12,'sheet energy')
    area = np.ones((ny,nx))*25e-6
    area[[0,-1],:] *= .5
    area[:,[0,-1]] *= .5
    H = lap*400*thickness+sp.diags(2*host['cooling']*area.ravel())
    def sample(x,y):
        x,y = x/5,y/5
        i,j = int(x),int(y)
        require(0<=i<nx-1 and 0<=j<ny-1,'probe outside sheet')
        return sum(V[(j+b)*nx+i+a]*(1-abs(x-i-a))*(1-abs(y-j-b))
                   for a in range(2) for b in range(2))
    if host['sensitive_mm'] is None:
        return H,E,heat,loss,R,np.zeros(2)
    a,b = host['sensitive_mm']
    return H,E,heat,loss,R,sample(*a)-sample(*b)


def interface(points,pads,size):
    # Constrain the mean temperature over each pad's footprint.
    C = np.zeros((size,len(pads)))
    for k,(x,y) in enumerate(pads):
        r = np.linalg.norm(points-[x,y],axis=1)
        ids = np.flatnonzero(r<=.7)
        if not len(ids):
            ids = [r.argmin()]
        C[ids,k] = 1./len(ids)
    return C


class Reduced:
    def __init__(self,A,C,Q):
        factor = splu(A,permc_spec='MMD_AT_PLUS_A',diag_pivot_thresh=0.,
                      options={'SymmetricMode':True})
        self.T = factor.solve(Q)
        self.W = factor.solve(C)
        self.Z = C.T @ self.W
        self.t = C.T @ self.T

    def solve(self,H,E,heat,link):
        factor = splu(H.tocsc())
        v = factor.solve(heat)
        J = factor.solve(E)
        flux = np.linalg.solve(self.Z+E.T @ J+np.eye(E.shape[1])/link,self.t-E.T @ v)
        return self.T-self.W @ flux,v+J @ flux


def monolithic(A,C,Q,H,E,heat,link):
    U = sp.csc_matrix(np.vstack((C,-E)))
    K = sp.block_diag((A,H),format='csc')+link*(U @ U.T)
    T = splu(K,permc_spec='COLAMD').solve(np.vstack((Q,heat)))
    return T[:len(C)],T[len(C):]


def fit(env,site,host):
    from host16p import screen
    # The tested two-pin connector has a 3.4 mm pitch. Anchor the actual
    # lands on both nets so a reversed supply cannot pass a centre-only test.
    pins = {k+'.'+str(i):[xy[0]+dx,xy[1]] for k,xy in site['anchors'].items()
            for i,dx in enumerate((-1.7,1.7),1)}
    request = {k:host[k] for k in ('sensitive_mm','free_mm','clearance_mm','tolerance_mm')}
    result = screen(env,dict(request,fixed_mm=pins,fit_angles_deg=list(np.arange(16)*22.5)))
    if result['blocked']:
        return
    pose = result['pose']
    c,s = np.cos(np.deg2rad(pose['angle_deg'])),np.sin(np.deg2rad(pose['angle_deg']))
    pads = np.array([env['ports'][k].coords[0] for k in sorted(pins)])
    xy = pads @ np.array([[c,s],[-s,c]])+pose['offset_mm']
    require(np.all(np.linalg.norm(xy-np.array([pins[k] for k in sorted(pins)]),axis=1)
                   <=host['tolerance_mm']+1e-8),'failed pin replay')
    return pads,xy,pose


def response(loss,R,transfer,tones,grid,board):
    signal = np.abs(tones @ transfer)
    return dict(peak_C=(25+np.maximum(grid.max(0),board.max(0))).tolist(),
                added_W=loss.tolist(),mutual_ohm=float(R[0,1]),
                victim_V=float(signal[:,0].max()),nine_V=float(np.linalg.norm(signal,axis=1).max()))


def replay(system,rows,placements,*,direct=False):
    """Fixed waveform and fixed dissipation. The host changes heat spreading."""
    if not placements:
        return {}
    A,points,Q,tones = system
    require(Q.shape[1]==len(rows)==len(tones),'missing cases')
    M = np.array([r['port_moment'] for r in rows])[:,:2,:2]
    C = interface(points,placements[0][2][0],A.shape[0])
    if not direct:
        module = Reduced(A,C,Q)
        require(np.max(np.abs(module.T.max(0)+25-[x['max_C'] for x in rows]))<1e-5,
                'inconsistent isolated thermal loads')
    results = {}
    for idx,host,(pads,xy,pose) in placements:
        H,E,heat,loss,R,transfer = sheet(host,xy,M,direct)
        # Assumed four identical joints with 20 K/W each, outside module K.
        if direct:
            temp,board = monolithic(A,C,Q,H,E,heat,.05)
        else:
            temp,board = module.solve(H,E,heat,.05)
        results[idx] = response(loss,R,transfer,tones,temp,board)
    return results
