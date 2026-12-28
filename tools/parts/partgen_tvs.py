# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library for supply-line TVS diode series of further makers, and for ESD protectors whose sheets partgen_protection.py does not hold.

    python partgen_tvs.py CACHE_DIR PART [PART ...] | all | list [--out records/protection]

A series (SERIES) is one table of a sheet: `row` is the pattern of its lines, `pick` the values taken. Every line of the table that begins like a part and
that the pattern does not match is printed, never skipped silently. Peak power against clamping voltage times peak current is checked per row (`tight`).
Each table row becomes an entry of partgen_protection.PARTS, whose `record` writes it: every number is looked up on its page again.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

import figvec
import modelcheck
import partgen_protection as pp
from haslam.parts import library as partlib
from partgen_fet import text
from partgen_protection import SURGE,TLP,TWO,both,lines,one,package,rails,sheet
from partgen_vishay_diode import sig

BAND = 'Pin 1 is the cathode band; bidirectional types have no band.'
LONG,SHORT = '10/1000 us pulse','8/20 us pulse'


def limits(name,body,gap,high,length,page,outline):
    """Two lands from a footprint that gives the largest gap and the smallest pad."""
    return package(name,body,TWO(round(gap+length,3),length,high),f'p. {page} "Recommended Footprint": gap {gap} mm MAX, pads {length} mm MIN long, {high} mm MIN high; {outline}',
        f'The footprint gives only limits; the lands are its smallest pads at its largest gap. {BAND}')


pp.P.update(
 BOURNS_SMA=limits('SMA (DO-214AC, Bourns)',[4.5,2.79,2.29],2.7,2.1,1.27,3,'body A, B, G maxima of p. 3'),
 BOURNS_SMB=limits('SMB (DO-214AA, Bourns)',[4.57,3.94,2.44],2.69,2.1,1.27,3,'body A, B, G maxima of p. 3'),
 BOURNS_SMC=limits('SMC (DO-214AB, Bourns)',[7.11,6.22,2.62],4.69,3.07,1.52,3,'body A, B, G maxima of p. 3'),
 BOURNS_SMA4=limits('SMA (DO-214AC, Bourns)',[4.5,2.79,2.29],2.7,2.1,1.27,4,'body A, B, G maxima of p. 4'),
 BOURNS_SMB4=limits('SMB (DO-214AA, Bourns)',[4.57,3.94,2.44],2.69,2.1,1.27,4,'body A, B, F maxima of p. 4'),
)


def four_lines(pdf,page,mid,two,tol=.03):
    """(0 V, stand-off voltage) capacitance at the breakdown voltage `mid` from a log-log figure with four straight lines: 0 V and VR, one way and both ways.
    One way is the upper line at 0 V, and the upper one of the VR lines at their right end (they cross), as the arrows of the figures say."""
    best = None
    for f in figvec.figures(str(pdf),page,tol=tol,crossing=True,strokes=.7):
        if f.get('x')=='log' and f.get('y')=='log':
            ls = [c for c in (sorted(t['points']) for t in f['traces']) if c[0][0]<7 and c[-1][0]>90]
            if len(ls)==4:
                best = ls
    if not best:
        raise ValueError(f'p. {page}: no figure with four lines over the breakdown voltage')
    at = lambda c,v:math.exp(np.interp(math.log(v),[math.log(x) for x,_ in c],[math.log(y) for _,y in c]))
    end = min(c[-1][0] for c in best)
    best = sorted(best,key=lambda c:-at(c,end))         # from the top at the right end
    if not max(c[0][0] for c in best)<=mid*1.02 or not mid<=end:
        return None
    return tuple(sig(at(best[k],mid),3) for k in ((1,3) if two else (0,2)))


def drawn(d,x,two):
    """(0 V, stand-off voltage) capacitance of a part from the straight log-log lines of a series figure, given by points read from it; None where they do not reach."""
    out = []
    for c in d['bi' if two else 'uni']:
        if c and not c[0][0]*.98<=x<=c[-1][0]*1.02:
            return None
        out.append(c and sig(math.exp(np.interp(math.log(x),[math.log(v) for v,_ in c],[math.log(y) for _,y in c])),3))
    return out


SERIES = {}


def series(key,**k):
    SERIES[key] = k


# Bourns: one table layout, uni- and bidirectional name side by side, clamping at 10/1000 us and at 8/20 us. -H is the 7 inch reel, the same part
_B = lambda s:rf'^\s*(?P<name>{re.escape(s)}[\d.]+)A\s+\S+\s+{re.escape(s)}[\d.]+CA\s+\S+\s+(?P<lo>[\d.]+)\s+(?P<hi>[\d.]+)\s+(?P<it>[\d.]+)\s+(?P<vrm>[\d.]+)\s+(?P<ir>[\d.]+)\s+(?P<vc>[\d.]+)\s+(?P<ipp>[\d.]+)\s+(?P<vs>[\d.]+)\s+(?P<ips>[\d.]+)\s*$'
_BN = ['The table is for 25 C. The surge ratings are for a single pulse, derated above 25 C by the pulse derating curve.','-H is the 7 inch reel; the 13 inch reel has no suffix.']
_J = '5.0 12 15 18 24 33 58'.split()
_K = '6.8 12 15 18 30 39 68'.split()
for _s,_f,_w,_pk,_pd,_tl,_ifsm,_vf,_iv,_cj,_rev,_pick in (
        ('SMAJ','smaj','400','BOURNS_SMA','1.0','75','40','3.5','35',4,'09/20',_J),('SMBJ','smbj','600','BOURNS_SMB','5.0','75','100','3.5','50',4,'09/20',_J),
        ('SMCJ','smcj','1500','BOURNS_SMC','5.0','75','200','3.5','100',4,'09/20',_J),('P4SMA','p4sma','400','BOURNS_SMA4',None,None,'40','3.5','25',3,'03/20',_K),
        ('P6SMB','p6smb','600','BOURNS_SMB4',None,None,'100','3.5','50',3,'03/20',_K),('1.5SMBJ','1.5smbj','1500','BOURNS_SMB',None,None,'100',None,None,4,'08/21','12 15 18 24 33 58'.split())):
    series('Bourns '+_s,maker='Bourns',dir='bourns',file=_f,revision=f'{_s} Transient Voltage Suppressor Diode Series, REV. {_rev}',page=2,row=_B(_s),begins=re.escape(_s)+r'[\d.]+A\s',pick=_pick,watts=_w,package=_pk,
        name=lambda n,two:f"{n}{'C' if two else ''}A-H",cj=(_cj,'typical junction capacitance figure'),double=10,notes=_BN,
        common=f'ppk_W|1|{_w}//|1|{LONG}, 25 C; the sheet prints it as the minimum\n'*(_w!='x' and 'P' not in _s)+f'ppk_W|1|//{_w}|1|{LONG}, 25 C\n'*('P' in _s)+(f'pd_W|1|//{_pd}|1|steady state, leads at {_tl} C\n' if _pd else '')+'tj_max_C|1|-55//150|1|operating temperature range',
        uni=f'ifsm_A|1|//{_ifsm}|1|8.3 ms half sine wave on rated load'+(f'\nvf_V|1|//{_vf}|1|{_iv} A\nvf_at_A|1|/{_iv}/|1|' if _vf else ''),
        gaps=dict(theta_ja_K_W='The sheet gives no thermal resistance.',**({} if _vf else {'vf_V':'The sheet gives no forward voltage.'})))

ROW = '''vrwm_V|{page}|//{vrm}|1|
vbr_V|{page}|{lo}/{typ}/{hi}|1|{it} mA
vbr_at_mA|{page}|/{it}/|1|
ir_uA|{page}|//{ir}|1|{vrm} V
ipp_A|{page}|//{ipp}|1|{pulse}'''
SURGE_ROW = '''
vclamp_8_20us_V|{page}|//{vs}|1|{ips} A, 8/20 us pulse
ipp_8_20us_A|{page}|//{ips}|1|8/20 us pulse'''


def expand(key,cache):
    """The parts of a series, entered into partgen_protection.PARTS. Returns their names."""
    s = SERIES[key]
    pdf = cache/s['dir']/(s['file']+'.pdf')
    if not pdf.exists():
        print(f'{key}: {pdf} is not in the cache')
        return []
    pages = s['page'] if isinstance(s['page'],tuple) else (s['page'],)
    pulse,found,names = s.get('pulse',LONG),{},[]
    row = re.compile(s['row'])
    for page in pages:
        for l in text(pdf,page).splitlines():
            m = row.match(l)
            if m:
                found[m['name']] = page,m.groupdict()
            elif re.match(r'\s*'+s['begins'],l):
                print(f'{key}, p. {page}: line not read: {l.strip()[:150]}')
    stem = lambda n:re.sub(r'^.*?(?=\d+(?:\.\d+)?$)','',n) if not s.get('stem') else re.search(s['stem'],n)[1]
    by = {stem(n):n for n in found}
    for v in s['pick']:
        if v not in by:
            print(f'{key}: no row for {v}')
            continue
        page,c = found[by[v]]
        x = {k:float(q) for k,q in c.items() if k not in ('name',) and q and re.fullmatch(r'[\d.]+',q)}
        watts,tight = float(s['watts']),s.get('tight',.06)
        if not x['vrm']<x['lo']<x['vc'] or 'hi' in x and not x['lo']<x['hi']<x['vc'] or abs(x['vc']*x['ipp']/watts-1)>tight:
            print(f'{key}: the row of {v} does not hold together: {c}')
            continue
        for two in s.get('ways',(False,True)):
            mpn = s['name'](c['name'],two)
            double = two and s.get('double') and x['vrm']<=s['double']
            col = dict(typ='')|dict(c,page=page,pulse=pulse)
            rows = (ROW+(SURGE_ROW if 'vs' in x else '')+'\n'+s['common']+('' if two else '\n'+s['uni'] if s.get('uni') else '')).format_map(col)
            if 'hi' not in x:
                rows = re.sub(r'(?m)^(vbr_V\|\d+\|)[^|]*',rf"\g<1>{c['lo']}/{c.get('typ') or ''}/",rows)
            gaps = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV='The sheet gives no ESD rating in its tables.',**s.get('gaps',{}))
            if two and s.get('uni'):
                gaps |= {k.split('|')[0]:'The sheet gives it for unidirectional types only.' for k in s['uni'].splitlines() if 'at_A' not in k}
            read,extra,mid = {},{},(x['lo']+x.get('hi',x['lo']*1.105))/2
            if s.get('cj'):
                got = (s.get('figure') or four_lines)(pdf,s['cj'][0],mid,two)
                if got:
                    c0,cr = got
                    where = f"p. {s['cj'][0]} {s['cj'][1]}, the {'bi' if two else 'uni'}directional lines at VBR {mid:.4g} V, the middle of its limits"
                    unc = 'line ends read from the PDF vectors, straight in log-log, about 3 %'
                    read['cj_pF'] = dict(typ=c0,cond='0 V, 1 MHz, 25 C, typical of the series at this breakdown voltage',src='ds',loc=where,method='digitized',uncertainty=unc)
                    extra['cj'] = (s['cj'][0],0,((0.,c0),(x['vrm'],cr)),'1 MHz, 25 C, typical; two points, 0 V and VR, taken as the stand-off voltage',1.,unc)
                else:
                    gaps['cj_pF'] = gaps['cj_vs_vr'] = f"The lines of the capacitance figure (p. {s['cj'][0]}) do not reach this breakdown voltage."
            elif 'drawn' in s:
                d = s['drawn']
                at = x['vrm'] if d['axis']=='vrm' else mid
                got = drawn(d,at,two) if d['bi' if two else 'uni'] else None
                if got:
                    c0,cr = got
                    where = f"p. {d['page']} {d['name']}, the {'bi' if two else 'uni'}directional lines at {'the stand-off voltage' if d['axis']=='vrm' else f'VBR {mid:.4g} V, the middle of its limits'}"
                    read['cj_pF'] = dict(typ=c0,cond='0 V, 1 MHz, 25 C, typical of the series at this voltage',src='ds',loc=where,method='digitized',uncertainty=d['unc'])
                    if cr:
                        extra['cj'] = (d['page'],0,((0.,c0),(x['vrm'],cr)),'1 MHz, 25 C, typical; two points, 0 V and VR, taken as the stand-off voltage',1.,d['unc'])
                    else:
                        gaps['cj_vs_vr'] = d.get('zero') or f"The capacitance figure is for 0 V only, over the {'stand-off' if d['axis']=='vrm' else 'breakdown'} voltage."
                else:
                    gaps['cj_pF'] = gaps['cj_vs_vr'] = d.get('none') or f"The lines of the capacitance figure (p. {d['page']}) do not reach this part."
            elif 'curves' in s and stem(c['name']) in s['curves']['rank']:
                d = s['curves']
                extra['cj'] = (d['page'],d['figure'][two],d['rank'][stem(c['name'])],d['cond'])
                gaps['cj_pF'] = 'Not in the table; the curve of the figure begins at 1 V.'
            else:
                gaps['cj_pF'] = gaps['cj_vs_vr'] = s.get('nocj','The sheet gives no capacitance.')
            if double:
                read['ir_uA'] = dict(max=2*x['ir'],cond=f"{x['vrm']:g} V, 25 C; doubled as the sheet's note says for bidirectional types of {s['double']:g} V and less",src='ds',loc=f'p. {page} electrical characteristics')
            first = (x['it']/1e3,c.get('hi') or c.get('typ') or c['lo'])
            pp.sheet(s['maker'],s['file'],s['revision'],dir=s['dir'],lcsc=s['dir']=='lcsc',package=s['package'](c) if callable(s['package']) else s['package'],family=f"{s['maker']} {s.get('family') or key.split(' ',1)[1]}, TVS diode, {s['watts']} W {pulse.split(' pulse')[0]}",
                net=both() if two else one(k='K (cathode band)'),what=f"{x['vrm']:g} V {s['watts']} W {'bi' if two else 'uni'}directional TVS diode in {s.get('case') or pp.P[s['package']]['name'].split(' (')[0]}",rows=rows,read=read,gaps=gaps,notes=list(s.get('notes',[])),
                ambiguities=list(s.get('ambiguities',[])),
                clamp=[page,pulse+', maxima; the first point is the '+('highest' if 'hi' in x else 'typical' if c.get('typ') else 'lowest')+' VBR at its test current','max',first,(x['ipp'],c['vc'])],
                **({'surge2':[page,SHORT+', maxima; the first point is the highest VBR at its test current','max',first,(x['ips'],c['vs'])]} if 'vs' in x else {}),**extra)(mpn)
            names.append(mpn)
    return names


OWN = []                # the parts entered below by hand


def own(maker,file,revision,**common):
    """partgen_protection.sheet, remembering the names."""
    add = sheet(maker,file,revision,**common)
    def keep(mpn,**k):
        OWN.append(mpn)
        add(mpn,tabled=True,**k)
    return keep


# ---- TI
pp.P.update(
 DPL2=package('X2SON-2 (DPL)',[.6,.3,.3],TWO(.44,.28,.25),'land pattern data DPL (R-PX2SON-N2), drawing 4217903: pads 0.28 x 0.25 mm, centres 0.44 mm apart, 0.72 mm over both; body nominal, height maximum'),
 DPW=package('X2SON-4 (DPW0004A)',[.8,.8,.4],[[1,-.39,-.24,.42,.22],[2,-.39,.24,.42,.22],[3,.39,.24,.42,.22],[4,.39,-.24,.42,.22],[5,0,0,.35,.35]],
    'example board layout DPW0004A: pads 0.42 x 0.22 mm with the inner corner cut off, centres 0.78 x 0.48 mm apart; the ground pad in the middle (5) is a square of 0.25 mm on its corner, here the square around it; body nominal, height maximum'),
 DSM=package('SON-15 (DSM, R-PDSO-N15)',[6.5,2.5,.8],[*[[n,-.925,(n-6.5)*.5,1.45,.3] for n in range(1,13)],[13,.925,1.5,1.45,.3],[14,.925,0,1.45,.3],[15,.925,-1.5,1.45,.3]],
    'p. 16 example board layout: 12 pads at pitch 0.5 facing 3 at pitch 1.5, all 0.30 x 1.45 mm, 0.40 mm between the rows, 3.30 mm over both; p. 15 body middles, height maximum'),
 RSE10=package('UQFN-10 (RSE0010A)',[2.0,1.5,.6],[*[[n,(-1 if n<5 else 1)*.675,((n-1 if n<5 else 9-n)-1.5)*.5,.55,.25 if n in (1,4,6,9) else .2] for n in (1,2,3,4,6,7,8,9)],[5,0,.9,.3,.6],[10,0,-.9,.3,.6]],
    'example board layout RSE0010A: side pads 0.55 mm long, 0.25 mm wide at the corners and 0.2 mm between, pitch 0.5, rows 1.35 mm apart; end pads 0.3 x 0.6 mm, centres 1.8 mm apart; body middles, height maximum'),
 RSE8=package('UQFN-8 (RSE0008A)',[1.5,1.5,.6],[*[[n,(-1 if n<4 else 1)*.675,((n-1 if n<4 else 7-n)-1)*.5,.55,.25 if n in (1,3,5,7) else .2] for n in (1,2,3,5,6,7)],[4,0,.65,.3,.6],[8,0,-.65,.3,.6]],
    'example board layout RSE0008A: side pads 0.55 mm long, 0.25 mm wide at the corners and 0.2 mm between, pitch 0.5, rows 1.35 mm apart; end pads 0.3 x 0.6 mm, centres 1.3 mm apart; body middles, height maximum'),
 DPF=package('X2SON-6 (DPF0006A)',[1.0,1.0,.4],pp.SIX(1.05,.35,.35,.17),'example board layout DPF0006A: pads 0.35 x 0.17 mm, pitch 0.35, rows 1.05 mm apart; body middles, height maximum'),
 DQD=package('WSON-8 (DQD, R-PWSON-N8)',[1.7,1.35,.8],pp.grid(range(1,9),1.25,.4,.5,.2)+[[9,0,0,.4,1.2]],
    'p. 17 land pattern data, drawing 4211174-2: pads 0.50 x 0.20 mm, pitch 0.40, 0.75 mm between the rows, 1.75 mm over both, thermal pad 0.40 x 1.20 mm (9 here, without number in the drawing); body middles, height maximum of p. 15'),
)
_TI = pp.ti_gaps
_PIN12 = both(na='I/O',nb='I/O or GND')
_1e01 = own('TI','tpd1e01b04','SLVSDG3C, March 2016, revised December 2016',net=both(na='I/O',nb='GND'),rows='''vrwm_V|5|//3.6|1|either polarity, leakage below 10 nA
vbr_V|5|/6.4/|1|the highest voltage before the snapback, either polarity
vhold_V|5|5/5.9/6.5|1|1 mA, after the snapback
ir_uA|5|//10|1e-3|2.5 V, either polarity
rdyn_ohm|5|/0.57/|1|either polarity
cj_pF|5|/{c}/{cm}|1|0 V, 1 MHz
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//2.5|1|8/20 us
ppk_W|4|//27|1|8/20 us
esd_contact_kV|4|15000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|17000//|1e-3|IEC 61000-4-2 air discharge''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'7'),(5,'9.2'),(16,'15')],tlp=(6,0,TLP+', I/O to GND, typical'),
    gaps=_TI(vbr_at_mA='VBR is defined as the voltage before the snapback, without a current.'),notes=[pp.hold('5.9'),'Figures 6 and 7 draw the same capacitance curves for both packages (0.183 pF at 0 V and 25 C); the table gives 0.18 pF for DPL and 0.20 pF for DPY.'],family='TI TPD1E01B04, bidirectional snapback ESD protection diode')
_1e01('TPD1E01B04DPYR',package='DPY',what='one-line 0.2 pF bidirectional ESD protector in 0402',col=dict(c='0.20',cm='0.23',ja='442.6'),cj=(7,0,2,'I/O to GND, 25 C, typical, Figure 7'))
_1e01('TPD1E01B04DPLR',package='DPL2',what='one-line 0.18 pF bidirectional ESD protector in 0201',col=dict(c='0.18',cm='0.20',ja='582'),cj=(6,5,2,'I/O to GND, 25 C, typical, Figure 6'))
_1e04 = own('TI','tpd1e04u04','SLVSDG4B, March 2016, revised August 2016',net=one(k='I/O',a='GND'),rows='''vrwm_V|5|//3.6|1|leakage below 10 nA
vbr_V|5|4.5/6.2/7.5|1|the highest voltage before the snapback, 25 C
vhold_V|5|/5.3/|1|1 mA, after the snapback
vf_V|5|/0.8/|1|1 mA
vf_at_A|5|/1/|1e-3|
ir_uA|5|/0.1/10|1e-3|2.5 V
rdyn_ohm|5|/0.25/|1|I/O to GND
rdyn_negative_ohm|5|/0.18/|1|GND to I/O
cj_pF|5|/0.5/0.65|1|0 V, 1 MHz
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//2.5|1|8/20 us
ppk_W|4|//{w}|1|8/20 us
esd_contact_kV|4|16000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|16000//|1e-3|IEC 61000-4-2 air discharge''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'5.3'),(16,'8.9')],negative=[5,TLP+', GND to I/O, typical','typ',(1,'1.3'),(16,'4.6')],
    tlp=(6,0,TLP+', I/O to GND, typical'),tln=(6,1,TLP+', GND to I/O, typical'),cj=(6,5,2,'I/O to GND, 25 C, typical'),gaps=_TI(vbr_at_mA='VBR is defined as the voltage before the snapback, without a current.'),ambiguities=[dict(kind='document',keys=['vbr_V'],says='The features (p. 1) and section 7.3.7 give a breakdown voltage of 5 V at least; the table (p. 5) gives 4.5 V at least, and the revision history says that it was changed from 5 V to 4.5 V.',used='4.5 V, the table.')],notes=[pp.hold('5.3')],family='TI TPD1E04U04, unidirectional snapback ESD protection diode')
_1e04('TPD1E04U04DPYR',package='DPY',what='one-line 0.5 pF unidirectional ESD protector in 0402',col=dict(ja='683.6',w='19'))
_1e04('TPD1E04U04DPLR',package='DPL2',what='one-line 0.5 pF unidirectional ESD protector in 0201',col=dict(ja='574',w='16'))
own('TI','tpd1e1b04','SLVSDL0A, May 2016, revised July 2016',net=both(na='I/O',nb='GND'),rows='''vrwm_V|5|//3.6|1|either polarity, leakage below 100 nA
vbr_V|5|/6.4/|1|the highest voltage before the snapback, either polarity
vhold_V|5|5/6/6.6|1|1 mA, after the snapback, 25 C
ir_uA|5|/0.2/100|1e-3|2.5 V, either polarity
rdyn_ohm|5|/0.15/|1|either polarity
cj_pF|5|/1/1.3|1|0 V, 1 MHz, 25 C
theta_ja_K_W|4|/420/|1|
ipp_A|4|//6.3|1|8/20 us
ppk_W|4|//50|1|8/20 us
esd_contact_kV|4|30000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|30000//|1e-3|IEC 61000-4-2 air discharge''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'6.3'),(5,'6.8'),(16,'8.5')],tlp=(6,0,TLP+', I/O to GND, typical'),cj=(6,5,2,'I/O to GND, 25 C, typical'),
    gaps=_TI(vbr_at_mA='VBR is defined as the voltage before the snapback, without a current.'),notes=[pp.hold('6')],family='TI TPD1E1B04, bidirectional snapback ESD protection diode')('TPD1E1B04DPYR',package='DPY',what='one-line 1 pF bidirectional ESD protector in 0402')
_BI = '''
esd_contact_kV|{pe}|{ec}//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|{pe}|{ea}//|1e-3|IEC 61000-4-2 air discharge
theta_ja_K_W|4|/{ja}/|1|'''
own('TI','tpd1e10b09','SLLSEB0E, February 2012, revised September 2023',net=_PIN12,rows='''vrwm_V|5|//9|1|pin 1 to 2 or pin 2 to 1
vbr_V|5|9.5//|1|1 mA, either polarity
vbr_at_mA|5|/1/|1|
ir_uA|5|//100|1e-3|5 V
rdyn_ohm|5|/0.5/|1|either polarity, TLP between 10 and 20 A
cj_pF|5|/10/|1|2.5 V, 1 MHz
cj_at_V|5|/2.5/|1|
tj_max_C|4|//125|1|note 2 of the thermal table: maximum junction temperature
ipp_A|4|//4.5|1|8/20 us
ppk_W|4|//90|1|8/20 us'''+_BI,clamp=[5,SURGE+', pin 1 against pin 2, maxima','max',(1,'13'),(5,'17')],negative=[5,SURGE+', pin 2 against pin 1, maxima','max',(1,'13'),(4.5,'20')],
    gaps=dict(),ambiguities=[dict(kind='document',keys=['ipp_A','vclamp_V'],says='p. 4 rates the peak pulse current at 4.5 A (8/20 us); p. 5 gives a clamping voltage at 5 A from pin 1 to pin 2 and at 4.5 A from pin 2 to pin 1.',used='ipp_A holds the rating; the clamping points stand at the currents printed.')],
    family='TI TPD1E10B09, bidirectional ESD protection diode')('TPD1E10B09DPYR',package='DPY',what='one-line 10 pF bidirectional 9 V ESD protector in 0402',col=dict(pe=4,ec='20000',ea='20000',ja='615.5'),cj=(7,2,((0.,12.91),(.5,11.94),(1.,11.17),(2.,10.2),(3.,9.54),(4.,9.06),(5.,8.7)),'typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
own('TI','tpd1e6b06','SLLSEB2E, February 2012, revised October 2015',net=_PIN12,rows='''vrwm_V|4|//5|1|either polarity, leakage 100 nA
vbr_V|4|6//|1|1 mA, either polarity
vbr_at_mA|4|/1/|1|
ir_uA|4|//100|1e-3|5 V
rdyn_ohm|4|/0.55/|1|either polarity, TLP between 10 and 20 A
cj_pF|4|/6/|1|2.5 V, 1 MHz
cj_at_V|4|/2.5/|1|
ipp_A|3|//3.8|1|8/20 us
ppk_W|3|//50|1|8/20 us'''+_BI,clamp=[4,SURGE+', either way, maxima','max',(1,'10'),(5,'14')],gaps=_TI(cj_vs_vr='The sheet has no figure of capacitance against voltage; the table gives one bias.'),
    notes=['The clamping voltage is given up to 5 A, above the rated peak pulse current of 3.8 A.'],family='TI TPD1E6B06, bidirectional ESD protection diode')('TPD1E6B06DPLR',package='DPL2',what='one-line 6 pF bidirectional 5 V ESD protector in 0201',col=dict(pe=3,ec='15000',ea='15000',ja='567.1'))
_four = lines('1 2 3 4','5','bidirectional')
own('TI','tpd4e101','SLVSBG0E, August 2012, revised April 2016',net=_four,rows='''vrwm_V|4|//5.5|1|either polarity
vbr_V|5|6//|1|1 mA, either polarity
vbr_at_mA|5|/1/|1|
ir_uA|4|//100|1e-3|5 V
rdyn_ohm|5|/0.45/|1|line to GND, TLP between 10 and 20 A
rdyn_negative_ohm|5|/0.42/|1|GND to line, TLP between 10 and 20 A
cj_pF|5|/4.8/7|1|2.5 V
cj_at_V|5|/2.5/|1|
ipp_A|4|//3|1|8/20 us
ppk_W|4|//40|1|8/20 us'''+_BI,clamp=[4,SURGE+', line to GND, typical','typ',(1,'10'),(3,'13')],negative=[4,SURGE+', GND to line, typical','typ',(1,'9'),(3,'13')],
    gaps=_TI(),family='TI TPD4E101, four-line bidirectional ESD protection array')('TPD4E101DPWR',package='DPW',what='four-line 4.8 pF bidirectional ESD protector in 0.8 x 0.8 mm',col=dict(pe=4,ec='15000',ea='15000',ja='291.8'),cj=(7,1,((0.,4.667),(1.,4.732),(2.,4.798),(3.,4.873),(4.,4.964),(5.,5.079)),'line to GND, typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
own('TI','tpd4e6b06','SLVSCK3C, May 2014, revised February 2017',net=_four,rows='''vrwm_V|5|//5.5|1|either polarity, 10 uA
vbr_V|5|6//|1|1 mA, either polarity
vbr_at_mA|5|/1/|1|
ir_uA|5|//100|1e-3|5 V
rdyn_ohm|5|/0.45/|1|line to GND, TLP between 10 and 20 A
rdyn_negative_ohm|5|/0.42/|1|GND to line, TLP between 10 and 20 A
cj_pF|5|/4.8/7|1|2.5 V, 10 MHz
cj_at_V|5|/2.5/|1|
ipp_A|4|//3|1|8/20 us, 25 C
ppk_W|4|//40|1|8/20 us, 25 C
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
theta_ja_K_W|4|/291.8/|1|''',clamp=[5,SURGE+', line to GND, typical','typ',(1,'10'),(5,'13')],gaps=_TI(),
    notes=['The clamping rows go to 5 A, above the rated peak pulse current of 3 A. Two more rows (9 V at 1 A, 13 V at 5 A) carry the same label "IO to GND"; in the sheet of the TPD4E101 the same values are those from GND to the line.'],family='TI TPD4E6B06, four-line bidirectional ESD protection array')('TPD4E6B06DPWR',package='DPW',what='four-line 4.8 pF bidirectional ESD protector in 0.8 x 0.8 mm',cj=(7,1,((0.,4.667),(1.,4.732),(2.,4.798),(3.,4.873),(4.,4.964),(5.,5.079)),'line to GND, typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
own('TI','tpd4e110','SLVSC54B, July 2013, revised April 2014',net=lines('1 2 3 4','5'),rows='''vrwm_V|4|//5.5|1|10 uA
vbr_V|4|6.5/7.5/8.5|1|1 mA
vbr_at_mA|4|/1/|1|
ir_uA|4|/0.02/1|1e-3|2.5 V
rdyn_ohm|4|/0.8/|1|line to GND, TLP between 10 and 20 A
rdyn_negative_ohm|4|/0.7/|1|GND to line, TLP between 10 and 20 A
cj_pF|4|/0.45/0.55|1|2.5 V, 1 MHz
cj_at_V|4|/2.5/|1|
ipp_A|3|//2.5|1|8/20 us
ppk_W|3|//35|1|8/20 us, line to GND
esd_contact_kV|3|12//|1|IEC 61000-4-2 contact discharge
esd_air_kV|3|15//|1|IEC 61000-4-2 air discharge
theta_ja_K_W|4|/291.8/|1|''',clamp=[4,TLP+', line to GND, typical','typ',(1,'10'),(5,'13')],negative=[4,TLP+', GND to line, typical','typ',(1,'3'),(5,'6')],cj=(6,2,0,'line to GND, typical'),
    gaps=_TI(),family='TI TPD4E110, four-line unidirectional ESD protection array')('TPD4E110DPWR',package='DPW',what='four-line 0.45 pF ESD protector in 0.8 x 0.8 mm')
own('TI','tpd2e007','SLVS796I, September 2008, revised March 2016',net=lines('1 2','3','bidirectional'),rows='''vrwm_V|4|//13|1|either polarity, recommended operating voltage
ipp_A|1|/4.5/|1|8/20 us, printed among the features
vbr_V|5|14//|1|10 mA, either polarity
vbr_at_mA|5|/10/|1|
ir_uA|5|/20/50|1e-3|voltage not stated
rdyn_ohm|5|/3.5/|1|
cj_pF|5|/10/15|1|2.5 V, 10 MHz
cj_at_V|5|/2.5/|1|
tj_max_C|4|//150|1|absolute maximum junction temperature
pd_W|4|//218|1e-3|continuous, 70 C ambient
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|15000//|1e-3|IEC 61000-4-2 air discharge
theta_ja_K_W|4|/251.9/|1|''',cj=(5,0,((0.,5.8),(.5,5.6),(1.,5.),(1.25,4.8),(2.,4.8),(3.,4.6),(4.,4.3),(5.,4.1)),'device 1 of two drawn, 27 C, Figure 3',1.,'read by eye from the rendered page, about 0.2 pF'),gaps=dict(vclamp_V='The sheet gives no clamping voltage at a stated current, only the waveform of an 8 kV discharge.',vclamp_at_A='No clamping voltage.',vclamp_vs_ipp='No clamping voltage at a stated current; dynamic resistance 3.5 ohm typical.',ppk_W='No pulse power rating.'),
    family='TI TPD2E007, two-line bidirectional ESD protection array')('TPD2E007DCKR',package='DCK3',what='two-line 10 pF bidirectional 13 V ESD protector for RS-232 and audio lines')
own('TI','tpd8e003','SLLSE38B, June 2010, revised March 2016',net=lines('1 2 3 4 5 6 7 8','9'),rows='''vrwm_V|4|//5.5|1|recommended operating voltage
vbr_V|5|6//|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|//0.1|1|voltage not stated
rdyn_ohm|5|/1/|1|1 A
cj_pF|5|7/9/12|1|2.5 V
cj_at_V|5|/2.5/|1|
ipp_A|4|//3.5|1|8/20 us
ppk_W|4|//55|1|8/20 us
esd_contact_kV|4|12000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|15000//|1e-3|IEC 61000-4-2 air discharge
theta_ja_K_W|4|/98.3/|1|''',clamp=[5,'pulse shape not stated, maximum','max',(2,'10')],cj=(5,0,((0.,13.4),(.5,11.8),(1.,10.7),(2.,9.6),(3.,8.9),(4.,8.4),(5.,8.),(6.,7.7)),'line to GND, typical, Figure 1',1.,'read by eye from the rendered page, about 0.2 pF'),gaps=_TI(-40,85),family='TI TPD8E003, eight-line ESD protection array')('TPD8E003DQDR',package='DQD',what='eight-line 9 pF ESD protector')

# TI, automotive and older arrays
_e05q = own('TI','tpd4e05u06-q1','SLVSCO7C, August 2014, revised September 2017',rows='''vrwm_V|5|//5.5|1|leakage below 10 uA
vbr_V|5|6.4//8.7|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/1/10|1e-3|2.5 V
rdyn_ohm|5|/{r}/|1|I/O to GND, TLP between 5 and 10 A
rdyn_negative_ohm|5|/{rn}/|1|GND to I/O, TLP between 5 and 10 A
cj_pF|5|/{c}/|1|I/O to GND, 2.5 V, 1 MHz
cj_at_V|5|/2.5/|1|
theta_ja_K_W|4|/{ja}/|1|
esd_contact_kV|4|12000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|15000//|1e-3|IEC 61000-4-2 air discharge
ipp_A|4|//2.5|1|8/20 us
ppk_W|4|//{w}|1|8/20 us, 25 C''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'10'),(5,'14')],negative=[5,TLP+', GND to I/O, typical','typ',(1,'3'),(5,'7.5')],tlp=(6,2,TLP+', I/O to GND, typical'),tln=(6,3,TLP+', GND to I/O, typical'),
    gaps=_TI(cj_vs_vr='The sheet has no figure of capacitance against voltage; the table gives one bias.'),family='TI TPDxE05U06-Q1, automotive ESD protection diodes')
_e05q('TPD4E05U06QDQARQ1',package='DQA',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),what='automotive four-line 0.5 pF ESD protector',col=dict(r='0.96',rn='0.9',c='0.5',ja='327',w='40'))
_e05q('TPD1E05U06QDPYRQ1',package='DPY',net=one(k='I/O',a='GND'),what='automotive one-line 0.42 pF ESD protector in 0402',col=dict(r='0.8',rn='0.7',c='0.42',ja='697.3',w='30'))
_2u06q = own('TI','tpd2e2u06-q1','SLLSEJ9E, December 2014, revised October 2022',net=lines('1 2','3'),rows='''vrwm_V|5|//5.5|1|leakage below 10 uA
vbr_V|5|6.5//8.5|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/1/10|1e-3|2.5 V
rdyn_ohm|5|/0.6/|1|I/O to GND, TLP between 20 and 30 A
rdyn_negative_ohm|5|/0.4/|1|GND to I/O, TLP between 20 and 30 A
cj_pF|5|/1.5/1.9|1|2.5 V, 1 MHz
cj_at_V|5|/2.5/|1|
theta_ja_K_W|5|/{ja}/|1|
tj_max_C|4|-40//125|1|
esd_contact_kV|4|25000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|30000//|1e-3|IEC 61000-4-2 air discharge
ipp_A|4|//5.5|1|8/20 us, 25 C
ppk_W|4|//75|1|8/20 us, 25 C''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'9.7'),(5,'12.4')],negative=[5,TLP+', GND to I/O, typical','typ',(1,'1.9'),(5,'4')],tlp=(6,1,TLP+', I/O to GND, typical'),tln=(6,2,TLP+', GND to I/O, typical'),
    cj=(7,0,0,'1 MHz, 25 C, typical'),family='TI TPD2E2U06-Q1, automotive two-line ESD protection array')
_2u06q('TPD2E2U06QDBZRQ1',package='DBZ',what='automotive two-line 1.5 pF ESD protector in SOT-23',col=dict(ja='439.5'))
_2u06q('TPD2E2U06QDCKRQ1',package='DCK3',what='automotive two-line 1.5 pF ESD protector in SC-70',col=dict(ja='308.3'))
_can24 = own('TI','esd2can24-q1','SLVSFW5D, April 2022, revised March 2026',net=lines('1 2','3','bidirectional'),rows='''vrwm_V|6|//24|1|either polarity
vbr_V|6|25.5//35.5|1|10 mA, before the snapback, either polarity
vbr_at_mA|6|/10/|1|
vhold_V|6|/30/|1|after the snapback, 100 ns TLP
ir_uA|6|/5/50|1e-3|24 V, either polarity
rdyn_ohm|6|/{r}/|1|either polarity, 100 ns TLP
vclamp_8_20us_V|6|/{vs}/|1|{ipp} A, 8/20 us, I/O to GND
cj_pF|6|/{c}/{cm}|1|0 V, 1 MHz
theta_ja_K_W|5|/{ja}/|1|
tj_max_C|4|-55//150|1|
esd_contact_kV|4|{esd}000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|{esd}000//|1e-3|IEC 61000-4-2 air discharge
ipp_A|4|//{ipp}|1|8/20 us, 25 C
ppk_W|4|//{w}|1|8/20 us, 25 C''',notes=[pp.hold('30')],family='TI ESD2CANxx24-Q1, automotive bidirectional snapback ESD protection array')
for _m,_pk,_ja,_at in (('ESD2CAN24DBZRQ1','DBZ','291.5','SOT-23'),('ESD2CAN24DCKRQ1','DCK3','283.0','SC-70')):
    _can24(_m,package=_pk,what=f'automotive two-line 24 V 3 pF bidirectional ESD protector for CAN in {_at}',col=dict(r='0.35',vs='37',ipp='5.7',c='3',cm='5',ja=_ja,esd='30',w='210'),clamp=[6,TLP+', I/O to GND, typical','typ',(16,'35')],
        tlp=(7,0,TLP+', I/O to GND, typical'),tln=(7,1,TLP+', GND to I/O, typical'),cj=(7,4,((0.,3.),(.5,2.84),(1.,2.75),(1.5,2.56),(2.,2.47)),'1 MHz, typical, Figure 5-5, drawn up to 2 V only',1.,'read by eye from the rendered page, about 0.02 pF'))
_can24('ESD2CANXL24DBZRQ1',package='DBZ',what='automotive two-line 24 V 1.7 pF bidirectional ESD protector for CAN XL in SOT-23',col=dict(r='0.57',vs='36',ipp='2.5',c='1.7',cm='2.8',ja='325.3',esd='20',w='90'),clamp=[6,TLP+', I/O to GND, typical','typ',(16,'38')],
    gaps=dict(cj_vs_vr='The figures of the sheet are for the ESD2CAN24-Q1 and the ESD2CANFD24-Q1.'))
_4e1b = own('TI','tpd4e1b06','SLVSBQ8E, December 2012, revised October 2024',rows='''vrwm_V|5|//5.5|1|either polarity
vbr_V|5|7//9.5|1|1 mA, either polarity
vbr_at_mA|5|/1/|1|
ir_uA|5|/0.5/|1e-3|2.5 V
rdyn_ohm|5|/1/|1|I/O to GND, TLP between 10 and 20 A
rdyn_negative_ohm|5|/0.8/|1|GND to I/O, TLP between 10 and 20 A
vclamp_8_20us_1A_V|5|//10.9|1|1 A, 8/20 us, either way
vclamp_8_20us_V|5|//14.5|1|3 A, 8/20 us, either way
cj_pF|5|/0.7/0.95|1|2.5 V, 1 MHz
cj_at_V|5|/2.5/|1|
theta_ja_K_W|4|/{ja}/|1|
esd_contact_kV|4|12//|1|IEC 61000-4-2 contact discharge
esd_air_kV|4|15//|1|IEC 61000-4-2 air discharge
ipp_A|4|//3.0|1|8/20 us
ppk_W|4|//45|1|8/20 us''',tlp=(6,2,TLP+', I/O to GND, typical'),cj=(7,2,0,'I/O to GND, typical'),gaps=_TI(),family='TI TPD4E1B06, four-line bidirectional ESD protection array')
_4e1b('TPD4E1B06DCKR',package='DCK6',net=lines('1 2 4 5','3','bidirectional',count=6,nc='6'),what='four-line 0.7 pF bidirectional ESD protector in SC-70',col=dict(ja='227.3'))
_4e1b('TPD4E1B06DRLR',package='DRL6',net=lines('1 3 4 6','2','bidirectional',count=6,nc='5'),what='four-line 0.7 pF bidirectional ESD protector in SOT-563',col=dict(ja='233.4'))
own('TI','tpd4s012','SLVS928B, March 2009, revised August 2014',net=lines('1 2 3','4',count=6,nc='5',names={'1':'D+','2':'D-','3':'ID','6':'VBUS'}),rows='''vrwm_V|4|//5.5|1|D+, D- and ID pins; the VBUS pin takes 15 V
vbr_V|5|6/9/|1|1 mA, D+, D- and ID pins
vbr_at_mA|5|/1/|1|
ir_uA|5|/0.1/0.5|1|2.5 V, VBUS at 5 V
vf_V|5|0.6/0.8/0.95|1|8 mA, lower clamp diode of D+, D- and ID
vf_at_A|5|/8/|1e-3|
rdyn_ohm|5|/1.2/|1|1.5 A, positive pulse
rdyn_negative_ohm|5|/1/|1|1 A, negative pulse
cj_pF|5|/0.8/1|1|2.5 V, D+, D- and ID pins
cj_at_V|5|/2.5/|1|
vrwm_vbus_V|4|//15|1|VBUS pin
vbr_vbus_V|5|20/24/|1|1 mA, VBUS pin
cj_vbus_pF|5|/11/15|1|5 V, VBUS pin
theta_ja_K_W|4|/461.3/|1|
esd_contact_kV|4|10//|1|IEC 61000-4-2 contact discharge, all pins
esd_air_kV|4|9//|1|IEC 61000-4-2 air discharge, VBUS pin; 10 kV on D+, D- and ID
ipp_A|4|//3|1|8/20 us, all pins
ppk_W|4|//60|1|8/20 us, all pins''',tlp=(6,2,'current pulse of an ESD event as the figure calls it, shape not stated, D+, D- or ID to GND, typical',((.2,7.6),(.4,7.9),(.8,8.),(1.,8.2),(1.2,8.45),(1.4,8.8),(1.6,9.),(1.8,9.2),(1.9,9.35))),
    cj=(6,4,((0.,.85),(.5,.87),(1.,.855),(2.,.835),(3.,.82),(4.,.815),(5.,.81)),'D+, D- or ID to GND, 27 C, typical, Figure 5',1.,'read by eye from the rendered page, about 0.01 pF'),
    gaps=_TI(-40,85),notes=['The topology and the curves are those of D+, D- and ID. The VBUS pin (6) has its own clamp, whose figures are in vrwm_vbus_V, vbr_vbus_V and cj_vbus_pF; Figure 4 has it at about 15 V from 1.6 A, below its breakdown voltage: it snaps back.'],
    ambiguities=[dict(kind='figure',keys=['vclamp_vs_ipp'],says='p. 6 Figure 3: the voltage axis prints 10 twice, for two successive grid lines.',used='the first one, which continues the equal steps from 0; all points read lie below it.')],
    family='TI TPD4S012, USB charger port ESD protection array')('TPD4S012DRYR',package='DRY',what='USB port ESD protector: three 0.8 pF lines and a 15 V tolerant VBUS clamp')
own('TI','tpd8s009','SLVS816B, July 2008, revised January 2025',net=rails('1 3 4 6 7 9 10 12','2 5 8 11','13 15',count=15,nc='14',names={'1':'D0+','3':'D0-','4':'D1+','6':'D1-','7':'D2+','9':'D2-','10':'D3+','12':'D3-'}),rows='''vrwm_V|5|//5.5|1|I/O to ground
vbr_V|5|9//|1|1 mA, I/O to ground
vbr_at_mA|5|/1/|1|
ir_uA|5|/0.01/0.1|1|3.3 V, VCC 5 V
vf_V|5|0.6/0.8/0.95|1|8 mA, lower clamp diode
vf_at_A|5|/8/|1e-3|
rdyn_ohm|5|/1.1/|1|1 A
cj_pF|5|/0.8/|1|2.5 V, VCC 5 V
cj_at_V|5|/2.5/|1|
theta_ja_K_W|4|/405.4/|1|
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|9000//|1e-3|IEC 61000-4-2 air discharge
ipp_A|4|//2.5|1|8/20 us
ppk_W|4|//25|1|8/20 us''',gaps=_TI(-40,85,vclamp_V='No clamping voltage at a stated current; only waveforms of an 8 kV discharge.',vclamp_at_A='No clamping voltage.',vclamp_vs_ipp='No clamping voltage at a stated current; dynamic resistance 1.1 ohm typical.',cj_vs_vr='The sheet has no figure of capacitance against voltage; the table gives one bias.'),
    notes=['A diode blocks the way from the internal clamp to the VCC pins 13 and 15: a live line does not feed an unpowered supply.'],family='TI TPD8S009, eight-line ESD protection array for DisplayPort and HDMI')('TPD8S009DSMR',package='DSM',what='eight-line 0.8 pF ESD protector for DisplayPort and HDMI')
own('TI','tpd6e001','SLLS685D, July 2006, revised September 2015',net=rails('1 2 3 6 7 8','5','10',count=10,nc='4 9'),rows=pp.E001,col=dict(vcc='5',t=4,ja='235.0'),
    gaps=pp._d001|dict(ipp_A='No surge current rating.',ppk_W='No pulse power rating.',vclamp_V=pp._why,vclamp_at_A=pp._why,vclamp_vs_ipp='No figure or table of the clamping voltage from line to ground.'),notes=[pp._why],
    cj=(5,0,((0.,1.65),(1.,1.53),(2.,1.49),(2.5,1.49),(3.,1.5),(4.,1.57),(5.,1.73)),'I/O to GND, VCC 5 V, typical, Figure 1'+pp.E001_AXIS,1.,'read by eye from the rendered page, about 0.02 pF'),
    family='TI TPDxE001, ESD protection arrays with supply clamp')('TPD6E001RSER',package='RSE10',what='six-line 1.5 pF ESD protector with supply clamp')
own('TI','tpd6e004','SLLS799C, February 2008, revised July 2023',net=rails('1 2 3 5 6 7','4','8'),rows='''vrwm_V|4|//5.5|1|highest supply voltage; a line must stay between GND and VCC
vf_V|5|/0.8/|1|1 mA
vf_at_A|5|/1/|1e-3|
vbr_V|5|6//8|1|10 uA
vbr_at_mA|5|/10/|1e-3|
ir_uA|5|//1|1e-3|
cj_pF|5|/1.6/2|1|VCC 5 V, line at VCC/2, 10 MHz
cj_at_V|5|/{vcc}/|.5|half of VCC 5 V
tj_max_C|4|//150|1|
theta_ja_K_W|4|/138.6/|1|
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|12000//|1e-3|IEC 61000-4-2 air discharge''',col=dict(vcc='5'),cj=(5,4,((1.,1.65),(2.,1.57),(3.,1.56),(4.,1.6),(5.,1.7)),'I/O to GND, VCC 5 V, typical, Figure 6-4',1.,'read by eye from the rendered page, about 0.03 pF'),
    gaps=pp._d001|dict(ipp_A='No surge current rating.',ppk_W='No pulse power rating.',vclamp_V='The sheet gives no clamping voltage.',vclamp_at_A='The sheet gives no clamping voltage.',vclamp_vs_ipp='The sheet gives no clamping voltage.'),family='TI TPD6E004, six-line ESD protection array with supply clamp')('TPD6E004RSER',package='RSE8',what='six-line 1.6 pF ESD protector with supply clamp')
own('TI','tpd5e003','SLVSBQ6B, December 2012, revised September 2015',net=lines('1 3 4 5 6','2'),rows='''vrwm_V|4|//5|1|0.1 uA
vbr_V|4|6/7/8.5|1|1 mA
vbr_at_mA|4|/1/|1|
ir_uA|4|/10/100|1e-3|5 V
rdyn_ohm|4|/0.8/1|1|I/O to GND, TLP between 6 and 10 A
rdyn_negative_ohm|4|/0.3/0.4|1|GND to I/O, TLP between 6 and 10 A
cj_pF|4|8/10/12|1|0 V, 1 MHz
cj_2p5V_pF|4|5.6/7/8.4|1|2.5 V, 1 MHz
theta_ja_K_W|4|/246.7/|1|
esd_contact_kV|3|15000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|3|15000//|1e-3|IEC 61000-4-2 air discharge
ipp_A|3|//3|1|8/20 us
ppk_W|3|//40|1|8/20 us''',clamp=[4,TLP+', I/O to GND, typical','typ',(6,'13'),(10,'16.3')],limit=('10','19.5'),tlp=(5,1,TLP+', I/O to GND, typical'),cj=(5,0,0,'I/O to GND, typical'),gaps=_TI(),family='TI TPD5E003, five-line ESD protection array')('TPD5E003DPFR',package='DPF',what='five-line 10 pF ESD protector in 1 x 1 mm')

# onsemi. SZ names are the same parts, qualified for vehicles
pp.P.update(
 X3DFN2=package('X3DFN-2 (onsemi CASE 152AF)',[.62,.32,.33],TWO(.43,.31,.3),'case outline 152AF "Recommended mounting footprint": pads 0.31 x 0.30 mm, 0.74 mm over both; body nominal, height maximum'),
 X2DFN2=package('X2DFN-2 (onsemi CASE 714AB)',[1.,.6,.4],TWO(.73,.47,.6),'case outline 714AB "Recommended mounting footprint": pads 0.47 x 0.60 mm, 1.20 mm over both; body nominal, height maximum'),
 SOD323ON=package('SOD-323 (onsemi CASE 477)',[1.7,1.25,1.],TWO(2.23,.63,.83),'case outline 477 "Recommended mounting footprint": pads 0.63 x 0.83 mm, centres 2.23 mm apart; body nominal, height maximum',BAND.replace('band; bidirectional types have no band','band')),
 SOT723=package('SOT-723 (onsemi CASE 631AA)',[1.2,.8,.55],[[1,-.49,-.4,.52,.27],[2,-.49,.4,.52,.27],[3,.49,0,.52,.36]],'case outline 631AA "Recommended mounting footprint": pads 0.27 (pin 3 0.36) x 0.52 mm, 0.40 mm to the centre line, 1.50 mm over both rows; body nominal, height maximum'),
 SC70ON=package('SC-70-3 (SOT-323, onsemi CASE 419)',[2.,1.24,1.],pp.SOT23(1.9,1.3,.9,.7),'case outline 419 "Soldering footprint": pads 0.70 x 0.90 mm, 0.65 mm to the centre line, rows 1.90 mm apart; body nominal, height maximum'),
 UDFN6=package('UDFN-6 1.2 x 1.0 (onsemi CASE 517AA)',[1.2,1.,.55],[[1,-.275,-.4,.52,.22],*[[n,(-1 if n<4 else 1)*.325,((n-1 if n<4 else 6-n)-1)*.4,.42,.22] for n in range(2,7)]],
    'case outline 517AA "Recommended mounting footprint": pads 0.22 x 0.42 mm (pin 1 0.52 mm), pitch 0.40, 1.07 mm over both rows; body nominal, height maximum'),
 SO8ON=package('SOIC-8 (onsemi CASE 751)',[4.9,3.9,1.75],pp.grid(range(1,9),5.5,1.27,1.52,.6),'case outline 751 "Soldering footprint": pads 1.52 x 0.6 mm, pitch 1.27, 4.0 mm between the rows, 7.0 mm over both; body middles, height maximum'),
 SOT143ON=package('SOT-143 (onsemi CASE 318A)',[2.92,1.3,1.12],[[1,-.975,-.76,.75,.96],[2,-.975,.96,.75,.54],[3,.975,.96,.75,.54],[4,.975,-.96,.75,.54]],
    'case outline 318A "Recommended soldering footprint": pads 0.75 x 0.54 mm (pin 1 0.96 mm, its centre 0.20 mm inward), 1.92 mm between the columns, 2.70 mm over both rows; body middles, height maximum'),
)
_ON = lambda lo=-55,hi=150:f'\ntj_max_C|1|{lo}//{hi}|1|'
_ONTLP = TLP+', I/O to GND, typical'
_53 = own('onsemi','esd5381','ESD5381/D, September 2017, Rev. 7',package='X3DFN2',net=one(),rows='''vrwm_V|2|//3.0|1|
vbr_V|2|{lo}//|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//{ir}|1e-3|3 V
cj_pF|2|/{c}/{cm}|1|bias and frequency not stated
pd_W|1|//300|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge'''+_ON(),gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no capacitance figure.'),family='onsemi ESD5381 / ESD5382, ESD protection diodes in 0201')
_53('ESD5381MUT5G',what='one-line 12 pF ESD protection diode in 0201',col=dict(lo='6.1',ir='100',c='12',cm='13'),clamp=[2,SURGE+', maximum; the first point is the minimum breakdown voltage','max',(1,'10.5')])
_53('ESD5382MUT5G',what='one-line 6 pF ESD protection diode with 14 V breakdown in 0201',col=dict(lo='14.2',ir='50',c='6',cm='8'),clamp=[2,SURGE+', maximum; the first point is the minimum breakdown voltage','max',(1,'26.0')])
own('onsemi','esd7104','ESD7104/D, August 2021, Rev. 7',net=lines('1 2 4 5','3 8','bidirectional',count=10,nc='6 7 9 10'),package='UDFN10',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.5//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5 V
vclamp_8_20us_1A_V|2|//10|1|1 A, 8/20 us
cj_pF|2|/0.3/0.35|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.2/0.3|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,_ONTLP,'typ',(8,'14.1'),(16,'19.5')],negative=[2,TLP+', GND to I/O, typical; the table gives one value for both signs of the current','typ',(8,'14.1'),(16,'19.5')],tlp=(4,0,_ONTLP),tln=(4,1,TLP+', GND to I/O, typical'),
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no figure of capacitance against voltage.'),
    ambiguities=[dict(kind='figure',keys=['vclamp_vs_ipp'],says='Page 1 draws a diode from GND to each I/O, which would conduct at about 1 V, but the negative transmission line pulse curve (Figure 7) clamps at the same 8 to 19.5 V as the positive one (Figure 6), and the table gives 14.1 V at 8 A and 19.5 V at 16 A for both signs.',used='the measured curves: each line clamps alike in both directions')],family='onsemi ESD7104, four-line low capacitance ESD protection array')('ESD7104MUTAG',what='four-line 0.3 pF ESD protector for USB 3.0 and HDMI')
_72 = own('onsemi','esd7205','ESD7205/D, January 2019, Rev. 6',net=lines('1 2','3'),rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.2/6.0/8.0|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|5 V
cj_pF|2|/{c}/{cm}|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/{l}/{lm}|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|25//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|25//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,_ONTLP,'typ',(8,'10'),(16,'12.5')],negative=[2,TLP+', GND to I/O, typical','typ',(8,'4.0'),(16,'8.0')],tlp=(5,0,_ONTLP),tln=(5,1,TLP+', GND to I/O, typical'),
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ipp_A='No surge rating.',ppk_W='No pulse power rating.',cj_vs_vr='Figure 2 (p. 3) names no package and was not taken: it reads 0.43 pF at 0 V, between the 0.34 pF and the 0.47 pF of the table, and changes by about 5 % up to 5 V.'),family='onsemi ESD7205, two-line low capacitance ESD protection array')
_72('ESD7205DT5G',package='SOT723',what='two-line 0.34 pF ESD protector for vehicle Ethernet in SOT-723',col=dict(c='0.34',cm='0.55',l='0.20',lm='0.35'))
_72('ESD7205WTT1G',package='SC70ON',what='two-line 0.47 pF ESD protector for vehicle Ethernet in SC-70',col=dict(c='0.47',cm='0.85',l='0.23',lm='0.40'))
own('onsemi','esd7241','ESD7241/D, January 2023, Rev. 4',net=both(),package='X2DFN2',rows='''vrwm_V|2|//24|1|either polarity
vbr_V|2|24.3/25/28|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.5|1|24 V
rdyn_ohm|2|/0.84/|1|TLP
cj_pF|2|//1.0|1|0 V, 1 MHz
cj_1GHz_pF|2|//0.7|1|0 V, 1 GHz
ipp_A|1|//3|1|8/20 us
ppk_W|1|//120|1|8/20 us
pd_W|1|//300|1e-3|recommended minimum pads on FR-4, 25 C
theta_ja_K_W|1|/400/|1|
esd_contact_kV|1|28//|1|IEC 61000-4-2 contact discharge'''+_ON(),clamp=[2,TLP+', pin 1 to pin 2, typical','typ',(8,'38'),(16,'48')],tlp=(4,4,TLP+', pin 1 to pin 2, typical'),
    gaps=dict(),notes=['The figure of the other way, pin 2 to pin 1, agrees within 1 % (p. 4 Figure 12); one curve is stored for both.'],family='onsemi ESD7241, bidirectional 24 V ESD protection diode')('ESD7241N2T5G',what='one-line 24 V bidirectional ESD protector, 1 pF at most, in 0402',cj=(3,1,((0.,.5375),(3.81,.572),(7.4,.551),(11.,.5505),(14.6,.5505),(18.2,.549),(21.8,.547)),'typical, positive side',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
_73 = own('onsemi','esd7351','ESD7351/D, February 2024, Rev. 6',net=one(),rows='''vrwm_V|2|//3.3|1|
vbr_V|2|5.0//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//50|1e-3|3.3 V
rdyn_ohm|2|/0.35/|1|TLP
vclamp_8_20us_1A_V|2|//8.0|1|1 A, 8/20 us
vclamp_8_20us_V|2|//10|1|3 A, 8/20 us
cj_pF|2|/0.43/0.6|1|0 V, 1 MHz
pd_W|1|//150|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
esd_contact_kV|1|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|20//|1|IEC 61000-4-2 air discharge'''+_ON(),tlp=(3,4,TLP+', cathode to anode, typical'),tln=(3,5,TLP+', anode to cathode, typical'),cj=(3,1,0,'typical'),
    gaps=dict(ipp_A='No surge rating; the clamping voltage is given up to 3 A.',ppk_W='No pulse power rating.'),family='onsemi ESD7351, low capacitance ESD protection diode')
for _m,_pk,_at in (('HT1G','SOD323ON','SOD-323'),('XV2T1G','SOD523','SOD-523'),('P2T5G','SOD923','SOD-923')):
    _73('ESD7351'+_m,package=_pk,what=f'one-line 0.43 pF 3.3 V ESD protection diode in {_at}')
own('onsemi','esd8104','ESD8104/D, February 2024, Rev. 9',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),package='UDFN10',rows='''vrwm_V|2|//3.3|1|
vbr_V|2|4.0/5.0/|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|3.3 V
rdyn_ohm|2|/0.36/|1|I/O to GND, TLP
rdyn_negative_ohm|2|/0.44/|1|GND to I/O, TLP
cj_pF|2|/0.30/0.37|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.15/0.20|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,_ONTLP,'typ',(8,'8.5'),(16,'11.4')],negative=[2,TLP+', GND to I/O, typical','typ',(8,'4.5'),(16,'8.0')],tlp=(4,0,_ONTLP),tln=(4,1,TLP+', GND to I/O, typical'),
    gaps=dict(ipp_A='No surge rating.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no figure of capacitance against voltage.'),family='onsemi ESD8104, four-line low capacitance ESD protection array')('ESD8104MUTAG',what='four-line 0.3 pF 3.3 V ESD protector for USB 3.1 and HDMI 2.0')
_hold = lambda v,i:f'The part snaps back from VBR to {v} V (holding voltage, {i} mA) once it triggers: a line whose driver can hold more than that current above {v} V stays shorted.'
_83 = own('onsemi','esd8351','ESD8351/D, November 2025, Rev. 13',net=one(),rows='''vrwm_V|2|//3.3|1|
vbr_V|2|5.5/7.0/7.8|1|1 mA, before the snapback
vbr_at_mA|2|/1/|1|
vhold_V|2|/1.15/|1|after the snapback
ihold_A|2|/20/|1e-3|holding current
ir_uA|2|//500|1e-3|3.3 V
rdyn_ohm|2|/0.62/|1|pin 1 to pin 2, TLP
rdyn_negative_ohm|2|/0.59/|1|pin 2 to pin 1, TLP
vclamp_8_20us_V|2|/8.2/|1|5 A, 8/20 us
cj_pF|2|/{c}/0.55|1|0 V, 1 MHz
ipp_A|1|//5.0|1|8/20 us, 25 C
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,TLP+', cathode to anode, typical','typ',(8,'6.5'),(16,'11.2')],tlp=(3,4,TLP+', cathode to anode, typical'),tln=(3,5,TLP+', anode to cathode, typical'),
    notes=[_hold('1.15','20')],family='onsemi ESD8351, low capacitance snapback ESD protection diode')
_nofig = dict(ppk_W='No pulse power rating.',cj_vs_vr='The capacitance figure names no package; it reads 0.28 pF at 0 V, near the 0.25 pF of the ESD8351MUT5G, not the 0.40 pF of this one.')
_83('ESD8351HT1G',package='SOD323ON',what='one-line 0.4 pF 3.3 V snapback ESD protection diode in SOD-323',col=dict(c='0.40'),gaps=_nofig)
_83('ESD8351XV2T1G',package='SOD523',what='one-line 0.4 pF 3.3 V snapback ESD protection diode in SOD-523',col=dict(c='0.40'),gaps=_nofig)
_83('ESD8351MUT5G',package='X3DFN2',what='one-line 0.25 pF 3.3 V snapback ESD protection diode in 0201',col=dict(c='0.25'),gaps=dict(ppk_W='No pulse power rating.'),cj=(3,0,0,'typical, Figure 1; the figure names no package'))
own('onsemi','esd8472','ESD8472/D, January 2025, Rev. 13',net=both(),package='X3DFN2',rows='''vrwm_V|2|//5.3|1|either polarity
vbr_V|2|7.0//12|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//50|1e-3|5.3 V
rdyn_ohm|2|/0.75/|1|TLP
vclamp_8_20us_1A_V|2|/11/15|1|1 A, 8/20 us
vclamp_8_20us_V|2|/15/17.8|1|2.4 A, 8/20 us
cj_pF|2|/0.20/0.30|1|0 V, 1 MHz
cj_1GHz_pF|2|/0.15/0.30|1|0 V, 1 GHz
ipp_A|1|//2.4|1|8/20 us, 25 C
pd_W|1|//300|1e-3|recommended minimum pads on FR-4, 25 C
theta_ja_K_W|1|/400/|1|
esd_contact_kV|1|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|20//|1|IEC 61000-4-2 air discharge'''+_ON(),tlp=(3,0,TLP+', either polarity, typical'),
    gaps=dict(ppk_W='No pulse power rating.',cj_vs_vr='Figure 4 is a picture whose axis labels are too small to read reliably; the capacitance is flat over the voltage in it.'),family='onsemi ESD8472, bidirectional ultra low capacitance ESD protection diode')('ESD8472MUT5G',what='one-line 0.2 pF bidirectional ESD protector for antennas in 0201')
own('onsemi','esd8704','ESD8704/D, February 2024, Rev. 6',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),package='UDFN10',rows='''vrwm_V|2|//3.3|1|
vbr_V|2|5.0/6.0/|1|1 mA, before the snapback
vbr_at_mA|2|/1/|1|
vhold_V|2|/1.9/|1|after the snapback
ihold_A|2|/20/|1e-3|holding current
ir_uA|2|//1.0|1|3.3 V
rdyn_ohm|2|/0.30/|1|I/O to GND, TLP
rdyn_negative_ohm|2|/0.38/|1|GND to I/O, TLP
cj_pF|2|/0.30/0.50|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.15/0.25|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,_ONTLP,'typ',(8,'4.7'),(16,'6.6')],negative=[2,TLP+', GND to I/O, typical','typ',(8,'4.0'),(16,'6.7')],tlp=(4,0,_ONTLP),tln=(4,1,TLP+', GND to I/O, typical'),cj=(5,0,0,'I/O to GND, typical'),
    gaps=dict(ipp_A='No surge rating.',ppk_W='No pulse power rating.'),notes=[_hold('1.9','20')],family='onsemi ESD8704, four-line snapback ESD protection array')('ESD8704MUTAG',what='four-line 0.3 pF 3.3 V snapback ESD protector for USB 3.1')
own('onsemi','esd9r3.3s','ESD9R3.3S/D, February 2024, Rev. 3',net=one(),package='SOD923',rows='''vrwm_V|2|//3.3|1|
vbr_V|2|4.8//|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//1.0|1e-3|1 V, 0 to 50 C
vf_V|2|//1.0|1|10 mA
vf_at_A|2|/10/|1e-3|
cj_pF|2|/0.5/0.9|1|0 V, 1 MHz
pd_W|1|//150|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
esd_contact_kV|1|10//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,SURGE+', maximum; the first point is the minimum breakdown voltage','max',(1,'7.8')],
    gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no capacitance figure.'),notes=['The leakage limit of 1 nA is at 1 V, not at the stand-off voltage of 3.3 V.'],family='onsemi ESD9R3.3S, ultra low leakage ESD protection diode')('ESD9R3.3ST5G',what='one-line 0.5 pF ESD protection diode with 1 nA leakage at 1 V in SOD-923')
own('onsemi','esdr0502n','ESDR0502N/D, February 2024, Rev. 7',net=lines('5 4 6','1',count=6,nc='2 3',names={'5':'D+','4':'D-','6':'VBUS'}),package='UDFN6',rows='''vrwm_V|2|//5.5|1|
vbr_V|2|6.0//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5.5 V
cj_pF|2|/0.3/0.6|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.3/0.6|1|I/O to I/O, 0 V, 1 MHz
ipp_A|1|//3.0|1|8/20 us, pin 6 to pin 1
ppk_W|1|//100|1|8/20 us, pin 6 to pin 1
esd_contact_kV|1|8.0//|1|IEC 61000-4-2 contact discharge'''+_ON(-40,125),gaps=dict(rdyn_ohm='Not given.',vclamp_V='No clamping voltage at a stated current, only screenshots of an 8 kV discharge.',vclamp_at_A='No clamping voltage.',vclamp_vs_ipp='No clamping voltage at a stated current.',cj_vs_vr='The sheet has no capacitance figure.'),
    notes=['The capacitance is that of D+ and D-; the clamp of VBUS (pin 6) is a plain diode without steering diodes, and the sheet gives no capacitance for it.'],
    ambiguities=[dict(kind='document',keys=['ipp_A','ppk_W'],says='p. 1: the pinout drawing names pin 1 GND and pin 6 VBUS; the schematic beside it puts the number 1 on a line with steering diodes like 4 and 5, and leaves the common rail without a number.',used='the pinout: pin 1 is the common rail; the surge rating from pin 6 to pin 1 agrees with it.')],
    family='onsemi ESDR0502N, USB 2.0 ESD protection array')('ESDR0502NMUTAG',what='USB 2.0 ESD protector: two 0.3 pF lines and VBUS')
own('onsemi','esd5b5.0st1','ESD5B5.0ST1/D, November 2026, Rev. 9',net=both(),package='SOD523',rows='''vrwm_V|2|//5.0|1|either polarity
vbr_V|2|5.8//7.8|1|1 mA, either polarity
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//1.0|1|5 V
cj_pF|2|/32/|1|0 V, 1 MHz
ppk_W|2|//50|1|8/20 us
ppk_10_1000us_W|2|//10|1|10/1000 us
pd_W|2|//200|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|30//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//150|1|''',gaps=dict(rdyn_ohm='Not given.',ipp_A='No current rating beside the 50 W pulse power.',vclamp_V='No clamping voltage at a stated current, only screenshots of an 8 kV discharge.',vclamp_at_A='No clamping voltage.',vclamp_vs_ipp='No clamping voltage at a stated current.',cj_vs_vr='The sheet has no capacitance figure.'),
    family='onsemi ESD5B, bidirectional ESD protection diode')('ESD5B5.0ST1G',what='one-line 32 pF bidirectional 5 V ESD protector in SOD-523')
_nup = '''vrwm_V|2|//5.0|1|
vbr_V|2|6.0//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//5.0|1|5 V
cj_pF|2|/3.0/5.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/1.5/3.0|1|I/O to I/O, 0 V, 1 MHz
ipp_A|2|//28|1|8/20 us, pin 5 to pin 2
ppk_W|1|//500|1|8/20 us, pin 5 to pin 2
vclamp_supply_5A_V|2|/8.5/12.5|1|5 A, 8/20 us, pin 5 to pin 2
vclamp_supply_8A_V|2|/8.9/20|1|8 A, 8/20 us, pin 5 to pin 2
esd_contact_kV|1|20000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|1|20000//|1e-3|IEC 61000-4-2 air discharge'''+_ON(-40,125)
for _m,_f,_n,_net in (('NUP2202W1T2G','nup2202w1','two',rails('1 6','2','5',count=6,nc='3 4',rail='VP')),('NUP4202W1T2G','nup4202w1','four',rails('1 3 4 6','2','5',rail='VP'))):
    own('onsemi',_f,_f.upper()+'/D, October 2025, Rev. 5',net=_net,package='SC88',rows=_nup,cj=(4,1,0,'I/O to GND, typical'),cll=(4,1,1,'I/O to I/O, typical'),supplyfig=(4,2,SURGE+', pin 5 to pin 2, typical'),
        gaps=dict(rdyn_ohm='Not given; the slope of vclamp_supply_vs_ipp gives that of the supply clamp.',vclamp_V='The clamping voltages are those of the supply clamp alone, pin 5 to pin 2 (vclamp_supply_8A_V); a line has a steering diode more.',vclamp_at_A='See vclamp_V.',vclamp_vs_ipp='No clamping voltage from a line to ground; vclamp_supply_vs_ipp is that of the supply clamp.'),
        family=f'onsemi {_f.upper()}, low capacitance surge protection array')(_m,what=f'{_n}-line 3 pF ESD and surge protector with supply clamp in SC-88')
own('onsemi','nup2125','NUP2125/D, May 2026, Rev. 9',net=lines('1 2','3','bidirectional'),package='SC70ON',rows='''vrwm_V|2|//24|1|the sheet prints it as a minimum
vbr_V|2|27/28.5/32|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|/15/100|1e-3|24 V
rdyn_ohm|2|/0.94/|1|TLP
vclamp_8_20us_1A_V|2|/33.4/36.6|1|1 A, 8/20 us
cj_pF|2|/7.0/10|1|line to GND, 0 V, 1 MHz
cj_5V_pF|2|/4.5/6.0|1|line to GND, 5 V, 1 MHz
ipp_A|1|//3|1|8/20 us
ppk_W|1|//200|1|8/20 us, per line
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(-55,175),clamp=[2,TLP+', line to GND, typical','typ',(4,'42'),(8,'43'),(16,'56'),(20,'69')],cj=(3,1,1,'line to GND, 25 C, typical'),
    ambiguities=[dict(kind='document',keys=['vclamp_8_20us_1A_V'],says='p. 2 gives 44.0 V typical and 50.0 V maximum at 13 A (8/20 us); p. 1 rates the part at 3 A, Figure 7 reads 41 V at 3 A, and the sheet of the NUP2115L has 44 and 50 V at 3 A.',used='the point at 1 A only; the 13 A look like a misprint of 3 A.')],
    family='onsemi NUP2125, two-line bidirectional bus protector')('NUP2125WTT1G',what='27 V two-line bidirectional protector for CAN FD and LIN in SC-70')
_CAN = '''vrwm_V|2|//{v}|1|the sheet prints it as a minimum
ir_uA|2|//100|1e-3|{v} V
vbr_at_mA|2|/1/|1|
ipp_A|2|//{ipp}|1|8/20 us
ppk_W|{pp}|//{w}|1|8/20 us, per line
esd_contact_kV|{pp}|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|{pp}|-55//150|1|
'''
own('onsemi','nup3105l','NUP3105L/D, November 2026, Rev. 6',net=lines('1 2','3','bidirectional',names={'1':'line 1','2':'line 2'}),package='SOT23',rows=_CAN+'vbr_V|2|35.6//|1|1 mA\ncj_pF|2|//30|1|line to GND, 0 V, 1 MHz',col=dict(v='32',ipp='8.0',w='350',pp=1),clamp=[2,SURGE+', maxima','max',(5,'59'),(8,'66')],
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet has no capacitance figure.'),family='onsemi NUP3105L, two-line bidirectional CAN bus protector')('NUP3105LT1G',what='32 V two-line bidirectional CAN bus protector for 24 V systems')
own('onsemi','nup2115l','NUP2115L/D, November 2026, Rev. 6',net=lines('1 2','3','bidirectional',names={'1':'line 1','2':'line 2'}),package='SOT23',rows=_CAN+'vbr_V|2|26.2//32|1|1 mA\ncj_pF|2|//10|1|line to GND, 0 V, 1 MHz',col=dict(v='24',ipp='3.0',w='200',pp=1),clamp=[2,SURGE+', typical','typ',(1,'33.4'),(3,'44')],limit=('3','50'),
    cj=(3,2,1,'line to GND, 25 C, typical'),gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),family='onsemi NUP2115L, two-line bidirectional FlexRay bus protector')('NUP2115LT1G',what='24 V two-line bidirectional protector for FlexRay and CAN, 10 pF at most')
own('onsemi','nup1105l','NUP1105L/D, November 2026, Rev. 9',net=(lambda n:n|dict(pins=n['pins']|{'3':'common cathode of both diodes; open for one bidirectional line'}))(both(na='A1 (anode of diode 1)',nb='A2 (anode of diode 2)')),package='SOT23',rows=_CAN+'vbr_V|2|25.7//28.4|1|1 mA\ncj_pF|2|//30|1|anode to anode, 0 V, 1 MHz\ncj_one_diode_pF|2|//60|1|anode to the common cathode, 0 V, 1 MHz',
    col=dict(v='24',ipp='8.0',w='350',pp=2),clamp=[2,SURGE+', maxima','max',(5,'40'),(8,'44')],gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='Figure 5 is of one diode (55 pF at 0 V, 20 pF at 11 V), not of the two in series.'),
    notes=['Between pins 1 and 2 the part is one bidirectional clamp; with pin 3 on the line or on ground it gives two unidirectional ones.'],family='onsemi NUP1105L, one-line bidirectional LIN and CAN bus protector')('NUP1105LT1G',what='24 V one-line bidirectional LIN and single-wire CAN bus protector')
own('onsemi','srda05-4r2','SRDA05-4R2/D, June 2025, Rev. 7',net=rails('1 4 6 7','5','2',count=8,names={'2':'REF 1 (supply, joined to 3)','3':'REF 1 (supply, joined to 2)','5':'REF 2 (GND, joined to 8)','8':'REF 2 (GND, joined to 5)'}),package='SO8ON',rows='''vrwm_V|2|//5.0|1|the voltage of the leakage row
vbr_V|2|6.0//|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//10|1|5 V
cj_pF|2|/10/15|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/5/8|1|I/O to I/O, 0 V, 1 MHz
ppk_W|1|//500|1|8/20 us
ipp_A|1|//23|1|IEC 61000-4-5, 8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,SURGE+', maxima','max',(1,'9.8'),(10,'12')],surge=(3,3,SURGE+', typical'),gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet has no capacitance figure.'),
    notes=['The table does not say between which pins the clamping voltage is measured.'],family='onsemi SRDA05-4, four-line surge protection array')('SRDA05-4R2G',what='four-line 10 pF ESD and lightning protector with supply clamp in SO-8')
_CM = '''vrwm_V|{t}|//5.5|1|maximum operating supply voltage VP-VN; the line clamps to the rails
ir_uA|{t}|/0.1/1.0|1|channel leakage, 25 C, VP 5 V, VN 0 V
vf_V|{t}|0.60/0.80/0.95|1|8 mA, 25 C, top and bottom diode
vf_at_A|{t}|/8/|1e-3|
cj_at_V|{t}|/1.65/|1|
vclamp_V|{t}|/{vc}/|1|positive transient, 8/20 us, 1 A, VP floating, 25 C
vclamp_at_A|{t}|/1/|1|
vclamp_negative_1A_V|{t}|/{vn}/|1|negative transient magnitude, 8/20 us, 1 A, VP floating, 25 C
rdyn_ohm|{t}|/{r}/|1|positive transient, 8/20 us, 1 A, any I/O to ground, VP floating
rdyn_negative_ohm|{t}|/{rn}/|1|negative transient, 8/20 us, 1 A
esd_contact_kV|{t}|{esd}//|1|IEC 61000-4-2 contact discharge
'''
_CMgap = dict(ipp_A='No surge current rating: clamping is given at 1 A (8/20 us).',ppk_W='No pulse power rating.',vclamp_vs_ipp='The sheet gives one clamping point per polarity (1 A) and no clamping figure.')
_dis = 'The pages of the sheet are stamped "DISCONTINUED, this device is not recommended for new design".'
_CMCJ = ((0.,.87),(.5,.82),(1.,.82),(1.5,.84),(2.,.87),(2.5,.93),(3.,1.02),(3.3,1.12))
_1213 = own('onsemi','cm1213a','CM1213A/D, August 2024, Rev. 17',rows=_CM+'vbr_V|4|6.5//9.0|1|10 mA, channel to VN\nvbr_at_mA|4|/10/|1|\ncj_pF|4|/0.85/1.2|1|channel to VN, 1 MHz, VP 3.3 V, VIN 1.65 V',
    cj=(5,0,_CMCJ,'channel to VN, 1 MHz, VP 3.3 V with 0.1 uF between VP and VN, 25 C, typical; the figure is an embedded picture',1.,'read by eye from the rendered page, about 0.03 pF'),
    gaps=_CMgap|dict(tj_max_C='Only the operating temperature range is given (-40 to 150 C).'),notes=[_dis],family='onsemi CM1213A, low capacitance ESD protection array, steering diodes with supply Zener')
_k = dict(t=4,vc='10',vn='1.7',r='0.9',rn='0.5',esd='12')
_1213('CM1213A-01SO',package='SOT23',net=rails('1','3','2',names={'1':'CH1'},rail='VP'),what='one-channel 0.85 pF ESD protector with supply Zener in SOT-23',col=_k)
_1213('CM1213A-02SR',package='SOT143ON',net=rails('2 3','1','4',names={'2':'CH1','3':'CH2'},rail='VP'),what='two-channel 0.85 pF ESD protector with supply Zener in SOT-143',col=_k)
own('onsemi','cm1293a','CM1293A/D, August 2024, Rev. 9',package='SOT143ON',net=rails('2 3','1','4',names={'2':'CH1','3':'CH2'},rail='VP'),rows=_CM+'cj_pF|3|//2.0|1|channel to VN, 1 MHz, VP 3.3 V, VIN 1.65 V\ncj_line_line_pF|3|/1.5/|1|channel to channel',
    gaps=_CMgap|dict(vbr_V='The sheet prints no breakdown voltage of the supply Zener.',vbr_at_mA='No breakdown test current: see vbr_V.',tj_max_C='Only the operating temperature range is given (-40 to 85 C).'),
    cj=(4,0,_CMCJ,'channel to VN, 1 MHz, VP 3.3 V with 0.1 uF between VP and VN, 25 C, typical; the figure is an embedded picture',1.,'read by eye from the rendered page, about 0.03 pF'),notes=[_dis],col=dict(t=3,vc='9.9',vn='1.6',r='0.96',rn='0.5',esd='8'),family='onsemi CM1293A, low capacitance ESD protection array, steering diodes with supply Zener')('CM1293A-02SR',what='two-channel ESD protector with supply Zener, 2 pF at most, in SOT-143')

pp.P.update(
 SOT553ON=package('SOT-553 (onsemi CASE 463B)',[1.6,1.2,.6],[[1,-.675,-.5,.45,.3],[2,-.675,0,.45,.3],[3,-.675,.5,.45,.3],[4,.675,.5,.45,.3],[5,.675,-.5,.45,.3]],'case outline 463B "Recommended mounting footprint": pads 0.30 x 0.45 mm, pitch 0.50, rows 1.35 mm apart; body nominal, height maximum'),
 SC74ON=package('SC-74 (onsemi CASE 318F)',[3.,1.5,1.1],pp.SIX(2.4,.95,1.,.7),'case outline 318F "Soldering footprint": pads 1.00 x 0.70 mm, pitch 0.95, rows 2.40 mm apart; body nominal, height maximum'),
)
own('onsemi','esd7m5.0d','ESD7M5.0D/D, February 2024, Rev. 7',net=lines('1 2','3'),package='SOT723',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.4//|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//1.0|1|5.0 V
cj_pF|2|//2.5|1|line to GND, 0 V, 1 MHz
cj_line_line_pF|2|//1.25|1|pin 1 to pin 2, 0 V, 1 MHz
vf_V|2|//1.1|1|10 mA
vf_at_A|2|/10/|1e-3|
pd_W|1|//150|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
esd_contact_kV|1|10//|1|IEC 61000-4-2 contact discharge'''+_ON(-55,125),clamp=[2,SURGE+', maximum; the first point is the minimum breakdown voltage','max',(1,'10.4')],
    gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no capacitance figure.'),notes=['Between pins 1 and 2 the part is one bidirectional clamp of half the capacitance.'],family='onsemi ESD7M5.0D, dual ultra low capacitance ESD protection diode')('ESD7M5.0DT5G',what='two-line 2.5 pF 5 V ESD protector in SOT-723')
_9c = own('onsemi','esd9c3.3s','ESD9C3.3S/D, February 2024, Rev. 7',net=one(),package='SOD923',rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{lo}//|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//{ir}|1|{v} V
cj_pF|2|/{c}/{cm}|1|0 V, 1 MHz
vf_V|2|//1.1|1|10 mA
vf_at_A|2|/10/|1e-3|
pd_W|1|//150|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
esd_contact_kV|1|8.0//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(),gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating.',ppk_W='No pulse power rating.',vclamp_V='No clamping voltage at a stated current, only screenshots of an 8 kV discharge.',vclamp_at_A='No clamping voltage.',vclamp_vs_ipp='No clamping voltage at a stated current.',cj_vs_vr='The sheet has no capacitance figure.'),
    family='onsemi ESD9C, ESD protection diodes for high-speed lines')
_9c('ESD9C3.3ST5G',what='one-line 13 pF 3.3 V ESD protection diode in SOD-923',col=dict(v='3.3',lo='5.0',ir='1.0',c='12.8',cm='13'))
_9c('ESD9C5.0ST5G',what='one-line 6 pF 5 V ESD protection diode in SOD-923',col=dict(v='5.0',lo='11.0',ir='0.5',c='6.0',cm='6.2'))
_2114 = own('onsemi','nup2114','NUP2114/D, November 2025, Rev. 4',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.5/7.5/|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/0.01/1.0|1|5 V
cj_pF|2|/0.8/1.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|//0.5|1|I/O to I/O, 0 V, 1 MHz
ipp_A|2|//12|1|8/20 us
vclamp_supply_5A_V|2|/9.0/|1|5 A, 8/20 us, VP to VN
vclamp_supply_8A_V|2|/10/|1|8 A, 8/20 us, VP to VN
esd_contact_kV|1|13000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|1|15000//|1e-3|IEC 61000-4-2 air discharge'''+_ON(-40,125),clamp=[2,SURGE+', maximum; the first point is the typical breakdown voltage','max',(1,'12')],
    gaps=dict(rdyn_ohm='Not given; the two clamping voltages of the supply clamp are 1 V apart over 3 A.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no capacitance figure.'),notes=['Note 3 of the table gives the clamping voltages at 5 A and 8 A for pin 5 to pin 2, which are VP and VN of the TSOP-6; they are taken for VP to VN of both packages.'],family='onsemi NUP2114, two-line ESD protection array with supply clamp')
_2114('NUP2114UPXV5T1G',package='SOT553ON',net=rails('4 5','2','1',count=5,nc='3',rail='VP'),what='two-line 0.8 pF USB 2.0 ESD protector with supply clamp in SOT-553')
_2114('NUP2114UCMR6T1G',package='TSOP6',net=rails('1 6','2','5',count=6,nc='3 4',rail='VP'),what='two-line 0.8 pF USB 2.0 ESD protector with supply clamp in TSOP-6')
_nz = own('onsemi','nzqa5v6xv5t1','NZQA5V6XV5T1/D, February 2026, Rev. 6',net=lines('1 3 4 5','2'),package='SOT553ON',rows='''vrwm_V|2|//{v}|1|the voltage of the leakage row
vbr_V|2|{b}|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//{ir}|1|{v} V
cj_pF|2|/{c}/|1|0 V, 1 MHz
vf_V|2|//1.3|1|200 mA
vf_at_A|2|/200/|1e-3|
ppk_W|2|//100|1|8/20 us
ipp_A|2|//{i}|1|8/20 us
pd_W|2|//300|1e-3|25 C, one diode
theta_ja_K_W|2|/370/|1|one diode
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|30//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//150|1|''',gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='Figure 4 gives the capacitance over the breakdown voltage, not over the bias.'),family='onsemi NZQA, quad ESD protection arrays with a common anode')
for _m,_b,_v,_ir,_i,_vc,_c,_r in (('5V6','5.32/5.6/5.88','3.0','1.0','10','10.5','90',2),('6V2','5.89/6.2/6.51','4.0','0.5','9.0','11.5','80',1),('6V8','6.46/6.8/7.14','4.3','0.1','8.0','12.5','70',0)):
    _nz(f'NZQA{_m}XV5T1G',what=f'four-line {_c} pF ESD protection array in SOT-553, {_v} V stand-off',col=dict(v=_v,b=_b,ir=_ir,c=_c,i=_i),clamp=[2,SURGE+', maxima','max',(float(_i),_vc)],tlp=(3,2,SURGE+', typical',_r))
_sm = own('onsemi','sms05t1','SMS05T1/D, August 2024, Rev. 10',net=lines('1 3 4 6','2 5'),package='SC74ON',rows='''vrwm_V|2|//{v}|1|the voltage of the leakage row
vbr_V|2|{b}|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//{ir}|1|{v} V
cj_pF|2|{c}|1|0 V, 1 MHz; the figure reads between the limits
ppk_W|1|//350|1|8/20 us
ipp_A|2|//{i}|1|8/20 us
pd_W|1|//225|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/556/|1|FR-5 board 1.0 x 0.75 in
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(),gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),family='onsemi SMS05T1 series, quad surge protection arrays with a common anode')
for _r,(_m,_b,_v,_ir,_i,_v1,_v2,_c) in zip((3,2,1,0), (('05','6.0//7.2','5.0','20','23','9.8','15.5','250//400'),('12','13.3//15','12','1.0','15','19.0','23.0','80//150'),('15','16.7//18.5','15','1.0','12','24.0','29.0','60//125'),('24','26.7//32','24','1.0','8','40.0','44.0','40//75'))):
    _sm(f'SMS{_m}T1G',what=f'four-line {_v} V, 350 W ESD and surge protection array in SC-74',col=dict(v=_v,b=_b,ir=_ir,c=_c,i=_i),clamp=[2,SURGE+', maxima','max',(5,_v1),(float(_i),_v2)],tlp=(3,3,SURGE+', typical',_r),cj=(3,5,3-_r,'25 C, typical'))
own('onsemi','lc03-6r2','LC03-6R2/D, July 2025, Rev. 6',net=lines('1 4','2 3 6 7',names={'8':'line 1 (joined to 1)','5':'line 2 (joined to 4)','1':'line 1 (joined to 8)','4':'line 2 (joined to 5)'}),package='SO8ON',rows='''vrwm_V|2|//5.0|1|the voltage of the leakage row
vbr_V|2|6.8//|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//20|1|5.0 V
cj_pF|2|/16/25|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/8.0/12|1|I/O to I/O, 0 V, 1 MHz
ppk_W|1|//2000|1|8/20 us
ipp_A|1|//100|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,SURGE+', maxima','max',(50,'15'),(100,'20')],surge=(2,3,SURGE+', typical'),gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet has no capacitance figure.'),
    notes=['Inside each line has two steering diodes, one to the common pins and one to a rail without a pin, and one clamp stands between the two.'],family='onsemi LC03-6R2, two-line 2 kW surge protection array')('LC03-6R2G',what='two-line 16 pF, 2 kW (100 A) lightning surge protector for T1/E1 lines in SO-8')

# ProTek Devices. Base part numbers; an order code adds a lead-free and a reel suffix
_so8 = 'SO-8 outline, "Pad layout dimensions": pads 1.02 to 1.27 mm x 0.64 to 0.89 mm, pitch 1.14 to 1.40, 3.94 to 4.17 mm between the rows; body middles, height maximum'
_s143 = [[1,-.965,-.825,.89,1.195],[2,-.965,1.0,.89,.84],[3,.965,1.0,.84,.84],[4,.965,-1.0,.84,.84]]
pp.P.update(
 PT323=package('SOD-323 (ProTek)',[1.75,1.3,1.1],TWO(2.21,.785,.785),'SOD-323 "Pad layout dimensions": pads 0.66 to 0.91 mm square, 2.87 to 3.12 mm over both; body middles, height maximum',BAND.replace('band; bidirectional types have no band','band') if 'band; bidirectional' in BAND else BAND),
 PT79=package('SC-79 (ProTek)',[1.2,.8,.7],TWO(1.56,.38,.51),'SC-79 "Pad layout dimensions": pads 0.25 to 0.51 mm x 0.38 to 0.64 mm, 1.85 to 2.03 mm over both; body middles, height maximum'),
 PT0603=package('DFN-0603-2 (ProTek)',[.6,.3,.325],TWO(.4,.25,.32),'"Pad layout dimensions": pads 0.25 x 0.32 mm, 0.15 mm apart, 0.65 mm over both; body middles, height maximum'),
 PT1006=package('DFN1006-2 (ProTek)',[1.01,.61,.5],TWO(.7,.4,.6),'"Pad layout dimensions": pads 0.40 x 0.60 mm, 1.10 mm over both; body middles, height maximum'),
 PT0402=package('DFN-2 0402 (ProTek)',[.975,.58,.565],TWO(.925,.475,.65),'"Pad layout dimensions": pads 0.40 to 0.55 mm x 0.60 to 0.70 mm, 1.30 to 1.50 mm over both; body middles, height maximum'),
 PT23=package('SOT-23 (ProTek)',[2.92,1.3,1.11],pp.SOT23(2.005,1.88,.84,.84),'SOT-23 "Pad layout dimensions": pads 0.71 to 0.97 mm square, 0.81 to 1.07 mm to the centre line, rows 1.88 to 2.13 mm apart; body middles, height maximum'),
 PT8=package('SO-8 (ProTek)',[4.9,3.9,1.75],pp.grid(range(1,9),5.2,1.27,1.145,.765),_so8),
 PT143=package('SOT-143 (ProTek)',[2.92,1.295,1.14],_s143,'SOT-143 "Pad layout dimensions": pads 0.71 to 0.97 mm square (pin 1 1.07 to 1.32 mm wide, its outer edge in line), columns 1.88 to 2.13 mm and rows 1.80 to 2.06 mm apart; body middles, height maximum'),
 PT563=package('SOT-563 (SC-89, ProTek)',[1.6,1.175,.6],pp.SIX(1.45,.5,.85,.3),'"Pad layout dimensions": pads 0.30 x 0.85 mm, pitch 0.50, rows 1.45 mm apart, 2.30 mm over both; body middles, height maximum'),
 PT236=package('SOT-23-6 (ProTek)',[2.925,1.625,1.3],pp.SIX(2.4,.95,1.,.7),'"Pad layout dimensions": pads 0.70 x 1.00 mm, pitch 0.95, rows 2.40 mm apart; body middles, height maximum'),
)
_pesd = 'The features say compatible with the IEC 61000-4-2 levels; the ratings table has no ESD rating.'
_PT = '''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|{ma} mA
vbr_at_mA|2|/{ma}/|1|
ir_uA|2|{ir}|{nano}|{v} V
cj_pF|2|{c}|1|{cc}
ppk_W|2|//{w}|1|8/20 us
tj_max_C|2|{t}|1|{tt}
'''
def _pt(file,revision,what,w,rows='',tt='printed as operating temperature',t='-55//150',ma='1',cc='0 V, 1 MHz',nano='1',gaps=(),**common):
    """The table of a ProTek sheet: part, stand-off, breakdown, clamping points (the last one at the rated current when rated), leakage, capacitance."""
    add = own('ProTek Devices',file,revision,dir='protek',rows=_PT+rows,**common)
    def part(mpn,v,b,points,ir,c,rated=True,**k):
        g = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV=_pesd,cj_vs_vr='The sheet has no capacitance figure.')|dict(gaps)
        extra = k.pop('rows','')
        if rated:
            extra += f'\nipp_A|2|//{points[-1][0]}|1|8/20 us'
        elif 'ipp_A' not in rows:
            g['ipp_A'] = 'No current rating beside the pulse power; the clamping voltage is given at 1 A.'
        for q in ('esd_contact_kV','ipp_A','rdyn_ohm'):
            if q+'|' in rows+extra:
                g.pop(q,None)
        b = b if '/' in b else b+'//'
        k = dict(clamp=[2,SURGE+', maxima','max',*((float(i),u) for i,u in points)],what=what.format(v=v,c=c.strip('/')),gaps=g)|k
        add(mpn,rows='\n'.join(x for x in (_PT+rows+'\n'+extra).split('\n') if x),col=dict(v=v,b=b,ir=ir if '/' in ir else '//'+ir,c=c if '/' in c else f'/{c}/',w=w,ma=ma,cc=cc,t=t,tt=tt,nano=nano),**k)
    return part
_protek = _pt
_psd = _pt('psd','05118.R16 2/23','one-line {v} V, 500 W ESD and surge protection diode in SOD-323, {c} pF','500',package='PT323',net=one(),family='ProTek PSD03 to PSD36, ESD and surge protection diodes',gaps=dict(cj_vs_vr='Figure 5 gives one capacitance curve and names no type.'))
for _m,*_r in (('PSD05','5.0','6.0',[('1','9.8')],'10','350'),('PSD12','12.0','13.3',[('1','19.0')],'1','150'),('PSD36','36.0','40.0',[('1','60.0')],'1','75')):
    _psd(_m,*_r,rated=False)
_psd = _pt('psd','05118.R16 2/23','one-line {v} V, 400 W bidirectional ESD and surge protection diode in SOD-323, {c} pF','400',package='PT323',net=both(),family='ProTek PSD03 to PSD36, ESD and surge protection diodes',gaps=dict(cj_vs_vr='Figure 5 gives one capacitance curve and names no type.'))
for _m,*_r in (('PSD05C','5.0','6.0',[('1','9.8')],'10','175'),('PSD12C','12.0','13.3',[('1','19.0')],'1','50'),('PSD24C','24.0','26.7',[('1','43.0')],'1','40')):
    _psd(_m,*_r,rated=False)
_ph = _pt('psd_hp','05313.R6 7/14','one-line {v} V, 1000 W surge protection diode in SOD-323, {c} pF','1000',package='PT323',net=one(),family='ProTek PSD05HP to PSD12HP, surge protection diodes')
for _m,*_r in (('PSD05HP','5.0','6.0',[('1','9.8'),('72.0','15.0')],'20','800'),('PSD10HP','10.0','11.0',[('1','16.2'),('45.0','25.0')],'2','500'),('PSD12HP','12.0','13.3',[('1','19.1'),('34.0','32.0')],'2','440')):
    _ph(_m,*_r)
_uni,_bi = one(k='I/O (cathode side)',a='GND'),both()
_ncj = lambda page,pf:(page,0,0,'typical; normalized figure times the typical capacitance of the table',pf)
for _file,_rev,_w,_pk,_series,_list in (
    ('gblc','05126.R22 6/19','350','PT323','GBLC03 to GBLC24C',(('GBLC05','5.0','6.0',[('1','9.8')],'5','3'),('GBLC12','12.0','13.3',[('1','19.0')],'1','3'),('GBLC03C','3.3','4.0',[('1','7.0')],'5','3'),('GBLC05C','5.0','6.0',[('1','9.8')],'5','3'),('GBLC12C','12.0','13.3',[('1','19.0')],'1','3'),('GBLC24C','24.0','26.7',[('1','43.0')],'1','3'))),
    ('gblc_lc','05296.R4 8/13','250','PT323','GBLC03LC to GBLC05CLC',(('GBLC03LC','3.3','4.0',[('1','7.0')],'1','0.8'),('GBLC05LC','5.0','6.0',[('1','9.8')],'5','0.7'),('GBLC03CLC','3.3','4.0',[('1','7.0')],'1','0.8'),('GBLC05CLC','5.0','6.0',[('1','9.8')],'5','0.7'))),
    ('gblc_hp','05611.R1 3/25','750','PT323','GBLC03HP to GBLC05CHP',(('GBLC05HP','5.0','6.0',[('1','10.5'),('24','19.0'),('35','23.0')],'0.5','3'),('GBLC03CHP','3.3','4.0',[('1','9.5'),('24','17.0'),('35','21.5')],'0.5','3'),('GBLC05CHP','5.0','6.0',[('1','10.5'),('24','19.0'),('35','23.0')],'0.5','3'))),
    ('gblcsc','05246.R8 8/19','200','PT79','GBLCSC03 to GBLCSC12C',(('GBLCSC05','5.0','6.0',[('10.0','16.0')],'1.0','1.5'),('GBLCSC05C','5.0','6.0',[('10.0','16.0')],'1.0','1.5'),('GBLCSC08C','8.0','8.5',[('8.0','25.0')],'1.0','1.5'),('GBLCSC12C','12.0','13.3',[('5.0','40.0')],'1.0','1.5'))),
    ('gbllc03','05340.R2 8/13','200','PT323','GBLLC03 and GBLLC03C',(('GBLLC03','3.0','4.0',[('1','7.0')],'1','0.4'),('GBLLC03C','3.0','4.0',[('1','7.0')],'1','0.4')))):
    for _m,*_r in _list:
        _b = 'C' in re.sub('^GBL+C(SC)?|LC$','',_m)
        _k = dict(cj=_ncj(4,3.)) if _file in ('gblc','gblc_hp') and float(_r[0])<=5 else {}
        _pt(_file,_rev,'one-line {v} V, '+_w+' W '+('bidirectional ' if _b else '')+'ESD and surge protector in '+('SC-79' if _pk=='PT79' else 'SOD-323')+', {c} pF',_w,package=_pk,net=_bi if _b else _uni,family=f'ProTek {_series}, ultra low capacitance surge protectors, avalanche diode with a series rectifier per direction',
            gaps=dict(cj_vs_vr={'gblc':'Figure 3 is normalized and ends at 3 V.','gblcsc':'Figure 3 names no type and reads 1 pF at 0 V, where the table gives 1.5 pF for every type.'}.get(_file,'The sheet has no capacitance figure.')))(_m,*_r,rated=len(_r[2])>1 or _file=='gblcsc',**_k)
_ps = _pt('psot','05059.R15 2/23','one-line {v} V, 500 W surge protection diode in SOT-23, {c} pF','500',rows='vf_V|2|//1.5|1|300 us square wave\nvf_at_A|2|/100/|1e-3|',package='PT23',net=dict(pins={'1':'A (anode, joined to 2)','2':'A (anode, joined to 1)','3':'K (cathode)'},elements=[['avalanche','3','1']],lines=['3'],reference='1'),family='ProTek PSOT03 to PSOT36, surge protection diodes with the cathode on pin 3')
for _m,*_r in (('PSOT05','5.0','6.0',[('1','9.8')],'20','350'),('PSOT12','12.0','13.3',[('1','19.0')],'2','150'),('PSOT24','24.0','26.7',[('1','43.0')],'1','88'),('PSOT36','36.0','40.0',[('1','51.0')],'1','80')):
    _ps(_m,*_r,rated=False)
_J = dict(tt='')
_pt('pesd05b','05531.R0 1/17','one-line {v} V, {c} pF bidirectional ESD protector in 0201','40',package='PT0603',net=_bi,family='ProTek PESD05B, bidirectional ESD protection diode',**_J)('PESD05B','5.0','5.6',[('1','7.5'),('4','9.5')],'1.0','10',
    notes=['Figure 5 starts at 5.2 V, below the minimum breakdown voltage of 5.6 V at 1 mA; the curve here begins at 10 A.'],tlp=(3,3,TLP+', typical',((10.,7.3),(20.,9.35),(30.,11.6),(40.,13.6))))
_pt('pesd05blc','05530.R0 1/17','one-line {v} V, {c} pF bidirectional ESD protector in 0201','40',package='PT0603',net=_bi,family='ProTek PESD05BLC, ultra low capacitance bidirectional ESD protection diode',**_J)('PESD05BLC','5.0','7.0',[('1','9.2'),('3','9.5'),('4','11')],'1.0','0.42',
    tlp=(3,2,TLP+', typical',((.5,7.7),(2.,8.4),(4.,9.),(5.,9.7),(8.,11.5),(12.,13.7),(16.,16.))))
_pt('pesd12lcb','05536.R0 2/17','one-line {v} V, {c} pF bidirectional ESD protector in 0402','90',package='PT1006',net=_bi,family='ProTek PESD12LCB, low capacitance bidirectional ESD protection diode',**_J)('PESD12LCB','12.0','14',[('1','22'),('4','27')],'1.0','8')
_pt('pesd12ulc','05535.R0 2/17','one-line {v} V, {c} pF ESD protection diode in 0201','70',package='PT0603',net=one(),family='ProTek PESD12ULC, low capacitance ESD protection diode',**_J)('PESD12ULC','12.0','/14.5/',[('2','20.5'),('3.5','23.0')],'1.0','15.5')
_E30 = 'esd_contact_kV|2|30//|1|IEC 61000-4-2, air and contact\nesd_air_kV|2|30//|1|IEC 61000-4-2, air and contact'
_pt('pam1lin','05478.R4 11/17','one-line asymmetric LIN bus protector, +15 V and -24 V, in SOD-323','200',ma='5',package='PT323',net=both(na='LIN (band, +15 V side)',nb='GND'),family='ProTek PAM1LIN, asymmetrical LIN bus protector, avalanche diodes',
    rows='vrwm_negative_V|2|//24.0|1|pin 2 positive; magnitude\nvbr_negative_V|2|25.5/31/36|1|5 mA, pin 2 positive; magnitude\nir_negative_uA|2|/0.001/0.045|1|24 V, pin 2 positive\n'+_E30)('PAM1LIN','15.0','17.2/19/22',[('1','20.5'),('5','30')],'/0.001/0.045','/14/17',
    clamp=[2,SURGE+', pin 1 positive, typical','typ',(1,'20.5'),(5,'30')],limit=('5','44'),negative=[2,SURGE+', pin 2 positive, typical','typ',(1,'37'),(3,'55')],notes=['The table prints the clamping maxima 25 V at 1 A and 44 V at 5 A for pin 1 positive, 40 V at 1 A and 70 V at 3 A for pin 2 positive.'],
    ambiguities=[dict(kind='document',keys=['vclamp_V','vclamp_vs_ipp'],says='p. 2 gives 30 V typical at 5 A for pin 1 positive, Figure 4 on p. 4 reads 23 V there.',used='the table.')])
_pt('pam2lin','05552.R1 11/17','one-line {v} V, 3 pF bidirectional LIN bus protector in SOD-323','200',package='PT323',net=_bi,family='ProTek PAM2LIN, ultra low capacitance LIN bus protector, avalanche diode with a series rectifier per direction',rows='rdyn_ohm|2|//5|1|1 A\n'+_E30)('PAM2LIN','24.0','26.7',[('1','43.0'),('3.5','57.0')],'/0.001/0.050','/3.0/4.0',rated=False,
    gaps=dict(ipp_A='No current rating beside the pulse power; the clamping voltages are given up to 3.5 A.',cj_vs_vr='The sheet has no capacitance figure; the table gives the same 3 pF at 12 V.'))
_2l = lines('1 2','3','bidirectional')
_cn = ((0.,1.),(2.5,.865),(5.,.755),(7.5,.675),(10.,.635),(15.,.575),(20.,.535),(24.,.51),(29.,.485))
_can = lambda pf:(4,0,tuple((v,round(c*pf,3)) for v,c in _cn),'line to GND, 1 MHz, typical; normalized figure times the typical capacitance of the table')
_cfig = lambda page:(page,2,SURGE+', typical',((1.,36.6),(2.,41.1),(3.,45.6),(4.,50.1)))
_c5 = dict(ma='5',package='PT23',net=_2l,cc='line to GND, 0 V, 250 kHz and 1 MHz')
_pt('pam1can','05460.R8 6/22','two-line {v} V CAN and CAN FD bus protector in SOT-23, 11 pF','200',family='ProTek PAM1CAN, two-line bidirectional CAN bus protector',**_c5)('PAM1CAN','24','25.4/28/30',[('3','46')],'/0.002/0.05','/11/17',clamp=[2,SURGE+', typical','typ',(3,'46')],limit=('3','70'),tlp=_cfig(3),cj=_can(11),rows='\nrdyn_ohm|5|/0.83/|1|written into the transmission line pulse figure')
_pt('pam2can','05477.R3 5/18','two-line {v} V CAN bus protector in SOT-23, 11 pF','230',family='ProTek PAM2CAN, two-line bidirectional CAN bus protector',**_c5)('PAM2CAN','24','25.4/28/30',[('4','50')],'/0.002/0.05','/11/17',clamp=[2,SURGE+', typical','typ',(4,'50')],limit=('4','60'),tlp=_cfig(3),cj=_can(11))
_pt('pam3can','05564.R2 6/18','two-line {v} V CAN bus protector in SOT-23, 5 pF','150',family='ProTek PAM3CAN, two-line low capacitance bidirectional CAN bus protector',rows='cj_5V_pF|2|/5/6|1|line to GND, 5 V, 1 MHz\nesd_contact_kV|2|15//|1|IEC 61000-4-2, air and contact\nesd_air_kV|2|15//|1|IEC 61000-4-2, air and contact',**_c5)(
    'PAM3CAN','24','25.4/28/32',[('2.1','46')],'/0.002/0.05','/5/8',clamp=[2,SURGE+', typical','typ',(2.1,'46')],limit=('2.1','70'))
_pt('pam12vcan','05666.R0 10/24','two-line {v} V bus protector in SOT-23, {c} pF','350',family='ProTek PAM12VCAN, two-line bidirectional bus protector',**(_c5|dict(cc='line to GND, 0 V, 1 MHz')))('PAM12VCAN','12','13.3',[('1','19'),('12','25')],'1','30')
_5V = dict(nano='1e-3',cc='line to GND, 5 V, 250 kHz and 1 MHz',tt='',rows='cj_at_V|2|/5/|1|\n'+_E30,gaps=dict(cj_vs_vr='The sheet has no capacitance figure.'))
_pt('pesd24v','05595.R0 10/18','two-line {v} V bus protector in SOT-23, 20 pF at 5 V','150',package='PT23',net=_2l,family='ProTek PESD24V, two-line bidirectional bus protector',**_5V)('PESD24V','24.0','25.5/27.0/30.3',[('3.5','38')],'/0.8/5','/20/25',rated=False,clamp=[2,SURGE+', typical','typ',(3.5,'38')],limit=('3.5','42'),surge=(4,0,SURGE+', typical'),rows='\nipp_A|2|//5.0|1|8/20 us')
_pt('pesd27v','05596.R0 10/18','one-line {v} V bus protector in SOD-323, 15 pF at 5 V','135',package='PT323',net=_bi,family='ProTek PESD27V, one-line bidirectional bus protector',**_5V)('PESD27V','27.0','28.0/32.0/38.0',[('3','37')],'/0.8/5','/15/20',rated=False,clamp=[2,SURGE+', typical','typ',(3,'37')],limit=('3','45'),surge=(4,0,SURGE+', typical'),rows='\nipp_A|2|//5|1|8/20 us')
_pt('plr0521','05338.R12 6/18','one-line {v} V, {c} pF bidirectional ESD protector in 0402','80',package='PT0402',net=_bi,family='ProTek PLR0521, ultra low capacitance bidirectional ESD protection diode',rows='esd_contact_kV|2|25.0//|1|IEC 61000-4-2 contact discharge\nesd_air_kV|2|30.0//|1|IEC 61000-4-2 air discharge')('PLR0521','5.0','6.0',[('1','14.0'),('4.0','20.0')],'1','0.4',
    tlp=(3,1,TLP+', typical',((.5,10.),(2.5,12.6),(5.,16.2),(10.,21.9),(15.,28.),(20.,34.),(25.,39.6))))
_pt('plr0503','05456.R1 10/16','three-line {v} V, {c} pF ESD protection array in SOT-143','25',t='-40//125',package='PT143',net=lines('2 3 4','1'),family='ProTek PLR0503, three-line ESD protection array with a common anode',rows='vf_V|2|//1.2|1|10 mA\nvf_at_A|2|/10/|1e-3|')('PLR0503','5.0','6.0',[('2.0','12.5')],'1','9')
_pt('plr0502-6','05516.R1 5/17','two-line {v} V, 0.9 pF ESD protector with supply clamp in SOT-563','50',t='-55//125',cc='I/O to GND, 0 V, 1 MHz (note 1)',package='PT563',net=rails('1 3','2','5',count=6,names={'1':'I/O 1 (joined to 6)','3':'I/O 2 (joined to 4)','4':'I/O 2 (joined to 3)','6':'I/O 1 (joined to 1)'},rail='REF'),
    family='ProTek PLR0502-6, two-line ultra low capacitance ESD protector',rows='cj_line_line_pF|2|//0.7|1|I/O to I/O, 0 V, 1 MHz\nesd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge\nesd_air_kV|2|25//|1|IEC 61000-4-2 air discharge')('PLR0502-6','5.0','6.0',[('1','11.0'),('3','17.0')],'1','//0.9')
_pt('plc03_lc','05411.R6 3/23','two-line {v} V, 1800 W lightning surge protector for T1/E1 and Ethernet lines in SO-8, {c} pF','1800',ma='50',cc='I/O to GND, 0 V, 1 MHz',package='PT8',net=lines('1 4','2 3 6 7',names={'1':'line 1 (joined to 8)','4':'line 2 (joined to 5)','5':'line 2 (joined to 4)','8':'line 1 (joined to 1)'}),family='ProTek PLC03-3.3LC and PLC03-6LC, two-line high power surge protection arrays',
    rows='cj_line_line_pF|2|/4.5/|1|I/O to I/O, 0 V, 1 MHz')('PLC03-6LC','6.0','6.8',[('50','15.0'),('90.0','20.0')],'2.5','8.5',notes=['The breakdown voltage is the printed "minimum snapback voltage" at 50 mA.'])
_sm6 = _pt('smda_6','05148.R9 5/18','six-line {v} V, 300 W surge protection array in SO-8, {c} pF at most','300',package='PT8',net=lines('1 2 3 4 5 8','6 7'),family='ProTek SMDA03-6 to SMDA24-6, six-line surge protection arrays with a common anode')
for _m,*_r in (('SMDA05-6','5.0','6.0',[('1','9.8'),('5','11.0')],'20','//308'),('SMDA12-6','12.0','13.3',[('1','19.0'),('5','24.0')],'1','//185'),('SMDA24-6','24.0','26.7',[('1','43.0'),('5','55.0')],'1','//80')):
    _sm6(_m,*_r,rated=False,gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV=_pesd,cj_vs_vr='The sheet has no capacitance figure.',ipp_A='No current rating beside the pulse power; the features name the 12 A level of IEC 61000-4-5.'))
_pms = _pt('sms','05132.R9 11/18','four-line {v} V, 350 W surge protection array in SOT-23-6, {c} pF','350',package='PT236',net=lines('1 3 4 6','2 5'),family='ProTek SMS05 to SMS24, four-line surge protection arrays with a common anode',gaps=dict(cj_vs_vr='Figure 5 is of the SMS05 only.'))
for _m,*_r in (('SMS05','5.0','6.0',[('1','9.8')],'20','150'),('SMS12','12.0','13.3',[('1','19.0')],'1','80'),('SMS24','24.0','26.7',[('1','40.0')],'1','40')):
    _pms(_m,*_r,rated=False,**(dict(cj=(4,0,0,'typical, Figure 5 of the SMS05')) if _m=='SMS05' else {}))

# Micro Commercial Components. Order names; -TP is the reel
_mland = 'p. 1 "Suggested Solder Pad Layout": '
pp.P.update(
 MC323=package('SOD-323 (MCC)',[1.7,1.25,1.15],TWO(2.44,.56,.69),_mland+'pads 0.56 x 0.69 mm, 1.88 mm apart; body middles, height maximum',BAND),
 MC523=package('SOD-523 (MCC)',[1.2,.8,.65],TWO(1.7,.6,.8),_mland+'pads 0.6 x 0.8 mm, 1.1 mm apart; body middles, height maximum',BAND),
 MC923=package('SOD-923 (MCC)',[.8,.6,.43],TWO(.9,.3,.4),_mland+'pads 0.30 x 0.40 mm, centres 0.90 mm apart; body middles, height maximum',BAND),
 MC1006=package('DFN1006-2 (MCC)',[1.0,.6,.55],TWO(.8,.5,.6),'"Suggested Solder Pad Layout": pads 0.5 x 0.6 mm, 0.3 mm apart, centres 0.8 mm, 1.3 mm over both; body middles, height maximum'),
 MC0201=package('0201-A (MCC)',[.6,.3,.33],TWO(.4,.25,.3),_mland+'pads 0.25 x 0.3 mm, 0.15 mm apart, 0.65 mm over both; body middles, height maximum'),
 MC23=package('SOT-23 (MCC)',[2.92,1.3,1.15],pp.SOT23(2.0,1.9,.9,.8),'"Suggested Solder Pad Layout": pads 0.80 x 0.90 mm, 0.95 mm to the centre line, rows 2.00 mm apart; body middles, height maximum'),
 MC236=package('SOT23-6L (MCC)',[2.9,1.55,1.3],pp.SIX(2.4,.95,1.,.7),_mland+'pads 0.70 x 1.00 mm, pitch 0.95, rows 2.40 mm apart; body middles, height maximum'),
 MC363=package('SOT-363 (MCC)',[2.0,1.25,1.1],pp.SIX(1.94,.65,.8,.4),_mland+'pads 0.40 x 0.80 mm, pitch 0.65, rows 1.94 mm apart; body middles, height maximum'),
 MC1308=package('DFN1308-5 (MCC)',[1.3,.8,.4],[[1,-.35,-.45,.45,.28],[2,-.35,0,.45,.28],[3,-.35,.45,.45,.28],[4,.35,.25,.45,.28],[5,.35,-.25,.45,.28]],_mland+'pads 0.28 x 0.45 mm, three at pitch 0.45 (1.18 mm over all) facing two at 0.5, 1.15 mm over both rows; body middles, height maximum'),
 MC2510=package('DFN2510-10 (MCC)',[2.5,1.0,.65],[*[[n,-.4,(n-3)*.5,.6,.2] for n in (1,2,4,5)],[3,-.35,0,.7,.4],*[[n,.4,(8-n)*.5,.6,.2] for n in (6,7,9,10)],[8,.35,0,.7,.4]],'p. 5 "Suggested Pad Layout": pads 0.20 x 0.60 mm, pitch 0.50, 1.40 mm over both rows; pins 3 and 8 share one land of 1.40 mm, as wide as the 0.40 mm of the lead middle (no width printed), here a half each; body middles, height maximum'),
)
_MC = '''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|{ir}|{nano}|{v} V
cj_pF|2|{c}|1|{cc}
'''
_mk = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet has no capacitance figure.')
def _mcc(mpn,file,revision,package,net,what,v,b,ir,c,points,tj,rows='',at=1,nano='1',cc='0 V, 1 MHz',gaps=(),ipp=None,ppk=None,esd=None,**k):
    """The table of an MCC sheet; ratings (ipp, ppk, esd contact and air) on page `at`."""
    esd = esd or ('30','30')
    more = f'esd_contact_kV|{at}|{esd[0]}//|1|IEC 61000-4-2 contact discharge\n' if esd[0] else ''
    more += f'esd_air_kV|{at}|{esd[1]}//|1|IEC 61000-4-2 air discharge\n' if esd[1] else ''
    more += f'ipp_A|{at}|//{ipp}|1|8/20 us\n' if ipp else ''
    more += f'ppk_W|{at}|//{ppk}|1|8/20 us\n' if ppk else ''
    more += f'tj_max_C|{at}|-55//{tj}|1|printed as operating junction temperature\n' if tj else ''
    g = _mk|({} if ipp else dict(ipp_A='The ratings have no pulse current; the clamping voltages are given up to '+str(points[-1][0])+' A.'))|({} if ppk else dict(ppk_W='Not given.'))|dict(gaps)
    g = {q:t for q,t in g.items() if q+'|' not in rows and not (q=='cj_vs_vr' and 'cj' in k)}
    k = dict(clamp=[2,SURGE+', maxima','max',*((float(i),u) for i,u in points)])|k
    own('MCC (Micro Commercial Components)',file+'_',file.split('_')[0].upper()+', '+revision,dir='mcc',package=package,net=net,rows=(_MC+more+rows).strip(),gaps=g)(
        mpn,what=what,col=dict(v=v,b=b,ir=ir if '/' in ir else '//'+ir,nano=nano,c=c,cc=cc),**k)
_f3 = 'typical'
_sf = lambda i:dict(surge=(3,i,SURGE+', typical'))
_1b,_1u = 'one-line {} V, {} pF bidirectional ESD protector in {}','one-line {} V, {} pF ESD protection diode in {}'
_mcc('ESD12VD3B-TP','esd12vd3b_sod-323','Rev.3-3-12012020','MC323',_bi,_1b.format(12,80,'SOD-323'),'12','13.5//','1','/80/100',[('1','15.5')],'150',ppk='350',esd=('8','15'))
_mcc('ESD12VL-TP','esd12vl_dfn1006-2','Rev.3-3-11042020','MC1006',one(),_1u.format(12,60,'DFN1006'),'12','13.3//','0.1','/60/',[('1','15'),('12','25')],'125',ipp='12',ppk='300',rows='vf_V|2|/1/1.2|1|10 mA\nvf_at_A|2|/10/|1e-3|',cj=(3,2,0,_f3),**_sf(3))
_mcc('ESD24VD5-TP','esd24vd5_sod-523','Rev.3-4-12012020','MC523',one(),_1u.format(24,36,'SOD-523'),'24','26.7//33','1','/36/',[('7.5','44')],'150',ipp='7.5',ppk='330',esd=('25','25'),rows='vf_V|2|//0.9|1|10 mA\nvf_at_A|2|/10/|1e-3|',cj=(3,2,0,_f3),**_sf(3))
_mcc('ESD24VLB-TP','esd24vlb_dfn1006-2','Rev.3-3-12012020','MC1006',_bi,_1b.format(24,20,'DFN1006'),'24','27//','0.1','//20',[('1','40')],'125',ipp='5',ppk='300',esd=('25','30'),cj=(3,2,0,_f3),**_sf(3))
_c7 = [2,SURGE+', maxima','max',(1,'34'),(5,'40'),(7,'44')]
_mcc('ESD24VT2BHE3-TP','esd24vt2bhe3_sot-23','Rev.4-1-03202023','MC23',_2l,'two-line 24 V, 20 pF CAN bus protector in SOT-23','24','26.2//32','/1.5/100','/20/30',[('7','44')],'150',nano='1e-3',cc='line to GND, 0 V, 1 MHz',ipp='7',ppk='308',esd=('30',None),clamp=_c7,cj=(3,1,((0.,19.4),(1.,17.2),(3.77,14.01),(10.24,11.53),(24.,9.595)),'line to GND, 1 MHz, typical'),**_sf(2))
_mcc('ESD36VT2BHE3-TP','esd36vt2bhe3_sot-23','Rev.4-1-07212023','MC23',_2l,'two-line 36 V, 13 pF bus protector in SOT-23','36','38/42/48','0.5','/13/30',[('1','55'),('5','90')],'150',cc='line to GND, 0 V, 1 MHz',ipp='5',ppk='450',cj=(3,0,((0.,12.18),(3.031,9.986),(6.011,8.778),(10.77,7.719),(18.15,6.791),(27.94,6.08)),'line to GND, typical'),**_sf(2))
_mcc('ESD3V3D5B-TP','esd3v3d5b_sod-523','Rev.3-5-07302021','MC523',_bi,_1b.format('3.3',16,'SOD-523'),'3.3','4.2//6.5','0.5','/16/',[('1','8'),('8','12')],'125',ipp='8',ppk='96',cj=(3,2,0,_f3),**_sf(3))
_mcc('ESD5V0D3B-TP','esd5v0d3b_sod-323','Rev.3-5-12012020','MC323',_bi,_1b.format(5,27,'SOD-323'),'5','5.8//8.8','1','/27/50',[('8','15')],'150',ipp='8',ppk='120',esd=('25','25'),gaps=dict(cj_vs_vr='Figure 3 starts at 16 pF where the table gives 27 pF; it is the curve of the ESD3V3D5B sheet and is left out.'))
_mcc('ESD5V0D5B-TP','esd5v0d5b_sod-523','Rev.3-6-07302021','MC523',_bi,_1b.format(5,27,'SOD-523'),'5','5.8//8.8','1','/27/',[('5','9.5'),('12','13')],'150',ipp='12',ppk='150')
_mcc('ESD5V0D9-TP','esd5v0d9_sod-923','Rev.3-4-12312020','MC923',one(),_1u.format(5,30,'SOD-923'),'5','6/6.8/7.2','/0.005/1','/30/40',[('1','9'),('5','11')],'150',ppk='100',esd=('8','15'),rows='cj_2V5_pF|2|/22/30|1|2.5 V, 1 MHz\nvf_V|2|/0.8/|1|10 mA\nvf_at_A|2|/10/|1e-3|')
_mcc('ESDLC5V0D9-TP','esdlc5v0d9_sod-923','Rev.3-4-12312020','MC923',one(),_1u.format(5,'0.5','SOD-923'),'5','5.4/7/8.5','1','/0.5/',[('1','9.8')],'150',ppk='100',esd=('8','15'),rows='vf_V|2|/0.8/1.25|1|10 mA\nvf_at_A|2|/10/|1e-3|')
_mcc('ESDLC5V0D9B-TP','esdlc5v0d9b_sod-923','Rev.3-6-02052025','MC923',_bi,_1b.format(5,'2.1','SOD-923'),'5','5.6/6.7/7.8','1','/2.1/',[('1','10'),('1.5','12')],'150',esd=('8','15'),cj=(3,2,0,_f3),tlp=(3,3,TLP+', typical',((4.018,9.311),(7.351,10.92),(10.91,12.58),(15.14,14.6))))
_mcc('ESDHSB5V0LB-TP','esdhsb5v0lb_dfn1006-2','Rev.4-1-05212023','MC1006',_bi,_1b.format(5,180,'DFN1006'),'5','5.3/6.0/','1','/180/230',[('1','7'),('40','9'),('75','11.5')],None,ipp='75',ppk='860',rows='rdyn_ohm|2|/0.01/|1|TLP, 100 ns\ntj_max_C|1|-40//125|1|printed as operating junction temperature',cj=(3,2,((0.,178.4),(.8257,168.6),(2.5,143.8),(4.653,125.5)),_f3))
_mcc('ESDN5V0D3B-TP','esdn5v0d3b_sod-323','Rev.3-5-04092024','MC323',_bi,_1b.format(5,'290','SOD-323'),'5','6//','0.5','//300',[('20','8.5'),('120','13.5')],'125',ipp='120',ppk='1620',cj=(3,2,0,_f3),**_sf(3))
_mcc('ESDSB3V3LB-TP','esdsb3v3lb_dfn1006-2','Rev.3-2-12012020','MC1006',_bi,_1b.format('3.3',95,'DFN1006'),'3.3','3.8//','1','/95/110',[('1','6'),('20','7.5'),('60','10')],'125',ipp='60',ppk='600',rows='rdyn_ohm|2|/0.02/|1|TLP, 100 ns, 4 to 16 A',cj=(3,2,((0.,94.),(.5664,86.63),(1.084,80.37),(1.601,75.78),(2.449,71.43),(3.733,67.61),(4.798,66.2)),_f3))
_mcc('ESDSBULC5V0LB-TP','esdsbulc5v0lb_dfn1006-2','Rev.3-2-12012020','MC1006',_bi,_1b.format(5,'0.8','DFN1006'),'5','6/8/','50','/0.8/1',[('1','10'),('7','12')],'125',nano='1e-3',ipp='7',ppk='84',rows='rdyn_ohm|2|/0.4/|1|TLP, 100 ns, 4 to 16 A',cj=(3,2,0,_f3),**_sf(3))
_mcc('ESDSLC24VLB-TP','esdslc24vlb_dfn1006-2','Rev.3-3-12012020','MC1006',_bi,_1b.format(24,'0.3','DFN1006'),'24','26.5//','0.5','/0.3/',[('1','40'),('1.5','53')],'125',ipp='1.5',ppk='80',esd=('8','15'),cj=(3,2,((0.,.3),(4.951,.2876),(11.87,.2767),(15.07,.2791),(18.,.2841),(23.27,.2937)),_f3),**_sf(3))
_mcc('ESDSLC24VAE2-TP','esdslc24vae2_0201-a','Rev.3-1-07012021','MC0201',_bi,_1b.format(24,'0.3','0201'),'24','26.5//','0.5','/0.3/',[('1','40'),('1.5','53')],'125',ipp='1.5',ppk='80',esd=('8','15'),cj=(3,2,((0.,.3),(4.95,.2876),(11.87,.2767),(15.07,.2791),(18.13,.2843),(23.33,.2938)),_f3),**_sf(3))
_mcc('ESDSLC24VD3B-TP','esdslc24vd3b_sod-323','Rev.3-3-12012020','MC323',_bi,_1b.format(24,'0.8','SOD-323'),'24','27//','0.2','/0.8/1.5',[('6','55')],'125',ppk='360',clamp=[2,SURGE+', typical','typ',(1,'36'),(6,'55')],gaps=dict(cj_vs_vr='Figure 3 starts at 1.05 pF where the table gives 0.8 pF typical; it is flat within 7 % to 24 V.'),**_sf(3))
_mcc('ESDSLC5V0LB-TP','esdslc5v0lb_dfn1006-2','Rev.3-5-12012020','MC1006',_bi,_1b.format(5,'0.26','DFN1006'),'5','6/8/9','0.5','/0.26/0.35',[('1','12'),('4','20')],'125',ipp='4',ppk='100',esd=('22','25'),cj=(3,2,0,_f3),**_sf(3))
_mcc('ESDULC5V0AE2-TP','esdulc5v0ae2_0201-a','Rev.3-3-12012020','MC0201',_bi,_1b.format(5,'2.5','0201'),'5','6//','0.1','/2.5/3',[('1','11')],'125',esd=('8','15'),cj=(3,2,0,_f3))
_mcc('ESDULC5V0LB-TP','esdulc5v0lb_dfn1006-2','Rev.4-1-04152024','MC1006',_bi,_1b.format(5,'2.5','DFN1006'),'5','6//','0.2','/2.5/3',[('1','10'),('2','12.5')],'125',cj=(3,2,0,_f3),esd=(None,None),gaps={q:'The digits of the ESD, current and power ratings on p. 1 are missing glyphs in the sheet.' for q in ('esd_contact_kV','ipp_A','ppk_W')},**_sf(3))
_mcc('ESD3V3LB-TP','esd3v3lb_dfn1006-2','Rev-5.1-06252026','MC1006',_bi,_1b.format('3.3',50,'DFN1006'),'3.3','4//6.5','0.5','/50/70',[('1','6'),('35','12')],'125',at=2,ipp='35',ppk='420',rows='rdyn_ohm|2|/0.09/|1|TLP, 100 ns, 4 to 16 A',cj=(3,2,0,_f3),tlp=(3,4,TLP+', typical',((2.152,4.844),(5.574,5.176),(9.893,5.566),(14.31,5.973),(19.06,6.386))))
_mcc('ESDSLC5V0T2HE3-TP','esdslc5v0t2he3_sot-23','Rev-5.1-09012025','MC23',lines('1 2','3'),'two-line 5 V, 0.9 pF ESD protection array in SOT-23','5','5.8//9.5','0.1','/0.9/1.3',[('1','15'),('4','25')],'150',at=2,cc='line to GND, 0 V, 1 MHz',ipp='4',ppk='100',esd=('16','16'),rows='rdyn_ohm|2|/1.4/|1|TLP, 100 ns\nvf_V|2|//1.2|1|10 mA\nvf_at_A|2|/10/|1e-3|',cj=(3,2,0,_f3),**_sf(3))
_inner = 'Inside, each line has two steering diodes, one to the ground pin and one to a rail without a pin, and one clamp stands between the two.'
_mcc('ESDULC0524P5-TP','esdulc0524p5_dfn2510-10','Rev-5.1-12312025','MC2510',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'four-line 5 V, 0.45 pF ESD protection array in DFN2510-10','5','7//9.5','0.1','/0.45/0.6',[('1','9.5'),('4.5','12')],'125',at=2,cc='I/O to GND, 0 V, 1 MHz',ipp='4.5',ppk='54',esd=('20','20'),rows='rdyn_ohm|2|/0.33/|1|TLP, 100 ns\nvf_V|2|/0.9/1.2|1|10 mA\nvf_at_A|2|/10/|1e-3|\ncj_line_line_pF|2|/0.25/0.4|1|I/O to I/O, 0 V, 1 MHz',cj=(3,2,0,'I/O to GND, typical'),notes=[_inner],**_sf(3))
_mcc('ESD5V0PW-TP','esd5v0pw_dfn1308-5','Rev.3-3-10292020','MC1308',lines('1 3 4 5','2'),'four-line 5 V, 0.35 pF ESD protection array in DFN1308-5','5','6.5/7.5/9.0','/10/100','/0.35/0.45',[('1','10'),('3','12')],'125',nano='1e-3',cc='I/O to GND, 0 V, 1 MHz',ipp='3',ppk='36',esd=('15','20'),rows='cj_line_line_pF|2|/0.2/0.25|1|I/O to I/O, 0 V, 1 MHz',notes=[_inner])
_mcc('SRV05-4C-TP','srv05-4c_sot23-6l','Rev.4-1-06202023','MC236',rails('1 3 4 6','2','5'),'four-line 5 V, 0.6 pF ESD and surge protector with supply clamp in SOT23-6','5','6/7.5/8.5','0.5','/0.6/0.7',[('4.5','15')],'125',cc='I/O to GND, pin 5 at 5 V, I/O at 0 V, 1 MHz',ipp='4.5',ppk='60',esd=('15','20'),
    clamp=[2,SURGE+', I/O to GND, maxima','max',(4.5,'15')],rows='rdyn_ohm|2|/1.5/|1|TLP, 100 ns\nvf_V|2|/0.8/1|1|15 mA, GND to pin 5 or I/O\nvf_at_A|2|/15/|1e-3|\ncj_line_line_pF|2|/0.3/0.4|1|I/O to I/O, pin 5 at 5 V, 1 MHz',supplyfig=(3,3,SURGE+', pin 5 to GND, typical'),cj=(3,2,0,'typical'))
_mcc('SRV05-4-TP','srv05-4_sot-363','Rev.3-3-12012020','MC363',rails('1 3 4 6','2','5'),'four-line 5 V, 2 pF ESD and surge protector with supply clamp in SOT-363','5','6//','2','/2/',[('1','15')],'150',cc='I/O to GND, 0 V, 1 MHz',ipp='6',esd=('8','15'),rows='cj_line_line_pF|2|/1/|1|I/O to I/O, 0 V, 1 MHz')
_mcc('SM712-TP','sm712_sot-23','Rev.3-6-12012020','MC23',_2l,'two-line RS-485 surge protector, +12 V and -7 V','12','13.3//','1','/45/',[('5','21'),('13','25')],'150',cc='line to GND, 0 V, 1 MHz',ipp='13',ppk='400',negative=[2,'8/20 us pulse, line below GND, maxima','max',(5,'10.5'),(13,'16')],
    rows='vrwm_negative_V|2|//7|1|line below GND; magnitude\nvbr_negative_V|2|7.5//|1|1 mA, line below GND; magnitude\nir_negative_uA|2|//20|1|7 V, line below GND')

# Sheets of several makers, taken from LCSC
_D2510 = lambda w,l,row,mw,ml:[*[[n,-row/2,(n-3)*.5,l,w] for n in (1,2,4,5)],[3,-ml/4,0,ml/2,mw],*[[n,row/2,(8-n)*.5,l,w] for n in (6,7,9,10)],[8,ml/4,0,ml/2,mw]]
_OUT = 'body middles, height maximum'
pp.P.update(
 RO236=package('SOT-23-6L (R+O)',[2.9,1.6,1.3],pp.SIX(2.3,.95,.9,.6),'p. 3 "Suggested Pad Layout": pads 0.60 x 0.90 mm, pitch 0.95, rows 2.30 mm apart; '+_OUT),
 RO2510=package('DFN2510-10L (R+O)',[2.5,1.0,.55],_D2510(.2,.675,.875,.4,1.55),'p. 3 package outline with pad layout: pads 0.20 x 0.675 mm, pitch 0.50, 1.55 mm over both rows; pins 3 and 8 share one land of 0.40 x 1.55 mm, here a half each; '+_OUT),
 TP2510=package('DFN2510-10 (TECH PUBLIC)',[2.5,1.0,.65],_D2510(.2,.675,.875,.4,1.55),'p. 5 "Land Pattern": pads 0.20 x 0.675 mm, pitch 0.50, rows 0.875 mm apart; pins 3 and 8 share one land of 0.40 x 1.55 mm, here a half each; '+_OUT),
 DOWO23=package('SOT-23 (DOWO)',[2.9,1.3,1.12],pp.SOT23(2.2,1.9,1.4,1.0),'p. 4 "Suggested Land Pattern": pads 1.00 x 1.40 mm, 0.95 mm to the centre line, rows 2.20 mm apart; '+_OUT),
 ST235=package('SOT23-5L (ST)',[2.925,1.625,1.45],[[1,-1.15,-.95,1.2,.6],[2,-1.15,0,1.2,.6],[3,-1.15,.95,1.2,.6],[4,1.15,.95,1.2,.6],[5,1.15,-.95,1.2,.6]],'Figure 10 footprint: pads 0.60 x 1.20 mm, pitch 0.95, rows 2.30 mm apart, 3.50 mm over both; '+_OUT),
 ST236=package('SOT23-6L (ST)',[2.925,1.625,1.45],pp.SIX(2.3,.95,1.2,.6),'Figure 11 footprint: pads 0.60 x 1.20 mm, pitch 0.95, rows 2.30 mm apart, 3.50 mm over both; '+_OUT),
 ES523=package('SOD-523 (ElecSuper)',[1.2,.8,.73],TWO(1.4,.5,.6),'p. 7 "Recommended Soldering Footprint": pads 0.5 x 0.6 mm, centres 1.4 mm apart; '+_OUT),
 LRC882=package('SOD-882 (LRC)',[1.0,.6,.5],TWO(.7,.4,.7),'p. 3 land pattern: pads 0.4 x 0.7 mm, 0.3 mm apart, 1.1 mm over both; '+_OUT),
 BORN523S=package('SOD-523 (Born)',[1.2,.8,.7],TWO(1.4,.6,.5),'p. 4 outline drawing with pads 0.60 x 0.50 mm, centres 1.40 mm apart; '+_OUT,BAND),
 BORN1006=package('DFN1006 (Born)',[1.0,.6,.55],TWO(.8,.5,.6),'p. 4 outline drawing with pads 0.5 x 0.6 mm, 0.3 mm apart; '+_OUT),
 MSK236=package('SOT-23-6 (MSKSEMI)',[2.92,1.6,1.25],pp.SIX(2.4,.95,1.,.7),'p. 5 "Suggested Pad Layout": pads 0.70 x 1.00 mm, pitch 0.95, rows 2.40 mm apart; '+_OUT),
 TC523=package('SOD-523 (Tak Cheong)',[1.2,.8,.7],None,'p. 2 package outline; no land pattern is printed',BAND),
 UMW236=package('SOT23-6 (UMW)',[2.92,1.6,1.25],None,'p. 5 package outline; no land pattern is printed'),
 DI2510=package('U-DFN2510-10 (Diodes)',[2.5,1.0,.605],[*[[n,-.3875,(n-3)*.5,.625,.25] for n in (1,2,4,5)],[3,-.4125,0,.575,.45],*[[n,.3875,(8-n)*.5,.625,.25] for n in (6,7,9,10)],[8,.4125,0,.575,.45]],'p. 5 "Suggested Pad Layout": pads 0.250 x 0.625 mm, the middle ones 0.450 x 0.575 mm, pitch 0.500, 1.400 mm over both rows; body typical, height maximum'),
 DI363=package('SOT363 (Diodes)',[2.15,1.3,1.1],pp.SIX(1.9,.65,.6,.42),'p. 4 "Suggested Pad Layout": pads 0.42 x 0.6 mm, pitch 0.65, rows 1.9 mm apart; body typical, height maximum of the body plus stand-off'),
 LF236=package('SOT23-6L (Littelfuse SP3019)',[2.9,1.6,1.45],pp.SIX(2.45,.95,.85,.6),'p. 5 "Recommended soldering pad layout": pads 0.60 x 0.85 mm, pitch 0.95, 3.3 mm over both rows; body nominal, height maximum'),
 STQFN10=package('uQFN-10L (ST, 1.0 x 2.5 mm)',[2.5,1.0,.5],[*[[n,-.41,(n-3)*.5,.58,.4 if n==3 else .2] for n in range(1,6)],*[[n,.41,(8-n)*.5,.58,.4 if n==8 else .2] for n in range(6,11)]],'Figure 16 footprint: pads 0.20 x 0.58 mm, the middle ones 0.40 mm wide, pitch 0.50, 1.40 mm over both rows; body typical, height maximum'),
 ST323D=package('SOD323 (ST)',[1.66,1.28,1.17],TWO(2.14,.86,.54),'Figure 24 footprint: pads 0.86 x 0.54 mm, 1.28 mm apart, 3.00 mm over both',BAND),
)
def _shop(maker,code,revision,mpn,package,net,what,v,b,ir,c,points,tj='',rows='',page=2,at=1,kind='max',cc='0 V, 1 MHz',nano='1',gaps=(),ipp=None,ppk=None,esd=(None,None),esdcond='IEC 61000-4-2',**k):
    """A one-table sheet kept by its LCSC code; table on `page`, ratings on page `at`."""
    more = _MC.replace('|2|',f'|{page}|')
    for q,u,s in (('esd_contact_kV',esd[0],'contact discharge'),('esd_air_kV',esd[1],'air discharge')):
        more += f'{q}|{at}|{u}//|1|{esdcond} {s}\n' if u else ''
    more += (f'ipp_A|{at}|//{ipp}|1|8/20 us\n' if ipp else '')+(f'ppk_W|{at}|//{ppk}|1|8/20 us\n' if ppk else '')+(f'tj_max_C|{at}|{tj}\n' if tj else '')
    g = _mk|({} if ipp else dict(ipp_A='The ratings have no pulse current.'))|({} if ppk else dict(ppk_W='Not given.'))|dict(gaps)
    g = {q:t for q,t in g.items() if q+'|' not in rows and not (q=='cj_vs_vr' and 'cj' in k)}
    k = dict(clamp=[page,SURGE+(', maxima' if kind=='max' else ', typical'),kind,*((float(i),u) for i,u in points)])|k
    own(maker,code,revision,lcsc=True,package=package,net=net,rows=(more+rows).strip(),gaps=g)(
        mpn,what=what,col=dict(v=v,b=b,ir=ir if '/' in ir else '//'+ir,nano=nano,c=c,cc=cc),**k)
_T125,_T150 = '-55//125|1|printed as junction temperature','-55//150|1|printed as junction temperature'
_io = 'I/O to GND, 0 V, 1 MHz'
_srv = rails('1 3 4 6','2','5')
_vf8 = '\nvf_V|2|/0.8/1.0|1|10 mA\nvf_at_A|2|/10/|1e-3|'
_shop('R+O (Hongjiacheng)','C7420376','SRV05-4, Rev:2.2','SRV05-4(R+O)','RO236',_srv,'four-line 5 V, 1 pF ESD protector with supply clamp in SOT-23-6','5.0','6.0//','5.0','/1.0/',[('4.0','15')],_T125,cc=_io,ipp='4.0',ppk='80',esd=('30','30'),rows='cj_line_line_pF|2|/0.5/|1|I/O to I/O, 0 V, 1 MHz'+_vf8,tlp=(2,3,SURGE+', typical',((.96,6.967),(1.51,8.),(2.14,9.13),(2.8,10.37),(3.41,11.69),(4.,13.05))),notes=['Figure 4 starts at 6 V and 0.46 A, the least breakdown voltage of 1 mA; the curve here begins at 1 A.'],both=((4.,'13.5','15'),))
_shop('R+O (Hongjiacheng)','C7420374','H5VU25U, Rev:2.1','H5VU25U','RO2510',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'four-line 5 V, 0.6 pF ESD protection array in DFN2510-10','5','6//','1.0','/0.6/0.8',[('1','12'),('4','14')],_T125,cc=_io,ipp='4',ppk='56',esd=('10','15'),rows='cj_line_line_pF|2|/0.4/0.5|1|I/O to I/O, 0 V, 1 MHz',notes=[_inner],both=((1.,'8.5','12'),(4.,'12','14')))
_shop('DOWO (Dongwo Electronics)','C284104','NUP2105L','NUP2105L(DOWO)','DOWO23',_2l,'two-line 24 V, 30 pF CAN bus protector in SOT-23','24','26/28.5/30.5','0.5','/30/50',[('1','40'),('9','58')],'-55//125|1|printed as operating temperature, symbol TJ',at=2,cc='line to GND, 0 V, 1 MHz',ipp='9',ppk='420',esd=('30','30'),cj=(3,0,0,'line to GND, typical'),surge=(3,1,SURGE+', typical'),both=((1.,'35','40'),(9.,'45','58')))
for _m,_v,_b,_ir,_vc,_i,_w,_c,_vf in (('5V3','3','5.3//5.9','2','21','22','300','320',('1.25','200')),('6V1','5.25','6.1//7.2','2','19','18','300','190',('1.25','200')),('14V2','12','14.2//15.8','5','35','14','400','100',('1.25','200')),
        ('19','15','19//21','0.1','39','13','400','80',('1.2','10')),('25','24','25//30','1','51','9','400','60',('1.2','10'))):
    for _s,_pk,_n in (('SC5','ST235',lines('1 3 4 5','2')),('SC6','ST236',lines('1 3 4 6','2 5'))):
        if _s=='SC5' and _m in ('19','25'):
            continue
        _shop('ST','C2935146','DocID7056 Rev 10, August 2015',f'ESDA{_m}{_s}',_pk,_n,f'four-line {_v} V, {_c} pF ESD protection array in SOT23-{_s[-1]}',_v,_b,_ir,f'/{_c}/',[(_i,_vc)],'-55//150|1|operating junction temperature',page=3,at=2,cc='0 V bias',ipp=_i,ppk=_w,esd=('30','30'),
            rows=f'vf_V|3|//{_vf[0]}|1|{_vf[1]} mA\nvf_at_A|3|/{_vf[1]}/|1e-3|',cj=(3,3,{'5V3':((1.,202.),(2.,172.9),(3.,154.9),(4.499,139.)),'6V1':((1.,142.),(1.5,130.5),(2.,122.3),(3.,110.7),(5.25,94.84)),'14V2':((1.,69.),(1.913,60.35),(2.579,56.38),(4.684,48.42),(6.307,44.43),(8.485,40.46),(12.,35.84)),
                '19':((1.,52.3),(2.,43.4),(5.,33.3),(10.,27.1),(15.,24.)),'25':((1.,38.98),(1.563,35.64),(2.294,32.83),(3.367,30.03),(4.94,27.22),(7.242,24.39),(10.6,21.55),(15.46,18.74),(24.,15.53))}[_m],'1 MHz, 30 mV rms, typical, Figure 6',1.,
                'read by eye from the rendered page on logarithmic axes, about 3 %' if _m=='19' else 'line vertices read from the PDF vectors, logarithmic axes; about 1 %'),family='ST ESDAxxSC5 and ESDAxxSC6, four-line ESD protection arrays')
_shop('ElecSuper','C5199159','LESD5D5.0CT1G-ES, Rev-1.3','LESD5D5.0CT1G-ES','ES523',_bi,_1b.format(5,15,'SOD-523'),'5.0','5.8//','1.0','/15/20',[('1','8.0'),('8','10.0')],'//150|1|junction temperature',page=3,at=2,ipp='8',ppk='80',esd=('25','25'),both=((1.,'7.0','8.0'),(8.,'8.5','10.0')))
_shop('LRC (Leshan Radio)','C172409','LESD8D3.3CAT5G, Rev.O','LESD8D3.3CAT5G','LRC882',_bi,_1b.format('3.3',16,'SOD-882'),'3.3','5.0//6.5','0.1','//16',[('1','7'),('6','10')],'-55//150|1|junction and storage temperature',ipp=None,esd=('20','25'),rows='pd_W|1|//200|1e-3|FR-5 board, note 1\nipp_A|2|//6|1|8/20 us\nppk_W|2|//60|1|8/20 us')
_shop('Born Semiconductor','C920301','PESD5Z5.0-N, 2022-Jan-1-A','PESD5Z5.0-N','BORN523S',one(),_1u.format(5,100,'SOD-523'),'5.0','6.2/7.0/9.5','0.5','/100/130',[('17','15')],_T150,at=2,ipp='17',ppk='255',esd=('30','30'),surge=(3,3,SURGE+', typical'),both=((17.,'11','15'),))
_shop('Born Semiconductor','C316043','RCLAMP0521P-N, 2022-Jan-1-A','RCLAMP0521P-N','BORN1006',_bi,_1b.format(5,'0.3','DFN1006'),'5.0','6.0/7.8/9.5','/0.1/0.2','/0.3/0.5',[('4','16')],_T150,at=2,kind='typ',ipp='4',ppk='80',esd=('15','20'),surge=(3,3,SURGE+', typical'),rows='vclamp_tlp_16A_V|2|/30/|1|16 A, 0.2/100 ns transmission line pulse')
_shop('MSKSEMI','C2836319','SRV05-4','SRV05-4(MSKSEMI)','MSK236',_srv,'four-line 5 V, 0.6 pF ESD protector with supply clamp in SOT-23-6','5','6//','1','/0.6/0.8',[('1','9'),('4.5','12')],'//150|1|junction temperature',page=3,at=3,kind='typ',cc=_io,ipp='4.5',ppk='60',esd=('12','17'),rows='cj_line_line_pF|3|/0.3/0.4|1|I/O to I/O, 0 V, 1 MHz')
_shop('TECH PUBLIC','C2835428','ULC0524P','ULC0524P','TP2510',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'four-line 5 V, 0.6 pF ESD protection array in DFN2510-10','5','6.4/7.5/9.2','/0.01/0.05','/0.6/0.8',[('1','10'),('5','13')],'-55//125|1|printed as operating temperature, symbol TJ',at=2,cc=_io,ppk='70',ipp=None,esd=('15','20'),rows='ipp_A|1|//5|1|8/20 us\ncj_line_line_pF|2|/0.3/|1|I/O to I/O, 0 V, 1 MHz')
for _m,_v,_b,_v5,_i,_vm,_w,_c in (('3V3','3.3','5.0','8.4','11.2','14.1','158','105'),('5V0','5.0','6.2','11.6','9.4','18.6','174','80'),('7V0','7.0','7.5','13.5','8.8','22.7','200','65')):
    _shop('Tak Cheong','C248788','DB-239, March 2014, Revision B','ESD5Z'+_m,'TC523',one(),_1u.format(_v,_c,'SOD-523'),_v,_b+'//','1',f'/{_c}/',[('5',_v5),(_i,_vm)],'//150|1|operating junction temperature',page=1,at=1,ipp=_i,ppk=_w,esd=('30','30'),rows='vf_V|1|//0.9|1|10 mA\nvf_at_A|1|/10/|1e-3|',family='Tak Cheong ESD5Z3V3, ESD5Z5V0 and ESD5Z7V0, ESD protection diodes')
_shop('UMW','C2687116','UMW USBLC6-2SC6, Nov.2024','USBLC6-2SC6(UMW)','UMW236',rails('1 3 4 6','2','5',names={'1':'I/O 1','6':'I/O 1','3':'I/O 2','4':'I/O 2'},rail='VBUS'),'two-line 5 V, 0.8 pF ESD protector with supply clamp in SOT-23-6','5','6//9','0.1','/0.8/1',[('1','10'),('6','15')],_T125,page=3,at=2,cc=_io,ipp='6',ppk='150',esd=('30','30'),rows='cj_line_line_pF|3|/0.35/0.4|1|I/O to I/O, 0 V, 1 MHz')
_shop('Diodes Incorporated','C1980462','DS40860 Rev. 2-2, January 2020','D3V3XA4B10LP-7','DI2510',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'four-line 3.3 V, 0.28 pF ESD protection array in DFN2510-10','3.3','5.0//9.0','1.0','/0.28/0.35',[('16','9.4')],'-55//150|1|operating and storage temperature',at=2,cc=_io,ipp='4.0',ppk='24',esd=('12','12'),
    clamp=[2,TLP+', I/O to VSS, typical','typ',(16,'9.4')],rows='rdyn_ohm|2|/0.39/|1|TLP, 10 A, 100 ns',cj=(3,1,0,'I/O to VSS, 1 MHz, typical'),tlp=(3,2,TLP+', I/O to VSS, typical',((2.,3.661),(4.552,4.747),(7.331,5.758),(10.09,6.79),(15.32,9.059))),notes=[_inner])
_shop('Diodes Incorporated','C1869321','DS35999 Rev. 3-2, June 2013','D3V3F4U6S-7','DI363',_srv,'four-line 3.3 V, 0.85 pF ESD protector with supply clamp in SOT363','3.3','6.0//','200','/0.85/1.2',[('1','10.0')],'-55//150|1|operating and storage temperature',at=2,kind='typ',nano='1e-3',cc='I/O to pin 2, 1.65 V, 1 MHz',ipp='5',esd=('8','15'),
    rows='cj_at_V|2|/1.65/|1|\nrdyn_ohm|2|/0.9/|1|1 A, 8/20 us\nvf_V|2|0.6/0.8/0.95|1|8 mA\nvf_at_A|2|/8/|1e-3|',cj=(3,3,((0.,1.04),(.4,.94),(1.,.915),(2.,.88),(3.,.86),(4.,.85),(5.,.845)),'1 MHz, typical'))
_shop('Littelfuse','C3701426','SP3019 Series, Revised: GD. 08/16/22','SP3019-04HTG','LF236',lines('1 3 4 6','2',count=6,nc='5'),'four-line 5 V, 0.3 pF ESD protection array in SOT23-6','5.0','/8.2/','/0.01/0.50','/0.3/',[('1','10.5'),('2','11.5')],'',at=2,kind='typ',cc='I/O to GND, 0 V, 3 GHz',ipp='2.5',esd=('10','15'),rows='cj_line_line_pF|2|/0.18/|1|I/O to I/O, 0 V, 3 GHz\nrdyn_ohm|2|/0.64/|1|TLP, 100 ns, I/O to GND',gaps=dict(tj_max_C='Only an operating temperature is given (-40 to 125 C).'),notes=[_inner],
    tlp=(2,0,TLP+', I/O to GND, typical',((3.759,11.87),(11.03,16.46),(18.49,21.11),(25.74,25.66),(32.98,30.1),(40.07,34.))))
_shop('ST','C1973641','DS9805, Rev 6','HSP051-4M10','STQFN10',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'four-line 3.6 V, 0.4 pF ESD protection array in uQFN-10','3.6','4.5/5.8/','/10/100','/0.4/0.55',[('1','10')],'-40//150|1|operating junction temperature',at=2,nano='1e-3',cc='I/O to GND, 0 V, 200 MHz to 2.5 GHz',esd=('8','25'),rows='cj_line_line_pF|2|/0.2/0.3|1|I/O to I/O, 0 V, 200 MHz to 9 GHz\nrdyn_ohm|2|/0.48/|1|I/O to GND, 100 ns pulse',notes=[_inner],
    tlp=(5,2,TLP+', I/O to GND, typical',((.3835,7.494),(16.5,15.35))))
_shop('ST','C2970627','DS13134, Rev 1','ESDA041-1JY','ST323D',one(),'one-line 4 V, 190 pF automotive ESD and surge protection diode in SOD323','4','6.2/6.5/6.8','0.1','/190/',[('7','9')],'-55//150|1|operating junction temperature',at=2,cc='0 V',ipp='20',esd=('30','30'),esdcond='ISO 10605 and IEC 61000-4-2, 150 pF, 330 Ohm,',rows='rdyn_ohm|2|//0.3|1|8/20 us; VCL max = VBR max + RD x IPP\nvf_V|2|/0.78/0.9|1|10 mA\nvf_at_A|2|/10/|1e-3|',
    tlp=(3,4,SURGE+', typical',((2.371,7.192),(6.065,7.888),(8.687,8.517),(13.71,9.764),(19.38,11.52))))
# Power TVS series of further makers, one name for both directions where the table has it so; the capacitance lines are read by eye from pictures
_N = r'\s+(?P<{}>[\d.]+)'
_cols = lambda *k:''.join(_N.format(q) for q in k)
_BAND_IN = 'body maxima of the outline'
pp.P.update(
 DI_SMA=package('SMA (DO-214AC, Diodes)',[4.3,2.6,2.4],TWO(4.0,2.5,1.7),f'p. 5 "Suggested Pad Layout": pads 2.50 x 1.70 mm, 1.50 mm between them, 6.50 mm over both; {_OUT}',BAND),
 DI_SMB=package('SMB (DO-214AA, Diodes)',[4.32,3.62,2.5],TWO(4.3,2.5,2.3),f'p. 6 "Suggested Pad Layout": pads 2.50 x 2.30 mm, 1.80 mm between them, 6.80 mm over both; {_OUT}',BAND),
 DI_SMC=package('SMC (DO-214AB, Diodes)',[6.86,5.9,2.5],TWO(6.9,2.5,3.3),f'p. 5 "Suggested Pad Layout": pads 2.50 x 3.30 mm, 4.40 mm between them, 9.40 mm over both; {_OUT}',BAND),
 ST_SMB6T=package('SMB (ST, SM6T)',[4.33,3.63,2.45],TWO(4.22,1.62,2.18),f'Figure 13 footprint: pads 1.62 x 2.18 mm, 2.60 mm between them, 5.84 mm over both; {_OUT}',BAND),
 LF_SMB=package('SMB (DO-214AA, Littelfuse)',[4.75,3.94,2.61],TWO(4.9,2.16,2.26),f'p. 5 "Solder Pads": gap 2.74 mm MAX, pads 2.16 mm MIN long, 2.26 mm MIN high; {_BAND_IN}',f'The solder pads are given only as limits; the lands are the smallest pads at the largest gap. {BAND}'),
 DOWO201=package('DO-201 axial (DOWO)',[9.53,5.3,5.3],None,'p. 1 outline: body 7.24-9.53 mm long, 4.79-5.30 mm in diameter, maxima; leads 0.97-1.07 mm in diameter, 25.40 mm long; no hole pattern is printed',f'Axial part with wire leads. {BAND}'),
 RO123=package('SOD-123FL (R+O)',[2.85,1.9,1.1],None,'p. 2 outline: body 2.55-2.85 x 1.60-1.90 x 0.90-1.10 mm, maxima; 3.60-3.90 mm over the terminals; no land pattern is printed',BAND),
 MCC_SMA=package('SMA (DO-214AC, MCC)',[4.3,2.59,2.44],TWO(4.05,1.78,2.16),f'p. 1 "Suggested Solder Pad Layout": pads 1.78 x 2.16 mm, 2.27 mm between them; {_OUT}',BAND),
 BK_SMB=package('SMB (DO-214AA, Brightking)',[4.57,3.94,2.65],None,'p. 2 outline: body 4.06-4.57 x 3.30-3.94 mm, 2.65 mm high, maxima; no land pattern is printed',BAND),
)
_TBL = 'The table is for 25 C. The surge ratings are for a single pulse, derated above 25 C by the pulse derating curve.'
_EYE = 'read by eye from a picture, straight in log-log, about {} %'
for _s,_f,_rev,_w,_pk,_ifsm,_pd,_iv,_vfto,_cu,_cb in (
        ('SMAJ','C110519','DS19005 Rev. 19-2, October 2021','400','DI_SMA','40','1.0','35','',((6.36,1698),(194,53.7)),((6.36,1132),(207,35.8))),
        ('SMBJ','C135062','DS19002 Rev. 20-2, May 2017','600','DI_SMB','100','5.0','35','',((4.39,4233),(207,26.7)),((4.39,1359),(98.8,20.3))),
        ('SMCJ','C135194','DS19003 Rev. 20-2, June 2023','1500','DI_SMC','200','5.0','100','',((4.37,5550),(124,68)),((4.23,3081),(120,42.8)))):
    series('Diodes '+_s,maker='Diodes Incorporated',dir='lcsc',file=_f,revision=_rev,page=3,row=rf'^\s*(?P<name>{_s}[\d.]+)\(C\)A'+_cols('vrm','lo','hi','it','ir','vc','ipp')+r'\s+\w+\s+\w+\s*$',begins=_s+r'[\d.]+\(C\)A\s',
        pick='5.0 12 24 33 58'.split(),watts=_w,package=_pk,name=lambda n,two:f"{n}{'C' if two else ''}A-13-F",double=10,notes=[_TBL],
        drawn=dict(page=4,axis='vrm',name='Figure 2 typical total capacitance',uni=(_cu,None),bi=(_cb,None),unc=_EYE.format(8)),
        common=f'ppk_W|2|//{_w}|1|{LONG}, 25 C\npd_W|2|//{_pd}|1|steady state, terminals at 75 C\ntj_max_C|2|-55//150|1|operating temperature range',
        uni=f'ifsm_A|2|//{_ifsm}|1|8.3 ms half sine wave on rated load\nvf_V|2|//3.5|1|{_iv} A\nvf_at_A|2|/{_iv}/|1|',gaps=dict(theta_ja_K_W='The rating table gives no thermal resistance to ambient.'))
series('ST SM6T',maker='ST',dir='lcsc',file='C133688',revision='Doc ID 3082 Rev 9, October 2010',page=3,row=r'^\s*(?P<name>SM6T[\dV]+)A/CA'+_cols('ir')+r'\s+[\d.]+'+_cols('vrm','lo','typ','hi','it','vc','ipp')+r'\s+[\d.]+'+_cols('vs','ips')+r'\s+[\d.]+\s+[\d.]+\s*$',begins='SM6T[\\dV]+A',
    stem=r'^SM6T(.*)$',pick='6V8 12 15 24 30 33 36 68'.split(),watts='600',package='ST_SMB6T',name=lambda n,two:f"{n}{'C' if two else ''}A",notes=[_TBL],
    curves=dict(page=5,figure={False:0,True:1},rank={'6V8':0,'15':1,'30':2,'68':3},cond='1 MHz, 25 C, typical, from 1 V'),nocj='The sheet draws capacitance curves for a few types only, and not for this one.',
    common=f'ppk_W|2|//600|1|{LONG}, Tj initial 25 C\ntj_max_C|2|-55//150|1|operating junction temperature range\ntheta_ja_K_W|2|/100/|1|on printed circuit with recommended pad layout',gaps=dict(vf_V='The sheet gives no forward voltage in its tables.'))
series('Littelfuse P6SMB',maker='Littelfuse',dir='lcsc',file='C126829',revision='P6SMB Series, Revised: 10/15/18',page=2,row=r'^\s*(?P<name>P6SMB[\d.]+)A\s+P6SMB[\d.]+CA\s+\S+\s+\S+'+_cols('vrm','lo','hi','it','vc','ipp','ir')+r'(?:\s+X)?\s*$',begins=r'P6SMB[\d.]+C?A\s',
    pick='6.8 12 15 18 30 39 68'.split(),watts='600',package='LF_SMB',name=lambda n,two:f"{n}{'C' if two else ''}A",double=10,notes=[_TBL,'The sheet claims 30 kV air and contact discharge (IEC 61000-4-2) in its feature list.'],
    drawn=dict(page=4,axis='vbr',name='Figure 5 typical junction capacitance',uni=(((6.745,5048),(548.2,88.16)),((6.8,2291),(545,12))),bi=(((6.745,3066),(521,55.1)),((6.8,2291),(545,12))),unc=_EYE.format(8)),
    common=f'ppk_W|1|//600|1|{LONG}, 25 C\npd_W|1|//5.0|1|steady state, infinite heat sink at 50 C\ntj_max_C|1|-65//150|1|operating junction temperature range\ntheta_ja_K_W|1|/100/|1|typical',
    uni='ifsm_A|1|//100|1|8.3 ms half sine wave\nvf_V|1|//3.5|1|50 A\nvf_at_A|1|/50/|1|')
series('DOWO 1.5KE',maker='DOWO (Dongwo Electronics)',dir='lcsc',file='C294199',revision='1.5KE Series',page=(3,4),row=r'^\s*(?P<name>1\.5KE[\d.]+)A\s+1\.5KE[\d.]+CA'+_cols('lo','hi','it','ir','vrm','ipp','vc')+r'\s*$',begins=r'1\.5KE[\d.]+A\s',
    pick='6.8 12 18 24 33 39 68'.split(),watts='1500',package='DOWO201',name=lambda n,two:f"{n}{'C' if two else ''}A",double=10,notes=[_TBL],
    drawn=dict(page=2,axis='vbr',name='Figure 6 typical junction capacitance',uni=(((4.99,10900),(461,199)),((4.99,5475),(461,18.6))),bi=(((4.99,6790),(461,95.8)),((4.99,5475),(461,18.6))),unc=_EYE.format(15)),
    common=f'ppk_W|1|//1500|1|{LONG}, 25 C\npd_W|1|//6.5|1|steady state, leads at 75 C\ntj_max_C|1|-55//150|1|operating junction temperature range',
    uni='ifsm_A|1|//200|1|8.3 ms half sine wave\nvf_V|1|//3.5|1|100 A\nvf_at_A|1|/100/|1|',gaps=dict(theta_ja_K_W='The sheet gives no thermal resistance to ambient.'))
series('R+O SM4F',maker='R+O (Hongjiacheng)',dir='lcsc',file='C42394420',revision='SM4F Series, Rev:2.2',page=(2,3),row=r'^\s*(?P<name>SM4F[\d.]+)A\s+SM4F[\d.]+CA\s+\S+\s+\S+'+_cols('vrm','lo','hi','it','vc','ipp','ir')+r'\s*$',begins=r'SM4F[\d.]+A\s',
    pick='5.0 12 15 24 33 58'.split(),watts='400',package='RO123',name=lambda n,two:f"{n}{'C' if two else ''}A",double=10,notes=[_TBL],cj=(4,'typical junction capacitance figure'),
    common=f'ppk_W|1|//400|1|{LONG}, 25 C\npd_W|1|//3.0|1|steady state, leads at 75 C\ntj_max_C|1|-55//150|1|operating junction temperature range\ntheta_ja_K_W|1|/180/|1|typical',
    uni='ifsm_A|1|//40|1|8.3 ms half sine wave\nvf_V|1|//3.5|1|15 A\nvf_at_A|1|/15/|1|')
_v0 = ((2.491,1554),(3.364,1230),(5.192,880.8),(8.564,589.9),(14.85,375.8),(34.21,195.9),(70.11,111),(93.1,89.34))
_vr = ((2.664,482.8),(3.478,395.1),(4.468,328.8),(6.78,243.4),(12.16,152.5),(18.45,111),(25.76,82.17),(60.33,36.25),(97.88,22.71))
series('MCC SMAJ',maker='MCC (Micro Commercial Components)',dir='lcsc',file='C129544',revision='SMAJ5.0(C)A-SMAJ440(C)A, Rev.3-1-01012019',page=(2,3),row=r'^\s*(?P<name>SMAJ[\d.]+)A\s+SMAJ[\d.]+CA'+_cols('vrm','lo','hi','it','vc','ipp','ir')+r'\s+\S+\s+\S+\s*$',begins=r'SMAJ[\d.]+A\s',
    pick='5.0 24 58'.split(),watts='400',package='MCC_SMA',name=lambda n,two:f"{n}{'C' if two else ''}A-TP",double=10,notes=[_TBL,'The capacitance figure does not name the direction; it is taken as that of the unidirectional types.'],
    drawn=dict(page=4,axis='vrm',name='Figure 2 junction capacitance',uni=(_v0,_vr),bi=None,unc=_EYE.format(8),none='The capacitance figure does not name the direction; it is taken as that of the unidirectional types.'),
    common=f'ppk_W|1|400//|1|{LONG}, 25 C; the sheet prints it as the minimum\npd_W|1|//1.5|1|steady state, leads at 75 C\ntj_max_C|1|-55//175|1|operating junction temperature range',
    gaps=dict(theta_ja_K_W='The sheet gives only the typical resistance from junction to lead, 10 C/W.',vf_V='The sheet gives no forward voltage.'))
series('Brightking P6SMB',maker='Brightking',dir='lcsc',file='C78395',revision='P6SMB Series, Revision 21-Jul-14',page=(2,3),row=r'^\s*(?P<name>P6SMB[\d.]+)A\s+P6SMB[\d.]+CA\s+\S+\s+\S+\s+(?P<vrm>[\d.]+)\s+(?P<lo>[\d.]+)~(?P<hi>[\d.]+)'+_cols('it','vc','ipp','ir')+r'\s*$',begins=r'P6SMB[\d.]+A\s',
    pick='6.8 15 33'.split(),watts='600',package='BK_SMB',name=lambda n,two:f"{n}{'C' if two else ''}A/TR13",double=10,notes=[_TBL],
    drawn=dict(page=4,axis='vbr',name='Figure 4 typical junction capacitance',uni=(((5.65,3957),(488,78)),((5.65,2199),(479,8.7))),bi=(((5.65,2488),(488,37.2)),((5.65,2199),(479,8.7))),unc=_EYE.format(10)),
    common=f'ppk_W|1|600//|1|{LONG}, 25 C; the sheet prints it as the minimum\npd_W|1|//5.0|1|steady state at 50 C\ntj_max_C|1|-65//150|1|operating junction temperature range\ntheta_ja_K_W|1|/100/|1|',
    uni='ifsm_A|1|//100|1|8.3 ms half sine wave',gaps=dict(vf_V='The sheet gives no forward voltage.'))
# Bourns CDxxx arrays: one table layout per page 1, figures on pages 2 and 3
_split = 'the footprint draws pins 3 and 8 as one land 0.4 x 1.55 mm, here in two halves that touch'
_B10 = [*[[n,-.4375,(n-3)*.5,.675,.25] for n in (1,2,4,5)],[3,-.3875,0,.775,.4],*[[n,.4375,(8-n)*.5,.675,.25] for n in (6,7,9,10)],[8,.3875,0,.775,.4]]
_b10 = lambda name,w,h:package(name,[2.5,1.,h],[[n,x,y,a,w if n not in (3,8) else b] for n,x,y,a,b in _B10],f'p. 2 "Recommended Footprint": pads {w} x 0.675 mm, 0.20 mm between the rows, 1.55 mm over both, pitch 0.50; {_split}; '+_OUT)
pp.P.update(
 BO_DFN10A=_b10('DFN10 (Bourns, CDDFN10-3324P)',.25,.5),BO_DFN10B=_b10('DFN10 (Bourns, CDDFN10-0524P)',.2,.6),
 BO_DFN6=package('DFN6 1.6x1.6 (Bourns)',[1.6,1.6,.6],[*[[n,(n-2)*.5,.76,.35,.63] for n in (1,2,3)],*[[n,(5-n)*.5,-.76,.35,.63] for n in (4,5,6)],[7,0,0,1.3,.45]],'p. 2 "Recommended Footprint": pads 0.35 x 0.63 mm, pitch 0.50, rows 1.52 mm apart, 2.15 mm over both, centre tab 1.30 x 0.45 mm; '+_OUT),
 **{f'BO_{k}23':package('SOT-23 (Bourns)',[2.91,1.3,h],pp.SOT23(2.,1.9,.85,.85),f'p. {p} "Recommended Footprint": pads 0.85 x 0.85 mm, 0.95 mm to the centre line, rows 2.00 mm apart; '+_OUT) for k,h,p in (('CAN',1.17,5),('BI',1.05,2))},
 BO_SC70=package('SC70-6L (Bourns)',[2.025,1.25,1.1],pp.SIX(1.72,.65,.6,.5),'p. 2 "Recommended Footprint": pads 0.60 x 0.50 mm, pitch 0.65, rows 1.72 mm apart; '+_OUT),
 BO_SOT236=package('SOT23-6L (Bourns)',[2.9,1.6,1.45],pp.SIX(2.4,.95,1.,.7),'p. 2 "Recommended Footprint": pads 1.00 x 0.70 mm, pitch 0.95, rows 2.40 mm apart; '+_OUT),
)
def _bourns(file,mpn,package,net,what,v,b,ir,c,cc,points=(),tj=None,rows='',ipp=None,ppk=None,esd=(None,None),esdkind='',gaps=(),nano='1',**k):
    more = _MC.replace('|2|','|1|').replace('|1 mA','|1 mA, pin 5 to pin 2' if 'pin 5' in cc else '|1 mA')+''.join(f'esd_{n}_kV|1|{u}|1|IEC 61000-4-2 {n} discharge{esdkind}\n' for n,u in zip(('contact','air'),esd) if u)
    more += (f'ipp_A|1|//{ipp}|1|8/20 us\n' if ipp else '')+(f'ppk_W|1|//{ppk}|1|8/20 us\n' if ppk else '')+(f'tj_max_C|1|{tj}\n' if tj else '')
    g = _mk|({} if ppk else dict(ppk_W='Not given.'))|dict(gaps)
    g = {q:t for q,t in g.items() if q+'|' not in rows and not (q=='cj_vs_vr' and 'cj' in k)}
    if points:
        k = dict(clamp=[1,SURGE+', maxima','max',*((float(i),u) for i,u in points)])|k
    own('Bourns',file,f'{mpn}, REV. 08/19',dir='bourns',package=package,net=net,rows=(more+rows).strip(),gaps=g)(mpn,what=what,col=dict(v=v,b=b,ir=ir if '/' in ir else '//'+ir,nano=nano,c=c,cc=cc),**k)
_op85,_op125 = '-55//85|1|printed as operating temperature','-55//125|1|printed as operating temperature'
_thru = 'Pins 6, 7, 9 and 10 have no connection inside: each line runs through the package.'
_bourns('cddfn10-3324p','CDDFN10-3324P','BO_DFN10A',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'four-line 3.3 V, 0.45 pF ESD protector for HDMI and USB 3.0 in DFN10','3.3','4.5//','/0.1/0.5','/0.45/0.65','I/O to GND, 1.65 V, 1 MHz',[('4','7.5')],_op85+', symbol TJ',ipp='4',ppk='30',esd=('12//','15//'),
    rows='cj_line_line_pF|1|/0.04/0.08|1|I/O to I/O, 1.65 V, 1 MHz',tlp=(3,4,TLP+', I/O to GND, typical'),cj=(3,0,((0.,.49),(.6,.455),(1.65,.44),(2.4,.44),(3.,.455),(3.3,.475)),'I/O to GND, 1 MHz, 25 C, typical',1.,'read by eye from the rendered page, about 0.01 pF'),notes=[_thru])
_bourns('cddfn10-0524p','CDDFN10-0524P','BO_DFN10B',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'four-line 5 V, 0.5 pF ESD protector for HDMI and USB 3.0 in DFN10','5','6//','1.5','/0.5/0.65','I/O to GND, 2.5 V, 1 MHz',tj=_op85,ipp='3.8',ppk='30',esd=('8/10/','15/15/'),
    rows='vclamp_esd_6kV_V|1|/12/|1|I/O to GND, IEC 61000-4-2 +6 kV contact discharge\ncj_line_line_pF|1|/0.04/0.08|1|I/O to I/O, 2.5 V, 1 MHz\nvf_V|1|/0.9/1.1|1|15 mA, GND to I/O\nvf_at_A|1|/15/|1e-3|\nrdyn_ohm|1|/0.3/|1|"ESD dynamic turn-on resistance", any I/O pin to GND',
    tlp=(3,3,TLP+', I/O to GND, typical',((.1,6.4),(2.,6.75),(4.,7.25),(6.,7.55),(8.,8.25),(10.,9.),(12.,9.5),(14.,10.2),(16.,10.9),(17.1,11.5))),cj=(3,0,((0.,.52),(.5,.485),(1.,.48),(2.5,.48),(3.3,.49),(4.,.5)),'I/O to GND, 1 MHz, 25 C, typical',1.,'read by eye from the rendered page, about 0.01 pF'),
    gaps=dict(vclamp_V='Only the peak of a 6 kV contact discharge is given: 12 V.',vclamp_at_A='No clamping voltage at a stated current.',vclamp_vs_ipp='No surge clamping voltage in the table; the TLP curve holds the figure.'),notes=[_thru])
_vd = 'I/O to GND, 2.5 V with 5 V on pin 5, 1 MHz'
_xy = lambda q:f'cj_line_line_pF|1|//{q}|1|between I/O pins, 2.5 V with 5 V on pin 5, 1 MHz\n'
_rc6 = dict(cj_vs_vr='The figure is drawn with 5 V on pin 5, not for the line alone.')
_bourns('cddfn6-0504p','CDDFN6-0504P','BO_DFN6',rails('1 3 4 6','2','5',names={'7':'GND (centre tab)'}),'four-line 5 V, 1.2 pF ESD and surge protector with supply clamp in DFN6','5.0','6.0//','5.0','//1.6',_vd,tj=_op125,ipp='6.5',ppk='150',esd=('//14','//18'),esdkind=', I/O to GND, printed among the absolute maximum ratings',
    rows=_xy('0.14')+'vclamp_table_V|1|/8.1/|1|I/O pins to pin 2; neither current nor pulse shape is printed\nvclamp_esd_6kV_V|1|/12.5/|1|I/O, IEC 61000-4-2 +6 kV contact discharge\nvf_V|1|//1.0|1|15 mA, pin 2 to pin 5\nvf_at_A|1|/15/|1e-3|',tlp=(3,2,SURGE+', I/O to GND, typical',((4.758,8.22),(5.257,8.37),(5.962,8.63),(6.764,8.99),(7.148,9.2))),
    gaps=_rc6|dict(vclamp_V='The table gives 8.1 V typical without a current; the figure gives the curve.',vclamp_at_A='The table names no current.',vclamp_vs_ipp='The table names no current; the 8/20 us figure is held in the other curve.'))
_bourns('cdsc706-0504c','CDSC706-0504C','BO_SC70',rails('1 3 4 6','2','5'),'four-line 5 V, 1.3 pF ESD and surge protector with supply clamp in SC70-6','5.0','6.0//','5.0','//1.6',_vd,[('5','9.0')],_op85,ipp='6.5',esd=('//14','//18'),esdkind=', I/O pins, printed among the ratings',
    rows=_xy('0.14')+'vf_V|1|//1.0|1|15 mA, pin 2 to pin 5\nvf_at_A|1|/15/|1e-3|',tlp=(3,0,SURGE+', I/O to GND, typical, read by eye',((4.77,8.2),(5.5,8.5),(6.,8.7),(7.13,9.15))),gaps=_rc6)
_bourns('cdsot23-srv05-4','CDSOT23-SRV05-4','BO_SOT236',rails('1 3 4 6','2','5',rail='REF'),'four-line 5 V, 3.5 pF ESD and surge protector with supply clamp in SOT23-6','5','6//','5','/3.5/5','condition not printed',[('1','12'),('5','15')],'-55//150|1|printed as operating temperature, symbol TJ',ipp='30',ppk='500',esd=('//30','//30'),
    rows='vf_V|1|//1.5|1|10 mA, 25 C\nvf_at_A|1|/10/|1e-3|')
_bourns('cdsot23-t24can','CDSOT23-T24CAN','BO_CAN23',_2l,'two-line 24 V, 22 pF CAN bus protector in SOT-23','24','26.2//32','100','/22/30','line to GND, 0 V, 1 MHz',[('5','36'),('8','40')],'-40//150|1|junction temperature',nano='1e-3',ipp='8',esd=('30//',None),
    rows='cj_line_line_pF|1|/11/|1|line to line, 0 V, 1 MHz',tlp=(2,1,SURGE+', typical'),gaps=dict(esd_air_kV='Not given.'))
_bourns('cdsot23-0502b','CDSOT23-0502B','BO_BI23',_2l,'two-line 5 V, 12 pF bidirectional ESD and surge protector in SOT-23','5','6.0//','2.5','//15','line to GND, 0 V, 1 MHz',[('5','8'),('7','9')],_op125,ipp='8.5',esd=('//15','//22'),esdkind=', I/O pins',
    cj=(3,1,((0.,11.5),(.5,11.2),(1.,10.7),(2.,10.),(3.,9.5),(4.,9.1),(5.,8.8)),'line to GND, 1 MHz, typical',1.,'read by eye from the rendered page, about 0.1 pF'),
    tlp=(3,3,TLP+', line to GND, typical',((6.088,7.377),(9.599,7.996),(12.11,8.737),(16.12,9.542),(17.41,10.13))))
# Semtech RClamp and Littelfuse SPA arrays kept by their LCSC code
_row14 = lambda pitch,row,w,h:[*[[n,(n-4)*pitch,row,w,h] for n in range(1,8)],*[[n,(11-n)*pitch,-row,w,h] for n in range(8,15)]]
pp.P.update(
 SEM_SC70=package('SC-70 6L (Semtech)',[2.,1.25,1.1],pp.SIX(1.85,.65,.85,.4),'p. 8 "Land Pattern": pads 0.85 x 0.40 mm, pitch 0.65, rows 1.85 mm apart, 2.70 mm over both; '+_OUT),
 SEM_MSOP=package('MSOP 10L (Semtech)',[3.,3.,1.1],pp.grid(range(1,11),4.1,.5,1.6,.3),'p. 10 "Land Pattern": pads 1.60 x 0.30 mm, pitch 0.50, rows 4.10 mm apart, 5.70 mm over both; '+_OUT),
 LF_DFN14A=package('uDFN-14 3.5x1.35 (Littelfuse SP3011)',[3.5,1.35,.55],_row14(.5,.525,.3,.4),'p. 4 "Recommended Soldering Pad Layout": pads 0.30 x 0.40 mm, pitch 0.50, 0.65 mm between the rows, 1.45 mm over both; '+_OUT),
 LF_DFN14B=package('uDFN-14 3.5x1.35 (Littelfuse SP3012)',[3.5,1.35,.55],_row14(.5,.575,.3,.5),'p. 7 "Recommended Soldering Pad Layout": pads 0.30 x 0.50 mm, pitch 0.50, 0.65 mm between the rows, 1.65 mm over both; '+_OUT),
 LF_DFN10=package('uDFN-10 2.5x1.0 (Littelfuse)',[2.5,1.,.55],[[n,x,y,a,.2 if n not in (3,8) else b] for n,x,y,a,b in _B10],f'p. 6 "Soldering Pad Layout": pads 0.20 x 0.675 mm, pitch 0.50, 0.20 mm between the rows, 1.55 mm over both; {_split}; '+_OUT),
)
_nc = 'Not absolute: the figure is normalized to the value at 0 V, of which the table gives only the maximum.'
def _semtech(code,revision,mpn,package,net,what,where,ir,c,cll,points,ipp,ppk,**k):
    own('Semtech',code,revision,lcsc=True,package=package,net=net,rows=f'''vrwm_V|2|//5|1|{where}
vbr_V|2|6//|1|1 mA, {where}{'' if 'pin 5' in where else ' (VCC to GND)'}
vbr_at_mA|2|/1/|1|
ir_uA|2|//{ir}|1|5 V, 25 C, {where}
cj_pF|2|//{c}|1|any I/O pin to ground, 0 V, 1 MHz
cj_line_line_pF|2|{cll}|1|between I/O pins, 0 V, 1 MHz
ipp_A|2|//{ipp}|1|8/20 us
ppk_W|2|//{ppk}|1|8/20 us
esd_contact_kV|2|//8|1|IEC 61000-4-2 contact discharge, printed among the absolute maximum ratings
esd_air_kV|2|//15|1|IEC 61000-4-2 air discharge, printed among the absolute maximum ratings
tj_max_C|2|-55//125|1|printed as operating temperature, symbol TJ''',gaps=_mk|dict(cj_vs_vr=_nc))(mpn,what=what,clamp=[2,SURGE+', any I/O pin to ground, maxima','max',*((float(i),u) for i,u in points)],**k)
_semtech('C132257','RClamp0504F, Revision 11/18/2008','RCLAMP0504F.TCT','SEM_SC70',rails('1 3 4 6','2','5'),'four-line 5 V, 3 pF (maximum) ESD and surge protector with supply clamp in SC-70-6','pin 5 to pin 2','3','3','//1.5',[('1','15'),('6','25')],'6','150',
    tlp=(3,3,SURGE+', I/O to pin 2, typical',((1.,11.88),(2.125,13.69),(3.126,15.04),(4.127,16.72),(4.596,17.48))),notes=['RClamp0504FA is the same circuit with the same table in the same package.'])
_semtech('C132262','RClamp0514M, Revision 08/31/2005, preliminary','RCLAMP0514M.TBT','SEM_MSOP',rails('1 9 4 6','8','3',count=10,nc='2 5 7 10'),'four-line 5 V, 1.4 pF (maximum) ESD and surge protector with supply clamp and flow-through pin-out in MSOP-10','pin 3 to pin 8','1','1.4','/0.70/0.9',[('1','15'),('5','20')],'5','125',
    tlp=(3,3,SURGE+', line to ground, typical',((1.,10.26),(1.5,10.87),(2.249,11.71),(3.5,13.05),(4.501,14.1))),notes=['Lines 1 to 4 are pins 1, 9, 4 and 6; pins 2, 5, 7 and 10 are marked NC, one opposite each line pin.'])
_novbr = dict(vbr_V='The sheet prints no breakdown voltage.',vbr_at_mA='No breakdown test current: see vbr_V.',ppk_W='Not given.',tj_max_C='Only an operating temperature is given (-40 to 125 C).')
_opp = 'Pins 1 to 7 have no connection inside: the board joins each to the pin opposite.'
def _spa(code,revision,mpn,package,net,what,rows,**k):
    own('Littelfuse',code,revision,lcsc=True,package=package,net=net,rows=rows,gaps=_novbr)(mpn,what=what,**k)
_six = lines('8 9 11 12 13 14','10',count=14,nc='1 2 3 4 5 6 7')
_spa('C207281','SP3011 Series, Revised: 02/23/17','SP3011-06UTG','LF_DFN14A',_six,'six-line 6 V, 0.4 pF ESD protector for USB 3.0 in uDFN-14','''vrwm_V|2|//6.0|1|IR 1 uA and less
ir_uA|2|/0.1/0.5|1|5 V, any I/O to GND
rdyn_ohm|2|/1.5/|1|between 1 A and 2 A, 8/20 us
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|15//|1|IEC 61000-4-2 air discharge
cj_pF|2|/0.4/|1|I/O to GND, 0 V
ipp_A|2|//3.0|1|8/20 us''',clamp=[2,SURGE+', typical','typ',(1.,'11.0'),(2.,'12.5')],cj=(2,0,((0.,.405),(1.,.395),(2.,.385),(3.,.375),(4.,.373),(5.,.38)),'I/O to GND, typical',1.,'read by eye from the rendered page, about 0.005 pF'),notes=[_opp])
_3012 = '''vrwm_V|2|//5.0|1|IR 1 uA and less
ir_uA|2|//1.5|1|5 V, any I/O to GND
rdyn_ohm|2|/0.4/|1|between 1 A and 2 A, 8/20 us
esd_contact_kV|2|12//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|25//|1|IEC 61000-4-2 air discharge
cj_pF|2|/0.5/0.65|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.3/0.4|1|I/O to I/O, 0 V, 1 MHz
ipp_A|2|//4.0|1|8/20 us'''
_k12 = dict(both=((1.,'6.6','7.9'),(2.,'7.0','8.4')),clamp=[2,SURGE+', maxima','max',(1.,'7.9'),(2.,'8.4')],tlp=(2,1,SURGE+', typical',((1.,6.651),(2.,7.042),(3.,7.49),(4.,7.993))),cj=(2,0,((0.,.515),(1.,.49),(2.,.477),(3.,.474),(4.,.485),(5.,.535)),'I/O to GND, typical',1.,'read by eye from the rendered page, about 0.01 pF'))
_spa('C126838','SP3012 Series, Revised: 02/23/17','SP3012-06UTG','LF_DFN14B',_six,'six-line 5 V, 0.5 pF ESD protector for USB 3.0 in uDFN-14',_3012,notes=[_opp],**_k12)
_spa('C126838','SP3012 Series, Revised: 02/23/17','SP3012-04UTG','LF_DFN10',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'four-line 5 V, 0.5 pF ESD protector for USB 3.0 in uDFN-10',_3012,notes=['Pins 6, 7, 9 and 10 have no connection inside: each line runs through the package.'],**_k12)
# TI TPD4S009 and TPD4S010: one table; ESD601-Q1
_s009 = own('TI','tpd4s010','SLVS817G, May 2008, revised June 2015',rows='''vrwm_V|6|//5.5|1|any I/O pin to ground
vbr_V|6|9//|1|1 mA, any I/O pin to ground
vbr_at_mA|6|/1/|1|
ir_uA|6|/0.01/0.1|1|3.3 V, any I/O pin
vf_V|6|0.6/0.8/0.95|1|8 mA, lower clamp diode
vf_at_A|6|/8/|1e-3|
rdyn_ohm|6|/1.1/|1|1 A, any I/O pin
cj_pF|6|/0.8/|1|2.5 V, any I/O pin
cj_at_V|6|/2.5/|1|
theta_ja_K_W|6|/{ja}/|1|
esd_contact_kV|5|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|5|9//|1|IEC 61000-4-2 air-gap discharge
ipp_A|5|//2.5|1|8/20 us
ppk_W|5|//25|1|8/20 us''',cj=(7,2,0,'5 V on VCC, typical, Figure 3'),gaps=dict(vclamp_V='The sheet gives no clamping voltage at a stated current.',vclamp_at_A='No clamping voltage.',vclamp_vs_ipp='Not given; breakdown voltage 9 V at least and 1.1 ohm typical at 1 A.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'),
    family='TI TPD4S009 and TPD4S010, four-channel TVS diode arrays')
_block = 'A diode blocks the way from the internal clamp to VCC: a live line does not feed an unpowered supply.'
_s6 = rails('1 6 3 4','2','5',names={'1':'D1+','6':'D1-','3':'D2+','4':'D2-'})
_s009('TPD4S009DBVR',package='DBV6',net=_s6,what='four-line 0.8 pF ESD protector with supply pin in SOT-23-6',col=dict(ja='201.7'),notes=[_block])
_s009('TPD4S009DCKR',package='DCK6',net=_s6,what='four-line 0.8 pF ESD protector with supply pin in SC-70-6',col=dict(ja='254.4'),notes=[_block])
_s009('TPD4S009DRYR',package='DRY',net=_s6,what='four-line 0.8 pF ESD protector with supply pin in USON-6',col=dict(ja='380.55'),notes=[_block])
_s009('TPD4S010DQAR',package='DQA',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10',names={'1':'D1+','2':'D1-','4':'D2+','5':'D2-'}),what='four-line 0.8 pF ESD protector with flow-through pin-out in USON-10',col=dict(ja='265.3'),notes=['Pins 6, 7, 9 and 10 have no connection inside: each line runs through the package.'])
own('TI','esd601-q1','SLVSI08A, August 2024, revised January 2026',net=_PIN12,rows='''vrwm_V|5|-18//18|1|either polarity
vbr_V|5|19//21|1|10 mA, before the snapback, either polarity
vbr_at_mA|5|/10/|1|
ir_uA|5|/1/10|1e-3|18 V, either polarity
rdyn_ohm|5|/0.9/|1|TLP between 10 A and 20 A, I/O to GND
rdyn_negative_ohm|5|/0.9/|1|TLP between 10 A and 20 A, GND to I/O
vclamp_8_20us_V|5|/33/|1|2.7 A, 8/20 us, either polarity
cj_pF|5|/0.3/0.5|1|0 V, 1 MHz
theta_ja_K_W|5|/284.4/|1|
esd_contact_kV|4|15000//|1e-3|IEC 61000-4-2 contact discharge
esd_air_kV|4|15000//|1e-3|IEC 61000-4-2 air discharge
ipp_A|4|//2.7|1|8/20 us, 25 C
ppk_W|4|//75|1|8/20 us, 25 C''',clamp=[5,TLP+', typical','typ',(8.,'29'),(16.,'36')],tlp=(6,2,TLP+', I/O to GND, typical',((.5,21.3),(5.,24.3),(10.,28.2),(15.,32.),(20.,36.),(24.5,40.),(27.5,43.5))),
    cj=(6,0,((0.,.31),(4.,.31),(12.,.305),(18.,.307)),'typical, Figure 5-1',1.,'read by eye from the rendered page, about 0.003 pF'),gaps=dict(tj_max_C='Only the operating free-air temperature range is given (-55 to 150 C).'),notes=['Above its trigger voltage (Figure 5-2, about 22 V) the part holds about 20 V.'],
    ambiguities=[dict(kind='figure',keys=['vclamp_vs_ipp'],says='The table of p. 5 gives 36 V at 16 A (TLP); the curve of Figure 5-3 passes 33 V there and 36 V at 20 A.',used='both: the table value as vclamp_V, the figure as the curve.')],family='TI ESD601-Q1, bidirectional snapback ESD protection diode')('ESD601DPYRQ1',package='DPY',what='one-line 18 V 0.3 pF bidirectional ESD protector in 0402')
# Vishay GSOTxxC (two diodes in SOT-23) and VESD05A1-02V, Littelfuse SP1004: typical clamping as the curve, the table maximum in vclamp_V
pp.P.update(
 VI_SOT23=package('SOT23 (Vishay, GSOTxxC)',[2.95,1.315,1.25],pp.SOT23(2.,1.9,.9,.7),'p. 11 "foot print recommendation": pads 0.9 x 0.7 mm, 0.95 mm to the centre line, rows 2 mm apart; body middles, height maximum with the 0.1 mm stand-off'),
 VI_SOD523=package('SOD-523 (Vishay)',[1.2,.8,.8],TWO(1.45,.35,.4),'p. 3 "foot print recommendation": pads 0.35 x 0.4 mm, centres 1.45 mm apart; body middles, height maximum with the 0.1 mm stand-off',BAND),
 RO523=package('SOD-523 (R+O)',[1.2,.8,.7],TWO(1.42,.6,.7),'p. 3 "Suggested Pad Layout": pads 0.6 x 0.7 mm, centres 1.42 mm apart, middles of the limits; '+_OUT,BAND),
 LF_SOT953=package('SOT953 (Littelfuse)',[1.,.8,.5],None,'p. 3 package dimensions; no land pattern is printed'),
)
_bias = lines('1 2','3')
for _m,_v,_ir,_b,_bt,_c1,_c1m,_i,_c2,_c2m,_vfm,_c,_cm,_vr,_cr,_w,_pr,_pt in (
        ('03','3.3','100','4','4.6','5.7','7.5','30','10','12.3','4.5','420','600','1.6','260','369',2,6),('04','4','20','5','6.1','7.5','9','30','11.2','14.3','4.5','310','450','2','200','429',2,6),
        ('05','5','10','6','6.8','7','8.7','30','12','16','4.5','260','350','2.5','150','480',2,6),('08','8','5','9','10','10.7','13','18','15.2','19.2','3','160','250','4','80','345',3,7),
        ('12','12','1','13.5','15','15.4','18.7','12','21.2','26','2.2','115','150','6','50','312',3,7),('15','15','1','16.5','18','19.4','23.5','8','24.8','28.8','1.8','90','120','7.5','35','230',3,7),
        ('24','24','1','27','30','34','41','5','41','47','1.4','65','80','12','20','235',4,8),('36','36','1','39','43','49','60','3.5','59','71','1.3','52','65','18','12','248',4,8)):
    own('Vishay','C16102','GSOT03C to GSOT36C, Document Number 85824, Rev. 1.7, 21-Apr-08',lcsc=True,package='VI_SOT23',net=_bias,rows=f'''vrwm_V|{_pt}|//{_v}|1|line to GND, at {_ir} uA
vbr_V|{_pt}|{_b}/{_bt}/|1|1 mA
vbr_at_mA|{_pt}|/1/|1|
ir_uA|{_pt}|//{_ir}|1|{_v} V
vf_V|{_pt}|/1/1.2|1|1 A, 8/20 us pulse
vf_at_A|{_pt}|/1/|1|
cj_pF|{_pt}|/{_c}/{_cm}|1|line to GND, 0 V, 1 MHz
ipp_A|{_pr}|//{_i}|1|8/20 us, line to GND, single shot
ppk_W|{_pr}|//{_w}|1|8/20 us, line to GND, single shot
esd_contact_kV|{_pr}|//30|1|IEC 61000-4-2 contact discharge, 10 pulses, printed as rating
esd_air_kV|{_pr}|//30|1|IEC 61000-4-2 air discharge, 10 pulses, printed as rating
tj_max_C|{_pr}|-40//125|1|junction temperature''',gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),family='Vishay GSOTxxC, two-line ESD protection diodes with common anode')(f'GSOT{_m}C-GS08',
        what=f'two-line {_v} V, {_c} pF ESD protection diode in SOT-23',clamp=[_pt,SURGE+', line to GND, typical','typ',(1.,_c1),(float(_i),_c2)],limit=(_pt,_c2m),negative=[_pt,SURGE+', GND to line, maxima','max',(1.,'1.2'),(float(_i),_vfm)],
        cjtab=[_pt,'line to GND, 1 MHz, typical',(0,_c),(_vr,_cr)],notes=[f'At 1 A the table allows {_c1m} V at most. Pins 1 to 2 with pin 3 open make one symmetrical line; the sheet has a table for that.'])
own('Vishay','C241907','VESD05A1-02V, Document Number 83369, Rev. 1.2, 15-Jul-15',lcsc=True,package='VI_SOD523',net=one(k='K (cathode band), line'),rows='''vrwm_V|2|//5|1|
vbr_V|2|6/6.8/7.5|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/0.1/1|1|5 V; the typical value is printed as below 0.1 uA
vf_V|2|/0.88/1.1|1|0.2 A, 8/20 us pulse
vf_at_A|2|/0.2/|1|
cj_pF|2|/130/150|1|0 V, 1 MHz
ipp_A|1|//16|1|8/20 us, single shot
ppk_W|1|//192|1|8/20 us, single shot
esd_contact_kV|1|//30|1|IEC 61000-4-2 contact discharge, 10 pulses, printed as rating
esd_air_kV|1|//30|1|IEC 61000-4-2 air discharge, 10 pulses, printed as rating
tj_max_C|1|-40//125|1|junction temperature''',gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'))('VESD05A1-02V-G-08',what='one-line 5 V, 130 pF ESD protection diode in SOD-523',
    clamp=[2,SURGE+', typical','typ',(1.,'7.2'),(16.,'10.5')],limit=(2,'12'),negative=[2,SURGE+', forward, typical','typ',(.2,'0.88'),(1.,'1'),(16.,'3.2')],cjtab=[2,'1 MHz, typical',(0,'130'),(2.5,'76')])
own('Littelfuse','C1973640','SP1004 Series, Revised: GD. 04/14/21',lcsc=True,package='LF_SOT953',net=lines('1 3 4 5','2','bidirectional'),rows='''vrwm_V|2|//6.0|1|1 uA and less, pin 2 grounded
vbr_V|2|6.0//9.5|1|1 mA, pin 2 grounded
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|5 V, pin 2 grounded
rdyn_ohm|2|/2.0/|1|between 1 A and 2 A, 8/20 us
cj_pF|2|/6/7|1|0 V, pin 2 grounded
ipp_A|2|//2.0|1|8/20 us
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|15//|1|IEC 61000-4-2 air discharge
tj_max_C|2|//150|1|maximum junction temperature''',gaps=dict(ppk_W='Not given.'))('SP1004-04VTG',what='four-line 6 V, 6 pF bidirectional ESD protector in SOT953',clamp=[2,SURGE+', typical','typ',(1.,'10'),(2.,'12')],cjtab=[2,'pin 2 grounded, typical',(0,'6'),(1.5,'5')],
    notes=['Each of the five pins has its own diode to an inner node: any one may be the ground. Pin 2 is the ground here, as in the table.','The sheet is stamped OBSOLETE (6/25/2021).'])
_shop('R+O (Hongjiacheng)','C20617921','H5VUD5U, Rev:2.1','H5VUD5U','RO523',one(k='K, line'),'one-line 5 V, 0.6 pF ESD protection diode in SOD-523','5.0','6.0//9.0','0.2','/0.6/0.8',[('1','10'),('5','15')],_T125,ipp='5.0',ppk='75',esd=('20','25'))
_shop('LRC (Leshan Radio)','C172411','LESD8D5.0CAT5G, June 2015, Rev.O','LESD8D5.0CAT5G','LRC882',_bi,_1b.format('5',15,'SOD-882'),'5.0','5.6//8.0','0.5','//15',[('1','9.8'),('5.5','12.5')],'-55//150|1|junction and storage temperature',ipp=None,esd=('20','25'),rows='pd_W|1|//200|1e-3|FR-5 board, note 1\nipp_A|2|//5.5|1|8/20 us\nppk_W|2|//69|1|8/20 us')

# ---- onsemi, further one-line and array series
pp.P.update(
 UDFN18=package('UDFN-18 5.5 x 1.5 (onsemi CASE 517BV)',[5.5,1.5,.55],[*[[n,-.65,(n-6)*.5,.5,.3] for n in range(1,12)],*[[n,.65,(15-n)*.75,.5,.3] for n in range(12,19)],*[[19+n,0,(n-1)*1.5,.5,.6] for n in range(3)]],
    'case outline 517BV "Recommended soldering footprint": 11 pads at pitch 0.50 facing 7 at pitch 0.75, all 0.50 x 0.30 mm, 1.80 mm over both rows; three middle pads 0.50 x 0.60 mm at pitch 1.50 (19 to 21 here, the drawing gives them no number); body nominal, height maximum'),
 UDFN2S=package('UDFN-2 1.6 x 1.0 (onsemi CASE 517CZ)',[1.6,1.,.55],TWO(1.12,.58,1.),'case outline 517CZ "Recommended soldering footprint": pads 0.58 x 1.00 mm, 1.70 mm over both; body nominal, height maximum'),
 UDFN6CS=package('UDFN-6 1.8 x 2.0 (onsemi CASE 517CS)',[2.,1.8,.55],[*[[n,-.86,(n-2.5)*.4,.48,.25] for n in range(1,5)],[5,.86,.4,.48,.25],[6,.86,-.4,.48,.25],[7,0,.475,.94,.55],[8,0,-.475,.94,.55]],
    'case outline 517CS "Recommended mounting footprint": pads 0.48 x 0.25 mm, pitch 0.40, pins 5 and 6 0.40 mm from the middle, 2.20 mm over both rows; two middle pads 0.94 x 0.55 mm, 0.95 mm apart; body nominal, height maximum'),
 UDFN8CV=package('UDFN-8 2.2 x 2.0 (onsemi CASE 506CV)',[2.2,2.,.55],[[1,-.575,-.775,1.15,.22],[2,-.9,-.375,.5,.22],[3,-.9,.2,.5,.22],[4,-.575,.775,1.15,.22],[5,.575,.775,1.15,.22],[6,.9,.375,.5,.22],[7,.9,-.2,.5,.22],[8,.575,-.775,1.15,.22]],
    'case outline 506CV "Recommended mounting footprint": end pads 2.30 x 0.22 mm joining pins 1 and 8, and 4 and 5 (two touching halves here); pads 0.50 x 0.22 mm between, 0.40 and 0.575 mm apart; body nominal, height maximum'),
 XDFN2S=package('XDFN-2 (SOD-882, onsemi CASE 711AM)',[1.,.6,.44],TWO(.73,.47,.6),'case outline 711AM "Recommended solder footprint": pads 0.47 x 0.60 mm, 1.20 mm over both; body nominal, height maximum'),
 X4DFN2=package('X4DFN-2 (01005, onsemi CASE 718AA)',[.445,.24,.21],TWO(.27,.13,.21),'case outline 718AA "Recommended mounting footprint": pads 0.130 x 0.210 mm, centres 0.270 mm apart; body nominal, height maximum'),
)
_NTLP = TLP+', GND to I/O, typical'
_DISC = 'The sheet is stamped DISCONTINUED (not recommended for new design).'
own('onsemi','esd7008','ESD7008/D, February 2024, Rev. 8',net=lines('1 2 4 5 7 8 10 11','3 6 9 13 15 17','bidirectional',count=21,nc='12 14 16 18 19 20 21'),package='UDFN18',rows='''vrwm_V|3|//5.0|1|
vbr_V|3|5.5/6.7/|1|1 mA, I/O to GND
vbr_at_mA|3|/1/|1|
ir_uA|3|//1.0|1|5 V, I/O to GND
vclamp_8_20us_1A_V|3|//10|1|1 A, 8/20 us, I/O to GND
cj_pF|3|/0.12/0.15|1|I/O to GND, 0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[3,_ONTLP,'typ',(8,'13.2'),(16,'18.2')],tlp=(5,0,_ONTLP),
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no figure of capacitance against voltage.'),
    ambiguities=[dict(kind='figure',keys=['vclamp_vs_ipp'],says='Figure 1 draws a diode from GND to each I/O, which would conduct at about 1 V, but the negative transmission line pulse curve (Figure 9) clamps at the same 8 to 19 V as the positive one (Figure 8).',used='the measured curves: each line clamps alike in both directions')],notes=['Only one of the GND pins has to be connected; all are joined inside.'],family='onsemi ESD7008, eight-line low capacitance ESD protection array')('ESD7008MUTAG',what='eight-line 0.12 pF ESD protector for four high-speed pairs')
own('onsemi','esd7321','ESD7321/D, April 2024, Rev. 3',net=both(),package='X3DFN2',rows='''vrwm_V|2|//7.0|1|either polarity
vbr_V|2|8.0//|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//200|1e-3|7.0 V
rdyn_ohm|2|/0.7/|1|TLP
cj_pF|2|//0.5|1|0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,TLP+', either polarity, typical','typ',(8,'18')],tlp=(3,0,TLP+', either polarity, typical'),
    gaps=dict(ipp_A='No surge rating.',ppk_W='No pulse power rating.'),family='onsemi ESD7321, bidirectional low capacitance ESD protection diode')('ESD7321MUT5G',what='one-line 0.5 pF 7 V bidirectional ESD protector in 0201',cj=(3,3,((0.,.184),(2.,.183),(4.,.188),(8.,.188),(10.,.19)),'typical, Figure 4',1.,'read by eye from the rendered page, about 0.005 pF'))
_73 = own('onsemi','esd7371','ESD7371/D, October 2024, Rev. 5',net=one(),rows='''vrwm_V|2|//5.3|1|
vbr_V|2|7.0//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//50|1e-3|5.3 V; typical below 1 nA
rdyn_ohm|2|/0.45/|1|TLP
vclamp_8_20us_1A_V|2|/11/15|1|1 A, 8/20 us
vclamp_8_20us_V|2|/14/20|1|3 A, 8/20 us
cj_pF|2|/0.43/0.7|1|0 V, 1 MHz
ipp_A|1|//3.0|1|8/20 us, 25 C
pd_W|1|//300|1e-3|recommended minimum pads on FR-4, 25 C
theta_ja_K_W|1|/400/|1|
esd_contact_kV|1|20//|1|IEC 61000-4-2'''+_ON(),tlp=(3,3,TLP+', cathode to anode, typical'),tln=(3,4,TLP+', anode to cathode, typical'),cj=(3,1,0,'typical, Figure 2'),
    gaps=dict(ppk_W='No pulse power rating.'),notes=[_DISC],family='onsemi ESD7371, ultra low capacitance ESD protection diode')
_73('ESD7371HT1G',package='SOD323ON',what='one-line 0.43 pF 5.3 V ESD protection diode for antennas in SOD-323')
_73('ESD7371P2T5G',package='SOD923',what='one-line 0.43 pF 5.3 V ESD protection diode for antennas in SOD-923')
own('onsemi','esd7551','ESD7551/D, February 2024, Rev. 4',net=both(),package='X2DFN2',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|5.0/6.0/7.5|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//50|1e-3|3.3 V; typical below 1 nA
rdyn_ohm|2|/0.55/|1|TLP
vclamp_8_20us_1A_V|2|//10|1|1 A, 8/20 us
vclamp_8_20us_V|2|//13|1|3 A, 8/20 us
cj_pF|2|/0.25/0.35|1|0 V, 1 MHz
cj_1GHz_pF|2|/0.22/0.35|1|0 V, 1 GHz
pd_W|1|//250|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|FR-5 board 1.0 x 0.75 in
esd_contact_kV|1|25//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|25//|1|IEC 61000-4-2 air discharge'''+_ON(),tlp=(3,4,TLP+', either polarity, typical'),cj=(3,1,0,'typical, Figure 2'),
    gaps=dict(ipp_A='No surge rating; the clamping voltage is given up to 3 A.',ppk_W='No pulse power rating.'),family='onsemi ESD7551, bidirectional ultra low capacitance ESD protection diode')('ESD7551N2T5G',what='one-line 0.25 pF 3.3 V bidirectional ESD protector for antennas in 0402')
own('onsemi','esd8011','ESD8011/D, June 2025, Rev. 8',net=both(),package='X3DFN2',rows='''vrwm_V|2|//5.5|1|either polarity
vbr_V|2|6.5/7.3/|1|1 mA, before the snapback
vbr_at_mA|2|/1/|1|
vhold_V|2|/2.05/|1|after the snapback
ihold_A|2|/17/|1e-3|holding current
ir_uA|2|//1.0|1|5.5 V
rdyn_ohm|2|/1.0/|1|either polarity, TLP
cj_pF|2|/0.10/0.20|1|0 V, 1 MHz
ipp_A|1|//3.6|1|8/20 us, 25 C
ppk_W|1|//34|1|8/20 us, 25 C
esd_contact_kV|1|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|20//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,TLP+', either polarity, typical','typ',(8,'10.1'),(16,'17.2')],tlp=(4,0,TLP+', either polarity, typical'),
    gaps=dict(cj_vs_vr='The sheet has no figure of capacitance against voltage.'),notes=[_hold('2.05','17')],family='onsemi ESD8011, bidirectional snapback ESD protection diode')('ESD8011MUT5G',what='one-line 0.1 pF 5.5 V bidirectional snapback ESD protector in 0201')
_845 = own('onsemi','esd8451','ESD8451/D, February 2024, Rev. 9',net=both(),rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|5.5/7.9/8.3|1|1 mA, before the snapback
vbr_at_mA|2|/1/|1|
vhold_V|2|/2.05/|1|after the snapback
ihold_A|2|/17/|1e-3|holding current
ir_uA|2|//500|1e-3|3.3 V
rdyn_ohm|2|/{r}/|1|either polarity, TLP
vclamp_8_20us_V|2|//{vs}|1|{i} A, 8/20 us
cj_pF|2|/0.20/0.30|1|0 V, 1 MHz
cj_2p5GHz_pF|2|/0.19/0.25|1|0 V, 2.5 GHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),gaps=dict(ipp_A='No surge rating; the clamping voltage is given at one current.',ppk_W='No pulse power rating.'),notes=[_hold('2.05','17')],family='onsemi ESD8451, bidirectional snapback ESD protection diode')
_845('ESD8451MUT5G',package='X3DFN2',what='one-line 0.2 pF 3.3 V bidirectional snapback ESD protector in 0201',col=dict(r='1.0',vs='13.7',i='3.7'),clamp=[2,TLP+', either polarity, typical','typ',(8,'11.0'),(16,'19.0')],tlp=(5,0,TLP+', either polarity, typical, Figure 11'),cj=(4,0,0,'typical, Figure 5'))
_845('ESD8451N2T5G',package='XDFN2S',what='one-line 0.2 pF 3.3 V bidirectional snapback ESD protector in SOD-882',col=dict(r='0.84',vs='17.0',i='5.0'),clamp=[2,TLP+', either polarity, typical','typ',(8,'9.0'),(16,'16.0')],tlp=(5,1,TLP+', either polarity, typical, Figure 12'),cj=(4,1,0,'typical, Figure 6'))
own('onsemi','esdl1531','ESDL1531/D, October 2024, Rev. 2',net=both(),package='X4DFN2',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|5.5//8.6|1|1 mA, before the snapback
vbr_at_mA|2|/1/|1|
vhold_V|2|/2.1/|1|after the snapback
ihold_A|2|/17/|1e-3|holding current
ir_uA|2|//1.0|1|3.3 V
rdyn_ohm|2|/0.46/|1|I/O to GND
vclamp_8_20us_V|2|/5.6/6.5|1|5.7 A, 8/20 us
cj_pF|2|/0.15/0.3|1|0 V, 1 MHz
ipp_A|2|5.7/7.5/|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,TLP+', either polarity, typical','typ',(8,'6.5'),(16,'10.2')],tlp=(4,0,TLP+', either polarity, typical, Figure 3'),
    gaps=dict(ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no figure of capacitance against voltage.'),notes=[_hold('2.1','17'),_DISC],family='onsemi ESDL1531, bidirectional snapback ESD protection diode')('ESDL1531MX4T5G',what='one-line 0.15 pF 3.3 V bidirectional snapback ESD protector in 01005')
own('onsemi','esdm3031','ESDM3031/D, May 2024, Rev. 3',net=both(),package='X3DFN2',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|4.4//6.2|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|3.3 V
rdyn_ohm|2|/0.13/|1|TLP
vclamp_tlp_V|2|/7.2/|1|16 A, 100 ns TLP
cj_pF|2|//20|1|0 V, 1 MHz
ipp_A|2|//11|1|8/20 us; the sheet prints it as the minimum the part takes
pd_W|1|//250|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|FR-5 board 1.0 x 0.75 in
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,SURGE+', either polarity, maxima','max',(5,'6.3'),(10,'8.0')],surge=(3,4,SURGE+', typical, Figure 7'),cj=(3,3,((0,19.32),(.67,18.15),(1.0,17.22),(1.52,16.06),(2.9,14.48)),'typical, Figure 6',1.,'line vertices read from the PDF vectors, axes from the grid; the figure goes on to 5 V, where the model already breaks down'),
    gaps=dict(ppk_W='No pulse power rating.'),notes=[_DISC],family='onsemi ESDM3031, bidirectional ESD protection diode')('ESDM3031MXT5G',what='one-line 20 pF 3.3 V bidirectional ESD and surge protector in 0201')
own('onsemi','nspm0051','NSPM0051/D, February 2025, Rev. 3',net=one(),package='UDFN2S',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|6.0/7.0/9.0|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|5 V
rdyn_ohm|2|/0.04/|1|TLP
cj_pF|2|//16|1|0 V, 1 MHz
ipp_A|1|//70|1|8/20 us, 25 C
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(-65,150),clamp=[2,SURGE+', maxima','max',(1,'7.5'),(35,'9.5'),(70,'11.5')],surge=(3,1,SURGE+', typical, Figure 2'),cj=(3,2,0,'typical, Figure 3'),
    gaps=dict(ppk_W='No pulse power rating.'),notes=[_DISC],family='onsemi NSPM0051, ESD and surge protection diode')('NSPM0051MUT5G',what='one-line 5 V 70 A ESD and surge protection diode in 1.6 x 1.0 mm')
own('onsemi','nspm5131','NSPM5131/D, May 2024, Rev. 3',net=lines('1','5 6 7 8',count=8,nc='2 3 4',names={'1':'VCC (protected supply)'}),package='UDFN6CS',rows='''vrwm_V|2|//13.5|1|
vbr_V|2|13.6/15.5/17.5|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|13.5 V
ipp_A|2|//160|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
topr_max_C|2|-55//125|1|operating temperature range''',clamp=[2,SURGE+', maximum','max',(100,'21.5')],surge=(3,0,SURGE+', typical, Figure 1'),
    gaps=dict(cj_pF='The sheet gives no capacitance.',cj_vs_vr='The sheet gives no capacitance.',rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ppk_W='No pulse power rating.',tj_max_C='Only operating and storage temperatures are given.'),family='onsemi NSPM5131, high voltage supply protection diode')('NSPM5131MUTBG',what='one-line 13.5 V 160 A supply ESD and surge protection diode')
own('onsemi','nsp8814','NSP8814/D, June 2024, Rev. 7',net=lines('2 3 6 7','1 4 5 8'),package='UDFN8CV',rows='''vrwm_V|2|//3.0|1|any I/O to GND
vbr_V|2|3.2/3.5/5.0|1|1 mA, I/O to GND
vbr_at_mA|2|/1/|1|
vf_V|2|0.5/0.85/1.1|1|10 mA, GND to all I/O pins
vf_at_A|2|/10/|1e-3|
ir_uA|2|//0.5|1|3.0 V, I/O to GND
cj_pF|2|//5.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/1.5/2.0|1|I/O to I/O, 0 V, 1 MHz
ipp_A|1|//35|1|8/20 us, 25 C
ipp_10_700us_A|1|//20|1|10/700 us, 25 C
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,SURGE+', I/O to GND, typical','typ',(1,'4.0'),(10,'6.0'),(25,'8.0'),(35,'10')],limit=('35','15'),tlp=(5,0,_ONTLP),tln=(5,1,_NTLP),
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ppk_W='No pulse power rating.'),family='onsemi NSP8814 / NSP8818, low capacitance surge protection arrays')('NSP8814MUTAG',what='four-line 3 V 35 A surge protector for Gigabit Ethernet',cj=(6,1,((0.,3.001),(.5253,3.007),(1.051,3.154),(1.576,3.338),(2.101,3.46),(2.626,3.566),(3.109,5.003)),'I/O to GND, typical, Figure 15',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))

pp.P.update(
 UDFN8CB=package('UDFN-8 3.3 x 1.0 (onsemi CASE 517CB)',[3.3,1.,.55],[[1,-.35,-1.4,.5,.25],*[[n,-.4,(n-4.5)*.4,.4,.25] for n in range(2,9)],[9,.275,.58,.65,.5],[10,.275,-.58,.65,.5]],
    'case outline 517CB "Recommended soldering footprint": pads 0.40 x 0.25 mm (pin 1 0.50 mm), pitch 0.40, facing two pads 0.65 x 0.50 mm, 1.66 mm over both and 1.20 mm over both rows; body nominal, height maximum'),
 UDFN10CY=package('UDFN-10 3.2 x 1.2 (onsemi CASE 517CY)',[3.2,1.2,.55],[*[[n,-.375 if n in (2,5) else -.5,y,.65 if n in (2,5) else .4,.28] for n,y in zip(range(1,7),(-1.3925,-.905,-.4175,.4175,.905,1.3925))],*[[n,.5,y,.4,.28] for n,y in zip(range(7,11),(1.3925,.4175,-.4175,-1.3925))]],
    'case outline 517CY "Recommended soldering footprint": pads 0.40 x 0.28 mm (pins 2 and 5 0.65 mm), inner pads 0.835 mm apart, the others at pitch 0.4875, 1.40 mm over both rows; body nominal, height maximum'),
 UDFN14CN=package('UDFN-14 5.5 x 1.5 (onsemi CASE 517CN)',[5.5,1.5,.55],[*[[n,-.65,(n-6)*.5,.5,.26] for n in range(1,12)],*[[n,.685,y,.43,.26] for n,y in ((12,1.5),(13,0),(14,-1.5))],*[[15+k,0,(k-1)*1.5,.62,.56] for k in range(3)]],
    'case outline 517CN "Recommended soldering footprint": 11 pads 0.50 x 0.26 mm at pitch 0.50; pins 3 and 14, 6 and 13, 9 and 12 are one land each, 1.80 mm long and widened to 0.62 x 0.56 mm in the middle (15 to 17 here); the short tapered necks between the parts are left out; body nominal, height maximum'),
 WLCSP2=package('WLCSP-2 0.6 x 0.3 (onsemi CASE 567AV)',[.6,.3,.3],TWO(.48,.33,.28),'case outline 567AV "Recommended solder footprint": pads 0.33 x 0.28 mm, 0.81 mm over both; body nominal, height maximum'),
 QFN24ON=package('QFN-24 4 x 4 (onsemi CASE 485L)',[4.,4.,1.],[*[[n,-1.875,(n-3.5)*.5,.55,.32] for n in range(1,7)],*[[n,(n-9.5)*.5,1.875,.32,.55] for n in range(7,13)],*[[n,1.875,(15.5-n)*.5,.55,.32] for n in range(13,19)],*[[n,(21.5-n)*.5,-1.875,.32,.55] for n in range(19,25)],[25,0,0,2.9,2.9]],
    'case outline 485L "Recommended soldering footprint": pads 0.55 x 0.32 mm, pitch 0.50, 4.30 mm over both rows, middle pad 2.90 mm square (25 here); body nominal, height maximum'),
)
_EITHER = TLP+', either polarity, typical'
_CAT = TLP+', cathode to anode, typical'
_NOCV = 'The sheet has no figure of capacitance against voltage.'
own('onsemi','esd7361','ESD7361/D, February 2024, Rev. 6',net=one(),package='SOD323ON',rows='''vrwm_V|2|/5/16|1|
vbr_V|2|16.5//|1|1 mA, pin 1 to pin 2
vbr_at_mA|2|/1/|1|
ir_uA|2|/20/1000|1e-3|15 V; at 5 V typically below 1 nA, maximum 1000 nA
rdyn_ohm|2|/0.735/|1|TLP
cj_pF|2|//0.55|1|0 V, 1 MHz
ipp_A|1|//1|1|8/20 us, 25 C, among the features
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,_CAT,'typ',(8,'31'),(16,'34')],
    gaps=dict(ppk_W='No pulse power rating.'),cj=(2,2,0,'typical, Figure 2'),notes=['Figure 11 draws the transmission line pulse curve about 2 V above the table at 8 A and turning back above 15 A; the table is used.'],family='onsemi ESD7361, 16 V low capacitance ESD protection diode')('ESD7361HT1G',what='one-line 0.55 pF 16 V ESD protection diode for wireless charging in SOD-323')
own('onsemi','esd7381','ESD7381/D, April 2024, Rev. 9',net=one(),package='X3DFN2',rows='''vrwm_V|2|//3.3|1|
vbr_V|2|5.0//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//50|1e-3|3.3 V; typical below 1 nA
rdyn_ohm|2|/0.32/|1|TLP
vclamp_8_20us_1A_V|2|//8.0|1|1 A, 8/20 us
vclamp_8_20us_V|2|//10|1|3 A, 8/20 us
cj_pF|2|/0.37/0.55|1|0 V, 1 MHz
cj_1GHz_pF|2|/0.25/0.55|1|0 V, below 1 GHz
pd_W|1|//250|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|FR-5 board 1.0 x 0.75 in
esd_contact_kV|1|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|20//|1|IEC 61000-4-2 air discharge'''+_ON(-40,125),tlp=(3,4,_CAT,((.52,7.64),(1.22,7.98),(1.98,8.31),(3.5,8.81),(5.1,9.29),(8.29,10.2),(11.43,11.06),(16.28,12.31),(21.01,13.66),(28.97,15.91))),tln=(3,5,TLP+', anode to cathode, typical'),cj=(3,1,0,'typical, Figure 4'),
    gaps=dict(ipp_A='No surge rating; the clamping voltage is given up to 3 A.',ppk_W='No pulse power rating.'),notes=['The ESD7382 of its own sheet has the same figures with a stand-off of 5.0 V.'],family='onsemi ESD7381, ultra low capacitance ESD protection diode')('ESD7381MUT5G',what='one-line 0.37 pF 3.3 V ESD protection diode in 0201')
own('onsemi','esd7462','ESD7462/D, August 2023, Rev. 6',net=both(),package='X2DFN2',rows='''vrwm_V|2|//16|1|either polarity
vbr_V|2|16.5/22/28|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//100|1e-3|16 V
rdyn_ohm|2|/1.6/|1|TLP
cj_pF|2|/0.30/0.55|1|0 V, 1 MHz
cj_1GHz_pF|2|/0.25/0.55|1|0 V, below 1 GHz
ipp_A|1|//1|1|8/20 us, among the features
pd_W|1|//300|1e-3|recommended minimum pads on FR-4, 25 C
theta_ja_K_W|1|/400/|1|recommended minimum pads on FR-4
esd_contact_kV|1|18//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|18//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,_EITHER,'typ',(8,'34'),(16,'47')],tlp=(4,4,_EITHER),cj=(3,1,0,'typical, Figure 2'),
    gaps=dict(ppk_W='No pulse power rating.'),family='onsemi ESD7462, 16 V bidirectional ultra low capacitance ESD protection diode')('ESD7462N2T5G',what='one-line 0.3 pF 16 V bidirectional ESD protector for antennas in 0402')
own('onsemi','esd7481','ESD7481/D, February 2024, Rev. 10',net=both(),package='X3DFN2',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|/6.0/|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//50|1e-3|3.3 V; typical below 1 nA
rdyn_ohm|2|/0.60/|1|TLP
vclamp_8_20us_1A_V|2|//10|1|1 A, 8/20 us
vclamp_8_20us_V|2|//12|1|3 A, 8/20 us
cj_pF|2|/0.25/0.40|1|0 V, 1 MHz
cj_1GHz_pF|2|/0.15/0.30|1|0 V, below 1 GHz
pd_W|1|//250|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|FR-5 board 1.0 x 0.75 in
esd_contact_kV|1|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|20//|1|IEC 61000-4-2 air discharge'''+_ON(-40,125),tlp=(3,4,_EITHER),cj=(3,1,0,'typical, Figure 4'),
    gaps=dict(ipp_A='No surge rating; the clamping voltage is given up to 3 A.',ppk_W='No pulse power rating.'),family='onsemi ESD7481, bidirectional ultra low capacitance ESD protection diode')('ESD7481MUT5G',what='one-line 0.25 pF 3.3 V bidirectional ESD protector for antennas in 0201')
own('onsemi','esd7501','ESD7501/D, May 2024, Rev. 2',net=both(na='I/O (pin 1)',nb='I/O or GND (pin 2)'),package='X3DFN2',rows='''vrwm_V|2|//5.0|1|either polarity
vbr_V|2|5.5//|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5 V
rdyn_ohm|2|/0.28/|1|pin 1 to pin 2, TLP
rdyn_negative_ohm|2|/0.42/|1|pin 2 to pin 1, TLP
vclamp_8_20us_0p5A_V|2|/8.4/8.9|1|0.5 A, 8/20 us
vclamp_8_20us_1A_V|2|/9/9.5|1|1.0 A, 8/20 us
vclamp_8_20us_V|2|//11.5|1|2 A, 8/20 us
cj_pF|2|/0.45/0.75|1|0 V, 1 MHz
pd_W|1|//250|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|FR-5 board 1.0 x 0.75 in
esd_contact_kV|1|16//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|16//|1|IEC 61000-4-2 air discharge'''+_ON(),tlp=(3,4,TLP+', pin 1 to pin 2, typical'),cj=(3,1,0,'typical, Figure 4'),
    gaps=dict(ipp_A='No surge rating; the clamping voltage is given up to 2 A.',ppk_W='No pulse power rating.'),notes=[_DISC,'The clamping curve is that of pin 1 to pin 2; the other direction has a dynamic resistance of 0.42 ohm instead of 0.28 ohm (Figure 8).'],family='onsemi ESD7501, bidirectional low capacitance ESD protection diode')('ESD7501MUT5G',what='one-line 0.45 pF 5 V bidirectional ESD protector in 0201')
own('onsemi','esd7504','ESD7504/D, February 2024, Rev. 2',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),package='UDFN10',rows='''vrwm_V|2|//3.3|1|
vbr_V|2|4.0/5.0/|1|1 mA, I/O to GND
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|3.3 V, I/O to GND
cj_pF|2|//0.55|1|I/O to GND, 0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,_ONTLP,'typ',(8,'10.2'),(16,'13.7')],negative=[2,_NTLP,'typ',(8,'4.5'),(16,'8.1')],
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ipp_A='No surge rating.',ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),family='onsemi ESD7504, four-line low capacitance ESD protection array')('ESD7504MUTAG',what='four-line 0.55 pF 3.3 V ESD protector for USB 3.0 and HDMI')
own('onsemi','esd7951s','ESD7951S/D, March 2025, Rev. 6',net=both(),package='SOD923',rows='''vrwm_V|2|//5.0|1|either polarity
vbr_V|2|5.4//|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//1.0|1|5.0 V
cj_pF|2|/0.5/0.9|1|0 V, 1 MHz
pd_W|1|//150|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,SURGE+', maximum; the first point is the minimum breakdown voltage','max',(1,'12.9')],
    gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),notes=[_DISC],family='onsemi ESD7951S, bidirectional ultra low capacitance ESD protection diode')('ESD7951ST5G',what='one-line 0.5 pF 5 V bidirectional ESD protector in SOD-923')
_800 = '''vrwm_V|{p}|//3.3|1|
vbr_V|{p}|5.5/7.0/|1|1 mA, I/O to GND, before the snapback
vbr_at_mA|{p}|/1/|1|
vhold_V|{p}|/1.19/|1|after the snapback
ihold_A|{p}|/25/|1e-3|holding current
ir_uA|{p}|//1.0|1|3.3 V, I/O to GND
rdyn_ohm|{p}|/{r}/|1|I/O to GND, TLP
rdyn_negative_ohm|{p}|/{rn}/|1|GND to I/O, TLP
cj_pF|{p}|{c}|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|{p}|{l}|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125)
own('onsemi','esd8004','ESD8004/D, March 2025, Rev. 8',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),package='UDFN10',rows=_800,col=dict(p=2,r='0.40',rn='0.45',c='/0.30/0.35',l='/0.15/0.20'),clamp=[2,_ONTLP,'typ',(8,'4.9'),(16,'8.0')],negative=[2,_NTLP,'typ',(8,'4.5'),(16,'8.0')],
    tlp=(4,0,_ONTLP),tln=(4,1,_NTLP),cj=(5,0,0,'I/O to GND, 1 MHz, typical, Figure 9'),gaps=dict(ipp_A='No surge rating.',ppk_W='No pulse power rating.'),notes=[_hold('1.19','25'),_DISC],family='onsemi ESD8004, four-line snapback ESD protection array')('ESD8004MUTAG',what='four-line 0.3 pF 3.3 V snapback ESD protector for USB 3.1')
own('onsemi','esd8006','ESD8006/D, February 2024, Rev. 6',net=lines('1 2 4 5 7 8','3 6 9 10'),package='UDFN8CB',rows=_800,col=dict(p=3,r='0.44',rn='0.49',c='//0.32',l='//0.16'),clamp=[3,_ONTLP,'typ',(8,'4.9'),(16,'8.4')],negative=[3,_NTLP,'typ',(8,'5.0'),(16,'9.5')],
    gaps=dict(ipp_A='No surge rating.',ppk_W='No pulse power rating.'),notes=[_hold('1.19','25'),'Only one of the GND pins has to be connected; all are joined inside.'],family='onsemi ESD8006, six-line snapback ESD protection array')('ESD8006MUTAG',what='six-line 0.25 pF 3.3 V snapback ESD protector for USB 3.1 and Thunderbolt',cj=(6,0,((0.,.225),(.25,.21),(1.,.21),(1.5,.26),(2.,.29),(2.5,.31),(3.,.335),(3.5,.35)),'typical, Figure 11',1.,'read by eye from the rendered page, about 0.01 pF'))
own('onsemi','esd8024','ESD8024/D, October 2017, Rev. 2',net=lines(' '.join(map(str,range(1,25))),'25'),package='QFN24ON',rows='''vrwm_V|2|//2.5|1|
vbr_V|2|5.5/7.0/9.0|1|1 mA, each pin to GND, before the snapback
vbr_at_mA|2|/1/|1|
vhold_V|2|1/1.5/|1|after the snapback
ihold_A|2|/50/|1e-3|holding current; the sheet prints it as typical
vf_V|2|0.5/0.85/1.1|1|10 mA, GND to each pin
vf_at_A|2|/10/|1e-3|
ir_uA|2|//0.5|1|2.5 V, each pin to GND
cj_pF|2|//4.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|//2.0|1|I/O to I/O, 0 V, 1 MHz
ipp_A|1|//20|1|8/20 us, 25 C
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,SURGE+', each pin to GND, maxima','max',(1,'4.0'),(10,'7.0'),(15,'8.0')],cj=(3,5,0,'I/O to GND, typical, Figure 7'),uneven=dict(cj_vs_vr='the line dips near 1.6 V and rises again to a small hump near 1.75 V.'),
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ppk_W='No pulse power rating.'),notes=[_hold('1.5','50')],family='onsemi ESD8024, 24-line snapback ESD and surge protection array')('ESD8024MNTAG',what='24-line 2.5 V snapback ESD and surge protector for LVDS panels')
own('onsemi','esd8101','ESD8101/D, March 2025, Rev. 7',net=both(),package='WLCSP2',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|5.5/7.9/8.6|1|1 mA, before the snapback
vbr_at_mA|2|/1/|1|
vhold_V|2|/2.1/|1|after the snapback
ihold_A|2|/17/|1e-3|holding current
ir_uA|2|//1.0|1|3.3 V
rdyn_ohm|2|/0.46/|1|I/O to GND
vclamp_8_20us_V|2|//8.0|1|7.1 A, 8/20 us
cj_pF|2|/0.2/0.4|1|0 V, 1 MHz
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,_EITHER,'typ',(8,'6.5'),(16,'10')],tlp=(4,1,TLP+', either polarity, typical, Figure 8'),cj=(3,1,0,'typical, Figure 2'),
    gaps=dict(ipp_A='No surge rating; the clamping voltage is given at 7.1 A.',ppk_W='No pulse power rating.'),notes=[_hold('2.1','17')],family='onsemi ESD8101 / ESD8111, bidirectional snapback ESD protection diodes')('ESD8111FCT5G',what='one-line 0.2 pF 3.3 V bidirectional snapback ESD protector in a 0201 chip-scale package')
own('onsemi','esd8118','ESD8118/D, November 2017, Rev. 1',net=lines('1 3 4 6 7 8 9 10','2 5'),package='UDFN10CY',rows='''vrwm_V|3|//3.3|1|
vbr_V|3|4.0/5.0/|1|1 mA, I/O to GND
vbr_at_mA|3|/1/|1|
ir_uA|3|//1.0|1|3.3 V, I/O to GND
rdyn_ohm|3|/0.35/|1|I/O to GND, TLP
rdyn_negative_ohm|3|/0.44/|1|GND to I/O, TLP
cj_pF|3|/0.30/0.35|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|3|/0.15/0.20|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[3,_ONTLP,'typ',(8,'8.5'),(16,'11.4')],negative=[3,_NTLP,'typ',(8,'4.5'),(16,'8.0')],tlp=(5,0,_ONTLP),tln=(5,1,_NTLP),cj=(6,1,0,'I/O to GND, typical, Figure 11'),uneven=dict(cj_vs_vr='the line is flat up to about 0.95 V, turns up there and goes on in small steps.'),
    gaps=dict(ipp_A='No surge rating.',ppk_W='No pulse power rating.'),family='onsemi ESD8118, eight-line low capacitance ESD protection array')('ESD8118MUTAG',what='eight-line 0.3 pF 3.3 V ESD protector for HDMI 2.0')
own('onsemi','esd8708','ESD8708/D, February 2024, Rev. 1',net=lines('1 2 4 5 7 8 10 11','3 6 9 12 13 14 15 16 17'),package='UDFN14CN',rows='''vrwm_V|3|//3.3|1|
vbr_V|3|4.0/5.0/6.0|1|1 mA, I/O to GND, before the snapback
vbr_at_mA|3|/1/|1|
vhold_V|3|/1.19/|1|after the snapback
ihold_A|3|/20/|1e-3|holding current
rdyn_ohm|3|/0.25/|1|I/O to GND, TLP
rdyn_negative_ohm|3|/0.31/|1|GND to I/O, TLP
vclamp_8_20us_1p5A_V|3|/2.6/3.2|1|1.5 A, 8/20 us, any I/O to GND
vclamp_8_20us_5A_V|3|/3.9/5.2|1|5 A, 8/20 us, any I/O to GND
vclamp_8_20us_V|3|/4.9/6.8|1|6.5 A, 8/20 us, any I/O to GND
cj_pF|3|/0.34/0.5|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|3|/0.18/0.25|1|I/O to I/O, 0 V, 1 MHz
ipp_A|1|//6.5|1|8/20 us, 25 C, I/O to GND
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[3,_ONTLP,'typ',(8,'4.5'),(16,'6.5')],negative=[3,_NTLP,'typ',(8,'3.8'),(16,'6.3')],tlp=(5,0,_ONTLP),tln=(5,1,_NTLP),
    gaps=dict(ir_uA='The sheet gives no leakage current.',ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),notes=[_hold('1.19','20'),'Only one of the GND pins has to be connected; all are joined inside.'],family='onsemi ESD8708, eight-line snapback ESD and surge protection array')('ESD8708MUTAG',what='eight-line 0.34 pF 3.3 V snapback ESD and surge protector for Gigabit Ethernet')
own('onsemi','esd9101','ESD9101/D, November 2026, Rev. 4',net=one(),package='SOD923',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.3/7.0/8.0|1|1 mA, before the snapback
vbr_at_mA|2|/1/|1|
vhold_V|2|/2.2/|1|after the snapback
ihold_A|2|65/97/|1e-3|holding current
ir_uA|2|//1.0|1|5.0 V
rdyn_ohm|2|/0.30/|1|cathode to anode, TLP
rdyn_negative_ohm|2|/0.38/|1|anode to cathode, TLP
vclamp_8_20us_1A_V|2|/7.7/|1|1 A, 8/20 us, before the part triggers
vclamp_8_20us_3A_V|2|/7.3/|1|3 A, 8/20 us, before the part triggers
vclamp_8_20us_5A_V|2|/3.8/|1|5 A, 8/20 us
vclamp_8_20us_V|2|/5.0/|1|7 A, 8/20 us
cj_pF|2|/0.36/0.50|1|0 V, 1 MHz
cj_2p5GHz_pF|2|/0.36/0.45|1|0 V, 2.5 GHz
esd_contact_kV|1|25//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|25//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,_CAT,'typ',(8,'5.0'),(16,'7.0')],tlp=(4,4,_CAT),tln=(4,5,TLP+', anode to cathode, typical'),cj=(3,1,0,'typical, Figure 2'),
    gaps=dict(ipp_A='No surge rating; the clamping voltage is given up to 7 A.',ppk_W='No pulse power rating.'),notes=[_hold('2.2','97')],family='onsemi ESD9101, snapback (SCR) ESD protection diode')('ESD9101P2T5G',what='one-line 0.36 pF 5 V snapback ESD protection diode in SOD-923')
own('onsemi','esd9p5.0s','ESD9P5.0S/D, February 2024, Rev. 4',net=one(),package='SOD923',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.8//|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
vf_V|2|//1.0|1|10 mA
vf_at_A|2|/10/|1e-3|
ir_uA|2|//1.0|1|5.0 V
cj_pF|2|//1.3|1|0 V, 1 MHz
pd_W|1|//150|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
esd_contact_kV|1|10//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,SURGE+', maximum; the first point is the minimum breakdown voltage','max',(1,'9.8')],
    gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),family='onsemi ESD9P5.0S, low capacitance ESD protection diode')('ESD9P5.0ST5G',what='one-line 1.3 pF 5 V ESD protection diode for USB in SOD-923')
own('onsemi','esd5481','ESD5481/D, February 2024, Rev. 10',net=both(na='I/O (pin 1)',nb='I/O or GND (pin 2)'),package='X3DFN2',rows='''vrwm_V|2|//5.0|1|either polarity
vbr_V|2|5.7//8.0|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5.0 V
rdyn_ohm|2|/0.49/|1|pin 1 to pin 2
rdyn_negative_ohm|2|/0.28/|1|pin 2 to pin 1
vclamp_8_20us_1A_V|2|/9.8/12|1|1 A, 8/20 us
vclamp_8_20us_V|2|/12.4/15|1|2 A, 8/20 us
vclamp_negative_tlp_V|2|/11/13|1|16 A, 100 ns TLP, pin 2 to pin 1
cj_pF|2|/12/15|1|0 V, 1 MHz
ipp_A|2|//2.0|1|8/20 us
pd_W|1|//300|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|FR-5 board 1.0 x 0.75 in
esd_contact_kV|1|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|20//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,TLP+', pin 1 to pin 2, typical','typ',(16,'19.7')],limit=('16','23'),tlp=(4,0,TLP+', pin 1 to pin 2, typical'),
    gaps=dict(ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),notes=['A second row gives a breakdown voltage of 4.5 to 10 V at 5 mA, wider than the 5.7 to 8.0 V at 1 mA.','The clamping curve is that of pin 1 to pin 2; the other direction clamps lower, at 11 V at 16 A.'],family='onsemi ESD5481, bidirectional ESD protection diode')('ESD5481MUT5G',what='one-line 12 pF 5 V bidirectional ESD protector in 0201')
own('onsemi','esd5581','ESD5581/D, July 2024, Rev. 10',net=both(),package='X2DFN2',rows='''vrwm_V|2|//5.0|1|either polarity
vbr_V|2|5.2/6.2/7.5|1|1 mA, either polarity
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|5 V
rdyn_ohm|2|/0.22/|1|TLP
vclamp_8_20us_1A_V|2|//8.0|1|1 A, 8/20 us
vclamp_8_20us_4A_V|2|//10|1|4 A, 8/20 us
vclamp_8_20us_V|2|/10.3/12|1|6 A, 8/20 us
cj_pF|2|//10|1|0 V, 1 MHz
ipp_A|2|//6.0|1|8/20 us; the sheet prints it as the minimum the part takes
pd_W|1|//250|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|FR-5 board 1.0 x 0.75 in
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,_EITHER,'typ',(16,'11')],tlp=(3,3,_EITHER),gaps=dict(ppk_W='No pulse power rating.'),family='onsemi ESD5581, bidirectional ESD protection diode')('ESD5581N2T5G',what='one-line 10 pF 5 V bidirectional ESD protector in 0402',cj=(3,3,((0.,8.45),(.25,8.55),(.5,8.2),(1.,7.6),(2.,6.85),(3.,6.4),(4.,6.05),(4.9,5.82)),'typical, Figure 4, positive side; the negative side mirrors it'))

pp.P.update(
 X3DFN2L=package('X3DFN-2 1.0 x 0.6 (onsemi CASE 514AG)',[1.,.6,.26],TWO(.73,.47,.6),'case outline 514AG "Recommended mounting footprint": pads 0.47 x 0.60 mm, 1.20 mm over both; body nominal, height maximum'),
 X4DFN2L=package('X4DFN-2 0.6 x 0.3 (onsemi CASE 152AX)',[.6,.3,.225],TWO(.39,.26,.27),'case outline 152AX "Recommended mounting footprint": pads 0.26 x 0.27 mm, 0.65 mm over both; body nominal, height maximum'),
)
_MINI = '8/20 us; the sheet prints it as the minimum the part takes'
_ESD30 = '''
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge'''
own('onsemi','esdl4151','ESDL4151/D, October 2024, Rev. 2',net=both(),package='X3DFN2L',rows='''vrwm_V|2|//15|1|either polarity
vbr_V|2|15.5/16.6/19.5|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|15 V
ir_3p3V_uA|2|//0.1|1|3.3 V
rdyn_ohm|2|/0.43/|1|8/20 us pulse
vclamp_8_20us_V|2|/23/26|1|11 A, 8/20 us
cj_pF|2|/0.80/1.0|1|0 V, 1 MHz
ipp_A|2|//11|1|'''+_MINI+_ESD30+_ON(),clamp=[2,_EITHER,'typ',(8,'21.3'),(16,'22.9')],tlp=(3,2,_EITHER),
    gaps=dict(ppk_W='No pulse power rating.',cj_vs_vr='The sheet has capacitance against frequency only.'),notes=[_DISC],family='onsemi ESDL4151, 15 V low capacitance bidirectional ESD and surge protector')('ESDL4151MX4T5G',what='one-line 0.8 pF 15 V bidirectional ESD and surge protector in 0402')
own('onsemi','esdm1031','ESDM1031/D, May 2019, Rev. 0',net=both(),package='X4DFN2',rows='''vrwm_V|3|//3.3|1|either polarity
vbr_V|3|4.6/5.2/6.3|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|/0.005/0.5|1|3.3 V
rdyn_ohm|3|/0.21/|1|TLP
vclamp_8_20us_V|3|/8.6/9.6|1|12 A, 8/20 us
cj_pF|3|/30/33|1|0 V, 1 MHz
ipp_A|3|//12|1|8/20 us; the sheet prints it as the minimum the part takes, 14 A as typical'''+_ESD30.replace('|1|30','|2|30')+_ON(-55,150).replace('|1|-','|2|-'),clamp=[3,_EITHER,'typ',(8,'7.4'),(16,'9.1')],tlp=(4,2,_EITHER),
    gaps=dict(ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),family='onsemi ESDM1031, 3.3 V bidirectional ESD and surge protector')('ESDM1031MX4T5G',what='one-line 30 pF 3.3 V bidirectional ESD and surge protector in 01005')
own('onsemi','esdm1051','ESDM1051/D, January 2024, Rev. 1',net=both(),package='X4DFN2',rows='''vrwm_V|2|//5.5|1|either polarity
vbr_V|2|6.1/6.8/8.2|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|5.5 V
rdyn_ohm|2|/0.11/|1|TLP
vclamp_8_20us_V|2|/8.0/8.8|1|11 A, 8/20 us
cj_pF|2|/22/25|1|0 V, 1 MHz
ipp_A|2|//11|1|8/20 us; the sheet prints it as the minimum the part takes, 13 A as typical'''+_ESD30+_ON(-55,125),clamp=[2,_EITHER,'typ',(8,'7.5'),(16,'8.4')],tlp=(3,2,_EITHER),cj=(4,2,0,'typical, Figure 9'),
    gaps=dict(ppk_W='No pulse power rating.'),family='onsemi ESDM1051, 5.5 V bidirectional ESD and surge protector')('ESDM1051MX4T5G',what='one-line 22 pF 5.5 V bidirectional ESD and surge protector in 01005')
own('onsemi','esdm1131','ESDM1131/D, March 2018, Rev. 1',net=both(),package='X4DFN2',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|4.0/5.0/6.0|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|3.3 V
vclamp_8_20us_V|2|/5.6/|1|4 A, 8/20 us
cj_pF|2|/4.0/|1|0 V, 1 MHz
esd_contact_kV|1|16//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|16//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,_EITHER,'typ',(8,'5.5'),(16,'7.0')],tlp=(4,0,_EITHER),cj=(3,0,((0,4.47),(.5,4.15),(1,3.94),(1.5,3.79),(2,3.67),(2.6,3.56),(3.2,3.48)),'typical, Figure 1'),
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ipp_A='No surge rating; the clamping voltage is given at 4 A.',ppk_W='No pulse power rating.'),family='onsemi ESDM1131, 3.3 V low capacitance bidirectional ESD protector')('ESDM1131MX4T5G',what='one-line 4 pF 3.3 V bidirectional ESD protector in 01005')
own('onsemi','esdm2032','ESDM2032/D, July 2025, Rev. 6',net=both(),package='X4DFN2L',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|3.7//6.7|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//500|1e-3|3.3 V
rdyn_ohm|2|/0.05/|1|TLP
vclamp_8_20us_V|2|/6.3/8.2|1|14 A, 8/20 us
cj_pF|2|/18/23|1|0 V, 1 MHz
ipp_A|2|//14|1|'''+_MINI+_ESD30+_ON(),clamp=[2,_EITHER,'typ',(8,'4.8'),(16,'5.2')],tlp=(3,0,_EITHER),cj=(3,5,((0,18.0),(.563,18.0),(1.125,16.65),(1.69,15.7),(2.25,15.0),(2.81,14.5),(3.3,14.2)),'typical, Figure 8'),
    gaps=dict(ppk_W='No pulse power rating.'),family='onsemi ESDM2032, 3.3 V bidirectional ESD and surge protector')('ESDM2032MX4T5G',what='one-line 18 pF 3.3 V bidirectional ESD and surge protector in 0201')
own('onsemi','esdm3032','ESDM3032/D, May 2024, Rev. 3',net=both(),package='X3DFN2',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|4.1//5.7|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//100|1e-3|3.3 V
rdyn_ohm|2|/0.16/|1|TLP
vclamp_8_20us_V|2|/8.5/9.7|1|7.5 A, 8/20 us
cj_pF|2|/8.5/10|1|0 V, 1 MHz
ipp_A|2|//7.5|1|8/20 us; the sheet prints it as the minimum the part takes, 8.5 A as typical'''+_ESD30+_ON(),clamp=[2,_EITHER,'typ',(8,'7.2')],tlp=(3,0,_EITHER),cj=(3,5,0,'typical, Figure 8'),
    gaps=dict(ppk_W='No pulse power rating.'),notes=[_DISC],family='onsemi ESDM3032, 3.3 V bidirectional ESD and surge protector')('ESDM3032MXT5G',what='one-line 8.5 pF 3.3 V bidirectional ESD and surge protector in 0201')
own('onsemi','esdr0524p','ESDR0524P/D, February 2024, Rev. 6',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),package='UDFN10',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.5//|1|1 mA, I/O to GND
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5 V, I/O to GND
cj_pF|2|/0.5/0.8|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.3/0.4|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|12//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(-55,125),clamp=[2,SURGE+', I/O to GND, maximum; the first point is the minimum breakdown voltage','max',(1,'15')],
    gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),notes=['Figure 1, a picture, shows a typical clamping voltage of about 9.2 V at 0.9 A and 11 V at 1.9 A.'],family='onsemi ESDR0524P, four-line low capacitance ESD protection array')('ESDR0524PMUTAG',what='four-line 0.5 pF 5 V ESD protector for HDMI and USB 3.0')
own('onsemi','esdu3121','ESDU3121/D, February 2024, Rev. 2',net=one(),package='X2DFN2',rows='''vrwm_V|2|//12|1|
vbr_V|2|14.1/15/15.8|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|12 V
rdyn_ohm|2|/0.70/|1|8/20 us pulse
cj_pF|2|/55/|1|0 V, 1 MHz
ipp_A|2|//8.5|1|'''+_MINI+_ESD30+_ON(-65,150),clamp=[2,SURGE+', typical','typ',(8.5,'20.3')],limit=('8.5','22'),surge=(3,3,SURGE+', typical'),
    gaps=dict(ppk_W='No pulse power rating.'),notes=['The 100 ns pulse curve of Figure 6 lies at 21.1 V at 18 A.'],family='onsemi ESDU3121, 12 V ESD and surge protection diode')('ESDU3121MXT5G',what='one-line 12 V ESD and surge protection diode in 0402',cj=(3,4,((0.,50.5),(.25,45.),(.5,41.),(1.,35.7),(2.,30.3),(3.,27.2),(4.,25.),(5.,23.5),(6.,22.3),(8.,20.4),(10.,19.),(12.,18.)),'typical, Figure 5'))
own('onsemi','nspm0101','NSPM0101/D, February 2018, Rev. 3',net=one(),package='UDFN2S',rows='''vrwm_V|2|//10|1|
vbr_V|2|12//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.5|1|10 V
rdyn_ohm|2|/0.05/|1|TLP
cj_pF|2|//400|1|0 V, 1 MHz
ipp_A|1|//60|1|8/20 us, 25 C'''+_ESD30+_ON(-65,150),clamp=[2,SURGE+', maxima','max',(10,'15'),(60,'20')],
    gaps=dict(ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),family='onsemi NSPM0101, 10 V surge protection diode')('NSPM0101MUT5G',what='one-line 60 A 10 V surge protection diode in UDFN2')
own('onsemi','nspm2051','NSPM2051/D, May 2024, Rev. 7',net=one(),package='UDFN2S',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.1//7.0|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|5 V
cj_pF|2|//380|1|0 V, 1 MHz
ipp_A|1|//100|1|8/20 us, 25 C'''+_ESD30+_ON(-65,150),clamp=[2,SURGE+', maxima','max',(40,'7.5'),(80,'9.5'),(100,'10.5')],surge=(3,1,SURGE+', typical'),cj=(3,2,0,'typical, Figure 5'),
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',ppk_W='No pulse power rating.'),notes=[_DISC],family='onsemi NSPM2051, 5 V surge protection diode')('NSPM2051MUT5G',what='one-line 100 A 5 V surge protection diode in UDFN2')
own('onsemi','esdr7534','ESDR7534/D, August 2018, Rev. 5',net=rails('1 3 4 6','2','5',names={'1':'CH1','3':'CH2','4':'CH3','6':'CH4'},rail='VP'),package='SC88',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|6.0/8.0/9.5|1|1 mA
vbr_at_mA|2|/1/|1|
vf_V|2|//1.6|1|100 mA
vf_at_A|2|/100/|1e-3|
ir_uA|2|//3.0|1|5 V
cj_pF|2|/1.3/2.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.7/1.0|1|I/O to I/O, 0 V, 1 MHz, VP floating
ipp_A|1|//10|1|2/10 us, 25 C
ppk_W|1|//300|1|2/10 us; VC x IPP'''+_ESD30+_ON(-55,125),clamp=[2,'2/10 us surge pulse, maximum','max',(10,'30')],tlp=(2,2,'2/10 us surge pulse, typical, Figure 2',((.735,8.13),(2.17,8.3),(3.18,8.42),(7.23,9.67),(10.56,10.59),(13.71,11.5),(16.66,12.45))),
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),family='onsemi ESDR7534, four-line low capacitance ESD and lightning protection array')('ESDR7534W1T2G',what='four-line 1.3 pF 5 V rail-to-rail ESD and lightning protector for LVDS in SC-88',cj=(3,2,((0.,1.196),(.1362,1.22),(.8412,1.219),(1.932,1.24),(3.428,1.325),(4.137,1.387),(4.613,1.43)),'I/O to GND, typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
own('onsemi','esd5484','ESD5484/D, August 2024, Rev. 4',net=both(),package='WLCSP2',rows='''vrwm_V|2|//5.0|1|either polarity
vbr_V|2|6.0//|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//0.1|1|5.0 V
cj_pF|2|/35/45|1|0 V, 1 MHz
pd_W|1|//300|1e-3|FR-5 board 1.0 x 0.75 in, 25 C
theta_ja_K_W|1|/400/|1|FR-5 board 1.0 x 0.75 in'''+_ESD30+_ON(),clamp=[2,SURGE+', maxima','max',(3,'10.3'),(5,'11.3'),(7,'11.5')],
    gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating; the clamping voltage is given up to 7 A.',ppk_W='No pulse power rating.',cj_vs_vr=_NOCV),notes=[_DISC,'Page 1 names pin 1 cathode and pin 2 anode; page 2 draws and calls the part bidirectional.'],family='onsemi ESD5484, bidirectional ESD protection diode')('ESD5484FCT5G',what='one-line 35 pF 5 V bidirectional ESD protector in a 0201 chip-scale package')

# varistors: the class holds them as symmetric clamps; the varistor voltage at 1 mA is their breakdown voltage
_VAR = 'A varistor has no junction: the model of this class draws its clamping curve, but the capacitance of a varistor does not fall with voltage as that of a diode does.'
for _d,_dia,_w,_lead,_pitch,_pg,_rows in (      # value, thickness, offset of the leads across the disc, height, then the table: Vrms, Vdc, V at 1 mA min nom max, class current, clamping voltage, peak current, J, pF
        ('07',9,'0.25',0.6,5,4,(
            ('180',3.4,1.4,11,'11 14 16 18 20 2.5 36 250 0.9 3840'),
            ('330',3.4,1.5,11,'20 26 30 33 36 2.5 65 250 1.7 2640'),
            ('470',3.8,1.9,11,'30 38 42 47 52 2.5 93 250 2.5 1680'),
            ('101',3.6,1.5,11,'60 85 90 100 110 10 165 1200 6.5 600'),
            ('241',3.6,1.9,11,'150 200 216 240 264 10 395 1200 15 252'),
            ('471',5.0,2.9,11,'300 385 423 470 517 10 775 1200 30 126'),
        )),
        ('10',12.5,'0.40',0.8,7.5,4,(
            ('220',3.9,1.6,15.5,'14 18 20 22 24 5 43 500 2.5 6000'),
            ('560',4.3,2.3,15.5,'35 45 50 56 62 5 110 500 7.0 2640'),
            ('201',3.8,1.9,15.5,'130 170 185 200 225 25 340 2500 30 600'),
            ('391',5.0,2.9,15.5,'250 320 351 390 429 25 650 2500 60 312'),
            ('431',5.2,3.1,15.5,'275 350 387 430 473 25 710 2500 65 276'),
            ('471',5.4,3.3,15.5,'300 385 423 470 517 25 775 2500 70 252'),
        )),
        ('14',16.5,'0.60',0.8,7.5,6,(
            ('270',4.2,1.7,20,'17 22 24 27 30 10 53 1000 6.0 9840'),
            ('680',4.4,2.6,20,'40 56 61 68 75 10 135 1000 14.0 6240'),
            ('241',4.0,2.2,20,'150 200 216 240 264 50 395 4500 63.0 996'),
            ('391',5.0,2.9,20,'250 320 351 390 429 50 650 4500 100.0 612'),
            ('471',5.4,3.2,20,'300 385 423 470 517 50 775 4500 125.0 516'),
            ('821',7.3,4.4,22,'510 670 738 820 902 50 1355 4500 157.0 300'),
        )),
        ('20',23,'1.00',1.0,10,6,(
            ('201',4.2,2.2,26,'130 170 185 200 225 100 340 6500 95.0 2400'),
            ('391',5.4,3.1,26,'250 320 351 390 429 100 650 6500 180.0 1200'),
            ('431',5.6,3.3,26,'275 350 387 430 473 100 710 6500 190.0 1116'),
            ('471',5.9,3.4,26,'300 385 423 470 517 100 775 6500 220.0 1020'),
            ('561',6.5,3.9,28,'350 460 504 560 616 100 925 6500 220.0 852'),
            ('102',8.7,4.8,28,'625 825 900 1000 1100 100 1650 6500 310.0 480'),
        )),
    ):
    for _v,_t,_a,_h,_row in _rows:
        _rms,_dc,_lo,_nom,_hi,_i,_vc,_ip,_j,_c = _row.split()
        pp.P[f'MOV{_d}D{_v}'] = package(f'radial disc {int(_d)} mm, straight leads (Bourns MOV-{_d}D)',[_dia,_t,_h],None,f'p. 2 "Straight Leads" and its table: disc diameter {_dia:g} mm, thickness {_t:g} mm, height {_h:g} mm, maxima; leads {_lead:g} mm in diameter, {_pitch:g} mm apart along the disc and {_a:g} mm across it; no hole pattern is printed')
        own('Bourns',f'mov{_d}d',f'MOV-{_d}DxxxK Series, REV. 07/25',dir='bourns',net=both(na='lead 1',nb='lead 2'),
            package=f'MOV{_d}D{_v}',
            rows=f'vrwm_V|1|//{_dc}|1|maximum continuous d.c. voltage\nvrms_V|1|//{_rms}|1|maximum continuous r.m.s. voltage\nvbr_V|1|{_lo}/{_nom}/{_hi}|1|varistor voltage at 1 mA d.c.\nvbr_at_mA|1|/1/|1|\ncj_pF|1|/{_c}/|1|1 kHz\n'
                 f'ipp_A|1|//{_ip}|1|8/20 us, one time\nenergy_J|1|//{_j}|1|maximum energy\npd_W|1|//{_w}|1|rated wattage\ntj_max_C|1|-40//105|1|operating temperature; the sheet gives no junction temperature',
            clamp=[1,SURGE+', maximum at the class current','max',(_i,_vc)],
            gaps=dict(ir_uA='The sheet gives no leakage current at the continuous voltage.',ppk_W='The sheet rates energy and peak current, not pulse power.',rdyn_ohm='Not given.',cj_vs_vr=_NOCV,esd_contact_kV='The sheet gives no ESD rating.'),
            notes=[_VAR,f'Page {_pg} draws the maximum clamping voltage up to the peak current; it was not read, so the curve here ends at the class current.'],
            family=f'Bourns MOV-{_d}DxxxK, {int(_d)} mm metal oxide varistors')(f'MOV-{_d}D{_v}K',what=f'{_nom} V, {_rms} V r.m.s., {int(_d)} mm radial metal oxide varistor')
pp.P.update(
 CG0402=package('0402 (Bourns CG0402MLA)',[1.,.5,.5],TWO(1.19,.51,.61),'p. 3 "Recommended Pad Layout": pads 0.51 x 0.61 mm, 1.70 mm over both; body nominal'),
 CG0603=package('0603 (Bourns CG0603MLA)',[1.6,.8,.8],TWO(1.78,.76,1.02),'p. 3 "Recommended Pad Layout": pads 0.76 x 1.02 mm, 2.54 mm over both; body nominal'),
 CDSOD323=package('SOD-323 (Bourns CDSOD323-TxxC)',[1.75,1.3,1.03],TWO(2.2,.8,.5),'p. 2 "Recommended Footprint": pads 0.80 x 0.50 mm, 1.40 mm between them; body middles'),
)
for _m,_pk,_rms,_dc,_b,_vc,_ip,_j,_c,_i,_pts in (
        ('CG0402MLA-5.5MG','CG0402','4','5.5','8.0//18.0','24','20','0.05','270',0,((.1,12.4),(.5,13.),(1.,13.6),(2.,14.9),(5.,18.1),(10.,22.7),(20.,29.6))),
        ('CG0402MLA-18KG','CG0402','14','18','23.0//33.0','45','20','0.05','85',0,((1.,41.3),(2.,45.5),(5.,54.2),(10.,67.5),(20.,88.2))),
        ('CG0603MLA-5.5ME','CG0603','4','5.5','8.0//18.0','24','30','0.1','270',1,((.1,12.4),(.5,12.7),(1.,13.1),(2.,13.6),(5.,15.5),(10.,17.6),(20.,21.3),(30.,24.8))),
        ('CG0603MLA-18KE','CG0603','14','18','23.0//33.0','54','30','0.1','130',1,((1.,39.),(2.,41.),(5.,46.5),(10.,52.7),(20.,63.8),(30.,74.7)))):
    own('Bourns','mla','ChipGuard MLA Series Varistor ESD Clamp Protectors, REV. P 07/20',dir='bourns',net=both(),package=_pk,rows=f"""vrwm_V|1|//{_dc}|1|maximum continuous d.c. voltage
vrms_V|1|//{_rms}|1|maximum continuous r.m.s. voltage
vbr_V|1|{_b}|1|varistor voltage at 1 mA d.c.
vbr_at_mA|1|/1/|1|
ir_uA|1|//50|1|at the continuous d.c. voltage
cj_pF|1|/{_c}/|1|1 MHz
ipp_A|1|//{_ip}|1|8/20 us
energy_J|1|//{_j}|1|10/1000 us
tj_max_C|1|-55//125|1|operating temperature; the sheet gives no junction temperature""",clamp=[1,SURGE+', maximum','max',(1,_vc)],tlp=(2,_i,'8/20 us surge pulse, the sheet does not say whether typical or maximum',_pts),
        gaps=dict(ppk_W='The sheet rates energy and peak current, not pulse power.',rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr=_NOCV,esd_contact_kV='Only the claim of IEC 61000-4-2, level 4.'),notes=[_VAR],
        family='Bourns ChipGuard MLA, multilayer varistors')(_m,what=f'{_dc} V d.c. multilayer varistor for ESD in {_m[2:6]}')
for _v,_vrw,_b,_c1,_vc,_ip,_ir in (('T03C','3.3','4.0','7.0','19.0','20','5'),('T05C','5.0','6.0','9.8','18.3','17','5'),('T08C','8.0','8.5','13.4','18.5','17','2'),('T12C','12.0','13.3','19.0','28.3','11','1'),('T15C','15.0','16.7','24.0','31.8','10','1'),('T24C','24.0','26.7','43.0','56.0','6','1')):
    own('Bourns','cdsod323-txxc','CDSOD323-TxxC - TVS Diode Array Series, REV. 04/23',dir='bourns',net=both(),package='CDSOD323',rows=f"""vrwm_V|1|//{_vrw}|1|either polarity
vbr_V|1|{_b}//|1|1 mA
vbr_at_mA|1|/1/|1|
ir_uA|1|//{_ir}|1|{_vrw} V
cj_pF|1|/3/|1|0 V, 1 MHz
vclamp_8_20us_1A_V|1|//{_c1}|1|1 A, 8/20 us
ipp_A|1|//{_ip}|1|8/20 us; the current of the typical clamping voltage
ppk_W|1|//350|1|8/20 us
tj_max_C|1|-55//150|1|""",clamp=[1,SURGE+', typical','typ',(_ip,_vc)],
        gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr=_NOCV,esd_contact_kV='Only the claim of 30 kV at most (IEC 61000-4-2) among the features.'),family='Bourns CDSOD323-TxxC, low capacitance bidirectional TVS diodes')(f'CDSOD323-{_v}',what=f'one-line {float(_vrw):g} V, 3 pF bidirectional TVS diode in SOD-323')

# ---- more ProTek series
pp.P.update(
 PT705=package('SC70-5L (ProTek)',[2.025,1.25,1.1],[[1,-.86,-.65,.6,.5],[2,-.86,0,.6,.5],[3,-.86,.65,.6,.5],[4,.86,.65,.6,.5],[5,.86,-.65,.6,.5]],'p. 7 "Pad layout dimensions": pads 0.60 x 0.50 mm, pitch 0.65, rows 1.72 mm apart; body middles, height maximum'),
 PT553=package('SOT-553 (ProTek)',[1.6,1.2,.6],[[1,-.7,-.51,.51,.3],[2,-.7,0,.51,.3],[3,-.7,.51,.51,.3],[4,.7,.51,.51,.3],[5,.7,-.51,.51,.3]],'p. 4 "Pad layout dimensions": pads 0.51 x 0.30 mm, pitch 0.51, rows 1.40 mm apart; body middles, height maximum'),
 PT1608=package('DFN-2 1.6 x 0.8 (ProTek)',[1.6,.8,.56],[[1,-.62,0,.36,.8],[2,.285,0,1.03,.8]],'p. 5 "Pad layout dimensions": pads 0.36 x 0.80 mm and 1.03 x 0.80 mm, 0.21 mm apart; body middles, height maximum','The band is on the side of the small pad, pin 1, the cathode. Top view, y down, origin at the pattern centre.'),
 PT0402D=package('DFN-2-0402 (ProTek)',[1.015,.61,.48],TWO(.914,.559,.762),'p. 5 "Option 1 pad layout dimensions": pads 0.53 to 0.58 mm x 0.74 to 0.79 mm, 1.42 to 1.52 mm over both; body middles, height maximum'),
 PT0201D=package('DFN-2-0201 (ProTek)',[.635,.304,.27],[[1,-.178,0,.254,.254],[2,.178,0,.152,.254]],'p. 4 "Solder pad dimensions", middles: pads 0.254 x 0.254 mm and 0.152 x 0.254 mm, centres 0.356 mm apart; the drawing does not number them, the longer one is 1 here (the part is the same both ways); body nominal, height maximum'),
 PTSMC=package('SMC (DO-214AB, ProTek)',[7.15,6.,2.62],TWO(6.6,2.4,3.3),'p. 4 "Pad layout dimensions": pads 2.40 x 3.30 mm minimum, 4.20 mm between them at most; body middles, height maximum'),
 PTSMA=package('SMA (DO-214AC, ProTek)',[4.4,2.8,2.44],TWO(4.3,2.,1.8),'p. 4 "Pad layout dimensions": pads 2.00 x 1.80 mm minimum, 2.30 mm between them at most; body middles, height maximum',BAND),
)
_protek('psmf','05123.R14 12/15','four-line {v} V, {c} pF ESD protection array in SC70-5','100',package='PT705',net=lines('1 3 4 5','2'),rows='vf_V|2|//1.5|1|1 A, 8/20 us\nvf_at_A|2|/1/|1|\nir_3V_uA|2|//1|1|3 V',family='ProTek PSMF05, four-line ESD protection array')(
    'PSMF05','5.0','6.0',[('1','9.5')],'10','//60',rated=False,tlp=(4,0,SURGE+', typical, Figure 5',((1.,6.6),(2.,7.1),(4.,8.2),(6.,9.25),(8.2,10.4))))
_ms = _protek('msmf','05203.R8 9/12','four-line {v} V, {c} pF ESD protection array in SOT-553','100',package='PT553',net=lines('1 3 4 5','2'),rows='vf_V|2|//1.0|1|10 mA\nvf_at_A|2|/10/|1e-3|',family='ProTek MSMF05 to MSMF24, four-line ESD protection arrays')
for _m,*_r in (('MSMF05','5.0','6.0',[('9.0','12.0')],'1','40'),('MSMF12','12.0','13.3',[('4.2','23.8')],'1','20'),('MSMF24','24.0','26.7',[('1.8','55.5')],'1','10')):
    _ms(_m,*_r,**(dict(tlp=(3,0,SURGE+', typical, Figure 4',((1.,7.6),(2.,8.2),(4.,9.25),(6.,10.3),(8.2,11.4)))) if _m=='MSMF05' else {}))
_protek('pvcom24','05656.R0 4/23','one-line {v} V, 1600 W surge protection diode in DFN1608-2, {c} pF','1600',package='PT1608',net=one(),t='-40//150',rows='esd_contact_kV|2|30//|1|IEC 61000-4-2, air and contact\nesd_air_kV|2|30//|1|IEC 61000-4-2, air and contact',family='ProTek PVCOM24, surge protection diode')(
    'PVCOM24','24.0','26.0',[('37','45')],'200','197.0',tlp=(4,0,SURGE+', typical, Figure 3',((5.5,28.8),(10.,30.7),(20.,34.9),(30.,39.1),(38.,42.4))))
_protek('prsb68c','05224.R18 7/18','one-line {v} V, {c} pF bidirectional ESD protector in 0402','50',package='PT0402D',net=_bi,rows='pd_W|2|//150|1e-3|',tt='',family='ProTek PRSB6.8C, bidirectional ESD protection diode')('PRSB6.8C','4.7','5.7',[('1','13.0'),('3.0','17.5')],'0.5','15',notes=['The leakage current is measured at 3.5 V, not at the stand-off voltage.'])
_protek('p0201d','05316.R8 3/15','one-line {v} V, {c} pF bidirectional ESD protector in 0201','10',package='PT0201D',net=_bi,rows='pd_W|2|//30|1e-3|',tt='',family='ProTek P0201D05C, bidirectional ESD protection diode')('P0201D05C','4.7','5.7',[('1','16.0')],'0.1','5',notes=['The leakage current is measured at 3.5 V, not at the stand-off voltage.'],
    tlp=(3,0,SURGE+', typical, Figure 2',((.1,6.4),(.2,6.8),(.4,7.6),(.6,8.1),(.8,8.5),(1.,8.9))))
_protek('pam01sc7905c','05345.R2 12/12','one-line {v} V, {c} pF bidirectional surge protector in SC-79','200',package='PT79',net=_bi,family='ProTek PAM01SC7905C, ultra low capacitance surge protector, avalanche diode with a series rectifier per direction')('PAM01SC7905C','5.0','6.0',[('10.0','16.0')],'1.0','1.5')
_big = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV=_pesd,cj_pF='The sheet gives no capacitance.',cj_vs_vr='The sheet gives no capacitance.')
for _v,_lo,_hi,_vc in (('30','32.0','37.0','65.0'),('43','47.5','53.0','80.0'),('58','60.0','72.0','100.0'),('76','85.0','95.0','140.0')):
    own('ProTek Devices','psm1k_cc','05663.R1 7/24',dir='protek',net=both(),package='PTSMC',rows=f'vrwm_V|2|//{_v}.0|1|either polarity\nvbr_V|2|{_lo}//{_hi}|1|1 mA\nvbr_at_mA|2|/1/|1|\nir_uA|2|//1|1|{_v} V\nipp_A|2|//1|1e3|8/20 us\npd_W|2|//5.0|1|steady state, leads at 75 C\ntj_max_C|2|-55//150|1|operating temperature',
        clamp=[2,'2 kV combination wave through 2 ohm (1.2/50 us and 8/20 us), maximum; the current is the rated 1 kA','max',(1000,_vc)],gaps=_big|dict(ppk_W='The sheet rates the current, 1 kA, and not the power.'),family='ProTek PSM1KxxCC, 1 kA surge protectors')(f'PSM1K{_v}CC',what=f'{_v} V, 1 kA (8/20 us) bidirectional surge protector in SMC')
for _v,_two,_lo,_hi,_ma,_vc,_ip,_ir in (('5.0',1,'6.40','7.00','10','9.2','65.2','120'),('12',0,'13.30','14.70','1','19.9','30.2','1'),('15',1,'16.70','18.50','1','24.4','24.6','1'),('24',0,'26.70','29.50','1','38.9','15.4','1'),('36',1,'40.00','44.20','1','58.1','10.4','1'),('58',0,'64.40','71.2','1','93.6','6.4','1')):
    own('ProTek Devices','sm6aj','05667.R0 11/24',dir='protek',net=both() if _two else one(),package='PTSMA',rows=f'vrwm_V|2|//{float(_v):.1f}|1|\nvbr_V|2|{_lo}//{_hi}|1|{_ma} mA\nvbr_at_mA|2|/{_ma}/|1|\nir_uA|2|//{_ir}|1|{_v} V\nipp_A|2|//{_ip}|1|{LONG}\nppk_W|2|//600|1|{LONG}, 25 C\npd_W|2|//1.0|1|infinite heat sink, leads at 75 C\ntj_max_C|2|-55//150|1|operating temperature'
        +('' if _two else '\nifsm_A|2|//60|1|8.3 ms half sine wave\nvf_V|2|//5.0|1|50 A; note 3 of the table says below 3.5 V\nvf_at_A|2|/50/|1|'),
        clamp=[2,LONG+', maxima','max',(_ip,_vc)],gaps=_big,family='ProTek SM6AJ, TVS diodes, 600 W 10/1000 us in SMA')(f"SM6AJ{_v}{'C' if _two else ''}A",what=f"{float(_v):g} V 600 W {'bi' if _two else 'uni'}directional TVS diode in SMA")
# SMLJ and SMA6J: the table layout of the other Bourns series; SMA6J has no 8/20 us columns
series('Bourns SMLJ',maker='Bourns',dir='bourns',file='smlj',revision='SMLJ Transient Voltage Suppressor Diode Series, REV. 02/21',page=2,row=_B('SMLJ'),begins=r'SMLJ[\d.]+A\s',pick='5.0 12 24 33 48 58'.split(),watts='3000',package='BOURNS_SMC',
    name=lambda n,two:f"{n}{'C' if two else ''}A-H",double=10,notes=_BN,nocj='The capacitance figure (p. 4) has one line per direction and does not say at which voltage; it is not taken over.',
    common=f'ppk_W|1|3000//|1|{LONG}, 25 C; the sheet prints it as the minimum\npd_W|1|//5.0|1|steady state, leads at 75 C\ntj_max_C|1|-55//150|1|operating temperature range',
    uni='ifsm_A|1|//300|1|8.3 ms half sine wave on rated load\nvf_V|1|//3.5|1|100 A\nvf_at_A|1|/100/|1|',gaps=dict(theta_ja_K_W='The sheet gives no thermal resistance.'))
series('Bourns SMA6J',maker='Bourns',dir='bourns',file='sma6j',revision='SMA6J Transient Voltage Suppressor Diode Series, REV. 7/21',page=2,
    row=r'^\s*(?P<name>SMA6J[\d.]+)A\s+\S+\s+SMA6J[\d.]+CA\s+\S+'+_cols('lo','hi','it','vrm','ir','vc','ipp')+r'\s*$',begins=r'SMA6J[\d.]+A\s+\S+\s+SMA6J',pick='5.0 12 15 24 36 58'.split(),watts='600',package='BOURNS_SMA4',
    name=lambda n,two:f"{n}{'C' if two else ''}A",double=10,notes=_BN[:1],cj=(3,'typical junction capacitance figure'),
    common=f'ppk_W|1|600//|1|{LONG}, 25 C; the sheet prints it as the minimum\ntj_max_C|1|-55//150|1|operating temperature range',
    uni='ifsm_A|1|//40|1|8.3 ms half sine wave on rated load',gaps=dict(theta_ja_K_W='The sheet gives no thermal resistance.',vf_V='The sheet gives no forward voltage.'))
pp.P.update(
 BO_PTVSH=package('DFN 8.0 x 6.0 (Bourns PTVS1-xxxC-H)',[8.,6.,2.5],[[1,-2.87,0,1.19,4.93],[2,.945,0,5.04,4.93]],'p. 4 "Recommended Pad Layout": pads 1.19 x 4.93 mm and 5.04 x 4.93 mm, 0.70 mm apart, 6.93 mm over both; body nominal'),
 BO_DFN6S=package('DFN6 1.2 x 1.0 (Bourns)',[1.2,1.,.5],[*[[n,(n-2)*.4,.4375,.2,.675] for n in (1,2,3)],*[[n,(5-n)*.4,-.4375,.2,.675] for n in (4,5,6)]],'p. 4 "Recommended Footprint": pads 0.20 x 0.675 mm, pitch 0.40, rows 0.875 mm apart, 1.55 mm over both; body nominal, height maximum'),
 **{f'BO_PTVST{k}':package('axial body, leads formed for through holes (Bourns PTVS1-xxxC-TH)',None,None,f'p. 3 "Product Dimensions": 24.15 mm (dimension A), body {d} mm (D), {f} mm (F) and {g} mm (G) at most; no hole pattern is printed') for k,d,f,g in (('066','8.50','7.00','6.00'),('190','8.50','7.00','10.00'),('380','8.00','8.00','14.50'))},
)
_kA = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV='The sheet gives only a human body model class, 3B.',cj_vs_vr='The sheet has no figure of capacitance against voltage.',ppk_W='The sheet rates the current, 1 kA, and not the power.')
for _v,_lo,_mid,_hi,_vc,_c in (('022','24','','27','28','2.0'),('043','48','','53','56','1.0'),('066','72','','80','86','0.7')):
    own('Bourns','ptvs1-xxxc-h','PTVS1-xxxC-H High Current TVS Diodes, REV. 10/26',dir='bourns',net=both(),package='BO_PTVSH',rows=f'vrwm_V|1|//{int(_v)}|1|either polarity\nvbr_V|2|{_lo}//{_hi}|1|10 mA\nvbr_at_mA|2|/10/|1|\nir_uA|2|//10|1|{int(_v)} V; the column does not say typical or maximum\nipp_A|1|//1|1e3|8/20 us\ntj_max_C|1|-55//125|1|operating temperature\ncj_pF|2|/{_c}/|1e3|10 kHz, 1 V RMS\nvbr_tempco_pct_C|2|/0.1/|1|',
        clamp=[2,SURGE+', typical, read when the current peaks','typ',(1000,_vc)],gaps=_kA,family='Bourns PTVS1-xxxC-H, 1 kA surge protectors in DFN')(f'PTVS1-{_v}C-H',what=f'{int(_v)} V, 1 kA (8/20 us) bidirectional surge protector in DFN 8 x 6 mm')
for _v,_lo,_mid,_hi,_vc,_c in (('066','71','75','80','86','0.744'),('190','200','206','222','227','0.274'),('380','401','422','443','520','0.12')):
    own('Bourns','ptvs1-xxxc-th','PTVS1-xxxC-TH High Voltage, High Current TVS Diodes, REV. 10/26',dir='bourns',net=both(),package='BO_PTVST'+_v,rows=f'vrwm_V|1|//{int(_v)}|1|either polarity\nvbr_V|1|{_lo}/{_mid}/{_hi}|1|10 mA\nvbr_at_mA|1|/10/|1|\nir_uA|1|%s|1|{int(_v)} V\nipp_A|1|//1|1e3|8/20 us\ntj_max_C|1|-55//125|1|operating junction temperature\ncj_pF|1|/{_c}/|1e3|10 kHz, 1 V RMS\nvbr_tempco_pct_C|1|/0.1/|1|'%'//10',
        clamp=[1,SURGE+', typical, read when the current peaks','typ',(1000,_vc)],gaps=_kA,family='Bourns PTVS1-xxxC-TH, 1 kA surge protectors for AC and DC power lines')(f'PTVS1-{_v}C-TH',what=f'{int(_v)} V, 1 kA (8/20 us) bidirectional surge protector with leads for through holes')
_bourns('cddfn6-3312p','CDDFN6-3312P','BO_DFN6S',lines('1 2','3',count=6,nc='4 5 6'),'two-line 3.3 V, 0.18 pF ESD protector for HDMI, DisplayPort and USB 3.1 in DFN6','3.3','4.5//','//500','/0.18/0.27','I/O to GND, 1.65 V, 1 MHz',[],_op85,ipp='3',nano='1e-3',esd=('8//','15//'),
    rows='vclamp_tlp_16A_V|1|/13/|1|16 A, 100 ns transmission line pulse; printed as IEC 61000-4-2 +8 kV\nvf_V|1|/0.9/1.1|1|15 mA\nvf_at_A|1|/15/|1e-3|\ncj_line_line_pF|1|/0.04/0.08|1|I/O to I/O, 1.65 V, 1 MHz',cj=(2,0,((0.,.235),(.3,.21),(.6,.191),(1.65,.181),(2.4,.174),(3.,.174)),'I/O to GND, 1 MHz, 25 C, typical',1.,'read by eye from the rendered page, about 0.01 pF'),
    tlp=(2,4,TLP+', typical',((.13,5.24),(1.65,5.93),(3.25,6.54),(6.14,7.9),(8.78,9.11),(11.7,10.6),(16.2,13.2))),
    notes=['Pins 4, 5 and 6 have no connection inside: each line runs through the package.'])
own('onsemi','nup4106','NUP4106/D, October 2024, Rev. 2',net=rails('1 4 6 7','5','2',count=8,names={'2':'REF 1 (supply, joined to 3)','3':'REF 1 (supply, joined to 2)','5':'GND (joined to 8)','8':'GND (joined to 5)'}),package='SO8ON',rows='''vrwm_V|2|//3.3|1|the voltage of the leakage row
vbr_V|2|5.0//|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//5.0|1|3.3 V
cj_pF|2|/8.0/15|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/4.0/|1|I/O to I/O, 0 V, 1 MHz
ppk_W|1|//500|1|8/20 us, pins 2 and 3 to pins 5 and 8
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge'''+_ON(),clamp=[2,SURGE+', maxima','max',(1,'7.0'),(10,'10'),(25,'15')],surge=(2,2,SURGE+', typical'),gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet has no capacitance figure.',ipp_A='Not printed as a rating; the clamping voltage is given up to 25 A.'),
    notes=['The table does not say between which pins the clamping voltage is measured.'],family='onsemi NUP4106, four-line surge protection array')('NUP4106DR2G',what='four-line 3.3 V, 8 pF ESD and lightning protector with supply clamp in SO-8')
_mmqa = own('onsemi','mmqa','MMQA/D, September 2025, Rev. 13',net=lines('1 3 4 6','2 5'),package='SC74ON',rows='''vrwm_V|2|//{v}|1|the voltage VR of the leakage column
vbr_V|2|{b}|1|1 mA, pulse test
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//{ir}|1e-3|{v} V
ipp_A|2|//{i}|1|'''+LONG+'''
ppk_W|2|//24|1|'''+LONG+''', 25 C
theta_ja_K_W|2|/556/|1|FR-5 board
vf_V|2|//0.9|1|10 mA
vf_at_A|2|/10/|1e-3|
tj_max_C|2|-55//150|1|''',gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV='The sheet gives only a human body model class, 3B, above 16 kV.',cj_pF='The table gives limits for one type only; the curve is read from Figure 1.'),
    notes=['The sheet also rates 150 W for the 8/20 us pulse, without a clamping voltage.'],family='onsemi MMQA, four zener-type surge protectors with common anode')
for _m,_v,_b,_ir,_i,_vc,_z,_cc in (('5V6','3.0','5.32/5.6/5.88','2000','3.0','8.0',5.6,(289,215,169)),('6V8','4.3','6.46/6.8/7.14','500','2.45','9.8',6.8,(228,170,121)),('12V','9.1','11.4/12/12.6','75','1.39','17.3',12,(119,79,50)),
        ('20V','15','19/20/21','75','0.84','28.6',20,(73,48,25)),('27V','21','25.7/27/28.4','75','0.615','39',27,(60,37.5,17.5)),('33V','25','31.4/33/34.7','75','0.504','48.6',33,(53,32,14))):
    _mmqa(f'MMQA{_m}T1G',what=f'four-line {_z:g} V, 24 W surge protection array in SC-74',col=dict(v=_v,b=_b,ir=_ir,i=_i),clamp=[2,LONG+', maxima','max',(float(_i),_vc)],
        cj=(3,0,tuple(zip((0.,1.,_z/2),map(float,_cc))),'25 C, typical at this nominal voltage; bias 0 V, 1 V and half the nominal voltage',1.,'read by eye from the rendered page, about 2 pF'))
_mmbz = own('onsemi','mmbz5v6alt1','MMBZ5V6ALT1/D, June 2026, Rev. 22',net=lines('1 2','3'),package='SOT23',rows='''vrwm_V|3|//{v}|1|
vbr_V|3|{b}|1|{it} mA, pulse test
vbr_at_mA|3|/{it}/|1|
ir_uA|3|//{ir}|{iu}|{v} V
ipp_A|3|//{i}|1|'''+LONG+'''
ppk_W|2|//{w}|1|'''+LONG+''', leads at 25 C
theta_ja_K_W|2|/556/|1|FR-5 board
vf_V|3|//0.9|1|10 mA
vf_at_A|3|/10/|1e-3|
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//150|1|''',gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_pF='Not in the table; Figures 3 and 4 give it for the 5.6, 15, 27 and 33 V types.'),
    notes=['Pins 1 and 2 with pin 3 open make one bidirectional protector.'],family='onsemi MMBZxxxALT1G, two zener-type surge protectors with common anode')
for _m,_v,_b,_it,_ir,_iu,_i,_vc,_w,_c in (('5V6','3.0','5.32/5.6/5.88','20','5.0','1','3.0','8.0','24',(2,0)),('6V8','4.5','6.46/6.8/7.14','1.0','0.5','1','2.5','9.6','24',None),('9V1','6.0','8.65/9.1/9.56','1.0','0.3','1','1.7','14','24',None),('12V','8.5','11.40/12/12.60','1.0','200','1e-3','2.35','17','40',None),
        ('15V','12','14.25/15/15.75','1.0','50','1e-3','1.9','21','40',(2,2)),('18V','14.5','17.10/18/18.90','1.0','50','1e-3','1.6','25','40',None),('27V','22','25.65/27/28.35','1.0','50','1e-3','1.0','40','40',(3,0)),('33V','26','31.35/33/34.65','1.0','50','1e-3','0.87','46','40',(3,1))):
    _mmbz(f'MMBZ{_m}ALT1G',what=f'two-line {float(_m.replace("V",".").rstrip(".")):g} V, {_w} W surge protection array in SOT-23',col=dict(v=_v,b=_b,it=_it,ir=_ir,iu=_iu,i=_i,w=_w),clamp=[3,LONG+', maxima','max',(float(_i),_vc)],
        **(dict(cj=(4,*_c,'25 C, typical, one direction, up to 3 V')) if _c else dict(gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_pF='Not in the table, and Figures 3 and 4 do not show this type.',cj_vs_vr='Figures 3 and 4 do not show this type.'))))
_sd = own('onsemi','sd05t1','SD05T1/D, September 2025, Rev. 6',net=one(),package='SOD323ON',rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//{ir}|1|{v} V
ipp_A|2|//{i}|1|8/20 us
ppk_W|2|//350|1|8/20 us, leads at 25 C
theta_ja_K_W|2|/416/|1|FR-4 board, 1 cm2 pad
cj_pF|2|//{c}|1|0 V, 1 MHz
esd_contact_kV|2|8.0//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|15//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//150|1|''',gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),family='onsemi SD05T1 series, one-line ESD and surge protection diodes')
_sd('SD05T1G',what='one-line 5 V, 350 W ESD and surge protection diode in SOD-323',col=dict(v='5.0',b='6.2//7.3',ir='10',i='24',c='350'),clamp=[2,SURGE+', maxima','max',(5,'9.8'),(24,'14.5')],cj=(3,0,0,'25 C, typical'))
_sd('SD12T1G',what='one-line 12 V, 350 W ESD and surge protection diode in SOD-323',col=dict(v='12',b='13.3//15.75',ir='1.0',i='15',c='150'),clamp=[2,SURGE+', maxima','max',(5,'19'),(15,'25')],cj=(3,1,0,'25 C, typical'))
pp.P.update(VI_SMB6T=package('SMB (DO-214AA), Vishay outline',[4.57,3.94,2.44],TWO(3.87,1.72,2.18),'p. 4 "Mounting Pad Layout": pad length 1.52 mm MIN, height 2.18 mm MIN, gap 2.159 mm MAX, 5.59 mm REF over both; body maxima',
    'The layout gives only limits: gap 2.159 mm and 5.59 mm over both give 1.72 mm long pads. '+BAND))
series('Vishay SM6T',maker='Vishay',dir='lcsc',file='C1848771',revision='SM6T Series, Document Number 88385, Revision 20-Jul-2020',page=2,row=r'^\s*(?P<name>SM6T[\dV]+)A\s+\S+\s+\S+'+_cols('lo','hi','it','vrm','ir','vc','ipp','vs','ips')+r'\s+[\d.]+\s*$',begins=r'SM6T[\dV]+A\s',
    stem=r'^SM6T(.*)$',pick='6V8 12 15 24 33 68'.split(),watts='600',package='VI_SMB6T',name=lambda n,two:f"{n}{'C' if two else ''}A-E3/52",double=10,notes=[_TBL],
    drawn=dict(page=3,axis='vrm',name='Fig. 4 typical junction capacitance',unc='vector path read from the PDF, straight in log-log between the vertices, about 3 %',
        uni=(((5.105,5841),(20.12,1943),(162.1,351.3)),((4.956,2925),(8.136,1802),(12.69,1167),(19.12,779.8),(28.32,528.1),(41.97,355.7),(63.26,234),(98.7,147.6),(162.1,87.6))),
        bi=(((4.857,2699),(7.449,1590),(11.92,948.7),(19.53,580.5),(32.08,368.5),(51.83,245.5),(80.73,173.8),(162.1,109.3)),((4.788,2122),(7.356,1214),(11.41,714.2),(17.83,434.2),(27.93,273.8),(43.75,179.8),(68.27,123.5),(105.8,89.16),(162.1,67.87)))),
    common=f'ppk_W|1|//600|1|{LONG}, 25 C\npd_W|1|//5.0|1|infinite heat sink at 50 C\ntj_max_C|1|-65//150|1|operating junction temperature range\ntheta_ja_K_W|2|/100/|1|minimum pad layout',
    uni='ifsm_A|1|//100|1|10 ms half sine wave',gaps=dict(vf_V='The sheet gives no forward voltage.'))
# Found through the category pages of LCSC
pp.P.update(
 SEM_SC75=package('SC-75 (SOT-523, Semtech)',[1.6,.8,.9],pp.SOT23(1.4,1.,.8,.4),'p. 6 "Land Pattern": pads 0.80 x 0.40 mm, 0.50 mm to the centre line, rows 1.40 mm apart, 2.20 mm over both; '+_OUT),
 DI1006=package('X1-DFN1006-2 (Diodes Incorporated)',[1.,.6,.53],TWO(.7,.4,.7),'p. 4 "Suggested Pad Layout": pads 0.40 x 0.70 mm, centres 0.70 mm apart, 1.10 mm over both; body typical, height maximum'),
 ST23CAN=package('SOT23-3L (ST, ESDCANxx-2BLY)',[2.9,1.475,1.25],pp.SOT23(2.09,1.9,1.01,.53),'p. 9 Figure 17 footprint: pads 1.01 x 0.53 mm, 0.95 mm to the centre line, 3.10 mm over both rows; p. 8 body middles, height maximum'),
 ST23L=package('SOT23 (ST, ESDAxxL)',[2.895,1.4,1.4],pp.SOT23(2.35,1.9,1.1,.9),'p. 6 "Foot print": pads 1.1 x 0.9 mm, 0.95 mm to the centre line, rows 2.35 mm apart; body middles, height maximum'),
 ST323W=package('SOT323-3L (ST)',[2.,1.25,1.1],pp.SOT23(1.95,1.3,.95,.5),'p. 7 Figure 12 footprint: pads 0.95 x 0.50 mm, 0.80 mm between two of them, 2.9 mm over both rows; body typical, height maximum'),
 ST323W5=package('SOT323-5L (ST)',[2.,1.25,1.1],[[1,-.95,-.65,1.,.35],[2,-.95,0,1.,.35],[3,-.95,.65,1.,.35],[4,.95,.65,1.,.35],[5,.95,-.65,1.,.35]],'p. 8 Figure 13 footprint: pads 1.0 x 0.35 mm, 0.3 mm between them, 2.9 mm over both rows; body middles, height maximum'),
 ST323W6=package('SOT323-6L (ST)',[2.,1.25,1.1],pp.SIX(1.85,.65,1.05,.4),'p. 9 Figure 14 footprint: pads 1.05 x 0.40 mm, pitch 0.65, 2.9 mm over both rows; body middles, height maximum'),
)
own('Semtech','C117553','RClamp0502BA, Rev 4.0, 6/6/2017',lcsc=True,package='SEM_SC75',net=lines('1 2','3'),rows='''vrwm_V|2|//5|1|pin 1 or pin 2 to pin 3, and between pins 1 and 2
vbr_V|2|6//|1|1 mA, pin 1 or pin 2 to pin 3
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|5 V
cj_pF|2|//1.2|1|pin 1 or pin 2 to pin 3, 0 V, 1 MHz
cj_line_line_pF|2|/0.5/0.9|1|pin 1 to pin 2, 0 V, 1 MHz
ipp_A|2|//5|1|8/20 us
ppk_W|2|//125|1|8/20 us
esd_contact_kV|2|12//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|18//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//125|1|printed as operating temperature, symbol TJ''',gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),notes=['One line with half the capacitance goes between pins 1 and 2 with pin 3 open.'],family='Semtech RClamp0502BA')('RCLAMP0502BATCT',
    what='two-line 5 V, 1.2 pF (maximum) ESD and surge protector in SC-75',clamp=[2,SURGE+', pin 1 or pin 2 to pin 3, maxima','max',(1.,'15'),(5.,'22')],tlp=(3,3,TLP+', typical',((4.13,12.06),(9.08,14.39),(13.96,16.66),(18.92,18.77),(23.79,20.91))),cj=(4,0,0,'pin 1 or pin 2 to pin 3, typical'))
own('Diodes Incorporated','C443643','DS38722 Rev. 2-2, November 2019',lcsc=True,package='DI1006',net=_bi,rows='''vrwm_V|2|//5.5|1|
vbr_V|2|6//9|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//200|1e-3|5 V
rdyn_ohm|2|/0.2/|1|TLP, 10 A, 100 ns
cj_pF|2|/85/|1|0 V, 1 MHz
ipp_A|2|//30|1|8/20 us
ppk_W|2|//375|1|8/20 us
theta_ja_K_W|2|/500/|1|FR-4 board, suggested pad layout
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|30//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-65//150|1|operating and storage''',gaps=dict(cj_vs_vr=_NOCV),notes=['The TLP figure draws both directions, up to 1 V apart; the curve here is from pin 1 to pin 2.'],family='Diodes Incorporated D5V0H1B2LP')('D5V0H1B2LP-7B',what='one-line 5.5 V, 85 pF, 30 A bidirectional surge protector in DFN1006-2',
    clamp=[2,SURGE+', maxima','max',(1.,'9.0'),(30.,'12.5')],tlp=(3,3,TLP+', typical, pin 1 to pin 2',((1.85,6.616),(10.43,7.984),(20.83,9.648),(32.,11.34))))
_canl = own('ST','C1976606','DS11111 - Rev 3, April 2019',lcsc=True,package='ST23CAN',net=lines('1 2','3','bidirectional'),family='ST ESDCANxx-2BLY, automotive dual-line bidirectional TVS for CAN',rows='''vrwm_V|3|//{v}|1|
vbr_V|3|{lo}//{hi}|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|//{i}|1|{v} V
cj_pF|3|{c}|1|0 V, 1 MHz
ipp_A|2|//{ipp}|1|8/20 us
tj_max_C|2|-40//150|1|operating junction temperature
esd_contact_kV|2|{e}//|1|ISO 10605, 330 pF, 330 ohm, contact discharge''',gaps=dict(ppk_W='The features say up to 230 W (8/20 us) for the series; no value per type.',rdyn_ohm='Not in the table; the TLP figure 14 draws it.'))
for _m,_v,_lo,_hi,_i,_vc,_c,_ipp,_e,_pts,_cv in (
        ('24','24','27','32','0.1',(5,'43'),'//30','5.5','30',((.1,29.4),(.439,30.54),(1.161,32.45),(2.613,35.7),(4.865,40.62)),((0.,24.1),(2.6,18.3),(6.63,15.1),(11.1,13.3),(15.5,12.2),(24.,10.9))),
        ('01','24','25','30','0.1',(5,'40'),'//30','5.5','30',((.101,27.17),(.61,27.74),(.918,28.69),(2.353,30.95),(3.965,33.47)),((0.,26.),(5.,17.3),(10.,14.9),(24.,11.9))),
        ('04','25.5','27.5','30.7','0.05',(3,'43'),'/17/19','3.7','30',((.1,29.91),(.408,31.27),(1.298,33.97),(1.952,35.74),(3.677,41.09)),((0.,16.4),(1.66,14.1),(6.45,10.6),(11.1,9.29),(15.9,8.45),(25.5,7.5))),
        ('06','35','38','42.2','0.1',(3,'59'),'/13/15','3','22',((.1,40.4),(.53,42.5),(1.,45.),(2.,50.),(3.4,57.)),((0.,12.9),(4.3,9.32),(11.3,7.38),(17.8,6.54),(24.1,6.01),(35.,5.4)))):
    _canl(f'ESDCAN{_m}-2BLY',what=f'two-line {_v} V bidirectional CAN bus TVS in SOT23-3L',col=dict(v=_v,lo=_lo,hi=_hi,i=_i,c=_c,ipp=_ipp,e=_e),clamp=[3,SURGE+', maximum','max',_vc],tlp=(4,3,SURGE+', typical',_pts),
        cj=(5,1,_cv,'1 MHz, 30 mV rms, typical; log scale',1.,'read from the figure, about 5 %'))
_RECT = '2.5 us rectangular pulse, 25 C'
_esdw = own('ST','C48677','ESDAxxxWx, Rev 2, August 2005',lcsc=True,rows='''vrwm_V|3|//{v}|1|
vbr_V|3|{b}|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|//1|1|{v} V
rdyn_ohm|3|/{r}/|1|15 A, 2.5 us rectangular pulse
cj_pF|3|/{c}/|1|0 V
vf_V|3|//{vf}|1|{i} mA
vf_at_A|3|/{i}/|1e-3|
ppk_W|2|//{w}|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 level 4, contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 level 4, air discharge
tj_max_C|2|//125|1|junction temperature''',gaps=dict(ipp_A='The ratings have a pulse power and no pulse current.'),notes=['The sheet prints no clamping voltage in the table; the curve is Figure 4 or 5, up to 40 A in 2.5 us.'],family='ST ESDAxxxWx, unidirectional ESD protection arrays in SOT323')
for _m,_v,_b,_r,_c,_vf,_i,_w,_pk,_n,_l,_f,_pts,_cv in (
        ('ESDA25W','24','25//30','1.1','65','1.2','10','400','ST323W',lines('1 2','3'),'two-line',(4,1),((2.,29.7),(6.,34.1),(10.,38.5),(40.,71.5)),((1.04,42.4),(1.8,37.1),(2.9,32.8),(4.49,29.1),(6.71,26.1),(9.72,23.4),(13.7,21.),(18.7,18.7),(24.,16.6))),
        ('ESDA25W5','24','25//30','1.9','30','1.2','10','150','ST323W5',lines('1 3 4 5','2'),'four-line',(4,1),((1.6,28.94),(2.94,32.33),(6.2,39.8),(10.64,48.26),(15.48,56.95),(19.94,65.14)),((.97,20.),(3.36,14.6),(6.36,11.6),(9.82,10.3),(13.7,9.89),(19.5,9.43),(24.,8.8))),
        ('ESDA6V1W5','3','6.1//7.2','0.35','90','1.25','200','150','ST323W5',lines('1 3 4 5','2'),'four-line',(4,2),((1.,7.5),(3.4,8.6),(10.,10.7),(20.,13.1),(40.,18.3)),((.5,75.),(1.,68.),(1.5,62.),(2.,57.),(3.,52.))),
        ('ESDA6V1-5W6','3','6.1//7.2','0.61','50','1.25','200','100','ST323W6',lines('1 3 4 5 6','2'),'five-line',(4,2),((1.,7.5),(2.,8.35),(5.,10.5),(10.,13.45),(20.,18.9)),((.5,45.),(1.,36.),(2.,32.),(3.,28.5)))):
    _esdw(_m,package=_pk,net=_n,what=f'{_l} {_b.split("//")[0]} V, {_c} pF unidirectional ESD protection array in SOT323',col=dict(v=_v,b=_b,r=_r,c=_c,vf=_vf,i=_i,w=_w),tlp=(*_f,_RECT,_pts),cj=(4 if _v=='24' else 5,3,_cv,'1 MHz, 30 mV rms, 25 C, typical',1.,'read from the figure, about 4 %'))
_esdl = own('ST','C10653','ESDAxxL, March 2000, Ed: 4A',lcsc=True,package='ST23L',net=lines('1 2','3'),rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//{ir}|1|{v} V
rdyn_ohm|2|/{r}/|1e-3|15 A, 2.5 us rectangular pulse
cj_pF|2|/{c}/|1|0 V
vf_V|2|//{vf}|1|{i} mA
vf_at_A|2|/{i}/|1e-3|
ppk_W|2|//300|1|8/20 us
esd_contact_kV|2|9//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|16//|1|IEC 61000-4-2 air discharge
tj_max_C|2|//150|1|junction temperature''',gaps=dict(ipp_A='The ratings have a pulse power and no pulse current.'),notes=['The sheet prints no clamping voltage in the table; the curve is Figure 3, up to 40 A in 2.5 us.','Pins 1 and 2 with pin 3 open make one bidirectional protector (p. 1).'],family='ST ESDAxxL, two-line unidirectional ESD protection arrays')
for _m,_v,_b,_ir,_r,_c,_vf,_i,_pts,_cv in (('5V3','3','5.3//5.9','2','280','220','1.25','200',((2.,6.156),(6.,7.273),(10.,8.391),(40.,16.79)),((1.,164.),(3.,128.))),('6V1','5.25','6.1//7.2','20','350','140','1.25','200',((2.,6.791),(6.,8.199),(10.,9.596),(40.,20.1)),((1.,107.),(5.25,70.))),
        ('14V2','12','14.2//15.8','5','650','90','1.25','200',((2.,16.29),(6.,18.89),(10.,21.49),(40.,40.99)),((1.,63.),(12.,34.7))),('25','24','25//30','1','1000','50','1.2','10',((2.,29.5),(6.,33.5),(10.,37.5),(40.,67.5)),((1.,34.),(24.,13.9)))):
    _esdl(f'ESDA{_m}L',what=f'two-line {_b.split("//")[0]} V, {_c} pF unidirectional ESD protection array in SOT-23',col=dict(v=_v,b=_b,ir=_ir,r=_r,c=_c,vf=_vf,i=_i),tlp=(4,2,_RECT,_pts),cj=(4,3,_cv,'1 MHz, 30 mV, 25 C, typical; the ends of a straight line in log-log',1.,'read by eye from the rendered page, about 4 %'))
# Vishay power protectors beyond SMAJ/SMBJ
pp.P.update(
 VI_SMF=package('SMF (DO-219AB, Vishay)',[2.8,1.8,1.08],TWO(2.9,1.3,1.4),'p. 5 "foot print recommendation": pads 1.3 x 1.4 mm, centres 2.9 mm apart; body middles, height maximum',BAND),
 VI_MSMP=package('MicroSMP (DO-219AD, Vishay)',[2.2,1.3,.73],[[1,-1.25,0,.8,.8],[2,.65,0,2.,1.1]],'p. 4 "Mounting Pad Layout": pads 0.80 x 0.80 and 2.00 x 1.10 mm, 0.50 mm between them; body middles, height maximum','Pin 1 is the cathode, the small terminal at the band; the large pad is the anode.'),
 VI_DO218=package('DO-218AB (Vishay)',[13.5,8.5,5.],[[1,6.55,0,2.,2.7],[2,-3.05,0,9.,10.]],'p. 4 "Mounting Pad Layout": heatsink pad 8.7-9.3 x 9.5-10.5 mm, lead pad 1.7-2.3 x 2.4-3.0 mm, 14.8-15.4 mm over both; middles; body middles, height maximum','Pin 1 is the lead (cathode), pin 2 the metal heatsink (anode).'),
)
_vsmf = own('Vishay','C1973422','SMF5V0A to SMF58A, Rev. 2.1, 09-Mar-2021, Document Number 85881',lcsc=True,package='VI_SMF',net=one(),rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|{it} mA, 5 ms pulse
vbr_at_mA|2|/{it}/|1|
ir_uA|2|//{ir}|1|{v} V
ipp_A|2|//{i}|1|10/1000 us pulse
cj_pF|2|/{c}/|1|0 V, 1 MHz
vf_V|2|//2.5|1|50 A, 400 us
vf_at_A|2|/50/|1|
ppk_W|2|//200|1|10/1000 us pulse; 1000 W for 8/20 us
ifsm_A|2|//50|1|8.3 ms half sine wave
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|30//|1|IEC 61000-4-2 air discharge
theta_ja_K_W|2|/180/|1|epoxy glass board, 3 x 3 mm copper pads
tj_max_C|2|//175|1|junction temperature''',gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),family='Vishay SMF, 200 W unidirectional TVS diodes')
for _v,_n,_b,_it,_ir,_i,_vc,_c,_cv in (('5V0','5','6.40//7.1','10','5','21.7','9.2','1120',(4,1,((.01,1122),(.1,1075),(.45,950),(1.,840),(2.,700),(5.,540)))),('12','12','13.3//14.7','1','0.1','10.1','19.9','483',(4,0,((.01,483),(.1,463),(1.,354),(3.,276),(12.,179)))),
        ('24','24','26.7//29.6','1','0.1','5.1','38.9','244',(3,5,1)),('33','33','36.7//40.6','1','0.1','3.8','53.3','198',(3,5,5)),('58','58','64.4//70.8','1','0.1','2.1','95','144',(3,4,((.01,143),(.1,137),(1.,101),(10.,48),(40.,27.5))))):
    _vsmf(f'SMF{_v}A-E3-08',what=f'{_n} V, 200 W unidirectional TVS diode in SMF',col=dict(v=_n,b=_b,it=_it,ir=_ir,i=_i,c=_c),clamp=[2,LONG+', maximum','max',(float(_i),_vc)],cj=(*_cv,'1 MHz, typical',1.,'read from the figure, about 3 %'))
own('Vishay','C82082','SMBJ3V3, Revision: 13-Dec-13, Document Number 88940',lcsc=True,package='VI_SMB6T',net=one(),rows='''vrwm_V|1|//3.3|1|
pd_W|1|//5|1|infinite heatsink at 75 C
vbr_V|1|4.1//|1|1 mA
vbr_at_mA|1|/1/|1|
ir_uA|1|//200|1|3.3 V
ipp_A|1|//50|1|10/1000 us pulse
vclamp_8_20us_V|1|//10.3|1|200 A, 8/20 us pulse
ipp_8_20us_A|1|//200|1|8/20 us pulse
cj_pF|1|/5200/|1|0 V, 1 MHz
ppk_W|1|//600|1|10/1000 us pulse
ifsm_A|1|//60|1|8.3 ms half sine wave
tj_max_C|1|-65//175|1|operating junction and storage temperature
theta_ja_K_W|2|/100/|1|recommended pad layout''',gaps=dict(vf_V='The sheet gives no forward voltage in its tables.',esd_contact_kV='The sheet gives no ESD rating.',rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),family='Vishay SMBJ3V3')('SMBJ3V3-E3/52',what='3.3 V, 600 W unidirectional TVS diode in SMB',
    clamp=[1,LONG+', maximum','max',(50.,'7.3')],tlp=(2,3,LONG+', 25 C',((.1,6.26),(1.,6.43),(15.,6.8),(50.,7.3))),cj=(3,0,((0.,5200),(.5,4240),(1.,3680),(1.5,3340),(2.,3100),(2.5,2930),(3.3,2710)),'typical'))
_msp = lambda f,rev,fam:own('Vishay',f,rev,lcsc=True,package='VI_MSMP',net=one(),rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|{it} mA
vbr_at_mA|2|/{it}/|1|
ir_uA|2|//{ir}|1|{v} V
ipp_A|2|//{i}|1|10/1000 us pulse
rdyn_ohm|2|/{r}/|1|10/1000 us pulse
vclamp_8_20us_V|2|//{vs}|1|{s} A, 8/20 us pulse
ipp_8_20us_A|2|//{s}|1|8/20 us pulse
ppk_W|1|//150|1|10/1000 us pulse
esd_contact_kV|1|8//|1|contact discharge
esd_air_kV|1|15//|1|air discharge
tj_max_C|1|-55//150|1|operating junction temperature range''',gaps=dict(cj_pF='The capacitance is in a figure only; see the curve.',vf_V='The sheet gives no forward voltage.'),family=fam)
_ms1,_ms2 = _msp('C506620','MSP3V3, MSP5.0A, Revision: 03-May-18, Document Number 88486','Vishay MSP, 150 W unidirectional TVS diodes in MicroSMP'),_msp('C1974577','MSMP6.0A thru MSMP20A, Revision: 09-Nov-2020, Document Number 89457','Vishay MSMP, 150 W unidirectional TVS diodes in MicroSMP')
for _own,_m,_v,_b,_it,_ir,_i,_vc,_r,_s,_vs,_c0,_cv in (
        (_ms1,'MSP3V3','3.3','4.10//5.10','1','200','19.7','7.6','0.127','87','11.5',808,414),(_ms1,'MSP5.0A','5.0','6.40//7.07','10','100','16.3','9.2','0.131','75','13.4',720,320),
        (_ms2,'MSMP6.0A','6.0','6.67//7.37','10','200','14.6','10.3','0.201','73.0','13.7',685,286),(_ms2,'MSMP8.0A','8.0','8.89//9.83','1','20','11.0','13.6','0.342','54.9','18.2',483,173),(_ms2,'MSMP12A','12','13.3//14.7','1','1','7.5','19.9','0.690','39.5','25.3',328,132),
        (_ms2,'MSMP15A','15','16.7//18.5','1','1','6.2','24.4','0.960','30.8','32.5',270,100.6),(_ms2,'MSMP20A','20','22.2//24.5','1','1','4.6','32.4','1.706','23.4','42.8',194,61.3)):
    _own(f'{_m}-M3/89A',what=f'{_v} V, 150 W unidirectional TVS diode in MicroSMP',col=dict(v=_v,b=_b,it=_it,ir=_ir,i=_i,r=_r,s=_s,vs=_vs),clamp=[2,LONG+', maximum','max',(float(_i),_vc)],
        cj=(3,3,((0.,_c0),(float(_v),_cv)),'1 MHz, 50 mV p-p, 25 C, typical; zero bias and stand-off lines of Fig. 4',1.,'read from the figure, about 4 %'))
_sm8 = own('Vishay','C1973012','SM8S10A thru SM8S43A, Revision: 06-Dec-2018, Document Number 88387',lcsc=True,package='VI_DO218',net=one(k='K (lead 1)',a='A (heatsink)'),rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|5 mA
vbr_at_mA|2|/5.0/|1|
ir_uA|2|//{ir}|1|{v} V
ipp_A|2|//{i}|1|10/1000 us pulse
vf_V|2|//1.8|1|100 A, 8.3 ms half sine wave
vf_at_A|2|/100/|1|
ppk_W|1|//6600|1|10/1000 us pulse; 5200 W for 10/10000 us
pd_W|1|//8.0|1|infinite heatsink, case at 25 C
ifsm_A|1|//700|1|8.3 ms half sine wave
tj_max_C|1|-55//175|1|operating junction temperature range''',gaps=dict(cj_pF='The capacitance is in a figure only; see the curve.',theta_ja_K_W='The sheet gives only the typical resistance from junction to case, 0.90 C/W.',esd_contact_kV='The sheet gives no ESD rating.',rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.'),family='Vishay SM8S, 6600 W load-dump TVS diodes')
for _v,_b,_ir,_i,_vc,_c0,_cv in (('12','13.3/14.0/14.7','10','332','19.9',18530,6690),('24','26.7/28.1/29.5','10','170','38.9',10010,2820),('30','33.3/35.1/36.8','10','136','48.4',8140,2130),('33','36.7/38.7/40.6','10','124','53.3',7540,1930),('36','40.0/42.1/44.2','10','114','58.1',7060,1800),('43','47.8/50.3/52.8','10','95.1','69.4',5830,1420)):
    _sm8(f'SM8S{_v}AHE3_A/I',what=f'{_v} V, 6600 W automotive load-dump TVS diode in DO-218AB',col=dict(v=_v,b=_b,ir=_ir,i=_i),clamp=[2,LONG+', maximum','max',(float(_i),_vc)],
        cj=(3,5,((0.,_c0),(float(_v),_cv)),'1 MHz, 50 mV p-p, 25 C, typical; zero bias and stand-off lines of Fig. 6',1.,'read from the figure, about 4 %'))
pp.P.update(
 SEM_SC89=package('SC-89 (SOT-666, Semtech)',[1.65,1.2,.6],pp.SIX(1.45,.5,.85,.3),'p. 7 "Land Pattern": pads 0.85 x 0.30 mm, pitch 0.50, rows 1.45 mm apart, 2.30 mm over both; '+_OUT),
 SEM_143=package('SOT-143 (Semtech)',[2.92,1.3,1.22],[[1,-1.1,-.76,1.4,1.2],[2,-1.1,.96,1.4,1.],[3,1.1,.96,1.4,1.],[4,1.1,-.96,1.4,1.]],'p. 8 "Land Pattern": pads 1.40 x 1.00 mm (pin 1 1.40 x 1.20), 1.92 mm apart along the row (pin 1 to pin 2 1.72), rows 2.20 mm apart; body middles, height maximum'),
 SEM_SOD323=package('SOD-323 (Semtech)',[1.65,1.3,1.1],TWO(2.25,.8,.8),'p. 6 "Land Pattern": pads 0.8 x 0.8 mm MAX, 3.05 mm MAX over both; body middles, height maximum','The land pattern is given as maxima.'),
 DI923=package('SOD923 (Diodes Incorporated)',[.8,.6,.4],TWO(.9,.4,.6),'p. 4 "Suggested Pad Layout": pads 0.40 x 0.60 mm, centres 0.90 mm apart; body typical, height maximum'),
 DI23Q=package('SOT23 (Diodes Incorporated)',[2.9,1.3,1.1],pp.SOT23(2.,1.9,.9,.8),'p. 4 "Suggested Pad Layout": pads 0.90 x 0.80 mm, rows 2.0 mm apart, 2.9 mm over both; column pitch from the outline (0.95 mm to the centre line); body typical, height maximum'),
 DI323B=package('SOD323 (Diodes Incorporated)',[1.7,1.3,1.1],TWO(2.11,.59,.45),'p. 4 "Suggested Pad Layout": pads 0.590 x 0.450 mm, 2.700 mm over both; body typical, height maximum'),
 DI1006L=package('X1-DFN1006-2 (Diodes Incorporated, DS35995)',[1.,.6,.53],TWO(.7,.4,.7),'p. 5 "Suggested Pad Layout": pads 0.40 x 0.70 mm, centres 0.70 mm apart, 1.10 mm over both; body typical, height maximum'),
 DITS26=package('TSOT26 (Diodes Incorporated)',[2.9,1.6,1.],pp.SIX(2.199,.95,1.,.7),'p. 4 "Suggested Pad Layout": pads 1.000 x 0.700 mm, pitch 0.950, 3.199 mm over both rows; body typical, height maximum'),
)
_SLOPE = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.')
own('Semtech','C117562','RClamp0502A, Revision 06/28/2008',lcsc=True,package='SEM_SC89',net=rails('1 6 3 4','2','5',names={'1':'I/O 1','6':'I/O 1','3':'I/O 2','4':'I/O 2'}),rows='''vrwm_V|2|//5|1|I/O to GND and I/O to I/O
vbr_V|2|6//|1|1 mA, I/O to GND
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|5 V, 25 C
cj_pF|2|/0.9/|1|I/O to GND, 0 V, 1 MHz
ipp_A|2|//3|1|8/20 us
ppk_W|2|//50|1|8/20 us
esd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|20//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//125|1|printed as operating temperature, symbol TJ''',gaps=_SLOPE,family='Semtech RClamp0502A')('RCLAMP0502A.TCT',
    what='two-line 5 V, 0.9 pF flow-through ESD and surge protector with supply clamp in SC-89',clamp=[2,SURGE+', I/O to GND, maxima','max',(1.,'14'),(3.,'16')],
    cj=(3,4,((0.,.9),(.5,.79),(1.,.72),(2.,.655),(3.,.625),(4.,.605),(5.,.6)),'I/O to GND, typical: the normalized curve times the 0.9 pF of the table',1.,'read by eye from the rendered page, about 4 %'))
own('Semtech','C115809','SR05, Revision 02/18/05',lcsc=True,package='SEM_143',net=rails('2 3','1','4'),rows='''vrwm_V|2|//5|1|
vbr_V|2|6//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//5|1|5 V, 25 C
cj_pF|2|/6/10|1|between I/O pins and ground, 0 V, 1 MHz
cj_line_line_pF|2|/3/|1|between I/O pins, 0 V, 1 MHz
vf_V|2|//1.5|1|1 A, 8/20 us
vf_at_A|2|/1/|1|
ipp_A|2|//25|1|8/20 us
ppk_W|2|//500|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//125|1|printed as operating temperature, symbol TJ''',gaps=_SLOPE,notes=['The typical clamping figure of p. 3 lies below the maxima of the table: about 8 V at 1 A and 14 V at 25 A.'],family='Semtech SR05')('SR05.TCT',
    what='two-line 5 V, 6 pF, 25 A surge protector with supply clamp in SOT-143',clamp=[2,SURGE+', maxima','max',(1.,'9.8'),(10.,'12'),(25.,'20')],
    cj=(3,5,((0.,6.),(1.,5.48),(2.,5.35),(3.,5.28),(4.,5.22),(5.,5.16)),'typical: 6 pF of the table with the change in per cent of the figure',1.,'read by eye from the rendered page, about 1 %'))
_sdc = own('Semtech','C85200','SD05C through SD24C, Revision 07/06/04',lcsc=True,package='SEM_SOD323',net=_bi,rows='''vrwm_V|{p}|//{v}|1|
vbr_V|{p}|{b}//|1|1 mA
vbr_at_mA|{p}|/1/|1|
ir_uA|{p}|//{ir}|1|{v} V, 25 C
cj_pF|{p}|//{c}|1|0 V, 1 MHz
ipp_A|{p}|//{i}|1|8/20 us
ppk_W|2|//350|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//125|1|printed as operating temperature, symbol TJ''',gaps=_SLOPE|dict(cj_vs_vr='The sheet gives no curve of capacitance over voltage.'),family='Semtech SDxxC, one-line bidirectional ESD and surge protection diodes')
for _v,_p,_b,_ir,_c,_pts in (('05',2,'6','10','200',((5.,'9.8'),(24.,'14.5'))),('12',2,'13.3','1','100',((5.,'19'),(15.,'24'))),('15',3,'16.7','1','75',((5.,'24'),(12.,'29'))),('24',3,'26.7','1','50',((5.,'40'),(8.,'44')))):
    _sdc(f'SD{_v}C.TCT',what=f'one-line {int(_v)} V, 350 W bidirectional ESD and surge protection diode in SOD-323',col=dict(p=_p,v=int(_v),b=_b,ir=_ir,c=_c,i=f'{_pts[-1][0]:g}'),clamp=[_p,SURGE+', maxima','max',*_pts])
_di = lambda f,rev,fam,pk,net,rows,**k:own('Diodes Incorporated',f,rev,lcsc=True,package=pk,net=net,rows='vrwm_V|2|//{v}|1|\nvbr_V|2|{b}|1|1 mA\nvbr_at_mA|2|/1/|1|\nir_uA|2|{ir}|{u}|{q} V\ncj_pF|2|{c}|1|0 V, 1 MHz\nipp_A|{r}|//{i}|1|8/20 us\nppk_W|{r}|//{w}|1|8/20 us\nesd_contact_kV|{r}|{e}//|1|IEC 61000-4-2 contact discharge\nesd_air_kV|{r}|30//|1|IEC 61000-4-2 air discharge\ntheta_ja_K_W|2|/{ja}/|1|FR-4 board, suggested pad layout\ntj_max_C|2|{t}//150|1|operating and storage'+rows,family='Diodes Incorporated '+fam,**k)
_EYEC = 'read by eye from the rendered page, about 2 %'
_di('C508181','DS36458 Rev. 7 - 2, September 2014','D5V0L1B2S9','DI923',_bi,'\nrdyn_ohm|2|/0.2/|1|1 A, 8/20 us',notes=['The table prints 0.2 Ohm as the differential resistance at 1 A; the clamping voltages of the same table rise by about 0.9 Ohm.'])('D5V0L1B2S9-7',what='one-line 5 V, 15 pF, 6 A bidirectional ESD and surge protection diode in SOD923',
    col=dict(v='5',b='6/7/8',q='5',u='1e-3',r=2,ir='/10/100',c='/15/20',i='6',w='84',e='30',ja='500',t='-65'),clamp=[2,SURGE+', typical','typ',(1.,'7.0'),(3.,'8.7'),(5.,'10.5'),(6.,'11.5')],limit=(6,'14.0'),both=((1.,'7.0','9.0'),(3.,'8.7','10.7'),(5.,'10.5','12.0')),cj=(2,1,((0.,15.8),(.5,14.6),(1.,13.8),(2.,12.65),(3.,11.95),(4.,11.4),(5.,11.)),'1 MHz, typical',1.,_EYEC))
_di('C508188','DS37366 Rev. 4 - 2, October 2020','DESD1CAN2SOQ','DI23Q',lines('1 2','3','bidirectional'),'',gaps=_SLOPE)('DESD1CAN2SOQ-7',what='two-line 24 V, 11 pF bidirectional automotive CAN bus protector in SOT23',
    col=dict(v='24',b='25.4/27.8/30.3',q='24',u='1e-3',r=2,ir='//50',c='/11/17',i='3',w='200',e='30',ja='417',t='-65'),clamp=[2,SURGE+', maxima','max',(1.,'40'),(3.,'70')],cj=(3,2,0,'1 MHz, typical'))
_di('C177022','DS31275 Rev. 6 - 2, December 2023','DESD5V0S1BA','DI323B',_bi,'\nrdyn_ohm|2|/0.4/|1|10 A, 8/20 us')('DESD5V0S1BA-7',what='one-line 5 V, 35 pF, 12 A bidirectional ESD and surge protection diode in SOD323',
    col=dict(v='5',b='5.5//9.5',q='5',u='1e-3',r=2,ir='/5/100',c='/35/45',i='12',w='130',e='30',ja='625',t='-55'),clamp=[2,SURGE+', maxima','max',(1.,'10'),(12.,'14')],cj=(3,1,((0.,32.1),(.4,31.6),(1.,29.5),(2.,26.9),(3.,25.3),(4.,24.1),(5.,23.3)),'1 MHz, typical',1.,_EYEC))
_di('C500765','DS35995 Rev. 6 - 2, September 2021','DESD3V3S1BL','DI1006L',_bi,'\nrdyn_ohm|2|/0.3/|1|1 A')('DESD3V3S1BL-7B',what='one-line 3.3 V, 10 pF bidirectional ESD and surge protection diode in DFN1006-2',
    col=dict(v='3.3',b='3.8//6.5',q='3.3',u='1e-3',r=2,ir='/10/100',c='/10/13',i='5',w='35',e='25',ja='500',t='-65'),clamp=[2,SURGE+', typical','typ',(1.,'4.5'),(5.,'5.8')],limit=(5,'7.0'),tlp=(3,5,SURGE+', typical',((3.,5.084),(7.,6.673))),cj=(3,4,((0.,10.35),(.5,10.),(1.,9.55),(1.5,9.2),(2.,8.95),(2.5,8.7),(3.3,8.3)),'1 MHz, typical',1.,_EYEC))
own('Diodes Incorporated','C460588','DS35601 Rev. 6 - 2, October 2012',lcsc=True,package='DITS26',net=rails('1 3 4 6','2','5'),rows='''vrwm_V|2|//5.5|1|operating supply voltage, VP to VN
vbr_V|2|6.0//|1|1 mA; the sheet does not name the pins, taken as VP (VCC) to VN
vbr_at_mA|2|/1/|1|
ir_uA|2|/0.1/1.0|1|VP 5 V, any channel
cj_pF|2|/0.85/1.2|1|channel to VN, 1.65 V, VP 3.3 V, 1 MHz
cj_at_V|2|/1.65/|1|
rdyn_ohm|2|/0.9/|1|1 A, 8/20 us
vf_V|2|0.60/0.80/0.95|1|8 mA
vf_at_A|2|/8/|1e-3|
ipp_A|2|//5|1|8/20 us
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|15//|1|IEC 61000-4-2 air discharge
theta_ja_K_W|2|/417/|1|FR-4 board, suggested pad layout
tj_max_C|2|-65//150|1|operating and storage''',gaps=dict(ppk_W='The ratings have a pulse current and no pulse power.'),family='Diodes Incorporated D1213A-04TS')('D1213A-04TS-7',what='four-line 0.85 pF ESD protector with supply clamp in TSOT26',clamp=[2,SURGE+', positive, typical; the first point is the minimum breakdown voltage of the supply clamp plus 0.75 V of the steering diode','typ',(1.,'10.0')],start=('0.75',),notes=['The first point of the curve has 0.75 V of the steering diode at 1 mA on top of the breakdown voltage of the supply clamp.'],
    cj=(3,5,((0.,1.08),(.5,.95),(1.,.9),(1.75,.88),(2.5,.92),(3.5,1.08)),'VP 3.3 V, channel to VN, 1 MHz, typical',1.,_EYEC))
pp.P.update(DI3810=package('U-DFN3810-9 (Type B, Diodes Incorporated)',[3.8,1.,.55],[[1,-1.7,.4,.3,.5],[2,-.8,.4,.3,.5],[3,0,.4,.3,.5],[4,.8,.4,.3,.5],[5,1.7,.4,.3,.5],[6,1.3,-.4,.3,.5],[7,.4,-.4,.3,.5],[8,-.4,-.4,.3,.5],[9,-1.3,-.4,.3,.5]],'p. 4 "Suggested Pad Layout": pads 0.300 x 0.500 mm, 0.900 mm apart, 0.800 mm at the middle, 3.700 and 2.900 mm over the rows, 1.300 mm over both; body typical, height maximum'))
_di('C1869322','DS37523 Rev. 1 - 2, July 2015','D3V3M1U2S9','DI923',one(),'',gaps=_SLOPE)('D3V3M1U2S9-7',what='one-line 3.3 V, 70 pF, 12 A unidirectional ESD and surge protection diode in SOD923',
    col=dict(v='3.3',b='5.0//',q='3.3',u='1',r=1,ir='//2.0',c='/70/80',i='12',w='120',e='30',ja='500',t='-65'),clamp=[2,SURGE+', maxima','max',(1.,'8'),(12.,'10')],cj=(3,1,((0.,73.),(.25,66.),(.5,60.5),(1.,53.7),(1.5,49.3),(2.,46.),(2.5,43.5),(3.3,40.3)),'typical',1.,_EYEC))
_di('C526510','DS37216 Rev. 1 - 2, March 2015','D5V0M1U2S9','DI923',one(),'',gaps=_SLOPE)('D5V0M1U2S9-7',what='one-line 5.5 V, 54 pF, 9 A unidirectional ESD and surge protection diode in SOD923',
    col=dict(v='5.5',b='6.2//',q='5',u='1',r=1,ir='//1.0',c='/54/64',i='9.0',w='108',e='30',ja='500',t='-65'),clamp=[2,SURGE+', maximum','max',(9.,'12')],cj=(3,1,((0.,53.7),(.5,45.2),(1.,40.3),(1.5,36.8),(2.,34.5),(3.,31.),(4.,28.5),(5.,26.5)),'typical',1.,_EYEC))
_di('C194383','DS37367 Rev. 5 - 2, October 2020','DESD2CAN2SOQ','DI23Q',lines('1 2','3','bidirectional'),'\nrdyn_ohm|2|/0.4/|1|1 A, 8/20 us',notes=['The capacitance figure starts at 21.3 pF at 0 V where the table gives 25 pF.','The table prints 0.4 Ohm at 1 A; its clamping voltages rise by 1.75 Ohm and Figure 5 by about 1.5 Ohm.'])('DESD2CAN2SOQ-7',what='two-line 24 V, 25 pF bidirectional automotive CAN bus protector in SOT23',
    col=dict(v='24',b='25.4/28.0/30.3',q='24',u='1e-3',r=2,ir='//10',c='/25/30',i='5',w='230',e='30',ja='417',t='-65'),clamp=[2,SURGE+', maxima','max',(1.,'34'),(5.,'41')],cj=(3,3,((0.,21.3),(1.,19.3),(2.,17.9),(5.,15.2),(10.,13.2),(15.,12.),(20.,11.2),(24.,10.6)),'1 MHz, typical',1.,_EYEC))
_di('C1977390','DS41685 Rev. 3 - 2, December 2019','SD03C','DI323B',_bi,'',gaps=_SLOPE,notes=['Figure 5 is lower than the maxima of the table: 9.2 V at 55 A.'])('SD03C-7',what='one-line 3.3 V, 600 W bidirectional ESD and surge protection diode in SOD323',
    col=dict(v='3.3',b='4.0//',q='3.3',u='1',r=2,ir='//1',c='/150/',i='55',w='600',e='30',ja='500',t='-65'),clamp=[2,SURGE+', maxima','max',(1.,'5'),(10.,'5.7'),(55.,'11')],cj=(3,1,((0.,151.5),(.33,147.6),(1.125,136.2),(1.94,128.9),(2.75,123.5),(3.3,120.5)),'typical',1.,_EYEC))
own('Diodes Incorporated','C526598','DS39279 Rev. 5 - 2, June 2021',lcsc=True,package='DI3810',net=lines('1 2 4 5 6 7 8 9','3',names={'1':'Line-1','2':'Line-3','4':'Line-6','5':'Line-8','6':'Line-7','7':'Line-5','8':'Line-4','9':'Line-2'}),rows='''vrwm_V|2|//3.3|1|
vbr_V|2|5//|1|1 mA, I/O to VSS
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.5|1|3.3 V, I/O to VSS
cj_pF|2|/0.6/0.7|1|I/O to VSS, 1.65 V, 1 MHz
cj_at_V|2|/1.65/|1|
rdyn_ohm|2|/0.25/|1|TLP, 10 A, 100 ns, I/O to VSS
vf_V|2|/0.85/1.0|1|15 mA
vf_at_A|2|/15/|1e-3|
ipp_A|2|//5.5|1|8/20 us
ppk_W|2|//55|1|8/20 us
esd_contact_kV|2|14//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|16//|1|IEC 61000-4-2 air discharge
theta_ja_K_W|2|/360/|1|FR-4 board, suggested pad layout
tj_max_C|2|-55//150|1|operating and storage''',notes=['Steering diodes and one clamp inside; the clamp has no pin of its own, so each line is given as one unidirectional clamp to GND.','The part snaps back: Figure 3 turns on at about 7.6 V and holds 5.5 V; the curve here is its upper branch.'],family='Diodes Incorporated DT1240A-08LP3810')('DT1240A-08LP3810-7',what='eight-line 3.3 V, 0.6 pF ESD protection array in U-DFN3810-9',
    clamp=[2,SURGE+', typical','typ',(5.5,'7.5')],limit=(5.5,'10'),tlp=(3,2,'TLP, I/O to VSS, typical',((1.303,5.839),(5.179,6.935),(8.723,7.867),(16.03,9.874))),cj=(3,1,0,'I/O to VSS, 1 MHz, typical'))
pp.P.update(
 ST323J=package('SOD323 (ST, ESDLIN1524BJ)',[1.66,1.28,1.17],TWO(2.14,.86,.54),'p. 7 Figure 13 footprint: pads 0.86 x 0.54 mm, 1.28 mm between them, 3.00 mm over both; body middles, height maximum','The bar indicates pin 1.'),
 ST201A=package('ST0201 (ST)',[.6,.3,.33],TWO(.625,.425,.3),'p. 6 Figure 12 footprint: pads 0.425 x 0.30 mm, 0.20 mm between them, 1.05 mm over both; body typical, height maximum','The bar indicates pin 1.'),
 ST201B=package('ST0201 (ST)',[.6,.3,.33],TWO(.413,.243,.3),'p. 5 Figure 10 footprint: pads 0.243 x 0.300 mm, 0.170 mm between them, 0.656 mm over both; body typical, height maximum','The bar indicates pin 1.'),
 ST882M=package('SOD882 (ST)',[1.,.6,.5],TWO(.95,.55,.5),'p. 7 Figure 14 footprint: pads 0.55 x 0.50 mm, 0.40 mm between them; body typical, height maximum','The bar indicates pin 1, the cathode.'),
)
own('ST','C130452','ESDLIN1524BJ, DocID12658 Rev 4, October 2017',lcsc=True,package='ST323J',net=both(a='2',b='1',na='LIN line (24 V side)',nb='GND (bar, 15 V side)'),rows='''vrwm_V|3|//24|1|pin 2 positive
vrwm_negative_V|3|//15|1|pin 1 positive; magnitude
vbr_V|3|25.4/27.8/30.3|1|5 mA, pin 2 positive
vbr_negative_V|3|17.1/18.9/20.3|1|5 mA, pin 1 positive; magnitude
vbr_at_mA|3|/5/|1|
ir_uA|3|/1/50|1e-3|24 V, pin 2 positive
cj_pF|3|/16/20|1|0 V, 1 MHz
ipp_A|3|//3|1|8/20 us, pin 2 positive; 5 A with pin 1 positive
ppk_W|2|//160|1|8/20 us
esd_contact_kV|2|30//|1|ISO 10605, 330 pF, 330 Ohm
esd_air_kV|2|30//|1|ISO 10605, 330 pF, 330 Ohm
tj_max_C|2|-40//150|1|operating junction temperature''',gaps=_SLOPE,family='ST ESDLIN1524BJ')('ESDLIN1524BJ',what='one-line asymmetric LIN bus protector, +24 V and -15 V, in SOD323',
    clamp=[3,SURGE+', pin 2 positive, maxima','max',(.005,'30.3'),(1.,'40'),(3.,'50')],negative=[3,SURGE+', pin 1 positive, maxima','max',(.005,'20.3'),(1.,'25'),(5.,'35')],cj=(4,3,0,'24 V side, 1 MHz, 30 mV rms, 25 C, typical'))
own('ST','C1974498','ESDALC6V1-1U2, Doc ID 15089 Rev 3, September 2011',lcsc=True,package='ST201A',net=one(),rows='''vrwm_V|2|//3|1|
vbr_V|2|6.1//8.0|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//100|1e-3|3 V
rdyn_ohm|2|/1.3/|1|1 A, 2.5 us square pulse
cj_pF|2|/12.0/|1|0 V, 1 MHz
ipp_A|2|//2|1|8/20 us
ppk_W|2|//20|1|8/20 us
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|//125|1|junction temperature''',gaps=dict(vf_V='The sheet gives no forward voltage.'),notes=['The sheet prints no clamping voltage in the table; the curve is Figure 5, up to 4 A in 2.5 us.'],family='ST ESDALC6V1-1U2')('ESDALC6V1-1U2',
    what='one-line 3 V, 12 pF unidirectional ESD protection diode in 0201',tlp=(3,2,_RECT+', typical',((.1,7.03),(1.,8.2),(2.,9.75),(4.,12.2))),cj=(3,3,0,'1 MHz, 30 mV rms, 25 C, typical'))
own('ST','C2649894','ESDALC6V1-1M2, Doc ID 12385 Rev 7, June 2012',lcsc=True,package='ST882M',net=one(),rows='''vrwm_V|2|//3|1|
vbr_V|2|6.1//7.2|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//100|1e-3|3 V
cj_pF|2|/22/|1|0 V
vf_V|2|/1/|1|10 mA
vf_at_A|2|/10/|1e-3|
ipp_A|2|//6|1|8/20 us
ppk_W|2|//50|1|8/20 us
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-40//125|1|operating junction temperature''',gaps=_SLOPE,notes=['The sheet prints no clamping voltage in the table; the curve is Figure 5.'],family='ST ESDALC6V1-1M2')('ESDALC6V1-1M2',
    what='one-line 3 V, 22 pF unidirectional ESD protection diode in SOD882',tlp=(3,2,SURGE+', 25 C, typical',((1.,6.67),(2.,7.17),(3.9,8.1),(6.,9.16))),cj=(3,3,((0.,22.),(1.,16.3),(2.,14.2),(3.,12.9)),'1 MHz, 30 mV rms, 25 C, typical',1.,_EYEC))
own('ST','C672369','ESDARF02-1BU2CK, DocID025014 Rev 3, January 2017',lcsc=True,package='ST201B',net=_bi,rows='''vrwm_V|2|//3.6|1|
vbr_V|2|5/6.6/|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/5/100|1e-3|3.6 V
rdyn_ohm|2|/1.3/|1|100 ns pulse
cj_pF|2|/0.2/0.3|1|0 V, 200 MHz to 3 GHz
vclamp_8_20us_1A_V|2|/10/12|1|1 A, 8/20 us
ipp_A|2|//1.5|1|8/20 us
ppk_W|2|//20|1|8/20 us
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|20//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-40//150|1|operating junction temperature''',gaps=dict(cj_vs_vr=_NOCV),family='ST ESDARF02-1BU2CK')('ESDARF02-1BU2CK',what='one-line 3.6 V, 0.2 pF bidirectional ESD protection diode in 0201',
    tlp=(3,3,TLP+', negative polarity, typical',((3.,13.),(5.,15.2),(9.,20.3),(12.,23.9),(16.,30.1),(20.,36.6))))
own('ST','C182496','ESDALC20-1BF4, DocID028009 Rev 2, August 2016',lcsc=True,package='ST201B',net=_bi,rows='''vrwm_V|2|//20|1|
vbr_V|2|22/23/|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//10|1e-3|20 V
cj_pF|2|/10.5/11.5|1|0 V, 1 MHz
vclamp_esd_30ns_V|2|/37/|1|8 kV contact discharge, 30 ns after the start (16 A), IEC 61000-4-2
ipp_A|2|//2.4|1|8/20 us
ppk_W|2|//90|1|8/20 us
esd_contact_kV|2|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|30//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-40//150|1|operating junction temperature''',gaps=_SLOPE,family='ST ESDALC20-1BF4')('ESDALC20-1BF4',what='one-line 20 V, 10.5 pF bidirectional ESD protection diode in 0201',
    tlp=(3,4,'pulse of Figure 7 "Dynamic resistance" (the sheet does not give its length), typical',((.7,32.6),(21.,41.4))),cj=(3,1,((0.,10.5),(2.5,7.9),(5.,6.4),(10.,5.),(15.,4.3),(20.,3.85)),'typical',1.,'read by eye from the rendered page, about 3 %'))
# ST SMA6J: the types whose capacitance is drawn
_sma6r = '''vrwm_V|3|//{v}|1|
vbr_V|3|{b}|1|{it} mA
vbr_at_mA|3|/{it}/|1|
ir_uA|3|//{ir}|1|{v} V, 25 C
ipp_A|3|//{i}|1|10/1000 us pulse
rdyn_ohm|3|//{r}|1|10/1000 us pulse; VCL = VBR max + RD x IPP
vclamp_8_20us_V|3|//{vs}|1|{s} A, 8/20 us pulse
ipp_8_20us_A|3|//{s}|1|8/20 us pulse
ppk_W|2|//600|1|10/1000 us pulse, Tj initial 25 C
pd_W|2|//4|1|infinite heatsink at 55 C
esd_contact_kV|1|8//|1|IEC 61000-4-2 level 4, contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 level 4, air discharge
theta_ja_K_W|2|/120/|1|printed circuit, recommended pad layout
tj_max_C|2|-55//175|1|operating junction temperature'''
_sma6 = own('ST','C133679','SMA6J, DocID13274 Rev 5, July 2017',lcsc=True,package='SMA_ST',notes=[_TBL],family='ST SMA6J, 600 W TVS diodes in SMA')
for _v,_b,_it,_ir,_i,_vc,_r,_s,_vs,_cu,_cb in (('5.0','6.40/6.74/7.07','10','20','68','9.1','0.029','298','13.4',((1.,2540),(5.,1640)),((1.,1430),(5.,1090))),('13','14.4/15.2/15.9','1','0.2','29','20.4','0.154','147','27.2',((1.,864),(10.,455)),((1.,493),(10.,333))),
        ('26','28.9/30.4/31.9','1','0.2','14.9','40.9','0.600','75','53.5',((1.,418),(3.,312),(10.,214),(20.,174)),((1.,205),(10.,110),(20.,87.))),('58','64.4/67.8/71.2','1','0.2','6.7','91.1','2.97','33','121',((1.,196),(3.,146),(10.,100),(40.,62.7),(58.,56.)),((1.,98.),(10.,51.),(58.,28.)))):
    for _two in (False,True):
        _sma6(f"SMA6J{_v}{'C' if _two else ''}A-TR",what=f"{_v} V, 600 W {'bi' if _two else 'uni'}directional TVS diode in SMA",net=_bi if _two else one(),rows=_sma6r+('' if _two else '\nifsm_A|2|//60|1|10 ms'),col=dict(v=_v,b=_b,it=_it,ir=_ir,i=_i,r=_r,s=_s,vs=_vs),clamp=[3,LONG+', maximum','max',(float(_i),_vc)],
            gaps=dict(cj_pF='The capacitance is in a figure only, from 1 V; see the curve.',**({} if _two else dict(vf_V='The sheet gives the forward voltage only as a figure.'))),cj=(5,2+_two,_cb if _two else _cu,'1 MHz, 30 mV rms, 25 C, typical; almost straight in log-log',1.,_EYE.format(6)))
# Bourns CDSOD323 of standard and of ultralow capacitance; the table gives a maximum at 1 A and a typical value at the rated current
pp.P.update(CDSOD323S=package('SOD-323 (Bourns CDSOD323-TxxSC, -TxxLC)',[1.75,1.3,1.03],TWO(2.2,.8,.5),'p. 3 "Recommended Footprint": pads 0.80 x 0.50 mm, 1.40 mm between them; body middles',BAND))
def _cds(code,rev,title,fam,watts):
    return own('Bourns',code,f'{title} - TVS Diode Series, REV. {rev}',lcsc=True,package='CDSOD323S',rows=f'''vrwm_V|{{p}}|//{{v}}|1|
vbr_V|{{p}}|{{b}}//|1|1 mA
vbr_at_mA|{{p}}|/1/|1|
ir_uA|{{p}}|//{{ir}}|1|{{v}} V
cj_pF|{{p}}|/{{c}}/|1|0 V, 1 MHz
vclamp_8_20us_1A_V|{{p}}|//{{c1}}|1|1 A, 8/20 us
ipp_A|{{p}}|//{{i}}|1|8/20 us; the current of the typical clamping voltage
ppk_W|1|//{watts}|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge, minimum; 30 kV maximum
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge, minimum; 30 kV maximum
tj_max_C|1|-55//150|1|operating temperature''',gaps=_SLOPE|dict(cj_vs_vr=_NOCV,vf_V='The sheet gives no forward voltage.'),family=fam)
_c1,_c2,_c3 = _cds('C3699212','09/19','CDSOD323-TxxSC','Bourns CDSOD323-TxxS, 500 W unidirectional TVS diodes','{w}'),_cds('C3699212','09/19','CDSOD323-TxxSC','Bourns CDSOD323-TxxSC, 400 W bidirectional TVS diodes','{w}'),_cds('C840637','12/19','CDSOD323-TxxLC','Bourns CDSOD323-TxxLC, 1 pF bidirectional TVS diodes','{w}')
for _own,_m,_p,_v,_b,_cl,_vc,_i,_ir,_c,_w in ((_c1,'T03S',1,'3.3','4.0','7.0','10.9',43,'125','500','500'),(_c1,'T05S',1,'5.0','6.0','9.8','13.5',42,'10','350','500'),(_c1,'T12S',1,'12.0','13.3','19.0','25.9',21,'1','150','500'),(_c1,'T24S',2,'24.0','26.7','43.0','49.0',12,'1','88','500'),(_c1,'T36S',2,'36.0','40.0','60.0','75.0',5,'1','75','500'),
        (_c2,'T05SC',1,'5.0','6.0','9.8','14.5',28,'10','175','400'),(_c2,'T12SC',1,'12.0','13.3','19.0','29.5',14,'1','50','400'),(_c2,'T24SC',2,'24.0','26.7','43.0','46.2',9,'1','40','400'),(_c2,'T36SC',2,'36.0','40.0','60.0','75.0',5,'1','35','400'),
        (_c3,'T05LC',1,'5.0','6.0','9.8','18.3',15,'5','1.0','350'),(_c3,'T12LC',1,'12.0','13.3','19.0','28.6',11,'1','1.0','350'),(_c3,'T24LC',2,'24.0','26.7','43.0','56.0',6,'1','1.0','350')):
    _own(f'CDSOD323-{_m}',net=one() if _m[-1]=='S' else both(),what=f"one-line {float(_v):g} V, {_c} pF {'unidirectional' if _m[-1]=='S' else 'bidirectional'} TVS diode in SOD-323",col=dict(p=_p,v=_v,b=_b,ir=_ir,c=_c,c1=_cl,i=_i,w=_w),clamp=[_p,SURGE+', typical','typ',(float(_i),_vc)])
pp.P.update(
 VI1006M=package('LLP1006-2M (Vishay)',[1.,.6,.4],None,'p. 4 outline: body 0.95-1.05 x 0.55-0.65 mm, less than 0.4 mm high; the footprint with its T-shaped pads was not taken over','The bar indicates pin 1.'),
 BO143=package('SOT-143 (Bourns, CD143A)',[2.92,1.3,1.14],[[1,-.95,-.825,.85,1.2],[2,-.95,1.,.85,.85],[3,.95,1.,.85,.85],[4,.95,-1.,.85,.85]],'p. 2 "Recommended Pad Layout": pads 0.85 x 0.85 mm (pin 1 1.20 x 0.85), rows 1.90 mm apart, 2.85 x 2.75 mm over all; body middles, height maximum'),
 ON88A=package('SC-88A (SOT-353, onsemi CASE 419A)',[2.,1.25,1.1],[[1,-.95,-.65,.5,.4],[2,-.95,0,.5,.4],[3,-.95,.65,.5,.4],[4,.95,.65,.5,.4],[5,.95,-.65,.5,.4]],'p. 6 "Recommended Mounting Footprint": pads 0.50 x 0.40 mm, pitch 0.65, rows 1.90 mm apart; body nominal, height maximum'),
 NX23L=package('SOT23 (Nexperia, PESDxL2BT)',[2.9,1.3,1.1],None,'p. 11 outline SOT23: body middles, height maximum; no footprint is printed'),
)
own('Vishay','C2649891','VBUS05L1-DD1, Rev. 1.8, 04-Jan-2019, Document Number 81188',lcsc=True,package='VI1006M',net=_bi,rows='''vrwm_V|2|//5.5|1|
vbr_V|2|7/8.4/9.5|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.05|1|5.5 V
cj_pF|2|/0.33/0.4|1|0 V, 1 MHz
ipp_A|1|//2|1|8/20 us
ppk_W|1|//34|1|8/20 us
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|16//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-40//125|1|junction temperature''',gaps=_SLOPE,family='Vishay VBUS05L1-DD1')('VBUS05L1-DD1-G-08',what='one-line 5.5 V, 0.33 pF bidirectional ESD protection diode in LLP1006-2M',
    clamp=[2,SURGE+', typical','typ',(1.,'11.5'),(2.,'14')],limit=(2,'17'),cj=(3,0,0,'1 MHz, both polarities, typical'))
_cd143 = own('Bourns','C840639','CD143A-SR05~12 - Steering/TVS Diode Array Series, REV. 08/22',lcsc=True,package='BO143',net=rails('2 3','1','4',rail='REF (VCC)'),rows='''vrwm_V|1|//{v}|1|pin 4 to pin 1
vbr_V|1|{b}//|1|1 mA, pin 4 (VCC) to pin 1
vbr_at_mA|1|/1/|1|
ir_uA|1|//{ir}|1|{v} V, pin 4 to pin 1
cj_pF|1|//10|1|per data line, 0 V, 1 MHz, VCC at the working voltage
vf_V|1|//1.5|1|1 A, 8/20 us
vf_at_A|1|/1/|1|
ipp_A|1|//{i}|1|8/20 us
ppk_W|1|//500|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-55//150|1|operating temperature''',gaps=_SLOPE|dict(),notes=['The clamping voltages are measured from pin 4 to pin 1, without the steering diode.'],family='Bourns CD143A-SRxx, steering diode and TVS arrays')
for _m,_v,_b,_ir,_i,_pts in (('SR05','5.0','6.0','5.0','30',((1.,'9.8'),(28.,'20'))),('SR12','12','13.3','1.0','16',((1.,'19'),(16.,'30')))):
    _cd143(f'CD143A-{_m}',what=f'two-line {float(_v):g} V, 500 W surge protector with steering diodes in SOT-143',col=dict(v=_v,b=_b,ir=_ir,i=_i),clamp=[1,SURGE+', maxima','max',*_pts],cj=(3,2,((0.,10.16),(.118,9.73),(.4,8.71),(.83,7.55),(1.4,6.66),(1.76,6.54),(2.56,6.29),(3.44,6.06),(4.,6.03)),'typical; the figure names no type',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
_nsqa = own('onsemi','C233419','NSQA6V8AW5T2/D, April, 2020 - Rev. 7',lcsc=True,package='ON88A',net=lines('1 3 4 5','2'),rows='''vrwm_V|2|//{v}|1|the reverse voltage of the leakage row
vbr_V|2|{b}|1|{it} mA
vbr_at_mA|2|/{it}/|1|
ir_uA|2|//{ir}|1|{v} V
cj_pF|2|{c}|1|0 V, 1 MHz
ipp_A|2|//{i}|1|8/20 us
ppk_W|1|//20|1|8/20 us, double exponential
theta_ja_K_W|1|/327/|1|one diode under power, FR-4 board, minimum pad
esd_contact_kV|1|8.0//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-40//125|1|operating junction temperature''',gaps=_SLOPE|dict(vf_V='The sheet gives the forward voltage only as a figure.'),notes=['The title calls the part a single-line CAN/LIN protector; the circuit drawing has four diodes with a common anode at pin 2.'],family='onsemi NSQA6V8AW5T2 series, four unidirectional ESD protection diodes')
for _m,_v,_b,_it,_ir,_c,_i,_vc,_cv in (('6V8','5.0','6.4/6.8/7.1','1','1.0','/12/15','1.6','13',((0.,12.),(.5,9.8),(1.,8.6),(1.5,7.65),(2.,7.1),(3.,6.45),(4.,6.15),(5.,5.95))),('12V','9.0','11.4/12.0/12.7','5','0.05','//15','0.9','23',((0.,6.5),(.5,5.25),(1.,4.4),(1.5,4.),(2.5,3.6),(4.,3.05),(6.,2.45)))):
    _nsqa(f'NSQA{_m}AW5T2G',what=f'four-line {float(_v):g} V unidirectional ESD protection array in SC-88A',col=dict(v=_v,b=_b,it=_it,ir=_ir,c=_c,i=_i),clamp=[2,SURGE+', maximum','max',(float(_i),_vc)],cj=(5,3,_cv,'1 MHz, 25 C, typical',1.,_EYEC))
_l2bt = own('Nexperia','C38838','PESDxL2BT series, Rev. 02 - 25 August 2009',lcsc=True,package='NX23L',net=lines('1 2','3','bidirectional'),rows='''vrwm_V|5|//{v}|1|
vbr_V|5|{b}|1|5 mA
vbr_at_mA|5|/5/|1|
ir_uA|5|{ir}|{u}|{v} V
cj_pF|5|/{c}/|1|0 V, 1 MHz
ipp_A|3|//{i}|1|8/20 us, pin 1 or pin 2 to pin 3
ppk_W|3|//{w}|1|8/20 us
esd_contact_kV|4|{e}//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|junction temperature''',gaps=dict(rdyn_ohm='The sheet gives only the differential resistance at 1 mA; the slope of vclamp_vs_ipp gives the dynamic one.'),family='Nexperia PESDxL2BT, two-line bidirectional ESD protection diodes')
for _m,_v,_b,_ir,_u,_c,_i,_w,_e,_pts,_cj in (('3V3','3.3','5.8/6.4/6.9','/0.09/2','1','101','15','350','30',((1.,'8'),(15.,'26')),(7,3,0)),('5V0','5.0','7.0/7.6/8.2','/0.01/1','1','75','13','350','30',((1.,'10'),(13.,'28')),(7,3,1)),
        ('12V','12','14.2/15.8/16.7','//50','1e-3','19','5','200','30',((1.,'20'),(5.,'37')),(7,4,0)),('15V','15','17.1/18.8/20.3','//50','1e-3','16','5','200','30',((1.,'25'),(5.,'44')),(7,4,1)),('24V','24','25.4/27.8/30.3','//50','1e-3','11','3','200','23',((1.,'40'),(3.,'70')),(7,4,2))):
    _l2bt(f'PESD{_m}L2BT,215',what=f'two-line {float(_v):g} V, {_c} pF bidirectional ESD protection diode in SOT23',col=dict(v=_v,b=_b,ir=_ir,u=_u,c=_c,i=_i,w=_w,e=_e),clamp=[5,SURGE+', maxima','max',*_pts],cj=(*_cj,'1 MHz, 25 C, typical'))

own('Nexperia','C139614','PESD5V0U1UA, 14 April 2023',lcsc=True,package='SOD323',net=one(),rows='''vrwm_V|4|//5|1|
rdif_1mA_ohm|4|//100|1|1 mA, 25 C
vbr_V|4|5.8/6.8/8.8|1|5 mA
vbr_at_mA|4|/5/|1|
ir_uA|4|/1/100|1e-3|5 V
cj_pF|4|/2/2.6|1|0 V, 1 MHz
ipp_A|3|//1.3|1|8/20 us
esd_contact_kV|3|9//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|junction temperature''',gaps=_SLOPE|dict(ppk_W='The ratings have a pulse current and no pulse power.',vf_V='The sheet gives no forward voltage.'),family='Nexperia PESD5V0U1UA')('PESD5V0U1UA,115',what='one-line 5 V, 2 pF unidirectional ESD protection diode in SOD323',
    clamp=[4,SURGE+', typical','typ',(1.,'9'),(1.3,'9.5')],limit=(1.3,'11'),cj=(4,2,((0.,1.96),(1.,1.87),(2.,1.8),(3.,1.745),(4.,1.7),(5.,1.665)),'1 MHz, 25 C, typical',1.,'read by eye from the rendered page, about 1 %'))
own('Nexperia','C552476','PESD24VS1UA, 17 April 2023',lcsc=True,package='SOD323',net=one(),rows='''vrwm_V|4|//24|1|
vbr_V|4|26.5/27/27.5|1|5 mA
vbr_at_mA|4|/5/|1|
ir_uA|4|/1/50|1e-3|24 V
cj_pF|4|/23/50|1|0 V, 1 MHz
rdyn_ohm|4|/1.53/|1|TLP, 10 A, 100 ns
ipp_A|3|//3|1|8/20 us
ppk_W|3|//160|1|8/20 us
esd_contact_kV|3|23//|1|IEC 61000-4-2 contact discharge
esd_air_kV|3|15//|1|IEC 61000-4-2 air discharge
tj_max_C|3|//150|1|junction temperature''',gaps=dict(vf_V='The sheet gives no forward voltage.'),notes=['The table has 70 V at 3 A for 8/20 us and 1.53 Ohm for TLP.'],family='Nexperia PESD24VS1UA')('PESD24VS1UA,115',what='one-line 24 V, 23 pF unidirectional ESD protection diode in SOD323',
    clamp=[4,SURGE+', maxima','max',(1.,'36'),(3.,'70')],cj=(5,1,0,'1 MHz, 25 C, typical'))
# ---- Comchip
pp.P.update(
 CC603=package('0603/SOD-523F (Comchip)',[1.7,.9,.775],TWO(1.7,.6,.8),'p. 4 "Suggested PAD Layout": pads 0.60 x 0.80 mm, centres 1.70 mm apart, 2.30 mm over both; body middles, height maximum of p. 1'),
 CC923=package('SOD-923F (Comchip)',[.8,.6,.4],TWO(.9,.3,.4),'p. 5 "Suggested PAD Layout": pads 0.30 x 0.40 mm, centres 0.90 mm apart, 1.20 mm over both; body middles, height maximum of p. 1'),
 CC402C=package('0402C/SOD-923F (Comchip)',[1.,.6,.55],TWO(.7,.4,.6),'p. 4 "Suggested PAD Layout": pads 0.40 x 0.60 mm, centres 0.70 mm apart, 1.10 mm over both; body middles, height maximum of p. 1'),
 CC402=package('0402/SOD-923F (Comchip)',[1.,.6,.55],TWO(.75,.5,.7),'p. 4 "Suggested PAD Layout": pads 0.500 x 0.700 mm, centres 0.750 mm apart, 1.250 mm over both; body middles, height maximum of p. 1',BAND),
 CC23=package('SOT-23 (Comchip)',[2.9,1.3,1.05],pp.SOT23(2.02,1.9,.8,.8),'p. 4 "Suggested PAD Layout": pads 0.80 mm long, taken square as drawn, 1.90 mm apart, rows 2.02 mm apart, 2.82 mm over both; body middles, height maximum of p. 1'),
 CC123=package('SOD-123 (Comchip)',[2.75,1.75,1.3],TWO(2.9,1.3,1.4),'p. 5 "Suggested PAD Layout": pads 1.30 x 1.40 mm, centres 2.90 mm apart, 4.20 mm over both; body middles, height maximum of p. 1',BAND),
)
_TOPJ = '|1|operation temperature, symbol Tj'
_noipp = dict(ipp_A='The sheet gives a pulse power and no pulse current.')
_cpdu = own('Comchip','C2443680','CPDU Series-HF, QW-G7004, REV:F',lcsc=True,package='CC603',net=_bi,rows='''vrwm_V|1|//{v}|1|the voltage of the leakage row; the sheet gives no stand-off voltage
vbr_V|1|{b}/|1|1 mA
vbr_at_mA|1|/1/|1|
ir_uA|1|/0.1/2.0|1|{v} V
cj_pF|1|/{c}|1|0 V, 1 MHz
ppk_W|1|//{w}|1|8/20 us
esd_contact_kV|1|//8|1|IEC 61000-4-2 contact discharge, printed as a maximum
esd_air_kV|1|//16|1|IEC 61000-4-2 air discharge, printed as a maximum
tj_max_C|1|-40//125'''+_TOPJ,notes=['The CPDUR series in the same package has the same table.'],family='Comchip CPDU, bidirectional ESD protection diodes')
for _m,_v,_b,_c,_w,_pts,_k in (('5V0','5','5.1/7.0','15/20','75',((1.,'10'),(5.,'15')),dict(cj=(2,4,((0.,15.),(3.,13.5),(5.8,12.2)),'typical, Figure 3'))),('12V','12','13/17','12/','25',((1.,'25'),),dict(cj=(2,4,0,'typical'))),('24V','24','25/28','10/','47',((1.,'47'),),dict(cj=(2,4,1,'typical')))):
    _cpdu(f'CPDU{_m}-HF',what=f'one-line {_v} V, {_c.split("/")[0]} pF bidirectional ESD protection diode in 0603',col=dict(v=_v,b=_b,c=_c,w=_w),clamp=[1,SURGE+', maxima','max',*_pts],**(dict(gaps=_SLOPE|_noipp)|_k))
own('Comchip','C3013434','CPDT-12V-HF, QW-JP020, REV:B',lcsc=True,package='CC23',net=lines('1 2','3','bidirectional'),rows='''vrwm_V|1|//12|1|the voltage of the leakage row; the sheet gives no stand-off voltage
vbr_V|1|13/17/|1|1 mA
vbr_at_mA|1|/1/|1|
ir_uA|1|/0.1/2.0|1|12 V
cj_pF|1|/12/|1|0 V, 1 MHz
ppk_W|1|//25|1|8/20 us
esd_contact_kV|1|//8|1|IEC 61000-4-2 contact discharge, printed as a maximum
esd_air_kV|1|//16|1|IEC 61000-4-2 air discharge, printed as a maximum
tj_max_C|1|//125'''+_TOPJ,gaps=_SLOPE|_noipp,notes=['The feature list says common anode; the circuit diagram draws a two-way diode from each of pins 1 and 2 to pin 3, which is taken here.'],family='Comchip CPDT-12V-HF')('CPDT-12V-HF',what='two-line 12 V, 12 pF bidirectional ESD protection diode in SOT-23',clamp=[1,SURGE+', maximum','max',(1.,'25')],cj=(2,2,0,'typical'))
own('Comchip','C2441615','CPDQ5V0-HF, QW-JP028, REV:D',lcsc=True,package='CC923',net=_bi,rows='''vrwm_V|2|//5|1|
vbr_V|2|5.6//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|5 V
cj_pF|2|/15/|1|0 V, 1 MHz
ipp_A|1|//9.4|1|8/20 us
ppk_W|1|//174|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|junction temperature''',gaps=_SLOPE|dict(cj_vs_vr=_NOCV),family='Comchip CPDQ5V0-HF')('CPDQ5V0-HF',what='one-line 5 V, 15 pF, 9.4 A bidirectional ESD and surge protection diode in SOD-923F',clamp=[2,SURGE+', maxima','max',(5.,'11.6'),(9.4,'18.6')])
own('Comchip','C2443363','CPDQC3V3T-HF, QW-G7068, REV:C',lcsc=True,package='CC402C',net=_bi,rows='''vrwm_V|1|//3.3|1|
vbr_V|1|3.6/4.1/4.6|1|1 mA
vbr_at_mA|1|/1/|1|
ir_uA|1|//0.5|1|3.3 V
cj_pF|1|/20/25|1|0 V, 1 MHz
rdyn_ohm|1|/0.15/|1|TLP, 100 ns
vclamp_tlp_8A_V|1|/5/|1|8 A, 100 ns pulse
vclamp_tlp_16A_V|1|/6.2/|1|16 A, 100 ns pulse
ipp_A|1|//17|1|8/20 us
ppk_W|1|//180|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-40//125|1|operation temperature, symbol Tj''',family='Comchip CPDQC3V3T-HF')('CPDQC3V3T-HF',what='one-line 3.3 V, 20 pF, 17 A bidirectional ESD and surge protection diode in 0402',
    clamp=[1,SURGE+', typical','typ',(17.,'8.6')],limit=(17,'10.6'),cj=(2,1,0,'typical'),
    notes=['The typical 4.2 V at 1 A for 8/20 us is left out of the curve: it is 0.1 V above the typical breakdown voltage at 1 mA, too sharp a knee for the diode model.'])
own('Comchip','C2444943','CPDQR24V0U-HF, QW-G7034, REV:B',lcsc=True,package='CC402',net=one(),rows='''vrwm_V|1|//24|1|the voltage of the leakage row; the sheet gives no stand-off voltage
vbr_V|1|26.5//|1|1 mA
vbr_at_mA|1|/1/|1|
ir_uA|1|//0.25|1|24 V
cj_pF|1|//35|1|0 V, 1 MHz
vf_V|1|/0.8/1.2|1|10 mA
vf_at_A|1|/10/|1e-3|
ppk_W|1|//150|1|8/20 us
esd_contact_kV|1|//15|1|IEC 61000-4-2 contact discharge, printed as a maximum
esd_air_kV|1|//20|1|IEC 61000-4-2 air discharge, printed as a maximum
tj_max_C|1|-55//125|1|operation temperature, symbol TJ''',gaps=_SLOPE|_noipp,notes=['Figure 3 has typical clamping voltages of 32.6 V at 1 A and 39.6 V at 3 A.'],family='Comchip CPDQR24V0U-HF')('CPDQR24V0U-HF',what='one-line 24 V unidirectional ESD and surge protection diode in 0402',
    clamp=[1,SURGE+', maxima','max',(1.,'38'),(3.,'50')],cj=(2,3,0,'1 MHz, 25 C, typical'))
series('Comchip ATV02W',maker='Comchip',dir='lcsc',file='C3013438',revision='ATV02W5V0-HF Thru ATV02W191-HF, AQW-JTV05, REV: C',page=3,row=r'^\s*(?P<name>ATV02W[\dV]+)\(B\)-HF'+_cols('vrm','lo','hi','it','vc','ipp','ir')+r'\s+\S+\s+\S+\s*$',begins=r'ATV02W[\dV]+\(B\)',
    stem=r'^ATV02W(.*)$',pick='5V0 120 150 240 330 580'.split(),watts='200',package='CC123',name=lambda n,two:f"{n}{'B' if two else ''}-HF",double=10,notes=[_TBL,'AEC-Q101. 1000 W for 8/20 us.'],
    drawn=dict(page=2,axis='vbr',name='Fig. 6 typical junction capacitance',uni=(((4.931,1963),(461.8,29.33)),((4.931,703.6),(9.903,277.8),(19.61,113.7),(34.33,54.98),(54.86,30.09),(82.59,17.88),(120.9,11.06),(177.6,6.836),(439.6,2.196))),
        bi=(((4.884,1023),(14.93,355.5),(26.36,217.8),(461.5,17.68)),((4.979,495.5),(7.644,310.3),(12.13,184.7),(19.96,104.6),(34.17,56.37),(61.01,28.92),(114.,14.14),(461.2,2.924))),unc='vector path read from the PDF, straight in log-log between the vertices, about 3 %'),
    common=f'ppk_W|1|//200|1|{LONG}, 25 C\npd_W|1|//0.4|1|infinite heatsink at 75 C\ntj_max_C|1|-55//150|1|operating junction temperature range\ntheta_ja_K_W|1|/200/|1|typical, 10 x 10 mm copper pads',
    uni='ifsm_A|1|//20|1|8.3 ms half sine wave\nvf_V|1|//3.5|1|25 A\nvf_at_A|1|/25/|1|')
# ---- Eaton
_p24 = 'p. 4 "Land Pattern": '
pp.P.update(
 EA323=package('SOD-323 (Eaton)',[1.7,1.3,1.],TWO(2.2,.8,.8),_p24+'pads 0.80 mm square, 3.00 mm over both; body middles of the table, height maximum'),
 EA523=package('SOD-523 (Eaton)',[1.2,.8,.7],TWO(1.4,.4,.4),_p24+'pads 0.40 mm square, 1.80 mm over both; body middles of the table, height maximum'),
 EA0201=package('0201 (Eaton TVSA)',[.6,.3,.35],TWO(.53,.3,.45),'p. 2 "Recommended Pad Layout": pads 0.30 x 0.45 mm, gap 0.23 mm, 0.83 mm over both; body nominal, height maximum'),
 EA0402=package('0402 (Eaton TVSA)',[1.,.5,.6],TWO(1.12,.61,.51),'p. 2 "Recommended Pad Layout": pads 0.61 x 0.51 mm, gap 0.51 mm, 1.70 mm over both; body nominal, height maximum'),
 EA_SMA=package('SMA (Eaton)',[4.4,2.8,2.44],TWO(4.3,2.,1.8),'p. 2 pad layout: pads 2.00 x 1.80 mm, gap 2.30 mm; body middles of the table, height maximum',BAND),
 EA_SMB=package('SMB (Eaton)',[4.55,3.62,2.4],TWO(4.8,2.2,2.3),'p. 2 pad layout: pads 2.20 x 2.30 mm, gap 2.60 mm; body middles of the table, height maximum',BAND),
)
def _sts(code,rev,fam,package,tail,pairs,net=_bi,kind='one-line {} bidirectional',gaps={},**more):
    f = own('Eaton',code,rev,lcsc=True,package=package,net=net,rows='''vrwm_V|{p}|//{v}|1|
vbr_V|{p}|{b}|1|1 mA
vbr_at_mA|{p}|/1/|1|
ir_uA|{p}|//{ir}|1|{v} V
cj_pF|{p}|/{c}|1|0 V, 1 MHz
ipp_A|{p}|//{i}|1|8/20 us; the highest current with a clamping voltage
ppk_W|2|//{w}|1|8/20 us
esd_contact_kV|2|{ec}//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|{ea}//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//125|1|operating junction temperature range''',gaps=_SLOPE|dict(cj_vs_vr=_NOCV)|gaps,family=fam,**more)
    for name,col,typ,most in pairs:
        points = [(i,(t or m)) for i,t,m in most if t or not typ]
        f(name,what=kind.format(f"{col['v']} V, {col['c'].split('/')[0]} pF")+f' ESD and surge protection diode in {tail}',col=dict(col,i=f'{most[-1][0]:g}'),
            clamp=[int(col['p']),SURGE+(', typical' if typ else ', maxima'),'typ' if typ else 'max',*points],**(dict(limit=(most[-1][0],most[-1][2]),both=[q for q in most if q[2]]) if typ else {}))
_e30 = dict(w='400',ec='30',ea='30')
_sts('C2612968','STS321XXXBXX1, Technical Data 11151, Effective September 2020','Eaton STS321','EA323','SOD-323',[
 ('STS321050B331',_e30|dict(p='2',v='5',b='5.5//',ir='1',c='33/75'),0,[(1.,'','9'),(22.,'','18')]),
 ('STS321120B301',_e30|dict(p='2',v='12',b='13.3//',ir='1',c='30/45'),0,[(1.,'','19'),(12.,'','33')]),
 ('STS321150B351',_e30|dict(p='3',v='15',b='16.7//',ir='1',c='35/40'),0,[(1.,'','23'),(10.,'','33')]),
 ('STS321240B301',_e30|dict(p='3',v='24',b='26.7//',ir='1',c='30/35'),0,[(1.,'','40'),(8.,'','50')]),
 ('STS321360B141',_e30|dict(p='3',v='36',b='40/42/47.6',ir='0.2',c='14/25'),1,[(1.,'45','60'),(6.,'60','70')])])
_sts('C3713018','STS521XXXBXXX, Technical Data 11153, Effective September 2020','Eaton STS521','EA523','SOD-523',[
 ('STS521050BL90',dict(w='20',ec='8',ea='15',p='2',v='5.0',b='6.0//',ir='1',c='0.9/1.5'),0,[(1.,'','13')]),
 ('STS521050B250',dict(w='40',ec='15',ea='20',p='2',v='5.0',b='6.0//',ir='2',c='2.5/4'),1,[(2.,'12.5','13.5')]),
 ('STS521050B750',dict(w='100',ec='30',ea='30',p='3',v='5.0',b='5.5//',ir='0.1',c='7.5/15'),1,[(1.,'9','10'),(5.,'13','15.5')]),
 ('STS521033B950',dict(w='60',ec='25',ea='30',p='3',v='3.3',b='3.6//',ir='1',c='9.5/15'),1,[(1.,'6','8'),(4.5,'9','12')]),
 ('STS521050B331',dict(w='350',ec='20',ea='25',p='3',v='5.0',b='5.5//',ir='1',c='33/75'),1,[(1.,'7.5','9.0'),(20.,'12','18')])])
for _n,_c,_s in (('TVSA02V05C004','4','0201'),('TVSA04V05C006','6','0402')):
    own('Eaton','C2441614','TVSA, Technical Data DS4072, Effective June 2017',lcsc=True,package='EA'+_s,net=_bi,rows=f'''vrwm_V|1|//5|1|
vbr_V|1|/10/|1|1 mA; the sheet does not say whether typical or limit
vbr_at_mA|1|/1/|1|
ir_uA|1|//1|1|the leakage that defines the stand-off voltage; the table has typically below 10 nA
cj_pF|1|/{_c}/|1|0 V, 1 MHz
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge''',gaps=_SLOPE|dict(cj_vs_vr=_NOCV,ipp_A='The sheet gives a clamping voltage at 1 A and no rated pulse current.',ppk_W='The sheet gives no pulse power.',tj_max_C='The sheet gives no junction temperature.'),
        family='Eaton TVSA')(_n,what=f'one-line 5 V, {_c} pF bidirectional ESD protection diode in {_s}',clamp=[1,SURGE+', maximum','max',(1.,'17')])
for _n,_f,_r,_w,_pd,_if,_ja,_pick,_hdr in (('P4SMA','C37272851','P4SMA, Technical Data 11211, Effective March 2022','400','3.3','60','120','6-8 12 18 33','EA_SMA'),('P6SMB','C3720348','P6SMB, Technical Data 11212, Effective November 2020','600','5.0','100','100','6-8 11 24 43','EA_SMB')):
    series('Eaton '+_n,maker='Eaton',dir='lcsc',file=_f,revision=_r,page=3,row=rf'^\s*(?P<name>{_n}[\d-]+)A\s+{_n}[\d-]+CA\s+\S+\s+\S+'+_cols('vrm','ir','lo','hi','it','vc','ipp')+r'\s*$',begins=_n+r'[\d-]+A\s',
        stem=rf'^{_n}(.*)$',pick=_pick.split(),watts=_w,package=_hdr,name=lambda n,two:f"{n}{'C' if two else ''}A",double=10,notes=[_TBL],
        common=f'ppk_W|2|//{_w}|1|{LONG}, 25 C\npd_W|2|//{_pd}|1|steady state, lead at 75 C\ntj_max_C|2|-55//150|1|operating junction temperature range\ntheta_ja_K_W|2|/{_ja}/|1|typical',
        uni=f'ifsm_A|2|//{_if}|1|8.3 ms half sine wave\nvf_V|2|//5.0|1|100 A\nvf_at_A|2|/100/|1|',gaps=dict(cj_pF='The sheet gives no capacitance.',cj_vs_vr=_NOCV))
# ---- Wayon
pp.P.update(
 WY_DFN=package('DFN1006-2L (Wayon)',[1.,.6,.55],TWO(.65,.35,.6),'p. 5 "Land Pattern": pads 0.35 x 0.60 mm, gap 0.30 mm, 1.00 mm over both; body nominal, height maximum'),
 WY_923=package('SOD-923 (Wayon)',[.8,.6,.45],TWO(.95,.45,.45),'p. 4 land pattern: pads 0.45 mm square, 1.40 mm over both; body middles, height maximum'),
 WY_323=package('SOD-323 (Wayon)',[1.7,1.3,1.],TWO(2.2,.8,.8),'p. 4 "Mounting Pad": pads 0.80 mm square, 3.00 mm over both; body middles, height maximum'),
 WY_SMC=package('SMC (Wayon)',[7.,5.905,2.7],TWO(6.6,2.4,3.3),'p. 4 "Recommended Solder Pad Layout": pads 2.4 x 3.3 mm, gap 4.2 mm; body middles, height maximum',BAND),
 WY_SMB=package('SMB (Wayon)',[4.425,3.62,2.6],TWO(4.9,2.16,2.26),'p. 5 "Recommended Solder Pad Layout": pads 2.16 x 2.26 mm, gap 2.74 mm; body middles, height maximum',BAND),
)
def _we(code,rev,mpn,what,package,v,b,ir,c,r,esd,i,w,clamp,most,extra='',**more):
    f = own('Wayon',code,f'{mpn}, Document: {rev}',lcsc=True,package=package,net=_bi,rows=f'''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//{ir[0]}|{ir[1]}|{v} V, 25 C
cj_pF|2|/{c}|1|0 V, 1 MHz
rdyn_ohm|2|/{r}/|1|TLP, 0.2/100 ns, best fit from 4 A to 16 A
ipp_A|2|//{i}|1|8/20 us
ppk_W|2|//{w}|1|8/20 us
esd_contact_kV|1|{esd[1]}//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|{esd[0]}//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//125|1|operating temperature, symbol TJ'''+extra,family='Wayon '+mpn)
    f(mpn,what=what,clamp=clamp,**(dict(limit=most) if most else {}),**more)
_t416 = lambda a,b:f'\nvclamp_tlp_4A_V|2|/{a}/|1|4 A, 0.2/100 ns pulse\nvclamp_tlp_16A_V|2|/{b}/|1|16 A, 0.2/100 ns pulse'
_we('C3039401','W03010289, Rev: D','WE05DGCF-B','one-line 5 V, 0.18 pF bidirectional ESD protection diode in DFN1006','WY_DFN','5','6//',('200','1e-3'),'0.18/0.3','1.5',('12','12'),'3','70',[2,SURGE+', typical','typ',(1.,'10'),(3.,'20')],(3,'23'),cj=(3,3,((0.,0.1782),(1.,0.1602),(2.,0.1476),(3.,0.144),(4.,0.1458),(5.,0.1548)),'typical; normalised figure times the typical capacitance of the table'))
_we('C2843512','W03010020, Rev: D','WE05DUCF-B','one-line 5 V, 0.5 pF bidirectional ESD protection diode in DFN1006','WY_DFN','5','6//',('150','1e-3'),'0.5/0.8','1.15',('15','10'),'3','60',[2,SURGE+', maximum','max',(3.,'20')],None,_t416('14.2','28'),cj=(3,3,((0.,0.5),(.75,0.409),(1.5,0.3885),(2.25,0.405),(3.,0.414),(3.75,0.4215),(4.5,0.493),(5.,0.565)),'typical; normalised figure times the typical capacitance of the table'))
_we('C3039410','W03010259, Rev:D','WE05DRF-B','one-line 5 V, 0.3 pF bidirectional ESD protection diode in DFN1006','WY_DFN','5','6//10',('200','1e-3'),'0.3/0.5','1.0',('20','20'),'4','80',[2,SURGE+', typical','typ',(4.,'17')],(4,'20'),_t416('13','25'),cj=(3,3,((0.,0.3),(.75,0.291),(1.5,0.2892),(2.25,0.2928),(3.,0.2988),(3.75,0.3075),(4.56,0.3393),(5.,0.363)),'typical; normalised figure times the typical capacitance of the table'))
_we('C3039411','W03010077, Rev: C','WE05DF-BH','one-line 5 V, 14 pF, 9 A bidirectional ESD and surge protection diode in DFN1006','WY_DFN','5','5.6//',('200','1e-3'),'14/18','0.2',('30','30'),'9','77',[2,SURGE+', typical','typ',(9.,'8.5')],(9,'10'),'\nvclamp_8_20us_1A_V|2|//7.5|1|1 A, 8/20 us'+_t416('6.3','8.7'),cj=(3,3,((0.,14.),(.7546,13.39),(1.505,12.36),(2.255,11.32),(3.005,10.7),(3.755,10.22)),'1 MHz, normalised figure times the typical 14 pF, up to 3.8 V',1.,'vector path read from the PDF'))
_we('C3039405','W03010016, Rev: E','WE12DF-B','one-line 12 V, 7 pF, 4 A bidirectional ESD and surge protection diode in DFN1006','WY_DFN','12','13.3//',('200','1e-3'),'7/12','0.36',('30','30'),'4','100',[2,SURGE+', typical','typ',(4.,'18')],(4,'25'),_t416('13.7','18'),cj=(3,3,0,'1 MHz, normalised figure times the typical 7 pF',7.))
_we('C5247940','W0301011, Rev: E','WE05D9-B','one-line 5 V, 8 pF, 5 A bidirectional ESD and surge protection diode in SOD-923','WY_923','5.0','6.0//',('0.2','1'),'8/9.6','0.3',('30','30'),'5','80',[2,SURGE+', typical','typ',(1.,'9'),(5.,'9.5')],(5,'12'),cj=(3,3,((0.,8.0),(1.,6.64),(2.,6.0),(3.,5.76),(3.7,5.72),(4.5,5.84),(5.,6.4)),'typical; normalised figure times the typical capacitance of the table'))
own('Wayon','C607966','WS03DLC-B, Document: W0301117, Rev: C',lcsc=True,package='WY_323',net=_bi,rows='''vrwm_V|2|//3.3|1|
vbr_V|2|4.0//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|3.3 V
cj_pF|2|/1/|1|0 V, 1 MHz
ipp_A|2|//20.0|1|8/20 us
ppk_W|2|//350|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//150|1|operating temperature, symbol TJ''',gaps=_SLOPE,notes=['The feature list also claims ESD protection above 40 kV.'],family='Wayon WS03DLC-B')('WS03DLC-B',what='one-line 3.3 V, 1 pF, 20 A bidirectional ESD and surge protection diode in SOD-323',
    clamp=[2,SURGE+', maxima','max',(1.,'7.0'),(20.,'19.0')],cj=(3,3,((0.,.97),(.5,.94),(1.,.9),(1.5,.86),(2.,.83),(2.5,.81)),'1 MHz, typical, Figure 4',1.,_EYE.format(3)))
_nocvr = 'The figure gives the capacitance at 0 V only.'
for _k,_f,_rev,_pg,_hdr,_begin,_pick,_stem,_name,_w,_pk,_if,_pd,_u,_b in (
    ('Wayon 5.0SMDJ','C5247938','5.0SMDJxx(C)A, Document: W03020011, Rev: E',2,r'^\s*(?P<name>5\.0SMDJ[\d.]+)A\s+5\.0SMDJ[\d.]+CA',r'5\.0SMDJ[\d.]+A\s','12 24 36 58',r'^5\.0SMDJ(.*)$',lambda n,two:f"{n}{'C' if two else ''}A",'5000','WY_SMC','300','6.5',((12.1,17800),(202,1120)),((12.6,12000),(202,610))),
    ('Wayon WSxxP6SMB','C5247932','WSxxP6SMB(-B), Document: W03020006, Rev: F',(2,3),r'^\s*(?P<name>WS[\d.]+P6SMB)\s+WS[\d.]+P6SMB-B',r'WS[\d.]+P6SMB\s','5.0 12 24 58',r'^WS(.*)P6SMB$',lambda n,two:f"{n}{'-B' if two else ''}",'600','WY_SMB','100','5.0',((6.26,4510),(564,143)),((6.08,2830),(564,70)))):
    series(_k,maker='Wayon',dir='lcsc',file=_f,revision=_rev,page=_pg,row=_hdr+_cols('vrm','lo','hi','it','vc','ipp','ir')+r'\s*$',begins=_begin,stem=_stem,pick=_pick.split(),watts=_w,package=_pk,name=_name,double=10,notes=[_TBL],
        drawn=dict(page=3 if _w=='5000' else 4,axis='vbr',name='Figure 4 typical junction capacitance',uni=(_u,None),bi=(_b,None),unc=_EYE.format(6)),
        common=f'ppk_W|1|//{_w}|1|{LONG}, 25 C\npd_W|1|//{_pd}|1|infinite heat sink at 50 C\ntj_max_C|1|-65//150|1|operating junction temperature range',
        uni=f'ifsm_A|1|//{_if}|1|8.3 ms half sine wave',gaps=dict(vf_V='The sheet gives no forward voltage.',theta_ja_K_W='The sheet gives no thermal resistance to ambient.',cj_vs_vr=_nocvr))
# ---- Leiditech
pp.P.update(
 LD_DFN=package('DFN1006DN (Leiditech)',[1.,.6,.5],None,'p. 3 outline: body 0.95-1.05 x 0.55-0.65 mm, at most 0.50 mm high; no land pattern is printed'),
 LD_323=package('SOD-323 (Leiditech)',[1.65,1.3,1.1],TWO(2.35,.8,.8),'p. 4 "Suggested Land Pattern": pads 0.80 mm square, 3.15 mm over both; body middles, height maximum'),
 LD_23=package('SOT-23 (Leiditech)',[2.9,1.3,1.11],pp.SOT23(2.,1.9,.9,.8),'p. 3 "Soldering Footprint": pads 0.80 x 0.90 mm, 0.95 mm to the centre line, rows 2.00 mm apart; body nominal, height maximum'),
 LD_363=package('SOT-363 (Leiditech)',[2.,1.25,1.1],pp.SIX(1.85,.65,.85,.4),'p. 3 "Suggested Land Pattern": pads 0.40 x 0.85 mm, pitch 0.65, rows 1.85 mm apart, 2.70 mm over both; body nominal, height maximum'),
)
def _ld(code,rev,mpn,what,package,net,v,b,c1,vc,i,ir,c,w,esd,tj,**more):
    own('Leiditech',code,f'{mpn}, {rev}',lcsc=True,package=package,net=net,rows=f'''vrwm_V|2|//{v}|1|
vbr_V|2|/{b}/|1|1 mA; the table does not say whether typical or limit
vbr_at_mA|2|/1/|1|
ir_uA|2|//{ir}|1|{v} V, taken as the stand-off voltage
cj_pF|2|/{c}/|1|the sheet states neither bias nor frequency
ipp_A|2|//{i:g}|1|8/20 us; the current of the highest clamping voltage
ppk_W|1|//{w}|1|8/20 us
esd_contact_kV|1|{esd[1]}//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|{esd[0]}//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-55//{tj}|1|operating temperature, symbol TJ''',gaps=_SLOPE|({} if 'cj' in more else dict(cj_vs_vr=_NOCV)),family='Leiditech '+mpn)(mpn,what=what,clamp=[2,SURGE+', maximum; the column at 1 A is not marked as typical or maximum','max',(1.,c1),(i,vc)],**more)
_ld('C384841','Rev : 01.06.2014','ULC0511CDN','one-line 5 V, 0.35 pF bidirectional ESD protection diode in DFN1006','LD_DFN',_bi,'5','6','15','30',3.,'1','0.35','80',('30','30'),'150',notes=['The feature list claims 12 A for 8/20 us; the table stops at 3 A.'])
_ld('C384882','Rev : 01.06.2014','SMC24','two-line 24 V, 25 pF bidirectional ESD and surge protection diode for CAN in SOT-23','LD_23',lines('1 2','3','bidirectional'),'24','27','40','45',5.,'0.2','25','300',('30','30'),'125')
_ld('C5180086','Rev 2.0 : 12.01.2019','JEB05C','one-line 5 V, 0.6 pF, 18 A bidirectional ESD and surge protection diode in SOD-323','LD_323',_bi,'5','6','10','20',18.,'0.2','0.6','350',('30','30'),'125',cj=(3,0,0,'typical'),notes=['TUSD05FB of the same maker has the same table and package.','The figure has lower clamping voltages: 6.5 V at 1 A and 14.2 V at 17 A.'],ambiguities=[dict(kind='document',keys=['ppk_W'],says='The features on p. 1 give 450 W peak pulse power (8/20 us), the table of absolute maximum ratings 350 W.',used='350 W, the rating.')])
_ld('C490608','Rev : 01.06.2014','LC0504F','four-line 5 V, 0.8 pF ESD protection array with supply pin in SOT-363','LD_363',rails('1 3 4 6','2','5'),'5','6','15','20',5.,'0.5','0.8','100',('15','8'),'125')
pp.P.update(BK_523=package('SOD-523 (Brightking)',[1.2,.8,.7],TWO(1.35,.55,.5),'p. 4 "Recommended Soldering Pad Layout": pads 0.55 x 0.50 mm, gap 0.80 mm, 1.90 mm over both; body middles, height maximum'))
own('Brightking','C78433','SBD52C05L01, Revision 13-Jan-16',lcsc=True,package='BK_523',net=_bi,rows='''vrwm_V|2|//5|1|
vbr_V|2|5.6//8|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//5|1|5 V
cj_pF|2|/30/|1|0 V, 1 MHz
ppk_W|1|//150|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-55//150|1|storage and operating temperature range, symbol TJ''',gaps=_SLOPE|dict(cj_vs_vr=_NOCV,ipp_A='The sheet gives a pulse power and no pulse current; Figure 3 is drawn up to 5 A.'),
    notes=['Figure 3 has about 9.8 V at 1 A and 19.5 V at 5 A for 8/20 us.'],family='Brightking SBD52C05L01')('SBD52C05L01',what='one-line 5 V, 30 pF bidirectional ESD protection diode in SOD-523',clamp=[2,SURGE+', maximum','max',(1.,'9.8')])
# ---- Semtech uClamp0571P to uClamp3671P, RClamp7534P, RClamp0582B
pp.P.update(
 SEM_SGP1610=package('SGP1610N2 (Semtech)',[1.6,1.,.55],TWO(1.225,.625,1.),'p. 12 "Land Pattern": pads 0.625 x 1.00 mm, rows 1.225 mm apart, 1.85 mm over both; body nominal, height maximum'),
 SEM_SGP2010=package('SGP2010N5 (Semtech)',[2.,1.,.55],[[1,-.8,.425,.2,.6],[2,0,.425,.2,.6],[3,.8,.425,.2,.6],[4,.4,-.425,.2,.6],[5,-.4,-.425,.2,.6]],'p. 6 "Land Pattern - SGP2010N5": pads 0.20 x 0.60 mm, pitch 0.80 mm in the row of three and the row of two, offset 0.40 mm, rows 0.85 mm apart, 1.45 mm over both; it carries no numbers, which are those of the outline: pin 1 at the mark lower left in the top view, 2 beside it, 5 (N) next to pin 1 in the other row; body nominal, height maximum'),
 SEM_SC75=package('SC-75 (Semtech)',[1.6,.8,.9],pp.SOT23(1.4,1.,.8,.4),'p. 6 "Land Pattern - SC75 3L": pads 0.40 x 0.80 mm, 1.00 mm apart, rows 1.40 mm apart, 2.20 mm over both; body nominal of p. 1, height maximum'),
)
for _m,_v,_pg,_b,_i,_pts,_r,_c,_x in (('0571','5',2,'6/7/9','80',((40.,'10'),(80.,'15')),'0.05','675',''),('0871','8',2,'9.5/11/13','65',((10.,'15'),(65.,'23')),'0.05','475',''),
        ('1271','12',3,'14/16/19','45',((10.,'22'),(45.,'30')),'0.05','275',''),('1871','18',4,'20/22/25','35',((10.,'28'),(35.,'45')),'0.10','225',''),
        ('2671','26',5,'29/32/35','23',((10.,'50'),(23.,'65')),'0.15','155','5'),('3671','36',6,'37//44','18',((2.,'48'),(18.,'80')),'0.29','150','')):
    own('Semtech','C512387','uClamp0571P - uClamp3671P, Final Datasheet Rev 8.0, Revision Date 1/11/2018',lcsc=True,package='SEM_SGP1610',net=one(),rows=f'''vrwm_V|{_pg}|//{_v}|1|
vbr_V|{_pg}|{_b}|1|1 mA
vbr_at_mA|{_pg}|/1/|1|
ir_uA|{_pg}|//100|1e-3|{_x or _v} V, 25 C{'; the sheet prints 5 V here, probably a slip for the stand-off voltage' if _x else ''}
cj_pF|{_pg}|//{_c}|1|0 V, 1 MHz
rdyn_ohm|{_pg}|/{_r}/|1|TLP, 0.2/100 ns, from 4 A to 16 A
ipp_A|{_pg}|//{_i}|1|8/20 us
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|30//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-40//125|1|printed as operating temperature, symbol TJ''',gaps=dict(cj_vs_vr=_NOCV,vf_V='Not in the table; the forward figure on p. 7, for the family, has 0.9 V at 1 A and 4.2 V at 80 A (8/20 us).',ppk_W='The sheet gives 1200 to 1500 W (8/20 us) for the whole family.'),
        family='Semtech uClamp0571P to uClamp3671P')(f'UCLAMP{_m}P.TNT',what=f'one-line {_v} V, {_i} A unidirectional surge protection diode in 1.6 x 1.0 mm',clamp=[_pg,SURGE+', maxima','max',*_pts])
own('Semtech','C841237','RClamp7534P, Final Datasheet Rev 4.1, 6/13/2018',lcsc=True,package='SEM_SGP2010',net=lines('1 3 4 5','2','bidirectional'),rows='''vrwm_V|2|//5|1|any I/O to GND
vbr_V|2|6.5/9.7/11.5|1|1 mA, any I/O to GND
vbr_at_mA|2|/1/|1|
ir_uA|2|/5/100|1e-3|5 V, any I/O to GND
cj_pF|2|/0.19/0.22|1|0 V, 1 MHz
rdyn_ohm|2|/1.0/|1|TLP, 0.2/100 ns, from 4 A to 16 A
vclamp_tlp_4A_V|2|/14/|1|4 A, 0.2/100 ns pulse
vclamp_tlp_16A_V|2|/24/|1|16 A, 0.2/100 ns pulse
ipp_A|2|//4|1|8/20 us
esd_contact_kV|2|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|25//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-40//85|1|printed as operating temperature, symbol TJ''',gaps=dict(cj_vs_vr='The figure is flat within its reading error and was not taken.',ppk_W='The sheet gives no pulse power.'),
    notes=['The schematic has steering diodes from every pin, pin 2 (GND) included, to an internal clamp; both directions therefore clamp alike (TLP figures: 14 V at 3 A positive, 13.9 V at 2.9 A negative), and the part is taken as two-way lines.'],
    family='Semtech RClamp7534P')('RCLAMP7534P.TNT',what='four-line 5 V, 0.19 pF ESD protection array for USB 3.1 and HDMI 2.0 in 2.0 x 1.0 mm',clamp=[2,SURGE+', maxima','max',(1.,'15'),(4.,'25')])
own('Semtech','C841193','RClamp0582B, Final Datasheet Rev 3.0, 8/7/2017',lcsc=True,package='SEM_SC75',net=lines('1 2','3'),rows='''vrwm_V|2|//5|1|pin 1 or 2 to pin 3
vbr_V|2|6//11|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|5 V, 25 C, pin 1 or 2 to pin 3 and between pins 1 and 2
cj_pF|2|//1.2|1|pin 1 or 2 to pin 3, 0 V, 1 MHz
cj_line_line_pF|2|/0.5/0.8|1|pin 1 to pin 2, 0 V, 1 MHz
rdyn_ohm|2|/0.52/|1|TLP, 0.2/100 ns, from 4 A to 16 A
vclamp_tlp_4A_V|2|/14/|1|4 A, 0.2/100 ns pulse
vclamp_tlp_16A_V|2|/20/|1|16 A, 0.2/100 ns pulse
ipp_A|2|//15|1|8/20 us
ppk_W|2|//300|1|8/20 us
esd_contact_kV|2|25//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|30//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-40//105|1|printed as operating temperature, symbol TJ''',gaps=dict(vf_V='Not in the table; a figure on p. 4 has the forward voltage for 8/20 us.'),
    family='Semtech RClamp0582B')('RCLAMP0582B.TCT',what='two-line 5 V, 1.2 pF (maximum), 15 A ESD and surge protector for USB 2.0 in SC-75',clamp=[2,SURGE+', maxima','max',(5.,'15'),(15.,'20')],cj=(3,3,((0.,.8918),(.75,.808),(1.5,.794),(2.25,.826),(3.,.859),(3.75,.854),(4.5,.856)),'pin 1 or 2 to pin 3, typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
# ---- Prisemi
_pl = '"Suggested PCB Layout": '
pp.P.update(
 PR_DFN=package('DFN1006-2L (Prisemi)',[1.,.6,.5],TWO(.7,.4,.6),_pl+'pads 0.40 x 0.60 mm, 1.10 mm over both; body middles, height maximum'),
 PR_323=package('SOD-323 (Prisemi)',[1.75,1.3,1.],TWO(2.2,.8,.9),'p. 4 '+_pl+'pads 0.80 x 0.90 mm, 3.00 mm over both; body middles, height maximum',BAND),
 PR_323N=package('SOD-323 (Prisemi, PTVSHC3D7VU)',[1.75,1.3,1.],TWO(2.5,.5,.4),'p. 5 pads 0.50 x 0.40 mm, 3.00 mm over both; body middles, height maximum',BAND),
 PR_123=package('SOD-123FL (Prisemi, PTVSHC1DF7VBH)',[2.7,1.75,1.2],TWO(3.2,1.2,1.2),'p. 5 "The recommended mounting pad size": pads 1.2 x 1.2 mm, gap 2.0 mm; body middles, height maximum'),
 PR_123T=package('SOD-123FL (Prisemi, PTVSHC1TF24VBH)',[2.9,1.8,1.],TWO(3.2,1.2,1.4),'p. 5 pads 1.2 x 1.4 mm, gap 2.0 mm; body typical, height maximum'),
)
def _pri(code,rev,mpn,what,package,v,b,c,clamp,w,esd,tj,ir='1',ipp=None,two=True,extra='',ippk='/',**more):
    gaps = _SLOPE|({} if 'cj' in more else dict(cj_vs_vr=_NOCV))|({} if two else dict(vf_V='The sheet gives no forward voltage.'))|({} if ipp else dict(ipp_A='The table gives clamping voltages up to the highest current of vclamp_vs_ipp and no rated current.'))
    own('Prisemi',code,f'{mpn}, {rev}',lcsc=True,package=package,net=_bi if two else one(),rows=f'''vrwm_V|2|//{v}|1|
vbr_V|2|{b}|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//{ir}|1|{v} V
cj_pF|2|{c}|1|0 V, 1 MHz
ppk_W|2|//{w}|1|8/20 us
esd_contact_kV|1|{esd[1]}//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|{esd[0]}//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//{tj}|1|operating temperature, symbol TJ'''+(f'\nipp_A|2|{ippk}{ipp}|1|8/20 us' if ippk=='//' else f'\nipp_A|2|/{ipp}/|1|8/20 us, printed as typical' if ipp else '')+extra,gaps=gaps|more.pop('gaps',{}),family='Prisemi '+mpn)(mpn,what=what,clamp=[2,SURGE+(', typical' if clamp[0]=='typ' else ', maxima'),*clamp],**more)
_e3 = ('30','30')

_pri('C110704','Rev.06.4','PESDUC2FD5VB','one-line 5 V, 0.3 pF bidirectional ESD protection diode in DFN1006','PR_DFN','5','5.6//8.5','/0.3/0.5',['max',(1.,'10'),(3.,'15'),(5.,'21')],'100',('15','12'),'150',ipp='5.5',extra='\nrdyn_ohm|3|/0.63/|1|written into the transmission line pulse figure')
_pri('C110694','Rev.06.5','PESDNC2FD5VB','one-line 5 V, 15 pF bidirectional ESD protection diode in DFN1006','PR_DFN','5','5.6/6.7/7.8','/15/20',['max',(1.,'10'),(3.,'13'),(5.,'15')],'80',_e3,'150',ipp='5.5')
_pri('C110692','Rev.06.3','PESDNC2FD12VB','one-line 12 V, 8 pF bidirectional ESD protection diode in DFN1006','PR_DFN','12','14//','/8/15',['max',(1.,'22'),(4.,'27')],'90',_e3,'150',extra='\nrdyn_ohm|3|/0.80/|1|written into the transmission line pulse figure')
_pri('C226257','Rev.06.7','PESDNC3D5VB','one-line 5 V, 85 pF, 350 W bidirectional ESD and surge protection diode in SOD-323','PR_323','5','6//8','/85/',['max',(1.,'9.2'),(5.,'11'),(24.,'23')],'350',_e3,'150')
_pri('C496538','Rev.06.3','PESDHC3D3V3U','one-line 3.3 V, 280 pF, 280 W unidirectional ESD and surge protection diode in SOD-323','PR_323','3.3','5//','/280/',['max',(1.,'6.5'),(5.,'7.4'),(15.,'9.0')],'280',_e3,'150',two=False)
_pri('C110753','Rev.06.0','PTVSHC3D7VU','one-line 7 V, 500 pF, 1100 W unidirectional surge protection diode in SOD-323','PR_323N','7','8//9.5','470/500/550',['typ',(60.,'18')],'1100',_e3,'125',two=False,limit=(60,'25'),cj=(3,3,((0.,500.),(7.,394.)),'0 V to 7 V, typical, Figure 4',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
_pri('C169333','Rev.06.5','PESDHC2FD7VU','one-line 7 V, 73 pF, 230 W unidirectional ESD and surge protection diode in DFN1006','PR_DFN','7','8.1/8.2/9.0','/73/',['typ',(15.,'16.5')],'230',_e3,'125',two=False,cj=(3,3,((0.,73.),(1.25,69.),(2.5,65.)),'1 MHz, Figure 4, drawn up to 2.5 V only',1.,_EYE.format(3)))
_pri('C110751','Rev.06.1','PTVSHC1DF7VBH','one-line 7 V, 520 pF, 3700 W bidirectional surge protection diode in SOD-123FL','PR_123','7','/7.8/','/520/550',['typ',(185.,'19')],'3700',_e3,'150',ir='200',limit=(185,'22'),cj=(3,3,((0.,546.1),(.87,543.7),(2.5,538.9),(3.7,536.5),(5.07,534.1),(7.,532.5)),'typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
_pri('C312240','Rev.06.1','PTVSHC1TF24VBH','one-line 24 V, 315 pF, 6500 W bidirectional surge protection diode in SOD-123FL','PR_123T','24','26//30','/315/',['typ',(140.,'33'),(185.,'35')],'6500',_e3,'150',limit=(185,'38'),ipp='185',ippk='//',both=((140.,'33','34'),),cj=(3,3,((0.,315),(.8,285),(2.,250),(4.,223),(5.5,201),(8.,186),(12.,168),(16.,157),(20.,147),(24.,142)),'typical'))
# ---- Eaton STS321 unidirectional, STS232 arrays
pp.P.update(
 EA323U=package('SOD-323 (Eaton)',[1.7,1.3,1.],TWO(2.2,.8,.8),_p24+'pads 0.80 mm square, 3.00 mm over both; body middles of the table, height maximum',BAND),
 EA23=package('SOT-23 (Eaton)',[2.9,1.3,1.15],pp.SOT23(2.02,1.9,.8,.8),_p24+'pads 0.80 mm square, 0.95 mm to the centre line, rows 2.02 mm apart; body middles of the table, height maximum'),
)
_novf = dict(vf_V='The sheet gives no forward voltage.')
_e35 = dict(w='350',ec='30',ea='30')
_sts('C2612970','STS321XXXUXXX, Technical Data 11152, Effective September 2020','Eaton STS321 unidirectional','EA323U','SOD-323',[
 ('STS321033U202',_e35|dict(p='2',v='3.3',b='4//',ir='5',c='200/250'),1,[(1.,'5.5','6.5'),(25.,'10','15')]),
 ('STS321050U182',_e35|dict(p='2',v='5.0',b='6.0//',ir='1',c='180/'),1,[(1.,'','9.0'),(22.,'12','15')]),
 ('STS321070U162',_e35|dict(p='2',v='7',b='7.5/8.5/9',ir='0.5',c='165/200'),1,[(1.,'11.5','15'),(25.,'15.5','20')]),
 ('STS321120U901',_e35|dict(p='3',v='12',b='13.3/13.5/16',ir='0.1',c='90/100'),1,[(1.,'15','18'),(15.,'21','24')]),
 ('STS321150U751',_e35|dict(p='3',v='15',b='16/17/19',ir='0.2',c='75/90',ec='25'),1,[(1.,'20','23'),(13.,'27','30')]),
 ('STS321240U401',_e35|dict(p='3',v='24',b='26.4/28/32',ir='0.1',c='40/70'),0,[(1.,'','32'),(8.,'','45')]),
 ('STS321360U351',dict(w='500',ec='8',ea='15',p='3',v='36',b='39//',ir='0.1',c='35/45'),1,[(1.,'45','55'),(6.,'60','65')])],
 net=one(),kind='one-line {} unidirectional',gaps=_novf,notes=['The feature list says bidirectional; the title of the curves, the diagram and the ordering code say unidirectional.'])
_e81 = dict(w='350',ec='8',ea='15')
_sts('C3706078','STS232XXXBXXX, Technical Data 11147, Effective September 2020','Eaton STS232','EA23','SOT-23',[
 ('STS232033B102',_e81|dict(p='2',v='3.3',b='3.6//',ir='1',c='100/'),0,[(1.,'','8'),(20.,'','26')]),
 ('STS232050B751',_e81|dict(p='2',v='5.0',b='5.5//',ir='1',c='75/'),0,[(1.,'','9.8'),(18.,'','16.7')]),
 ('STS232120B301',_e81|dict(p='3',v='12',b='13.3//',ir='1',c='30/'),0,[(1.,'','19'),(12.,'','25')]),
 ('STS232150B251',_e81|dict(p='3',v='15',b='16.7//',ir='1',c='25/'),0,[(1.,'','24'),(10.,'','35')]),
 ('STS232240B151',_e35|dict(p='3',v='24',b='26.7//',ir='1',c='15/'),0,[(1.,'','43'),(6.,'','60')]),
 ('STS232360B151',_e81|dict(p='3',v='36',b='40//',ir='1',c='15/'),0,[(1.,'','60'),(6.,'','90')])],
 net=lines('1 2','3','bidirectional'),kind='two-line {} bidirectional')
# ---- JSCJ/JCET, LRC, Wayon WS03D5-B
pp.P.update(
 JS_323=package('SOD-323 (JCET)',[1.7,1.3,1.1],TWO(2.15,.7,.7),'p. 5 "SOD-323 Suggested Pad Layout": pads 0.7 mm square, centres 2.15 mm apart; body middles, height maximum',BAND),
 JS_523=package('SOD-523 (JCET)',[1.2,.8,.77],TWO(1.42,.6,.7),'p. 5 "SOD-523 Suggested Pad Layout": pads 0.6 x 0.7 mm, centres 1.42 mm apart; body middles, height maximum'),
 JS_0603=package('DFNWB0.6x0.3-2L (JCET)',[.61,.31,.34],TWO(.42,.22,.36),'p. 5 "Suggested Pad Layout": pads 0.220 x 0.360 mm, gap 0.200 mm; the drawing also prints 0.400 mm between the centres, which its pads and gap make 0.420; body middles, height maximum'),
 JS_1006=package('WBFBP-02C-A (JCET)',[1.,.6,.55],TWO(.63,.52,.55),'p. 5 "WBFBP-02C-A Suggested Pad Layout": pads 0.520 x 0.550 mm, centres 0.630 mm apart; body middles, height maximum'),
 LRC_1610=package('DFN1610-2 (LRC)',[1.6,1.,.55],TWO(1.22,.62,1.),'p. 3 "Suggested Land Pattern": pads 0.62 x 1.00 mm, centres 1.22 mm apart, 1.85 mm over both; body nominal, height maximum',BAND),
 LRC_523=package('SOD-523 (LRC)',[1.2,.8,.7],TWO(1.4,.4,.4),'p. 3 "Soldering footprint": pads 0.40 mm square, centres 1.40 mm apart; body nominal SOD-523'),
 LRC_882=package('SOD-882 (LRC)',[1.,.6,.53],TWO(.7,.4,.7),'"Soldering footprint": pads 0.40 x 0.70 mm, centres 0.70 mm apart, 1.10 mm over both; body typical, height maximum'),
 LRC_23=package('SOT-23 (LRC, LGSOT05CLT1G)',[2.92,1.3,1.11],pp.SOT23(2.,1.9,.9,.8),'p. 4 footprint: pads 0.8 x 0.9 mm, 0.95 mm to the centre line, rows 2.0 mm apart; body middles, height maximum'),
 LRC_2510=package('DFN-2510 (LRC)',[2.5,1.,.58],[*[[n,(n-3)*.5,.3875,.25,.625] for n in (1,2,4,5)],[3,0,.35,.45,.7],*[[n,(8-n)*.5,-.3875,.25,.625] for n in (6,7,9,10)],[8,0,-.4125,.45,.575]],'p. 5 "Soldering footprint": pads 0.25 x 0.625 mm, pitch 0.5 mm, 1.4 mm over both rows, middle pads 0.45 mm wide, 0.700 mm (pin 3) and 0.575 mm (pin 8) long; body nominal, height maximum'),
)
def _js(code,rev,mpn,what,package,v,b,ir,c,i,vc,w,esd,cj,typ=None,vf='',net=_bi,**more):
    own('JCET',code,f'{mpn}, {rev}',lcsc=True,package=package,net=net,rows=f'''vrwm_V|3|//{v}|1|
vbr_V|3|{b}|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|//{ir}|1|{v} V
cj_pF|3|{c}|1|0 V, 1 MHz
ipp_A|2|//{i:g}|1|8/20 us
ppk_W|2|//{w}|1|8/20 us
esd_contact_kV|2|{esd}//|1|IEC 61000-4-2 contact model
esd_air_kV|2|{esd}//|1|IEC 61000-4-2 air model
tj_max_C|2|//150|1|junction temperature'''+vf,gaps=_SLOPE,family='JCET '+mpn)(mpn,what=what,clamp=[3,SURGE+(', typical' if typ else ', maximum'),'typ' if typ else 'max',(i,typ or vc)],cj=(4,*cj,'typical'),**(dict(limit=(i,vc)) if typ else {}),**more)
_js('C2910088','Rev. - 2.1','CESD12VD3','one-line 12 V, 45 pF, 9 A unidirectional ESD protection diode in SOD-323','JS_323','12','13.3//16.5','1','/45/',9.,'24','220','25',(3,((0.,47.96),(.4589,41.77),(1.178,36.66),(2.555,31.12),(8.333,21.14))),vf='\nvf_V|3|//0.9|1|10 mA\nvf_at_A|3|/10/|1e-3|',net=one())
_js('C154987','C,May,2014','CESDB5V0D3','one-line 5 V, 27 pF, 8 A bidirectional ESD protection diode in SOD-323','JS_323','5','5.8//8.8','1','/27/',8.,'15','120','25',(2,0))
_js('C5295667','Rev. - 2.1','ESDSU5V0AE1','one-line 5 V, 0.24 pF bidirectional ESD protection diode in 0.6 x 0.3 mm','JS_0603','5','6.5//9','0.5','/0.24/0.3',4.,'25','80','15',(1,0),typ='20')
_js('C2961211','Rev. - 2.0','ESDBVD5V0D5','one-line 5 V, 3 pF bidirectional ESD protection diode in SOD-523','JS_523','5','5.6//10','1','/3/',4.,'13','52','15',(1,0))
_js('C3031894','Rev. - 2.2','ESDBL7V0D3','one-line 7 V, 9 pF bidirectional ESD protection diode in SOD-323','JS_323','7.0','8.2//','1','/9/',5.,'17','85','25',(1,0),notes=['The table also gives at least 7.0 V at 100 mA: the part snaps back a little after breakdown.'])
_js('C192163','B,Aug,2017','ESDBL5V0Y1','one-line 5 V, 12 pF bidirectional ESD protection diode in 1.0 x 0.6 mm','JS_1006','5','5.8//8.3','0.1','/12/15',4.,'10','40','25',(1,0),notes=['The clamping figure is lower: 6.6 V at 1 A and 7.5 V at 4 A.'])
def _lrc(code,rev,mpn,what,package,net,rows,clamp,**k):
    gaps = _SLOPE|dict(cj_vs_vr=_NOCV)|k.pop('gaps',{})
    own('LRC (Leshan Radio)',code,f'{mpn}, {rev}',lcsc=True,package=package,net=net,rows=rows,gaps=gaps,family='LRC '+mpn)(mpn,what=what,clamp=clamp,**k)
_lrc('C172440','May,2015 Rev.O','LTVS16H5.0T5G','one-line 5 V, 800 pF, 100 A unidirectional surge protection diode in 1.6 x 1.0 mm','LRC_1610',one(),'''vrwm_V|1|//5|1|
vbr_V|1|6//7.8|1|1 mA
vbr_at_mA|1|/1/|1|
ir_uA|1|//2|1|5 V
cj_pF|1|//800|1|0 V, 1 MHz; the table marks it as the maximum, the figure starts there
ipp_A|1|//100|1|8/20 us
ppk_W|1|//1250|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge
tj_max_C|1|//125|1|operating temperature, symbol TJ''',[1,SURGE+', maxima','max',(10.,'8.5'),(80.,'15')],gaps=dict(vf_V='The sheet gives no forward voltage.',cj_vs_vr='The labels of the capacitance axis are not evenly spaced (600, 750, 800 at equal steps); the figure was not taken.'))
_lrc('C136167','June,2015 Rev.A','LESD5Z5.0CT1G','one-line 5 V, 25 pF, 9.4 A bidirectional ESD protection diode in SOD-523','LRC_523',_bi,'''vrwm_V|2|//5|1|
vbr_V|2|5.6//7.8|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|5 V
cj_pF|2|/25/|1|the sheet states neither bias nor frequency
ipp_A|2|//9.4|1|8/20 us
ppk_W|2|//174|1|8/20 us; the features claim 200 W
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|maximum junction temperature''',[2,SURGE+', maxima','max',(5.,'11.6'),(9.4,'18.6')])
_lrc('C136182','June,2015 Rev.A','LGSOT05CLT1G','two-line 5 V, 220 pF (maximum), 17 A unidirectional ESD and surge protector in SOT-23','LRC_23',lines('1 2','3'),'''vrwm_V|2|//5|1|
vbr_V|2|6//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//5|1|5 V
cj_pF|2|//220|1|the sheet states neither bias nor frequency
ipp_A|2|//17|1|8/20 us
ppk_W|1|//300|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|maximum junction temperature''',[2,SURGE+', maxima','max',(1.,'9.8'),(5.,'12.5')],gaps=dict(vf_V='Not in the table; the sheet has a forward figure.'),cj=(3,2,((0.,134.5),(.82,105.4),(1.65,91.9),(2.48,83.5),(3.3,77.6),(4.12,72.9),(4.95,69.4)),'typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
_lrc('C2936709','Apr. 2020 Rev.F','LESD8D5.0CB1T5G','one-line 5 V, 20 pF (maximum), 10 A bidirectional ESD protection diode in SOD-882','LRC_882',_bi,'''vrwm_V|2|//5.0|1|
vbr_V|2|5.6//8|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//0.5|1|5 V
cj_pF|2|//20|1|0 V, 1 MHz
ipp_A|2|//10|1|8/20 us
ppk_W|2|//85|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|maximum junction temperature''',[2,SURGE+', maxima','max',(1.,'8.5'),(8.,'9')])
_lrc('C172421','May,2017 Rev.A','LESD8LL5.0CT5G','one-line 5 V, 0.25 pF bidirectional ESD protection diode in SOD-882','LRC_882',_bi,'''vrwm_V|2|//5|1|
vbr_V|2|6//|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//0.5|1|5 V
cj_pF|2|/0.25/0.3|1|0 V, 1 MHz
ipp_A|2|//4|1|8/20 us
ppk_W|2|//80|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|junction and storage temperature range''',[2,SURGE+', maxima','max',(1.,'12'),(4.,'20')])
_lrc('C2912064','Mar. 2021 Rev.C','LRC8804DT1G','four-line 5.5 V, 0.6 pF (maximum) ESD protection array in DFN-2510','LRC_2510',lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),'''vrwm_V|2|//5.5|1|any I/O pin to GND
vbr_V|2|6//|1|1 mA, any I/O pin to GND
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|5 V, 25 C, any I/O pin to GND
cj_pF|2|//0.6|1|any I/O pin to GND, 0 V, 1 MHz
cj_line_line_pF|2|//0.3|1|between I/O pins, 0 V, 1 MHz
rdyn_ohm|2|/0.776/|1|positive transient, TLP
vf_V|2|/1.8/|1|negative pulse, 1 A, 8/20 us, any I/O pin to GND
vf_at_A|2|/1/|1|
ipp_A|2|//5|1|8/20 us
ppk_W|2|//75|1|8/20 us
esd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|15//|1|IEC 61000-4-2 air discharge''',[2,SURGE+', typical','typ',(1.,'8.5')],limit=(1,'12'),gaps=dict(tj_max_C='Only an operating temperature is given (-55 to 125 C).',cj_vs_vr='The figure is flat within its reading error and was not taken.'),
    notes=['Steering diodes inside lead every line to one Zener diode; its positive end has no pin.','Pins 6, 7, 9 and 10 are not connected inside: the board joins each to the line opposite.'])
_we('C5357080','W03010151, Rev:B','WS03D5-B','one-line 3.3 V, 60 pF, 30 A bidirectional surge protection diode in SOD-523','WY_523','3.3','4//6.5',('500','1e-3'),'60/100','0.08',('30','30'),'30','360',[2,SURGE+', typical','typ',(30.,'9')],(30,'12'),_t416('5.4','6.3'),cj=(3,3,((0.,60.),(.6266,56.19),(1.251,52.8),(1.876,50.),(2.544,47.7),(3.245,45.8)),'1 MHz, normalised figure times the typical 60 pF',1.,'vector path read from the PDF'))
pp.P.update(WY_523=package('SOD-523 (Wayon)',[1.2,.8,.7],TWO(1.4,.4,.4),'p. 5 land pattern: pads 0.40 mm square, centres 1.40 mm apart; body middles, height maximum'))
# ---- Microsemi (now Microchip) SMBJ and SMAJ
pp.P.update(
 MS_SMB=package('DO-214AA (Microsemi SMBJ)',[4.315,3.62,2.65],TWO(4.44,2.16,2.79),'p. 4 "Pad layout" SMBJ: pads 2.16 x 2.79 mm, 6.60 mm over both; body middles, height maximum',BAND),
 MS_SMA=package('DO-214AC (Microsemi SMAJ)',[4.245,2.68,3.05],TWO(4.32,1.9,2.39),'p. 5 "Pad layout": pads 1.90 x 2.39 mm, 6.22 mm over both; body middles, height maximum',BAND),
)
_half = 'Figure 4 has a line at the stand-off voltage too, but the note on bidirectional types (half the capacitance) speaks of zero volts only.'
for _n,_f,_r,_w,_hdr,_hi,_pick,_pk,_ja,_jl,_if,_vf,_pd,_pg,_z,_v in (
    ('SMBJ','C2448677','SMBJ5.0 thru SMBJ170A, CA, e3, SA3-37, REV J, 5-24-2009','600',r'^\s*SMBG[\d.]+A\s+(?P<name>SMBJ[\d.]+)A',True,'12 24 36 58','MS_SMB','90','25','100','','25','2 3',((7.37,4317),(196,292)),((7.37,2018),(196,42.3))),
    ('SMAJ','C2445255','SMAJ5.0 thru SMAJ170CA, e3, MSC0270A, REV L, 5-24-2009','500',r'^\s*(?P<name>SMAJ[\d.]+)A',False,'8.0 15 26 48','MS_SMA','80','15','40','\nvf_V|1|//3.50|1|40 A, 8.3 ms half sine wave\nvf_at_A|1|/40/|1|','75','2 3',((6.35,2167),(199,143)),((6.35,1341),(199,20)))):
    series('Microsemi '+_n,maker='Microchip (Microsemi)',dir='lcsc',file=_f,revision=_r,page=(2,3),row=_hdr+(r'\s+(?P<vrm>[\d.]+)\s+(?P<lo>[\d.]+) - (?P<hi>[\d.]+)' if _hi else _cols('vrm','lo')+r'(?P<hi>)')+_cols('it','vc','ipp','ir')+r'\s*$',
        begins=r'(?:SMBG[\d.]+A\s+)?'+_n+r'[\d.]+A\s',stem=rf'^{_n}(.*)$',pick=_pick.split(),watts=_w,package=_pk,name=lambda n,two:f"{n}{'C' if two else ''}Ae3",
        notes=['e3 marks the RoHS version; the same part without e3 has tin-lead terminals.'],
        drawn=dict(page=4,axis='vbr',name='Figure 4 typical capacitance'+', at zero bias and at stand-off',uni=(_z,_v),bi=(tuple((a,b/2) for a,b in _z),None),zero=_half,unc=_EYE.format(5)),
        common=f'ppk_W|1|//{_w}|1|{LONG}, 25 C\npd_W|1|//5|1|leads at {_pd} C\ntj_max_C|1|-65//150|1|operating and storage temperature\ntheta_ja_K_W|1|/{_ja}/|1|on FR4 with 1 oz copper and the recommended footprint',
        uni=f'ifsm_A|1|//{_if}|1|8.3 ms half sine wave'+_vf,gaps={} if _vf else dict(vf_V='The sheet gives no forward voltage.'))
# ---- Good-Ark P6KE, BORN, more Comchip and Wayon
pp.P.update(
 GA_DO15=package('DO-204AC (DO-15) (Good-Ark)',[6.7,3.2,3.2],None,'p. 1 outline: body 5.8-7.6 mm long, 2.6-3.6 mm across (the drawing gives 0.230-0.300 and 0.104-0.140 inch), leads 0.7-0.9 mm; axial leads, no land pattern is printed',BAND),
 BO_1006=package('DFN1006 (BORN)',[1.,.6,.55],TWO(.8,.5,.6),'p. 4 pad drawing: pads 0.5 x 0.6 mm, gap 0.3 mm; body typical, height maximum'),
 BO_323=package('SOD-323 (BORN)',[1.7,1.3,1.1],TWO(2.2,.8,.6),'p. 4 pad drawing: pads 0.80 x 0.60 mm, centres 2.20 mm apart; body middles, height maximum'),
 CC_553=package('SOT-553 (Comchip)',[1.6,1.2,.6],[[n,(n-2)*.5,.7,.3,.3] for n in (1,2,3)]+[[4,.5,-.7,.3,.3],[5,-.5,-.7,.3,.3]],'p. 4 "Suggested PAD Layout": pads 0.30 mm square, pitch 0.50 mm, rows 1.40 mm apart; body middles, height maximum'),
 WY_123=package('SOD-123FL (Wayon)',[2.725,1.7,1.05],TWO(2.9,1.3,1.4),'p. 4 "Recommended Solder Pad Layout": pads 1.3 x 1.4 mm, gap 1.6 mm; body middles, height maximum'),
 WY_4120=package('DFN4.1x2-10L (Wayon)',[4.1,2.,.55],None,'p. 5 outline: 10 contacts 0.20 x 0.30 mm at pitch 0.80 mm in two rows and a middle pad 1.40 x 0.80 mm, for which the sheet names no connection; no numbered land pattern was taken; body nominal, height maximum'),
)
series('Good-Ark P6KE',maker='Good-Ark',dir='lcsc',file='C280388',revision='P6KE6.8 thru P6KE550CA, pages 582 to 585',page=(2,3),row=r'^\s*(?P<name>P ?6K ?E ?[\d.]+)A'+_cols('lo','hi','it','vrm','ir','ipp','vc')+r'\s+0\.\d+\s*$',begins=r'P ?6K ?E ?[\d.]+A\s',
    stem=r'E ?([\d.]+)$',pick='6.8 12 15 18 33 68 200'.split(),watts='600',package='GA_DO15',name=lambda n,two:f"{n.replace(' ','')}{'C' if two else ''}A",double=10,notes=[_TBL],
    drawn=dict(page=4,axis='vbr',name='Fig. 4 typical junction capacitance',uni=(((5.1,6000),(171,166)),((5.1,2350),(200,26.5))),bi=None,unc=_EYE.format(10),none='The capacitance figure is for unidirectional types only.'),
    common=f'ppk_W|1|600//|1|{LONG}; the sheet prints it as the minimum\npd_W|1|//5.0|1|leads at 75 C, lead length 9.5 mm\ntj_max_C|1|-55//150|1|operating junction temperature range\ntheta_ja_K_W|1|/75/|1|typical',
    uni='ifsm_A|1|//100|1|8.3 ms half sine wave\nvf_V|1|//3.5|1|50 A\nvf_at_A|1|/50/|1|')
_esd = lambda pc,pa,c,a:f'''
esd_contact_kV|{pc}|{c}//|1|IEC 61000-4-2 contact discharge
esd_air_kV|{pa}|{a}//|1|IEC 61000-4-2 air discharge'''
own('Born Semiconductor','C152019','BDFN2C241V35, Revision: 2022-Jan-1-A',lcsc=True,package='BO_1006',net=_bi,rows='''vrwm_V|2|//24|1|
vbr_V|2|26.7/28.5/31.0|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/0.1/0.2|1|24 V, 25 C
cj_pF|2|/20/25|1|0 V, 1 MHz
ipp_A|2|//7|1|8/20 us
ppk_W|2|//350|1|8/20 us
tj_max_C|2|-55//150|1|junction temperature'''+_esd(1,1,30,30),gaps=_SLOPE|dict(cj_vs_vr=_NOCV),family='Born Semiconductor BDFN2C241V35')('BDFN2C241V35',what='one-line 24 V, 20 pF, 7 A bidirectional ESD and surge protection diode in DFN1006',
    clamp=[2,SURGE+', typical','typ',(7.,'40')],limit=(7,'47'))
own('Born Semiconductor','C406223','PESD5V0U1BA-N, Revision: 2022-Jan-1-A',lcsc=True,package='BO_323',net=_bi,rows='''vrwm_V|2|//5.0|1|
vbr_V|2|6.0/7.8/9.5|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|5 V, 25 C
cj_pF|2|/1.4/1.6|1|0 V, 1 MHz, 25 C
ipp_A|2|//14|1|8/20 us
ppk_W|2|//322|1|8/20 us
tj_max_C|2|-55//150|1|junction temperature'''+_esd(1,1,30,30),gaps=_SLOPE|dict(cj_vs_vr=_NOCV),notes=['The table also gives typically 20 V at 14 A.'],family='Born Semiconductor PESD5V0U1BA-N')('PESD5V0U1BA-N',what='one-line 5 V, 1.4 pF, 14 A bidirectional ESD and surge protection diode in SOD-323',
    clamp=[2,SURGE+', maxima','max',(7.,'13'),(14.,'23')])
own('Comchip','C2444999','CPDQC17VE-HF, QW-G7114, REV:A',lcsc=True,package='CC402C',net=_bi,rows='''vrwm_V|1|//17|1|
vbr_V|1|20//|1|1 mA
vbr_at_mA|1|/1/|1|
ir_uA|1|//100|1e-3|17 V
cj_pF|1|//23|1|0 V, 1 MHz
ipp_A|1|//3|1|8/20 us
ppk_W|1|//138|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-55//125|1|operating temperature range''',gaps=_SLOPE,family='Comchip CPDQC17VE-HF')('CPDQC17VE-HF',what='one-line 17 V, 23 pF (maximum), 3 A bidirectional ESD protection diode in 0402',
    clamp=[1,SURGE+', typical','typ',(1.,'32'),(3.,'38')],limit=(3,'46'),cj=(2,3,((0.,13.08),(2.67,10.81),(5.98,9.18),(9.33,8.11),(12.1,7.46),(15.1,6.91),(18.2,6.46),(21.2,6.09),(24.,5.77)),'typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
own('Comchip','C2446134','CPDH5-5V0U-HF, QW-JP008, REV:B',lcsc=True,package='CC_553',net=lines('1 3 4 5','2'),rows='''vrwm_V|1|//3|1|the voltage of the leakage row; the sheet gives no stand-off voltage
vbr_V|1|6.1//|1|1 mA
vbr_at_mA|1|/1/|1|
vf_V|1|//1.2|1|10 mA
vf_at_A|1|/10/|1e-3|
ir_uA|1|/0.1/1.0|1|3 V
cj_pF|1|/60/80|1|0 V, 1 MHz
ppk_W|1|//80|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge, printed as the maximum
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge, printed as the maximum
tj_max_C|1|//125|1|operation temperature, symbol TJ''',gaps=_SLOPE|_noipp,notes=['The axis of the capacitance figure (Fig. 4) is marked nF; its values are those of the table in pF, so it was read in pF.'],family='Comchip CPDH5-5V0U-HF')('CPDH5-5V0U-HF',what='four-line 5 V, 60 pF unidirectional ESD protection array in SOT-553',
    clamp=[1,SURGE+', maxima','max',(1.,'8'),(8.,'10')],cj=(2,4,((0.,62.6),(1.,45.),(2.,42.),(3.,38.),(4.,34.5),(5.,30.5)),'1 MHz, 25 C, typical, Fig. 4',1.,_EYE.format(4)))
own('Wayon','C55131327','WS12P4S1-B, Document: W03020107, Rev: A',lcsc=True,package='WY_123',net=_bi,rows='''vrwm_V|2|//12|1|
vbr_V|2|13.3//14.7|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|12 V, 25 C
cj_pF|2|/490/|1|0 V, 1 MHz
ipp_A|1|//160|1|8/20 us
ppk_W|1|//3800|1|8/20 us
tj_max_C|1|-40//125|1|operating junction temperature range'''+_esd(1,1,30,30),gaps=_SLOPE|dict(cj_vs_vr=_NOCV),family='Wayon WS12P4S1-B')('WS12P4S1-B',what='one-line 12 V, 490 pF, 160 A bidirectional surge protection diode in SOD-123FL',
    clamp=[2,SURGE+', maximum','max',(160.,'24')])
own('Wayon','C49231189','WE05-6R1N, Document: W03010383, Rev: D',lcsc=True,package='WY_4120',net=rails('1 4 5 6 7 10','9','2',count=10,nc='3 8'),rows='''vrwm_V|2|//5.0|1|any I/O pin to ground
vbr_V|2|6.0//|1|1 mA, any I/O pin to ground
vbr_at_mA|2|/1/|1|
ir_uA|2|//500|1e-3|5 V, 25 C, any I/O pin to ground
cj_pF|2|/0.6/1|1|I/O pin to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.3/0.4|1|between I/O pins, 0 V, 1 MHz
rdyn_ohm|2|/0.37/|1|TLP, 0.2/100 ns, best fit from 4 A to 16 A
ipp_A|2|//4.0|1|8/20 us
ppk_W|2|//48|1|8/20 us
tj_max_C|2|-55//125|1|operating temperature, symbol TJ'''+_t416('9.6','13.7')+_esd(1,1,20,20),gaps=dict(vf_V='The sheet gives no forward voltage.'),family='Wayon WE05-6R1N')('WE05-6R1N',what='six-line 5 V, 0.6 pF ESD protection array with supply pin in DFN4.1x2-10L',
    clamp=[2,SURGE+', typical, any I/O pin to ground','typ',(4.,'10.5')],limit=(4,'12'),cj=(3,3,((0.,0.6),(1.,0.564),(2.,0.57),(3.,0.588),(4.,0.672),(5.,0.78)),'typical; normalised figure times the typical capacitance of the table'))
# ---- Comchip P4KE
pp.P.update(CC_DO41=package('DO-41 (Comchip)',[4.655,2.97,2.97],None,'p. 1 outline: body 4.10-5.21 mm long, 2.00-2.97 mm in diameter, leads 0.70-0.90 mm; axial leads, no hole pattern is printed',BAND))
series('Comchip P4KE',maker='Comchip',dir='lcsc',file='C3014202',revision='P4KE-HF Series, QW-JTV11, REV:C',page=3,row=r'^\s*(?P<name>P4KE[\d.]+)\(C\)A-HF'+_cols('lo','hi','it','ir','vrm','ipp','vc')+r'\s+\S+\s+\S+\s*$',begins=r'P4KE[\d.]+\(C\)A',
    pick='6.8 12 15 18 33 68'.split(),watts='400',package='CC_DO41',name=lambda n,two:f"{n}{'C' if two else ''}A-HF",double=10,notes=[_TBL],
    drawn=dict(page=2,axis='vbr',name='Fig. 6 typical junction capacitance',uni=(((4.98,2901),(19.82,823.7),(99.88,191.4),(444.2,50.05)),((4.98,1271),(461.2,5.049))),bi=(((4.98,1910),(19.82,488.8),(99.88,99.06),(448.1,21.85)),((4.98,1503),(452.2,4.088))),unc='vector path read from the PDF; which of the two crossing lines at the stand-off voltage is which is taken from their arrows, they differ by up to 18 %'),
    common=f'ppk_W|1|//400|1|{LONG}, 25 C\npd_W|1|//1.0|1|infinite heat sink at 75 C lead temperature\ntj_max_C|1|-55//150|1|operating junction temperature range',
    uni='ifsm_A|1|//40|1|8.3 ms half sine wave\nvf_V|1|//3.5|1|25 A\nvf_at_A|1|/25/|1|',gaps=dict(theta_ja_K_W='The sheet gives no thermal resistance.'))
# ---- Nexperia PESDxS2UT (the 3.3 V type was there before) and PESD1LIN
_s2 = own('Nexperia','C18441','PESDxS2UT series, 2004 Apr 15',lcsc=True,package='SOT23N',net=lines('1 2','3',names={'1':'K1 (cathode of diode 1)','2':'K2 (cathode of diode 2)'}),rows='''vrwm_V|6|//{v}|1|
vbr_V|6|{b}|1|5 mA
vbr_at_mA|6|/5/|1|
ir_uA|6|{ir}|1|{v} V
rdif_1mA_ohm|7|//{rd}|1|{at}
cj_pF|6|{c}|1|0 V, 1 MHz
ipp_A|4|//{i}|1|8/20 us
ppk_W|4|//{w}|1|8/20 us
esd_contact_kV|5|{e}//|1|IEC 61000-4-2 contact discharge
tj_max_C|4|//150|1|junction temperature''',gaps=_SLOPE|dict(vf_V='The sheet gives no forward voltage.'),family='Nexperia PESDxS2UT, double ESD protection diode')
for _m,_v,_b,_ir,_rd,_c,_i,_w,_e,_cl,_cv in (
    ('PESD5V2S2UT','5.2','6.4/6.8/7.2','/0.15/1','80','/152/200','15','260','30',((1.,'9'),(15.,'20')),((0.,151.),(.5,127.),(1.,112.),(1.5,102.),(2.,95.),(3.,84.5),(4.,77.5),(5.,71.5))),
    ('PESD12VS2UT','12','14.7/15.0/15.3','//1','200','/38/75','5','180','30',((1.,'19'),(5.,'35')),((0.,38.3),(1.,28.),(2.5,22.5),(5.,18.6),(7.5,16.5),(10.,15.1),(12.,14.2))),
    ('PESD15VS2UT','15','17.6/18.0/18.4','//1','225','/32/70','5','160','30',((1.,'23'),(5.,'40')),((0.,31.5),(1.,23.),(2.5,18.6),(5.,15.4),(7.5,13.7),(10.,12.5),(12.5,11.7),(15.,11.))),
    ('PESD24VS2UT','24','26.5/27.0/27.5','//1','300','/23/50','3','160','23',((1.,'36'),(3.,'70')),((0.,22.5),(1.,16.4),(2.5,13.3),(5.,10.9),(7.5,9.5),(10.,8.7),(12.5,8.1),(15.,7.6),(20.,6.85),(24.,6.4)))):
    _s2(_m,what=f'{_v} V two-line common-anode ESD protection diode in SOT23',col=dict(v=_v,b=_b,ir=_ir,rd=_rd,at='0.5 mA' if _v=='24' else '1 mA',c=_c,i=_i,w=_w,e=_e),clamp=[6,SURGE+', maxima','max',*_cl],cj=(8,1 if _v=='5.2' else 2,_cv,f"1 MHz, 25 C, typical, Fig. {6 if _v=='5.2' else 7}",1.,_EYE.format(3)))
pp.P.update(NX_323=package('SOD323 (SC-76, Nexperia PESD1LIN)',[1.7,1.25,1.1],TWO(2.2,.6,.6),'p. 8 "Reflow soldering footprint SOD323": solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; p. 7 body middles, height maximum'))
own('Nexperia','C58901','PESD1LIN, Rev. 3, 31 May 2011',lcsc=True,package='NX_323',net=both(a='2',b='1',na='LIN line (cathode 2, 24 V side)',nb='GND (cathode 1, 15 V side)'),rows='''vrwm_V|4|//24|1|pin 2 positive
vrwm_negative_V|4|//15|1|pin 1 positive; magnitude
vbr_V|4|25.4/27.8/30.3|1|5 mA, pin 2 positive
vbr_negative_V|4|17.1/18.9/20.3|1|5 mA, pin 1 positive; magnitude
vbr_at_mA|4|/5/|1|
ir_uA|4|/1/50|1e-3|24 V, pin 2 positive; printed "< 1" typical
rdif_1mA_ohm|4|//300|1|1 mA, pin 2 positive
cj_pF|4|/13/17|1|0 V, 1 MHz
ipp_A|2|//3|1|8/20 us
ppk_W|2|//160|1|8/20 us
esd_contact_kV|3|23//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|//150|1|junction temperature''',gaps=_SLOPE|dict(cj_vs_vr='The sheet has no capacitance figure.'),family='Nexperia PESD1LIN')('PESD1LIN',what='one-line asymmetric LIN bus protector, +24 V and -15 V, in SOD323',
    clamp=[4,SURGE+', pin 2 positive, maxima; the first point is the typical VBR','max',(.005,'27.8'),(1.,'40'),(3.,'70')],negative=[4,SURGE+', pin 1 positive, maxima','max',(.005,'20.3'),(1.,'25'),(5.,'44')])
# ---- Microsemi (now Microchip) JEDEC types: DO-13 metal case and square MELF
pp.P.update(
 MS_DO13=package('DO-13 (DO-202AA) (Microsemi)',[8.255,5.715,5.97],None,'p. 6 outline: body 7.44-9.07 mm long, 5.46-5.97 mm in diameter, leads 0.64-0.89 mm; axial leads, no hole pattern is printed','The cathode is joined to the metal case; the type print shows the diode symbol.'),
 MS_BSQ=package('B SQ-MELF (Microsemi)',[5.4,3.62,3.76],TWO(5.54,1.78,3.94),'p. 6 "Pad layout": pads 1.78 x 3.94 mm, 7.32 mm over both; body middles, height maximum',BAND),
)
series('Microsemi 1N5629A',maker='Microchip (Microsemi)',dir='lcsc',file='C2630103',revision='1N5629 thru 1N5665A, T4-LDS-0096 Rev. 2 (101572)',page=(3,4),row=r'^\s*(?P<name>1N56\d\d)A'+_cols('lo','hi','it','vrm','ir','vc','ipp')+r'\s+0?\.\d+\s*$',begins=r'1N56\d\dA\s',
    family='1N5629A to 1N5665A',stem=r'^1N(\d+)$',pick='5629 5635 5639 5645 5651'.split(),watts='1500',package='MS_DO13',ways=(False,),name=lambda n,two:n+'A',notes=['JAN, JANTX and JANTXV before the number mark the military levels of the same type.'],
    common=f'ppk_W|2|//1500|1|{LONG}, leads at 25 C\npd_W|2|//1|1|leads at 125 C, 10 mm from the body\ntj_max_C|2|-65//175|1|operating and storage temperature\ntheta_ja_K_W|2|/110/|1|on FR4 with 4 mm2 copper pads (1 oz) and tracks 1 mm wide, 25 mm long\nifsm_A|2|//200|1|8.3 ms half sine wave',
    gaps=dict(vf_V='The sheet gives no forward voltage.'))
series('Microsemi 1N6461US',maker='Microchip (Microsemi)',dir='lcsc',file='C2628464',revision='1N6461US - 1N6468US, T4-LDS-0286-1, Rev. 1 (4/24/13)',page=3,row=r'^\s*(?P<name>1N64\d\d)US(?P<hi>)'+_cols('lo','it','vrm','ir','vc','i8','ipp')+r'\s+\S.*$',begins=r'1N64\d\dUS\s+\d',
    family='1N6461US to 1N6468US',stem=r'^1N(\d+)$',pick='6461 6463 6465 6467'.split(),watts='500',package='MS_BSQ',ways=(False,),name=lambda n,two:n+'US',notes=['JAN, JANTX and JANTXV before the number mark the military levels of the same type.'],
    common=f'ipp_8_20us_A|3|//{{i8}}|1|8/20 us pulse\nppk_W|1|//500|1|{LONG}\npd_W|1|//2.5|1|\ntj_max_C|1|-55//175|1|junction and storage temperature\nifsm_A|1|//80|1|8.3 ms half sine wave\nvf_V|1|//1.5|1|1 A\nvf_at_A|1|/1/|1|',gaps=dict(theta_ja_K_W='The sheet gives only the resistance from junction to end cap, 20 K/W.'))
# ---- onsemi CM1293A-04SO and ESD9M5.0S, ST ESDALC6V1W5, LRC LR3105
own('onsemi','C393377','CM1293A-04SO/D, January, 2012, Rev. 0',lcsc=True,package='SC74ON',net=rails('1 3 4 6','2','5',names={'1':'CH1','3':'CH2','4':'CH3','6':'CH4'},rail='VP'),
    rows=_CM.replace('|0.60/0.80/0.95|1|8 mA, 25 C, top and bottom diode','|/0.90/|1|8 mA, 25 C')+'cj_pF|2|//2.0|1|channel to VN, 1 MHz, VP 3.3 V, VIN 1.65 V\ncj_line_line_pF|2|/1.5/|1|channel to channel',
    gaps=_CMgap|dict(vbr_V='The sheet prints no breakdown voltage of the supply Zener.',vbr_at_mA='No breakdown test current: see vbr_V.',tj_max_C='Only the operating temperature range is given (-40 to 85 C).'),
    cj=(3,0,_CMCJ,'channel to VN, 1 MHz, VP 3.3 V with 0.1 uF between VP and VN, 25 C, typical; the figure is an embedded picture',1.,'read by eye from the rendered page, about 0.03 pF'),col=dict(t=2,vc='9.9',vn='1.6',r='0.96',rn='0.5',esd='8'),
    family='onsemi CM1293A-04SO, low capacitance ESD protection array, steering diodes with supply Zener')('CM1293A-04SO',what='four-channel 2 pF (maximum) ESD protector with supply Zener in SC-74')
own('onsemi','C242267','ESD9M5.0S/D, September 2020, Rev. 8',lcsc=True,net=one(),package='SOD923',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.8//|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//1.0|1|5 V
vf_V|2|//1.0|1|10 mA
vf_at_A|2|/10/|1e-3|
cj_pF|2|//2.5|1|0 V, 1 MHz
esd_contact_kV|1|10//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|//150|1|the sheet prints -55 to +150 C for junction and storage''',clamp=[2,SURGE+', maximum; the first point is the minimum breakdown voltage','max',(1,'9.8')],
    gaps=dict(rdyn_ohm='Not given.',ipp_A='No surge rating; the clamping voltage is given at 1 A.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no capacitance figure.'),family='onsemi ESD9M5.0S, unidirectional ESD protection diode')(
    'ESD9M5.0ST5G',what='5 V, 2.5 pF (maximum) unidirectional ESD protection diode in SOD-923')
pp.P.update(
 ST323_5=package('SOT323-5L (ST)',[2.,1.25,1.1],[q for q in pp.SIX(1.9,.65,1.,.35) if q[0]<5]+[[5,.95,-.65,1.,.35]],'p. 5 "Footprint dimensions": pads 1.0 x 0.35 mm, pitch 0.65 mm (0.3 mm gaps), 2.9 mm over both rows; body middles, height maximum'),
 LRC_23B=package('SOT-23 (LRC, LR3105LT1G)',[2.9,1.3,1.11],pp.SOT23(2.,1.9,.9,.8),'p. 3 "Soldering footprint": pads 0.8 x 0.9 mm, 0.95 mm to the centre line, rows 2.0 mm apart; body nominal, height maximum'),
)
own('ST','C703691','ESDALC6V1W5, Rev 5, January 2006',lcsc=True,package='ST323_5',net=lines('1 3 4 5','2'),rows='''vrwm_V|2|//3|1|
vbr_V|2|6.1//7.2|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|3 V
rdyn_ohm|2|/1.1/|1|15 A, 2.5 us square pulse
cj_pF|2|/7.5/|1|3 V bias
cj_at_V|2|/3/|1|
ppk_W|2|//25|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge, level 4
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge, level 4
tj_max_C|2|//150|1|junction temperature''',gaps=dict(vf_V='Not in the table; the sheet has a forward figure.',ipp_A='The sheet gives a pulse power and no pulse current.'),
    notes=['The sheet prints no clamping voltage in the table; the curve is Figure 3 (2.5 us).','The functional diagram marks pin 1 with a dot and does not number the pins; the numbers are those of the five-pin case counted from the dot.'],family='ST ESDALC6V1W5')('ESDALC6V1W5',
    what='four-line 3 V, 7.5 pF unidirectional ESD protection array in SOT323-5L',tlp=(3,3,_RECT+', typical',((.1,6.735),(.9025,7.514),(3.011,9.592),(7.024,13.66),(15.1,21.63))),
    cj=(3,4,((0.,11.98),(.5009,10.5),(.8773,9.508),(1.254,8.852),(1.748,8.354),(2.5,7.793),(3.998,7.101)),'1 MHz, 30 mV rms, 25 C, typical, Figure 4',1.,'vector path read from the PDF'))
_lrc('C5274369','Rev.B Apr. 2022','LR3105LT1G','two-line 32 V, 30 pF bidirectional CAN bus protector in SOT-23','LRC_23B',lines('1 2','3','bidirectional'),'''vrwm_V|2|//32|1|
vbr_V|2|35.6//|1|1 mA, either way
vbr_at_mA|2|/1/|1|
ir_uA|2|//200|1e-3|24 V, not at the stand-off voltage, either way
cj_pF|2|/30/|1|0 V, 1 MHz
ipp_A|1|//8|1|8/20 us
ppk_W|1|//350|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-55//150|1|operating temperature range, symbol TJ''',[2,SURGE+', maxima','max',(5.,'59'),(8.,'66')],notes=['The S- prefix marks the automotive version of the same part.'])
pp.P.update(
 LRC_323=package('SOD-323 (LRC, LR1LINT1G)',[1.7,1.25,1.],TWO(2.23,.63,.83),'p. 3 "Soldering footprint": pads 0.63 x 0.83 mm, gap 1.60 mm, 2.85 mm over both; body nominal, height maximum'),
 LRC_23C=package('SOT-23 (LRC, LR1CANLT1G)',[2.9,1.3,1.11],pp.SOT23(2.,1.9,.9,.8),'p. 4 "Soldering footprint": pads 0.8 x 0.9 mm, 0.95 mm to the centre line, rows 2.0 mm apart; body nominal, height maximum'),
 LRC_23D=package('SOT-23 (LRC, LGSOTxxCLT1G)',[2.92,1.3,1.11],pp.SOT23(2.,1.9,.9,.8),'p. 5 footprint: pads 0.8 x 0.9 mm, 0.95 mm to the centre line, rows 2.0 mm apart; body middles, height maximum'),
 LRC_0603=package('DFN0603-DL (LRC)',[.61,.31,.31],TWO(.38,.23,.3),'p. 3 "Soldering footprint": pads 0.23 x 0.30 mm, 0.61 mm over both; body typical, height maximum'),
)
_lrc('C5201706','Rev.A Jan. 2019','LR1LINT1G','one-line asymmetric LIN bus protector, +24 V and -15 V, in SOD-323','LRC_323',both(a='2',b='1',na='LIN line (24 V side)',nb='GND (15 V side)'),'''vrwm_V|2|//24|1|pin 2 positive
vrwm_negative_V|2|//15|1|pin 1 positive; magnitude
vbr_V|2|25.4/27.8/30.3|1|5 mA, pin 2 positive
vbr_negative_V|2|17.1/18.9/20.3|1|5 mA, pin 1 positive; magnitude
vbr_at_mA|2|/5/|1|
ir_uA|2|//50|1e-3|24 V, pin 2 positive
cj_pF|2|/13/17|1|0 V, 1 MHz
ipp_A|1|//3|1|8/20 us
ppk_W|1|//160|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|junction temperature''',[2,SURGE+', pin 2 positive, maxima; the first point is the typical VBR','max',(.005,'27.8'),(1.,'40'),(3.,'70')],negative=[2,SURGE+', pin 1 positive, maxima','max',(.005,'20.3'),(1.,'25'),(5.,'44')],notes=['The S- prefix marks the automotive version of the same part.','The marking on p. 1 puts 15 V at pin 1 and 24 V at pin 2; the table calls the 15 V direction "Pin 1 to 2".'])
_lrc('C5185772','Rev.E Jun. 2022','LR1CANLT1G','two-line 24 V, 20 pF bidirectional CAN bus protector in SOT-23','LRC_23C',lines('1 2','3','bidirectional'),'''vrwm_V|2|//24|1|
vbr_V|2|25.4//32.5|1|5 mA, either way
vbr_at_mA|2|/5/|1|
ir_uA|2|//200|1e-3|24 V, either way
cj_pF|2|/20/25|1|0 V, 1 MHz
ipp_A|1|//3|1|8/20 us
ppk_W|1|//200|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-55//150|1|junction temperature range''',[2,SURGE+', maxima','max',(1.,'33'),(3.,'36')],notes=['The S- prefix marks the automotive version of the same part.'])
for _v,_b,_c1,_c5,_i,_c in (('12','13.3','19.0','28.0','12','90'),('15','16.7','24','39.0','10','60')):
    _lrc('C136176','Rev.O',f'LGSOT{_v}CLT1G',f'two-line {_v} V, {_c} pF (maximum) unidirectional ESD and surge protector in SOT-23','LRC_23D',lines('1 2','3'),f'''vrwm_V|2|//{_v}|1|
vbr_V|2|{_b}//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|{_v} V
cj_pF|2|//{_c}|1|0 V, 1 MHz
ipp_A|2|//{_i}|1|8/20 us
ppk_W|1|//300|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|15//|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|maximum junction temperature''',[2,SURGE+', maxima','max',(1.,_c1),(5.,_c5)],gaps=dict(vf_V='The sheet gives no forward voltage.'),notes=['The S- prefix marks the automotive version of the same part.'])
_lrc('C2912047','Rev.B, Jul. 2019','LESD11LL3.3CT5G','one-line 3.3 V, 0.25 pF bidirectional ESD protection diode in 0.6 x 0.3 mm','LRC_0603',_bi,'''vrwm_V|2|//3.3|1|
vbr_V|2|4.7//|1|1.0 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//0.5|1|3.3 V
cj_pF|2|/0.25/0.35|1|0 V, 1 MHz
ipp_A|2|//4|1|8/20 us
ppk_W|2|//72|1|8/20 us
esd_contact_kV|1|16//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|16//|1|IEC 61000-4-2 air discharge
tj_max_C|1|-55//150|1|junction and storage temperature range''',[2,SURGE+', maxima','max',(1.,'12'),(4.,'18')])
pp.P.update(SM_1006PA=package('SLP1006P2 (Semtech RClamp0521PA)',[1.,.6,.5],TWO(.85,.55,.6),'p. 5 "Land Pattern - SLP1006P2": pads 0.55 x 0.60 mm, gap 0.30 mm, centres 0.85 mm apart, 1.40 mm over both; p. 1 body, maxima'))
own('Semtech','C117554','RClamp0521PA, Revision 03/18/2010',lcsc=True,package='SM_1006PA',net=_bi,rows='''vrwm_V|2|//5|1|
vbr_V|2|6/9.3/11|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/0.025/1|1|5 V, 25 C
cj_pF|2|/0.30/0.50|1|0 V, 1 MHz
ipp_A|2|//4|1|8/20 us
ppk_W|2|//100|1|8/20 us
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|15//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-55//125|1|operating temperature, symbol TJ''',gaps=_SLOPE|dict(cj_vs_vr='The normalised figure stays within 3 % of the value at 0 V; it was not taken.'),notes=['The typical figure on p. 3 lies below the table: 13.8 V at 1 A and 20.2 V at 3.7 A.'],family='Semtech RClamp0521PA')('RCLAMP0521PATCT',
    what='one-line 5 V, 0.3 pF bidirectional ESD protection diode in SLP1006P2',clamp=[2,SURGE+', maxima','max',(1.,'15'),(4.,'25')])
pp.P.update(JS_1006G=package('DFNWB1.0x0.6-02L-G (JCET)',[1.,.5,.55],TWO(.65,.4,.6),'p. 5 "DFNWB1.0x0.6-02L-G Suggested Pad Layout": pads 0.400 x 0.600 mm, gap 0.250 mm; body typical, height maximum'))
_js('C5295613','Rev. - 2.2','ESDBM3V3AH1','one-line 3.3 V, 18 pF, 6 A bidirectional ESD protection diode in 1.0 x 0.6 mm','JS_1006G','3.3','4//','0.1','/18/25',6.,'10','60','25',(1,0),typ='8',notes=['The table also gives at most 7.6 V at 1 A.'])

# Clamping voltage at the currents below the rated one: the sheet prints a typical and a highest value, the curve holds one of them.
for _m,_q in {'ESD24VT2BHE3-TP':((5.,'37','40'),(7.,'40','44')),'ESDHSB5V0LB-TP':((1.,'6.2','7'),(40.,'7.5','9'),(75.,'9.5','11.5')),
        'ESDSB3V3LB-TP':((1.,'4.7','6'),(20.,'5.5','7.5'),(60.,'7','10')),'ESDSBULC5V0LB-TP':((1.,'8.1','10'),(7.,'9.7','12')),'ESDULC0524P5-TP':((4.5,'10.5','12'),),
        'GSOT03C-GS08':((1.,'5.7','7.5'),),'GSOT04C-GS08':((1.,'7.5','9'),),'GSOT05C-GS08':((1.,'7','8.7'),),'GSOT08C-GS08':((1.,'10.7','13'),),
        'GSOT12C-GS08':((1.,'15.4','18.7'),),'GSOT15C-GS08':((1.,'19.4','23.5'),),'GSOT24C-GS08':((1.,'34','41'),),'GSOT36C-GS08':((1.,'49','60'),),
        'NSP8814MUTAG':((1.,'4.0','5.0'),(10.,'6.0','6.5'),(25.,'8.0','10')),'NUP2115LT1G':((1.,'33.4','36.6'),),'PESD5V0U1BA-N':((14.,'20','23'),),
        'SRV05-4C-TP':((4.5,'14','15'),),'TPD5E003DPFR':((6.,'13','15.6'),),'VBUS05L1-DD1-G-08':((1.,'11.5','14'),),'VESD05A1-02V-G-08':((1.,'7.2','8.5'),),
        'WE05D9-B':((1.,'9','10'),),'WE05DGCF-B':((1.,'10','13'),),'DESD3V3S1BL-7B':((1.,'4.5','5.4'),),'CPDQC17VE-HF':((1.,'32','36'),)}.items():
    pp.PARTS[_m]['both'] = _q

# ---- Infineon ESD1xx/2xx, ESD5V3U2U; the pulse curves are the drawn measurement, not the dashed fit beside it
_fp = lambda n:f'p. {n} footprint: '
_tslp = lambda n:package(f'TSLP-2 (Infineon, 1.0 x 0.6 mm)',[1.,.6,.32],TWO(.65,.35,.6),_fp(n)+'copper 0.35 x 0.6 mm, 0.3 mm between them, 1 mm over both; body nominal, height maximum',BAND)
_tsslp = lambda n:package(f'TSSLP-2 (Infineon, 0.62 x 0.32 mm)',[.62,.32,.32],TWO(.38,.24,.32),_fp(n)+'copper 0.24 x 0.32 mm, 0.14 mm between them, 0.62 mm over both; body nominal, height maximum',BAND)
_wll = lambda n:package('WLL-2-3 (Infineon)',[.58,.28,.16],TWO(.37,.22,.3),_fp(n)+'copper 0.22 x 0.3 mm, centres 0.37 mm apart; body nominal, height maximum')
_wlx = lambda name,body,n:package(name,body,None,f'p. {n} package outline: body nominal, height maximum; the sheet prints no footprint and refers to the web page of the package')
pp.P.update(IF_LP11=_tslp(11),IF_LP12=_tslp(12),IF_LP13=_tslp(13),IF_SLP10=_tsslp(10),IF_SLP12=_tsslp(12),IF_SLP13=_tsslp(13),IF_W12=_wll(12),IF_W11=_wll(11),
 IF_W3_12=_wlx('WLL-2-3 (Infineon)',[.58,.28,.16],12),IF_W3_11=_wlx('WLL-2-3 (Infineon)',[.58,.28,.16],11),IF_W1=_wlx('WLL-2-1 (Infineon)',[.58,.28,.16],13),IF_W2=_wlx('WLL-2-2 (Infineon)',[.43,.23,.16],12),
 IF_TSFP=package('TSFP-3-1 (Infineon)',[1.2,.8,.59],pp.SOT23(1.05,.8,.45,.4),_fp(15)+'three lands 0.45 x 0.4 mm, 0.4 mm to the centre line, rows 1.05 mm apart; body nominal, height maximum'),
)
_IFT = TLP+', typical'
_vh = lambda b,ma,trig:(b,ma,f'printed as holding voltage Vh, the voltage at that current after the part has triggered{trig}')
def _inf(code,rev,mpn,what,package,v,b,ir,c,ipp,esd,rdyn,tlp,surge,cv,cp,tp,fig=(),back=(),net=None,at=4,vp=5,extra='',gaps={},page=5,hz='1 MHz',fi=1,low=-55,**more):
    ma,cond = (b[1],b[2]) if isinstance(b,tuple) else ('1','')
    b = b[0] if isinstance(b,tuple) else b
    g = dict(tj_max_C=f'Only an operating temperature range is given ({low} to 125 C), not called a junction temperature.')|({} if ipp else dict(ipp_A='The sheet gives no surge rating.'))|({} if ipp and ipp[1] else dict(ppk_W='No pulse power rating.'))|({} if net is None else dict(vf_V='No forward voltage at a direct current is printed.'))|gaps
    rows = f'vrwm_V|{vp}|//{v}|1|'+('' if net else 'either polarity')
    rows += (f'\nvbr_V|{page}|{b}|1|{ma} mA'+(', '+cond if cond else '')+f'\nvbr_at_mA|{page}|/{ma}/|1|') if b else ''
    rows += f'\nir_uA|{page}|{ir[0]}|1e-3|{ir[1]} V\ncj_pF|{page}|{c}|1|0 V, 1 MHz\nrdyn_ohm|{page}|/{rdyn}/|1|TLP, 100 ns'
    rows += (f'\nipp_A|{at}|//{ipp[0]}|1|8/20 us'+(f'\nppk_W|{at}|//{ipp[1]}|1|8/20 us' if ipp[1] else '')) if ipp else ''
    rows += f'\nesd_contact_kV|{at}|{esd[0]}//|1|IEC 61000-4-2 contact discharge'+(f'\nesd_air_kV|{at}|{esd[1]}//|1|IEC 61000-4-2 air discharge' if esd[1] else '')
    rows += ''.join(f'\nvclamp_8_20us_{i}A_V|{surge[0]}|/{x}/{m}|1|{i} A, 8/20 us' for i,x,m in surge[1:]) if surge else ''
    vec = 'vectors'                                      # last item of a figure's list: read from the drawing's vectors, not by eye
    own('Infineon',code,rev,lcsc=True,package=package,net=net or _bi,rows=rows+extra,gaps=g,family='Infineon '+mpn)(mpn,what=what,clamp=[page,_IFT,'typ',*tlp],
        **(dict(tlp=(tp,0,_IFT,fig,vec)) if fig else {}),**(dict(tln=(tp,0,TLP+', pin 2 against pin 1, typical',back,vec)) if back else {}),
        cj=(cp,fi,cv,hz+', typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'),**more)
_one = one(k='I/O (cathode side, pin 1)',a='GND (pin 2)')
_inf('C2932926','ESD114-U1-02 Series, Revision 1.0, 2014-10-30','ESD114U102ELE6327XTMA1','one-line 5.3 V, 0.4 pF, 3 A unidirectional ESD protection diode in TSLP-2 (1.0 x 0.6 mm)','IF_LP11','5.3','6//',('/10/100','5.3'),'/0.4/0.6',('3',None),('20',None),'0.56',
    ((1.,'10'),(16.,'20'),(30.,'28')),None,((0.,.4031),(1.,.3781),(1.813,.3742),(2.438,.374),(3.063,.3761),(3.688,.3808),(4.5,.39),(5.5,.422)),6,9,
    ((.5,9.308),(1,9.872),(2,10.85),(3,11.67),(4,12.38),(5,13.05),(6,13.75),(8,15.23),(10,16.54),(12,17.85),(14,19.1),(16,20.41),(18,21.65),(20,22.83),(24,25.13),(28,27.32),(32,29.38),(36,31.32)),
    ((.5,1.826),(1,2.564),(2,3.94),(3,5.211),(4,6.379),(5,7.508),(6,8.669),(8,11.05),(10,12.67),(12,13.78),(14,14.79),(16,15.65),(18,16.44),(20,17.18),(24,18.65),(28,20.24),(32,21.91),(36,23.93)),net=_one,extra='\nrdyn_negative_ohm|5|/0.43/|1|pin 2 to pin 1, TLP, 100 ns')
_inf('C1976166','ESD249-B1-W0201, Revision 1.1, 2017-03-14','ESD249B1W0201E6327XTSA1','one-line 18 V, 4.2 pF, 3 A bidirectional ESD protection diode in 0201 (WLL-2-3)','IF_W12','18',_vh('20/22.5/25.5','1',', at 20 to 26 V'),('//100','18'),'/4.2/6',('3','72'),('16','16'),'0.27',
    ((16.,'23.5'),(30.,'27')),(5,('1','21',''),('3','23','')),((0.,4.07),(3.,3.45),(6.,3.14),(9.,2.951),(12.,2.8),(15.,2.69),(18.,2.6)),6,9,
    ((5,20.18),(6,20.41),(8,20.85),(10,21.31),(12,21.81),(14,22.34),(16,22.88),(18,23.42),(20,23.97),(24,25.06),(28,26.18),(32,27.23)),at=3,vp=3,both=((16.,'23.5','27'),))
_inf('C2843746','ESD5V3U2U Series, Revision 1.3, 2013-08-16','ESD5V3U2U03FH6327XTSA1','two-line 5.3 V, 0.4 pF, 3 A unidirectional ESD protection array in TSFP-3','IF_TSFP','5.3','6//',('//50','5.3'),'/0.4/0.6',('3',None),('20','20'),'0.6',
    ((16.,'19'),(30.,'28')),(7,('1','10','13'),('3','12','15')),((0.,.424),(.664,.4247),(1.889,.4282),(3.113,.4342),(4.337,.4426),(5.,.448)),8,12,
    ((.5,8.974),(1,9.368),(2,10.11),(3,10.79),(4,11.43),(5,12.04),(6,12.63),(8,13.83),(10,15.1),(12,16.31),(14,17.58),(16,18.72),(18,19.88),(20,21.05),(24,23.37),(28,25.66),(32,27.96),(36,30.31)),
    ((.5,1.506),(1,1.929),(2,2.696),(3,3.366),(4,4.),(5,4.594),(6,5.146),(8,6.192),(10,7.109),(12,8.002),(14,8.902),(16,9.739),(18,10.53),(20,11.33),(24,12.93),(28,14.64),(32,16.45),(36,18.43)),
    net=lines('1 2','3'),low=-40,at=5,vp=6,page=6,fi=0,extra='\nrdyn_negative_ohm|6|/0.4/|1|pin 3 to pin 1 or 2, TLP, 100 ns\ncj_line_line_pF|6|/0.2/0.4|1|pin 1 to pin 2, 0 V, 1 MHz')
_inf('C6553115','ESD206-B1-02 Series, Revision 1.5, 2013-12-19','ESD206B102ELE6327XTMA1','one-line 5.5 V, 12 pF, 6 A bidirectional ESD protection diode in TSLP-2 (1.0 x 0.6 mm)','IF_LP12','5.5',_vh('6.1/8/9.5','10',', at 6.1 V at the lowest'),('//50','5.5'),'/12/20',('6',None),('30','30'),'0.13',
    ((16.,'8'),(30.,'10.8')),(5,('1','7.5',''),('6','9.6','')),((0.,12.1),(.501,11.53),(1.,11.1),(2.,10.14),(3.,9.359),(5.,8.39)),6,7,
    ((2,7.33),(4,7.443),(5,7.557),(6,7.696),(8,7.945),(10,8.219),(12,8.499),(14,8.763),(16,9.042),(18,9.308),(20,9.573),(24,10.07),(28,10.57),(32,11.06),(36,11.54),(40,12.02)),
    ((2,7.434),(3,7.531),(4,7.672),(5,7.788),(6,7.928),(8,8.239),(10,8.513),(12,8.827),(14,9.147),(16,9.472),(18,9.796),(20,10.1),(24,10.75),(28,11.42),(32,12.09),(36,12.75),(40,13.46)),extra='\nrdyn_negative_ohm|5|/0.16/|1|pin 2 to pin 1, TLP, 100 ns')
_inf('C2939949','ESD131-B1-W0201, v2.0, 2020-09-25','ESD131B1W0201E6327','one-line 5.5 V, 0.23 pF, 3.5 A snapback bidirectional ESD protection diode in 0201 (WLL-2-3)','IF_W3_12','5.5','6/8/10.5',('/1/100','5.5'),'/0.23/0.35',('3.5','24'),('20','20'),'0.66',
    ((4.,'6'),(8.,'8.7'),(16.,'13.8'),(30.,'24.3')),(5,('1','3.3',''),('3','5.7','')),((0.,.2298),(1.,.2281),(2.,.226),(3.,.2256),(4.,.2298),(5.,.238)),6,9,
    ((3,5.242),(4,5.974),(5,6.671),(6,7.309),(8,8.634),(10,9.929),(12,11.21),(14,12.5),(16,13.8),(19.04,15.9),(22.94,18.62),(26.85,21.8),(31.48,24.89),(35.39,27.64)),at=3,vp=3,notes=[pp.hold('1.9')+' It keeps on with more than about 25 mA.'])
_inf('C3705550','ESD111-B1-W0201, v1.1, 2020-03-13','ESD111B1W0201E6327XTSA1','one-line 5.5 V, 0.19 pF, 2 A bidirectional ESD protection diode in 0201 (WLL-2-3)','IF_W3_11','5.5',_vh('6.1/7.2/9','1',', at 9.7 V typically'),('/0.1/20','5.5'),'/0.19/0.25',('2','22'),('11','14'),'1.29',
    ((4.,'14'),(8.,'19'),(16.,'30')),(5,('1','9',''),('2','11','')),((0.,.184),(1.,.181),(2.,.181),(3.,.182),(4.,.18),(5.,.185)),6,8,
    ((.5,8.747),(1,9.417),(2,10.89),(3,12.35),(4,13.72),(5,15.08),(6,16.45),(8,19.01),(10,21.64),(12,24.27),(14,27.08),(16,30.26),(18,33.83)),at=3,vp=3)
_inf('C1976598','ESD241-B1-W0201, Revision 1.2, 2018-03-19','ESD241B1W0201E6327XTSA1','one-line 3.3 V, 6.5 pF, 4.5 A bidirectional ESD protection diode in 0201 (WLL-2-3)','IF_W11','3.3',_vh('4/5.7/7.2','1',', at 5 to 7.5 V'),('/1/30','3.3'),'/6.5/',('4.5','25'),('18','18'),'0.09',
    ((16.,'6'),(30.,'7')),(5,('1','5',''),('4','6','')),((0.,6.43),(.5,6.226),(1.,5.915),(1.5,5.698),(2.,5.534),(2.5,5.409),(3.,5.346),(3.5,5.324)),6,9,
    ((2,4.953),(3,4.991),(4,5.042),(5,5.105),(6,5.171),(8,5.334),(10,5.516),(12,5.71),(14,5.91),(16,6.123),(18,6.333)),at=3,vp=3)
_inf('C672258','ESD112-B1-02 Series, Rev. 1.3, 2013-11-27','ESD112B102ELE6327XTMA1','one-line 5.3 V, 0.23 pF, 3 A bidirectional ESD protection diode in TSLP-2 (1.0 x 0.6 mm)','IF_LP13','5.3','7//',('//50','5.3'),'/0.23/0.4',('3',None),('20','20'),'1',
    ((16.,'29'),(30.,'44')),(5,('1','11','17'),('3','15','21')),((0.,.232),(.8184,.2333),(1.864,.2354),(2.909,.239),(3.749,.2443),(4.817,.2566),(5.878,.2771)),6,10,
    ((.5,10.44),(1,11.37),(2,12.94),(3,14.5),(4,16.),(5,17.39),(6,18.74),(8,21.28),(10,23.67),(12,25.87),(14,27.96),(16,30.06),(18,32.1),(20,34.1),(24,38.13),(28,42.18),(32,45.99),(36,50.16)))
_inf('C5310880','ESD101-B1-02 Series, Revision 1.4, 2017-10-26','ESD101B102ELE6327XTMA1','one-line 5.5 V, 0.1 pF, 2 A bidirectional ESD protection diode in TSLP-2 (1.0 x 0.6 mm)','IF_LP12','5.5',_vh('6.1/7.3/8.2','1',', at 6.1 V at the lowest'),('//20','5.5'),'//0.2',('2','30'),('12','14'),'1.5',
    ((8.,'18'),(16.,'30')),(5,('1','9',''),('2','13','')),((0.,.0972),(1.611,.09698),(3.166,.09637),(5.055,.09613)),6,8,
    ((.5,8.72),(1,9.342),(2,10.72),(3,12.1),(4,13.33),(5,14.76),(6,16.1),(8,18.72),(10,21.36),(12,24.12)),at=3,vp=1,hz='1 GHz')
_inf('C2649892','ESD102-U1-02ELS, Revision 1.2, 2015-12-14','ESD102U102ELSE6327XTSA1','one-line 3.3 V, 0.4 pF, 3 A unidirectional ESD protection diode in TSSLP-2 (0.62 x 0.32 mm)','IF_SLP13','3.3',_vh('3.35/4/4.4','10',', at 6.2 V typically'),('/1/50','3.3'),'/0.4/0.65',('3',None),('20','20'),'0.19',
    ((16.,'8'),(30.,'11')),None,((0.,.442),(.2924,.4488),(.7568,.4748),(1.196,.4989),(1.662,.5181),(2.391,.5389),(3.43,.565)),7,10,
    ((.5,4.732),(1,4.898),(2,5.207),(3,5.502),(4,5.778),(5,6.041),(6,6.294),(8,6.758),(10,7.113),(12,7.527),(14,7.931),(16,8.337),(18,8.736),(20,9.133),(24,9.928),(28,10.68),(32,11.37),(36,12.13),(40,12.94)),
    ((.5,1.224),(1,1.446),(2,1.803),(3,2.127),(4,2.44),(5,2.744),(6,3.039),(8,3.611),(10,4.163),(12,4.678),(14,5.176),(16,5.688),(18,6.188),(20,6.67),(24,7.649),(28,8.602),(32,9.433),(36,10.33),(40,11.31)),net=_one,extra='\nrdyn_negative_ohm|5|/0.23/|1|pin 2 to pin 1, TLP, 100 ns')
_inf('C1976211','ESD202-B1-CSP01005, v2.0, 2020-11-30','ESD202B1CSP01005XTSA1','one-line 5.5 V, 6.5 pF, 3 A bidirectional ESD protection diode in 01005 (WLL-2-2)','IF_W2','5.5','6//10',('/1/100','5.5'),'/6.5/',('3','36'),('15','17'),'0.2',
    ((4.,'10.6'),(8.,'11.3'),(16.,'13'),(30.,'17')),(5,('1','9.5',''),('3','12','')),((0.,6.526),(.379,6.169),(.7588,5.871),(1.138,5.643),(1.517,5.466),(1.897,5.324),(2.276,5.204),(3.,5.028)),6,9,at=3,vp=3)
_inf('C1976112','ESD103-B1-02 Series, Revision 1.3, 2014-06-12','ESD103B102ELSE6327XTSA1','one-line 15 V, 0.13 pF bidirectional ESD protection diode for antennas in TSSLP-2 (0.62 x 0.32 mm)','IF_SLP10','15',('/21/','1','printed as trigger voltage'),('//50','15'),'/0.13/0.2',None,('10',None),'1.8',
    ((1.,'20'),(8.,'36'),(16.,'48')),None,((0.,.1292),(2.311,.1162),(5.147,.1108),(8.687,.1099),(12.76,.11),(15.,.1108)),6,8,
    ((.5,19.87),(1,20.97),(2,23.4),(3,25.46),(4,27.29),(5,29.),(6,30.69),(8,34.07),(10,37.49),(12,41.35),(14,45.69),(16,50.83),(18,56.76),(20,63.82)))
_inf('C1973014','ESD231-B1-W0201, v2.0, 2020-11-30','ESD231B1W0201E6327XTSA1','one-line 5.5 V, 3.5 pF, 12 A bidirectional ESD and surge protection diode in 0201 (WLL-2-1)','IF_W1','5.5',_vh('6.1/7.8/12.5','10',', at 9.5 V typically'),('/1/20','5.5'),'3/3.5/4.1',('12','132'),('30','30'),'0.3',
    ((4.,'9.3'),(8.,'10.5'),(16.,'12'),(30.,'16')),(5,('2','8',''),('9','10','')),((0.,3.53),(.5,3.417),(1.,3.313),(2.,3.197),(3.5,3.127),(5.,3.113)),7,10,at=3,vp=3)
_inf('C535154','ESD113-B1 Series, Revision 1.2, 2014-05-14','ESD113-B1-02ELS','one-line 3.6 V, 0.2 pF, 3 A bidirectional ESD protection diode in TSSLP-2 (0.62 x 0.32 mm)','IF_SLP12','3.6',_vh('4/4.6/5.5','10',', at 4 V at the lowest'),('//20','3.3'),'/0.2/0.35',('3','36'),('20','20'),'0.45',
    ((16.,'14'),(30.,'20')),(5,('1','6',''),('3','8','')),((0.,.2169),(1.,.224),(2.,.2359),(3.,.253),(4.,.283)),6,10,
    ((.5,5.961),(1,6.299),(2,6.96),(3,7.47),(4,7.987),(5,8.504),(6,9.018),(8,9.999),(10,10.92),(12,11.81),(14,12.7),(16,13.65),(18,14.63),(20,15.54),(24,17.31),(28,19.09),(32,20.83),(36,22.57),(40,24.36)))
# ---- Alpha & Omega AOZ8231A and AOZ8S325BDS-40
pp.P.update(AO_DFN2=package('DFN 1.0 x 0.6 (Alpha & Omega)',[1.,.6,.55],TWO(.7,.3,.55),'p. 5 recommended land pattern: 0.3 x 0.55 mm, 0.4 mm between the lands; body nominal, height maximum','Top view, y down, origin at the pattern centre. The corner of land 1 is cut 0.125 mm at 45 degrees.'),
 AO_DFN2B=package('DFN1.0x0.6_2L (Alpha & Omega)',[1.,.6,.5],None,'p. 1: 1.0 x 0.6 x 0.5 mm, nominal; the sheet prints no footprint'))
for _v,_vr,_vb,_cl,_c,_ip,_esd,_n in (('05','5.0','5.5',('10.5','13.5','15.5'),'10.4/13.0/14.0','5','30',((0.,1.),(.75,.8603),(1.5,.7659),(2.25,.7084),(3.,.6694),(3.75,.6385),(4.5,.6146))),
    ('08','8.0','9.5',('15.0','18.0','22.5'),'19.0/23.0/27.0','5','30',()),
    ('12','12.0','13.0',('20.0','23.0','26.0'),'10.4/13.0/14.0','4','30',((0.,1.),(2.,.635),(4.,.5299),(6.,.4781),(8.,.4467),(10.,.4241),(12.,.4073))),
    ('24','24.0','27.0',('35.0','38.0','39.0'),'9.6/12.0/15.0','2.5','15',((0.,1.),(2.75,.7287),(5.5,.6212),(8.25,.5613),(12.,.5064),(17.5,.4528),(23.,.4156)))):
    _pf = float(_c.split('/')[1])
    own('Alpha & Omega Semiconductor','C431199','AOZ8231A, Rev. 4.0, August 2015',lcsc=True,package='AO_DFN2',net=_bi,family='Alpha & Omega AOZ8231A',rows=f'''vrwm_V|3|//{_vr}|1|either polarity
vbr_V|3|{_vb}//|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|//0.1|1|{_vr} V
cj_pF|3|{_c}|1|0 V, 1 MHz
ipp_A|2|//{_ip}|1|8/20 us
esd_contact_kV|2|{_esd}//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|{'18' if _v=='24' else '30'}//|1|IEC 61000-4-2 air discharge
tj_max_C|2|-40//125|1|maximum operating rating, junction temperature''',gaps=dict(rdyn_ohm='Not printed; the table gives only the largest clamping voltage at three currents.',ppk_W='No pulse power rating.')|({} if _n else dict(cj_vs_vr='The capacitance figure has no curve for the 8 V type.')))(
        f'AOZ8231ADI-{_v}',what=f'one-line {float(_vr):g} V, {_pf:g} pF bidirectional ESD protection diode in DFN 1.0 x 0.6',clamp=[3,TLP+', rise 1 ns, maximum','max',*zip((1.,5.,12.),_cl)],
        **(dict(cj=(4,1,tuple((v,round(c*_pf,3)) for v,c in _n),'1 MHz, typical; normalized figure times the typical capacitance of the table',_pf,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale')) if _n else {}))
own('Alpha & Omega Semiconductor','C20266673','AOZ8S325BDS-40, Rev. 2.0, March 2021',lcsc=True,package='AO_DFN2B',net=_bi,family='Alpha & Omega AOZ8S325BDS-40',rows='''vrwm_V|3|//40|1|either polarity
vbr_V|3|43/46/53|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|/1/100|1e-3|40 V
cj_pF|3|/0.35/0.6|1|0 V, 1 MHz
ipp_A|2|//1|1|8/20 us
vclamp_8_20us_1A_V|3|/58/|1|1 A, 8/20 us
tj_max_C|2|//125|1|operating
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|8//|1|IEC 61000-4-2 air discharge''',gaps=dict(ppk_W='No pulse power rating.',rdyn_ohm='Not printed.'))('AOZ8S325BDS-40',what='one-line 40 V, 0.35 pF bidirectional ESD protection diode in DFN 1.0 x 0.6',
    clamp=[3,TLP+', typical','typ',(1.,'55'),(14.,'78')],
    tln=(4,0,TLP+', pin 2 against pin 1, typical',((.5,54.15),(1,55.67),(2,58.67),(3,61.05),(4,62.87),(5,64.28),(6,65.24),(8,67.15),(10,69.58),(12,73.56),(14,78.92)),'vectors'),cj=(4,2,((0.,.3321),(1.326,.3197),(3.99,.3131),(11.24,.3052),(20.,.303),(28.75,.3002),(37.5,.2996)),'1 MHz, typical',1.,'line vertices read from the PDF vectors, axes from the grid; about 1 % of full scale'))
# ---- ROHM VS40VUA1VWM and Shikues ESD0301BL
pp.P.update(RO_PMDE=package('PMDE (ROHM)',[2.2,1.3,1.],[[1,-.65,0,1.45,1.1],[2,.975,0,.8,.8]],'p. 7 land pattern: cathode land 1.45 x 1.1 mm (l1, b4), anode land 0.8 x 0.8 mm (l2, b5), 2.75 mm over both (l3); body average, height maximum'),
 SK_DFN=package('DFN1006 (Shikues)',[1.,.6,.55],TWO(.9,.5,.5),'p. 3 soldering footprint: 0.5 x 0.5 mm, centres 0.9 mm apart; body nominal, height maximum'))
own('ROHM','C3699784','VS40VUA1VWM, Rev. 001, 2022-02-08',lcsc=True,package='RO_PMDE',net=one(),family='ROHM VS40VUA1VWM',rows='''vrwm_V|2|//40|1|
vbr_V|2|44.0//50.0|1|10 mA
vbr_at_mA|2|/10/|1|
ir_uA|2|//0.10|1|40 V
ppk_10_1000us_W|1|//200|1|10/1000 us
ipp_10_1000us_A|1|//3.1|1|10/1000 us
pd_W|1|//1|1|on glass epoxy substrate
tj_max_C|1|//150|1|
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|30//|1|IEC 61000-4-2 air discharge''',gaps=dict(cj_pF='No table value; the figure of capacitance against voltage starts at about 100 pF.',rdyn_ohm='Not printed; the clamping figure at 10/1000 us is not a pulse resistance.',vf_V='Only a figure up to 1 A, no table value.',ipp_A='The sheet rates 10/1000 us only: see ipp_10_1000us_A.',ppk_W='The sheet rates 10/1000 us only: see ppk_10_1000us_W.'))('VS40VUA1VWM',what='40 V 200 W unidirectional TVS diode in PMDE',
    clamp=[2,LONG+', maximum','max',(3.1,'64.5')],cj=(4,3,((0.,100.),(3.,56.),(10.,39.),(20.,30.5),(30.,27.),(40.,24.)),'1 MHz, typical, 25 C',1.,'read by eye from the rendered page on a logarithmic axis, about 5 %'))
own('Shikues','C5160295','ESD0301BL, REV08.1',lcsc=True,package='SK_DFN',net=_bi,family='Shikues ESD0301BL',rows='''vrwm_V|2|//3.3|1|either polarity
vbr_V|2|4.2//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//100|1e-3|3.3 V
cj_pF|2|/0.5/|1|0 V, 1 MHz
ppk_W|2|//84|1|8/20 us
esd_contact_kV|2|20//|1|IEC 61000-4-2 contact discharge
esd_air_kV|2|20//|1|IEC 61000-4-2 air discharge''',gaps=dict(tj_max_C='Only the operating temperature range is given (-55 to 125 C).',ipp_A='No current rating; the highest current in the clamping table is 4 A.',rdyn_ohm='Not printed.',cj_vs_vr='The sheet has no capacitance figure.'))('ESD0301BL',what='one-line 3.3 V, 0.5 pF bidirectional ESD protection diode in DFN1006',
    clamp=[2,SURGE+', maximum','max',(1.,'12'),(4.,'21')])
# Capacitance curves whose first points lay too far apart for straight lines between them: more of the drawn line
_more = {
    'AOZ8231ADI-05':((0,13),(1,10.68),(2,9.433),(3.25,8.555),(4.5,7.99)),
    'AOZ8231ADI-12':((0,13),(1,9.764),(1.625,8.697),(2.75,7.576),(4.125,6.834),(5.75,6.282),(7.625,5.874),(12,5.295)),
    'AOZ8231ADI-24':((0,12),(0.875,10.43),(1.375,9.822),(2.375,8.999),(3.5,8.303),(5.25,7.527),(8.5,6.681),(15,5.686),(23,4.987)),
    'CESD12VD3':((0,47.96),(0.2487,44.09),(0.579,40.68),(1.437,35.35),(2.555,31.12),(3.605,28.23),(5.906,23.96),(8.333,21.14)),
    'CPDH5-5V0U-HF':((0,62.6),(0.3292,55.25),(0.5747,50.07),(0.8546,46.31),(1.009,45.26),(5,30.5)),
    'ESD131B1W0201E6327':((0,0.2298),(3,0.2256),(3.5,0.2334),(4,0.2298),(5,0.238)),
    'ESD7241N2T5G':((0,0.5375),(0.415,0.6006),(0.627,0.6117),(3.385,0.5742),(4.658,0.571),(5.494,0.5466),(6.766,0.5556),(8.464,0.5438),(12.48,0.5521),(21.8,0.547)),
    'ESDA25W5':((0.97,20),(2.082,16.97),(3.364,14.58),(4.794,12.82),(6.356,11.57),(8.037,10.76),(9.824,10.27),(11.7,10.01),(18.04,9.58),(24,8.8)),
    'ESDCAN04-2BLY':((0,16.4),(0.5963,16.29),(1.455,14.38),(2.397,13.13),(4.214,11.68),(6.445,10.61),(9.693,9.603),(13.71,8.786),(17.94,8.173),(23.79,7.556),(25.5,7.5)),
    'ESDCAN06-2BLY':((0,12.9),(0.565,13.05),(1.761,11.18),(3.025,10.04),(5.425,8.844),(9.198,7.783),(12.59,7.179),(17.09,6.614),(22.87,6.094),(35,5.4)),
    'ESDCAN24-2BLY':((0,24.1),(0.3009,23.84),(1.035,21.24),(1.853,19.44),(3.535,17.25),(5.696,15.6),(8.658,14.16),(15.54,12.22),(24,10.9)),
    'ESDM3031MXT5G':((0,19.32),(0.3246,19.41),(0.9269,17.42),(1.589,15.93),(2.9,14.48)),
    'LGSOT05CLT1G':((0,134.5),(0.3477,118.5),(0.7743,106.5),(1.276,97.07),(1.874,89.26),(3.3,77.56),(4.95,69.4)),
    'NSP8814MUTAG':((0,3.001),(0.6002,3.019),(1.52,3.323),(2.883,3.636),(2.976,3.724),(3.033,3.922),(3.083,4.415),(3.096,4.639),(3.109,5.003)),
    'PESD12VS2UT':((0,38.3),(0.2012,34.91),(0.402,32.39),(0.8219,29.02),(1.242,26.71),(1.863,24.3),(3.014,21.48),(4.365,19.37),(7.196,16.7),(12,14.2)),
    'PESD15VS2UT':((0,31.5),(0.2012,28.92),(0.402,26.91),(0.8219,24.1),(1.242,22.18),(2.082,19.67),(3.543,17.11),(5.206,15.3),(7.506,13.69),(9.589,12.68),(15,11)),
    'PESD24VS2UT':((0,22.5),(0.09167,21.48),(0.402,19.22),(1.023,16.5),(1.863,14.39),(2.922,12.78),(3.744,11.88),(5.206,10.77),(8.128,9.362),(11.56,8.306),(15.12,7.552),(18.98,6.949),(24,6.4)),
    'SMA6J26A-TR':((1,418),(1.997,349.1),(3.993,286.5),(5,268.2),(7.986,231.4),(10,216.7),(15.02,189.9),(20,174)),
    'SMA6J26CA-TR':((1,205),(1.502,188.5),(1.997,177),(3.003,158.7),(3.993,145.3),(6.006,127.2),(9.034,111.7),(15.02,93.68),(20,85.8)),
    'SMA6J58A-TR':((1,196),(1.997,163.9),(3.745,138.9),(5.985,119.6),(7.986,108.6),(10.9,99.16),(15.82,87.61),(22.91,76.81),(33.19,67.29),(39.99,63.1),(58,56)),
    'SMA6J58CA-TR':((1,98),(1.997,81.99),(3.003,73.52),(3.993,67.34),(7.001,56.49),(7.986,54.15),(9.034,53.01),(10,50.65),(15.02,44.47),(20,39.76),(30.03,34.9),(50,29.28),(58,28)),
    'SMS24T1G':((0.07667,57.11),(0.3648,50.22),(0.6054,46.3),(1.029,41.31),(1.4,38.16),(2.404,32.04),(3.521,27.54),(4.433,25.07),(5.371,23.26),(7.622,20.84),(9.837,19.48),(13,18.72),(24.19,15)),
    'WE05DUCF-B':((0,0.5),(0.8749,0.3979),(1.125,0.3856),(1.375,0.3856),(2,0.4023),(3.75,0.4214),(4.125,0.4456),(5,0.565))}
_eye = {
    'SMF58A-E3-08':((0.01,143),(0.1,137),(0.3,124),(0.5,115),(1,101),(2,84.5),(3,74.5),(5,62.5),(10,48),(20,35.5),(40,27.5)),
    'SMF12A-E3-08':((0.01,483),(0.1,463),(0.3,420),(1,354),(2,305),(3,277),(5,237),(8,203),(12,179)),
    'ESDCAN01-2BLY':((0,26),(0.3,26),(1,23),(2,20.8),(3,19.5),(5,17.3),(10,14.9),(15,13.6),(24,11.9)),
    'ESDALC20-1BF4':((0,10.6),(0.3,10.6),(1,9.4),(2,8.2),(3,7.4),(5,6.45),(10,5.1),(15,4.35),(20,3.85)),
    'VS40VUA1VWM':((0,100),(1,72),(2,61),(3,56),(5,47),(10,39),(20,30.5),(30,27),(40,24))}
for _m,_q in {**_more,**_eye}.items():
    _c = pp.PARTS[_m]['cj']
    _u = _c[5] if _m in _eye and len(_c)>5 else 'line vertices read from the PDF vectors, about 1.5 % between them'
    pp.PARTS[_m]['cj'] = (*_c[:2],tuple((float(v),float(c)) for v,c in _q),_c[3],1.,_u)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',help='part numbers, names of series, all, or list')
    a.add_argument('--out',type=Path,default=partlib.ROOT/'protection')
    a = a.parse_args(argv)
    names = {k:expand(k,a.cache) for k in SERIES if a.part[0] in ('all','list') or k in a.part or not set(a.part)<={*SERIES,*OWN}}
    known = [*OWN,*(n for v in names.values() for n in v)]
    want = known if a.part[0] in ('all','list') else [n for p in a.part for n in names.get(p,[p])]
    if a.part[0]=='list':
        print('\n'.join(known))
        return False
    bad = 0
    for mpn in want:
        try:
            if mpn not in known:
                raise ValueError('not declared here')
            rec = json.loads(json.dumps(pp.record(mpn,a.cache)))
            path = a.out/partlib.filename(mpn)
            if path.exists() and json.loads(path.read_text())['manufacturer']!=rec['manufacturer']:
                raise ValueError(f'{path.name} is the part of another maker')
            problems = partlib.check(modelcheck.state(rec),path)+[f'missing {k}' for k in partlib.missing(rec)]
        except (ValueError,IndexError,OSError) as e:
            problems = [f'{type(e).__name__} {e}']
        if problems:
            print(f'FAILED {mpn}: {problems}')
            bad += 1
            continue
        partlib.write(path,rec)
        print(rec['summary'])
        for n in rec.get('notes',()):
            if n not in pp.PARTS[mpn].get('notes',()):
                print('   -',n)
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
