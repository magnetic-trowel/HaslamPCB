# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare common-pin flyback assignments and reroute incompatible packages."""
from supply18c import card,device,FLY
from assembly18c import components,require,validate

LT = (FLY,'LT8304ES8E#PBF','LT8304ES8E-1#PBF')
TI = ('LM25183NGUR','LM25184NGUR')


def population(whole,part):
    j = whole['job']
    m = j['model']
    p = card(part)
    a = p['params']
    lo,hi = j['request']['vin_V']
    require(any(s['count']>0 for s in p['stock']) and a['vin_V']['min']<=lo<=hi<=a['vin_V']['max'],'availability or input voltage')
    def v(k):
        return a[k]['typ']
    c = dict(m['controller'],min_on_ns=v('on_time_min_ns'),min_peak_A=v('burst_peak_A'),
             max_peak_A=v('current_limit_A'),blocking_V=v('blocking_V'),ron_ohm=v('high_side_mohm')*.001,
             iq_mA=v('active_uA')*.001,min_rate_Hz=11000 if part.startswith('LT8304') else 12000,
             sample_ns={TI[0]:375,TI[1]:425}.get(part,350))
    m = dict(m,controller=c,family=p['family'],basis='Common switching energy priors with device ratings',
             clock_kHz=[v('clock_kHz')],sleep_uA=v('quiescent_uA'),diode=dict(m['diode'],blocking_V=60.))
    return dict(request=j['request'],model=m)


def parts_for(d,vo,part):
    p = components(d['units'],vo,d['winding']['construction'])
    if part in TI:
        p['U1'] = device(part,'DRAIN RFB VIN VIN INT TC RREF PGND PGND'.split(),[4.5,4.1])
        p['C9'].update(value='10nF',package='0603')
        p['R2']['value'] = '12.1k'
        # Vref/Rset = 100 microamps, as for the LT83xx.
    else:
        p['U1']['value'] = part
    return p
