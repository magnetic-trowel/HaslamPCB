# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Samsung nominal, bias, temperature, ESR and land data from the parts library."""
from functools import lru_cache
from pathlib import Path
import numpy as np
from model18f import require
from kit13 import read


@lru_cache(None)
def data(mpn):
    require(mpn.isalnum(),'invalid capacitor')
    return read(Path(__file__).parent/'parts'/'capacitor'/(mpn+'.json'))


@lru_cache(32768)
def capacitor(mpn,v,temp=25,hz=1e6):
    a = data(mpn)
    params = a['params']
    require(0<=v<=params['rated_V']['max'],'capacitor rating')
    require(params['temperature_min_C']['min']<=temp<=params['temperature_max_C']['max'],'capacitor temperature')
    def curve(key,x):
        values,y = np.asarray(a['curves'][key]['points']).T
        require(values[0]<=x<=values[-1] and np.all(np.diff(values)>0),'outside '+key)
        return float(np.interp(x,values,y))
    t = 'capacitance_vs_temperature'
    scale = (100+curve(t,temp))/(100+curve(t,25))
    typ = curve('capacitance_vs_dc_bias_smallsignal_model',v)*scale
    rated = params['capacitance_uF']
    return dict(typ=typ,low=typ*rated['min']/rated['typ'],high=typ*rated['max']/rated['typ'],
                large_signal=rated['typ']*(1+curve('capacitance_vs_dc_bias',v)/100)*scale,
                esr=.001*curve('esr_vs_frequency',hz))
