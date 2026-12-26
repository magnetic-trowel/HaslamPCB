# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent harmonic power check and bandwidth sensitivity on selected boards."""
from pathlib import Path
import sys
import numpy as np
from scipy.special import roots_legendre
from scipy.linalg import expm
from switch15 import segment
from broad15b import BAND,extract,coupled
from stage15 import ASSUMPTIONS
from kit13 import read,save
from catalog13 import require


def watts(m,row,f):
    # Reintegrate piecewise currents at Gaussian nodes. Compare port input
    # power with local field heating without using the production Fourier code.
    stress,fac = row['stress'],row['factors']
    rho = stress*fac['copper']
    m = dict(m,fs=row.get('frequency_Hz',m['fs']),L=row.get('effective_L_H',m['L']),
             io=row.get('current_A',m['io']))
    model = dict(m,dcr=m['dcr']*fac['winding'],switch_factor=fac['switch'])
    n = np.arange(1,1+int(BAND/m['fs']))
    u,weights = roots_legendre(2*len(n)+32)
    j = np.zeros((len(n),5),complex)
    elapsed = 0
    for e in row['events']:
        F,P,*_ = segment(model,f['R']*rho,f['L'],row['vin'],e['a'],e['b'],stress)
        d = e['fraction']
        dt = (1+u)*d/2
        x = np.r_[e['start'],1]
        current = np.array([P @ expm(F*(h/m['fs'])) @ x for h in dt])
        j += np.exp((-2j*np.pi*n[:,None])*(elapsed+dt)) @ (current*(d/2*weights[:,None]))
        elapsed += d
    freq = n*m['fs']
    raw = j*np.sqrt(2)
    j *= (np.sqrt(2)*np.sinc(freq*ASSUMPTIONS['edge_s']))[:,None]
    model = f['sources'].model
    z = model.impedance(freq/rho).real
    extra = np.einsum('ni,nij,nj->',j.conj(),z,j).real*rho
    extra -= np.einsum('ni,ij,nj->',raw.conj(),model.R,raw).real*rho
    # Independently apply the real slab factor via sinh/sin. Equal-depth
    # elements share one scale, including the via wall depth group.
    q = 1/(1+rho/(2j*np.pi*freq[:,None]*model.tau))
    x = np.hstack([j,(j @ model.g.T)*q])
    local = f['sources'].factors[:,:4]
    total = np.zeros(len(n))
    for depth in np.unique(f['thickness']):
        a = local[f['thickness']==depth].reshape(-1,x.shape[1])
        power = np.sum(abs(x @ a.T)**2,axis=1)
        total += power
        b = depth*np.sqrt(np.pi*freq*4e-7*np.pi/(rho*1.72e-8))
        factor = b*.5*(np.sinh(b)+np.sin(b))/(np.cosh(b)-np.cos(b))
        extra += rho*((factor-1) @ power)
    residual = max(abs(total-np.einsum('ni,nij,nj->n',j.conj(),z,j).real))*rho
    return dict(correction_W=extra,delta_W=abs(extra-row['ac_increment_W']),port_residual_W=residual)


def verify(folder,names):
    rows = []
    for n in names:
        b = read(folder/(n+'.json'))
        m = b['model']
        path = folder/(n+'.kicad_pcb')
        cold = read(folder/(n+'.cold'))
        require(b['sha']==cold['sha'],'mismatched geometry')
        f = extract(path,m,True,repair_seams=b.get('repair_seams',False))
        half = extract(path,m,True,band=BAND/2,repair_seams=b.get("repair_seams",False))
        for r in cold['rows']:
            if r['stress']==1 or r['vin'] not in (min(m['lines']),max(m['lines']),m['vo']):
                continue
            narrow = coupled(m,half,r['vin'],r['stress'],True)
            rows.append(dict(board=n,vin=r['vin'],mode=r['mode'],**watts(m,r,f),
                        doubled_band_W=r['loss_W']-narrow['loss_W'],doubled_band_C=r['max_C']-narrow['max_C']))
        del f,half
    save(folder/'spectral.json',rows)
    print({k:max(abs(r[k]) for r in rows) for k in list(rows[0])[3:]})


if __name__=='__main__':
    verify(Path(sys.argv[1]),sys.argv[2:])
