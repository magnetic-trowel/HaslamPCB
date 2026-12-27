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
from haslam.physics.electrostatic import EPS, maxwell


def wiring(path,process=None):
    board = load(path)
    process = process or Process()
    _,cu,_,_,foil,gap = shape_board(path,process,board=board)
    names = sorted({n for n,z in cu})
    # Series trace approximation for the external passive branches.
    rl = {n:np.zeros(2) for n in names}
    for t in board.tracks:
        h = foil[int(t.layer=='B.Cu')]
        l = dist(t.start,t.end)
        rl[t.net] += [1.724e-5*l/((t.width-2*process.etch)*h),2e-10*l*np.arcsinh(2*gap/(t.width-2*process.etch+h))]
    for v in board.vias:
        rl[v.net] += [1.724e-5*gap/(pi*v.drill*process.plating),2e-10*gap*np.arcsinh(2*gap/v.drill)]
    return board,cu,rl,gap,process.er


def field(path,pitch=.125,*,adaptive=False,process=None):
    _,cu,rl,gap,er = wiring(path,process)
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
