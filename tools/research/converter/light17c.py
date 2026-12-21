# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pulse model calibrated on M17b only. Sources and domain in converter-m17c.md."""
from profile17b import packets,PRIORS

# TI SLUSEA4D sections 8 and 9.4.3, typical PFM thresholds in amperes.
MINIMUM = {'TPS62932DRLR':.53,'TPS62933DRLR':.75}
SLEEP_mA = .012
# Prior vendor transient points, 5.6 uH nominal, 3.1 V, .1 W.
CALIBRATION = ((10,.5668527717816743),(13,.5862818024718751),(16,.6056546579124689))


def delay():
    # Least-squares propagation time with datasheet intercept held fixed.
    pairs = [((v-3.1)/5.6e-6,i-.53) for v,i in CALIBRATION]
    return sum(s*d for s,d in pairs)/sum(s*s for s,d in pairs)


DELAY_S = delay()


def pulse(mpn,v,vo,L,fs,current,*,floor=None,pulses=1):
    minimum = MINIMUM[mpn]
    slope = (v-vo)/L
    peak = max(minimum+DELAY_S*slope,70e-9*slope) if floor is None else floor
    r = packets(v,vo,L,fs,current,peak,pulses)
    # Internal bias stays on during each complete packet. Inactive intervals
    # use the nonswitching typical, never the shutdown specification.
    active = min(1.,r['frequency_Hz']*max(1/fs,L*r['peak_A']*(1/(v-vo)+1/vo)))
    return dict(r,active_fraction=active,threshold_A=peak)


def adjust(model,v,vo,L,fs,current):
    mpn = model['app']['controller']['mpn']
    overrides = model.get('loss_model',{})
    if model.get('light_load')!='M17c' or mpn not in MINIMUM:
        return packets(v,vo,L,fs,current,model.get('peak_floor_A',.55),model.get('burst_count',1)),overrides
    x = pulse(mpn,v,vo,L,fs,current,floor=model.get('peak_floor_A'),pulses=model.get('burst_count',1))
    a = x['active_fraction']
    bias = [a*i+(1-a)*s for i,s in zip(PRIORS['iq_mA'],[0,SLEEP_mA,.035])]
    return x,{'iq_mA':bias,**overrides}


def stage(m,v):
    custom = m.get('loss_model',{})
    if m.get('light_load')!='M17c':
        return custom
    part = m['card']['mpn']
    if part=='LTC3119':
        # PWM/SYNC high, VIN-fed VCC LDO. Estimate all bias + drive
        # together to avoid double charging the internal gate pulses.
        # G17's 1 MHz operating range motivates a 16 nC effective slope.
        nominal = dict(iq_mA=[0.,0.,0.],gate_nJ=[v*q for q in (8.,16.,24.)])
    elif part=='TPS61088':
        # TI separate VIN and VOUT nonswitching currents in mA.
        # Keep the active high scenario from the switching prior.
        iq = .001+.110*m['vo']/v
        nominal = dict(iq_mA=[iq,iq,max(2.,.003+.250*m['vo']/v)])
    elif part=='TPS55340':
        nominal = dict(iq_mA=[.5,.5,2.])
    else:
        raise ValueError('unsupported M17c controller')
    return {**nominal,**custom}
