# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Stock-aware research selection. No distributor lock or implicit authorization."""
from functools import lru_cache
from partlib import ROOT,load,filename,check,missing
from catalog13 import require

ADI = 'LTC3549EDCB#TRPBF'
TI = 'TPS62260DDCR'
FLY = 'LT8302ES8E#PBF'
MICRO = 'LT1615ES5#TRMPBF'
ENGINES = {ADI:'buck',TI:'buck',FLY:'flyback',MICRO:'flyback-envelope'}


@lru_cache(None)
def card(part):
    p = ROOT/'controller'/filename(part)
    record = load(p)
    require(not check(record,p) and not missing(record) and record['mpn']==part,'invalid part evidence')
    return record


def select(spec):
    require(type(spec.get('isolated'))==bool,'state isolation requirement')
    lo,hi = spec['vin_V']
    v = spec['vout_V']
    require(0<lo<=hi and v>0 and spec['rated_W']>0,'invalid supply')
    candidates,reasons = [],{}
    for part,engine in ENGINES.items():
        x = card(part)
        params = x['params']
        why = []
        if not any(s.get('count',0)>0 for s in x['stock']):
            why.append('no indexed stock')
        if lo<params['vin_V']['min'] or hi>params['vin_V']['max']:
            why.append('input voltage')
        if spec['isolated'] and engine=='buck':
            why.append('shared ground')
        if engine=='buck':
            if lo<=v or v<=params['reference_V']['typ'] or spec['rated_W']/v>params['output_limit_A']['max']:
                why.append('buck conversion or current')
            if lo<=params['vin_V']['min']:
                why.append('no allowance for input path drop')
        if engine=='flyback-envelope':
            why.append('no isolated production feedback implementation')
        if engine=='flyback' and (lo<9 or hi>36 or spec['rated_W']>10 or v>24):
            why.append('outside characterized research range')
        if why:
            reasons[part] = why
        else:
            candidates.append(part)
    return dict(candidates=candidates,excluded=reasons,scope='Available implemented envelopes only. '
                'Availability is a distributor snapshot. Verify lifecycle and inventory before purchase.',
                release=False)


def device(part,nets,body):
    p = card(part)['package']
    require(len(nets)==len(p['lands_mm']),'missing terminal')
    return dict(package=p['name'],value=part,body=body,lands=p['lands_mm'],
                pins={str(i+1):net for i,net in enumerate(nets)})
