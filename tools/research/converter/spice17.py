# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent ngspice nodal solution. Integrate resistive power from branch currents."""
from pathlib import Path
import os,subprocess,tempfile
import numpy as np
from stage15 import ASSUMPTIONS as A
from spice15 import deck
from joint16 import require


def check(m,f,row,n,*,node_pF=2.):
    t = row['stress']
    fac = row['factors']
    dcm = row['mode']=='dcm'
    r = dict(row,mode='boost',q=1-row['q'][0]) if dcm else row
    R = f['R'].copy()
    if 'host_R' in row:
        R[:2,:2] += np.array(row['host_R'])/(t*fac['copper'])
    text = deck(dict(model=m,R=R,L=f['L']),r,n)
    if m['kind']=='diode':
        # Let the rectifier voltage determine turn-off, even at full load.
        text = text.replace('Sd right d 0 gb bh',f"Bd right rect I=max(0,(v(right,rect)-{A['diode_V']})/{A['diode_ohm']*t})\nCnode right 0 {node_pF}p IC={row['vin']}\nRleak right rect 1e9")
    text = text.replace('i(Vbus)','i(Vbus) '+ ' '.join('i(Vs%d)'%i for i in range(5))+' v(ga) v(gb) v(ci) v(co) v(right)')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/'test.cir').write_text(text)
        proc = subprocess.run([os.environ['NGSPICE'],'-b','test.cir'],cwd=path,capture_output=True,timeout=45)
        require(not proc.returncode and (path/'samples.txt').exists(),'ngspice failed '+str((proc.returncode,proc.stdout[-400:],proc.stderr[-160:])))
        values = np.loadtxt(path/'samples.txt').T
    end = 4/row['frequency_Hz']
    times = values[0]
    require(times[-1]>=end*(1-1e-8) and times[0]<.75*end and np.isfinite(values).all(),'short transient')
    x = np.r_[.75*end,times[(times>.75*end)&(times<end)],end]
    y = np.array([np.interp(x,times,z) for z in values[1:]])
    v,i,s = y[:3]
    P = y[3:8]
    a,b = y[8:10]>.5
    ci,co,right = y[10:]
    def mean(z):
        return float(np.dot(z[:-1]+z[1:],np.diff(x))/(.5*end))
    heat = np.sum(P*(R@P),axis=0)*fac['copper']
    heat += A['esr_in']*(P[0]-P[2])**2+A['esr_out']*(P[3]-P[1])**2
    heat += m['dcr']*fac['winding']*i*i
    ron = np.asarray(m['card']['ron_typ_ohm'])*fac['switch']
    sw = np.where(b,ron[0],ron[1] if m['kind']=='sync' else 0.)
    if m['kind']=='four':
        sw = np.where(a,ron[0],ron[1])+np.where(b,ron[2],ron[3])
    heat += sw*i*i
    loss = t*mean(heat)
    if m['kind']=='diode':
        loss += A['diode_V']*mean(P[3])+A['diode_ohm']*t*mean(P[3]**2)
    obs = dict(output_V=mean(v),ripple_V=float(np.ptp(v)),peak_A=float(max(i)),min_A=float(min(i)),conduction_W=loss)
    ref = dict(row,conduction_W=row['loss_W']+row.get('host_W',0)-row['edge_W']-row['ac_increment_W'])
    cap = 1. if t==1 else .8
    stored = .5*((row['effective_L_H']+f['L'][4,4])*i**2+cap*(A['cin_F']*ci**2+m['C']*co**2))
    if m['kind']=='diode':
        stored += .5*node_pF*1e-12*right**2
    drift = (stored[-1]-stored[0])*row['frequency_Hz']
    mismatch = -mean(s)*row['vin']-mean(v)*row['current_A']-A['source_ohm']*mean(s*s)-loss
    return dict(storage_W=float(drift),corrected_W=float(abs(mismatch-drift)),measured=obs,error={k:abs(ref[k]-w) for k,w in obs.items()},
                closure_W=abs(-mean(s)*row['vin']-mean(v)*row['current_A']-A['source_ohm']*mean(s*s)-loss))
