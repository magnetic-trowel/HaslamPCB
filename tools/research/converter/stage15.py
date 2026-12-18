# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference CCM power stages. No actual part qualification or production footprints."""
from math import isfinite,isclose
from itertools import product
from catalog13 import require,reviewed

WIDTHS = (.35,.45,.6,.8,1.,1.25,1.5,1.8,2.,2.4)
SPECS = dict(boost=dict(vin_V=[5,9],vout_nominal_V=12,current_out_A=1,topology='boost'),
             crossing=dict(vin_V=[8,16],vout_nominal_V=12,current_out_A=2,topology='buck_boost'))
ASSUMPTIONS = dict(diode_ohm=.018,diode_V=.36,edge_s=8e-9,
                   choke_limit_A=6.,min_pulse_s=50e-9,source_ohm=.025,ambient_C=25,
                   cin_F=22e-6,esr_in=.003,esr_out=.004,
                   heat_transfer_W_m2K=40,contact_K_W=dict(U1=18.,L1=24.,C1=35.,C6=35.,D1=32.))


def states(kind,mode,q):
    """Intervals as (fraction, input high-side, output high-side)."""
    if mode=='boost':
        return [(1-q,1,0),(q,1,1)]
    require(kind=='four','missing input half bridge')
    if mode=='buck':
        return [(q,1,1),(1-q,0,1)]
    require(mode=='crossing','unknown bridge mode')
    return [(.15+q,1,0),(.70,1,1),(.15-q,0,1)]


def modes(kind,vin,vo):
    if kind!='four':
        return ['boost']
    # Prefer single-bridge switching except near unity. The root must also
    # satisfy pulse bounds after accounting for path drops.
    if vin>vo:
        return ['buck','crossing']
    return ['boost','crossing']


def request_spec(request):
    r = {k:x['value'] for k,x in request['requirements'].items()}
    vo = r['vout_nominal_V']
    require(vo>0,'positive rail required')
    io = r.get('current_out_A',r.get('power_out_W',0)/vo)
    cases = {(x['vin_V'],x.get('current_A',x.get('power_W',0)/vo)) for x in request['scenarios'].values()}
    require(all(0<i<=io or isclose(i,io) for _,i in cases),'load outside rated envelope')
    spec = dict(topology=r['topology'],vin_V=r['vin_V'],vout_nominal_V=vo,current_out_A=io)
    partial = [[v,i] for v,i in sorted(cases) if not isclose(i,io)]
    if partial:
        spec['load_cases'] = partial
    return spec


def operating_cases(model):
    for v in model['lines']:
        yield v,model['io']
    for v,i in model.get('load_cases',()):
        yield v,i


def synthesize(spec,eligible=None,extra_lines=()):
    require(set(spec)-{'load_cases'}=={'vin_V','vout_nominal_V','current_out_A','topology'},'unknown or missing stage input')
    require(isinstance(spec['vin_V'],list) and len(spec['vin_V'])==2,'input endpoints')
    lo,hi = spec['vin_V']
    vo,io = spec['vout_nominal_V'],spec['current_out_A']
    require(all(type(x) in (int,float) and isfinite(x) and x>0 for x in (lo,hi,vo,io))
            and lo<=hi and .8<vo<=20 and 3<=lo and hi<=20,'outside reference model')
    kinds = {'boost':['sync','diode'],'buck_boost':['four'],'auto':['sync','diode','four'] if hi<vo else ['four']}
    require(spec['topology'] in kinds,'unknown converter topology')
    require(all(lo<=v<=hi for v in extra_lines),'scenario outside line range')
    lines = {lo,hi,(lo+hi)/2,*extra_lines}
    lines.update(vo*x for x in (.94,.98,1.,1.02,1.06) if lo<vo*x<hi)
    loads = spec.get('load_cases',[])
    require(all(type(i) in (float,int) and type(v) in (float,int) and lo<=v<=hi and 0<i<io
                for v,i in loads) and len({(v,i) for v,i in loads})==len(loads),'invalid partial loads')
    db,_ = reviewed()
    cards = {r['kind']:r for r in db['components'].values() if r.get('role')=='controller'}
    options = []
    for kind,(L,dcr),fs,C in product(kinds[spec['topology']],[(10e-6,.026),(15e-6,.04)],
                                      [400000,600000],[22e-6,47e-6]):
        if kind!='four' and hi>=vo:
            continue
        card = cards[kind]
        if eligible is not None and card['mpn'].lower() not in eligible:
            continue
        v = card['vout_V']
        if not (card['vin_V'][0]<=lo<=hi<=card['vin_V'][1] and
                card['clock_kHz'][0]<=fs/1000<=card['clock_kHz'][1] and
                vo>card['feedback_typ_V'] and (v[0]<=vo<=v[1] if v else vo<card['switch_rating_V'])):
            continue
        limit = min(card['limit_min_A'],ASSUMPTIONS['choke_limit_A'])
        valid = True
        for vin,current in [*((v,io) for v in lines),*loads]:
            r = min(vin,vo)/max(vin,vo)
            half = max(vin,vo)*max(r*(1-r),.18 if kind=='four' else 0)/(2*L*fs)
            mean = max(1,vo/vin)*current
            if mean+half>=limit or mean<=half:
                valid = False
        if valid:
            options.append(dict(card=card,limit=limit,kind=kind,L=L,dcr=dcr,fs=fs,C=C,lines=sorted(lines),vo=vo,io=io))
            if loads:
                options[-1]['load_cases'] = loads
    require(options,'no CCM reference stage within current and voltage domain')
    return options


def circuit(m):
    four = m['kind']=='four'
    diode = m['kind']=='diode'
    def two(a,b,package,value,d,w,h):
        return dict(package=package,value=value,pins={'1':a,'2':b},
                    lands=[[1,-d,0,w,h],[2,d,0,w,h]])
    # Generic two-row switch module. Pin 2 is enable strapped to VIN on boost.
    # The diode version uses pin 4 for output sensing only.
    nets = ['VIN','LX' if four else 'VIN','SW','OUT','GND','FB']
    lands = [[i+1,x,y,1.,.8] for i,(x,y) in enumerate(
        [(-2.7,-1.5),(-2.7,0),(2.7,-1.5),(2.7,0),(-2.7,1.5),(2.7,1.5)])]
    p = dict(U1=dict(package='REFERENCE6',value='RESEARCH-'+m['kind']+'-'+str(m['fs']),
                     pins={str(i+1):n for i,n in enumerate(nets)},lands=lands),
             J1=two('VIN','GND','wire','IN',1.7,2.5,2.5),
             J2=two('OUT','GND','wire','LOAD',1.7,2.5,2.5),
             L1=two('LX' if four else 'VIN','SW','XGL4030',f"{m['L']*1e6:g}u",1.4,1.3,3.4),
             C1=two('VIN','GND','1206','22u',1.4,1.2,1.6),
             C6=two('OUT','GND','1206',f"{m['C']*1e6:g}u",1.4,1.2,1.6),
             R1=two('OUT','FB','0603',f"{(m['vo']/m['card']['feedback_typ_V']-1)*10000:g}",.8,.8,.9),
             R2=two('FB','GND','0603','10000',.8,.8,.9))
    if diode:
        p['D1'] = two('SW','OUT','SOD-123','RECTIFIER',1.5,1.,1.3)
    return p


def ports(kind):
    # Branch currents [source, load, a*iL, b*iL, iL]. Each column is a
    # balanced copper drive on every net, including shared returns.
    fixed = [('L1.2','U1.3')]
    vin = 'L1.1'
    if kind=='four':
        fixed.append(('U1.2','L1.1'))
        vin = 'U1.1'
    output = [('U1.4','C6.1'),('C6.2','U1.5')]
    if kind=='diode':
        output = [('U1.3','D1.1'),('D1.2','C6.1'),('C6.2','U1.5')]
    return [[('J1.1','C1.1'),('C1.2','J1.2')],
            [('C6.1','J2.1'),('J2.2','C6.2')],
            [('C1.1',vin),('U1.5','C1.2')],output,fixed]
