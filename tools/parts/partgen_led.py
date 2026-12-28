# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of light-emitting diodes, visible and infrared (class led).

    partgen_led.py CACHE MPN... | all [--show]          rowgen.py describes the entries

The facts of a part are one line of codes (CODES) with the numbers as the sheet prints them. A part with several chips has one such line per colour.
same_as in a curve names the record whose curve it repeats; `curve.get('same_as', record['mpn'])` names the evidence, so a fit counts it once.
The forward voltage is read off the sheet's figure with enough points for a straight reading in the current and in its logarithm.
"""
import json
import math
import re
import sys

import rowgen
from haslam.parts import library as partlib

F = {}
# code: (key, page letter of the sheet, factor, condition). A value is min/typ/max; one number stands under the limit named by `only`
CODES = {'VF':('vf_V','E','1','{at} mA, {temp}'),'VT':('vf_at_C','E','1','junction temperature of vf_V and of its curve'),'IR':('ir_uA','E','1','VR = {vr} V, 25 C'),'CJ':('cj_pF','E','1','{cj}'),'TC':('vf_tempco_mV_K','E','1','{tc}'),
         'WL':('wavelength_nm','E','1','dominant, {dominant} mA, 25 C'),'WP':('wavelength_peak_nm','E','1','{light} mA, 25 C'),
         'IV':('intensity_mcd','S','1','{light} mA, 25 C'),'IE':('radiant_intensity_mW_sr','S','1','{light} mA, 25 C'),'FL':('flux_lm','S','1','{light} mA, {temp}'),'PW':('radiant_power_mW','S','1','{light} mA, {temp}'),
         'IEP':('radiant_intensity_pulse_mW_sr','S','1','{burst}'),'CCT':('cct_K','S','1','{light} mA, {temp}'),
         'VA':('viewing_angle_deg','S','1','full angle between the directions of half intensity'),'PD':('pd_W','R','0.001','25 C'),'IF':('if_max_mA','R','1','{dc}'),
         'IFP':('ifp_max_mA','R','1','{pulse}'),'IFPA':('ifp_max_mA','R','1000','{pulse}'),'VR':('vr_max_V','R','1','{rev}'),'TJ':('tj_max_C','R','1',''),'JA':('theta_ja_K_W','R','1','{board}'),
         'JS':('theta_js_K_W','R','1','junction to solder point{jsboard}'),'TL':('temperature_min_C','R','1','operating'),'TH':('temperature_max_C','R','1','operating')}
ONLY = dict(IR='max',CJ='typ',TC='typ',VA='typ',PD='max',IF='max',IFP='max',IFPA='max',VR='max',TJ='max',JA='max',JS='max',TL='min',TH='max',WP='typ',CCT='typ',FL='min',PW='min',VT='typ')
TOP = 'Top view, y down, origin at the pattern centre.'
NOLAND = 'The sheet gives no land pattern.'


def rows(spec,pages,cond,colour=None):
    out = []
    for word,value in zip(*[iter(spec.split())]*2):
        code,_,page = word.partition('@')
        key,letter,factor,says = CODES[code]
        if '/' not in value:
            value = dict(min='{}//',typ='/{}/',max='//{}')[ONLY[code]].format(value)
        if code=='TJ' and cond['absolute']:
            key = 'tj_abs_max_C'
        page,key = page or pages[letter],f'{colour}_{key}' if colour else key
        out.append('|'.join((key,str(page),value,factor,says.format(**cond)))+('|~' if value.strip('/').count('/') else ''))
        if code=='VF':
            out.append(f"{key.replace('vf_V','vf_at_mA')}|{page}|/{cond['at']}/|1|of the values of vf_V")
    return out


def case(name,body,page,pads=None,numbers=None,note='',size='nominal body, maximum height',why=NOLAND):
    """Pads: length along the part, width across it, gap between them, mm; or land rows with the numbers printed for them. Pad 1 stands at the left."""
    if not pads:
        return dict(name=name,body_mm=body,loc=f'p. {page} dimensions, {size}',nolands=why)
    if isinstance(pads,str):
        length,width,gap = map(float,pads.split())
        x = round((gap+length)/2,4)
        return dict(name=name,body_mm=body,lands_mm=[[1,-x,0,length,width],[2,x,0,length,width]],numbers=pads if numbers is None else numbers,note=TOP+note,
                    loc=f'p. {page} recommended pads, length, width and gap {pads} mm; {size}')
    return dict(name=name,body_mm=body,lands_mm=pads,numbers=numbers,note=TOP+note,loc=f'p. {page} recommended pads; {size}')


def vf(page,index,at,title,colour=None,cond='typical, 25 C',milli=True,**k):
    """Current over voltage as drawn, voltage over current as stored."""
    return (page,index,at,f'{colour}_vf_vs_if' if colour else 'vf_vs_if','if_A','vf_V',1e-3 if milli else 1,1,cond,title,dict(dict(swap=True,log=True),**k))


def derate(page,index,at,title,colour=None,cond='continuous current against the ambient temperature',x='T_C',milli=True,**k):
    return (page,index,at,f'{colour}_if_max_vs_temperature' if colour else 'if_max_vs_temperature',x,'if_max_mA',1,1 if milli else 1e3,cond,title,k)


def sheet(file,maker,family,revision,parts,E=2,R=2,S=1,summary='LED, {what}',pins='1=K 2=A',absolute=True,**k):
    """A part: (what, colour or {colour: (pins, facts)}, facts, package, figures, options). cond holds what the conditions of CODES name.
    absolute: the junction temperature stands among the absolute maximum ratings."""
    base = dict(absolute=absolute,at=20,vr=5,temp='25 C',cj='no bias stated',tc='no condition stated',light=None,dominant=None,rev='25 C',dc='25 C',pulse='25 C',burst='',board='no board stated',jsboard='')
    base.update(k.pop('cond',{}))
    pages = dict(E=E,R=R,S=S)
    common = k.pop('rows','')
    if absolute:
        k['gaps'] = dict(tj_max_C='The sheet rates only the absolute maximum: tj_abs_max_C.',**k.get('gaps',{}))
    file += f"#{k.pop('key')}" if 'key' in k else ''
    F[file] = dict(maker=maker,family=family,revision=revision,summary=summary,rows='',parts={},**k)
    for mpn,(what,colour,spec,pkg,figures,*more) in parts.items():
        q = dict(more[0]) if more else {}
        cond = dict(base,**q.pop('cond',{}))
        cond['light'] = cond['light'] or cond['at']
        cond['dominant'] = cond['dominant'] or cond['light']
        lines = rows(common+' '+spec,pages,cond)
        if isinstance(colour,str):
            names = dict(p.split('=') for p in q.get('pins',pins).split())
            chips = {colour:[next(n for n,f in names.items() if f.startswith(s)) for s in 'AK']}
        else:
            chips = {c:v[0] for c,v in colour.items()}
            for c,v in colour.items():
                own = v[2] if len(v)>2 else {}
                light = own.get('light') or own.get('at',cond['light'])
                lines += rows(v[1],pages,dict(cond,**dict(own,light=light,dominant=own.get('dominant') or light)),c)
        extra = q.pop('rows','')
        F[file]['parts'][mpn] = dict(dict(what=what,pins=pins,rows='\n'.join(lines)+('\n'+extra if extra else ''),pkg=pkg,figures=figures,chips=chips),**q)


# --- Kingbright. All sheets are drawn alike: page 3 holds the forward characteristic as its second figure and the derating as its fourth.
def kb(*index):
    k = dict(strokes=.9,crossing=True,chain=True)
    out = []
    for colour,first,at in index or ((None,1,None),):
        out += [vf(3,first,None,'Forward Current vs. Forward Voltage',colour,**k),derate(3,first+2,at,'Forward Current Derating Curve',colour,low=0,end=85,**k)]
    return out


KB = dict(tc='IF = {at} mA, -10 to 85 C',board='FR4 board, pads of 16 mm2 or more each',jsboard=', FR4 board, pads of 16 mm2 or more each',pulse='1/10 duty, 0.1 ms pulses')
IRK = dict(pulse='1/100 duty, 10 us pulses')
NOC = dict(cj_pF='The sheet prints no capacitance.')
CIE = 'The sheet prints two rows of intensity; the starred one, traceable to CIE 127-2007, is taken.'
STARRED = dict(notes=[CIE])


def kingbright(family,parts,pkg,**k):
    """A line: name, words of the sheet for the colour, colour, revision, facts, options (at: the current of the values; file, if not the name)."""
    for mpn,(what,colour,revision,spec,*more) in parts.items():
        q = dict(more[0]) if more else {}
        at,file = q.pop('at',20),q.pop('file',mpn)
        cond = dict(KB,at=at,tc=KB['tc'].format(at=at),**(IRK if colour=='infrared' else {}),**q.pop('cond',{}))
        gaps = {} if ' CJ ' in spec else dict(gaps=NOC)
        q.setdefault('gaps',{}).update(gaps.get('gaps',{}))
        sheet(file if '/' in file else f'kingbright/{file}','Kingbright',family,revision,{mpn:(what,colour,spec,pkg,q.pop('figures',None) or kb(),q)},cond=cond,rows='TL -40 TH 85 VR 5',**k)


CHIP = 'the cathode mark is at pin 1'
kingbright('Kingbright APHHS1005, 0402 chip LED',{
 'APHHS1005CGCK':('green, AlGaInP','green','Rev No: V.17B Date: 01/06/2021','VF /2.1/2.5 IR //10 CJ /15/ TC /-1.9/ WL /570/ WP /574/ PD 75 TJ 115 IF 30 IFP 150 JA 570 JS 370 IV 20/50/ VA 120'),
 'APHHS1005LQBC/D-V':('blue, InGaN, for low currents','blue','Rev No: V.5B Date: 01/09/2021','VF 2.2/2.65/3 IR //50 CJ /100/ TC /-2.9/ WL /465/ WP /460/ PD 120 TJ 115 IF 30 IFP 150 JA 700 JS 600 IV 6/15/ VA 140',dict(at=2,file='APHHS1005LQBC-D-V')),
 'APHHS1005SURCK':('hyper red, AlGaInP','red','Rev No: V.18A Date: 03/25/2021','VF /1.95/2.5 IR //10 CJ /35/ TC /-1.9/ WL /630/ WP /645/ PD 75 TJ 115 IF 30 IFP 185 JA 600 JS 400 IV 40/70/ VA 120',dict(STARRED)),
 'APHHS1005SYCK':('super bright yellow, AlGaInP','yellow','Rev No: V.21B Date: 04/07/2023','VF /2.0/2.5 IR //10 CJ /20/ TC /-1.9/ WL /590/ WP /590/ PD 75 TJ 115 IF 30 IFP 175 JA 690 JS 470 IV 80/150/ VA 120')},
 case('0402 (1005 metric)',[1.,.5,.6],1,'0.7 0.5 0.2',''))
kingbright('Kingbright APT1608, 0603 chip LED',{
 'APT1608CGCK':('green, AlGaInP','green','Rev No: V.22B Date: 04/07/2023','VF /2.1/2.5 IR //10 CJ /15/ TC /-1.9/ WL /570/ WP /574/ PD 75 TJ 115 IF 30 IFP 150 JA 750 JS 580 IV 20/50/ VA 120'),
 'APT1608SURCK':('hyper red, AlGaInP','red','Rev No: V.22A Date: 04/08/2023','VF /1.95/2.5 IR //10 CJ /35/ TC /-1.9/ WL /630/ WP /645/ PD 75 TJ 115 IF 30 IFP 185 JA 480 JS 310 IV 40/80/ VA 120',dict(STARRED)),
 'APT1608SYCK':('super bright yellow, AlGaInP','yellow','Rev No: V.19B Date: 04/08/2023','VF /2.0/2.5 IR //10 CJ /20/ TC /-1.9/ WL /590/ WP /590/ PD 75 TJ 115 IF 30 IFP 175 JA 780 JS 650 IV 80/150/ VA 120'),
 'APT1608SGC':('super bright green, GaP','green','Rev No: V.22B Date: 12/07/2023','VF /2.2/2.5 IR //10 CJ /15/ TC /-2.0/ WL /568/ WP /565/ PD 62.5 TJ 110 IF 25 IFP 140 JA 510 JS 330 IV 5/12/ VA 150'),
 'APT1608EC':('high efficiency red, GaAsP/GaP','red','Rev No: V.18A Date: 02/19/2022','VF /2/2.5 IR //10 CJ /15/ TC /-1.9/ WL /617/ WP /627/ PD 75 TJ 125 IF 30 IFP 160 JA 550 JS 370 IV 3/8/ VA 150',dict(STARRED)),
 'APT1608LSECK/J3-PRV':('hyper red, AlGaInP, for low currents','red','Rev No: V.6A Date: 03/25/2021','VF 1.5/1.8/2.1 IR //10 CJ /27/ TC /-2.0/ WL /625/ WP /640/ PD 84 TJ 115 IF 30 IFP 150 JA 400 JS 300 IV 20/40/ VA 120',dict(STARRED,at=2,file='APT1608LSECK-J3-PRV')),
 'APT1608LSYCK/J3-PRV':('super bright yellow, AlGaInP, for low currents','yellow','Rev No: V.5B Date: 01/06/2021','VF 1.5/1.85/2.1 IR //10 CJ /45/ TC /-2/ WL /590/ WP /590/ PD 75 TJ 115 IF 30 IFP 140 JA 520 JS 420 IV 15/25/ VA 120',dict(at=2,file='APT1608LSYCK-J3-PRV')),
 'APT1608LZGCK':('green, InGaN, for low currents','green','Rev No: V.8B Date: 04/08/2023','VF 2.2/2.65/3.0 IR //50 CJ /45/ TC /-2.9/ WL /525/ WP /515/ PD 102.5 TJ 115 IF 25 IFP 150 JA 570 JS 380 IV 50/100/ VA 130',dict(at=2)),
 'APT1608LVBC/D':('blue, InGaN, for low currents','blue','Rev No: V.7B Date: 01/06/2021','VF 2.2/2.65/3.0 IR //50 CJ /100/ TC /-2.9/ WL /470/ WP /465/ PD 120 TJ 115 IF 30 IFP 100 JA 510 JS 350 IV 15/24/ VA 130',dict(at=2,file='APT1608LVBC-D'))},
 case('0603 (1608 metric)',[1.6,.8,.85],1,'0.8 0.8 0.85',''))
kingbright('Kingbright APT2012, 0805 chip LED',{
 'APT2012CGCK':('green, AlGaInP','green','Rev No: V.22B Date: 03/14/2025','VF /2.1/2.5 IR //10 TC /-1.9/ WL /570/ WP /574/ PD 75 TJ 115 IF 30 IFP 150 JA 550 JS 380 IV 20/50/ VA 140'),
 'APT2012SURCK':('hyper red, AlGaInP','red','Rev No: V.21A Date: 03/17/2025','VF /1.95/2.5 IR //10 TC /-1.9/ WL /630/ WP /645/ PD 75 TJ 115 IF 30 IFP 185 JA 530 JS 360 IV 40/80/ VA 140',dict(STARRED)),
 'APT2012LSECK/J3-PRV':('hyper red, AlGaInP, for low currents','red','Rev No: V.8A Date: 03/14/2025','VF 1.5/1.8/2.1 IR //10 TC /-2.0/ WL /625/ WP /640/ PD 84 TJ 115 IF 30 IFP 150 JA 380 JS 280 IV 20/40/ VA 140',dict(STARRED,at=2,file='APT2012LSECK-J3-PRV')),
 'APT2012LSYCK/J3-PRV':('super bright yellow, AlGaInP, for low currents','yellow','Rev No: V.5B Date: 03/14/2025','VF 1.5/1.85/2.1 IR //10 TC /-2/ WL /590/ WP /590/ PD 75 TJ 115 IF 30 IFP 140 JA 520 JS 410 IV 15/25/ VA 140',dict(at=2,file='APT2012LSYCK-J3-PRV')),
 'APT2012SYCK':('super bright yellow, AlGaInP','yellow','Rev No: V.19B Date: 03/17/2025','VF /2.0/2.5 IR //10 TC /-1.9/ WL /590/ WP /590/ PD 75 TJ 115 IF 30 IFP 175 JA 640 JS 460 IV 80/150/ VA 140'),
 'APT2012SGC':('super bright green, GaP','green','Rev No: V.18B Date: 06/03/2025','VF /2.2/2.5 IR //10 TC /-2.0/ WL /568/ WP /565/ PD 62.5 TJ 110 IF 25 IFP 140 JA 500 JS 310 IV 5/12/ VA 160'),
 'APT2012EC':('high efficiency red, GaAsP/GaP','red','Rev No: V.13A Date: 09/08/2021','VF /2/2.5 IR //10 CJ /15/ TC /-1.9/ WL /617/ WP /627/ PD 75 TJ 125 IF 30 IFP 160 JA 570 JS 380 IV 3/8/ VA 160',dict(STARRED)),
 'APT2012VBC/D':('blue, InGaN','blue','Rev No: V.10B Date: 03/17/2025','VF /3.3/4.0 IR //50 TC /-2.9/ WL /470/ WP /465/ PD 120 TJ 115 IF 30 IFP 100 JA 350 JS 190 IV 120/180/ VA 140',dict(file='APT2012VBC-D')),
 'APT2012LVBC/D':('blue, InGaN, for low currents','blue','Rev No: V.8B Date: 03/17/2025','VF 2.2/2.65/3.0 IR //50 TC /-2.9/ WL /470/ WP /465/ PD 120 TJ 115 IF 30 IFP 100 JA 350 JS 190 IV 15/24/ VA 140',dict(at=2,file='APT2012LVBC-D')),
 'APT2012F3C':('infrared emitter, 940 nm, GaAs','infrared','Rev No: V.15A Date: 11/16/2024','VF /1.2/1.6 IR //10 TC /-1.2/ WP /940/ PD 90 TJ 115 IF 50 IFP 1200 JA 370 JS 210 IE 0.8/2/ VA 160',dict(STARRED))},
 case('0805 (2012 metric)',[2.,1.25,.85],1,'1.25 1.1 1.1',''))
kingbright('Kingbright APT3216, 1206 chip LED',{
 'APT3216CGCK':('green, AlGaInP','green','Rev No: V.20B Date: 03/17/2025','VF /2.1/2.5 IR //10 TC /-1.9/ WL /570/ WP /574/ PD 75 TJ 115 IF 30 IFP 150 JA 630 JS 500 IV 20/50/ VA 140'),
 'APT3216SYCK':('super bright yellow, AlGaInP','yellow','Rev No: V.18B Date: 03/17/2025','VF /2.0/2.5 IR //10 TC /-1.9/ WL /590/ WP /590/ PD 75 TJ 115 IF 30 IFP 175 JA 650 JS 510 IV 80/150/ VA 140'),
 'APT3216EC':('high efficiency red, GaAsP/GaP','red','Rev No: V.15A Date: 12/13/2024','VF /2.0/2.5 IR //10 TC /-1.9/ WL /617/ WP /627/ PD 75 TJ 125 IF 30 IFP 160 JA 730 JS 560 IV 3/8/ VA 160',dict(STARRED)),
 'APT3216SGC':('super bright green, GaP','green','Rev No: V.18B Date: 12/14/2024','VF /2.2/2.5 IR //10 TC /-2.0/ WL /568/ WP /565/ PD 62.5 TJ 110 IF 25 IFP 140 JA 700 JS 520 IV 5/12/ VA 160'),
 'APT3216QBC/D':('blue, InGaN','blue','Rev No: V.17B Date: 03/15/2025','VF /3.3/4.0 IR //50 TC /-2.9/ WL /465/ WP /460/ PD 120 TJ 115 IF 30 IFP 150 JA 730 JS 570 IV 40/100/ VA 150',dict(file='APT3216QBC-D')),
 'APT3216LSECK/J3-PRV':('hyper red, AlGaInP, for low currents','red','Rev No: V.9A Date: 03/17/2025','VF 1.5/1.8/2.1 IR //10 TC /-2.0/ WL /625/ WP /640/ PD 84 TJ 115 IF 30 IFP 150 JA 600 JS 450 IV 20/40/ VA 140',dict(STARRED,at=2,file='APT3216LSECK-J3-PRV')),
 'APT3216LZGCK':('green, InGaN, for low currents','green','Rev No: V.4B Date: 03/14/2025','VF 2.2/2.65/3.0 IR //50 TC /-2.9/ WL /525/ WP /515/ PD 102.5 TJ 115 IF 25 IFP 150 JA 730 JS 570 IV 50/100/ VA 150',dict(at=2)),
 'APT3216SURCK':('hyper red, AlGaInP','red','Rev No: V.16A Date: 03/17/2025','VF /1.95/2.5 IR //10 TC /-1.9/ WL /630/ WP /645/ PD 75 TJ 115 IF 30 IFP 185 JA 660 JS 490 IV 40/80/ VA 140',dict(STARRED))},
 case('1206 (3216 metric)',[3.2,1.6,.95],1,'1.75 1.5 2.0',''))
kingbright('Kingbright APTR3216, 1206 reverse-mount chip LED',{
 'APTR3216SURCK':('hyper red, AlGaInP','red','Rev No: V.20A Date: 03/21/2025','VF /1.95/2.5 IR //10 TC /-1.9/ WL /630/ WP /645/ PD 75 TJ 115 IF 30 IFP 185 JA 690 JS 570 IV 40/80/ VA 140',
                  dict(notes=[CIE,'The part shines through the board: the sheet draws a hole of 2.1 x 2.3 mm between the pads.']))},
 case('1206 (3216 metric)',[3.2,1.6,1.25],1,'1.5 1.6 2.1',''))
LEADS = dict(pins='1=K 2=A',notes=['The leads carry no numbers in the sheet: 1 is the cathode, the shorter lead at the flat of the rim.'])
RIM = dict(LEADS,notes=LEADS['notes']+[CIE])
ROUND = dict(pins='1=K 2=A',notes=['The leads carry no numbers in the sheet: 1 is the cathode, the shorter lead; the rim has no flat.'])
RROUND = dict(ROUND,notes=ROUND['notes']+[CIE])
def round_led(name,body,hole,page=1):
    return case(name,body,page,why=f'Leaded part: the sheet gives holes of {hole} mm at 2.54 mm pitch, no pads.',size='width over the rim, nominal; height without leads, maximum')
kingbright('Kingbright WP710A10, 3 mm round LED',{
 'WP710A10SGD':('super bright green, GaP','green','Rev No: V.7B Date: 05/04/2020','VF /2.2/2.5 IR //10 CJ /15/ TC /-2/ WL /568/ WP /565/ PD 62.5 TJ 110 IF 25 IFP 140 JA 680 JS 460 IV 18/40/ VA 50',dict(ROUND)),
 'WP710A10ID':('high efficiency red, GaAsP/GaP','red','Rev No: V.12A Date: 08/11/2023','VF /1.9/2.3 IR //10 CJ /15/ TC /-1.9/ WL /617/ WP /627/ PD 75 TJ 125 IF 30 IFP 160 JA 680 JS 450 IV 12/30/ VA 50',dict(RROUND,at=10)),
 'WP710A10SRD/D':('super bright red, GaAlAs','red','Rev No: V.8A Date: 09/11/2020','VF /1.85/2.5 IR //10 CJ /45/ TC /-1.9/ WL /640/ WP /655/ PD 75 TJ 115 IF 30 IFP 155 JA 690 JS 450 IV 70/140/ VA 50',dict(RROUND,file='WP710A10SRD-D')),
 'WP710A10SYD':('super bright yellow, AlGaInP','yellow','Rev No: V.8B Date: 01/08/2021','VF /2/2.5 IR //10 CJ /25/ TC /-2/ WL /590/ WP /590/ PD 75 TJ 115 IF 30 IFP 150 JA 780 JS 540 IV 480/900/ VA 50',dict(ROUND)),
 'WP710A10F3C':('infrared emitter, 940 nm, GaAs','infrared','Rev No: V.9A Date: 11/19/2024','VF /1.2/1.6 IR //10 TC /-1.2/ WP /940/ PD 90 TJ 115 IF 50 IFPA 1.2 JA 540 JS 320 IE 3/8/ VA 30',dict(RROUND,notes=RROUND['notes']+['At 50 mA the sheet gives 12 mW/sr at least and 25 typically.']))},
 round_led('Radial, 3 mm round, 2.54 mm pitch',[3.2,3.2,4.9],'0.9'))
kingbright('Kingbright WP7113, 5 mm round LED',{
 'WP7113SGD':('super bright green, GaP','green','Rev No: V.11B Date: 01/09/2021','VF /2.2/2.5 IR //10 CJ /15/ TC /-2/ WL /568/ WP /565/ PD 62.5 TJ 110 IF 25 IFP 140 JA 590 JS 460 IV 18/40/ VA 30',dict(LEADS)),
 'WP7113ID':('high efficiency red, GaAsP/GaP','red','Rev No: V.14A Date: 01/08/2026','VF /1.9/2.3 IR //10 TC /-1.9/ WL /617/ WP /627/ PD 75 TJ 125 IF 30 IFP 160 JA 560 JS 390 IV 18/40/ VA 30',dict(RIM,at=10)),
 'WP7113SURDK':('hyper red, AlGaInP','red','Rev No: V.8A Date: 03/26/2025','VF /1.95/2.5 IR //10 TC /-1.9/ WL /630/ WP /645/ PD 75 TJ 115 IF 30 IFP 185 JA 490 JS 320 IV 400/750/ VA 30',dict(RIM)),
 'WP7113SRD/D':('super bright red, GaAlAs','red','Rev No: V.9A Date: 08/05/2020','VF /1.85/2.5 IR //10 CJ /45/ TC /-1.9/ WL /640/ WP /655/ PD 75 TJ 115 IF 30 IFP 155 JA 580 JS 430 IV 120/210/ VA 30',dict(RIM,file='WP7113SRD-D')),
 'WP7113QBC/D':('blue, InGaN','blue','Rev No: V.18B Date: 03/26/2025','VF /3.3/4.0 IR //50 TC /-3.0/ WL /465/ WP /460/ PD 120 TJ 115 IF 30 IFP 150 JA 610 JS 420 IV 3100/4500/ VA 20',dict(LEADS,file='WP7113QBC-D')),
 'WP7113ZGCK':('green, InGaN','green','Rev No: V.10B Date: 03/26/2025','VF /3.3/4.1 IR //50 TC /-3.0/ WL /525/ WP /515/ PD 102.5 TJ 115 IF 25 IFP 150 JA 610 JS 440 IV 14000/26000/ VA 20',dict(LEADS)),
 'WP7113SF7C':('infrared emitter, 850 nm, GaAlAs','infrared','Rev No: V.8B Date: 11/19/2024','VF /1.4/1.6 IR //10 TC /-1.3/ WP /850/ PD 95 TJ 120 IF 50 IFPA 1 JA 410 JS 250 IE 12/30/ VA 20',dict(LEADS,notes=LEADS['notes']+['At 50 mA the sheet gives 40 mW/sr at least and 90 typically.'],figures=kb((None,1,(50,33.4)))))},
 round_led('Radial, 5 mm round, 2.54 mm pitch',[5.9,5.9,8.85],'0.9'))


RED,GREEN,YELLOW = 'VF /1.95/2.5 IR //10 TC /-1.9/ WL /630/ WP /645/ PD 75 TJ 115 IF 30','VF /2.1/2.5 IR //10 TC /-1.9/ WL /570/ WP /574/ PD 75 TJ 115 IF 30','VF /2.0/2.5 IR //10 TC /-1.9/ WL /590/ WP /590/ PD 75 TJ 115 IF 30'
kingbright('Kingbright APTF1616, 0606 three-colour chip LED',{
 'APTF1616SURKCGKSYKC':('red, green and yellow with a common anode, AlGaInP',{
   'red':(['1','2'],RED+' IFP 185 JA 790 JS 660 IV 40/80/'),'green':(['1','3'],GREEN+' IFP 150 JA 700 JS 530 IV 20/50/'),'yellow':(['1','4'],YELLOW+' IFP 175 JA 790 JS 620 IV 80/120/')},
   'Rev No: V.9A Date: 03/18/2025','VA 130',dict(STARRED,pins='1=A 2=K_RED 3=K_GREEN 4=K_YELLOW',figures=kb(('red',1,None),('green',5,None),('yellow',9,None))))},
 case('0606 (1616 metric)',[1.6,1.6,.9],1,[[1,.875,.5,.85,.5],[2,-.875,.5,.85,.5],[3,-.875,-.5,.85,.5],[4,.875,-.5,.85,.5]],'',' Overall 2.6 x 1.5 mm, gaps 0.9 and 0.5 mm.'))
kingbright('Kingbright APHB1608, 0603 two-colour chip LED',{
 'APHB1608SGEC':('green and red, two separate chips, GaP and GaAsP/GaP',{
   'green':(['1','2'],'VF /2.2/2.5 IR //10 TC /-2.0/ WL /568/ WP /565/ PD 62.5 TJ 110 IF 25 IFP 140 JA 550 JS 420 IV 5/15/'),
   'red':(['3','4'],'VF /2.0/2.5 IR //10 TC /-1.9/ WL /617/ WP /627/ PD 75 TJ 125 IF 30 IFP 160 JA 560 JS 420 IV 5/12/')},
   'Rev No: V.10A Date: 08/12/2025','VA 130',dict(STARRED,pins='1=A_GREEN 2=K_GREEN 3=A_RED 4=K_RED',figures=kb(('green',1,None),('red',5,None))))},
 case('0603 (1608 metric)',[1.6,.8,.65],1,[[1,.6,.35,.5,.4],[2,-.6,.35,.5,.4],[3,.6,-.35,.5,.4],[4,-.6,-.35,.5,.4]],'',' Overall 1.7 x 1.1 mm.'))
kingbright('Kingbright WP154A4, 5 mm round three-colour LED',{
 'WP154A4SUREQBFZGC':('red, green and blue with a common cathode',{
   'red':(['1','2'],'VF /1.9/2.5 IR //10 TC /-1.9/ WL /630/ WP /645/ PD 75 TJ 115 IF 30 IFP 200 JA 340 JS 270 IV 200/400/'),
   'blue':(['3','2'],'VF /3.3/4.0 IR //50 TC /-3.0/ WL /465/ WP /460/ PD 120 TJ 115 IF 30 IFP 150 JA 190 JS 110 IV 400/900/'),
   'green':(['4','2'],'VF /3.3/4.1 IR //50 TC /-3.0/ WL /525/ WP /515/ PD 102.5 TJ 115 IF 25 IFP 150 JA 280 JS 220 IV 1900/3600/')},
   'Rev No: V.11A Date: 03/25/2025','VA 50',dict(STARRED,pins='1=A_RED 2=K 3=A_BLUE 4=A_GREEN',figures=kb(('red',1,None),('blue',5,None),('green',9,None))))},
 case('Radial, 5 mm round, four leads at 1.27 mm pitch',[5.9,5.9,8.85],1,why='Leaded part: the sheet gives holes of 0.9 mm at 1.27 mm pitch, no pads.',size='width over the rim, nominal; height without leads, maximum'))


# --- Broadcom HSMx-C chip LEDs. 1 is the end with the mark, the cathode; on the AlGaAs parts (HSMH) it is the anode
PICTURE = 'The figure of the sheet is a picture, not a drawing: it was not read.'
BCG = dict(vf_vs_if=PICTURE,ir_uA='The sheet only states a reverse voltage of at least 5 V at 100 uA.',ifp_max_mA='The sheet gives no pulse rating.',vf_tempco_mV_K='The sheet prints no temperature coefficient.',
           theta_ja_K_W='The sheet draws its derating for 600 and 800 K/W, a matter of the board, and rates none.')
def hsm(series,name,body,pads,js,parts):
    out = {}
    for color,(what,colour,vf_typ,cj,iv,wp,wl) in dict(HSMS=('red, AlInGaP','red','2.1','5','2.8/10.0/','630','626'),HSMD=('orange, AlInGaP','orange','2.2','7','2.8/8.0/','605','604'),
      HSMY=('yellow, AlInGaP','yellow','2.1','6','2.8/8.0/','589','586'),HSMG=('green, AlInGaP','green','2.2','9','4.5/15.0/','570','572'),HSMH=('red, AlGaAs','red','1.8','18','7.2/17.0/','660','639')).items():
        if color not in parts:
            continue
        hot,big = color=='HSMH',series=='C150'
        amps,pd = ('30','78') if hot and big else ('25','65') if hot or big else ('20','52')
        at,theta = ((38,27.5),800) if hot and big else ((50,25),600) if hot else ((60,17),800) if big else ((60,20),600)
        out[f'{color}-{series}'] = (what,colour,f'VF 1.6/{vf_typ}/2.6 CJ /{cj}/ JS@7 /{js[hot]}/ IV {iv} WP {wp} WL /{wl}/ VA 170 IF {amps} PD {pd} VR 5 TJ 95 TL -40 TH 85',case(name,body,11,pads,None,' 1 is the end with the mark.',f'body p. {3 if "C19" in series else 2}, nominal, height maximum'),
          [derate(9,0,at,'Figure 4',cond=f'continuous current against the ambient temperature, junction to ambient {theta} K/W',end=85)],dict(gaps=BCG,pins='1=A 2=K' if hot else '1=K 2=A',
          notes=['The pads carry no numbers in the sheet: 1 is the end with the mark, the '+('anode on the AlGaAs parts.' if hot else 'cathode.')]))
    sheet('broadcom/0551','Broadcom',f'Broadcom HSMx-{series}, {name[:4]} chip LED','AV02-0551EN',out,E=7,R=6,S=7,cond=dict(cj='VF = 0 V, 1 MHz',jsboard=' (to the pin)'),key=series)


hsm('C150','1206 (3216 metric)',[3.2,1.6,1.2],'1.5 1.5 2.0',('400','460'),('HSMS','HSMY','HSMG','HSMH'))
hsm('C170','0805 (2012 metric)',[2.,1.25,.9],'1.2 1.2 0.9',('250','300'),('HSMS','HSMD','HSMY','HSMG'))
hsm('C190','0603 (1608 metric)',[1.6,.8,.9],'0.8 0.8 0.7',('250','300'),('HSMS','HSMD','HSMY','HSMG','HSMH'))
hsm('C191','0603 (1608 metric)',[1.6,.8,.7],'0.8 0.8 0.7',('250','300'),('HSMS','HSMY','HSMG'))


# --- Cree XLamp power LEDs. The order code fixes the least flux and the colour range. The derating is that of the largest resistance to ambient drawn
CREEG = dict(ir_uA='The sheet prints no reverse current.',cj_pF=NOC['cj_pF'],ifp_max_mA='The sheet gives no pulse rating.',pd_W='The sheet prints no power rating: the junction temperature limits it.',
             theta_ja_K_W='A matter of the board; the sheet gives junction to solder point.',temperature_min_C='The sheet prints no operating range, only the largest junction temperature.',
             temperature_max_C='The sheet prints no operating range, only the largest junction temperature.')
CREEN = ['The pads carry no numbers in the sheet: 1 is the cathode, 2 the anode.']
PAD3 = dict(pins='1=K 2=A 3=PAD',notes=[CREEN[0]+' 3 is the centre pad, isolated from both.'])
def xp(height,page):
    return case('XP, 3.45 mm square, 3 pads',[3.45,3.45,height],page,[[1,-1.4,0,.5,3.3],[2,1.4,0,.5,3.3],[3,0,0,1.3,3.3]],'',size=f'nominal body, maximum height with the dome, p. {page-1}')
def cree(file,series,revision,E,R,parts,k,pkg,**q):
    out = {}
    for mpn,(what,colour,spec,curves,*more) in parts.items():
        m = dict(more[0]) if more else {}
        hot = m.pop('hot',False)
        gaps = dict(CREEG,**m.pop('gaps',{}))
        for name in ('vf_vs_if','if_max_vs_temperature'):
            if not any(f[3]==name for f in curves):
                gaps.setdefault(name,'Figure not read: its axes could not be told from the drawing.')
        out[mpn] = (what,colour,spec+(' VT@{} 85'.format(m.pop('hotpage',E)) if hot else ''),m.pop('pkg',pkg),curves,dict(k,gaps=gaps,cond=dict(temp='junction at 85 C') if hot else dict(temp='junction at 25 C'),**m))
    sheet('cree/'+file,'Cree LED',f'Cree {series}',revision,out,E=E,R=R,S=R,cond=dict(at=350,tc='no current stated',vr=1,dc='no temperature stated',rev='no temperature stated'),summary='power LED, {what}',absolute=False,**q)


def cv(page,index,at,tj=25,**k):
    return vf(page,index,at,'Electrical Characteristics',cond=f'typical, junction at {tj} C',**k)
def cd(page,index,at,theta):
    return derate(page,index,at,'Thermal Design',cond=f'continuous current against the ambient temperature, junction to ambient {theta} K/W',zero=True,low=0,high=150.5)


cree('xpe','XLamp XP-E','REV 32',3,3,{
 'XPEWHT-L1-0000-00HE7':('white, 3000 K','white','VF /2.93/3.4 TC /-1.5/ JS /5.8/ VA 115 IF 1000 VR 1 TJ 150 FL@7 139 CCT@7 3000',[cv(14,0,None),cd(18,0,(100,608),25)]),
 'XPEBLU-L1-0000-00301':('blue','blue','VF /2.95/3.4 TC /-1.9/ JS /5.7/ VA 130 IF 1000 VR 1 TJ 150 FL@9 45.7 WL@9 465//485',[cv(14,1,(3.0,430)),cd(18,1,(100,767),20)]),
 'XPEGRN-L1-0000-00N01':('green','green','VF /2.85/3.25 TC /-1.2/ JS /9/ VA 130 IF 1000 VR 1 TJ 150 FL@9 180 WL@9 520//535',[cv(14,1,(3.0,596)),cd(18,2,(100,527),30)]),
 },PAD3,xp(2.13,34))
cree('xpe2','XLamp XP-E2','REV 25B',4,3,{
 'XPEBWT-L1-0000-00FE7':('white, 3000 K','white','VF /2.84/3.1 TC@3 /-1.5/ JS /5.8/ VA 110 IF 1500 VR 1 TJ@4 150 FL@8 122 CCT@8 3000',[cv(16,0,None,85),cd(20,0,(100,670),25)],dict(hot=True,printed='00FE7')),
 'XPEBRY-L1-0000-00T01':('royal blue','blue','VF /2.93/3.4 TC@3 /-1.5/ JS /5.7/ VA 135 IF 1200 VR 1 TJ@4 150 PW@10 675 WL@10 450//465',[cv(16,1,(3.0,470)),cd(20,1,(100,608),25)]),
 'XPEBBL-L1-0000-00301':('blue','blue','VF /2.85/3.4 TC@3 /-1.9/ JS /5.7/ VA 135 IF 1200 VR 1 TJ@4 150 FL@10 45.7 WL@10 465//485',[cv(16,1,(3.0,635)),cd(20,2,(100,614),25)]),
 'XPEBGR-L1-0000-00M01':('green','green','VF /2.7/3.25 TC@3 /-1.2/ JS /9/ VA 135 IF 1500 VR 1 TJ@4 150 FL@11 172 WL@11 520//535',[cv(16,1,(3.0,958)),cd(20,3,(100,633),25)]),
 'XPEBAM-L1-0000-00A01':('amber','amber','VF /2.18/2.6 TC@3 /-2.1/ JS /7.5/ VA 130 IF 1500 VR 1 TJ@4 150 FL@12 87.4 WL@12 585//595',[cv(16,1,(2.3,533)),cd(20,5,(100,819),25)]),
 'XPEBRD-L1-0000-00801':('red','red','VF /2.08/2.6 TC@3 /-1.4/ JS /2.5/ VA 130 IF 1500 VR 1 TJ@4 150 FL@13 73.9 WL@13 620//630',[cv(16,1,(2.3,727)),cd(21,1,(100,893),25)]),  # p. 21 as drawn: red-orange, red; photo red, far red; S Line far red
 'XPEBFR-L1-0000-00B01':('far red, 720 to 740 nm','red','VF /1.88/2.2 TC@3 /-1.3/ JS /1.4/ VA 140 IF 1500 VR 10 TJ@4 150 PW@13 400 WP@13 720//740',[cv(16,1,(2.3,1382)),cd(21,3,(100,937),25)]),
 },PAD3,xp(2.39,39))
cree('xpg3','XLamp XP-G3','REV 21B',3,3,{
 'XPGDWT-01-0000-00LE1':('white, 6500 K, standard version','white','VF /2.70/2.90 JS /1.1/ VA 125 IF 2000 VR 1 TJ 150 FL@4 164 CCT@4 6500',[cv(20,0,None,85),cd(26,0,(100,714),25)],dict(hot=True,gaps=dict(vf_tempco_mV_K='The sheet prints the coefficient for the colours, not for white.'))),
 'XPGDWT-BS-0000-00PE5':('white, 4000 K, S Line','white','VF /2.70/2.90 JS /1.1/ VA 125 IF 2000 VR 1 TJ 150 FL@12 188 CCT@12 4000',[cv(20,1,None,85),cd(26,1,(100,714),25)],dict(hot=True,gaps=dict(vf_tempco_mV_K='The sheet prints the coefficient for the colours, not for white.'))),
 'XPGDRY-L1-0000-00601':('royal blue','blue','VF /2.79/3.0 TC /-1.6/ JS /0.9/ VA 130 IF 2000 VR 1 TJ 150 PW@14 730 WP@14 440//455',[]),
 'XPGDPR-LS-0000-00H01':('photo red, 650 to 670 nm','red','VF /1.87/2.2 TC /-0.9/ JS /1.2/ VA 123 IF 1500 VR 1 TJ 150 PW@15 550 WP@15 650//670',[cd(26,3,(100,938),25)]),
 'XPGDFR-LS-0000-00F01':('far red, 720 to 740 nm','red','VF /1.80/2.2 TC /-1.4/ JS /1.4/ VA 130 IF 1500 VR 1 TJ 150 PW@15 500 WP@15 720//740',[cd(26,4,(100,955),25)]),
 },PAD3,xp(2.39,45))
def xq(height,page):
    return case('XQ, 1.6 mm square, 2 pads',[1.6,1.6,height],116,'0.60 1.50 0.30','',size=f'nominal body, maximum height with the dome, p. {page}')
for page,name,code,mw,limits,figure in ((18,'royal blue','XQEROY','PW@{} 600','WL@{} 450//465',(22,(25,0,(100,633),25))),(26,'blue','XQEBLU','FL@{} 45.7','WL@{} 465//485',(29,(32,0,(100,587),25)))):
    for i,(kind,bin,volt,angle,height,mech) in enumerate((('00','high density','2.9' if page==18 else '2.8','125',1.73,113),('H0','high intensity','2.8' if page==18 else '2.75','130',.93,115))):
        sale = page+1+(i if page==18 else 0)
        mpn = f'{code}-{kind}-0000-000000'+('Q01' if page==18 else '301')
        cree('xqe',f'XLamp XQ-E',f'REV 22B',page,page,{mpn:(f'{name}, {bin}','blue',f'VF /{volt}/3.25 TC /-1.2/ JS /3/ VA {angle} IF 1500 VR 1 TJ 150 {mw.format(sale)} {limits.format(sale)}',
             [cv(figure[0],i,None),cd(*figure[1])])},dict(notes=CREEN),xq(height,mech),key=mpn)

# --- Sheets kept by LCSC. Their figures are pictures
def plain(noun,**k):
    """The gaps of a sheet that prints a table of ratings and one of characteristics and no more."""
    return dict(dict(cj_pF='The sheet prints no capacitance.',vf_tempco_mV_K='The sheet prints no temperature coefficient.',tj_max_C='The sheet gives an ambient range, no junction temperature.',
                     theta_ja_K_W='The sheet prints no thermal resistance.',vf_vs_if=f'{noun}',if_max_vs_temperature=f'{noun}'),**k)
NOFIG,TENTH = 'The figure of the sheet is a picture, not a drawing: it was not read.','1/10 duty, 0.1 ms pulses'


PRINTED = {'LTST-C19HE1WT':'0.25 0.25 0.4'}                 # the columns of the sheet stand in another order than its chips here
def liteon(file,mpn,what,colour,revision,spec,pkg,R,E,gaps=(),pins='1=K 2=A',notes=(),undated=False,derating=None,image=False,**cond):
    """derating: (mA/C as printed in the ratings, one per column; C from which the table lowers the current; page of the figure; C from which the figure does, where that is another).
    Each figure was compared with the line of its table: they agree within the reading, but for the starts named here and for the red chip of LTST-C19HE1WT."""
    gaps,curves,doubts = plain(NOFIG,**dict(gaps)),{},[]
    if derating:
        del gaps['if_max_vs_temperature']
        slopes,start,figure,*other = derating
        begin = other[0] if other else start
        chips = {c+'_':v[1] for c,v in colour.items()} if isinstance(colour,dict) else {'':spec}
        for (c,facts),slope in zip(chips.items(),slopes.split()):
            rated,hot = (float(re.search(rf'\b{k} (\S+)',x)[1]) for k,x in (('IF',facts),('TH',spec)))
            line = lambda first:max(rated-float(slope)*(hot-first),0)
            assert line(begin)>0
            curves[c+'if_max_vs_temperature'] = dict(x='T_C',y='if_max_mA',points=[[25.,rated],*([[float(begin),rated]] if begin>25 else []),[hot,round(line(begin),4)]],method='computed',
                cond=f'continuous current against the ambient temperature, from the slope in the table of ratings: {slope} mA/C from {begin} C'+(f' as the figure draws it, where the table says from {start} C' if other else ''),
                loc=f'p. {R} ratings, Derating Linear From {start} C'+(f'; p. {figure} Fig. 3 for the start' if other else '')+(', read from the rendered page' if image else ''),
                **({} if image else dict(printed=rf'Derating Linear From {start} ?\S{{1,2}}\s+'+r'\s+'.join(PRINTED.get(mpn,slopes).split())+r'\s+mA')))
        if other:
            doubts = [('figure','if_max_vs_temperature',f'The table of ratings (p. {R}) lowers the current by {slope} mA/C from {start} C, to {line(start):g} mA at {hot:g} C; Fig. 3 (p. {figure}) draws it falling from {begin} C, with which the same slope ends at {line(begin):g} mA.',
                       'the lower line: the slope of the table from the start of the figure')]
    if isinstance(colour,dict) and all(' CJ ' in v[1] for v in colour.values()):
        del gaps['cj_pF']
    sheet('lcsc/'+file,'Lite-On',f'Lite-On {re.match(r"LTST-[A-Z][0-9]{3}|LTST-C19HE1",mpn)[0]}, chip LED',revision,{mpn:(what,colour,spec,pkg,[],dict(gaps=gaps,pins=pins,notes=list(notes),curves=curves,**({'ambiguities':doubts} if doubts else {})))},
          E=E,R=R,S=E,absolute=False,undated=undated,cond=dict(cond,pulse=TENTH,cj='VF = 0 V, 1 MHz'))


NOVR = 'The sheet rates no reverse voltage and calls the part not designed for reverse operation; 5 V is the condition of the leakage test.'
ENDS = ['The pads carry no numbers in the sheet: 1 is the cathode, at the mark.']
LATE = ('0.4',50,7,25)
C191 = lambda page=8:case('0603 (1608 metric)',[1.6,.8,.65],page,'0.8 0.8 0.7','',size='pads of a drawing that is a picture, 2.3 over all; body p. 2, nominal, maximum height')
liteon('C125099','LTST-C191KRKT','red, AlInGaP','red','Revision: F','VF /2.0/2.4 IR //10 CJ /40/ WL /631/ WP /639/ IV 18.0/54.0/180.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',C191(),3,5,derating=LATE,notes=ENDS,dominant=5)
liteon('C125100','LTST-C191KSKT','yellow, AlInGaP','yellow','Revision: G','VF 1.80//2.40 IR //10 CJ /40/ WL 584.5//597.0 WP /588/ IV 28.0//180.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',C191(),3,5,derating=LATE,notes=ENDS)
liteon('C99290','LTST-C191TBKT','blue, InGaN','blue','Revision: I','VF 2.80//3.80 IR //10 WL 465.0//475.0 WP /468/ IV 28.0//180.0 VA 130 PD 76 IFP 100 IF 20 TL -20 TH 80',C191(),3,5,dict(vr_max_V=NOVR),notes=ENDS)
liteon('C160478','LTST-C191KFKT','orange, AlInGaP','orange','Revision: F','VF /2.0/2.4 IR //10 WL /605/ WP /611/ IV 45.0/90.0/ VA 130 PD 75 IFP 80 IF 30 TL -30 TH 85',C191(),3,5,
       dict(vr_max_V='The sheet rates no reverse voltage; 5 V is the condition of the leakage test.'),notes=ENDS)
liteon('C125094','LTST-C190KGKT','green, AlInGaP','green','Revision: N','VF 1.9//2.4 IR //10 WL 567.5//576.5 WP /574.0/ IV 18.0//71.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -30 TH 85',
       case('0603 (1608 metric)',[1.6,.8,.9],7,'0.8 0.8 0.7','',size='pads of a drawing that is a picture, 2.3 over all; body p. 2, nominal, maximum height'),3,4,notes=ENDS)
liteon('C125103','LTST-C193TBKT-5A','blue, InGaN, for low currents','blue','undated','VF 2.65/2.80/3.05 IR //10 WL 465.0//475.0 WP /468/ IV 11.2/15.0/45.0 VA 130 PD 76 IFP 100 IF 20 VR 5 TL -20 TH 80',
       case('0603 (1608 metric)',[1.6,.8,.45],7,'0.8 0.8 0.7','',size='pads of a drawing that is a picture, 2.3 over all; body p. 1, nominal, maximum height'),2,4,
       derating=('0.25',25,6),notes=ENDS,undated=True,at=5)
liteon('C125113','LTST-S270KGKT','green, AlInGaP, light to the side','green','Revision: I','VF /2.0/2.4 IR //10 WL /571/ WP /574/ IV 18.0//71.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -30 TH 85',
       case('0602 side view, 1.65 x 1.15 mm',[1.65,1.15,.7],8,'1.10 1.10 0.90','',size='body p. 2, nominal, maximum height'),3,5,notes=ENDS)
liteon('C125110','LTST-C235KGKRKT','green and red, two separate chips, AlInGaP, mounted face down over a cutout',{'green':(['2','1'],'VF /2.0/2.4 IR //10 WL /571/ WP /574/ IV 18.0/35.0/ PD 75 IFP 80 IF 30'),
       'red':(['3','4'],'VF /2.0/2.4 IR //10 WL /631/ WP /639/ IV 18.0/45.0/ PD 75 IFP 80 IF 30')},'Revision: A','VA 130 VR 5 TL -30 TH 85',
       case('1206 (3216 metric), reverse mount',[3.2,1.6,1.2],2,why='Pads on p. 8 for a part that lies face down over a cutout; the drawing does not say from which side it is seen, so the pads are not numbered here.'),3,5,pins='1=K_GREEN 2=A_GREEN 3=A_RED 4=K_RED')

def garbled(mpn):
    """The text layer of these sheets holds other characters than the page shows: the facts were read by eye from the rendered page."""
    f = next(f for f in F.values() if mpn in f['parts'])
    q,seen = f['parts'][mpn],{}
    for line in q['rows'].splitlines():
        key,page,value,factor,cond = line.split('|')[:5]
        if key.startswith('wavelength'):
            cond = cond.replace('10 mA','no current stated')
        seen[key] = ({n:round(float(x)*float(factor),6) for n,x in zip(('min','typ','max'),value.split('/')) if x},cond,f'p. {page} '+('ratings' if int(page)==2 else 'electrical and optical characteristics'))
    q.update(rows='',seen=seen,printed='')


C190 = lambda page:case('0603 (1608 metric)',[1.6,.8,.9],page,'0.8 0.8 0.7','',size='pads of a drawing that is a picture, 2.3 over all; body on the first page of drawings, nominal, maximum height')
IN20 = dict(vr_max_V=NOVR)
liteon('C94869','LTST-C190KRKT','red, AlInGaP','red','Revision: F','VF 1.60//2.40 IR //10 WL /631/ WP /639/ IV 18.0//180.0 VA 130 PD 62.5 IFP 60 IF 25 VR 5 TL -30 TH 85',C190(8),3,5,notes=ENDS)
liteon('C125095','LTST-C190KSKT','yellow, AlInGaP','yellow','Revision: I','VF 1.80//2.40 IR //10 WL 584.5//597.0 WP /588/ IV 28.0//180.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -30 TH 85',C190(8),3,5,notes=ENDS)
liteon('C364559','LTST-C190TGKT','green, InGaN','green','Revision: J','VF 2.80/3.20/3.60 IR //10 WL /525/ WP /530/ IV 71.0//450.0 VA 130 PD 76 IFP 100 IF 20 TL -20 TH 80',C190(8),3,5,
       dict(vr_max_V='The sheet rates no reverse voltage; 5 V is the condition of the leakage test.'),derating=('0.25',50,7,25),notes=ENDS)
liteon('C125096','LTST-C190TBKT','blue, InGaN','blue','Revision: L','VF 2.80//3.80 IR //10 WL 465.0//475.0 WP /468/ IV 28.0//180.0 VA 130 PD 76 IFP 100 IF 20 TL -20 TH 80',C190(8),3,5,IN20,notes=ENDS)
for file,mpn,what,colour,spec,pad,late in (
 ('C125093','LTST-C190GKT','green, GaP','green','VF /2.1/2.6 IR //100 CJ /35/ WL /569/ WP /565/ IV 1.6/6.0/ PD 100 IFP 120 IF 30',6,'0.6'),
 ('C125097','LTST-C190YKT','yellow, GaAsP on GaP','yellow','VF /2.1/2.6 IR //100 CJ /30/ WL /588/ WP /585/ IV 1.0/6.0/30.0 PD 60 IFP 80 IF 20',5,'0.4')):
    liteon(file,mpn,what,colour,'undated',spec+' VA 130 VR 5 TL -55 TH 85',C190(pad),2,3,derating=(late,50,pad-1),image=True,notes=ENDS,undated=True,light=10)
    garbled(mpn)
liteon('C125098','LTST-C191KGKT','green, AlInGaP','green','Revision: H','VF 1.9//2.4 IR //10 WL 567.5//576.5 WP /574.0/ IV 18.0//71.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',C191(7),3,4,notes=ENDS)
liteon('C125101','LTST-C191TGKT','green, InGaN','green','Revision: H','VF 2.8//3.6 IR //10 WL 520//535 WP /530/ IV 71//450 VA 130 PD 76 IFP 100 IF 20 TL -20 TH 80',C191(7),3,4,
       dict(vr_max_V=NOVR.replace('5 V','10 V')),notes=ENDS,vr=10)
liteon('C125102','LTST-C193KGKT-5A','green, AlInGaP, for low currents','green','Revision: A','VF 1.70//2.30 IR //10 CJ /40/ WL 567.5//576.5 WP /574/ IV 4.5//28.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',
       case('0603 (1608 metric)',[1.6,.8,.45],8,'0.8 0.8 0.7','',size='pads of a drawing that is a picture, 2.3 over all; body p. 2, nominal, maximum height'),3,5,
       derating=('0.4',25,7),notes=ENDS,at=5)
C170 = case('0805 (2012 metric)',[2.,1.25,1.2],8,'1.20 1.20 0.90','',size='pads of a drawing that is a picture, 3.30 over all; body p. 2, nominal, maximum height')
liteon('C94868','LTST-C170KRKT','red, AlInGaP','red','Revision: D','VF /2.0/2.4 IR //10 CJ /40/ WL /631/ WP /639/ IV 18.0/54.0/ VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',C170,3,5,derating=LATE,notes=ENDS)
liteon('C284931','LTST-C170KFKT','orange, AlInGaP','orange','Revision: G','VF /2.0/2.4 IR //100 CJ /40/ WL /605/ WP /611/ IV 45.0/90.0/ VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',C170,3,5,derating=LATE,notes=ENDS)
C230 = case('1206 (3216 metric), reverse mount',[3.2,1.6,1.2],5,'1.5 1.6 2.1','',size='pads 5.1 over all; body p. 1, nominal, maximum height')
for file,mpn,what,colour,spec,late in (
 ('C125105','LTST-C230CKT','red, AlGaAs','red','VF /1.8/2.4 CJ /30/ WL /638/ WP /660/ IV 10.0/25.0/ PD 100 IFP 200 IF 40',('0.8',50)),
 ('C125106','LTST-C230KGKT','green, AlInGaP','green','VF /2.0/2.4 CJ /40/ WL /571/ WP /574/ IV 20.0/35.0/ PD 75 IFP 80 IF 30',('0.4',25)),
 ('C125107','LTST-C230KRKT','red, AlInGaP','red','VF /2.0/2.4 CJ /40/ WL /631/ WP /639/ IV 25.0/54.0/ PD 75 IFP 80 IF 30',('0.4',25)),
 ('C125108','LTST-C230KSKT','yellow, AlInGaP','yellow','VF /2.0/2.4 CJ /40/ WL /587/ WP /588/ IV 30.0/60.0/ PD 75 IFP 80 IF 30',('0.4',25))):
    liteon(file,mpn,what+', reverse mount',colour,'undated',spec+' IR //100 VA 130 VR 5 TL -55 TH 85',C230,2,3,derating=(*late,4),image=True,
           notes=ENDS+['The part shines through the board: the sheet draws a cutout, 2.30 mm across the part, between the pads.'],undated=True)
    garbled(mpn)
def quad(order,body,page,text):
    """Four pads of 0.65 x 0.85 mm, 1.50 x 2.30 over all with gaps of 0.20 and 0.60; order: the pin at the upper left, upper right, lower left and lower right of the top view."""
    return case('0606 (1616 metric), 4 pads',body,page,[[n,x*.425,y*.725,.65,.85] for n,(x,y) in sorted(zip(order,((-1,-1),(1,-1),(-1,1),(1,1))))],'',size=f'1.50 x 2.30 over all with gaps of 0.20 and 0.60, of a drawing that is a picture; body {text}, nominal, maximum height')
liteon('C125104','LTST-C195KGJRKT','green and red, two separate chips, AlInGaP',{'green':(['1','3'],'VF /2.0/2.4 IR //100 CJ /40/ WL /571/ WP /574/ IV 20.0/35.0/ PD 75 IFP 80 IF 30'),
       'red':(['2','4'],'VF /2.0/2.4 IR //100 CJ /40/ WL /631/ WP /639/ IV 15.0/25.0/ PD 75 IFP 80 IF 30')},'undated','VA 130 VR 5 TL -55 TH 85',quad((2,1,4,3),[1.6,1.5,.65],5,'p. 1'),2,3,
       derating=('0.4 0.4',25,4),pins='1=A_GREEN 2=A_RED 3=K_GREEN 4=K_RED',undated=True)
liteon('C458749','LTST-C19HE1WT','red, green and blue with a common anode, white diffused',{'red':(['4','1'],'VF 1.80//2.40 IR //10 WL /624/ WP /632/ IV 45.0//180.0 PD 75 IFP 80 IF 30'),
       'green':(['4','2'],'VF 2.80//3.90 IR //10 WL /525/ WP /520/ IV 112.0//450.0 PD 80 IFP 100 IF 20'),'blue':(['4','3'],'VF 2.80//3.90 IR //10 WL /470/ WP /468/ IV 28.0//180.0 PD 80 IFP 100 IF 20')},
       'Revision: C','VA 130 VR 5 TL -20 TH 80',quad((1,2,4,3),[1.6,1.6,.45],8,'p. 2'),3,5,
       derating=('0.4 0.25 0.25',25,7),
       pins='1=K_RED 2=K_GREEN 3=K_BLUE 4=A',rev='not for continuous operation')
part = F['lcsc/C458749']['parts']['LTST-C19HE1WT']
part['curves']['red_if_max_vs_temperature'].update(points=[[25.,30.],[80.,5.6]],method='digitized',loc='p. 7 Fig. 3, corners of the line Red, read from the rendered page',
    cond='continuous current against the ambient temperature, from the figure, which falls faster than the 0.4 mA/C of the table of ratings',uncertainty='two corners of a straight line in a picture, read to about 0.5 mA')
del part['curves']['red_if_max_vs_temperature']['printed']
part['ambiguities'] = [('figure','red_if_max_vs_temperature','The table of ratings (p. 3) lowers the current of the red chip by 0.4 mA/C from 25 C, to 8 mA at 80 C; Fig. 3 (p. 7) draws 5.6 mA there.','the lower line, that of the figure')]


def kento(file,mpn,size,what,colour,spec,pkg,**cond):
    sheet('lcsc/'+file,'Hubei KENTO Elec',f'Hubei KENTO KT-{size}, chip LED','A.0',{mpn:(what,colour,spec+('' if cond.get('unrated') else ' VR 5')+' IFP 60 TL -40 TH 85 VA 120',pkg,[],dict(gaps=plain(NOFIG,**cond.pop('unrated',{})),pins='1=A 2=K',printed=cond.pop('printed'),
          notes=['The sheet names the part by its size and colour only; the part number is that of the distributor. The sheet numbers the anode 1.']))},E=3,R=3,S=3,absolute=False,cond=dict(cond,pulse=TENTH))


K6 = case('0603 (1608 metric)',[1.6,.8,.7],2,why='The pads are drawn 0.70 long with a gap of 0.70 mm; their width is not dimensioned.')
K8 = case('0805 (2012 metric)',[2.,1.25,.95],2,'1.00 1.40 0.90','',' 1 is the anode.')
kento('C2286','KT-0603R','0603','red','red','VF 1.8//2.4 IR //5 WL 615//630 WP 625//645 IV 145//300 PD 40 IF 25',K6,printed='0603-0.6')
kento('C2290','KT-0603W','0603','cool white','white','VF 2.6//3.1 IR //5 IV 145//360 CCT@4 40000// PD 100 IF 30',K6,at=5,printed='0603-0.6DT')
kento('C2295','KT-0805R','0805','red','red','VF 1.8//2.4 IR //5 WL 615//630 WP 625//645 IV 85//210 PD 40 IF 25',K8,at=10,light=20,printed='0805')
kento('C12624','KT-0603G','0603','green','green','VF 2.5//3.0 IR //5 WL 519//534 WP /520/ IV 175//360 PD 70 IF 20',K6,at=5,printed='KT-CITAPG',unrated=dict(vr_max_V='The sheet rates no reverse voltage and says the part is not designed for reverse operation; 5 V is that of the leakage test.'))
kento('C34499','KT-0805W','0805','cool white','white','VF 2.6//3.1 IR //5 IV 145//360 CCT 13172// PD 100 IF 30',K8,at=5,printed='0805BC')
kento('C2293','KT-0805B','0805','blue','blue','VF 2.6//3.1 IR //5 WL 460//475 WP 463//469 IV 34//100 PD 100 IF 30',K8,at=5,printed='0805')
kento('C2288','KT-0603B','0603','blue','blue','VF 2.6//3.1 IR //5 WL 460//475 WP 463//469 IV 70//175 PD 100 IF 30',K6,at=5,printed='0603-0.6')
kento('C2289','KT-0603YG','0603','yellow green','yellow_green','VF 1.8//2.4 IR //5 WL 568//574 WP 570//576 IV 28//85 PD 40 IF 25',K6,at=10,light=20,printed='0603-0.6')
kento('C2287','KT-0603Y','0603','yellow','yellow','VF 1.8//2.4 IR //5 WL 584//594 WP 586//596 IV 70//175 PD 40 IF 25',K6,at=10,light=20,printed='CITAYL')
kento('C2297','KT-0805G','0805','green','green','VF 2.6//3.1 IR //5 WL 513//528 WP 516//525 IV 175//430 PD 100 IF 30',K8,at=5,printed='0805')
kento('C2296','KT-0805Y','0805','yellow','yellow','VF 1.8//2.4 IR //5 WL 584//594 WP 586//596 IV 70//175 PD 40 IF 25',K8,at=10,light=20,printed='0805')


def nationstar(file,mpn,what,colour,spec,height,pads,at,notes=()):
    size = mpn[3:7]
    body = {'0402':('0402 (1005 metric)',1.,.5),'0603':('0603 (1608 metric)',1.6,.8),'0805':('0805 (2012 metric)',2.,1.2)}[size]
    sheet('lcsc/'+file,'NationStar',f'NationStar NCD{size}, chip LED','FGH/BD-0053.01-21B',{mpn:(what,colour,spec+' IR //10 VA 130 IFP 50 VR 5 TL -30 TH 85',case(body[0],[*body[1:],height],2,pads,'',' 1 is the cathode.'),[],
          dict(gaps=plain('The sheet has no figure of it.'),notes=list(notes)))},E=1,R=1,S=1,absolute=False,cond=dict(at=at,pulse='1/10 duty, pulses of 0.1 ms or less'))


RED2,BLUE2 = 'IF 25 PD 65','IF 20 PD 72'
nationstar('C130719','NCD0402R1','red','red',f'VF 1.5/1.8/2.6 WP /630/ WL 615/620/630 IV 10/24/40 {RED2}',.4,'0.35 0.5 0.4',5)
nationstar('C130724','NCD0402B1','blue','blue',f'VF 2.5/2.8/3.6 WP /465/ WL 460/470/475 IV 12/30/50 {BLUE2}',.4,'0.35 0.5 0.4',5)
nationstar('C89814','NCD0603B4','blue','blue',f'VF 2.5/2.8/3.6 WP /465/ WL 463/470/478 IV 30/50/80 {BLUE2}',.45,'0.8 0.8 0.7',5)
nationstar('C84266','NCD0603B1','blue','blue',f'VF 2.4/3.0/3.6 WP /465/ WL 460/468/480 IV 50/120/250 {BLUE2}',.65,'0.75 0.8 0.8',10)
nationstar('C89811','NCD0603Y2','yellow','yellow',f'VF 1.5/2.0/2.6 WP /595/ WL 583/588/595 IV 50/100/180 {RED2}',.85,'0.6 0.8 0.8',15)
nationstar('C84264','NCD0603C1','green','green',f'VF 1.5/2.0/2.6 WP /576/ WL 563/572/578 IV 20/30/60 {RED2}',.65,'0.75 0.8 0.8',20)
N8 = ['The pads carry no numbers in this sheet: 1 is the cathode, at the green mark.','The height is the sum of the board (0.6) and the lens (0.5), each +-0.1 mm.']
nationstar('C84256','NCD0805R1','red','red',f'VF 1.5/2.0/2.6 WP /630/ WL 615/620/630 IV 50/115/230 {RED2}',1.3,'0.8 1.2 0.9',20,N8)
nationstar('C84259','NCD0805B2','blue','blue',f'VF 2.5/2.7/3.6 WP /465/ WL 463/472/478 IV 20/36/80 {BLUE2}',1.3,'0.8 1.2 0.9',2,N8)
nationstar('C84262','NCD0805O1','orange','orange',f'VF 1.5/2.0/2.6 WP /610/ WL 589/604/613 IV 30/50/130 {RED2}',1.3,'0.8 1.2 0.9',20,N8)
nationstar('C84263','NCD0603R1','red','red',f'VF 1.5/2.0/2.6 WP /630/ WL 615/622/630 IV 60/120/250 {RED2}',.65,'0.75 0.8 0.8',20)
nationstar('C130723','NCD0402G1','green','green',f'VF 2.5/2.8/3.6 WP /520/ WL 513/522/532 IV 100/150/300 {BLUE2}',.4,'0.35 0.5 0.4',5)
nationstar('C84260','NCD0805G1','green','green',f'VF 2.5/2.8/3.6 WP /520/ WL 515/532/539 IV 150/270/400 {BLUE2}',1.3,'0.8 1.2 0.9',5,N8)
nationstar('C84261','NCD0805Y1','yellow','yellow',f'VF 1.5/2.0/2.6 WP /595/ WL 582/588/596 IV 60/125/200 {RED2}',1.3,'0.8 1.2 0.9',20,N8)


# the part number in the head of the sheets of UGC-04 and UBC-04 is a picture
def xl(file,mpn,what,colour,spec,height,**cond):
    page,vr = cond.pop('page',7),cond.pop('vrm',5)
    pkg = {'1005':('0402 (1005 metric)',[1.,.5,height],page,'0.3 0.55 0.5'),'1608':('0603 (1608 metric)',[1.6,.8,height],page,'0.7 0.8 0.7'),'2012':('0805 (2012 metric)',[2.,1.25,height],page,'0.6 1.2 1.0')}[mpn[3:7]]
    sheet('lcsc/'+file,'XINGLIGHT',f'XINGLIGHT {mpn[:7]}, chip LED','undated',{mpn:(what,colour,spec+f' VR {vr} TH 85 VA 120 IF 20',case(*pkg,'',' 1 is the cathode.'),[],dict(gaps=plain(NOFIG),**({'printed':'Technical Data Sheet'} if mpn[-6:] in ('UGC-04','UBC-04') else {})))},E=3,R=3,S=3,absolute=False,undated=True,cond=dict(cond,pulse='1/10 duty, pulses of 0.1 ms or less'))


xl('C965790','XL-1005SURC','red','red','VF 1.8//2.1 IR //1 WL 620//630 WP /625/ IV 80//240 PD 50 IFP 60 TL -40',.65)
xl('C965793','XL-1005UGC','green','green','VF 2.7//3.3 IR //10 WL 515//535 WP /525/ IV 350//900 PD 70 IFP 80 TL -30',.65)
xl('C965799','XL-1608SURC-06','red','red','VF 1.9//2.2 IR //1 WL 615//630 WP /625/ IV 80//210 PD 50 IFP 80 TL -40',.85)
xl('C965804','XL-1608UGC-04','green','green','VF 2.6//3.4 IR //1 WL 515//535 WP /525/ IV 350//1000 PD 70 IFP 80 TL -40',.65)
xl('C965807','XL-1608UBC-04','blue','blue','VF 2.7//3.4 IR //1 WL 460//475 WP /465/ IV 120//270 PD 70 IFP 80 TL -40',.65)
xl('C965808','XL-1608UWC-04','cool white','white','VF 2.6/2.8/3.4 IR //1 CCT 10000//33000 IV 400/630/1000 PD 75 IFP 80 TL -40',.65,vr=9,page=8)
xl('C22355736','XL-1005UBC','blue','blue','VF 2.6//3.4 IR //1 WL 460//475 WP /465/ IV 80//240 PD 70 IFP 80 TL -40',.65)
xl('C20613596','XL-1005UWC','cool white','white','VF 2.6//3.3 IR //1 CCT 15000 IV 350//1000 PD 75 IFP 60 TL -40',.65,vr=9,vrm=9,page=8)
xl('C965800','XL-1608UOC-06','orange','orange','VF 1.8//2.4 IR //1 WL 600//610 WP /605/ IV 80//210 PD 50 IFP 80 TL -40',.85)
xl('C965792','XL-1005UYC','yellow','yellow','VF 1.8//2.4 IR //1 WL 585//595 WP /590/ IV 80//210 PD 50 IFP 80 TL -40',.65)
xl('C965794','XL-1005SYGC','yellow green','yellow_green','VF 1.8//2.4 IR //1 WL 568//574 WP /572/ IV 50//120 PD 50 IFP 80 TL -40',.65)
xl('C965802','XL-1608UYC-06','yellow','yellow','VF 1.8//2.4 IR //1 WL 585//595 WP /590/ IV 80//210 PD 50 IFP 80 TL -40',.85)
xl('C965805','XL-1608SYGC-06','yellow green','yellow_green','VF 1.8//2.4 IR //1 WL 565//575 WP /570/ IV 50//120 PD 50 IFP 80 TL -40',.85)
xl('C965813','XL-2012UOC','orange','orange','VF 1.8//2.4 IR //1 WL 600//610 WP /605/ IV 80//210 PD 50 IFP 80 TL -40',1.05)
xl('C965816','XL-2012SYGC','yellow green','yellow_green','VF 1.8//2.4 IR //1 WL 565//575 WP /570/ IV 50//120 PD 50 IFP 80 TL -40',1.05)
xl('C965812','XL-2012SURC','red','red','VF 1.8//2.2 IR //1 WL 615//630 WP /625/ IV 80//240 PD 50 IFP 80 TL -40',1.05)
xl('C965814','XL-2012UYC','yellow','yellow','VF 1.8//2.4 IR //1 WL 585//595 WP /590/ IV 80//210 PD 50 IFP 80 TL -40',1.05)
xl('C965815','XL-2012UGC','green','green','VF 2.6//3.4 IR //1 WL 515//530 WP /525/ IV 300//800 PD 70 IFP 80 TL -40',1.05)


# --- Rohm: one sheet for the series. In its first figure the red line is that of the red and orange parts, the black one that of the others
RG = plain('',viewing_angle_deg='The sheet draws the pattern and states no angle.')
del RG['vf_vs_if'],RG['if_max_vs_temperature']
def rohm(series,parts,**cond):
    out = {}
    for mpn,(what,colour,spec,curves,*more) in parts.items():
        out[mpn] = (what,colour,spec+' IR //10 VR 5 TH +85',case('0603 (1608 metric)',[1.6,.8,.4],1,'0.8 0.8 0.85','',size='body 1.6 x 0.8, height 0.36 +0.04'),
                    [vf(*curves[0],'Fig. 1',cond='25 C',strokes=.9,chain=False,crossing=True),derate(*curves[1],'Fig. 4',end=85,strokes=.9,chain=False,crossing=True)],dict(gaps=RG,notes=ENDS,cond=more[0] if more else {}))
    sheet('lcsc/C510294','Rohm',f'Rohm {series}, 0603 chip LED','Rev.015',out,E=1,R=1,S=1,absolute=False,cond=dict(cond,pulse=cond.get('pulse','1/10 duty, 1 kHz')),key=series)


HOT,COLD,TWO4 = (2,0,(2.,6.38)),(2,0,(2.,3.53)),(2,3,None)
T8 = 'PD 54 IF 20 IFP 100 TL -40'
rohm('SML-E12',{
 'SML-E12V8W':('red, AlGaInP','red',f'VF /2.2/ WL 625/630/635 IV 16/40/ {T8}',[HOT,TWO4]),
 'SML-E12U8W':('red, AlGaInP','red',f'VF /2.2/ WL 615/620/625 IV 25/63/ {T8}',[HOT,TWO4]),
 'SML-E12D8W':('orange, AlGaInP','orange',f'VF /2.2/ WL 602/605/608 IV 40/100/ {T8}',[HOT,TWO4]),
 'SML-E12Y8W':('yellow, AlGaInP','yellow',f'VF /2.2/ WL 587/590/593 IV 25/63/ {T8}',[COLD,TWO4]),
 'SML-E12M8W':('yellowish green, AlGaInP','yellow_green',f'VF /2.2/ WL 569/572/575 IV 10/25/ {T8}',[COLD,TWO4]),
 'SML-E12P8W':('green, AlGaInP','green',f'VF /2.2/ WL 557/560/563 IV 2.5/6.3/ {T8}',[COLD,TWO4]),
 'SML-E12UW':('red, AlGaInP','red','VF /2.0/ WL 619/624/629 IV 36/85/ PD 62 IF 25 IFP 60 TL -30',[(3,0,None),(3,3,None)],dict(pulse='1/5 duty, 200 Hz')),
 'SML-E12DW':('orange, AlGaInP','orange','VF /2.0/ WL 603.5/606.5/609.5 IV 56/150/ PD 62 IF 25 IFP 60 TL -30',[(3,0,None),(3,3,None)],dict(pulse='1/5 duty, 200 Hz'))})
rohm('SMLEN3',{
 'SMLEN3EC8T':('green, InGaN','green','VF /3.0/ WL 520/527/535 IV 56/140/ PD 68 IF 20 IFP 100 TL -40',[(4,0,(3.0,5.)),(4,3,(55,12.5))]),
 'SMLEN3BC8T':('blue, InGaN','blue','VF /2.9/ WL 464/470/476 IV 14/40/ PD 66 IF 20 IFP 100 TL -40',[(4,0,(3.0,8.79)),(4,3,(78,9.7))])},at=5)

sheet('lcsc/C55528','Vishay','Vishay TSAL6200, 5 mm infrared emitter','Rev. 2.4, 13-Mar-14',{'TSAL6200':('infrared emitter, 940 nm, GaAlAs','infrared','VF /1.35/1.6 IR //10 CJ /40/ TC /-1.8/ WP /940/ IE 40/72/200 '
      'PD@1 160 IF@1 100 IFP@1 200 VR@1 5 TJ@1 100 JA@1 230 TL@1 -40 TH@1 +85',case('Radial, 5 mm round, 2.54 mm pitch',[5.95,5.95,9.],4,why='Leaded part: the sheet draws leads at 2.54 mm pitch, no pads.',size='width over the rim and height without leads, maximum'),
      [vf(3,2,None,'Fig. 4',cond='25 C'),derate(2,1,None,'Fig. 2',cond='continuous current against the ambient temperature, junction to ambient 230 K/W',high=99.9)],
      dict(notes=['The leads carry no numbers in the sheet: 1 is the cathode.','A pulse of 100 us at 1 A drops 2.2 V typically, 3 V at most; the surge rating is 1.5 A for 100 us.'],
           calc=dict(viewing_angle_deg=(dict(typ=34.),'full angle, twice the printed +-17 degrees','p. 2 angle of half intensity'))))},
      E=2,R=1,S=2,cond=dict(at=100,tc='1 mA',cj='VR = 0 V, 1 MHz, dark',pulse='half duty, 100 us pulses',board='leads of 7 mm soldered on a board'))
sheet('lcsc/C2899997','ams OSRAM','OSRAM CHIPLED 0805 LS R976','Version 1.3',{'LS R976-NR-1':('super red, InGaAlP','red','VF /2.00/2.50 IR /0.01/10 TC /-2/ WL 625/633/650 WP /645/ IV@2 28//180 VA 160 IF@3 25 IFP@3 100 VR@3 12 TJ@3 95 JA@4 800 JS@4 450 TL@3 -30 TH@3 85',
      case('0805 (2012 metric)',[2.,1.3,.9],10,'1.2 1.2 0.9',size='body p. 9, nominal, maximum height'),[],dict(gaps=dict(cj_pF='The sheet prints no capacitance.',pd_W='The sheet prints no power rating.',
      vf_vs_if='The figure is drawn in a way the reader does not recognise: it was not read.',if_max_vs_temperature='The figure is drawn in a way the reader does not recognise: it was not read.')))},
      E=4,R=3,S=4,pins='1=K 2=A',cond=dict(vr=12,tc='IF = 20 mA',pulse='10 us pulses, duty 0.005',board='largest, real',jsboard=', largest, real'))


# --- Everlight: the sheets of the infrared emitters print alike; none of their figures is a drawing the reader follows
def everlight(mpn,revision,what,colour,spec,pkg,figures,pages=(3,3),file=None,notes=(),pins='1=A 2=K',gaps=(),**cond):
    family = 'Everlight '+mpn.split('/')[0]
    sheet(file or 'everlight/'+mpn.replace('/','-'),'Everlight',family,revision,{mpn:(what,colour,spec,pkg,figures,dict(gaps=plain(NOFIG,**dict(gaps)),pins=pins,notes=list(notes)))},R=pages[0],E=pages[1],S=pages[1],absolute=False,cond=cond)


AXES = dict.fromkeys(('vf_vs_if','if_max_vs_temperature'),'The figure reader does not follow the axes of this figure: it was not read.')
HARD = 'The axis of the figure is printed in powers of ten that the figure reader does not know: it was not read.'
def emitter(mpn,revision,spec,pkg,**k):
    everlight(mpn,revision,'infrared emitter, 940 nm, GaAlAs','infrared','IR //10 VF /1.2/1.5 WP /940/ VR 5 TH 85 '+spec,pkg,[],
              gaps=dict(dict(vf_vs_if=HARD,if_max_vs_temperature='The figure draws its line as an outline in pieces: it was not read.'),**k.pop('gaps',{})),pulse='pulse of 100 us at most, duty 1 % at most',**k)


LONG = 'Leaded part: the sheet draws leads at 2.54 mm pitch, no pads.'
HIGH = 'width over the rim and height without leads, maximum'
emitter('IR333-A','DIR-0000930 _V5','IE 7.8/20/48 VA 20 IF 100 IFPA 1.0 PD 150 TL -40',case('Radial, 5 mm round, 2.54 mm pitch',[6.2,6.2,8.9],2,why=LONG,size=HIGH),
        notes=['Pulses of 100 us with a duty of 1 %: 1.4 V and 85 mW/sr typically at 100 mA, 2.6 V and 750 mW/sr at 1 A.','The anode is the longer lead.'])
emitter('IR204-A','DIR-0000132 . Rev.6','IE 4.0/5.6/ VA 35 IF 100 IFPA 1.0 PD 150 TL -40',case('Radial, 3 mm round, 2.54 mm pitch',[4.2,4.2,5.5],2,why=LONG,size=HIGH),
        notes=['Pulses of 100 us with a duty of 1 %: 1.4 V and 38 mW/sr typically at 100 mA, 2.6 V and 350 mW/sr at 1 A.','The anode is the longer lead.'])
NOPULSE = dict(ifp_max_mA='The sheet rates no pulse; its figures end at 1 A in pulses of 100 us with a duty of 1 %.')
emitter('IR19-21C/TR8','DIR-0000962 Rev:4','IE 0.2/0.7/ VA 150 IF 65 PD 130 TL -25',case('0603 (1608 metric)',[1.6,.8,1.],2,'0.8 0.8 0.4','','; 2.0 over all, of a drawing that is a picture'),gaps=NOPULSE)
emitter('IR15-21C/TR8','DIR-0000958 Rev 3','IE 0.2/0.8/ VA 160 IF 65 PD 130 TL -25',case('1206 (3216 metric)',[3.2,1.5,1.3],2,'1 1.5 1.6','','; 2.6 between the centres, of a drawing that is a picture'),gaps=NOPULSE)
emitter('IR11-21C/TR8','DIR-0000945. Rev: 4','IE 0.5/1.6/ VA 100 IF 65 PD 130 TL -25',case('1206 (3015 metric)',[3.,1.5,1.6],2,'0.9 1.3 1.6','','; 2.5 between the centres, of a drawing that is a picture'),gaps=NOPULSE)
emitter('IR26-21C/L110/TR8','DIR-0000975 Rev:3','IE 1.0/3.0/ VA 20 IF 65 PD 130 TL -25',case('1206 (3216 metric)',[3.2,1.6,2.],2,'0.75 1.6 2.5','','; the lens looks through a hole of 2.5 mm between them, of a drawing that is a picture'),
        gaps=NOPULSE,pins='1=K 2=A')
everlight('19-217/BHC-ZL1M2RY/3T','DSE-0009312 Rev.2','blue, InGaN','blue','VF 2.50//3.10 IR //50 WL 465//475 WP /468/ IV 11.5//28.5 VA 120 VR@2 5 IF@2 10 IFP@2 100 PD@2 40 TL@2 -40 TH@2 85',
          case('0603 (1608 metric)',[1.6,.8,.45],6,'0.8 0.8 0.7','','; 1.5 between the centres, of a drawing that is a picture'),[],pages=(2,3),at=5,pulse='1/10 duty, 1 kHz')
E217 = case('0603 (1608 metric)',[1.6,.8,.5],6,'0.5 0.9 0.8','','; 1.3 between the centres')
everlight('19-217/GHC-YR1S2/6T','DSE-0025583 Rev.3','green, InGaN','green','VF 2.7/3.3/3.7 IR //50 WL 520//535 WP /518/ IV 112.0//285.0 VA 120 VR@2 5 IF@2 25 IFP@2 50 PD@2 95 TL@2 -40 TH@2 85',E217,[],file='everlight/DSE-0025583',gaps=AXES,
          pages=(2,3),pulse='1/10 duty, 1 kHz',notes=['The sheet says that the part is not designed for reverse operation.'])
everlight('19-217/R6C-AL1M2VY/6T','DSE-0014128 Rev.3','red, AlGaInP','red','VF 1.70//2.20 IR //10 WL 617.5//633.5 WP /632/ IV 11.5//28.5 VA 120 IF@2 25 IFP@2 50 PD@2 60 TL@2 -40 TH@2 85',E217,[],file='everlight/DSE-0014128',at=5,
          gaps=dict(AXES,vr_max_V='The sheet rates no reverse voltage and says the part is not designed for reverse operation; 5 V is that of the leakage test.'),pages=(2,3),pulse='1/10 duty, 1 kHz')
NOREV = dict(AXES,vr_max_V='The sheet rates no reverse voltage and says the part is not designed for reverse operation; 5 V is that of the leakage test.')
E213 = case('0603 (1608 metric)',[1.6,.8,.7],6,[[1,.625,0,.55,.9],[2,-.625,0,.75,.9]],'','; the pad of the cathode is the longer one, 1.25 between the centres, of a drawing that is a picture')
for mpn,file,rev,what,colour,spec,pkg,at,rated in (
 ('19-217/BHC-AN1P2/6T','DSE-0025728','Rev.1','blue, InGaN','blue','VF 2.7/3.3/3.7 IR //50 WL 464.5//476.5 WP /468/ IV 28.5//72.0 IF@2 20 IFP@2 40 PD@2 75',E217,20,False),
 ('19-217/R6C-P1Q2/6T','DSE-0025716','Rev.2','red, AlGaInP','red','VF 1.7/2.0/2.4 IR //10 WL /624/ WP /632/ IV 45.0//112.0 VR@2 5 IF@2 25 IFP@2 60 PD@2 60',E217,20,True),
 ('19-213/Y2C-ANQB/5T','DSE-0026009','Rev.1','yellow, AlGaInP','yellow','VF 1.75//2.35 IR //10 WL 585.5//594.5 WP /591/ IV 28.5//112.0 IF@2 25 IFP@2 50 PD@2 60',E213,20,False),
 ('19-213/Y2SC-FR2T1/5T','DSE-0025721','Rev.1','yellow, AlGaInP','yellow','VF 1.70/2.00/2.40 IR //10 WL 586.0//594.0 WP /591/ IV 140.0//360.0 IF@2 50 IFP@2 100 PD@2 120',E213,20,False),
 ('19-213/GVC-CK0LLY/5T','DSE-0026100','Rev.1','green, AlGaInP','green','VF 1.7//2.3 IR //10 WL 559.5//567.5 WP /568/ IV 7.2//18.0 IF@2 25 IFP@2 50 PD@2 60',E213,5,False)):
    everlight(mpn,f'{file} {rev}',what,colour,spec+' VA 120 TL@2 -40 TH@2 85',pkg,[],file='everlight/'+file,gaps=AXES if rated else NOREV,pages=(2,3),at=at,pulse='1/10 duty, 1 kHz',
              notes=['The sheet says that the part is not designed for reverse operation.'] if rated else [])
everlight('333-2SURD/S530-A3','DLE-0005189_Rev.4','red, AlGaInP, diffused','red','VF /2.0/2.4 IR //10 WL /624/ WP /632/ IV 100/200/ VA 30 VR 5 IF 25 IFP 60 PD 60 TL -40 TH 85',case('Radial, 5 mm round, 2.54 mm pitch',[6.2,6.2,8.9],4,why=LONG,size=HIGH),[],
          gaps=AXES,pages=(2,2),pulse='1/10 duty, 1 kHz',notes=['The anode is the longer lead.'])
BLUE_GREEN = 'IR //50 VF 2.7//3.8 IFP 100 PD 95'
everlight('19-337/R6GHBHC-A01/2T','DSE-0002657 Rev.4','red, green and blue, three separate chips',{'red':(['5','2'],'VF 1.7//2.4 IR //10 WL 614/624/628 WP /632/ IV 72.0/100/225 IFP 60 PD 60'),
          'green':(['6','3'],BLUE_GREEN+' WL 518/525/528 WP /518/ IV 140/180/285'),'blue':(['4','1'],BLUE_GREEN+' WL 465/470/475 WP /468/ IV 36.0/50.0/90.0')},'VA 120 VR 5 IF 25 TL -40 TH 85',
          case('0606 (1616 metric)',[1.6,1.6,.45],9,[[n+3*k+1,(-1+2*k)*x,y,l,w] for k in (0,1) for n,(x,y,l,w) in enumerate(((.675,-.725,.55,.4),(.75,0,.7,.5),(.675,.725,.55,.4)))],'0.55 0.4 0.7 0.5 0.8 0.725',
               ' Overall 1.9 mm at the corners and 2.2 mm in the middle.'),[],pages=(3,4),gaps=AXES,pins='1=K_BLUE 2=K_RED 3=K_GREEN 4=A_BLUE 5=A_RED 6=A_GREEN',pulse='1/10 duty, 1 kHz',
          notes=['The polarity drawing calls the chip of pins 2 and 5 orange; the tables call it R6, brilliant red.'])
liteon('C157741','LTST-C193KRKT-5A','red, AlInGaP, for low currents','red','Revision: B','VF 1.70//2.30 IR //10 WL /631/ WP /639/ IV 7.1//45.0 VA 130 PD 50 IFP 40 IF 20 VR 5 TL -30 TH 85',
       case('0603 (1608 metric)',[1.6,.8,.45],8,'0.8 0.8 0.7','',size='pads of a drawing that is a picture, 2.3 over all; body p. 2, nominal, maximum height'),3,5,notes=ENDS,at=5)
liteon('C125114','LTST-S270KRKT','red, AlInGaP, light to the side','red','Revision: G','VF /2.0/2.4 IR //10 WL /631/ WP /639/ IV 18.0/54.0/ VA 130 PD 75 IFP 80 IF 30 VR 5 TL -30 TH 85',
       case('0602 side view, 1.65 x 1.15 mm',[1.65,1.15,.7],8,'1.10 1.10 0.90','',size='body p. 2, nominal, maximum height'),3,5,notes=ENDS)
everlight('19-21/GHC-YR1S2/4T','DSE-0025772 Rev.2','green, InGaN','green','VF 2.70/3.30/3.70 IR //50 WL 520.0//535.0 WP /518/ IV 112.0//285.0 VA 100 VR@2 5 IF@2 25 IFP@2 100 PD@2 95 TL@2 -40 TH@2 85',
          case('0603 (1608 metric)',[1.6,.8,.9],6,'0.5 1.0 1.0','','; 1.5 between the centres'),[],file='everlight/DSE-0025772',gaps=AXES,pages=(2,3),pulse='1/10 duty, 1 kHz',notes=['The sheet says that the part is not designed for reverse operation.'])


def orient(file,mpn,what,colour,revision,spec,pkg,R,E,gaps=(),**cond):
    sheet('lcsc/'+file,'Orient',f'Orient {mpn}, chip LED',revision,{mpn:(what,colour,spec+' PD 120 IF 30 IFP 100',pkg,[],dict(gaps=plain(NOFIG,**dict(gaps)),pins='1=K 2=A',notes=list(ENDS)))},E=E,R=R,S=E,absolute=False,cond=dict(cond,pulse=TENTH))


UNRATED = dict(vr_max_V='The sheet rates no reverse voltage.',ir_uA='The sheet prints no reverse current.')
O6 = lambda page:case('0603 (1608 metric)',[1.6,.8,.6],page,'0.8 0.8 0.7','',size='nominal body, maximum height, of a drawing that is a picture')
O8 = case('0805 (2012 metric)',[2.,1.25,.85],3,'1.2 1.25 0.9','',size='nominal body, maximum height, of a drawing that is a picture')
orient('C205441','ORH-B35A','blue','blue','Ver.1.0','VF /3.2/3.6 IV 28/50/ WP /470/ WL 460//470 VA 120 TL -25 TH 80',O8,4,4,UNRATED)
orient('C193191','ORH-B36G','blue, for low currents','blue','Ver.1.0','VF /2.6/3.0 IV 5.5/12.3/ IR //1 WP /460/ WL 455//475 VA 120 VR 5 TL -25 TH 80',O6(2),2,3,at=2)
orient('C205443','ORH-G36G','green, for low currents','green','Ver.1.0','VF /2.8/3.2 IV 70/150/ WP /525/ WL 520//535 VA 120 TL -25 TH 80',O6(3),4,4,UNRATED,at=5)
orient('C205442','ORH-G35A','green','green','Ver, A4','VF 2.8/3.0/3.3 IV 800/1000/1100 IR //1 WP /525/ WL 522/525/531 VA 132 VR 5 TL -40 TH 85',O8,4,4)
STROKES = dict(vf_vs_if='The figure letters its axes in drawn strokes, which the figure reader does not know: it was not read.')
STROKES['if_max_vs_temperature'] = STROKES['vf_vs_if']
C150 = case('1206 (3216 metric)',[3.2,1.6,1.2],8,'1.5 1.5 2.0','',size='pads of a drawing, 5.0 over all; body p. 2, nominal, maximum height')
C170 = lambda pads,body:case('0805 (2012 metric)',[2.,1.25,1.2],pads,'1.20 1.20 0.90','',size=f'pads of a drawing, 3.30 over all; body p. {body}, nominal, maximum height')
liteon('C125084','LTST-C150GKT','green, GaP','green','Revision: A','VF /2.1/2.6 IR //10 CJ /35/ WL /569/ WP /565/ IV 1.8/6.0/ VA 130 PD 100 IFP 120 IF 30 VR 5 TL -55 TH 85',C150,3,5,
       STROKES,derating=('0.6',50,7),notes=ENDS,light=10)
liteon('C125085','LTST-C150KGKT','green, AlInGaP','green','Revision: E','VF /2.0/ IR //10 CJ /40/ WL /571/ WP /574/ IV 18.0//71.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',C150,3,5,STROKES,derating=LATE,notes=ENDS)
liteon('C125086','LTST-C150KRKT','red, AlInGaP','red','Revision: C','VF /2.0/2.4 IR //10 WL 624//638 WP /639/ IV 18.0/54.0/ VA 130 PD 62.5 IFP 50 IF 25 VR 5 TL -30 TH 85',C150,3,5,notes=ENDS)
liteon('C125087','LTST-C150KSKT','yellow, AlInGaP','yellow','Revision: E','VF 1.80//2.40 IR //10 CJ /40/ WL 587.0//594.5 WP /588/ IV 28.0//112.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',C150,3,5,STROKES,derating=LATE,notes=ENDS)
liteon('C125088','LTST-C150TBKT','blue, InGaN','blue','Revision: F','VF 2.80//3.80 IR //10 WL 465.0//475.0 WP /468/ IV 28.0//180.0 VA 130 PD 76 IFP 100 IF 20 VR 5 TL -20 TH 80',C150,3,5,STROKES,derating=('0.25',50,7,25),
       notes=ENDS+['The sheet says that the part cannot be operated in reverse continuously.'])
liteon('C98222','LTST-C170TBKT','blue, InGaN','blue','Revision: I','VF 2.80//3.80 IR //10 WL 465.0//475.0 WP /468/ IV 28.0//180 VA 130 PD 76 IFP 100 IF 20 VR 5 TL -20 TH 80',C170(8,2),3,5,
       STROKES,derating=('0.25',25,7),notes=ENDS+['The sheet says that the part cannot be operated in reverse continuously.'])
liteon('C125090','LTST-C170GKT','green, GaP','green','undated','VF /2.1/2.6 IR //100 CJ /35/ WL /569/ WP /565/ IV 1.6/6.0/ VA 130 PD 100 IFP 120 IF 30 VR 5 TL -55 TH 85',C170(6,1),2,3,
       STROKES,derating=('0.6',50,5),notes=ENDS,light=10,undated=True)
liteon('C98221','LTST-C170KGKT','green, AlInGaP','green','Revision: H','VF 1.90//2.40 IR //10 WL 567.5/571.0/576.5 WP /574.0/ IV 18.0/35.0/71.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',C170(7,2),3,4,notes=ENDS)
liteon('C157740','LTST-C190KFKT','orange, AlInGaP','orange','Revision: J','VF /2.0/2.4 IR //10 WL /605/ WP /611/ IV 45.0/90.0/ VA 130 PD 75 IFP 80 IF 30 VR 5 TL -35 TH 85',
       case('0603 (1608 metric)',[1.6,.8,.9],8,'0.8 0.8 0.7','',size='pads of a drawing, 2.3 over all; body p. 2, nominal, maximum height'),3,5,STROKES,notes=ENDS)

SML = plain('',viewing_angle_deg='The sheet draws the pattern and states no angle.',if_max_vs_temperature='The figure reader does not tell the line from the grid of this figure: it was not read.')
del SML['vf_vs_if']
D_RED,D_ORANGE,D_GREEN = (vf(2,0,None,'Fig. 1',cond='25 C',crossing=True,rules=True,ribbons=True,ink=f'rgb({ink}') for ink in ('100%,0%,0%','100%,59.9','0%,68.9'))
P_RED,P_ORANGE,P_LIME,P_GREEN = (vf(2,0,None,'Fig. 1',cond='25 C',crossing=True,strokes=.9,chain=True,ink=f'rgb({ink}') for ink in ('92.5','96.0','69.9','19.8'))
for file,revision,series,pkg,table in (
  ('C510025','Rev.010','SML-D12',case('0603 (1608 metric)',[1.6,.8,.65],1,'0.8 0.8 0.85','',size='nominal body, maximum height'),{
    'SML-D12V8W':('red','red','VF /2.2/ PD 54 WL 625/630/635 IV 16/40/',D_RED),'SML-D12U8W':('red','red','VF /2.2/ PD 54 WL 615/620/625 IV 25/63/',D_RED),
    'SML-D12D8W':('orange','orange','VF /2.2/ PD 54 WL 602/605/608 IV 40/100/',D_ORANGE),'SML-D12Y8W':('yellow','yellow','VF /2.2/ PD 54 WL 587/590/593 IV 25/63/',D_GREEN),
    'SML-D12M8W':('yellowish green','yellow_green','VF /2.2/ PD 54 WL 569/572/575 IV 10/25/',D_GREEN)}),
  ('C123072','Rev.005','SML-P12',case('0402 (1006 metric)',[1.,.6,.25],1,'0.5 0.6 0.4','',size='nominal body, maximum height'),{
    'SML-P12VT8':('red','red','VF /2.0/ PD 50 WL 625/630/635 IV 25/60/',P_RED),'SML-P12UT':('red','red','VF /2.0/ PD 50 WL 615/620/625 IV 40/85/',P_RED),
    'SML-P12DT':('orange','orange','VF /2.1/ PD 52 WL 602/605/608 IV 63/100/',P_ORANGE),'SML-P12YT':('yellow','yellow','VF /2.1/ PD 52 WL 587/590/593 IV 40/100/',P_ORANGE),
    'SML-P12WT':('yellow','yellow','VF /2.1/ PD 52 WL 582/585/588 IV 25/70/',P_ORANGE),'SML-P12MT':('yellowish green','yellow_green','VF /2.2/ PD 54 WL 569/572/575 IV 10/25/',P_LIME),
    'SML-P13PT':('green','green','VF /2.1/ PD 52 WL 557/560/563 IV 4.0/10.0/',P_GREEN)})):
    sheet('lcsc/'+file,'Rohm',f'Rohm {series}, chip LED',revision,{mpn:(what+', AlGaInP',colour,spec+' IR //10 VR 5 IF 20 IFP 100 TL -40 TH +85',pkg,[curve],dict(gaps=dict(SML,**({'if_max_vs_temperature':NOFIG} if series=='SML-P12' else {})),notes=ENDS)) for mpn,(what,colour,spec,curve) in table.items()},
          E=1,R=1,S=1,absolute=False,cond=dict(pulse='1/10 duty, 1 kHz'),key=series)
H12 = plain('',viewing_angle_deg='The sheet draws the pattern and states no angle.',vf_vs_if=NOFIG)
del H12['if_max_vs_temperature']
sheet('rohm/SML-H1','Rohm','Rohm SML-H12, chip LED','Rev.009',{mpn:(what+', AlGaInP',colour,spec+' VF /2.2/ PD 54 IR //10 VR 5 IF 20 IFP 100 TL -40 TH +85',case('0805 (2012 metric)',[2.,1.25,.9],1,'1.25 1.1 1.1','',size='nominal body, maximum height'),
    [derate(2,1,None,'Fig. 4',crossing=True,strokes=.9,chain=False,end=85)],dict(gaps=H12,notes=ENDS)) for mpn,what,colour,spec in (
    ('SML-H12V8T','red','red','WL 625/630/635 IV 16/25/'),('SML-H12U8T','red','red','WL 615/620/625 IV 25/40/'),('SML-H12D8T','orange','orange','WL 602/605/608 IV 40/63/'),
    ('SML-H12Y8T','yellow','yellow','WL 587/590/593 IV 40/63/'),('SML-H12M8T','yellowish green','yellow_green','WL 569/572/575 IV 10/25/'))},E=1,R=1,S=1,absolute=False,cond=dict(pulse='1/10 duty, 1 kHz'))
liteon('C284871','LTST-C171KRKT','red, AlInGaP','red','Revision: E','VF /2.0/2.4 IR //10 CJ /40/ WL /631/ WP /639/ IV 18.0/54.0/ VA 130 PD 75 IFP 80 IF 30 VR 5 TL -55 TH 85',
       case('0805 (2012 metric)',[2.,1.25,.9],8,'1.10 1.25 1.40','',size='pads of a drawing, 3.60 over all; body p. 2, nominal, maximum height'),3,5,STROKES,derating=LATE,notes=ENDS)
liteon('C913101','LTST-C194KRKT','red, AlInGaP','red','Revision: A','VF /2.0/2.4 IR //10 WL /631/ WP /639/ IV 11.2//180.0 VA 130 PD 75 IFP 80 IF 30 VR 5 TL -30 TH 85',
       case('0603 (1608 metric)',[1.6,.8,.35],8,'0.8 0.8 0.7','',size='pads of a drawing, 2.3 over all; body p. 2, nominal, maximum height'),3,5,STROKES,notes=ENDS)
G563 = 'PD 114 IFP 100 IF 30 VF 2.8//3.8'
liteon('C913089','LTST-G563EGBW','red, green and blue, three separate chips, white diffused lens',{'red':(['4','3'],'PD 130 IFP 100 IF 50 VF 1.8//2.6 WP /630/ WL 617//629 IV 560//1120'),
       'green':(['5','2'],G563+' WP /518/ WL 520//530 IV 1400//2800'),'blue':(['6','1'],G563+' WP /468/ WL 465//475 IV 280//560')},'Revision: C','IR //10 VA 120 TL -40 TH 85',
       case('2020 (5050 metric)',[5.,5.,1.8],10,[[n,x,y,1.3,1.3] for n,x,y in ((1,1.6,-2.25),(2,0,-2.25),(3,-1.6,-2.25),(4,-1.6,2.25),(5,0,2.25),(6,1.6,2.25))],'',' Seen as in the drawing of the case, pins 1 to 3 at the top; overall 4.5 x 5.8 mm.',
            size='body without terminals p. 2, 5.4 over them, nominal, maximum height'),3,4,dict(vr_max_V=NOVR),pins='1=K_BLUE 2=K_GREEN 3=K_RED 4=A_RED 5=A_GREEN 6=A_BLUE')

# --- Kingbright sheets that the maker's site no longer has, kept by LCSC
KP1608 = lambda page:case('0603 (1608 metric)',[1.6,.8,1.1],page,'0.8 0.8 0.85','')
kingbright('Kingbright KP-1608, 0603 chip LED',{'KP-1608CGCK':('green, AlGaInP','green','Rev No: V.23B Date: 01/10/2022','VF /2.1/2.5 IR //10 CJ /15/ TC /-1.9/ WL /570/ WP /574/ PD 75 TJ 115 IF 30 IFP 150 JA 630 JS 490 IV 20/50/ VA 120',dict(file='lcsc/C598257'))},KP1608(1))
kingbright('Kingbright KP-3216, 1206 chip LED',{'KP-3216SGC':('super bright green, GaP','green','Rev No: V.21B Date: 05/06/2019','VF /2.2/2.5 IR //10 CJ /15/ WL /568/ WP /565/ PD 62.5 TJ 110 IF 25 IFP 140 IV 5/12/ VA 160',
           dict(file='lcsc/C598296',gaps=dict(vf_tempco_mV_K='The sheet prints no temperature coefficient of the voltage.',theta_ja_K_W='The sheet prints no thermal resistance.')))},case('1206 (3216 metric)',[3.2,1.6,1.1],1,'1.75 1.5 2.0',''))
HOLE = ' The part lies face down over a hole of 2.1 x 2.3 mm between the pads.'
KPTR = lambda page:case('1206 (3216 metric), reverse mount',[3.2,1.6,1.25],page,'1.5 1.6 2.1','',HOLE)
kingbright('Kingbright KPTR-3216, 1206 chip LED, reverse mount',{'KPTR-3216CGCK':('green, AlGaInP, reverse mount','green','Rev No: V.22B Date: 05/15/2019','VF /2.1/2.5 IR //10 CJ /15/ TC /-1.9/ WL /570/ WP /574/ PD 75 TJ 115 IF 30 IFP 150 JA 630 JS 480 IV 20/50/ VA 140',dict(file='lcsc/C598394'))},KPTR(1))
for file,mpn,family,what,colour,revision,spec,pkg,notes in (
 ('C598270','KP-1608ZGC','Kingbright KP-1608, 0603 chip LED','green, InGaN','green','V.13B','VF /3.3/4.1 IR //50 CJ /45/ WL /525/ WP /515/ IV 200/400/ VA 120 PD 102.5 IF 25 IFP 150',KP1608(4),[]),
 ('C598398','KPTR-3216SURCK','Kingbright KPTR-3216, 1206 chip LED, reverse mount','hyper red, AlGaInP, reverse mount','red','V.15A','VF /1.95/2.5 IR //10 CJ /35/ WL /630/ WP /645/ IV 40/80/ VA 140 PD 75 IF 30 IFP 185',KPTR(4),[CIE])):
    gaps = plain('',**STROKES)
    del gaps['cj_pF']
    sheet('lcsc/'+file,'Kingbright',family,revision,{mpn:(what,colour,spec+' VR 5 TL -40 TH 85',pkg,[],dict(gaps=gaps,pins='1=A 2=K',notes=notes+['The anode is pin 1 here; it is pin 2 in other sheets of this maker.']))},
          E=2,R=2,S=2,absolute=False,cond=dict(pulse=TENTH,cj='VF = 0 V, 1 MHz'))

for file,revision,issue,mpn,what,colour,spec,pads,limit in (
 ('C3975102','Version 1.0','LG L29K','LG L29K-G2J1-24','green','green','VF 1.70/1.70/2.20 TC /-2.30/ WL 566/570/575 WP /572/ IV@2 2.24//5.6',(10,11),9),
 ('C6897380','Version 1.2','LY L29K','LY L29K-H1K2-26','yellow','yellow','VF 1.70/1.80/2.20 TC /-2.1/ WL 580/587/595 WP /591/ IV@2 2.80//11.20',(11,12),10),
 ('C7466002','Version 1.2','LS L29K','LS L29K-G1J2-1','super red','red','VF 1.70/1.80/2.20 TC /-1.8/ WL 624/630/636 WP /643/ IV@2 1.80//7.10',(11,12),10)):
    sheet('lcsc/'+file,'ams OSRAM',f'OSRAM SMARTLED 0603 {issue}',revision,{mpn:(what+', InGaAlP, for low currents',colour,spec+' IR /0.01/10 VA 160 IF@3 20 IFP@3 100 VR@3 12 TJ@3 110 JA@4 500 JS@4 310 TL@3 -40 TH@3 100',
          case('0603 (1.7 x 0.8 mm)',[1.7,.8,.67],pads[1],'0.8 0.8 0.7',size=f'body p. {pads[0]}, nominal, maximum height'),
          [derate(limit,0,(92,14),'Max. Permissible Forward Current',cond='continuous current against the ambient temperature; 20 mA below 85 C',crossing=True,strokes=.7,chain=False,end=100)],
          dict(notes=ENDS,gaps=dict(cj_pF='The sheet prints no capacitance.',pd_W='The sheet prints no power rating.',vf_vs_if=HARD)))},
          E=4,R=3,S=4,pins='1=K 2=A',cond=dict(at=2,vr=12,tc='IF = 2 mA, -10 to 100 C',pulse='10 us pulses, duty 0.005',board='FR4 board, pads of 5 mm2 or more each'))
UNREAD = 'The figure is drawn in a way the reader does not recognise: it was not read.'
for file,revision,issue,mpn,what,colour,spec,first,limit,figure,pins,vr in (
 ('C2899888','Version 1.3','LG R971','LG R971-KN-1','green, GaAsP','green','VF /2.20/2.50 IR /0.02/100 TC /-1.4/ WL /570/ WP /572/ IV@2 7.1//45.0 IF@3 25 VR@3 12',3,8,(60,16),'1=K 2=A',12),
 ('C2900154','2021-09-28','LY R976','LY R976-PS-36','yellow, InGaAlP','yellow','VF /2.00/2.50 IR /0.01/10 TC /-2.5/ WL 584.5/588.0/594.5 WP /591.0/ IV@2 45//280 IF@3 25 VR@3 12',3,8,None,'1=K 2=A',12),
 ('C2899895','Version 1.3','LH R974','LH R974-LP-1','hyper red, GaAsP','red','VF /1.80/2.60 IR /0.02/100 TC /-1.7/ WL 630/645/650 WP /660/ IV@3 11.2//71.0 IF@4 30 VR@4 5',4,9,(60,17.5),'1=A 2=K',5)):
    sheet('lcsc/'+file,'ams OSRAM',f'OSRAM CHIPLED 0805 {issue}',revision,{mpn:(what,colour,spec+f' VA 160 IFP@{first} 100 TJ@{first} 95 JA@{first+1} 800 JS@{first+1} 450 TL@{first} -30 TH@{first} 85',
          case('0805 (2012 metric)',[2.,1.3,.9],limit+2,'1.2 1.2 0.9',size=f'body p. {limit+1}, nominal, maximum height'),
          [derate(limit,0,figure,'Max. Permissible Forward Current',cond='continuous current against the ambient temperature')] if figure else [],
          dict(gaps=dict(dict(cj_pF='The sheet prints no capacitance.',pd_W='The sheet prints no power rating.',vf_vs_if=UNREAD),**({} if figure else dict(if_max_vs_temperature=UNREAD)))))},
          E=first+1,R=first,S=first+1,pins=pins,cond=dict(vr=vr,tc='IF = 20 mA',pulse='10 us pulses, duty 0.005',board='largest, real',jsboard=', largest, real'))
NOTE1500 = '; the sheet prints 1.55 over all, and marks the cathode without a number: 1 here'
V1500 = case('0402 (1005 metric)',[1.,.5,.45],10,'0.6 0.7 0.35','0.6 0.7 1.55',NOTE1500,size='nominal body, height with its tolerance of 0.1')
WARM,COLD = ' VA@1 130 IF@2 30 IFP@2 80 PD@2 75 VR@2 5 TL@2 -30 TH@2 85',' VA@1 130 IF@2 20 IFP@2 100 PD@2 76 TL@2 -20 TH@2 80'
sheet('lcsc/C20346084','Vishay','Vishay VLMx1500, 0402 ChipLED','Rev. 1.5, 19-Mar-2021',{
 mpn:(what,colour,spec+(COLD if cold else WARM),V1500,
      ([] if cold else [vf(5,index,None,figure)])+[derate(5,0,(40,16.2) if cold else (40,23.5),'Fig. 1',end=80)],
      dict(cond=dict(at=5 if cold else 20),gaps=dict(dict(tj_max_C='The sheet gives an ambient range, no junction temperature.',vf_tempco_mV_K='The sheet prints no temperature coefficient.',theta_ja_K_W='The sheet prints no thermal resistance.'),
           **({} if ' CJ ' in spec else dict(cj_pF='The sheet prints no capacitance.')),**(dict(vr_max_V='The sheet rates no reverse voltage for the InGaN parts; 5 V is that of the leakage test.',
           vf_vs_if='Fig. 6 draws one line for true green and blue, 3.13 V at 5 mA: that is above the 3.10 V at most of true green and the 2.80 V typical of blue in the table, so the line is not kept.') if cold else {}))))
 for mpn,what,colour,spec,index,figure,cold in (
  ('VLMS1500-GS08','super red, AlInGaP','red','VF@2 1.80/2.0/2.4 WL@2 /631/ WP@2 /639/ IV@2 18/54/180 IR@2 //10',2,'Fig. 2',False),
  ('VLMO1500-GS08','soft orange, AlInGaP','orange','VF@2 1.80/2.0/2.4 WL@2 598/605/612 WP@2 /611/ IV@2 45/90/280 IR@2 //10',4,'Fig. 3',False),
  ('VLMY1500-GS08','yellow, AlInGaP','yellow','VF 1.80/2.0/2.4 WL 587/590/597 WP /588/ IV 28/90/180 IR //10',1,'Fig. 4',False),
  ('VLMG1500-GS08','yellow green, AlInGaP','green','VF 1.9/2.0/2.4 WL 567.5/571/576.5 WP /574/ IV 18/35/112 CJ /40/ IR //10',3,'Fig. 5',False),
  ('VLMTG1500-GS08','true green, InGaN','green','VF 2.50//3.10 WL 520//535 WP /525/ IV 28.0//280 IR //10',None,None,True),
  ('VLMB1500-GS08','blue, InGaN','blue','VF 2.65/2.80/3.15 WL 470/472/475 WP /468/ IV 11.2/28/45 IR //10',None,None,True))},
  E=3,R=2,S=3,absolute=False,cond=dict(cj='VR = 0 V, 1 MHz',pulse='1/10 duty, 0.1 ms pulses'))


def repeats(records):
    """{(MPN, curve): MPN that stands for it} for the curves that repeat another: one figure of one sheet, or a maker's forward curve drawn again in the
    sheet of another case. Forward curves are the same when they are of one colour and agree within 3 mV at 9 of 12
    currents over a common range that holds 0.9 of the longer one: the toe of a curve is read worst."""
    lines = [(r,k,c) for _,r in sorted(records.items()) for k,c in r.get('curves',{}).items()]
    lines.sort(key=lambda x:(len(x[0]['chips']),x[0]['mpn']))
    heads,out = [],{}
    colour = lambda r,k:partlib.led_key(k,r['chips'])[0] or next(iter(r['chips']))
    def equal(a,b):
        (r,k,c),(q,j,d) = a,b
        if r['manufacturer']!=q['manufacturer'] or (c['x'],c['y'],c['cond'])!=(d['x'],d['y'],d['cond']):
            return False
        if r['sources'][0]['sha256']==q['sources'][0]['sha256'] and c['loc']==d['loc'] and c['points']==d['points']:
            return True
        if c['x']!='if_A' or colour(r,k)!=colour(q,j):
            return False
        p,o = c['points'],d['points']
        lo,hi = max(p[0][0],o[0][0]),min(p[-1][0],o[-1][0])
        if math.log(hi/lo)<.9*max(math.log(x[-1][0]/x[0][0]) for x in (p,o)):
            return False
        read = lambda c,i:partlib.interpolate({'curves':{'c':c}},'c',min(max(i,lo),hi),logx=True)
        return sum(abs(read(c,i)-read(d,i))<.003 for i in (lo*(hi/lo)**(n/11) for n in range(12)))>8
    for line in lines:
        head = next((h for h in heads if h[0] is not line[0] and equal(h,line)),None)
        if head:
            out[line[0]['mpn'],line[1]] = head[0]['mpn']
        else:
            heads.append(line)
    return out


def mark():
    """Write same_as into the curves that repeat another, over all LED records."""
    paths = {p:partlib.load(p) for p in sorted((partlib.ROOT/'led').glob('*.json'))}
    found = repeats({r['mpn']:r for r in paths.values()})
    for p,r in paths.items():
        before = json.dumps(r)
        for k,c in r.get('curves',{}).items():
            c.pop('same_as',None)
            if (r['mpn'],k) in found:
                c['same_as'] = found[r['mpn'],k]
        if json.dumps(r)!=before:
            partlib.write(p,r)


for sheet_ in F.values():
    if sheet_['maker']!='Cree LED':                          # Cree prints one table of characteristics, limits included
        sheet_['ratings'] = ('if_max_mA','ifp_max_mA','pd_W','vr_max_V','tj_max_C','temperature_min_C','temperature_max_C')


if __name__=='__main__':
    status = rowgen.main('led',F,__doc__)
    if '--show' not in sys.argv:
        mark()
    sys.exit(status)
