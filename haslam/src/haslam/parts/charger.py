# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a linear charger record (class `charger`) in a simulation.

    python -m haslam.parts.charger MPN --rprog 2 --vbat 3.7 [--vin 5] [--ta 25] [--theta 60] [--esr 0]

    operate(record, vbat, rprog, vin, ta, theta, esr)   # one point: current, phase, limit, loss, junction temperature
    charge(record, cell, mah, rprog, ...)               # a whole charge against a cell's open-circuit voltage curve

vbat is the voltage the cell would have without current; esr (ohm) is its series resistance, so the regulated voltage
is reached at vbat+I*esr. The current is the lowest of
  the programmed one (icharge_vs_rprog where the record has it, otherwise prog_gain_V/R_PROG), at most icharge_max_A,
  (vin-vbat)/(rds_on+esr), the pass element fully on,
  (vreg-vbat)/esr, constant voltage,
  what holds the junction at tj_reg_C, or the fold-back of icharge_vs_tj.
Typical values. theta is the board's junction-to-ambient resistance; without it the record's theta_ja_K_W is used, which
is a test-board value. A record with a clock_kHz is a charger with a switching converter: its loss is not (vin-vbat)*I, so
operate refuses it. Not modelled: input current limits, system load of a power-path charger, timers, the thermistor.
"""
import argparse
import sys

from . import library as partlib


def typ(record,key):
    p = record['params'].get(key)
    if p is None:
        return None
    return p['typ'] if 'typ' in p else p['max'] if 'max' in p else p['min']


def programmed_A(record,rprog):
    """Fast charge current for R_PROG in kohm."""
    c = record.get('curves',{}).get('icharge_vs_rprog')
    if c:
        p = sorted(c['points'])
        if not p[0][0]<=rprog<=p[-1][0]:
            raise ValueError(f"{record['mpn']}: the sheet gives currents for {p[0][0]:g} to {p[-1][0]:g} kohm only")
        # I*R is the smooth quantity
        for (a,ia),(b,ib) in zip(p,p[1:]):
            if a<=rprog<=b:
                return (a*ia+(b*ib-a*ia)*(rprog-a)/(b-a))/rprog
    lim = record['params'].get('rprog_kohm',{})
    if not lim.get('min',0)<=rprog<=lim.get('max',1e9):
        raise ValueError(f"{record['mpn']}: R_PROG must be {lim.get('min')} to {lim.get('max')} kohm")
    i = typ(record,'prog_gain_V')/(rprog*1e3)
    top = record['params']['icharge_max_A']
    if i>top.get('max',top.get('typ'))*1.001:
        raise ValueError(f"{record['mpn']}: {i:.3g} A is above the highest charge current")
    return i


def foldback(record,tj):
    """Fraction of the programmed current left at a junction temperature, from icharge_vs_tj."""
    p = record['curves']['icharge_vs_tj']['points']
    if tj<=p[0][0]:
        return 1.
    if tj>=p[-1][0]:
        return 0.
    return min(1.,partlib.interpolate(record,'icharge_vs_tj',tj)/p[0][1])


def operate(record,vbat,rprog,vin=5.,ta=25.,theta=None,esr=0.):
    P = record['params']
    if 'clock_kHz' in P:
        raise ValueError(f"{record['mpn']}: a switching charger; this model covers linear chargers")
    window = P['vin_V']
    if not window.get('min',0)<=vin<=window.get('max',99):
        raise ValueError(f"{record['mpn']}: the input must be {window.get('min')} to {window.get('max')} V")
    assumed = []
    if theta is None:
        theta = typ(record,'theta_ja_K_W')
        if theta is None:
            raise ValueError(f"{record['mpn']}: the record has no theta_ja_K_W, give theta")
        assumed.append(f'theta_ja {theta:g} K/W of the data sheet board')
    fast,vreg,vpre = programmed_A(record,rprog),typ(record,'vreg_V'),typ(record,'vprecharge_V')
    phase,limit = 'fast','programmed'
    want = fast
    if vpre and vbat<vpre:
        want,phase = fast*typ(record,'iprecharge_ratio'),'precharge'
    ron = typ(record,'rds_on_mohm')
    if ron is None:
        assumed.append('no on-resistance in the record: dropout not checked')
    elif (vin-vbat)/(ron*1e-3+esr)<want:
        want,limit = max(0.,(vin-vbat)/(ron*1e-3+esr)),'dropout'
    if vbat>=vreg:
        want,phase = 0.,'full'
    elif esr and (vreg-vbat)/esr<want:
        want,phase,limit = (vreg-vbat)/esr,'constant voltage','voltage'
    iq = (typ(record,'quiescent_uA') or 0)*1e-6
    loss = lambda i:(vin-vbat-i*esr)*i+vin*iq
    tj = lambda i:ta+theta*loss(i)
    i = want
    reg = typ(record,'tj_reg_C')
    if 'icharge_vs_tj' in record.get('curves',{}):
        allowed = lambda i:fast*foldback(record,tj(i))
    elif reg is not None:
        allowed = lambda i:want if tj(i)<=reg else 0.
    else:
        allowed = lambda i:want
        assumed.append('no thermal regulation in the record: not applied')
    if allowed(want)<want:
        lo,hi = 0.,want
        for _ in range(60):
            mid = (lo+hi)/2
            lo,hi = (mid,hi) if allowed(mid)>=mid else (lo,mid)
        i,limit = lo,'thermal'
    if phase=='constant voltage' and i<=fast*(typ(record,'iterm_ratio') or 0):
        phase = 'terminated'
    return dict(current_A=i,phase=phase,limit=limit,loss_W=loss(i),tj_C=tj(i),programmed_A=fast,assumed=assumed)


def charge(record,cell,mah,rprog,vin=5.,ta=25.,theta=None,esr=.1,steps=400):
    """Charge a cell from the first to the termination point. cell: (state of charge 0..1, open-circuit V), rising.

    Returns [(hours, state of charge, terminal V, A, phase, limit)]; ends at termination or at full."""
    out,hours = [],0.
    top = cell[-1][0]
    ds = (top-cell[0][0])/steps
    for k in range(steps+1):
        s = min(top,cell[0][0]+k*ds)
        (a,va),(b,vb) = next((p,q) for p,q in zip(cell,cell[1:]) if s<=q[0]+1e-12)
        v = va+(vb-va)*(s-a)/(b-a)
        o = operate(record,v,rprog,vin,ta,theta,esr)
        out.append((hours,s,v+o['current_A']*esr,o['current_A'],o['phase'],o['limit']))
        if o['phase'] in ('terminated','full') or o['current_A']<=0:
            break
        hours += ds*mah*1e-3/o['current_A']
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    for k,d in (('rprog',None),('vbat',None),('vin',5.),('ta',25.),('theta',None),('esr',0.)):
        ap.add_argument('--'+k,type=float,default=d,required=k in ('rprog','vbat'))
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'charger'/partlib.filename(a.mpn))
    o = operate(r,a.vbat,a.rprog,a.vin,a.ta,a.theta,a.esr)
    print(f"{o['current_A']*1e3:.0f} mA of {o['programmed_A']*1e3:.0f} programmed, {o['phase']}, limit: {o['limit']}; {o['loss_W']:.2f} W, TJ {o['tj_C']:.0f} C")
    for x in o['assumed']:
        print('assumed:',x)


if __name__=='__main__':
    sys.exit(main())
