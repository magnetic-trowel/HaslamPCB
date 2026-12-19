# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Two-surface electrostatic screen and small-signal external controller network."""
from math import dist,pi
import numpy as np
import shapely as sh
from scipy import sparse
from fab11 import Process,shape_board,load
from control15b import parameters
from package15b import parts,network,require
from stage15 import ASSUMPTIONS

AXES = ('loss_W','ripple_V','max_C','headroom_A','noise_V','phase_deg')
VICTIMS = ('FB','COMP','CZ','VCC','BOOT','BST1','BST2')
RETURN = dict(BOOT='SW',BST1='LX',BST2='SW',VCC='GND')
EPS = 8.8541878128e-15  # F/mm


def maxwell(cu,gap,pitch,er,*,adaptive=False):
    """Kron reduction of two linked sheets. Neumann exterior. Linear vertical
    flux in the core, constant lateral field in each half and a fringe air
    volume stack. Aggregate empty cells away from copper to limit factor fill.
    """
    require(np.isfinite([pitch,gap,er]).all() and min(pitch,gap)>0 and er>=1,'invalid field dimensions')
    names = sorted({n for n,z in cu})
    x,y,u,v = sh.total_bounds(list(cu.values()))
    pad = max(3.,2*gap)
    a = np.arange(x-pad,u+pad,pitch)
    b = np.arange(y-pad,v+pad,pitch)
    ids = np.full((2,len(b),len(a)),-1,np.int32)
    for (net,z),g in cu.items():
        l,t,r,d = g.bounds
        i,j = a.searchsorted([l,r],side='left')
        h,k = b.searchsorted([t,d],side='left')
        sh.prepare(g)
        view = ids[int(z=='B.Cu'),h:k+1,i:j+1]
        view[sh.intersects_xy(g,a[i:j+1],b[h:k+1,None])] = names.index(net)
    n = len(names)
    require(len(np.unique(ids[ids>=0]))==n,'unresolved conductor')
    from scipy.ndimage import maximum_filter
    free = ids<0
    z,j,i = np.where(free)
    group = (z*len(b)+j//4)*len(a)+i//4
    fine = maximum_filter((~free).any(axis=0),size=11)[j,i]
    group[fine] = ids.size+np.arange(fine.sum())
    ids[free] = n+np.unique(group,return_inverse=True)[1]
    widths = np.ones(ids.shape,np.int8)
    widths[z[~fine],j[~fine],i[~fine]] = 4
    links = []
    for axis in range(3):
        q = ids.swapaxes(0,axis)
        l,r = q[:-1],q[1:]
        keep = l!=r
        if axis:
            size = widths.swapaxes(0,axis)
            weight = er*gap/(size[:-1]+size[1:])[keep]
        else:
            weight = np.full(keep.sum(),er*pitch**2/gap)
        links.append((l[keep],r[keep],weight))
    # Exterior air can carry fields over an intervening grounded trace.
    # Stack expanding control volumes above and below the metal. Each
    # parent receives vertical flux from the full area of its children.
    count = int(ids.max())+1
    if adaptive:
        # Resolve a third core potential where an auxiliary conductor
        # meets a different potential across or beside the dielectric.
        # A half-depth slab on each surface becomes a quarter-depth
        # slab here. The remaining half belongs to the new midplane.
        sensitive = np.isin(ids,[names.index(n) for n in ('FB','COMP','CZ') if n in names]).any(axis=0)
        patch = maximum_filter(sensitive,size=2*max(1,round(gap/pitch))+1)
        middle = np.full(patch.shape,-1,np.int32)
        middle[patch] = np.arange(count,count+patch.sum())
        count += patch.sum()
        links = []
        for face,size in zip(ids,widths):
            links.append((face[patch],middle[patch],np.full(patch.sum(),2*er*pitch**2/gap)))
            for axis in (0,1):
                q = face.swapaxes(0,axis)
                u = size.swapaxes(0,axis)
                v = patch.swapaxes(0,axis)
                keep = q[:-1]!=q[1:]
                weight = er*gap/(u[:-1]+u[1:])*np.where(v[:-1]&v[1:],.5,1.)
                links.append((q[:-1][keep],q[1:][keep],weight[keep]))
        links.append((ids[0,~patch],ids[1,~patch],np.full((~patch).sum(),er*pitch**2/gap)))
        for axis in (0,1):
            q = middle.swapaxes(0,axis)
            keep = (q[:-1]>=0)&(q[1:]>=0)
            links.append((q[:-1][keep],q[1:][keep],np.full(keep.sum(),er*gap/2)))
    for face in ids:
        below = face
        h = 0.
        step = 1
        for scale in (max(2,round(.75/pitch)),2,2,2,2):
            rows,cols = below.shape
            above = np.arange(count,count+((rows+scale-1)//scale)*((cols+scale-1)//scale),
                              dtype=np.int32).reshape((rows+scale-1)//scale,-1)
            count += above.size
            width = step*pitch
            depth = width*scale
            dx = np.minimum(step,len(a)-np.arange(cols)*step)*pitch
            dy = np.minimum(step,len(b)-np.arange(rows)*step)*pitch
            target = above[np.arange(rows)[:,None]//scale,np.arange(cols)//scale]
            links.append((below.ravel(),target.ravel(),(dy[:,None]*dx*2/(depth+h)).ravel()))
            step *= scale
            for axis,span in enumerate((len(a),len(b))):
                q = above.swapaxes(0,axis)
                widths = np.minimum(step,span-np.arange(q.shape[1])*step)*pitch
                links.append((q[:-1].ravel(),q[1:].ravel(),np.tile(widths,len(q)-1)))
            below,h = above,depth
    l,r,w = map(np.concatenate,zip(*links))
    mat = sparse.coo_matrix((w,(l,r)),shape=(count,)*2).tocsc()
    mat += mat.T
    mat = sparse.diags(np.asarray(mat.sum(axis=1)).ravel())-mat
    block = mat[n:,:n].toarray()
    try:
        lu = sparse.linalg.splu(mat[n:,n:].tocsc(),permc_spec='COLAMD',diag_pivot_thresh=0.,
                                options=dict(SymmetricMode=True))
        X = lu.solve(block)
    except RuntimeError as exc:
        raise ValueError('electrostatic factorization failed') from exc
    C = EPS*(mat[:n,:n].toarray()-block.T@X)
    require(np.allclose(C,C.T,rtol=1e-8,atol=1e-23) and np.max(C-np.diag(C.diagonal()))<1e-22
            and max(abs(C.sum(axis=1)))<1e-21,'nonpassive capacitance matrix')
    C = np.minimum(0.,(C+C.T)*.5)
    np.fill_diagonal(C,-C.sum(axis=1))
    return names,C


def wiring(path):
    board = load(path)
    process = Process()
    _,cu,_,_,foil,gap = shape_board(path,process,board=board)
    names = sorted({n for n,z in cu})
    # Series trace approximation for the external passive branches.
    rl = {n:np.zeros(2) for n in names}
    for t in board.tracks:
        h = foil[int(t.layer=='B.Cu')]
        l = dist(t.start,t.end)
        rl[t.net] += [1.724e-5*l/(t.width*h),2e-10*l*np.arcsinh(2*gap/(t.width+h))]
    for v in board.vias:
        rl[v.net] += [1.724e-5*gap/(pi*v.drill*process.plating),2e-10*gap*np.arcsinh(2*gap/v.drill)]
    return board,cu,rl,gap,process.er


def field(path,pitch=.125,*,adaptive=False):
    _,cu,rl,gap,er = wiring(path)
    names,C = maxwell(cu,gap,pitch,er,adaptive=adaptive)
    return names,C,rl


def transfer(m,field,s):
    names,C,rl = field
    nets = [n for n in VICTIMS if n in names]
    src = [n for n in ('SW','LX') if n in names]
    i = list(map(names.index,nets))
    j = list(map(names.index,src))
    p = parts(m)
    def impedance(n):
        r,l = rl[n]
        return r+s*l
    r1,r2,rc,cc,cp = [float(p[n]['value']) for n in ('R1','R2','R3','C3','C4')]
    gm = network(m)['gm']
    Y = s[:,None,None]*C[np.ix_(i,i)]
    B = np.zeros((len(s),len(i),len(j)+2),complex)
    B[:,:,:len(j)] = -s[:,None,None]*C[np.ix_(i,j)]
    fb,comp,cz = range(3)
    Y[:,fb,fb] += 1/(r1+impedance('FB'))+1/r2
    B[:,fb,-2] = 1/(r1+impedance('FB'))
    B[:,comp,-1] = gm
    Y[:,comp,fb] += gm
    y = 1/(rc+impedance('COMP')+impedance('CZ'))
    Y[:,comp,comp] += y+s*cp
    Y[:,cz,cz] += y+s*cc
    Y[:,comp,cz] -= y
    Y[:,cz,comp] -= y
    drive = {}
    for n in nets[3:]:
        ref = RETURN[n]
        cap = float(p[dict(VCC='C2',BOOT='C7',BST1='C7',BST2='C8')[n]]['value'])
        Z = impedance(n)+1/(s*cap)
        drive[n] = Z
        k = nets.index(n)
        Y[:,k,k] += 1/Z
        if ref in src:
            B[:,k,src.index(ref)] += 1/Z
    response = np.linalg.solve(Y,B)
    require(np.isfinite(response).all(),'nonfinite external transfer')
    return response,drive


def evaluate(m,row,f):
    fs = row['frequency_Hz']
    h = np.arange(1,10)
    offset = network(m)['target_Hz']
    freq = np.r_[h*fs,fs-offset,fs+offset]
    V,drive = transfer(m,f,2j*pi*freq)
    amps = np.zeros((len(h),V.shape[2]-2),complex)
    t = 0.
    for e in row['events']:
        u = t+e['fraction']
        c = (np.exp(-2j*pi*h*t)-np.exp(-2j*pi*h*u))/(2j*pi*h)
        amps += (np.sqrt(2)*c*np.sinc(h*fs*ASSUMPTIONS['edge_s']))[:,None]*np.array(
            [e['b']*m['vo'],e['a']*row['vin']][:amps.shape[1]])
        t = u
    # Refer the coherent disturbance to a differential amplifier input.
    gain = V[:,1,:-2]/V[:,1,-1,None]
    noise = abs((gain[:len(h)]*amps).sum(axis=1))
    band = abs(gain[[0,-2,-1]]@amps[0])
    response = (V[:len(h),:,:-2]@amps[:,:,None])[:,:,0]
    p = parts(m)
    r1,r2,rc = [float(p[n]['value']) for n in ('R1','R2','R3')]
    _,_,rl = f
    aux = m['vo']**2/(r1+r2+rl['FB'][0])+row['vin']**2/sum(float(p[n]['value']) for n in ('R5','R6'))
    aux += np.sum(abs(response[:,0])**2)*(1/r1+1/r2)
    aux += np.sum(abs(response[:,1]-response[:,2])**2)/rc
    # The averaged plant is used below Nyquist only.
    freqs = np.geomspace(1,fs/2,256)
    s = 2j*pi*freqs
    vin,v,y,cap,L,r,gm,g,beta,_,_,_,_,_,w,_,_ = parameters(m,row)
    plant = 1/(s*cap+y)
    if row['mode']!='buck':
        current = (row.get('current_A',m['io'])*v+row['loss_W']-row['edge_W'])/vin
        plant = (vin-2*current*r-s*L*current)/(v*(s*cap+2*y))
    H = -transfer(m,f,s)[0][:,1,-2]*g*plant/(1+s/w)
    mag = np.log(abs(H))
    phase = np.unwrap(np.angle(H))*180/pi
    roots = np.flatnonzero((mag[:-1]>=0)!=(mag[1:]>=0))
    require(len(roots)>0,'missing loop crossover')
    x = -mag[roots]/(mag[roots+1]-mag[roots])
    margin = 180+phase[roots]+x*np.diff(phase)[roots]
    return dict(noise_V=float(max(band)),clock_V=float(noise[0]),harmonics_V=float(np.linalg.norm(noise)),
                phase_deg=float(min(margin)),aux_W=float(aux),band_V=band.tolist(),
                susceptibility_V_V=float(np.linalg.norm(gain[[0,-2,-1]],axis=1).max()),
                drive_ohm={n:float(abs(z[0])) for n,z in drive.items()},
                crossover_Hz=(freqs[roots]*(freqs[1]/freqs[0])**x).tolist())


def score(m,rows,f):
    samples = [evaluate(m,x,f) for x in rows]
    metrics = {k:float((min if k=='phase_deg' else max)(x[k] for x in samples))
               for k in ('noise_V','phase_deg','aux_W','harmonics_V','susceptibility_V_V','clock_V')}
    losses = [x['loss_W']+y['aux_W'] for x,y in zip(rows,samples)]
    metrics.update(loss_W=max(losses),efficiency=min(1/(1+l/(m['vo']*x['current_A'])) for x,l in zip(rows,losses)))
    return metrics,samples
