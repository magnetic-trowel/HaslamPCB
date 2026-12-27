# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Two steady states at each line and process corner. No PFM extrapolation."""
from math import isfinite
from package15b import parts
from broad15b import simulate
from feedback16r import Network
from noise16i import evaluate
from joint16 import require


def supports(m):
    verified = {('sync','TPS61088'):('13','GND'),('four','LTC3119'):('28','VCC')}
    pin = verified.get((m['kind'],m['card']['mpn']))
    return bool(pin and parts(m)['U1']['pins'][pin[0]]==pin[1])


def diode_intervals(m,vin,fs,minimum,drop,residual):
    from scipy.optimize import root
    import numpy as np
    require(m['kind']=='diode' and m['card']['mpn']=='TPS55340','unsupported diode')
    delta = m['vo']+drop-vin
    require(delta>0,'not boost operation')
    # Seed from triangular diode charge. Solve exact charge balance and
    # zero current at the boundary using the periodic switched system.
    t = (2*m['L']*fs*m['io']*delta)**.5/vin
    q = root(residual,[t,t*vin/delta],tol=1e-11)
    a,b = q.x
    require(np.max(np.abs(residual(q.x)))<1e-9 and b>0 and a+b<1,'invalid DCM boundary')
    require(minimum<=a<=m['card'].get('max_duty',1),'requires pulse skipping')
    return float(a),float(b)


def energy(low,high,idle_loss,active_loss,idle):
    require(all(isfinite(x) for x in (low,high,idle_loss,active_loss,idle)) and
            0<low<=high and 0<=idle<=1 and min(idle_loss,active_loss)>=0,'invalid duty profile')
    out = idle*low+(1-idle)*high
    loss = idle*idle_loss+(1-idle)*active_loss
    return dict(output_W=out,loss_W=loss,efficiency=out/(out+loss),
                idle_efficiency=low/(low+idle_loss),active_efficiency=high/(high+active_loss),
                idle_loss_W=idle_loss,active_loss_W=active_loss)


def profile(m,f,contact,h,xy,electric,direct,*,low_W=.1,idle=.95):
    diode = m['kind']=='diode' and m['card']['mpn']=='TPS55340'
    if not diode and not supports(m):
        return dict(unknown='requires discontinuous conduction or unqualified mode')
    field = dict(f,host_network=Network(contact,h,xy,direct),record_ports=True,record_moment=True)
    for key in ('capture_cases','capture_heat','capture_copper'):
        field.pop(key,None)
    levels = []
    for current in (low_W/m['vo'],m['io']):
        model = dict(m,io=current,load_cases=[],forced_pwm_profile=not diode,diode_profile=diode)
        try:
            rows = simulate(model,field,[1.,1.25],direct,retry_transition=True)
        except ValueError as exc:
            if str(exc)=='requires pulse skipping':
                return dict(unknown=str(exc))
            raise
        table = {}
        for row in rows:
            require(abs(row['residual_W'])<1e-7 and not row.get('transition_unresolved'),'unresolved duty point')
            loss = row['loss_W']+row['host_W']+evaluate(model,row,electric)['aux_W']
            table[row['vin'],row['stress']] = loss,row['min_A'],row['mode']
        levels.append(table)
    low,high = levels
    require(low.keys()==high.keys() and low,'unpaired corners')
    active = m['vo']*m['io']
    points = [dict(vin_V=v,stress=s,min_A=low[v,s][1],idle_mode=low[v,s][2],
                   **energy(low_W,active,low[v,s][0],high[v,s][0],idle)) for v,s in low]
    return dict(idle_fraction=idle,low_W=low_W,active_W=active,points=points,
                worst=min(x['efficiency'] for x in points),
                nominal_min=min(x['efficiency'] for x in points if x['stress']==1))
