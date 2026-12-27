# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Research configurations and provenance for the two buck templates."""
from collections import Counter,defaultdict
from dataclasses import dataclass,asdict,replace
from copy import deepcopy
from itertools import product
from circuit9 import circuit,check
from real8c import BOM,VO,Compensation,REFS

STACKS = {'thin':dict(foil=.018,core=.382),'standard':dict(foil=.035,core=1.53),'heavy':dict(foil=.070,core=.66)}
CLOCKS = {('discrete',500):(400,500,600),('integrated',500):(450,500,550),
          ('integrated',1200):(1000,1200,1350)}
COST = {p:(price,stock) for p,_,price,stock in BOM}
COST.update({'TPS62933DRLR':(1.50,14712),'XGL4030-562MEC':(2.21,None),
             'XGL4030-222MEC':(2.21,None)})
SOURCES = {
    'TPS62933DRLR':('texas-instruments/TPS62933DRLR/15853991','tps62933'),
    'LM27402MH/NOPB':('texas-instruments/LM27402MH-NOPB/3478634','lm27402'),
    'CSD17577Q3AT':('texas-instruments/CSD17577Q3AT/4968303','csd17577q3a'),
    BOM[3][0]:('tdk-corporation/CGA5L1X7R1H106K160AC/9555471',None),
    BOM[4][0]:('tdk/C3216X5R1V226M160AC/2792165',None),
}


def source(mpn):
    if not mpn:
        return dict(status='unselected',unit_USD=None,stock=None)
    cost,stock = COST[mpn]
    if mpn in SOURCES:
        item,slug = SOURCES[mpn]
        listing = 'https://www.digikey.com/en/products/detail/'+item
        sheet = ('https://www.ti.com/lit/ds/symlink/'+slug+'.pdf' if slug else
                 'https://product.tdk.com/info/en/documents/chara_sheet/'+mpn+'.pdf')
    else:
        listing = ('https://www.coilcraft.com/en-us/products/power/high-voltage-inductors/'
                   'xgl/xgl4030/'+mpn[:-3].lower()+'/')
        sheet = 'https://www.coilcraft.com/getmedia/032d9c73-4222-482f-b6bc-7808590e27c9/xgl4030.pdf'
    return dict(status='research snapshot',unit_USD=cost,stock=stock,listing=listing,
                datasheet=sheet,observed='2026-12-16',quantity=1)


@dataclass(frozen=True)
class Choice:
    stage: str
    clock: int
    choke: str
    inputs: int
    outputs: int
    scale: int
    series: int
    shunt: int
    sense: str

    @property
    def key(self):
        return '-'.join(map(str,asdict(self).values()))

    @property
    def integrated(self):
        return self.stage=='integrated'

    @property
    def bank(self):
        return REFS[:self.inputs]+(REFS[4:]+('C16','C17'))[:self.outputs]


def choices():
    for ni,no,scale in product((2,4),(1,2),(1,2)):
        for clock,choke in [(500,'472'),(500,'562'),(1200,'222')]:
            yield Choice('integrated',clock,choke,ni,no,scale,0,0,'internal')
        for choke,r,c,sense in product(('472','562'),(820,1000,1200),(68,100),('low','high','hot')):
            yield Choice('discrete',500,choke,ni,no,scale,r,c,sense)


def build(d):
    base = replace(d,outputs=2) if not d.integrated and d.outputs in (3,4) else d
    if base not in set(choices()):
        raise ValueError('unsupported combination')
    comp = Compensation() if d.integrated else Compensation(series_R=d.series,shunt_C=d.shunt*1e-12)
    parts = circuit(d.choke,comp,integrated_khz=d.clock if d.integrated else None)
    for ref in d.bank:
        if ref not in parts:
            parts[ref] = deepcopy(parts['C7'])
    for ref in set(REFS)-set(d.bank):
        del parts[ref]
    for ref in (('R1','R2','R3') if d.integrated else ('R1','R2')):
        v = parts[ref]['ohm']*d.scale
        parts[ref].update(ohm=v,value=f'{v:g}R',tolerance=.001)
    if d.sense in ('high','hot'):
        v = {'472':{'high':10200,'hot':11000},'562':{'high':11300,'hot':12000}}[d.choke][d.sense]
        parts['R11'].update(ohm=v,value=f'{v}R')
    return parts


def auxiliary(d,p,controller=None,*,output=VO,lines=(11,15)):
    if not d.integrated:
        check(p,output)
    upper = p['R1']['ohm']+(p['R2']['ohm'] if d.integrated else 0)
    lower = p['R3' if d.integrated else 'R2']['ohm']
    ref,spread,bias = (.8,.016,150e-9) if d.integrated else (.6,.006,50e-9)
    if controller:
        low,ref,high = controller["feedback_V"]
        spread = max(ref-low,high-ref)
    if abs(ref*(1+upper/lower)-output)>1e-9:
        raise ValueError('feedback mismatch')
    window = [(ref+s*spread)*(1+upper*(1+s*.001)/(lower*(1-s*.001)))+
              s*upper*(1+s*.001)*bias for s in (-1,1)]
    top,bottom = p['R7']['ohm'],p['R8']['ohm']
    en = [vin*bottom/(top+bottom) for vin in lines]
    ss = ref*p['C14']['F']/(5.5e-6 if d.integrated else 3e-6)
    data = dict(divider_V=window,enable_V=en,soft_start_s=ss,
                boot_F=p['C13']['F'],enable_W=max(lines)**2/(top+bottom))
    if d.integrated:
        if p['U1']['pins']['1']!=('' if d.clock==500 else 'GND'):
            raise ValueError('RT setting mismatch')
        data.update(high_trip_min_A=controller["high_min_A"] if controller else 4.2,
                    low_trip_min_A=controller["low_min_A"] if controller else 2.9)
    else:
        data.update(sense_relative_error=check(p,output)['sense_time_error'],
                    trip_at_typical_dcr_high_offset_A=(1.01*p['R11']['ohm']*10.5e-6+.005)/p['L1']['dcr_ohm'],
                    nominal_trip_A=check(p,output)['nominal_trip_A'],
                    boot_sag_V=17e-9/p['C13']['F'],bias_drop_V=p['R6']['ohm']*(.006+2*17e-9*600e3))
    return data


def nets_for(parts):
    nets = defaultdict(list)
    for ref,p in parts.items():
        if set(p['pins'])!={str(x[0]) for x in p['lands']}:
            raise ValueError('missing land')
        for pin,net in p['pins'].items():
            if net:
                nets[net].append(ref+'.'+pin)
            elif ref=='T1' and p.get('package')=='EP7' and pin in ('2','3'):
                continue
            elif not (ref=='U1' and pin=='1' and p['functions'][0]=='RT' and
                      (p['mpn']=='TPS62933DRLR' or pin in p.get('open_pins',()))):
                raise ValueError('unintended open pin')
    if any(len(v)<2 for v in nets.values()):
        raise ValueError('floating net')
    return dict(nets)


def records(parts):
    nets = nets_for(parts)
    counts = Counter(p['mpn'] for p in parts.values())
    prices = {k:source(k) for k in counts if k}
    return dict(nets=dict(nets),sources=prices,unselected=counts[None],
                partial_USD=round(sum(counts[k]*s['unit_USD'] for k,s in prices.items()),2),
                shortage=[k for k,s in prices.items() if s['stock'] is not None and s['stock']<counts[k]],
                stock_unknown=[k for k,s in prices.items() if s['stock'] is None])
