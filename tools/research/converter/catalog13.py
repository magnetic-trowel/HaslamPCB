# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Repository-owned evidence and approvals. No packet can supply either."""
import math
import re
from copy import deepcopy
from kit13 import ROOT,read,digest,library,references


def require(ok,why):
    if not ok:
        raise ValueError(why)


def positive(xs):
    return all(type(x) in (int,float) and math.isfinite(x) and x>0 for x in xs)


def identities(db,lib):
    """Bind each decision to its own technical dependencies, never to a quote."""
    for kind in ('components','vendors'):
        for name,row in db[kind].items():
            yield kind+'/'+name,digest(row)
    for name,c in db['controllers'].items():
        f = c['family']
        yield 'controllers/'+name,digest([c,db['networks'][f],lib['fixtures'][f],
            lib['model_revision'],lib['domain'],lib['builds'],lib['stackups'],
            [db['components'][x['inductor']] for x in c.get('power_stages',())],
            {m:db['components'][m] for m in {p['mpn'] for k,p in
             lib['fixtures'][f]['inputs']['parts'].items() if k!='U1' and p['mpn']}}])


def curve(points,x,*,log=False):
    """Linear bias or log-log ESR interpolation, never clamp to an endpoint."""
    require(len(points)>=2 and all(len(p)==2 for p in points),'curve dimension')
    xs,ys = zip(*points)
    require(positive(ys) and (not log or positive(xs)) and
            all(a<b for a,b in zip(xs,xs[1:])) and xs[0]<=x<=xs[-1],'curve coverage')
    for (a,b),(c,d) in zip(points,points[1:]):
        if x<=c:
            return (b*(d/b)**(math.log(x/a)/math.log(c/a)) if log else
                    b+(d-b)*(x-a)/(c-a))


def compile_card(c,net,lib,components):
    """Two qualified switch sequences. Bind functional pins to physical numbers."""
    f = c['family']
    require(f in ('integrated','discrete'),'unknown switch sequence')
    ic = f=='integrated'
    raw = deepcopy(lib['fixtures'][f]['inputs'])
    parts = raw['parts']
    u = parts['U1']
    require(c['support']['domain']==lib['domain'] and c['support']['ambient_C']==25,
            'outside reviewed application')
    require(net['choice']==raw['choice'],'unsupported clock or compensation')
    require(net['feedback']==['OUT','GND'] and net['sense']==([] if ic else ['CSP','CSN']),
            'return or current sense pair')
    require(net['switches']==[['VIN','SW','U1' if ic else 'Q1'],['SW','GND','U1' if ic else 'Q2']],
            'bridge connection')
    require(net['options']==(dict(oscillator='RT open',bootstrap='internal') if ic else
            dict(oscillator='FADJ 20k, SYNC grounded',bootstrap='external D1')),'unqualified option')
    require(set(net['terminals'])==set(net['values'])==parts.keys()-{'U1'},'network population')
    for ref,p in parts.items():
        lands = p['lands']
        require(len(lands)==len(p['pins']) and {str(x[0]) for x in lands}==set(p['pins'])
                and all(len(x)==5 and positive(x[3:]) for x in lands),'pad geometry')
        if ref!='U1':
            require(net['terminals'][ref]==p['pins'] and net['values'][ref]==p['value'],
                    'unsupported connection or value '+ref)
            p['pins'] = net['terminals'][ref].copy()
            if p['mpn']:
                item = components[p['mpn']]
                require(item['package']==p['package'] and item['nominal']==p['value'],'companion mismatch')
    pins = c['pinout']
    require(set(pins)==set(net['functions'])==set(u['functions']) and
            len(set(pins.values()))==len(pins) and
            all(pins[x]==str(i) for i,x in enumerate(u['functions'],1)),'pin function mismatch')
    bound = {pin:net['functions'][role] for role,pin in pins.items()}
    require(bound==u['pins'] and c['package']==u['package'] and
            digest(c['lands_mm'])==digest(u['lands']),'incompatible pad, pin mode or return')
    if c['mpn']!=u['mpn']:
        require(ic,'discrete controller substitution needs a qualified model')
        u.update(mpn=c['mpn'],value=c['label'],open_pins=[pins['RT']])
    u.update(pins=bound,lands=deepcopy(c['lands_mm']))
    lo,hi = lib['domain']['vin_V']
    out = lib['domain']['vout_nominal_V']
    a,b = c['recommended_V']
    require(positive([a,b,c['absolute_max_V']]) and a<=lo<=hi<=b<c['absolute_max_V'],'operating range')
    require(c['clock_kHz']==([450,500,550] if ic else [400,500,600]) and
            c['feedback_V']==([.784,.8,.816] if ic else [.594,.6,.606]),'unsupported clock or reference')
    for ref,volts in [('C1',(lo,hi)),('C6',(out,))]:
        cap = components[parts[ref]['mpn']]
        for volts_dc in volts:
            fraction = curve(cap['bias_V_fraction'],volts_dc)
            require(0<fraction<=1,'invalid DC bias model')
        for hz in (c['clock_kHz'][0]*1e3,c['clock_kHz'][-1]*1e3*128):
            curve(cap['zero_bias_Hz_ESR_mohm'],hz,log=True)
    induct = components[parts['L1']['mpn']]
    require(induct['dcr_mohm']==[31.5,34.7] and induct['srf_MHz']==25 and
            induct['typical_drop_fraction_by_A']==[[0,0],[2,.1],[3.1,.2],[4.2,.3]] and
            math.isclose(parts['L1']['dcr_ohm'],induct['dcr_mohm'][0]*1e-3),'winding model coverage')
    losses = [x for group in c['losses'].values() for x in group]
    require(sorted(losses)==sorted(['bias','drive','bridge','transition','winding','core','ESR','copper'])
            and c['losses']['PCB']==['copper'],'missing or duplicate loss')
    top,bottom = parts['R7']['ohm'],parts['R8']['ohm']
    ratio = bottom/(top+bottom)
    enabled = hi*ratio+c['en_pullup_uA']*1e-6*top*ratio
    require(0<c['en_V'][0]<=lo*ratio<enabled<=c['en_V'][1],'enable divider')
    if ic:
        require(positive([c['rated_A'],c['low_min_A'],c['high_min_A'],*c['pulse_ns'],*c['channels_mohm']])
                and len(c['channels_mohm'])==len(c['pulse_ns'])==2 and
                c['rated_A']>=lib['domain']['power_out_W']/out and
                0<c['output_V'][0]<=out<=c['output_V'][1] and out<lo,'output or device rating')
        require(c['soft_start_uA']==[4.5,5.5,6.5] and
                0<c['ss_min_nF']<=parts['C14']['F']*1e9 and
                math.isclose(parts['C13']['F'],100e-9),'enable, soft start or bootstrap')
    else:
        require(c['vdd_V'][0]>c['uvlo_max_V'] and parts['R5']['ohm']==20000 and
                hi<components[parts['Q1']['mpn']]['absolute_VDS_V'] and
                lo-parts['R6']['ohm']*(.006+2*17e-9*600e3)>=a,'switch or startup supply')
    return dict(parts=parts,controller=c,fixture=f,enabled_typical_max_line_V=enabled)


def reviewed():
    db,lib = read(ROOT/'catalog13.json'),library()
    reviews = read(ROOT/'reviews13.json')
    require(set(db['controllers'])>=lib['fixtures'].keys() and
            all(db['controllers'][name]['mpn']==fixture['controller'] and
                db['controllers'][name]['family']==name for name,fixture in lib['fixtures'].items()),
            'control binding changed')
    require(db['schema']=='haslam.reviewed/1','unsupported catalog')
    ids = dict(identities(db,lib))
    require(ids==reviews['bindings'],'stale or missing catalog review')
    seen = set()
    for name,c in db['controllers'].items():
        require(re.fullmatch('[a-z][a-z0-9_]*',name) and c['mpn'] not in seen,'ambiguous controller')
        seen.add(c['mpn'])
        compile_card(c,db['networks'][c['family']],lib,db['components'])
    return db,reviews


def selection(catalog=None,*,stages=False):
    db,review = reviewed() if catalog is None else catalog
    lib = library()
    parts,apps = references(lib)
    for name,c in db['controllers'].items():
        if name not in parts:
            parts[name] = dict(mpn=c['mpn'],library_digest=digest(c))
            apps[name] = dict(controller=name,family='buck',library_digest=review['bindings']['controllers/'+name])
    if stages:
        from package15b import application
        for mpn,item in db['components'].items():
            if item.get('role')=='controller':
                name = mpn.lower()
                model = application(item)
                require(digest(model)==review['packages'].get(mpn),'stale package application')
                parts[name] = dict(mpn=mpn,library_digest=digest(item))
                apps[name] = dict(controller=name,family='boost' if item['kind']!='four' else 'buck_boost',
                                  library_digest=digest([item,model]))
    return dict(parts=parts,applications=apps)


def lookup(term='',detail=False):
    db,review = reviewed()
    refs = selection((db,review),stages=True)
    hits = {}
    for key,sha in review['bindings'].items():
        kind,name = key.split('/',1)
        item = db[kind][name]
        if term.casefold() not in (key+' '+item.get('manufacturer','')+' '+item.get('mpn','')).casefold():
            continue
        row = dict(source=item['source'],revision=item['revision'],locator=item['locator'])
        if kind=='controllers':
            row.update(mpn=item['mpn'],packet={k:{name:v[name]} for k,v in refs.items()})
        if kind=='components' and item.get('role')=='controller':
            k = name.lower()
            from package15b import application
            if detail:
                row.update(application=application(item))
            row.update(mpn=name,scope=item['scope'],packet={a:{k:v[k]} for a,v in refs.items()})
        if detail:
            row.update(evidence=item,digest=sha)
            if kind=='controllers':
                row.update(application=db['networks'][item['family']])
        hits[key] = row
    gaps = {}
    for filename,sha in review['evidence_files'].items():
        records = read(ROOT/filename)
        require(digest(records)==sha,'stale evidence '+filename)
        for name,item in records.items():
            if '-gaps' in filename:
                if term.casefold() in name.casefold():
                    gaps[name] = item
                continue
            key = 'leads/'+name
            terms = [key,item['topology'],item['manufacturer'],*item.get('part_kinds',[]),
                     *item.get('library_keys',[])]
            if term.casefold() in ' '.join(terms).casefold():
                require(key not in hits and name==item['mpn'],'ambiguous device lead')
                hits[key] = dict(mpn=name,source=item['source'],topology=item['topology'],
                                 scope=item['scope'],eligible=False)
                if detail:
                    hits[key].update(evidence=item,digest=digest(item))
    return dict(policy=review['policy'],model_revision=library()['model_revision'],matches=hits,
                unresolved=gaps)
