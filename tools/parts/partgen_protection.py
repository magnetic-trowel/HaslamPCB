# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for ESD and surge protectors from the data sheet and the makers' SPICE models.

    python partgen_protection.py CACHE_DIR PART [PART ...] | all [--out records/protection]

CACHE_DIR/<vishay|st|ti|onsemi> holds the makers' sheets, CACHE_DIR/lcsc copies under their LCSC part code with
the address in `<code>.url`. Nothing is downloaded and nothing from the cache is committed.

Table rows are declared per sheet (partgen_fet.declared: every number must be printed on its page); the Vishay
SMAJ and SMBJ tables are read whole. `clamp` lists the table's points of voltage against pulse current; a vector
figure of the same (figvec.py) replaces them in vclamp_vs_ipp and is compared with them. Pins and the network
between them are declared from the sheet's functional diagram.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

import figcurves
import figvec
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import spicediode
from partgen_fet import declared,text
from partgen_vishay_diode import sig

TLP = '100 ns transmission line pulse'
SURGE = '8/20 us pulse'
HBM = 'MIL-STD-883 method 3015 human body model, 8 kV: 5.33 A peak through its 1.5 kohm'
NC = 'not connected'
VT = (25+spicediode.ZERO_C)/spicediode.Q_K


def grid(pins,dx,pitch,w,h):
    """Lands of a two-row package, pins counted counterclockwise from top left, rows left and right."""
    n = len(pins)//2
    return [[p,(-dx if i<n else dx)/2,((i if i<n else 2*n-1-i)-(n-1)/2)*pitch,w,h] for i,p in enumerate(pins)]


def package(name,body,lands,loc,note='Top view, y down, origin at the pattern centre.'):
    return dict(name=name,body_mm=body,**({'lands_mm':[[k,*(round(v,4) for v in r)] for k,*r in lands]} if lands else {}),loc=loc,note=note)


TWO = lambda pitch,w,h:[[1,-pitch/2,0,w,h],[2,pitch/2,0,w,h]]
SIX = lambda x,p,w,h:grid(range(1,7),x,p,w,h)
SOT23 = lambda y,x,w,h:[[1,-y/2,-x/2,w,h],[2,-y/2,x/2,w,h],[3,y/2,0,w,h]]
P = dict(
 SMA=package('SMA (DO-214AC), Vishay outline',[4.5,2.79,2.29],TWO(3.48,1.8,1.68),'p. 5 Mounting pad layout: pad length 1.52 mm MIN, height 1.68 mm MIN, gap 1.88 mm MAX, 5.28 mm REF over both; body maxima',
    'The layout gives only limits: gap 1.88 mm and 5.28 mm over both give 1.70 mm long pads, centres 3.58 mm apart. Pin 1 is the cathode band; bidirectional types have no band.'),
 SMB=package('SMB (DO-214AA), Vishay outline',[4.57,3.94,2.44],TWO(3.87,1.72,2.18),'p. 5 Mounting pad layout: pad length 1.52 mm MIN, height 2.18 mm MIN, gap 2.159 mm MAX, 5.59 mm REF over both; body maxima',
    'The layout gives only limits: gap 2.159 mm and 5.59 mm over both give 1.72 mm long pads. Pin 1 is the cathode band; bidirectional types have no band.'),
 SOT236_ST=package('SOT23-6L (ST)',[2.9,1.6,1.45],SIX(2.3,.95,1.2,.6),'p. 13 Figure 19: pads 1.20 x 0.60 mm, pitch 0.95, rows 2.30 mm apart; body middles, height maximum'),
 SOT236_ST4=package('SOT23-6L (ST)',[2.9,1.6,1.45],None,'package drawing; the footprint was not taken over'),
 SOT666=package('SOT-666 (ST)',[1.6,1.2,.62],SIX(1.61,.5,.99,.3),'p. 15 Figure 21: pads 0.99 x 0.30 mm, pitch 0.50, 2.60 mm over both rows; body middles, height maximum'),
 QFN2=package('QFN-2L 1.6 x 1.0 (ST)',[1.6,1.0,.55],TWO(1.25,.55,.8),'p. 10 Figure 14: pads 0.55 x 0.80 mm, gap 0.70, 1.80 mm over both; body nominal'),
 DQA=package('USON-10 (DQA0010A)',[2.5,1.0,.55],[[n,(-1 if n<6 else 1)*.4175,((n-1 if n<6 else 10-n)-2)*.5,.565,.4 if n in (3,8) else .2] for n in range(1,11)],
    'example board layout DQA0010A: pads 0.565 x 0.2 mm (3 and 8: 0.4 mm), pitch 0.5, rows 0.835 mm apart; body nominal, height maximum'),
 DPY=package('X1SON-2 (DPY0002A)',[1.0,.6,.45],TWO(.7,.3,.5),'example board layout DPY0002A: pads 0.3 x 0.5 mm, centres 0.7 mm apart; body nominal, height maximum'),
 DYA=package('SOD-523 (DYA0002A)',[1.2,.8,.77],TWO(1.48,.67,.4),'example board layout DYA0002A: pads 0.67 x 0.4 mm, centres 1.48 mm apart; body nominal, height maximum'),
 DRL6=package('SOT-563 (DRL0006A)',[1.6,1.2,.6],SIX(1.48,.5,.67,.3),'example board layout DRL0006A: pads 0.67 x 0.3 mm, pitch 0.5, rows 1.48 mm apart; body nominal, height maximum'),
 DRL5=package('SOT-553 (DRL0005A)',[1.6,1.2,.6],[[1,-.74,-.5,.67,.3],[2,-.74,0,.67,.3],[3,-.74,.5,.67,.3],[4,.74,.5,.67,.3],[5,.74,-.5,.67,.3]],
    'example board layout DRL0005A: pads 0.67 x 0.3 mm, pitch 0.5, rows 1.48 mm apart; body nominal, height maximum'),
 DCK3=package('SC-70-3 (DCK0003A)',[2.0,1.25,1.1],SOT23(2.2,1.3,.95,.4),'example board layout DCK0003A: pads 0.95 x 0.4 mm, rows 2.2 mm apart; body nominal, height maximum'),
 DCK6=package('SC-70-6 (DCK0006A)',[2.0,1.25,1.1],SIX(2.2,.65,.9,.4),'example board layout DCK0006A: pads 0.9 x 0.4 mm, pitch 0.65, rows 2.2 mm apart; body nominal, height maximum'),
 DBV6=package('SOT-23-6 (DBV0006A)',[2.9,1.6,1.45],SIX(2.6,.95,1.1,.6),'example board layout DBV0006A: pads 1.1 x 0.6 mm, pitch 0.95, rows 2.6 mm apart; body nominal, height maximum'),
 DBZ=package('SOT-23-3 (DBZ0003A)',[2.9,1.3,1.12],SOT23(2.1,1.9,1.3,.6),'example board layout DBZ0003A: pads 1.3 x 0.6 mm, 2X 0.95 mm to the centre line, rows 2.1 mm apart; body nominal, height maximum'),
 DRY=package('USON-6 (DRY0006A)',[1.45,1.0,.6],[[1,-.275,-.5,.35,.2],*[[n,(-.3 if n<4 else .3),((n-1 if n<4 else 6-n)-1)*.5,.3,.2] for n in range(2,7)]],
    'example board layout DRY0006A: pads 0.3 x 0.2 mm (pin 1 0.35 mm), pitch 0.5, rows 0.6 mm apart; body nominal, height maximum'),
 DRT=package('SOT-9X3 (DRT)',[1.0,.8,.5],None,'package table; the sheet has no land pattern for DRT'),
 RVZ=package('USON-14 (RVZ)',[3.5,1.35,.55],None,'package table; no land pattern taken over'),
 DPL=package('X2SON-2 (DPL)',[.6,.3,.3],None,'package table; no land pattern taken over'),
 TSOP6=package('TSOP-6 (onsemi CASE 318G)',[3.0,1.5,1.1],SIX(2.25,.95,.95,.6),'case outline 318G "Recommended mounting footprint": pads 0.95 x 0.60 mm, pitch 0.95, 3.20 mm over both rows; body nominal, height maximum'),
 SOD923=package('SOD-923 (onsemi CASE 514AB)',[.8,.6,.4],TWO(.84,.36,.25),'case outline 514AB "Recommended mounting footprint": pads 0.36 x 0.25 mm, 1.20 mm over both; body nominal, height maximum'),
 SOD523=package('SOD-523 (onsemi CASE 502)',[1.3,.9,.7],TWO(1.32,.48,.4),'case outline 502 "Recommended mounting footprint": pads 0.48 x 0.40 mm, 1.80 mm over both; body maxima'),
 SOT563=package('SOT-563 (onsemi CASE 463A)',[1.6,1.2,.6],None,'case outline 463A; the footprint was not taken over'),
 SC88=package('SC-88 (SOT-363, onsemi CASE 419B)',[2.0,1.25,1.1],SIX(1.84,.65,.66,.3),'case outline 419B "Recommended mounting footprint": pads 0.66 x 0.30 mm, pitch 0.65, 2.50 mm over both rows; body nominal, height maximum'),
 SOT23=package('SOT-23-3 (TO-236-3, onsemi CASE 318)',[2.9,1.3,1.0],SOT23(1.95,1.9,.95,.56),'case outline 318 "Recommended mounting footprint": pads 0.95 x 0.56 mm, pitch 0.95, 2.90 mm over both rows; body nominal'),
 UDFN10=package('UDFN-10 2.5 x 1.0 (onsemi CASE 517BB)',[2.5,1.0,.55],[[n,(-1 if n<6 else 1)*.4,((n-1 if n<6 else 10-n)-2)*.5,.5,.45 if n in (3,8) else .25] for n in range(1,11)],
    'case outline 517BB "Recommended soldering footprint": pads 0.50 x 0.25 mm (3 and 8: 0.45 mm), pitch 0.50, 1.30 mm over both rows; body nominal, height maximum'),
 SOT143=package('SOT143B (Nexperia)',[2.9,1.3,1.1],[[1,-1.0,-.75,.6,.9],[2,-1.0,.95,.6,.5],[3,1.0,.95,.6,.5],[4,1.0,-.95,.6,.5]],
    'p. 8 Fig. 7 reflow footprint: lands 0.6 x 0.5 mm (pin 1: 0.6 x 0.9 mm), rows 2 mm apart, pins 1 and 2 in one row and 3 and 4 in the other, 1.9 mm apart, pin 1 centred 0.75 mm from the middle; body middles, height maximum',
    'Origin at the pattern centre, y down, the figure turned a quarter turn so that pins run counterclockwise from the top left. Pin 1 is the wide lead.'),
 SOT886=package('XSON6 (SOT886, Nexperia)',[1.45,1.0,.5],SIX(.675,.5,.325,.27),'p. 9 Fig. 8 reflow footprint: solder lands 0.325 x 0.27 mm, pitch 0.5, rows 0.675 mm apart; body nominal'),
 SOT1176=package('DFN2510A-10 (SOT1176-1, Nexperia)',[2.5,1.0,.5],[[n,(-1 if n<6 else 1)*.3875,((n-1 if n<6 else 10-n)-2)*.5,.475,.2] for n in range(1,11)],
    'p. 11 Fig. 17 reflow footprint (a generic pattern): solder lands 0.475 x 0.2 mm, pitch 0.5, 1.25 mm over both rows; body nominal'),
 LF143=package('SOT-143 (Littelfuse)',[2.92,1.3,1.22],[[1,-1.1,-.75,1.4,1.1],[2,-1.1,.95,1.4,.9],[3,1.1,.95,1.4,.9],[4,1.1,-.95,1.4,.9]],
    'p. 3 "Recommended pad layout": pads 1.40 mm long, 0.80 to 1.00 mm wide (pin 1: 1.00 to 1.20 mm), middles taken, rows 2.20 mm apart, pins 3 and 4 1.90 mm apart, pins 1 and 2 1.70 mm; body middles, height maximum',
    'Origin at the pattern centre, y down, pins counterclockwise from the top left. Pin 1 is the wide lead.'),
 LF23=package('SOT-23-3 (Littelfuse)',[2.92,1.3,1.12],SOT23(2.29,1.9,.78,.78),'p. 5 "Recommended pad layout": pads 0.78 x 0.78 mm, 0.95 mm to the centre line, rows 2.29 mm apart; body middles, height maximum'),
 LF25=package('SOT-23-5 (Littelfuse)',[2.9,1.6,1.45],[[1,-1.295,-.95,.99,.69],[2,-1.295,0,.99,.69],[3,-1.295,.95,.99,.69],[4,1.295,.95,.99,.69],[5,1.295,-.95,.99,.69]],
    'p. 5 "Recommended pad layout": pads 0.99 x 0.69 mm, pitch 0.95, rows 2.59 mm apart; body middles, height maximum'),
 LF26=package('SOT-23-6 (Littelfuse)',[2.9,1.6,1.45],SIX(2.59,.95,.99,.69),'p. 5 "Recommended pad layout": pads 0.99 x 0.69 mm, pitch 0.95, rows 2.59 mm apart; body middles, height maximum'),
 LFC3=package('SC-70-3 (Littelfuse)',[2.05,1.25,1.1],None,'package outline on p. 4; the sheet prints no pad layout for it'),
 LFC5=package('SC-70-5 (Littelfuse)',[2.05,1.25,1.1],None,'package outline on p. 4; the sheet prints no pad layout for it'),
 LFC6=package('SC-70-6 (Littelfuse)',[2.05,1.25,1.1],SIX(1.6,.65,.9,.35),'p. 4 "Recommended pad layout": pads 0.90 x 0.35 mm, pitch 0.65, rows 1.60 mm apart; body middles, height maximum'),
 LFM8=package('MSOP-8 (Littelfuse)',[3.0,3.0,1.17],[[n,(-1 if n<5 else 1)*2.12,((n-1 if n<5 else 8-n)-1.5)*.65,1.04,.38] for n in range(1,9)],
    'p. 6 "Recommended pad layout": pads 1.04 x 0.38 mm, pitch 0.65, rows 4.24 mm apart; body nominal, height maximum'),
 MDD123=package('SOD-123FL (MDD)',[2.75,1.8,1.175],TWO(3.2,1.2,1.2),'p. 4 "Suggested Pad Layout": pads 1.2 x 1.2 mm, 3.2 mm between centres; p. 1 body, middles'),
 BOURNS23=package('SOT-23 (Bourns)',[2.9,1.3,1.03],SOT23(2.,1.9,.85,.85),'p. 2 "Recommended Footprint": pads 0.85 x 0.85 mm, 0.95 mm to the centre line, rows 2.00 mm apart; body middles'),
 UMW23=package('SOT-23 (UMW)',[2.9,1.43,1.4],None,'package outline on p. 5; no land pattern is printed'),
 SOT363=package('SOT363 (SC-88, Nexperia)',[2.0,1.25,1.1],None,'package outline; the reflow footprint was not taken over'),
 SOD323=package('SOD323 (SC-76, Nexperia)',[1.7,1.25,.95],TWO(2.2,.6,.6),'Reflow soldering footprint for SOD323: solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; body nominal'),
 SOD882=package('DFN1006-2 (SOD882, Nexperia)',[1.0,.6,.48],TWO(.7,.4,.7),'p. 9 Fig. 11 reflow footprint: solder lands 0.4 x 0.7 mm, centres 0.7 mm apart; body nominal'),
 SOT23N=package('SOT23 (Nexperia)',[2.9,1.3,1.0],SOT23(2.,1.9,.7,.6),'Reflow soldering footprint for SOT23: solder lands 0.7 x 0.6 mm, 1.9 mm apart, rows 2 mm apart; body nominal'),
 SOT236P=package('SOT-23-6 (ProTek)',[2.9,1.6,1.45],None,'package drawing; the footprint was not taken over'),
)


def one(cathode='1',anode='2',k='K (cathode)',a='A (anode)'):
    return dict(pins={cathode:k,anode:a},elements=[['avalanche',cathode,anode]],lines=[cathode],reference=anode)


def both(a='1',b='2',na='I/O (either way round)',nb='I/O (either way round)'):
    return dict(pins={a:na,b:nb},elements=[['bidirectional',a,b]],lines=[a],reference=b)


def lines(io,ground,kind='avalanche',count=None,names=None,extra=()):
    """Each line clamps to the ground pins. Pins of one name are joined by the board."""
    io,ground = io.split(),ground.split()
    pins = {k:(names or {}).get(k,f'I/O {n}') for n,k in enumerate(io,1)}|{k:'GND' for k in ground}
    pins |= {str(k):NC for k in range(1,(count or len(pins))+1) if str(k) not in pins}
    return dict(pins=dict(sorted(pins.items(),key=lambda q:int(q[0]))),elements=[[kind,k,ground[0]] for k in io],lines=io,reference=ground[0])


def rails(io,ground,supply,count=None,names=None,rail='VCC'):
    """Steering diodes from ground to each line and from each line to the supply pin, one clamp across the supply."""
    io = io.split()
    seen,elements = set(),[]
    pins = {k:(names or {}).get(k,f'I/O {n}') for n,k in enumerate(io,1)}|{ground:'GND',supply:rail}
    for k in io:
        if pins[k] in seen:             # the second pin of a line is joined to the first inside
            continue
        seen.add(pins[k])
        elements += [['steering',ground,k],['steering',k,supply]]
    pins |= {str(k):NC for k in range(1,(count or len(pins))+1) if str(k) not in pins}
    first = [k for i,k in enumerate(io) if pins[k] not in [pins[j] for j in io[:i]]]
    return dict(pins=dict(sorted(pins.items(),key=lambda q:int(q[0]))),elements=elements+[['avalanche',supply,ground]],lines=first,reference=ground,supply=supply)


PARTS = {}
def sheet(maker,file,revision,**common):
    """add(mpn, ...) for the parts of one data sheet."""
    def add(mpn,**k):
        PARTS[mpn] = {**common,**k,'maker':maker,'file':file,'revision':revision}
    return add


# Vishay SMAJ and SMBJ: the table is read whole, one record per type and direction
UNI = '5.0 6.0 6.5 8.5 10 12 13 14 15 16 18 20 22 24 26 28 30 33 36 40 48 51 54 58 60 70'.split()
BI = '5.0 6.5 10 12 15 18 20 24 26 28 30 33 36 40 48 58'.split()
VISHAY = dict(SMAJ=dict(file='smaj50a',doc='88390/smaj50a.pdf',revision='SMAJ5.0A thru SMAJ188CA, Document Number 88390, 09-Jan-2024',package='SMA',tail='-E3/61',watts='400',pd='3.3',ifsm='40',ja='120',jl='30'),
    SMBJ=dict(file='smbj',doc='88392/smbj.pdf',revision='SMBJ5.0A thru SMBJ188A, Document Number 88392, 09-Jan-2024',package='SMB',tail='-E3/52',watts='600',pd='5.0',ifsm='100',ja='100',jl='20'))
for _s,_v in VISHAY.items():
    for _n in UNI:
        PARTS[f"{_s}{_n}A{_v['tail']}"] = dict(series=_s,type=f'{_s}{_n}A',two=False,maker='Vishay',**{k:_v[k] for k in ('file','revision')})
    for _n in BI:
        PARTS[f"{_s}{_n}CA{_v['tail']}"] = dict(series=_s,type=f'{_s}{_n}A',two=True,maker='Vishay',**{k:_v[k] for k in ('file','revision')})

# ST
_st = sheet('ST','usblc6-2','DS4260 - Rev 7',what='two-line USB 2.0 ESD protector with supply clamp',rows='''vrwm_V|2|//5.25|1|leakage test voltage, VBUS or I/O to GND
vbr_V|2|6//|1|VBUS to GND, 1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/10/150|1e-3|5.25 V
vf_V|2|//1.1|1|10 mA
vf_at_A|2|/10/|1e-3|
cj_pF|2|/2.5/3.5|1|I/O to GND, 1.65 V
cj_at_V|2|/1.65/|1|
cj_line_line_pF|2|/1.2/1.7|1|I/O to I/O, 1.65 V
esd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-40//150|1|operating junction temperature''',clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12'),(5,'17')],
    cj=(3,1,0,'I/O to GND, 1 MHz, 30 mV rms, typical'),cll=(3,1,1,'I/O to I/O, 1 MHz, 30 mV rms, typical'),
    model=dict(page=11,low=dict(bv=50,cjo=.9,rs=.2,m=.3333,vj=.6),high=dict(bv=50,cjo=2.0,rs=.52,m=.3333,vj=.6),zener=dict(bv=7.3,cjo=40,rs=.84,m=.3333,vj=.6),r_io=.110,r_gnd=.060,l_io=.75,l_gnd=.55),
    gaps=dict(ipp_A='No surge current rating: clamping is specified up to 5 A (8/20 us).',ppk_W='No pulse power rating in the tables.',rdyn_ohm='The text assumes 0.5 ohm for each of the two diodes in its calculation example; not specified.'),
    notes=['Pins 1 and 6 are one line and pins 3 and 4 the other: route the data lines through the package.'])
_two = rails('1 6 3 4','2','5',names={'1':'I/O 1','6':'I/O 1','3':'I/O 2','4':'I/O 2'},rail='VBUS')
_st('USBLC6-2SC6',package='SOT236_ST',net=_two)
_st('USBLC6-2P6',package='SOT666',net=_two)
sheet('ST','usblc6-4','DocID11068 Rev 7',what='four-line USB 2.0 ESD protector with supply clamp',rows='''vrwm_V|2|//5.25|1|leakage test voltage, VBUS or I/O to GND
vbr_V|2|6//10|1|VBUS to GND, 1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/10/150|1e-3|5.25 V
vf_V|2|//0.86|1|10 mA
vf_at_A|2|/10/|1e-3|
cj_pF|2|/3/4|1|I/O to GND, 1.65 V
cj_at_V|2|/1.65/|1|
cj_line_line_pF|2|/1.85/2.7|1|I/O to I/O, 1.65 V
ppk_W|1|/130/|1|8/20 us, typical
esd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-40//125|1|operating junction temperature''',clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12'),(5,'17')],
    cj=(3,0,0,'I/O to GND, 1 MHz, 30 mV rms, supply open, typical'),cll=(3,0,1,'I/O to I/O, 1 MHz, 30 mV rms, typical'),
    model=dict(page=9,low=dict(bv=50,cjo=2.4,rs=.38,m=.3333,vj=.6,**{'is':55.2e-12,'n':1.62,'ikf':.038,'isr':100e-12}),high=dict(bv=50,cjo=2.4,rs=.63,m=.3333,vj=.6,**{'is':2.27e-15,'n':1.13,'ikf':.018,'isr':100e-12}),
        zener=dict(bv=7.3,cjo=20,rs=.42,m=.3333,vj=.6,**{'is':3.21e-12,'n':1.24,'ikf':2.42,'isr':100e-12}),r_io=.100,r_gnd=.050,l_io=.71,l_gnd=.43),
    gaps=dict(ipp_A='No surge current rating: clamping is specified up to 5 A (8/20 us).',rdyn_ohm='The text assumes 0.5 ohm for the steering diode in its calculation example; not specified.'))('USBLC6-4SC6',package='SOT236_ST4',net=rails('1 3 4 6','2','5',rail='VBUS'))
_esda = sheet('ST','esda25p35-1u1m','DS14419 - Rev 4',package='QFN2',net=one(),what='{vrm} V {ipp} A unidirectional TVS diode',rows='''vrwm_V|{p}|//{vrm}|1|
vbr_V|{p}|{lo}/{typ}/{hi}|1|1 mA
vbr_at_mA|{p}|/1/|1|
ir_uA|{p}|{ir}|1e-3|{vrm} V
vf_V|{p}|/0.75/|1|10 mA
vf_at_A|{p}|/10/|1e-3|
ipp_A|2|//{ipp}|1|8/20 us
rdyn_ohm|{p}|/{rd}/|1|8/20 us
cj_pF|{p}|/{c}/|1|0 V, 1 MHz
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//150|1|operating junction temperature''',clampline='{p}',
    gaps=dict(ppk_W='Given for the series only, 700 to 1400 W (8/20 us); Figures 2 and 3 show each type.',cj_vs_vr='The sheet has no capacitance figure.'))
for _m,_p,_vrm,_lo,_t,_h,_ir,_ipp,_rd,_c,_vt,_vm in (('7P60',3,'5.0','6.4','6.8','7.2','//200','60','0.06','450','10.2','11.6'),('7P120',3,'5.5','6.4','6.8','7.2','//1.5e3','120','0.035','800','11.0','11.5'),
        ('8P80',4,'6.3','6.9','7.3','8.0','//1.0e3','80','0.06','480','11.8','13.2'),('15P60',5,'13.2','13.6','14.3','15.3','/1.0/50','57','0.1','335','20.8','22.7'),
        ('20P50',6,'18.0','18.5','19.5','20.5','/1.0/50','40','0.2','240','27.5','31.0'),('25P35',6,'22.0','23.3','24.6','25.8','//200','35','0.45','195','39.0','41.0')):
    _esda(f'ESDA{_m}-1U1M',col=dict(p=_p,vrm=_vrm,lo=_lo,typ=_t,hi=_h,ir=_ir.replace('e3',''),ipp=_ipp,rd=_rd,c=_c),milli=_ir.endswith('e3'),
        clamp=[_p,SURGE+', typical; the first point is VBR at 1 mA','typ',(float(_ipp),_vt)],limit=(_ipp,_vm))

# TI
E05 = '''vrwm_V|7|//5.5|1|leakage below 10 uA
vbr_V|7|6.5//8.5|1|1 mA
vbr_at_mA|7|/1/|1|
ir_uA|7|/0.01/10|1e-3|2.5 V
rdyn_ohm|7|/0.8/|1|I/O to GND, TLP between 10 and 20 A
rdyn_negative_ohm|7|/{neg}/|1|GND to I/O, TLP between 10 and 20 A
theta_ja_K_W|7|/{ja}/|1|
cj_pF|7|/{c}/|1|I/O to GND, 2.5 V, 1 MHz
cj_at_V|7|/2.5/|1|
esd_contact_kV|6|{esd}//|1e-3|IEC 61000-4-2 contact discharge
ipp_A|6|//{ipp}|1|8/20 us
ppk_W|6|//{ppk}|1|8/20 us'''
_no = dict(cj_vs_vr='The sheet has no figure of capacitance against voltage; the table gives one bias.',tj_max_C='Only the ambient temperature range is given (-40 to 125 C).')
_e05 = sheet('TI','tpd4e05u06','SLVSBO7O, December 2012, revised August 2024',rows=E05,clamp=[7,TLP+', I/O to GND, typical','typ',(1,'10'),(5,'14')],negative=[7,TLP+', GND to I/O, typical','typ',(1,'3'),(5,'7')],
    tlp=(9,3,TLP+', I/O to GND, typical'),tln=(9,4,TLP+', GND to I/O, typical'),gaps=_no)
_e05('TPD4E05U06DQAR',package='DQA',net=lines('1 2 4 5','3 8',count=10),what='four-line 0.5 pF ESD protector',col=dict(neg='0.8',ja='327',c='0.5',esd='12000',ipp='2.5',ppk='40'))
_e05('TPD1E05U06DPYR',package='DPY',net=one(k='I/O',a='GND'),what='one-line 0.42 pF ESD protector in 0402',col=dict(neg='0.8',ja='697.3',c='0.42',esd='12000',ipp='2.5',ppk='40'))
_e05('TPD1E05U06DYAR',package='DYA',net=one(k='I/O',a='GND'),what='one-line 0.42 pF ESD protector in SOD-523',col=dict(neg='0.7',ja='772.1',c='0.42',esd='12000',ipp='2.5',ppk='40'))
_e05('TPD6E05U06RVZR',package='RVZ',net=lines('14 13 12 11 9 8','5 10',count=14),what='six-line 0.47 pF ESD protector',col=dict(neg='0.8',ja='197.9',c='0.47',esd='12000',ipp='2.5',ppk='40'))
sheet('TI','tpd4e02b04','SLVSD85B, November 2015, revised July 2016',what='four-line 0.25 pF bidirectional ESD protector for 10 Gb/s lines',rows='''vrwm_V|5|//3.6|1|either polarity, leakage below 10 nA
vbr_V|5|5.5/6.4/7.5|1|1 mA, before the snapback, either polarity
vbr_at_mA|5|/1/|1|
vhold_V|5|/5.8/|1|1 mA, after the snapback
ir_uA|5|//10|1e-3|2.5 V
rdyn_ohm|5|/0.47/|1|either polarity
cj_pF|5|/0.25/0.33|1|0 V, 1 MHz, I/O to GND
cj_line_line_pF|5|/0.13/|1|0 V, 1 MHz
theta_ja_K_W|4|/348.7/|1|
ipp_A|4|//2|1|8/20 us
ppk_W|4|//17|1|8/20 us
esd_contact_kV|4|12000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'6.6'),(5,'8.8')],tlp=(6,0,TLP+', I/O to GND, typical'),
    cj=(6,5,0,'I/O to GND, typical'),gaps=dict(tj_max_C=_no['tj_max_C']),notes=['The line snaps back from VBR to about VHOLD once it triggers: do not put it on a line held above 5.8 V.'])('TPD4E02B04DQAR',package='DQA',net=lines('1 2 4 5','3 8','bidirectional',count=10))
_b04 = sheet('TI','tpd1e0b04','SLVSDG9C, March 2016, revised June 2025',rows='''vrwm_V|5|//3.6|1|either polarity, leakage below 10 nA
vbr_V|5|/6.7/|1|the highest voltage before the snapback, either polarity
vhold_V|5|5/5.7/6.5|1|1 mA, after the snapback
ir_uA|5|//10|1e-3|2.5 V
rdyn_ohm|5|/1/|1|either polarity
cj_pF|5|/{c}/{cm}|1|0 V, 1 MHz
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//1.7|1|8/20 us
ppk_W|4|//15|1|8/20 us
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'7.2'),(5,'10.1'),(16,'19')],net=both(na='I/O',nb='GND'),
    gaps=dict(tj_max_C=_no['tj_max_C'],vbr_at_mA='VBR is defined as the voltage before the snapback, without a current.',cj_vs_vr='Figures 5-7 and 5-9 draw it for four temperatures; not taken over.'),
    notes=['The part snaps back from VBR to VHOLD once it triggers: do not put it on a line held above 5 V.'])
_b04('TPD1E0B04DPYR',package='DPY',what='one-line 0.15 pF bidirectional ESD protector in 0402',col=dict(c='0.15',cm='0.18',ja='442.6'))
_b04('TPD1E0B04DPLR',package='DPL',what='one-line 0.13 pF bidirectional ESD protector in 0201',col=dict(c='0.13',cm='0.15',ja='582'))
_u30 = sheet('TI','tpd4eusb30','SLVSAC2G, August 2010, revised June 2021',rows='''vrwm_V|5|//{vrm}|1|
vbr_V|5|{vbr}//|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/0.01/0.1|1|2.5 V
vf_V|5|0.6/0.8/0.95|1|8 mA
vf_at_A|5|/8/|1e-3|
rdyn_ohm|5|/0.6/|1|1 A
cj_pF|5|/{c}/|1|I/O to GND, 2.5 V, 100 kHz
cj_at_V|5|/2.5/|1|
cj_line_line_pF|5|/0.05/|1|2.5 V, 100 kHz
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//5|1|8/20 us
ppk_W|4|//45|1|8/20 us
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,'pulse shape not stated, maximum','max',(1,'8')],gaps=dict(tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'))
_u30('TPD4EUSB30DQAR',package='DQA',net=lines('1 2 4 5','3 8',count=10),what='four-line 0.8 pF USB 3.0 ESD protector',cj=(6,1,0,'I/O to GND, DQA package, typical',1e12),col=dict(vrm='5.5',vbr='7',c='0.8',ja='162.2'))
_u30('TPD2EUSB30DRTR',package='DRT',net=lines('1 2','3'),what='two-line 0.7 pF USB 3.0 ESD protector',cj=(6,1,1,'I/O to GND, DRT package, typical',1e12),tlp=(6,4,TLP+', I/O to GND, typical',((1,7.2),(2,7.52),(5,8.79),(8,9.97),(10,10.97))),col=dict(vrm='5.5',vbr='7',c='0.7',ja='610.2'))
_u30('TPD2EUSB30ADRTR',package='DRT',net=lines('1 2','3'),what='two-line 0.7 pF USB 3.0 ESD protector for 3.6 V lines',cj=(6,1,1,'I/O to GND, DRT package, typical',1e12),col=dict(vrm='3.6',vbr='4.5',c='0.7',ja='610.2'))
_e009 = sheet('TI','tpd2e009','SLVS953B, June 2009, revised August 2015',net=lines('1 2','3'),rows='''vrwm_V|4|//5.5|1|
vbr_V|4|7//|1|1 mA
vbr_at_mA|4|/1/|1|
ir_uA|4|/0.01/0.1|1|2.5 V
vf_V|4|0.6/0.8/0.95|1|8 mA
vf_at_A|4|/8/|1e-3|
rdyn_ohm|4|/1/|1|1 A
cj_pF|4|/{c}/|1|I/O to GND, 2.5 V, 10 MHz
cj_at_V|4|/2.5/|1|
theta_ja_K_W|4|/{ja}/|1|
ipp_A|3|//5|1|8/20 us
ppk_W|3|//45|1|8/20 us
esd_contact_kV|3|8000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[4,'pulse shape not stated, maximum','max',(1,'8')],tlp=(5,3,TLP+', I/O to GND, typical',((1,7.2),(2,7.52),(5,8.79),(8,9.97),(10,10.93))),gaps=dict(tj_max_C='Only the ambient temperature range is given (-40 to 85 C).',cj_vs_vr=_no['cj_vs_vr']))
_e009('TPD2E009DRTR',package='DRT',what='two-line 0.7 pF ESD protector',col=dict(c='0.7',ja='610'))
_e009('TPD2E009DBZR',package='DBZ',what='two-line 0.9 pF ESD protector in SOT-23',col=dict(c='0.9',ja='461.8'))
_2u06 = sheet('TI','tpd2e2u06','SLLSEG9C, June 2013, revised December 2019',rows='''vrwm_V|4|//5.5|1|leakage below 10 uA
vbr_V|5|6.5//8.5|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/1/10|1e-3|2.5 V
rdyn_ohm|4|/{r}/|1|I/O to GND, TLP between 20 and 30 A
rdyn_negative_ohm|4|/{rn}/|1|GND to I/O, TLP between 20 and 30 A
cj_pF|4|/1.5/1.9|1|2.5 V, 1 MHz
cj_at_V|4|/2.5/|1|
cj_line_line_pF|4|/0.02/0.03|1|2.5 V, 1 MHz
theta_ja_K_W|4|/{ja}/|1|
ipp_A|3|//5.5|1|8/20 us, 25 C
ppk_W|3|//{w}|1|8/20 us, 25 C
esd_contact_kV|1|25//|1|IEC 61000-4-2 contact discharge''',clamp=[4,TLP+', I/O to GND, typical','typ',(1,'9.7'),(5,'12.4')],negative=[4,TLP+', GND to I/O, typical','typ',(1,'1.9'),(5,'4')],
    tlp=(6,0,TLP+', I/O to GND, typical'),tln=(6,1,TLP+', GND to I/O, typical'),gaps=_no)
_2u06('TPD2E2U06DCKR',package='DCK3',net=lines('1 2','3'),what='two-line 1.5 pF ESD protector in SC-70',col=dict(r='0.6',rn='0.4',ja='308.3',w='75'))
_2u06('TPD2E2U06DRLR',package='DRL5',net=lines('3 5','4',count=5),what='two-line 1.5 pF ESD protector in SOT-553',col=dict(r='0.5',rn='0.25',ja='286.8',w='85'))
_1u06 = sheet('TI','tpd4e1u06','SLVSBQ9E, December 2012, revised October 2026',net=lines('1 6 4 3','2',count=6),rows='''vrwm_V|5|//5.5|1|10 uA
vbr_V|5|6.5//8.5|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/1/10|1e-3|2.5 V
rdyn_ohm|5|/1.0/|1|I/O to GND, TLP between 10 and 20 A
rdyn_negative_ohm|5|/0.6/|1|GND to I/O, TLP between 10 and 20 A
cj_pF|5|/0.8/1|1|2.5 V, 1 MHz
cj_at_V|5|/2.5/|1|
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//3|1|8/20 us
ppk_W|4|//45|1|8/20 us
esd_contact_kV|4|15000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,SURGE+', I/O to GND, {slot}','{slot}',(1,'11'),(3,'15')],
    tlp=(6,0,TLP+', I/O to GND, typical'),tln=(6,1,TLP+', GND to I/O, typical'),gaps=_no)
_1u06('TPD4E1U06DBVR',package='DBV6',what='four-line 0.8 pF ESD protector in SOT-23-6',col=dict(ja='224.3'))
_1u06('TPD4E1U06DCKR',package='DCK6',what='four-line 0.8 pF ESD protector in SC-70-6',col=dict(ja='274.3'))
_b06 = sheet('TI','tpd1e10b06','SLLSEB1G, February 2012, revised August 2024',net=both(),rows='''vrwm_V|5|//5.5|1|either polarity
vbr_V|5|6//|1|1 mA, either polarity
vbr_at_mA|5|/1/|1|
ir_uA|5|//100|1e-3|5 V
rdyn_ohm|5|/0.32/|1|pin 1 to pin 2, TLP between 10 and 20 A
rdyn_negative_ohm|5|/0.38/|1|pin 2 to pin 1, TLP between 10 and 20 A
cj_pF|5|/12/|1|2.5 V, 1 MHz
cj_at_V|5|/2.5/|1|
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//6|1|8/20 us, 25 C
ppk_W|4|//90|1|8/20 us, 25 C
esd_contact_kV|4|30000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,SURGE+', pin 1 to pin 2, typical','typ',(1,'10'),(5,'14')],gaps=_no)
_b06('TPD1E10B06DPYR',package='DPY',what='one-line 12 pF bidirectional ESD protector in 0402',col=dict(ja='615.5'))
_b06('TPD1E10B06DYAR',package='DYA',what='one-line 12 pF bidirectional ESD protector in SOD-523',col=dict(ja='730.8'))
E001 = '''vrwm_V|5|//5.5|1|highest supply voltage; a line must stay between GND and VCC
vf_V|5|0.65//0.95|1|10 mA
vf_at_A|5|/10/|1e-3|
vbr_V|5|11//|1|10 mA, VCC to GND
vbr_at_mA|5|/10/|1|
ir_uA|5|//1|1e-3|line at GND or VCC
cj_pF|5|/1.5/|1|VCC 5 V, line at VCC/2, 10 MHz
cj_at_V|5|/{vcc}/|.5|half of VCC 5 V
tj_max_C|4|//150|1|
theta_ja_K_W|{t}|/{ja}/|1|
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge'''
_why = 'The maker specifies the clamp as VCC + 25 V at 10 A (HBM), VCC + 60 V at 24 A and VCC + 100 V at 45 A: steering diodes into an external supply, not a clamp between line and ground.'
_d001 = dict(cj_vs_vr=_no['cj_vs_vr'].replace('no figure of','a figure of').replace('; the table gives one bias.',' that was not taken over.'),rdyn_ohm='Not in the table.')
sheet('TI','tpd2e001','SLLS684I, July 2006, revised March 2016',what='two-line 1.5 pF ESD protector with supply clamp',rows=E001,tlp=(5,1,TLP+', I/O to GND, DRS package, VCC open, typical'),tln=(5,2,TLP+', GND to I/O, DRS package, typical'),
    gaps=_d001|dict(ipp_A='No surge current rating.',ppk_W='No pulse power rating.'),notes=[_why])('TPD2E001DRLR',package='DRL5',net=rails('3 5','4','1',count=5),col=dict(vcc='5',t=4,ja='257.6'))
sheet('TI','tpd3e001','SLLS683F, July 2006, revised October 2015',what='three-line 1.5 pF ESD protector with supply clamp',rows=E001+'''
rdyn_ohm|5|/1.2/|1|1 A, I/O to GND
ipp_A|4|//5.5|1|8/20 us; the sheet prints the symbol of power beside it
ppk_W|4|//90|1|8/20 us''',gaps=_d001|dict(vclamp_V=_why,vclamp_at_A=_why,vclamp_vs_ipp='No figure or table of the clamping voltage from line to ground.'),notes=[_why])('TPD3E001DRLR',package='DRL5',net=rails('1 2 4','3','5'),col=dict(vcc='5',t=4,ja='266.3'))
_4e001 = sheet('TI','tpd4e001','SLLS682P, July 2006, revised January 2025',what='four-line 1.5 pF ESD protector with supply clamp',rows=E001+'''
ipp_A|4|//5.5|1|8/20 us, I/O pins
ppk_W|4|//100|1|8/20 us, I/O pins''',clamp=[5,SURGE+', I/O to GND, typical; the first point is the minimum VBR at 10 mA plus a diode drop','typ',(5,'17')],start=('0.65',),gaps=_d001,notes=[_why])
_4e001('TPD4E001DRLR',package='DRL6',net=rails('1 2 4 5','3','6'),col=dict(vcc='5',t=5,ja='226.4'))
_4e001('TPD4E001DBVR',package='DBV6',net=rails('1 3 4 6','2','5'),col=dict(vcc='5',t=5,ja='259.7'))
_4e001('TPD4E001DCKR',package='DCK6',net=rails('1 3 4 6','2','5'),col=dict(vcc='5',t=5,ja='251.1'))
sheet('TI','tpd4e004','SLVS729C, February 2008, revised July 2023',what='four-line 1.6 pF ESD protector with supply clamp',rows='''vrwm_V|5|//5.5|1|highest supply voltage; a line must stay between GND and VCC
vf_V|5|/0.8/|1|1 mA
vf_at_A|5|/1/|1e-3|
vbr_V|5|6//8|1|10 uA
vbr_at_mA|5|/10/|1e-3|
ir_uA|5|//1|1e-3|
cj_pF|5|/1.6/2|1|VCC 5 V, line at VCC/2, 10 MHz
cj_at_V|5|/{vcc}/|.5|half of VCC 5 V
tj_max_C|4|//150|1|
theta_ja_K_W|4|/414.8/|1|
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge''',gaps=_d001|dict(ipp_A='No surge current rating.',ppk_W='No pulse power rating.',vclamp_V='The sheet gives no clamping voltage.',vclamp_at_A='The sheet gives no clamping voltage.',vclamp_vs_ipp='The sheet gives no clamping voltage.'))('TPD4E004DRYR',package='DRY',net=rails('1 2 4 5','3','6'),col=dict(vcc='5'))

# onsemi
sheet('onsemi','nup2105l','NUP2105L/D, December 2026, Rev. 13',package='SOT23',what='24 V two-line bidirectional CAN bus protector',net=lines('1 2','3','bidirectional',names={'1':'CAN_H (line 1)','2':'CAN_L (line 2)'}),rows='''vrwm_V|2|//24|1|the sheet prints it as a minimum
vbr_V|2|26.2//32|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/1.5/100|1e-3|24 V
rdyn_ohm|2|/1/|1|TLP
cj_pF|2|/26/30|1|line to GND, 0 V, 1 MHz
ipp_A|1|//8.0|1|8/20 us
ppk_W|1|//350|1|8/20 us, per line
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//150|1|''',clamp=[2,SURGE+', typical','typ',(5,'33'),(8,'37')],limit=('8','44'),cj=(3,1,1,'line to GND, 1 MHz, 25 C, typical'),tlp=(4,4,TLP+', typical'),spice='nup2105l')('NUP2105LT1G')
_srv = '''vrwm_V|2|//5.0|1|
vbr_V|2|6.0//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//5.0|1|5 V
cj_pF|2|/3.0/5.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/1.5/3.0|1|I/O to I/O, 0 V, 1 MHz
'''
_srvgap = dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.')
sheet('onsemi','srv05-4','SRV05-4/D, October 2024, Rev. 4',package='TSOP6',what='four-line 3 pF ESD and surge protector with supply clamp',net=rails('1 3 4 6','2','5'),rows=_srv+'''ipp_A|1|//12|1|8/20 us
ppk_W|1|//300|1|8/20 us, pin 5 to pin 2
esd_contact_kV|1|30000//|1e-3|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//125|1|''',clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12.5'),(5,'17.5')],cj=(4,0,0,'I/O to GND, typical'),cll=(4,0,1,'I/O to I/O, typical'),surge=(4,1,SURGE+', typical'),gaps=_srvgap)('SRV05-4MR6T1G')
sheet('onsemi','nup4201mr6','NUP4201MR6/D, 2009',package='TSOP6',what='four-line 3 pF ESD and surge protector with supply clamp',net=rails('1 3 4 6','2','5'),rows=_srv+'''ipp_A|2|//25|1|8/20 us, pin 5 to pin 2
ppk_W|1|//500|1|8/20 us, pin 5 to pin 2
vclamp_supply_8A_V|2|//20|1|8 A, 8/20 us, pin 5 to pin 2
esd_contact_kV|1|20000//|1e-3|IEC 61000-4-2 contact discharge
tj_max_C|1|-40//125|1|''',clamp=[2,SURGE+', any I/O pin; the first point is the minimum VBR at 1 mA, maximum at 1 A','max',(1,'16.6')],cj=(4,1,0,'I/O to GND, typical'),cll=(4,1,1,'I/O to I/O, typical'),
    gaps=_srvgap,supplyfig=(4,2,SURGE+', pin 5 to pin 2, typical'),notes=['The sheet limits a line at 1 A to 16.6 V but the supply pin at 5 A to 12.5 V; its Figure 8 (vclamp_supply_vs_ipp) is of the supply clamp alone.'])('NUP4201MR6T1G')
_4114 = sheet('onsemi','nup4114','NUP4114/D, December 2021, Rev. 8',rows='''vrwm_V|2|//5.5|1|
vbr_V|2|5.5/6.5/|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5.5 V
cj_pF|2|/0.6/|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.3/|1|I/O to I/O, 0 V, 1 MHz
vclamp_supply_8A_V|2|/9.2/10|1|8 A, 8/20 us, pin 5 to pin 2
ipp_A|2|//12|1|8/20 us, pin 5 to pin 2
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-40//125|1|''',net=rails('1 3 4 6','2','5'),clamp=[2,SURGE+', I/O to GND, typical at 1 A; the first point is the typical VBR at 1 mA','typ',(1,'8.3')],
    gaps=dict(ppk_W='No pulse power rating.',rdyn_ohm='Not in the table.',cj_vs_vr=_no['cj_vs_vr']),notes=['A line is specified at 1 A only; the 5 A and 8 A values are of the supply clamp (pin 5 to pin 2).'])
_4114('NUP4114UPXV6T1G',package='SOT563',what='four-line 0.6 pF ESD protector with supply clamp in SOT-563')
_4114('NUP4114HMR6T1G',package='TSOP6',what='four-line 0.6 pF ESD protector with supply clamp in TSOP-6')
_9b = sheet('onsemi','esd9b','ESD9B/D, January 2023, Rev. 7',package='SOD923',net=both(),rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{lo}//{hi}|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//100|1e-3|{v} V
cj_pF|2|/15/|1|0 V, 1 MHz
pd_W|1|//300|1e-3|FR-5 board, 25 C ambient
theta_ja_K_W|1|//400|1|
esd_contact_kV|1|18//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//150|1|''',gaps=dict(ipp_A='Clamping is specified up to 2 A (8/20 us); no rating.',ppk_W='No pulse power rating.',rdyn_ohm='Not in the table.',cj_vs_vr='The sheet has no capacitance figure.'))
_9b('ESD9B3.3ST5G',what='3.3 V bidirectional ESD protection diode in SOD-923',col=dict(v='3.3',lo='5.0',hi='7.0'),clamp=[2,SURGE+', maxima','max',(1,'10.5'),(2,'11.5')])
_9b('ESD9B5.0ST5G',what='5 V bidirectional ESD protection diode in SOD-923',col=dict(v='5.0',lo='5.8',hi='7.8'),clamp=[2,SURGE+', maxima','max',(1,'12.5'),(2,'15.0')])
_5z = sheet('onsemi','esd5z2.5t1','ESD5Z2.5T1/D, February 2024, Rev. 16',package='SOD523',net=one(),what='{v} V unidirectional ESD protection diode in SOD-523',rows='''vrwm_V|3|//{v}|1|
vbr_V|3|{lo}//|1|1 mA
vbr_at_mA|3|/1.0/|1|
ir_uA|3|//{ir}|1|{v} V
vf_V|3|//1.1|1|10 mA
vf_at_A|3|/10/|1e-3|
cj_pF|3|/{c}/|1|0 V, 1 MHz
ipp_A|3|//{ipp}|1|8/20 us
ppk_W|3|//{w}|1|8/20 us
pd_W|2|//500|1e-3|FR-4 board, 25 C ambient
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//150|1|''',gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet has no capacitance figure.'),notes=['VC is typical at 5 A but a maximum at the rated current, so the slope of vclamp_vs_ipp is on the high side.'])
for _v,_lo,_ir,_v5,_vm,_ipp,_w,_c in (('2.5','4.0','6.0','6.5','10.9','11.0','120','145'),('3.3','5.0','0.05','8.4','14.1','11.2','158','105'),('5.0','6.2','0.05','11.6','18.6','9.4','174','80'),
        ('6.0','6.8','0.01','12.4','20.5','8.8','181','70'),('7.0','7.5','0.01','13.5','22.7','8.8','200','65'),('12','14.1','0.01','17','25','9.6','240','55')):
    _5z(f'ESD5Z{_v}T1G',col=dict(v=_v,lo=_lo,ir=_ir,ipp=_ipp,w=_w,c=_c),clamp=[3,SURGE+', typical at 5 A, maximum at the rated current','mixed',(5,_v5),(float(_ipp),_vm)])
_smf = sheet('onsemi','C15879','SMF05C/D, February 2012, Rev. 4',lcsc=True,package='SC88',net=lines('1 3 4 5 6','2'),what='{v} V five-line common-anode TVS array in SC-88',rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{lo}//{hi}|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/{it}/{im}|1|{v} V
cj_pF|2|/{c}/{cm}|1|line to common anode, 0 V, 1 MHz
ipp_A|2|//{ipp}|1|8/20 us
ppk_W|1|//100|1|8/20 us
esd_contact_kV|1|15000//|1e-3|IEC 61000-4-2 contact discharge
tj_max_C|1|-40//125|1|''',gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='Figure 4 draws it, but its curves run through their labels; not taken over.'))
for _v,_lo,_hi,_it,_im,_ia,_va,_ib,_vb,_c,_cm in (('5.0','6.2','7.2','0.07','5.0','5','9.8','8.0','12.5','80','130'),('12','13.3','15','0.01','0.1','3','21','6.0','23','40','60'),
        ('15','17','19','0.01','1.0','1','23','5.0','29','33','45'),('24','26.7','32','0.01','1.0','1','40','2.5','44','21','25')):
    _smf(f"SMF{_v.replace('5.0','05')}CT1G",col=dict(v=_v,lo=_lo,hi=_hi,it=_it,im=_im,ipp=_ib,c=_c,cm=_cm),clamp=[2,SURGE+', maxima','max',(float(_ia),_va),(float(_ib),_vb)])
sheet('onsemi','esd7004','ESD7004/D, as served December 2026',package='UDFN10',what='four-line 0.4 pF ESD protector for USB 3.0 and HDMI',net=lines('1 2 4 5','3 8',count=10),rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.5//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5 V
cj_pF|2|/0.4/0.5|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.2/0.3|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//125|1|''',clamp=[2,TLP+', I/O to GND, typical','typ',(8,'11.4'),(16,'15.6')],negative=[2,TLP+', GND to I/O, typical','typ',(8,'4.5'),(16,'8.1')],tlp=(4,2,TLP+', I/O to GND, typical'),tln=(4,3,TLP+', GND to I/O, typical'),
    cj=(3,1,0,'I/O to GND, typical'),gaps=dict(ipp_A='No surge current rating; clamping is limited at 1 A (8/20 us, 10 V).',ppk_W='No pulse power rating.',rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'))('ESD7004MUTAG')

# Nexperia
sheet('Nexperia','C12333','PRTR5V0U2X, 1 April 2023',lcsc=True,package='SOT143',what='two-line 1 pF USB 2.0 ESD protector with supply clamp',net=rails('2 3','1','4'),rows='''vrwm_V|3|//5.5|1|
vbr_V|4|6//9|1|VCC to GND
ir_uA|4|/{one}/100|1e-3|3 V; the sheet gives "<1" nA typical
vf_V|4|/0.7/|1|no current given
cj_pF|4|/1/1.5|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|4|/0.6/|1|I/O to I/O, 0 V, 1 MHz
cj_supply_pF|4|/16/|1|VCC to GND, 0 V, 1 MHz
vclamp_negative_V|4|/4/|1|2.2 A out of the line, 8/20 us; magnitude
esd_contact_kV|3|8//|1|IEC 61000-4-2 contact discharge''',col=dict(one='1'),clamp=[4,SURGE+', I/O to GND, typical at 2.5 A; the first point is the middle of the VBR limits plus the 0.7 V diode drop at 1 mA','typ',(2.5,'17')],start=('0.7',),
    cj=(4,2,((0.,1.173),(.5,1.139),(1.,1.105),(1.5,1.085),(2.,1.072),(2.5,1.058),(4.,1.058),(4.5,1.065),(5.,1.078)),'I/O to GND, 1 MHz, typical'),
    cll=(4,3,((0.,.613),(.5,.598),(1.,.576),(1.5,.564),(2.,.558),(2.5,.551),(3.,.547),(3.5,.544),(4.5,.544),(5.,.551)),'I/O to I/O, 1 MHz, typical'),
    gaps=dict(vbr_at_mA='The sheet gives no test current.',ipp_A='No surge current rating: clamping is given at 2.5 A (8/20 us).',ppk_W='No pulse power rating.',rdyn_ohm='Not in the table.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'))('PRTR5V0U2X,215')
sheet('Nexperia','C478118','PRTR5V0U2F_PRTR5V0U2K_2, Rev. 02, 19 February 2009',lcsc=True,package='SOT886',what='two-line 1 pF USB 2.0 ESD protector with supply clamp, each line on two pins',
    net=rails('1 6 3 4','2','5',names={'1':'I/O 1','6':'I/O 1','3':'I/O 2','4':'I/O 2'}),rows='''vrwm_V|5|//5.5|1|
vbr_V|5|6//9|1|VCC to GND
ir_uA|5|//100|1e-3|5 V; the sheet gives "<1" nA typical
vf_V|5|/0.7/|1|1 mA
cj_pF|5|/1.0/1.5|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|5|/0.6/|1|I/O to I/O, 0 V, 1 MHz
cj_supply_pF|5|/16/|1|VCC to GND, 0 V, 1 MHz
esd_contact_kV|3|8//|1|IEC 61000-4-2 contact discharge''',
    cj=(5,0,((0.,1.18),(1.,1.11),(2.,1.07),(3.,1.055),(4.,1.055),(5.,1.075)),'I/O to GND, 1 MHz, typical'),
    cll=(5,1,((0.,.61),(1.,.575),(2.,.555),(3.,.545),(4.,.54),(5.,.55)),'I/O to I/O, 1 MHz, typical'),
    gaps=dict(vbr_at_mA='The sheet gives no test current.',vclamp_V='The sheet gives no clamping voltage; the record of PRTR5V0U2X (SOT143B), a sister part, has one.',vclamp_vs_ipp='The sheet gives no clamping voltage.',vclamp_at_A='No clamping voltage is given.',
        ipp_A='No surge current rating.',ppk_W='No pulse power rating.',rdyn_ohm='Not in the table.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'))('PRTR5V0U2F,115')
sheet('Nexperia','C478121','PUSB3F96, Rev. 3, 29 September 2014',lcsc=True,package='SOT1176',what='four-line 0.5 pF USB 3.0 / HDMI 2.0 ESD protector',net=lines('1 2 4 5','3 8',count=10),rows='''vrwm_V|2|//5.5|1|input voltage rating
vbr_V|3|6//|1|1 mA, before the snapback
vbr_at_mA|3|/1/|1|
ir_uA|3|//1|1|3 V
vf_V|3|/0.7/|1|1 mA
cj_pF|3|/0.5/0.6|1|3.3 V, 1 MHz
cj_at_V|3|/3.3/|1|
rdyn_ohm|3|/0.43/|1|100 ns TLP, positive
rdyn_negative_ohm|3|/0.28/|1|100 ns TLP, negative
esd_contact_kV|2|10//|1|IEC 61000-4-2 contact discharge''',clamp=[3,SURGE+', line to GND, typical','typ',(5.2,'4.6')],negative=[3,SURGE+', GND to line, typical','typ',(4.4,'2.2')],
    cj=(4,1,((0.,.617),(.5,.558),(1.,.529),(1.5,.515),(2.,.51),(2.5,.497),(3.,.497),(3.3,.5),(4.,.505),(4.5,.512),(5.,.525)),'line to GND, typical; the figure is relative to 0 V and was scaled to the 0.5 pF typical at 3.3 V of the table'),
    tlp=(8,2,TLP+', line to GND, typical'),tln=(8,3,TLP+', GND to line, typical'),
    gaps=dict(ipp_A='No surge current rating: clamping is given at 5.2 A (8/20 us).',ppk_W='No pulse power rating.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'),
    notes=['The part snaps back to about 2.5 V once it triggers: the sheet warns against a line whose DC source can hold it there.'])('PUSB3F96X')
sheet('UMW','C2687121','PESD1CAN, Feb. 2025',lcsc=True,package='UMW23',what='two-line 24 V bidirectional CAN bus ESD protector',net=lines('1 2','3','bidirectional'),rows='''vrwm_V|3|//24|1|
vbr_V|3|25.5/27.6/30.3|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|/0.1/0.5|1|24 V
cj_pF|3|/12/15|1|0 V, 1 MHz
ipp_A|2|//3|1|8/20 us
ppk_W|2|//200|1|8/20 us
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//125|1|''',clamp=[3,SURGE+', maximum','max',(3,'70')],gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet draws none.'))('PESD1CAN(UMW)')
sheet('Bourns','C404012','CDSOT23-SM712, REV. 01/18',lcsc=True,package='BOURNS23',what='two-line RS-485 surge protector, +12 V and -7 V',net=lines('1 2','3','bidirectional'),rows='''vrwm_V|1|//12.0|1|line above GND
vrwm_negative_V|1|//7.0|1|line below GND; magnitude
vbr_V|1|13.3//|1|1 mA, line above GND
vbr_negative_V|1|7.5//|1|1 mA, line below GND; magnitude
vbr_at_mA|1|/1/|1|
ir_uA|1|//1.0|1|12 V, line above GND
ir_negative_uA|1|//20.0|1|7 V, line below GND
cj_pF|1|/75/|1|0 V, 1 MHz
ipp_A|1|//17|1|8/20 us
ppk_W|1|//400|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge; the sheet prints 8 min, 30 max
tj_max_C|1|-55//150|1|operating temperature''',clamp=[1,SURGE+', line above GND, maxima','max',(1,'19'),(5,'20'),(17,'26')],negative=[1,SURGE+', line below GND, maxima','max',(1,'11'),(5,'12'),(17,'14')],
    gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet draws none.'))('CDSOT23-SM712')
MDDSMF = '''5.0 5 6.4 7 10 400 9.2 21.7
6.0 6 6.67 7.37 10 400 10.3 19.4
6.5 6.5 7.22 7.98 10 250 11.2 17.9
7.0 7 7.78 8.6 10 100 12 16.7
7.5 7.5 8.33 9.21 1 50 12.9 15.5
8.0 8 8.89 9.83 1 25 13.6 14.7
8.5 8.5 9.44 10.4 1 10 14.4 13.9
9.0 9 10 11.1 1 5 15.4 13
10 10 11.1 12.3 1 2.5 17 11.8
11 11 12.2 13.5 1 2.5 18.2 11
12 12 13.3 14.7 1 2.5 19.9 10.1
13 13 14.4 15.9 1 1 21.5 9.3
14 14 15.6 17.2 1 1 23.2 8.6
15 15 16.7 18.5 1 1 24.4 8.2
16 16 17.8 19.7 1 1 26 7.7
17 17 18.9 20.9 1 1 27.6 7.2
18 18 20 22.1 1 1 29.2 6.8
20 20 22.2 24.5 1 1 32.4 6.2
22 22 24.4 26.9 1 1 35.5 5.6
24 24 26.7 29.5 1 1 38.9 5.1
26 26 28.9 31.9 1 1 42.1 4.8
28 28 31.1 34.4 1 1 45.4 4.4
30 30 33.3 36.8 1 1 48.4 4.1
33 33 36.7 40.6 1 1 53.3 3.8
36 36 40 44.2 1 1 58.1 3.4
40 40 44.4 49.1 1 1 64.5 3.1
43 43 47.8 52.8 1 1 69.4 2.9
45 45 50 55.3 1 1 72.7 2.8
48 48 53.3 58.9 1 1 77.4 2.6
51 51 56.7 62.7 1 1 82.4 2.4
54 54 60 66.3 1 1 87.1 2.3
58 58 64.4 71.2 1 1 93.6 2.1
60 60 66.7 73.7 1 1 96.8 1.8
64 64 71.1 78.6 1 1 103 1.7
70 70 77.8 86 1 1 113 1.5
75 75 83.3 92.1 1 1 121 1.4
78 78 86.7 95.8 1 1 126 1.4
85 85 94.4 104 1 1 137 1.3
90 90 100 111 1 1 146 1.2
100 100 111 123 1 1 162 1.1'''      # type, stand-off V, VBR min and max V, test current mA, leakage uA, clamping V, peak pulse A: Table 1 on p. 2
for _t,_v,_lo,_hi,_it,_ir,_vc,_ipp in map(str.split,MDDSMF.splitlines()):
    for _two in (False,True):
        sheet('MDD (Microdiode)','C193402','SMF5.0(C)A THRU SMF440(C)A, Rev:2025A5',lcsc=True,package='MDD123',net=both() if _two else one(k='K (cathode band)'),what=f"{_v} V 200 W {'bi' if _two else 'uni'}directional TVS diode in SOD-123FL",rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{lo}//{hi}|1|{it} mA
vbr_at_mA|2|/{it}/|1|
ir_uA|2|//{ir}|1|{v} V
ipp_A|2|//{ipp}|1|10/1000 us pulse
ppk_W|1|//200|1|10/1000 us pulse
pd_W|1|//1.0|1|lead at 75 C
theta_ja_K_W|1|/180/|1|
tj_max_C|1|-55//150|1|'''+('' if _two else '\nifsm_A|1|//20|1|8.3 ms half sine wave'),col=dict(v=_v,lo=_lo,hi=_hi,it=_it,ir=_ir,ipp=_ipp),clamp=[2,'10/1000 us pulse, maxima; the first point is the highest VBR at its test current','max',(float(_it)/1e3,_hi),(float(_ipp),_vc)],
            gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV='The sheet gives no ESD rating.',cj_pF='The sheet gives no capacitance.',cj_vs_vr='The sheet gives no capacitance.'))(f"SMF{_t}{'C' if _two else ''}A")
sheet('LRC (Leshan Radio)','C383211','LESD5D5.0CT1G, Rev.O',lcsc=True,package='SOD523',net=one(k='K (cathode band)'),what='5 V unidirectional ESD protection diode in SOD-523',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.6//7.8|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//1|1|5 V
vf_V|2|/0.9/|1|10 mA
vclamp_5A_V|2|/11.6/|1|8/20 us, 5 A
ipp_A|2|//9.4|1|8/20 us
ppk_W|2|//174|1|8/20 us at the highest pulse current; p. 1 says 150 W
cj_pF|2|/15/|1|bias not stated
esd_contact_kV|1|//8|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|//15|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|''',clamp=[2,'8/20 us pulse, maxima; the first point is the highest VBR at its test current','max',(1e-3,'7.8'),(9.4,'18.6')],
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet draws none.'),notes=['The footprint is that of the same case outline (SC-79, SOD-523) of onsemi; this sheet prints the same pads.'])('LESD5D5.0CT1G')
for _m,_pk,_io,_g,_n,_w in (('SP0502BAHTG','LF23','1 2','3',3,'0.225'),('SP0503BAHTG','LF143','2 3 4','1',4,'0.225'),('SP0504BAHTG','LF25','1 3 4 5','2',5,'0.225'),('SP0505BAHTG','LF26','1 3 4 5 6','2',6,'0.225'),
        ('SP0506BAATG','LFM8','2 3 4 5 6 7','1 8',8,'0.5'),('SP0502BAJTG','LFC3','1 2','3',3,'0.2'),('SP0504BAJTG','LFC5','1 3 4 5','2',5,'0.2'),('SP0505BAJTG','LFC6','1 3 4 5 6','2',6,'0.2')):
    sheet('Littelfuse','C7074','SP05 series, revised 08/12/15',lcsc=True,package=_pk,what={'2':'two','3':'three','4':'four','5':'five','6':'six'}[_m[5]]+'-line 30 pF common-anode TVS diode array',net=lines(_io,_g,count=_n),rows='''vrwm_V|2|//5.5|1|at 1 uA
vbr_V|2|6.0//8.5|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//100|1e-3|5 V
vf_V|2|0.4/0.8/1.2|1|10 mA; the sheet prints it negative
cj_pF|2|/30/|1|2.5 V, 1 MHz
cj_at_V|2|/2.5/|1|
rdyn_ohm|2|/1.4/|1|reverse conduction
rdyn_negative_ohm|2|/1.0/|1|forward conduction
pd_W|2|//{w}|1|package dissipation
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//125|1|operating temperature''',col=dict(w=_w),clamp=[2,HBM+', typical','typ',(5.33,'12')],negative=[2,HBM+', typical; the first point is the forward voltage at 10 mA','typ',(.01,'0.8'),(5.33,'8')],cj=(2,0,((0.,49.8),(.25,45.5),(.5,42.5),(1.,38.1),(1.5,35.),(2.,32.6),(3.,29.6),(4.,27.2),(5.,25.1)),'25 C, typical'),
        gaps=dict(ipp_A='No surge current rating.',ppk_W='No pulse power rating.'),
        notes=['The clamping voltages are given for 8 kV of the MIL-STD-883 method 3015 human body model without a current. The 5.33 A here is 8 kV over the 1.5 kohm of that model.'])(_m)
_l5 = sheet('Nexperia','C477992','PESDxL5UF/V/Y, Rev. 02, 8 January 2008',lcsc=True,package='SOT363',net=lines('1 3 4 5 6','2',names={k:f'K (cathode of diode {n})' for n,k in enumerate('13456',1)}),what='{v} V five-line common-anode ESD protection array in SOT363',rows='''vrwm_V|5|//{v}|1|
vbr_V|5|{lo}/{t}/{hi}|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/{it}/{im}|1e-3|{v} V
cj_pF|6|/{c}/{cm}|1|0 V, 1 MHz
ipp_A|4|//2.5|1|8/20 us
ppk_W|4|//25|1|8/20 us
esd_contact_kV|4|20//|1|IEC 61000-4-2 contact discharge
tj_max_C|4|//150|1|''',clamp=[6,SURGE+', maxima','max',(1,'10'),(2.5,'12')],gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'))
_l5('PESD3V3L5UY,115',col=dict(v='3.3',lo='5.3',t='5.6',hi='5.9',it='75',im='300',c='22',cm='28'),cj=(7,3,0,'1 MHz, 25 C, typical'))
_l5('PESD5V0L5UY,115',col=dict(v='5.0',lo='6.4',t='6.8',hi='7.2',it='5',im='25',c='16',cm='19'),cj=(7,3,1,'1 MHz, 25 C, typical'))
RDIF = 'rdif_1mA_ohm'
_g = dict(rdyn_ohm='The table gives the differential resistance at 1 mA only (rdif_1mA_ohm); the slope of vclamp_vs_ipp gives the resistance under a pulse.')
sheet('Nexperia','C19224','PESD5V0S1BA, 26 April 2024',lcsc=True,package='SOD323',net=both(),what='5 V bidirectional ESD protection diode in SOD323',rows='''vrwm_V|4|//5|1|
vbr_V|4|5.5//9.5|1|1 mA
vbr_at_mA|4|/1/|1|
ir_uA|4|/5/100|1e-3|5 V
rdif_1mA_ohm|4|//50|1|1 mA
cj_pF|4|/35/45|1|0 V, 1 MHz
ipp_A|3|//12|1|8/20 us
ppk_W|3|//130|1|8/20 us
esd_contact_kV|3|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|''',clamp=[4,SURGE+', maxima','max',(1,'10'),(12,'14')],cj=(4,4,0,'1 MHz, 25 C, typical'),gaps=_g)('PESD5V0S1BA,115')
sheet('Nexperia','C85402','PESD5V0S1UL, 15 January 2020',lcsc=True,package='SOD882',net=one(),what='5 V unidirectional ESD protection diode in DFN1006',rows='''vrwm_V|3|//5|1|
vbr_V|3|6.4/6.8/7.2|1|5 mA
vbr_at_mA|3|/5/|1|
ir_uA|3|/0.1/1|1|5 V
rdif_1mA_ohm|3|//80|1|1 mA
cj_pF|3|/152/200|1|0 V, 1 MHz
ipp_A|2|//15|1|8/20 us
ppk_W|2|//150|1|8/20 us
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|//150|1|''',clamp=[3,SURGE+', maxima','max',(1,'9'),(15,'20')],cj=(4,3,0,'1 MHz, 25 C, typical'),gaps=_g)('PESD5V0S1UL,315')
_l1 = sheet('Nexperia','C51450','PESDxL1BA series, Rev. 02, 20 August 2009',lcsc=True,package='SOD323',net=both(),what='{v} V bidirectional ESD protection diode in SOD323',rows='''vrwm_V|5|//{v}|1|
vbr_V|5|{lo}/{t}/{hi}|1|5 mA
vbr_at_mA|5|/5/|1|
ir_uA|5|{ir}|{u}|{v} V
rdif_1mA_ohm|6|//{r}|1|1 mA
cj_pF|5|/{c}/|1|0 V, 1 MHz
ipp_A|3|//{ipp}|1|8/20 us
ppk_W|3|//{w}|1|8/20 us
esd_contact_kV|3|{esd}//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|''',gaps=_g)
for _m,_v,_lo,_t,_hi,_ir,_u,_r,_c,_ipp,_w,_esd,_v1,_vm,_f in (('3V3L','3.3','5.8','6.4','6.9','/0.09/2',1,'400','101','18','500','30','8','26',(3,0)),('5V0L','5.0','7.0','7.6','8.2','/0.01/1',1,'80','75','15','500','30','10','33',(3,1)),
        ('12VL','12','14.2','15.9','16.7','//50',1e-3,'200','19','5','200','30','20','37',(4,0)),('15VL','15','17.1','18.9','20.3','//50',1e-3,'225','16','5','200','30','25','44',(4,1)),('24VL','24','25.4','27.8','30.3','//50',1e-3,'300','11','3','200','23','40','70',(4,2))):
    _l1(f'PESD{_m}1BA,115',col=dict(v=_v,lo=_lo,t=_t,hi=_hi,ir=_ir,u=_u,r=_r,c=_c,ipp=_ipp,w=_w,esd=_esd),clamp=[5,SURGE+', maxima','max',(1,_v1),(float(_ipp),_vm)],cj=(7,_f[0],_f[1],'1 MHz, 25 C, typical'))
sheet('Nexperia','C84276','PESD3V3S2UT, 11 April 2023',lcsc=True,package='SOT23N',net=lines('1 2','3',names={'1':'K1 (cathode of diode 1)','2':'K2 (cathode of diode 2)'}),what='3.3 V two-line common-anode ESD protection diode in SOT23',rows='''vrwm_V|4|//3.3|1|
vbr_V|4|5.2/5.6/6|1|5 mA
vbr_at_mA|4|/5/|1|
ir_uA|4|/0.7/2|1|3.3 V
rdif_1mA_ohm|4|//400|1|1 mA
cj_pF|4|/207/300|1|0 V, 1 MHz
ipp_A|3|//18|1|8/20 us
ppk_W|3|//330|1|8/20 us
esd_contact_kV|3|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|''',clamp=[4,SURGE+', maxima','max',(1,'7'),(18,'20')],cj=(5,1,0,'1 MHz, 25 C, typical'),gaps=_g)('PESD3V3S2UT,215')
sheet('Nexperia','C552486','PESD2CANFD24V-T, 11 August 2020',lcsc=True,package='SOT23N',net=lines('1 2','3','bidirectional',names={'1':'K1 (line 1)','2':'K2 (line 2)'}),what='24 V two-line bidirectional CAN FD bus protector',rows='''vrwm_V|4|//24|1|
vbr_V|4|25.5/30/35.5|1|10 mA
vbr_at_mA|4|/10/|1|
ir_uA|4|/1/50|1e-3|24 V
rdyn_ohm|4|/0.7/|1|TLP, 10 A
cj_pF|4|/5.2/6|1|2.5 V, 1 MHz
cj_at_V|4|/2.5/|1|
ipp_A|3|//2.6|1|8/20 us
esd_contact_kV|3|23//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//175|1|''',clamp=[4,SURGE+', typical at 1 A','typ',(1,'33')],tlp=(5,1,TLP+', typical'),gaps=dict(ppk_W='No pulse power rating.',cj_vs_vr='Fig. 4 draws it; not taken over.'),
    notes=['Pin 3 is the common cathode of the pin table; the graphic symbol and Fig. 3 show each line clamped both ways.'])('PESD2CANFD24V-TR')

# ProTek
sheet('ProTek Devices','C85364','05150.R16 4/16',lcsc=True,package='SOT236P',what='four-line 3.5 pF ESD and surge protector with supply clamp',net=rails('1 3 4 6','2','5',rail='REF'),rows='''vrwm_V|2|//5.0|1|
vbr_V|2|6.0//|1|1 mA, pin 5 to pin 2
vbr_at_mA|2|/{one}/|1|
ir_uA|2|//5|1|5 V
cj_pF|2|/3.5/5.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/2.5/4.0|1|I/O to I/O, 0 V, 1 MHz
ipp_A|2|//30|1|8/20 us, pin 5 to pin 2
ppk_W|2|//500|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//150|1|printed as operating temperature''',col=dict(one='1'),clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12.0'),(5,'15.0')],
    model=dict(page=5,low=dict(bv=200,cjo=3,rs=.31,m=.33,vj=.6,**{'is':1e-13}),high=dict(bv=200,cjo=3,rs=.31,m=.33,vj=.6,**{'is':1e-13}),zener=dict(bv=6.0,cjo=230,rs=.014,m=.33,vj=.6,ibv=1e-6,**{'is':1e-11}),r_io=0.,r_gnd=0.,l_io=0.,l_gnd=.7),
    gaps=_srvgap|dict(cj_vs_vr='The sheet has no capacitance figure.'))('SRV05-4-P-T7')


def curve(pdf,spec,k=1.):
    page,index,rank = spec[:3]
    fig = figvec.figures(str(pdf),page,tol=.006,crossing=True)[index]
    if 'limits' not in fig:
        raise ValueError(f'p. {page} figure {index}: {fig.get("error")}')
    return fig,rank


def capacitance(pdf,spec,scale=1.):
    if isinstance(spec[2],tuple):                       # read by eye from the rendered page
        return [list(q) for q in spec[2]]
    fig,rank = curve(pdf,spec)
    cs = figcurves.curves(fig,.2)
    if not cs:                                  # drawn with too few vertices for the curve finder
        cs = [t['points'] for t in fig['traces']]
    if not cs:
        raise ValueError(f'p. {spec[0]}: no curve')
    lift = lambda c:[(x,y*scale) for x,y in c]
    cs = sorted(cs,key=lambda c:-np.mean([y for _,y in c]))
    pts = lift(figcurves.thin(cs[rank],fig,most=30)[0] if len(cs[rank])>30 else cs[rank])
    out = []
    for x,y in pts:
        x = 0. if abs(x)<.02 else x
        if not out or x>out[-1][0]:
            out.append([sig(x),sig(y)])
    return out


def pulsed(pdf,spec):
    """Voltage at rising current from a transmission-line figure drawn as current over voltage, after any snapback."""
    page,index = spec[:2]
    if len(spec)>3:                                     # read by eye from the rendered page
        return [list(q) for q in spec[3]]
    fig = figvec.figures(str(pdf),page,tol=.006,crossing=True)[index]
    if 'limits' not in fig:
        raise ValueError(f'p. {page} figure {index}: {fig.get("error")}')
    cs = [t['points'] for t in fig['traces'] if np.ptp([x for x,_ in t['points']])>.5]   # as drawn: a curve that snaps back has two voltages per current
    if not cs:
        raise ValueError(f'p. {page} figure {index}: no curve')
    c = max(cs,key=lambda c:max(abs(y) for _,y in c))
    c = np.abs(np.array(c))
    top = c[:,1].max()
    levels = [i for i in (.5,1,2,3,4,5,6,8,10,12,14,16,18,20,24,28) if i<top*.98]
    out = []
    for i in levels:
        near = c[np.abs(c[:,1]-i)<max(.12*i,.15)]
        if len(near)<2:
            v = [a[0]+(b[0]-a[0])*(i-a[1])/(b[1]-a[1]) for a,b in zip(c,c[1:]) if (a[1]-i)*(b[1]-i)<=0 and a[1]!=b[1]]
            if not v:
                continue
            v = float(np.median(v))
        else:
            slope = np.polyfit(near[:,1],near[:,0],1) if np.ptp(near[:,1])>.05*i else (0,float(np.median(near[:,0])))
            v = float(np.polyval(slope,i))
        if out and v<out[-1][1]*.985:           # still snapping back
            out = []
        out.append([i,sig(v)])
    return out


def surge(pdf,spec):
    page,index = spec[:2]
    fig = figvec.figures(str(pdf),page,tol=.006,crossing=True)[index]
    c, = figcurves.curves(fig,.25)
    return [[sig(x),sig(y)] for x,y in c[::3]]


def breakdown(card,amps):
    n = card.get('n',1.)
    return card['bv']+VT*math.log(amps/card.get('ibv',1e-3))+card['rs']*amps


def printed_model(p,C,m,mpn):
    """Clamping voltage and line capacitance of the network of diodes whose parameters the sheet prints."""
    for part in ('low','high','zener'):
        for k,unit in (('bv','V'),('rs','ohm'),('cjo','pF')):
            p[f'model_{part}_{k}_{unit}'] = dict(typ=m[part][k],cond='SPICE model parameter',src='ds',loc=f"p. {m['page']} SPICE parameters")
    for k,unit in (('l_io','nH'),('l_gnd','nH')):
        if m[k]:
            p[f'model_{k}_{unit}'] = dict(typ=m[k],cond='SPICE model, lead inductance',src='ds',loc=f"p. {m['page']} SPICE parameters")
    top = C['vclamp_vs_ipp']['points'][-1][0]
    high = {'d':{k:v for k,v in m['high'].items() if k!='bv' and k!='cjo'}}
    pts = [[i,sig(spicediode.forward(high,i,27)+breakdown(m['zener'],i)+i*(m['r_io']+m['r_gnd']))] for i in (.1,.5,1,2,3,5,8,10) if i<=max(top,5)]
    C['vclamp_vs_ipp_model'] = dict(x='ipp_A',y='vclamp_V',points=pts,cond='line to GND, 27 C, lead inductance left out',method='model',src='ds',loc=f"p. {m['page']} SPICE parameters")
    line = lambda v:m['low']['cjo']*(1+v/m['low']['vj'])**-m['low']['m']+1/(1/m['high']['cjo']+1/m['zener']['cjo'])
    p['model_cj_pF'] = dict(typ=sig(line(0.),3),cond='line to GND, 0 V, supply pin open; from the printed CJ0 values',src='ds',loc=f"p. {m['page']} SPICE parameters",method='model')
    row = max((q for q in pts if q[0]<=5),key=lambda q:q[0])
    return f"The sheet prints a SPICE model (network and parameters). It clamps at {row[1]:.3g} V at {row[0]:g} A."


def can_model(C,path):
    """onsemi's NUP2105L subcircuit: each direction is a breakdown branch (RZ, a threshold source and a diode) in series with a forward diode."""
    body = path.read_text()
    get = lambda pat:float(re.search(pat,body)[1])
    rz,ibv,rbv = get(r'RZ 2 3 (\S+)'),get(r'IBV 0 6 (\S+)'),get(r'RBV 6 0 MDRBV (\S+)')
    fwd = {'d':dict(zip(('is','n','rs'),(get(r'MDD1 D IS=(\S+)'),1.,get(r'XTI=1 RS=(\S+)'))))}
    pts = []
    for i in (.01,.1,.5,1,2,4,8,16,20):
        soft = .5*VT*math.log(i/1e-3)               # MDD3 carries the current, its twin the 1 mA reference
        pts.append([i,sig(ibv*rbv+rz*i+soft+spicediode.forward(fwd,i))])
    C['vclamp_vs_ipp_model'] = dict(x='ipp_A',y='vclamp_V',points=pts,cond='line to GND, 25 C',method='model',src='model',loc='.SUBCKT nup2105l-tvs')
    return pts


def vishay(mpn,s,pdf):
    """The rows of the SMAJ and SMBJ tables."""
    v,two = VISHAY[s['series']],s['two']
    m = re.search(rf"\(\+\){re.escape(s['type'])}(?: \(5\))?\s+(\S+)\s+(\S+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)",text(pdf,2))
    if not m:
        raise ValueError(f"{s['type']} is not in the table")
    lo,hi,it,vwm,ir,ipp,vc,tc = map(float,m.groups()[2:])
    if two and s['type'].endswith('J5.0A'):
        if '7.25' not in text(pdf,2):
            raise ValueError('note 5')
        hi = 7.25
    if two and vwm<=10:
        ir *= 2
    E = 'p. 2 Electrical characteristics'
    row = lambda cond,loc=E,**k:dict(**k,cond=cond,src='ds',loc=loc)
    pulse = '10/1000 us pulse'
    p = dict(vrwm_V=row('',max=vwm),vbr_V=row(f'{it:g} mA, pulsed',min=lo,max=hi),vbr_at_mA=row('',typ=it),ir_uA=row(f'{vwm:g} V'+(', doubled as note 3 says for bidirectional types up to 10 V' if two and vwm<=10 else ''),max=ir),
        vclamp_V=row(pulse,max=vc),vclamp_at_A=row('rated peak pulse current',typ=ipp),ipp_A=row(pulse,max=ipp),vbr_tempco_pct_C=row('',max=tc))
    p |= declared(pdf,f"""ppk_W|1|//{v['watts']}|1|10/1000 us pulse
pd_W|1|//{v['pd']}|1|infinite heat sink, 50 C
tj_max_C|1|-55//150|1|
theta_ja_K_W|3|/{v['ja']}/|1|minimum recommended pad layout
theta_jl_K_W|3|/{v['jl']}/|1|junction to lead"""+('' if two else f"\nifsm_A|1|//{v['ifsm']}|1|8.3 ms half sine wave"+('\nvf_V|2|//3.5|1|25 A' if s['series']=='SMAJ' else '')))
    if 'vf_V' in p:
        p['vf_at_A'] = row('',typ=25.)
    C = dict(vclamp_vs_ipp=dict(x='ipp_A',y='vclamp_V',points=[[it/1e3,hi],[ipp,vc]],cond='maxima: VBR at its test current, VC at the rated peak pulse current (10/1000 us pulse)',method='table',src='ds',loc=E))
    fig = figvec.figures(str(pdf),4,tol=.006,crossing=True)[1]
    cs = sorted(figcurves.curves(fig,.25),key=lambda c:c[len(c)//2][1])
    name = 'p. 4 Fig. 4'
    unc = 'vector path read from the PDF, straight in log-log between the vertices, about 3 %'
    def read(c):
        c = [(math.log(x),math.log(y)) for x,y in c]
        if vwm<math.exp(c[0][0])*.96:
            return None
        return sig(math.exp(np.interp(math.log(vwm),*zip(*c))),3)
    gaps = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV='The sheet gives no ESD rating.',stock='No distributor listing looked up.')
    if s['series']=='SMAJ':
        c = read(cs[0 if two else 1])
        if c:
            p['cj_pF'] = dict(typ=c,cond=f'{vwm:g} V, 1 MHz',src='ds',loc=name,method='digitized',uncertainty=unc)
            p['cj_at_V'] = dict(typ=vwm,cond='',src='ds',loc=name)
        else:
            gaps['cj_pF'] = f'Fig. 4 starts at 6.2 V stand-off voltage, where it reads {cs[0 if two else 1][0][1]:.0f} pF; a {vwm:g} V part has more.'
        gaps['cj_vs_vr'] = 'Fig. 4 gives each type at its stand-off voltage only.'
    else:
        at = lambda c,x:float(np.interp(math.log(x),[math.log(q[0]) for q in c],[math.log(q[1]) for q in c]))
        cs = sorted(cs,key=lambda c:at(c,100.))         # at 100 V, from the bottom: both ways biased, one way biased, both ways at 0 V, one way at 0 V
        zero,biased = (cs[2],cs[0]) if two else (cs[3],cs[1])
        a,b = read(zero),read(biased)
        p['cj_pF'] = dict(typ=a,cond='0 V, 1 MHz',src='ds',loc=name,method='digitized',uncertainty=unc)
        C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=[[0.,a],[vwm,b]],cond='1 MHz, 25 C, typical; two points',method='digitized',src='ds',loc=name,uncertainty=unc)
    s = dict(s,package=v['package'],net=both() if two else one(k='K (cathode band)'),what=f"{vwm:g} V {v['watts']} W {'bi' if two else 'uni'}directional TVS diode in {v['package']}")
    return s,p,C,gaps,[]


def record(mpn,cache):
    s = PARTS[mpn]
    pdf = cache/('lcsc' if s.get('lcsc') else s['maker'].lower())/(s['file']+'.pdf')
    if 'series' in s:
        s,p,C,gaps,notes = vishay(mpn,s,pdf)
        url = 'https://www.vishay.com/docs/'+VISHAY[s['series']]['doc']
    else:
        col = s.get('col',{})
        fill = lambda x:re.sub(r'\{(\w+)\}',lambda m:str(col.get(m[1],m[0])),x)
        s = dict(s,what=fill(s['what']))
        p = declared(pdf,fill(s['rows'].strip()))
        if s.get('milli'):
            p['ir_uA'] = {**p['ir_uA'],'max':sig(p['ir_uA']['max']*1e3)}
        C,gaps,notes = {},{**s.get('gaps',{}),'stock':'No distributor listing looked up.'},list(s.get('notes',[]))
        url = (cache/'lcsc'/(s['file']+'.url')).read_text().strip() if s.get('lcsc') else {'ST':f"https://www.st.com/resource/en/datasheet/{s['file']}.pdf",
            'TI':f"https://www.ti.com/lit/ds/symlink/{s['file']}.pdf",'onsemi':f"https://www.onsemi.com/pdf/datasheet/{s['file']}-d.pdf"}[s['maker']]
        how = 'line vertices read from the PDF vectors, axes from the grid; '
        def table(key,spec):
            page,cond,slot,*pts = spec
            body = text(pdf,page)
            for _,v in pts:
                if not re.search(rf'(?<![\d.]){re.escape(v)}(?!\d|\.\d)',body):
                    raise ValueError(f'clamp: {v} is not printed on p. {page}')
            slot = {'{slot}':'typ','mixed':'max'}.get(slot,slot)
            pts = [[float(i),float(v)] for i,v in pts]
            C[key] = dict(x='ipp_A',y='vclamp_V',points=pts,cond=cond.replace('{slot}','typical'),method='table',src='ds',loc=f'p. {page} electrical characteristics')
            return page,slot,pts
        if 'clamp' in s:
            page,slot,pts = table('vclamp_vs_ipp',s['clamp'])
            for i,v in pts[:-1]:
                if i<=.01:                          # the breakdown voltage
                    continue
                p[f'vclamp_{i:g}A_V'.replace('.','p')] = {'typ' if s['clamp'][2]=='mixed' else slot:v,'cond':f'{i:g} A, '+C['vclamp_vs_ipp']['cond'].split(', maxima')[0].split(', typical')[0],'src':'ds','loc':f'p. {page} electrical characteristics'}
            i,v = pts[-1]
            p['vclamp_V'] = {slot:v,'cond':C['vclamp_vs_ipp']['cond'].split(', maxima')[0].split(', typical')[0].split('; the first')[0],'src':'ds','loc':f'p. {page} electrical characteristics'}
            p['vclamp_at_A'] = dict(typ=i,cond='',src='ds',loc=f'p. {page} electrical characteristics')
            if 'limit' in s:
                declared(pdf,f"vclamp_V|{page}|//{s['limit'][1]}|1|")
                p['vclamp_V']['max'] = float(s['limit'][1])
            if len(pts)==1 and not ({'tlp','surge'} & set(s)):
                b = p['vbr_V']
                v0 = b.get('typ') or (((b['min']+b['max'])/2) if {'min','max'}<=set(b) else b['min'])+float((s.get('start') or ('0',))[0])
                C['vclamp_vs_ipp']['points'] = [[p.get('vbr_at_mA',{}).get('typ',1.)/1e3,sig(v0)],*pts]
        if 'negative' in s:
            table('vclamp_negative_vs_ipp',s['negative'])
            C['vclamp_negative_vs_ipp']['cond'] += ', magnitudes'
        for key,spec in (('vclamp_vs_ipp',s.get('tlp')),('vclamp_negative_vs_ipp',s.get('tln')),('vclamp_vs_ipp',s.get('surge')),('vclamp_supply_vs_ipp',s.get('supplyfig'))):
            if not spec:
                continue
            pts = (surge if spec in (s.get('surge'),s.get('supplyfig')) else pulsed)(pdf,spec)
            new = dict(x='ipp_A',y='vclamp_V',points=pts,cond=spec[2]+(', magnitudes' if 'negative' in key else ''),method='digitized',src='ds',loc=f'p. {spec[0]} figure',uncertainty=('read by eye from the rendered page, ' if len(spec)>3 else how)+'current levels interpolated along the drawn line, about 0.2 V')
            old = C.get(key)
            if old and spec[2].split(',')[0]==old['cond'].split(',')[0]:
                for i,v in old['points']:
                    if pts[0][0]<=i<=pts[-1][0]:
                        got = float(np.interp(i,*zip(*pts)))
                        limit = 'maxima' in old['cond']
                        if got>v*1.02 if limit else abs(got/v-1)>.1:
                            notes.append(f"{key}: the figure reads {got:.3g} V at {i:g} A, the table {v:g} V{' at most' if limit else ''}. Both are kept.")
            C[key] = new
        if 'vclamp_V' not in p and 'vclamp_vs_ipp' in C:
            i,v = min(C['vclamp_vs_ipp']['points'],key=lambda q:abs(q[0]-5))
            p['vclamp_V'] = dict(typ=v,cond=C['vclamp_vs_ipp']['cond'],src='ds',loc=C['vclamp_vs_ipp']['loc'],method='digitized',note='Read from the figure; the table has no value.')
            p['vclamp_at_A'] = dict(typ=float(i),cond='',src='ds',loc=C['vclamp_vs_ipp']['loc'])
        for key,spec,unit in (('cj_vs_vr',s.get('cj'),'cj_pF'),('cj_line_line_vs_vr',s.get('cll'),'cj_line_line_pF')):
            if spec:
                pts = capacitance(pdf,spec,spec[4] if len(spec)>4 else 1.)
                C[key] = dict(x='vr_V',y=unit,points=pts,cond=spec[3],method='digitized',src='ds',loc=f'p. {spec[0]} figure',uncertainty='read by eye from the rendered page, about 1 % of full scale' if isinstance(spec[2],tuple) else how+'about 1 % of full scale')
                want,at = p.get(unit),p.get('cj_at_V',{}).get('typ',0.)
                if want and pts[0][0]<=at<=pts[-1][0]:
                    got = float(np.interp(at,*zip(*pts)))
                    if 'typ' in want and abs(got/want['typ']-1)>.15:
                        notes.append(f"{unit}: the figure reads {got:.3g} pF at {at:g} V, the table {want['typ']:g} pF typical. Both are kept.")
                    if 'max' in want and got>want['max']:
                        notes.append(f"{unit}: the figure reads {got:.3g} pF at {at:g} V, above the table maximum of {want['max']:g} pF.")
    date = lambda path:datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
    source = lambda i,kind,url,rev,path:dict(id=i,kind=kind,url=url,revision=rev,retrieved=date(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    sources,models = [source('ds','datasheet',url,s['revision'],pdf)],[]
    if 'model' in s:
        body = text(pdf,s['model']['page'])
        for part in ('low','high','zener'):
            for k in ('bv','rs'):
                if not re.search(rf"(?<![\d.]){re.escape(f'{s['model'][part][k]:g}')}",body):
                    raise ValueError(f"model {part} {k} is not printed on p. {s['model']['page']}")
        notes.append(printed_model(p,C,s['model'],mpn))
        models.append(dict(kind='spice',url=url,note=f"network and parameters printed on p. {s['model']['page']} of the data sheet; key values in params model_*, clamping voltage in vclamp_vs_ipp_model."))
    elif 'spice' in s:
        path = cache/'onsemi'/(s['spice']+'.lib')
        murl = f"https://www.onsemi.com/download/models/lib/{s['spice']}.lib"
        sources.append(source('model','model',murl,'onsemi PSpice library, .SUBCKT nup2105lt1, generated Apr 8, 10',path))
        pts = can_model(C,path)
        at = lambda i:float(np.interp(i,*zip(*pts)))
        table8 = dict(map(tuple,s['clamp'][3:]))
        notes.append('Maker\'s model against the table, typical: '+', '.join(f'{at(i):.3g} V against {v} V at {i:g} A' for i,v in table8.items())+f' (8/20 us). The model has no heating and more resistance than the TLP figure ({at(16):.3g} V against {np.interp(16,*zip(*C["vclamp_vs_ipp"]["points"])):.3g} V at 16 A).')
        models.append(dict(kind='spice',url=murl,note='.SUBCKT nup2105lt1 (pins 1 and 2 lines, 3 ground); clamping voltage evaluated in vclamp_vs_ipp_model; get the file from the maker. Not committed.'))
    else:
        gaps['spice_model'] = {'onsemi':'onsemi\'s model library path returned no file under this part\'s name.','TI':'No model was looked up: TI offers IBIS or S-parameter files for some of these parts on the product pages.'}.get(s['maker'],'None found.')
    net = s['net']
    pack = P[s['package']]
    if 'lands_mm' not in pack:
        gaps['lands_mm'] = pack['loc'][0].upper()+pack['loc'][1:]+'.'
    gaps = [dict(key=k,reason=v) for k,v in gaps.items() if k not in p and k not in C]
    clamp = p.get('vclamp_V')
    summary = f"{mpn}: {s['what']}; stand-off {p['vrwm_V']['max']:g} V"+(f", clamps at {clamp.get('typ',clamp.get('max')):g} V {'typical' if 'typ' in clamp else 'max'} at {p['vclamp_at_A']['typ']:g} A ({clamp['cond'].split(',')[0]})" if clamp else ', clamping voltage not given')+(f", {p['cj_pF'].get('typ',p['cj_pF'].get('max')):g} pF" if 'cj_pF' in p else '')+'.'
    return dict(schema='haslam.part/1',mpn=mpn,manufacturer=s['maker'],**{'class':'protection'},status='research record',summary=summary,family=f"{s['maker']} {s.get('series') or s['revision'].split(',')[0]}",variants=[],sources=sources,
        package={**{k:v for k,v in pack.items()},'pins':net['pins'],'src':'ds'},topology={k:net[k] for k in ('elements','lines','reference','supply') if k in net},params=p,curves=C,models=models,gaps=gaps,notes=notes)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'protection')
    a = a.parse_args(argv)
    a.out.mkdir(parents=True,exist_ok=True)
    bad = 0
    for mpn in PARTS if 'all' in a.part else a.part:
        try:
            rec = json.loads(json.dumps(record(mpn,a.cache)))
            problems = partlib.check(rec,a.out/partlib.filename(mpn))+[f'missing {k}' for k in partlib.missing(rec)]
        except (ValueError,IndexError) as e:
            problems = [f'{type(e).__name__} {e}']
        if problems:
            print(f'FAILED {mpn}: {problems}')
            bad += 1
            continue
        (a.out/partlib.filename(mpn)).write_text(json.dumps(rec,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
        print(rec['summary'])
        for n in rec['notes']:
            print('   -',n)
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
