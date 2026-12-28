# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for onsemi's bipolar transistors from the data sheet and onsemi's SPICE models.

    python partgen_bjt.py CACHE_DIR PART [PART ...] | all [--out records/bjt]

CACHE_DIR/onsemi holds `<file>.pdf` and `<model>.lib`. Nothing is downloaded and nothing from the cache is committed.

Table rows are declared per sheet (partgen_fet.declared: every number must be printed on its page). Curves come from the
vector figures (figvec.py), named by page and place on the page; curves in one figure are told apart by their order from
top to bottom at a declared current. Models are evaluated by spicebjt.py at the conditions of the figures.
Every value is a magnitude; `polarity` N or P carries the sign. Curve against table and model against curve are
written into the record.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import figauto
import figcurves
import junction
import figread
import figvec
import modelcheck
import _haslam  # noqa: F401
from haslam.parts import library as partlib
import spicebjt
import partgen_fet
from partgen_fet import declared
from partgen_vishay_diode import TAG,sig

lin,log,loose = (lambda a,b:('linear',a,b)),(lambda a,b:('log',a,b)),(lambda a,b:('log!',a,b))
SOT23 = dict(name='SOT-23-3 (TO-236-3, onsemi CASE 318)',body_mm=[2.9,1.3,1.0],pins={'1':'B','2':'E','3':'C'},
    lands_mm=[[1,-.95,.975,.56,.95],[2,.95,.975,.56,.95],[3,0,-.975,.56,.95]],
    loc='case outline 318 "Recommended mounting footprint": pads 0.56 x 0.95 mm, pitch 0.95, 2.90 mm over the pad rows. Body nominal',
    note='Top view, y down, origin at the pattern centre.')
SC88 = dict(name='SC-88 (SOT-363, SC-70-6, onsemi CASE 419B)',body_mm=[2.0,1.25,1.1],
    pins={'1':'E2 (emitter of transistor 2)','2':'B2 (base of transistor 2)','3':'C1 (collector of transistor 1)','4':'E1 (emitter of transistor 1)','5':'B1 (base of transistor 1)','6':'C2 (collector of transistor 2)'},
    lands_mm=[[n,x*.65,y*.92,.3,.66] for n,x,y in ((1,-1,1),(2,0,1),(3,1,1),(4,1,-1),(5,0,-1),(6,-1,-1))],
    loc='case outline 419B "Recommended mounting footprint": pads 0.30 x 0.66 mm, pitch 0.65, 2.50 mm over the pad rows. Body nominal, height maximum',
    note='Top view, y down, origin at the pattern centre. Two transistors: every rating and curve in this record is for one of them unless its condition says package.')
def to92(*pins):
    return dict(name='TO-92 (onsemi CASE 29)',body_mm=[5.2,4.19,5.33],pins=dict(zip('123',pins)),loc='case outline 29, body maxima',note='Through-hole; the sheet gives no hole pattern.')
TO220 = dict(name='TO-220-3 (onsemi CASE 221A)',body_mm=[10.1,4.45,15.75],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},loc='case outline 221A, body from its title; the height is the largest value of its E (14.48-15.75)',note='Through-hole; the sheet gives no hole pattern.')
EBC,CBE = to92('E','B','C'),to92('C','B','E')

# rows: key | page | min/typ/max | factor | condition; {name} takes the part's own entry in `parts`
SMALL = '''pd_W|1|//225|0.001|FR-5 board, TA 25 C; derate 1.8 mW/C
tj_max_C|1|{tlo}//150|1|junction and storage
theta_ja_K_W|1|//{ja}|1|FR-5 board
theta_ja_alumina_K_W|1|//417|1|alumina substrate
'''
LEADED = '''pd_W|1|//625|0.001|TA 25 C; derate 5.0 mW/C
pd_case_W|1|//1.5|1|TC 25 C; derate 12 mW/C
tj_max_C|1|-55//150|1|operating and storage
theta_ja_K_W|1|//200|1|junction to ambient
'''
def limits(vceo,vcbo,vebo,ic,peak=None,peak_note='peak'):
    return f'''vceo_max_V|1|//{vceo}|1|collector to emitter, base open
vcbo_max_V|1|//{vcbo}|1|collector to base
vebo_max_V|1|//{vebo}|1|emitter to base
ic_max_A|1|//{ic}|0.001|continuous
'''+(f'icm_A|1|//{peak}|0.001|{peak_note}\n' if peak else '')
def switching(page,td,tr,ts,tf,on,off,slot='max'):
    """The sheets test delay and rise from a reverse base bias (`on`: only IB1 exists), storage and fall with both base currents (`off`)."""
    f = '//%s' if slot=='max' else '/%s/'
    return '\n'.join(f'{k}_time_ns|{page}|{f%v}|1|{c}' for k,v,c in (('delay',td,on),('rise',tr,on),('storage',ts,off),('fall',tf,off)))
T3904 = '''hfe_ratio|2|{h}|1|IC 10 mA, VCE 1.0 V
hfe_0A1m_ratio|2|{h01}|1|IC 0.1 mA, VCE 1.0 V
hfe_1mA_ratio|2|{h1}|1|IC 1.0 mA, VCE 1.0 V
hfe_50mA_ratio|2|{h50}|1|IC 50 mA, VCE 1.0 V
hfe_100mA_ratio|2|{h100}|1|IC 100 mA, VCE 1.0 V
vce_sat_V|2|//{vs}|1|IC 10 mA, IB 1.0 mA
vce_sat_50mA_V|2|//{vs50}|1|IC 50 mA, IB 5.0 mA
vbe_sat_V|2|0.65//0.85|1|IC 10 mA, IB 1.0 mA
vbe_sat_50mA_V|2|//0.95|1|IC 50 mA, IB 5.0 mA
ft_MHz|2|{ft}//|1|IC 10 mA, VCE 20 V, f 100 MHz
cob_pF|2|//{cob}|1|VCB 5.0 V, IE 0, 1 MHz
cib_pF|2|//{cib}|1|VEB 0.5 V, IC 0, 1 MHz
icex_nA|2|//50|1|VCE 30 V, VEB 3.0 V
'''
S3904 = lambda off='VBE before the pulse -0.5 V':('VCC 3.0 V, IC 10 mA, IB1 1.0 mA, '+off,'VCC 3.0 V, IC 10 mA, IB1 = IB2 = 1.0 mA')
UNSIGNED = 'VBE before the pulse printed as 0.5 V, without the minus of the test circuit'
S2222 = lambda off:('VCC 30 V, IC 150 mA, IB1 15 mA, '+off,'VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA')
T2222 = '''hfe_ratio|2|100//300|1|IC 150 mA, VCE 10 V, pulsed
hfe_0A1m_ratio|2|35//|1|IC 0.1 mA, VCE 10 V
hfe_1mA_ratio|2|50//|1|IC 1.0 mA, VCE 10 V
hfe_10mA_ratio|2|75//|1|IC 10 mA, VCE 10 V
hfe_150mA_1V_ratio|2|50//|1|IC 150 mA, VCE 1.0 V, pulsed
hfe_500mA_ratio|2|{h500}//|1|IC 500 mA, VCE 10 V, pulsed
vce_sat_V|2|//{vs}|1|IC 150 mA, IB 15 mA, pulsed
vce_sat_500mA_V|2|//{vs5}|1|IC 500 mA, IB 50 mA, pulsed
vbe_sat_V|2|{vb}|1|IC 150 mA, IB 15 mA, pulsed
vbe_sat_500mA_V|2|//{vb5}|1|IC 500 mA, IB 50 mA, pulsed
ft_MHz|2|{ft}//|1|IC 20 mA, VCE 20 V, f 100 MHz
cob_pF|2|//8.0|1|VCB 10 V, IE 0, 1 MHz
cib_pF|2|//{cib}|1|VEB 0.5 V, IC 0, 1 MHz
icbo_uA|2|//0.01|1|VCB {vcb} V, 25 C
'''
def bc(page,on='580/660/700',on10='//770',mv='0.001',vs='0.25',vs100='0.6',spread='{h}'):       # BC846 to BC860 and their duals
    return f'''hfe_ratio|{page}|{spread}|1|IC 2.0 mA, VCE 5.0 V
hfe_10uA_ratio|{page}|/{{h0}}/|1|IC 10 uA, VCE 5.0 V
vce_sat_V|{page}|//{vs}|1|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|{page}|//{vs100}|1|IC 100 mA, IB 5.0 mA
vbe_sat_V|{page}|/0.7/|1|IC 10 mA, IB 0.5 mA
vbe_sat_100mA_V|{page}|/0.9/|1|IC 100 mA, IB 5.0 mA
vbe_on_V|{page}|{on}|{mv}|IC 2.0 mA, VCE 5.0 V
vbe_on_10mA_V|{page}|{on10}|{mv}|IC 10 mA, VCE 5.0 V
ft_MHz|{page}|100//|1|IC 10 mA, VCE 5.0 V, f 100 MHz
cob_pF|{page}|//4.5|1|VCB 10 V, 1 MHz
icbo_nA|{page}|//15|1|VCB 30 V, 25 C
icbo_150C_uA|{page}|//{'5.0' if on[0]=='5' else '4.0'}|1|VCB 30 V, 150 C
'''
T817 = '''hfe_ratio|2|{h}|1|IC 100 mA, VCE 1.0 V
hfe_500mA_ratio|2|40//|1|IC 500 mA, VCE 1.0 V
vce_sat_V|2|//0.7|1|IC 500 mA, IB 50 mA
vbe_on_V|2|//1.2|1|IC 500 mA, VCE 1.0 V
ft_MHz|2|100//|1|IC 10 mA, VCE 5.0 V, f 100 MHz
cob_pF|2|/10/|1|VCB 10 V, 1 MHz
icbo_nA|2|//100|1|VCB 20 V, 25 C
icbo_150C_uA|2|//5.0|1|VCB 20 V, 150 C
'''

# figures: quantity, page, place, condition, names top to bottom at `at`, at, axis ends, options.
# hFE and VCE(sat) fall in the order hot, 25 C, cold unless said; VBE rises.
def fig(what,page,place,cond,at=None,ends=None,names=None,x=1e-3,start=None,wide=None,label=None,y=1,swap=False,guide=None,chained=False,**how):
    base = {'hfe':'hfe_vs_ic','norm':'hfe_normalized_vs_ic','vces':'vce_sat_vs_ic','vbes':'vbe_sat_vs_ic','vbeon':'vbe_on_vs_ic','ft':'ft_vs_ic'}.get(what)
    if names is None:
        names = {'ft':['ft_vs_ic'],'cap':['cib_vs_veb','cob_vs_vcb']}.get(what) or [base+t for t in (('_m55C','','_150C') if what[:3]=='vbe' else ('_150C','','_m55C'))]
    return dict(what=what,page=page,place=place,cond=cond,names=names,at=at,ends=ends,x=1 if what=='cap' else x,start=start,wide=wide,label=label,y=y,swap=swap,guide=guide,chained=chained,how=how)
def on(base,*temps):
    return [base+t if t is not None else None for t in temps]
ON3 = ['vbe_sat_vs_ic','vbe_on_vs_ic','vce_sat_vs_ic']
SAT,ONV = 'IC/IB 10','VCE {} V'.format
def sheet3904(hfe_ends,ft,sat_top,ft_v,**k):
    return [fig('hfe',5,0,ONV(1),2,hfe_ends),fig('vces',6,0,SAT,.1,x=1,ends=(log(.001,1),lin(0,sat_top))),fig('vbes',6,1,SAT,.01,x=1),fig('vbeon',6,2,ONV(1),.01,x=1),
        fig('ft',6,ft,f'VCE {ft_v} V',ends=(log(.1,1000),log(10,1000))),fig('cap',3,0,'1 MHz',ends=(log(.1,40),log(1,10)),**k)]
def sheet817(first,cap_ends):
    a = first
    return [fig('hfe',a,0,ONV(1),.003,x=1),fig('vces',a,1,SAT,.1,x=1),fig('vbes',a,2,SAT,.01,(log(1e-4,1),lin(.2,1.1)),x=1),fig('vbeon',a,3,ONV(5),.01,x=1),
        fig('ft',a,4,'VCE 1 V',ends=(log(.1,1000),log(10,1000))),fig('cap',a+1,2,'',ends=cap_ends)]
def sheet846(first,cap,ft,v):
    a = first
    return [fig('hfe',a,1,ONV(5),.003,x=1),fig('vces',a,2,'IC/IB 20',.05,x=1),fig('vbes',a,3,'IC/IB 20',.01,x=1),fig('vbeon',a,4,ONV(5),.01,x=1),fig('cap',a+1,2,'',ends=cap),fig('ft',a+1,3,f'VCE {v} V',ends=ft)]
FT10,CAP47 = (log(.5,50),log(20,400)),(log(.388,41.3),log(.986,9.87))
CAP56 = (log(.101,99.6),loose(2.31,40.7))
CAP46,FT5 = (log(.101,99.6),log(2,40.6)),(log(.0964,1040),log(10.5,1020))
HOT = lambda lo,hi:[(fig('norm',lo,0,'VCE 10 V',ends=(log(.2,200),log(.2,2)),names=['hfe_normalized_vs_ic']),fig('vbes',lo,1,'IC/IB 10; VBE(on) at VCE 10 V',5,(log(.1,100),lin(0,hi)),ON3),
    fig('cap',lo,4,'',ends=CAP47),fig('ft',lo,5,'VCE 10 V',ends=FT10))][0]
def sheet856(page,top=-1,cap=None):
    return [fig('norm',page,0,'VCE 5 V',ends=(log(.0995,1020),log(.105,10.2)),names=['hfe_normalized_vs_ic']),fig('vbes',page,1,'IC/IB 10; VBE(on) at VCE 5 V',5,(log(.2,200),lin(0,top)),ON3),
        fig('cap',page,4,'',ends=cap or CAP56,wide=None if cap else 'the lower end of the axis is drawn off its scale (labelled 2.0, by the grid 2.3): about +/- 5 %'),fig('ft',page,5,'VCE 5 V',ends=FT5)]
def dual846(a):
    return [fig('hfe',a,0,ONV(5),.003,x=1),fig('vces',a,3,'IC/IB 20',.05,x=1,ends=(log(1e-4,.1),lin(0,.3))),fig('vbes',a,5,'IC/IB 20',.01,x=1),fig('vbeon',a+1,0,ONV(5),.01,(log(1e-4,.1),lin(0,1) if a==7 else lin(.2,1.2)),x=1),
        fig('ft',a+1,1,'VCE 10 V',ends=(log(.1,100),log(10,1000))),fig('cap',a+1,2,'',ends=(log(.1,100),log(1,10)))]
def leaded(gain,hot,onpage,cap,extra=(),**k):
    n = 'hfe_normalized_vs_ic'
    return [fig('norm',gain,0,'VCE 1 V',.5,names=on(n,'_125C','','_m55C'),ends=(log(.1,200),log(.1,2))),fig('vbes',onpage,2,'IC/IB 10; VBE(on) at VCE 1 V',50,hot,ON3,**k),fig('cap',cap,0,'1 MHz',ends=(log(.1,40),log(1,10))),*extra]
def grade(names,h,h0,**k):
    return {n:dict(h=h[g],h0=h0[g],**k) for n,g in names}
A846,A856 = dict(A='110/180/220',B='200/290/450',C='420/520/800'),dict(A='125/180/250',B='220/290/475',C='420/520/800')
H0 = dict(A='90',B='150',C='270')
OBSOLETE = 'onsemi marks this data sheet obsolete. Another maker\'s part of the same type number has its own limits.'
NORMAL = 'The gain figure is normalized: multiply hfe_normalized_vs_ic by the gain at its reference current.'
GAIN = 'The sheet draws the gain normalized to its value at a reference current only (hfe_normalized_vs_ic).'

NO_LANDS = 'The sheet draws no pad layout.'
JSCJ23 = dict(name='SOT-23 (JSCJ)',body_mm=[2.9,1.3,1.0],pins={'1':'B','2':'E','3':'C'},lands_mm=[[1,-.95,1.01,.6,.8],[2,.95,1.01,.6,.8],[3,0,-1.01,.6,.8]],
    loc='p. 3 "SOT-23 Suggested Pad Layout": pads 0.6 x 0.8 mm, 1.9 mm apart, 2.02 mm between the rows. Body middles',note='Top view, y down, origin at the pattern centre.')
JSCJ = '''vceo_max_V|1|//25|1|collector to emitter, base open
vcbo_max_V|1|//40|1|collector to base
vebo_max_V|1|//5|1|emitter to base
ic_max_A|1|//{ic}|{k}|continuous
pd_W|1|//300|0.001|TA 25 C
tj_max_C|1|-55//150|1|junction and storage
theta_ja_K_W|1|//417|1|junction to ambient
hfe_ratio|1|120//400|1|IC {i1} mA, VCE 1 V
hfe_{i2}mA_ratio|1|{h2}//|1|IC {i2} mA, VCE 1 V
vce_sat_V|1|//{vs}|1|IC {i2} mA, IB {ib} mA
vbe_sat_V|1|//1.2|1|IC {i2} mA, IB {ib} mA
ft_MHz|1|{ft}|1|{ftc}
icbo_nA|1|//0.1|1000|VCB 40 V
iebo_nA|1|//0.1|1000|VEB 5 V
'''
NOSW = dict(storage_time_ns='The sheet gives no switching times.',fall_time_ns='The sheet gives no switching times.',cob_pF='Not in the table; typical curve in cob_vs_vcb.',cib_pF='Not in the table; typical curve in cib_vs_veb.')
RANKS = 'Sold in gain ranks at the current of hfe_ratio: L 120-200, H 200-350, J 300-400, as printed. The MPN here is the type number; the order code adds the rank.'
def jscj(ic,ends,lift,temp='_100C'):
    n = lambda b:on(b,temp,'')
    e = (lambda *q:q) if ends else (lambda *q:None)
    return [fig('hfe',2,1,ONV(1),3,e(log(1,ic),log(10,1000)),n('hfe_vs_ic'),label='h_FE - I_C'),fig('vces',2,2,SAT,200,e(log(1,ic),log(1,1000)),n('vce_sat_vs_ic'),y=1e-3,label='V_CEsat - I_C'),
        fig('vbes',2,3,SAT,10,e(log(1,ic),lin(.2,1.2)),on('vbe_sat_vs_ic','',temp),label='V_BEsat - I_C'),
        fig('vbeon',2,4,ONV(1),.6,e(lin(.2,1.2),log(1,ic)),n('vbe_on_vs_ic'),swap=True,label='I_C - V_BE'),fig('cap',2,5,'1 MHz',.5,e(log(.1,20),log(1,200)),label='C_ob / C_ib - V_CB / V_EB',**lift)]

SHEETS = [
dict(file='mmbt3904lt1',revision='MMBT3904LT1/D, Rev. 15',package=SOT23,what='40 V 200 mA NPN switching transistor in SOT-23',
  rows=limits('40','60','6.0','200','900')+SMALL+T3904+switching(2,'35','35','200','50',*S3904()),
  figs=sheet3904((log(.1,1000),log(1,1000)),4,.8,1),
  parts={'MMBT3904LT1G':dict(tlo='-55',ja='556',h='100//300',h01='40//',h1='70//',h50='60//',h100='30//',vs='0.2',vs50='0.3',ft='300',cob='4.0',cib='8.0',model='mmbt3904lt1')}),
dict(file='mmbt3906lt1',revision='MMBT3906LT1/D, September 2026, Rev. 15',package=SOT23,what='40 V 200 mA PNP switching transistor in SOT-23',polarity='P',
  rows=limits('40','40','5.0','200','800')+SMALL+T3904+switching(2,'35','35','225','75',*S3904('VBE before the pulse 0.5 V (reverse)')),
  figs=sheet3904((log(1,1000),log(10,1000)),3,.5,2,crossing=True),
  parts={'MMBT3906LT1G':dict(tlo='-65',ja='556',h='100//300',h01='60//',h1='80//',h50='60//',h100='30//',vs='0.25',vs50='0.4',ft='250',cob='4.5',cib='10',model='mmbt3906lt1')}),
dict(file='mmbt2222lt1',revision='MMBT2222LT1/D, September 2026, Rev. 13',package=SOT23,what='{vceo} V 600 mA NPN switching transistor in SOT-23',
  rows=limits('{vceo}','{vcbo}','{vebo}','600','1100')+SMALL+T2222+'{sw}',
  figs=[fig('hfe',3,0,ONV(10),.15,(log(.1,1000),log(10,1000)),['hfe_vs_ic_125C','hfe_vs_ic_1V_125C','hfe_vs_ic','hfe_vs_ic_1V','hfe_vs_ic_m55C','hfe_vs_ic_1V_m55C'],crossing=True),
    fig('vces',5,2,SAT,.0015,x=1,names=on('vce_sat_vs_ic','_m55C','','_150C')),fig('vbes',5,3,SAT,.01,x=1),fig('vbeon',5,4,ONV(1),.01,x=1),
    fig('ft',5,1,'VCE 20 V',ends=(log(1,100),log(50,500))),fig('cap',5,0,'',ends=(log(.1,50),log(2,30)))],
  parts={'MMBT2222LT1G':dict(tlo='-55',ja='556',vceo='30',vcbo='60',vebo='5.0',h500='30',vs='0.4',vs5='1.6',vb='//1.3',vb5='2.6',ft='250',cib='30',vcb='50',sw=''),
    'MMBT2222ALT1G':dict(tlo='-55',ja='556',vceo='40',vcbo='75',vebo='6.0',h500='40',vs='0.3',vs5='1.0',vb='0.6//1.2',vb5='2.0',ft='300',cib='25',vcb='60',model='mmbt2222alt1',
      sw=switching(3,'10','25','225','60',*S2222('VBE(off) -0.5 V')))},
  gaps={'storage_time_ns':'The switching table is for the MMBT2222A only.','fall_time_ns':'The switching table is for the MMBT2222A only.'}),
dict(file='mmbt2907alt1',revision='MMBT2907ALT1/D, November 2026, Rev. 17',package=SOT23,polarity='P',what='60 V 600 mA PNP switching transistor in SOT-23',
  rows=limits('60','60','5.0','600','1200')+SMALL+'''hfe_ratio|2|100//300|1|IC 150 mA, VCE 10 V
hfe_0A1m_ratio|2|75//|1|IC 0.1 mA, VCE 10 V
hfe_10mA_ratio|2|100//|1|IC 10 mA, VCE 10 V
hfe_500mA_ratio|2|50//|1|IC 500 mA, VCE 10 V, pulsed
vce_sat_V|2|//0.4|1|IC 150 mA, IB 15 mA, pulsed
vce_sat_500mA_V|2|//1.6|1|IC 500 mA, IB 50 mA, pulsed
vbe_sat_V|2|//1.3|1|IC 150 mA, IB 15 mA, pulsed
vbe_sat_500mA_V|2|//2.6|1|IC 500 mA, IB 50 mA, pulsed
ft_MHz|2|200//|1|IC 50 mA, VCE 20 V, f 100 MHz
cob_pF|2|//8.0|1|VCB 10 V, IE 0, 1 MHz
cib_pF|2|//30|1|VEB 2.0 V, IC 0, 1 MHz
icbo_uA|2|//0.010|1|VCB 50 V, 25 C
icbo_125C_uA|2|//10|1|VCB 50 V, 125 C
'''+switching(2,'10','40','80','30','VCC 30 V, IC 150 mA, IB1 15 mA','VCC 6.0 V, IC 150 mA, IB1 = IB2 = 15 mA'),
  figs=[fig('hfe',3,0,ONV(10),2,(log(1,1000),log(10,1000))),fig('vces',4,4,SAT,.1,x=1),fig('vbes',4,5,SAT,.01,x=1),fig('vbeon',5,0,ONV(1),.01,x=1),
    fig('ft',4,3,'VCE 20 V',ends=(log(1,1000),log(20,400))),fig('cap',4,2,'',ends=(log(.1,30),log(2,30)))],
  parts={'MMBT2907ALT1G':dict(tlo='-55',ja='556',model='mmbt2907alt1')}),
dict(file='mmbt4401lt1',revision='MMBT4401LT1/D, September 2026, Rev. 13',package=SOT23,what='40 V 600 mA NPN switching transistor in SOT-23',
  rows=limits('40','60','6.0','600','900')+SMALL+'''hfe_ratio|2|100//300|1|IC 150 mA, VCE 1.0 V, pulsed
hfe_0A1m_ratio|2|20//|1|IC 0.1 mA, VCE 1.0 V
hfe_1mA_ratio|2|40//|1|IC 1.0 mA, VCE 1.0 V
hfe_10mA_ratio|2|80//|1|IC 10 mA, VCE 1.0 V
hfe_500mA_ratio|2|40//|1|IC 500 mA, VCE 2.0 V, pulsed
vce_sat_V|2|//0.4|1|IC 150 mA, IB 15 mA, pulsed
vce_sat_500mA_V|2|//0.75|1|IC 500 mA, IB 50 mA, pulsed
vbe_sat_V|2|0.75//0.95|1|IC 150 mA, IB 15 mA, pulsed
vbe_sat_500mA_V|2|//1.2|1|IC 500 mA, IB 50 mA, pulsed
ft_MHz|2|250//|1|IC 20 mA, VCE 10 V, f 100 MHz
cob_pF|2|//6.5|1|collector to base, VCB 5.0 V, 1 MHz
cib_pF|2|//30|1|emitter to base, VEB 0.5 V, 1 MHz
icex_uA|2|//0.1|1|VCE 35 V, VEB 0.4 V
'''+switching(2,'15','20','225','30',*S2222('VEB before the pulse 2.0 V')),
  figs=[fig('hfe',5,0,ONV(2),.05,(log(.01,1),lin(0,500)),[None,'hfe_vs_ic_150C',None,None,'hfe_vs_ic',None,None,'hfe_vs_ic_m55C'],x=1),fig('vces',5,2,SAT,.1,x=1),
    fig('vbes',6,0,SAT,.01,(log(1e-4,1),lin(.3,1.1)),x=1),fig('vbeon',6,1,ONV(2),.01,(log(1e-4,1),lin(.3,1)),x=1),fig('ft',6,5,'VCE 1 V',ends=(log(.1,1000),log(10,1000))),
    fig('cap',6,2,'',names=['cib_vs_veb'],ends=(lin(0,6),lin(9,21))),fig('cap',6,3,'',names=['cob_vs_vcb'],ends=(lin(0,50),lin(1.5,8.5)))],
  parts={'MMBT4401LT1G':dict(tlo='-55',ja='556',model='mmbt4401lt1')}),
dict(file='mmbt4403lt1',revision='MMBT4403LT1/D, November 2026, Rev. 15',package=SOT23,polarity='P',what='40 V 600 mA PNP switching transistor in SOT-23',
  rows=limits('40','40','5.0','600','900')+SMALL+'''hfe_ratio|2|100//300|1|IC 150 mA, VCE 2.0 V, pulsed
hfe_0A1m_ratio|2|30//|1|IC 0.1 mA, VCE 1.0 V
hfe_1mA_ratio|2|60//|1|IC 1.0 mA, VCE 1.0 V
hfe_10mA_ratio|2|100//|1|IC 10 mA, VCE 1.0 V
hfe_500mA_ratio|2|20//|1|IC 500 mA, VCE 2.0 V, pulsed
vce_sat_V|2|//0.4|1|IC 150 mA, IB 15 mA, pulsed
vce_sat_500mA_V|2|//0.75|1|IC 500 mA, IB 50 mA, pulsed
vbe_sat_V|2|0.75//0.95|1|IC 150 mA, IB 15 mA, pulsed
vbe_sat_500mA_V|2|//1.3|1|IC 500 mA, IB 50 mA, pulsed
ft_MHz|2|200//|1|IC 20 mA, VCE 10 V, f 100 MHz
cob_pF|2|//8.5|1|collector to base, VCB 10 V, 1 MHz
cib_pF|2|//30|1|emitter to base, VBE 0.5 V, 1 MHz
icex_uA|2|//0.1|1|VCE 35 V, VEB 0.4 V
'''+switching(2,'15','20','225','30',*S2222('VEB before the pulse 2.0 V')),
  figs=[fig('hfe',5,0,ONV(2),.001,(log(1e-4,1),lin(50,450)),[None,'hfe_vs_ic_150C',None,None,'hfe_vs_ic',None,None,'hfe_vs_ic_m55C'],x=1),fig('vces',5,2,SAT,.1,x=1),
    fig('vbes',6,0,SAT,.01,(log(1e-4,1),lin(.3,1.1)),x=1),fig('vbeon',6,1,ONV(2),.01,(log(1e-4,1),lin(.2,1)),x=1),fig('ft',6,5,'VCE 1 V',ends=(log(.1,1000),log(10,1000))),
    fig('cap',6,2,'',names=['cib_vs_veb'],ends=(lin(0,6),lin(10,40))),fig('cap',6,3,'',names=['cob_vs_vcb'],ends=(lin(0,40),lin(3,15)))],
  parts={'MMBT4403LT1G':dict(tlo='-55',ja='556',model='mmbt4403lt1')}),
dict(file='mmbt5550lt1',revision='MMBT5550LT1/D, September 2026, Rev. 15',package=SOT23,what='{vceo} V 600 mA NPN high-voltage transistor in SOT-23',
  rows=limits('{vceo}','{vcbo}','6.0','600')+SMALL+'''hfe_ratio|2|{h}//250|1|IC 10 mA, VCE 5.0 V
hfe_1mA_ratio|2|{h}//|1|IC 1.0 mA, VCE 5.0 V
hfe_50mA_ratio|2|{h50}//|1|IC 50 mA, VCE 5.0 V
vce_sat_V|2|//0.15|1|IC 10 mA, IB 1.0 mA
vce_sat_50mA_V|2|//{vs50}|1|IC 50 mA, IB 5.0 mA
vbe_sat_V|2|//1.0|1|IC 10 mA, IB 1.0 mA
vbe_sat_50mA_V|2|//{vb50}|1|IC 50 mA, IB 5.0 mA
icbo_nA|2|//{icbo}|1|VCB {vcb} V, 25 C''',
  figs=[fig('hfe',3,0,ONV(1),.15,(log(.1,100),log(5,500)),on('hfe_vs_ic','_125C','','_m55C')),fig('vces',3,3,SAT,.01,x=1,ends=(log(1e-4,.1),lin(0,.3))),fig('vbes',4,0,SAT,.01,x=1,ends=(log(1e-4,.1),lin(.2,1.1))),
    fig('vbeon',4,1,ONV(10),.01,x=1),fig('ft',5,0,'VCE 1 V',ends=(log(.1,1000),log(1,1000))),fig('cap',4,3,'',ends=(log(.2,20),log(1,100)))],
  gaps={k:'Not in the table; the typical curve is in '+c+'.' for k,c in (('ft_MHz','ft_vs_ic'),('cob_pF','cob_vs_vcb'),('cib_pF','cib_vs_veb'))}|{k:'No storage or fall time is specified; the sheet has only a typical figure at VCC 120 V.' for k in ('storage_time_ns','fall_time_ns')},
  parts={'MMBT5550LT1G':dict(tlo='-55',ja='556',vceo='140',vcbo='160',h='60',h50='20',vs50='0.25',vb50='1.2',icbo='100',vcb='100'),
    'MMBT5551LT1G':dict(tlo='-55',ja='556',vceo='160',vcbo='180',h='80',h50='30',vs50='0.20',vb50='1.0',icbo='50',vcb='120',model='mmbt5551lt1')}),
dict(file='mmbt5401lt1',revision='MMBT5401LT1/D, November 2026, Rev. 16',package=SOT23,polarity='P',what='150 V 500 mA PNP high-voltage transistor in SOT-23',
  rows=limits('150','160','5.0','500')+SMALL+'''hfe_ratio|2|60//240|1|IC 10 mA, VCE 5.0 V
hfe_1mA_ratio|2|50//|1|IC 1.0 mA, VCE 5.0 V
hfe_50mA_ratio|2|50//|1|IC 50 mA, VCE 5.0 V
vce_sat_V|2|//0.2|1|IC 10 mA, IB 1.0 mA
vce_sat_50mA_V|2|//0.5|1|IC 50 mA, IB 5.0 mA
vbe_sat_V|2|//1.0|1|IC 10 mA, IB 1.0 mA
ft_MHz|2|100//300|1|IC 10 mA, VCE 10 V, f 100 MHz
cob_pF|2|//6.0|1|VCB 10 V, IE 0, 1 MHz
icbo_nA|2|//50|1|VCB 120 V, 25 C''',
  figs=[fig('hfe',3,0,ONV(5),.12,(log(.1,100),log(20,200)),['hfe_vs_ic_125C','hfe_vs_ic_1V_125C','hfe_vs_ic','hfe_vs_ic_1V','hfe_vs_ic_m55C','hfe_vs_ic_1V_m55C']),fig('vces',4,0,SAT,.01,x=1),fig('vbes',4,1,SAT,.01,x=1),
    fig('vbeon',4,2,ONV(10),.01,x=1),fig('ft',5,2,'VCE 1 V'),fig('cap',4,4,'',ends=(log(.2,20),log(1,100)))],
  gaps={'cib_pF':'Not in the table; the typical curve is in cib_vs_veb.'}|{k:'No storage or fall time is specified; the sheet has only typical figures at VCC 120 V.' for k in ('storage_time_ns','fall_time_ns')},
  parts={'MMBT5401LT1G':dict(tlo='-55',ja='556',model='mmbt5401lt1')}),
*[dict(file='bc817-16lt1',revision='BC817-16LT1/D, Rev. 19',package=SOT23,what='45 V 500 mA NPN transistor in SOT-23, gain group -'+g,
  rows=limits('45','50','5.0','500')+SMALL+T817+switching(2,'85','30','1000','300','VCC 3.0 V, IC 10 mA, VBE printed as 0.5 V; no base current printed','VCC 3.0 V, IC 10 mA, IB1 = IB2 = 1 mA','typ'),figs=sheet817(p,(log(.1,100),log(1,100))),
  gaps={'cib_pF':'Not in the table; the typical curve is in cib_vs_veb.'},
  parts={f'BC817-{g}LT1G':dict(tlo='-65',ja='556',h=h,**m)}) for g,p,h,m in (('16',3,'100//250',{}),('25',5,'160//400',dict(model='bc817-25lt1')),('40',7,'250//600',{}))],
*[dict(file='bc807-16lt1',revision='BC807-16LT1/D, November 2026, Rev. 18',package=SOT23,polarity='P',what='45 V 500 mA PNP transistor in SOT-23, gain group -'+g,
  rows=limits('45','50','6.0','500')+SMALL+T817,figs=sheet817(p,(log(.1,100),log(1,100))),
  gaps={'cib_pF':'Not in the table; the typical curve is in cib_vs_veb.'}|{k:'The sheet gives no switching times.' for k in ('storage_time_ns','fall_time_ns')},
  parts={f'BC807-{g}LT1G':dict(tlo='-55',ja='436',h=h)}) for g,p,h in (('16',4,'100//250'),('25',6,'160//400'),('40',8,'250//600'))],
]
NO_TIMES = {k:'The sheet gives no switching times.' for k in ('storage_time_ns','fall_time_ns')}
NO_CIB = {'cib_pF':'Not in the table; the typical curve is in cib_vs_veb.'}
V84 = {'6':dict(vceo='65',vcbo='80',vebo='6.0'),'7':dict(vceo='45',vcbo='50',vebo='6.0'),'8':dict(vceo='30',vcbo='30',vebo='5.0'),'9':dict(vceo='30',vcbo='30',vebo='5.0'),'0':dict(vceo='45',vcbo='50',vebo='6.0')}
SHEETS += [dict(file='bc846alt1',revision='BC846ALT1/D, September 2026, Rev. 21',package=SOT23,what='{vceo} V 100 mA NPN transistor in SOT-23, gain group '+g,rows=limits('{vceo}','{vcbo}','{vebo}','100')+SMALL+bc(2),
  figs=sheet846(p,*c),gaps=NO_TIMES|NO_CIB,parts={f'BC8{t}{g}LT1G':dict(tlo='-55',ja='556',h=A846[g],h0=H0[g],**V84[t[1]]) for t in types})
  for g,p,types,c in (('A',3,('46','47','48'),(CAP47,FT10,10)),('B',5,('46',),(CAP46,FT5,5)),('B',7,('47','48','49','50'),(CAP47,FT10,10)),('C',9,('47','48','49','50'),(CAP47,FT10,10)))]
V85 = {k:{**v,'vebo':'5.0'} for k,v in V84.items()}
P856 = dict(on='0.6//0.75',on10='//0.82',mv='1',vs='0.3',vs100='0.65')
SHEETS += [dict(file='bc856alt1',revision='BC856ALT1/D, November 2026, Rev. 18',package=SOT23,polarity='P',what='{vceo} V 100 mA PNP transistor in SOT-23',rows=limits('{vceo}','{vcbo}','{vebo}','100')+SMALL+bc(3,**P856)+
  switching(3,'35','25','310','40',*['VCC 3.0 V, IC 10 mA, IB 1 mA (printed as IE)']*2,'typ'),figs=f,gaps=NO_CIB|{'hfe_vs_ic':GAIN},parts={f'BC8{t}LT1G':dict(tlo='-55',ja='556',h=A856[t[2]],h0=H0[t[2]],**V85[t[1]]) for t in types})
  for f,types in ((sheet856(5),('56A','56B')),(HOT(4,-1),('57A','57B','57C','58A','58B','58C')))]
DUAL = '''pd_W|1|//{pd}|0.001|{pdnote}
tj_max_C|1|-55//150|1|junction and storage
theta_ja_K_W|1|//{ja}|1|{janote}
'''
D328 = dict(pd='380',pdnote='FR-5 board, TA 25 C; derate 3.0 mW/C, which matches 328 K/W; the table prints a second value of 250 mW beside "Per Device"',ja='328',janote='FR-5 board')
SHEETS += [dict(file='mbt3904dw1t1',revision='MBT3904DW1T1/D, July 2025, Rev. 12',package=SC88,what='dual 40 V 200 mA NPN switching transistor in SC-88',rows=limits('40','60','6.0','200')+DUAL+T3904+switching(3,'35','35','200','50',*S3904()),
  figs=leaded(6,(log(1,200),lin(0,1.2)),6,4,[fig('ft',7,0,'VCE 1 V',ends=(log(.1,1000),log(10,1000)))]),gaps={'hfe_vs_ic':GAIN},
  parts={'MBT3904DW1T1G':dict(pd='150',pdnote='whole package, FR-4 board with the minimum footprint, TA 25 C',ja='833',janote='FR-4 board with the minimum footprint, whole package',h='100//300',h01='40//',h1='70//',h50='60//',h100='30//',vs='0.2',vs50='0.3',ft='300',cob='4.0',cib='8.0')}),
*[dict(file='bc846bdw1t1',revision='BC846BDW1T1/D, September 2026, Rev. 16',package=SC88,what='dual {vceo} V 100 mA NPN transistor in SC-88, gain group '+g,rows=limits('{vceo}','{vcbo}','{vebo}','100')+DUAL+bc(2),figs=dual846(p),gaps=NO_TIMES|NO_CIB,
  parts={n:dict(h=A846[g],h0=H0[g],**V84[t],**D328,**m) for n,t,m in ps}) for g,p,ps in (('B',3,[('BC846BDW1T1G','6',{})]),('B',5,[('BC847BDW1T1G','7',dict(model='bc847bdw1t1'))]),('C',7,[('BC847CDW1T1G','7',{}),('BC848CDW1T1G','8',{})]))],
*[dict(file='bc856bdw1t1',revision='BC856BDW1T1/D, November 2026, Rev. 12',package=SC88,polarity='P',what='dual {vceo} V 100 mA PNP transistor in SC-88',rows=limits('{vceo}','{vcbo}','{vebo}','100','200')+DUAL+bc(2,**P856),figs=f,gaps=NO_TIMES|NO_CIB|{'hfe_vs_ic':GAIN},
  parts={n:dict(h=A856[g],h0=H0[g],**V85[t],**D328,**m) for n,t,g,m in ps}) for f,ps in ((sheet856(3),[('BC856BDW1T1G','6','B',{})]),(HOT(4,-1),[('BC857BDW1T1G','7','B',dict(model='bc857bdw1t1')),('BC857CDW1T1G','7','C',{}),('BC858CDW1T1G','8','C',{})]))]]
JC = 'theta_jc_K_W|1|//83.3|1|junction to case\n'
R546 = '''hfe_ratio|2|{h}|1|IC 2.0 mA, VCE 5.0 V
hfe_10uA_ratio|2|/{h0}/|1|IC 10 uA, VCE 5.0 V
hfe_100mA_ratio|2|/{h100}/|1|IC 100 mA, VCE 5.0 V
'''
TO92S = dict(gaps={'hfe_vs_ic':GAIN},notes=[])
SHEETS += [dict(file='2n3903',revision='2N3903/D, August 2021, Rev. 9',package=EBC,what='40 V 200 mA NPN switching transistor in TO-92',rows=limits('40','60','6.0','200')+LEADED.replace('; derate 5.0 mW/C','')+JC+T3904+'{sw}',
  figs=leaded(6,(log(1,200),lin(0,1.2)),6,4),gaps={'hfe_vs_ic':GAIN},notes=[OBSOLETE],
  parts={'2N3903':dict(h='50//150',h01='20//',h1='35//',h50='30//',h100='15//',vs='0.2',vs50='0.3',ft='250',cob='4.0',cib='8.0',sw=switching(2,'35','35','175','50',*S3904(UNSIGNED))),
    '2N3904':dict(h='100//300',h01='40//',h1='70//',h50='60//',h100='30//',vs='0.2',vs50='0.3',ft='300',cob='4.0',cib='8.0',model='2n3904',sw=switching(2,'35','35','200','50',*S3904(UNSIGNED)))}),
dict(notes=['The current axis of Figure 15 is mislabelled below 10 mA (its grid starts at 2 mA, its labels at 1 mA): the curves are recorded from 10 mA up.'],file='2n3906',revision='2N3906/D, February 2010, Rev. 4',package=EBC,polarity='P',what='40 V 200 mA PNP switching transistor in TO-92',rows=limits('40','40','5.0','200')+LEADED+JC+T3904+switching(2,'35','35','225','75',*S3904('VBE before the pulse 0.5 V (reverse)')),
  figs=leaded(6,(loose(2,200),lin(0,1)),6,4,start=10),gaps={'hfe_vs_ic':GAIN},
  parts={'2N3906':dict(h='100//300',h01='60//',h1='80//',h50='60//',h100='30//',vs='0.25',vs50='0.4',ft='250',cob='4.5',cib='10',model='2n3906')}),
dict(file='p2n2222a',revision='P2N2222A/D, January 2013, Rev. 7',package=CBE,what='40 V 600 mA NPN switching transistor in TO-92',rows=limits('40','75','6.0','600')+LEADED+JC+T2222+switching(3,'10','25','225','60',*S2222('VBE(off) -2.0 V')),
  figs=[fig('hfe',3,0,ONV(10),.15,(log(.1,1000),log(10,1000)),['hfe_vs_ic_125C','hfe_vs_ic_1V_125C','hfe_vs_ic','hfe_vs_ic_1V','hfe_vs_ic_m55C','hfe_vs_ic_1V_m55C'],crossing=True),
    fig('vbes',5,2,'IC/IB 10; VBE(on) at VCE 10 V',100,(log(.1,1000),lin(0,1)),['vbe_sat_vs_ic',None,'vbe_on_vs_ic','vce_sat_vs_ic']),fig('ft',5,1,'VCE 20 V',ends=(log(1,100),log(50,500))),fig('cap',5,0,'',ends=(log(.1,50),log(2,30)))],
  notes=['Pin order collector, base, emitter: the reverse of the 2N3904 in the same package. Check it against the symbol.'],
  parts={'P2N2222A':dict(h500='40',vs='0.3',vs5='1.0',vb='0.6//1.2',vb5='2.0',ft='300',cib='25',vcb='60')}),
*[dict(file='bc546',revision='BC546/D, August 2021, Rev. 8',package=CBE,what='{vceo} V 100 mA NPN transistor in TO-92',rows=limits('{vceo}','{vcbo}','6.0','100')+LEADED+JC+R546+'''vce_sat_V|2|/0.09/0.25|1|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|2|/0.2/0.6|1|IC 100 mA, IB 5.0 mA
vbe_sat_V|2|/0.7/|1|IC 10 mA, IB 0.5 mA
vbe_on_V|2|0.55//0.7|1|IC 2.0 mA, VCE 5.0 V
vbe_on_10mA_V|2|//0.77|1|IC 10 mA, VCE 5.0 V
ft_MHz|2|150/300/|1|IC 10 mA, VCE 5.0 V, f 100 MHz
cob_pF|2|/1.7/4.5|1|VCB 10 V, 1 MHz
cib_pF|2|/10/|1|VEB 0.5 V, 1 MHz
ices_nA|2|/0.2/15|1|VCE {vces} V, VBE 0, 25 C''',figs=f,gaps=NO_TIMES|{'hfe_vs_ic':GAIN},notes=[OBSOLETE],
  parts={f'BC54{t}':dict(h=A846[t[1]],h0=H0[t[1]],h100=dict(A='120',B='180',C='300')[t[1]],vces=dict([('6','70'),('7','50'),('8','35')])[t[0]],**V84[t[0]],**(dict(model='bc547b') if t=='7B' else {})) for t in types})
  for f,types in ((sheet856(4,1,CAP46),('6B',)),(HOT(3,1),('7A','7B','7C','8B','8C')))],
*[dict(file='bc556b',revision='BC556B/D, March 2007, Rev. 3',package=CBE,polarity='P',what='{vceo} V 100 mA PNP transistor in TO-92',rows=limits('{vceo}','{vcbo}','5.0','100','200')+LEADED+JC+R546+'''vce_sat_V|2|/0.075/0.3|1|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|2|/0.25/0.65|1|IC 100 mA, IB 5.0 mA
vbe_sat_V|2|/0.7/|1|IC 10 mA, IB 0.5 mA
vbe_sat_100mA_V|2|/1.0/|1|IC 100 mA, IB 5.0 mA
vbe_on_V|2|0.55/0.62/0.7|1|IC 2.0 mA, VCE 5.0 V
vbe_on_10mA_V|2|/0.7/0.82|1|IC 10 mA, VCE 5.0 V
ft_MHz|2|/{ft}/|1|IC 10 mA, VCE 5.0 V, f 100 MHz
cob_pF|2|/3.0/6.0|1|VCB 10 V, 1 MHz
ices_nA|2|/2.0/100|1|VCE {vces} V, 25 C''',figs=f,gaps=NO_TIMES|NO_CIB|{'hfe_vs_ic':GAIN},
  parts={f'BC55{t}':dict(h=dict(A='120/170/220',B='180/290/460',C='420/500/800')[t[1]],h0=H0[t[1]],h100=dict(A='120',B='180',C='300')[t[1]],vces='40' if t[0]=='6' else '20',ft=dict([('6','280'),('7','320'),('8','360')])[t[0]],**V84[t[0]]) for t in types})
  for f,types in (([{**g,'how':{'crossing':True}} for g in sheet856(4)],('6B',)),([{**g,'how':{'crossing':True}} for g in HOT(3,-1)],('7A','7B','7C','8B')))],
*[dict(file='tip120',revision='TIP120/D, June 2024, Rev. 10',package=TO220,polarity=pol,what='{vceo} V 5 A '+('NPN' if pol=='N' else 'PNP')+' Darlington power transistor in TO-220',rows='''vceo_max_V|2|//{vceo}|1|collector to emitter, base open
vcbo_max_V|2|//{vceo}|1|collector to base
vebo_max_V|2|//5.0|1|emitter to base
ic_max_A|2|//5.0|1|continuous
icm_A|2|//8.0|1|peak
ib_max_A|2|//120|0.001|base current
pd_W|2|//65|1|TC 25 C; derate 0.52 W/C
pd_ambient_W|2|//2.0|1|TA 25 C; derate 0.016 W/C
tj_max_C|2|//150|1|operating and storage; down to -65 C
theta_jc_K_W|2|//1.92|1|junction to case
theta_ja_K_W|2|//62.5|1|junction to ambient
hfe_ratio|2|1000//|1|IC 3.0 A, VCE 3.0 V
hfe_500mA_ratio|2|1000//|1|IC 0.5 A, VCE 3.0 V
vce_sat_V|2|//2.0|1|IC 3.0 A, IB 12 mA
vce_sat_5A_V|2|//4.0|1|IC 5.0 A, IB 20 mA
vbe_on_V|2|//2.5|1|IC 3.0 A, VCE 3.0 V
hfe_1MHz_ratio|2|4.0//|1|small-signal gain at IC 3.0 A, VCE 4.0 V, 1 MHz
cob_pF|2|//{cob}|1|VCB 10 V, IE 0, 0.1 MHz
icbo_mA|2|//0.2|1|rated VCB, IE 0
r_base_emitter_1_kohm|3|/8.0/|1|about; base to emitter of the driver transistor (Figure 1)
r_base_emitter_2_ohm|3|/120/|1|about; base to emitter of the output transistor (Figure 1)''',
  figs=[fig('hfe',6,k,ONV(4),.2,(log(.1,10),log(200,20000)),x=1,label='Figure 9, '+pol+('PN' if pol=='N' else 'NP')+' half'),fig('vbes',6,4+k,'IC/IB 250; VBE(on) at VCE 4 V',3 if k==0 else .3,(log(.1,10),lin(.5,3)),ON3 if k==0 else ['vbe_on_vs_ic','vbe_sat_vs_ic','vce_sat_vs_ic'],x=1,label='Figure 11, '+pol+('PN' if pol=='N' else 'NP')+' half'),
    fig('cap',5,2,'',.5,(log(.1,100),log(30,300)),caps)],
  gaps={'ft_MHz':'Not specified: the small-signal gain of at least 4 at 1 MHz (hfe_1MHz_ratio) puts it at 4 MHz or more.','cib_pF':'Not in the table; the typical curve is in cib_vs_veb.'}|
    {q:'Drawn only (Figure 4, typical, IC/IB 250, VCC 30 V), not specified.' for q in ('storage_time_ns','fall_time_ns')},
  notes=['Darlington: hFE is the product of two transistors and VCE(sat) includes one VBE, so it cannot fall below about 0.7 V.','A diode from emitter to collector is part of the chip (Figure 1); its rating is not specified.'],
  parts={n:dict(vceo=v,cob=c,**({'model':'tip120'} if n=='TIP120' else {})) for n,v in ns}) for pol,k,c,caps,ns in (('N',0,'200',[None,'cob_vs_vcb',None,'cib_vs_veb'],(('TIP120','60'),('TIP121','80'),('TIP122','100'))),('P',1,'300',['cob_vs_vcb',None,'cib_vs_veb',None],(('TIP125','60'),('TIP126','80'),('TIP127','100'))))]]
SHEETS += [
dict(maker='JSCJ',file='C2150',revision='Rev. 2.1',package=JSCJ23,what='25 V 1.5 A NPN transistor in SOT-23',rows=JSCJ,figs=jscj(1500,True,{}),gaps=NOSW,notes=[RANKS],
  parts={'SS8050':dict(ic='1.5',k='1',i1='100',i2='800',ib='80',h2='40',vs='0.5',ft='100//',ftc='IC 50 mA, VCE 10 V, f 30 MHz')}),
dict(maker='JSCJ',file='C8542',revision='A,Apr,2011',polarity='P',package=dict(name='SOT-23 (JSCJ)',body_mm=[2.9,1.3,1.0],pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin list; this sheet draws no outline or land pattern, the body is that of the JSCJ SOT-23 in the SS8050 sheet'),
  what='25 V 1.5 A PNP transistor in SOT-23',
  rows=JSCJ.replace('icbo_nA|1|//0.1|1000','icbo_nA|1|//100|1').replace('iebo_nA|1|//0.1|1000','iebo_nA|1|//100|1')+'cob_pF|1|//20|1|VCB 10 V, f 1 MHz\nvbe_on_V|1|//1|1|IC 10 mA, VCE 1 V',
  figs=[fig('hfe',2,1,ONV(1),3,(loose(.1,1000),loose(10,500)),on('hfe_vs_ic','_100C',''),label='h_FE - I_C',crossing=True),fig('vces',2,3,SAT,200,(loose(.2,1000),loose(1,1000)),on('vce_sat_vs_ic','_100C',''),y=1e-3,label='V_CEsat - I_C',crossing=True),
        fig('vbes',2,2,SAT,10,(loose(.1,1000),('linear!',200,1000)),on('vbe_sat_vs_ic','','_100C'),y=1e-3,label='V_BEsat - I_C',crossing=True),fig('vbeon',2,4,ONV(1),600,(('linear!',200,1000),loose(.1,1000)),on('vbe_on_vs_ic','_100C',''),y=1e-3,swap=True,label='I_C - V_BE',crossing=True),
        fig('cap',2,5,'1 MHz',.5,(loose(.2,20),loose(1,100)),label='C_ob / C_ib - V_CB / V_EB',crossing=True),fig('ft',2,6,'VCE 10 V',10,(loose(1,100),loose(10,500)),label='f_T - I_C',crossing=True)],
  gaps={k:v for k,v in NOSW.items() if k!='cob_pF'}|dict(lands_mm=NO_LANDS),notes=[RANKS],
  parts={'SS8550':dict(ic='1.5',k='1',i1='100',i2='800',ib='80',h2='40',vs='0.5',ft='100//',ftc='IC 50 mA, VCE 10 V, f 30 MHz')}),
dict(maker='JSCJ',file='C2146',revision='Rev. 2.0',package=JSCJ23,what='25 V 500 mA NPN transistor in SOT-23',rows=JSCJ,figs=jscj(500,False,{}),gaps=NOSW,notes=[RANKS],
  parts={'S8050':dict(ic='500',k='0.001',i1='50',i2='500',ib='50',h2='50',vs='0.6',ft='150//',ftc='IC 20 mA, VCE 6 V, f 30 MHz')})]

SHEETS += [
dict(file='mpsa42',revision='MPSA42/D, February 2013, Rev. 8',package=EBC,what='{vceo} V 500 mA NPN high voltage transistor in TO-92',rows=re.sub(r'(?m)^(\w+)\|1\|',r'\1|2|',limits('{vceo}','{vceo}','6.0','500')+LEADED+JC)+'''hfe_ratio|3|40//|1|IC 10 mA, VCE 10 V, pulsed
hfe_1mA_ratio|3|25//|1|IC 1.0 mA, VCE 10 V, pulsed
hfe_30mA_ratio|3|40//|1|IC 30 mA, VCE 10 V, pulsed
vce_sat_V|3|//{vs}|1|IC 20 mA, IB 2.0 mA, pulsed
vbe_sat_V|3|//0.9|1|IC 20 mA, IB 2.0 mA, pulsed
ft_MHz|3|50//|1|IC 10 mA, VCE 20 V, f 100 MHz
cob_pF|3|//{cob}|1|VCB 20 V, IE 0, 1 MHz
icbo_uA|3|//0.1|1|VCB {vcb} V, 25 C''',
  figs=[fig('hfe',5,0,ONV(10),1,names=on('hfe_vs_ic','_125C','','_m55C'),crossing=True),fig('cap',5,1,'1 MHz',crossing=True)],
  gaps=dict(storage_time_ns='The sheet gives no switching times.',fall_time_ns='The sheet gives no switching times.',vce_sat_vs_ic='Figure 3 draws nine curves by dash pattern in one frame; they were not told apart.',vbe_sat_vs_ic='As vce_sat_vs_ic.',vbe_on_vs_ic='As vce_sat_vs_ic.'),
  parts={'MPSA42G':dict(vceo='300',vs='0.5',cob='3.0',vcb='200'),'MPSA43':dict(vceo='200',vs='0.4',cob='4.0',vcb='160')}),
dict(file='pn2222a',revision='PN2222A Rev. 1.1.0, July 2014',package=EBC,what='40 V 1 A NPN general-purpose transistor in TO-92',rows='''vceo_max_V|2|//40|1|collector to emitter, base open
vcbo_max_V|2|//75|1|collector to base
vebo_max_V|2|//6.0|1|emitter to base
ic_max_A|2|//1.0|1|continuous
tj_max_C|2|-55//150|1|operating and storage
pd_W|3|//625|0.001|TA 25 C; derate 5.0 mW/C
theta_ja_K_W|3|//200|1|FR-4 board 76 x 114 mm, minimum land pattern
theta_jc_K_W|3|//83.3|1|junction to case
'''+re.sub(r'(?m)^(\w+)\|2\|',r'\1|4|',T2222)+switching(4,'10','25','225','60',*S2222('VEB(off) 0.5 V')),figs=[],
  gaps={k:'The sheet has no typical curves.' for k in ('hfe_vs_ic','vce_sat_vs_ic','vbe_sat_vs_ic','vbe_on_vs_ic','cob_vs_vcb')},
  notes=['Pin order emitter, base, collector: the reverse of P2N2222A in the same package. Check it against the symbol.'],
  parts={'PN2222ABU':dict(h500='40',vs='0.3',vs5='1.0',vb='0.6//1.2',vb5='2.0',ft='300',cib='25',vcb='60')}),
]
NEX = dict(name='TSSOP6 (SOT363, SC-88, Nexperia)',body_mm=[2.0,1.25,.95],pins={'1':'E1 (emitter of transistor 1)','2':'B1 (base of transistor 1)','3':'C2 (collector of transistor 2)','4':'E2 (emitter of transistor 2)','5':'B2 (base of transistor 2)','6':'C1 (collector of transistor 1)'},
    lands_mm=[[n,(i-1)*.75,s*.9,.4 if i==1 else .6,.6] for n,i,s in ((1,0,1),(2,1,1),(3,2,1),(4,2,-1),(5,1,-1),(6,0,-1))],
    loc='p. 8 Fig. 11 reflow footprint: solder lands 0.6 x 0.6, the middle ones 0.4 x 0.6, outer columns 1.5 and rows 1.8 apart; p. 2 pinning table and ordering information; body nominal',note='Top view, y down, origin at the pattern centre. Two transistors: every rating and curve in this record is for one of them unless its condition says package.')
HKT23 = dict(name='SOT-23 (Hottech)',body_mm=[2.9,1.3,1.15],pins={'1':'B','2':'E','3':'C'},lands_mm=[[1,-1.01,-.95,.8,.6],[2,-1.01,.95,.8,.6],[3,1.01,0,.8,.6]],
    loc='p. 3 "SOT-23 Suggested Pad Layout": pads 0.8 x 0.6 mm, 1.9 mm apart, rows 2.02 mm apart; body middles, height maximum',note='Top view, y down, origin at the pattern centre.')
NOFIG = {k:'The sheet has no typical curves.' for k in ('hfe_vs_ic','vce_sat_vs_ic','vbe_on_vs_ic','cob_vs_vcb')}
SHEETS += [
dict(maker='Nexperia',file='C8653',revision='BC847BS v.4, 1 July 2022',package=NEX,what='dual 45 V 100 mA NPN transistor in SOT363',rows='''vceo_max_V|3|//45|1|collector to emitter, base open
vcbo_max_V|3|//50|1|collector to base
vebo_max_V|3|//5|1|emitter to base
ic_max_A|3|//100|0.001|continuous
icm_A|3|//200|0.001|single pulse, up to 1 ms
pd_W|3|//220|0.001|per transistor, TA 25 C, standard footprint
pd_package_W|3|//300|0.001|package, TA 25 C, standard footprint
tj_max_C|3|//150|1|
theta_ja_K_W|4|//568|1|per transistor, standard footprint
hfe_ratio|5|200//450|1|IC 2 mA, VCE 5 V
vce_sat_V|5|//100|0.001|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|5|//300|0.001|IC 100 mA, IB 5 mA, pulsed
vbe_sat_V|5|/755/|0.001|IC 10 mA, IB 0.5 mA
vbe_on_V|5|580/655/700|0.001|IC 2 mA, VCE 5 V
cob_pF|5|//1.5|1|VCB 10 V, IE 0, 1 MHz
cib_pF|5|/11/|1|VEB 0.5 V, IC 0, 1 MHz
ft_MHz|5|100//|1|IC 10 mA, VCE 5 V, f 100 MHz
icbo_nA|5|//15|1|VCB 30 V''',
  figs=[fig('hfe',5,2,ONV(5),1,(loose(.1,1000),lin(0,600)),label='Fig. 4',crossing=True),fig('vbeon',6,1,ONV(5),1,(loose(.01,1000),lin(0,1200)),y=1e-3,label='Fig. 6',crossing=True),
        fig('vbes',6,2,'IC/IB 20',1,(loose(.1,1000),lin(.2,1.2)),label='Fig. 7',crossing=True),fig('vces',6,3,'IC/IB 20',20,(loose(.1,1000),loose(10,1e4)),y=1e-3,label='Fig. 8',crossing=True),fig('ft',6,4,'VCE 5 V',ends=(loose(.1,100),loose(1e7,1e9)),y=1e-6,label='Fig. 9',crossing=True)],
  gaps=dict(storage_time_ns='The sheet gives no switching times.',fall_time_ns='The sheet gives no switching times.',cob_vs_vcb='The sheet draws none.'),parts={'BC847BS':{}}),
dict(maker='Nexperia',file='C8665',revision='6 March 2015, Product data sheet',polarity='P',what='60 V 600 mA PNP switching transistor in SOT23',
  package=dict(name='SOT-23-3 (SOT23, TO-236AB, Nexperia)',body_mm=[2.9,1.3,1.1],pins={'1':'B','2':'E','3':'C'},lands_mm=[[1,-.95,1.,.6,.7],[2,.95,1.,.6,.7],[3,0,-1.,.6,.7]],
    loc='p. 1 pinning; p. 10 Fig. 12 reflow footprint: solder lands 0.6 x 0.7 mm, columns 1.9 apart, rows 2.0 apart; p. 9 outline: D 2.8-3.0, E 1.2-1.4 mm, middles, height the maximum',note='Origin at the pattern centre, y down, collector pad at -y.'),rows='''vceo_max_V|3|//60|1|collector to emitter, base open
vcbo_max_V|3|//60|1|collector to base
vebo_max_V|3|//5|1|emitter to base
ic_max_A|3|//600|0.001|continuous
icm_A|3|//800|0.001|single pulse, up to 1 ms
pd_W|3|//250|0.001|TA 25 C, FR-4, standard footprint
tj_max_C|3|//150|1|
theta_ja_K_W|3|//500|1|FR-4, standard footprint
hfe_ratio|5|100//300|1|IC 150 mA, VCE 10 V
hfe_0A1m_ratio|5|75//|1|IC 0.1 mA, VCE 10 V
hfe_1mA_ratio|5|100//|1|IC 1 mA, VCE 10 V
hfe_10mA_ratio|5|100//|1|IC 10 mA, VCE 10 V
hfe_500mA_ratio|5|50//|1|IC 500 mA, VCE 10 V
vce_sat_V|5|//400|0.001|IC 150 mA, IB 15 mA
vce_sat_500mA_V|5|//1.6|1|IC 500 mA, IB 50 mA
vbe_sat_V|5|//1.3|1|IC 150 mA, IB 15 mA
vbe_sat_500mA_V|5|//2.6|1|IC 500 mA, IB 50 mA
cob_pF|5|//8|1|VCB 10 V, IE 0, 1 MHz
cib_pF|5|//30|1|VEB 2 V, IC 0, 1 MHz
ft_MHz|5|200//|1|IC 50 mA, VCE 20 V, f 100 MHz
delay_time_ns|5|//12|1|IC 150 mA, IB on 15 mA, off 15 mA reverse
rise_time_ns|5|//30|1|IC 150 mA, IB on 15 mA, off 15 mA reverse
storage_time_ns|5|//300|1|IC 150 mA, IB on 15 mA, off 15 mA reverse
fall_time_ns|5|//65|1|IC 150 mA, IB on 15 mA, off 15 mA reverse
icbo_nA|5|//10|1|VCB 50 V
iebo_nA|5|//50|1|VEB 5 V''',
  figs=[fig('hfe',6,1,ONV(10),1,(loose(.1,1000),lin(0,400)),label='Fig. 3',crossing=True),fig('vbeon',6,3,ONV(10),1,(loose(.1,1000),lin(0,-1.2)),label='Fig. 5',crossing=True),
        fig('vbes',6,4,SAT,1,(loose(.1,1000),lin(-.2,-1.2)),label='Fig. 6',crossing=True),fig('vces',7,1,'IC/IB 20',1,(loose(.1,1000),loose(.01,1)),label='Fig. 7',crossing=True)],
  gaps=dict(vbe_on_V='Not in the table; the typical curve is vbe_on_vs_ic.',cob_vs_vcb='The sheet draws none.'),parts={'PMBT2907A':{}}),
dict(maker='Hottech',file='C181171',revision='p. 1/4, undated',package=HKT23,what='50 V 150 mA NPN transistor in SOT-23',rows='''vceo_max_V|1|//50|1|collector to emitter, base open
vcbo_max_V|1|//60|1|collector to base
vebo_max_V|1|//5|1|emitter to base
ic_max_A|1|//150|0.001|continuous
pd_W|1|//200|0.001|TA 25 C
theta_ja_K_W|1|//625|1|
tj_max_C|1|-55//150|1|
hfe_ratio|1|130//400|1|IC 2 mA, VCE 6 V; rank L 130 to 200, rank H 200 to 400
vce_sat_V|1|//0.25|1|IC 100 mA, IB 10 mA
vbe_sat_V|1|//1|1|IC 100 mA, IB 10 mA
ft_MHz|1|80//|1|IC 1 mA, VCE 10 V, f 30 MHz
icbo_uA|1|//0.1|1|VCB 60 V
iebo_uA|1|//0.1|1|VEB 5 V''',
  figs=[fig('hfe',2,1,ONV(6),3,(log(.1,150),log(10,1000)),on('hfe_vs_ic','_100C',''),label='hFE - IC',crossing=True),fig('vces',2,2,SAT,10,(log(1,150),log(10,500)),on('vce_sat_vs_ic','_100C',''),y=1e-3,label='VCEsat - IC',crossing=True),
        fig('vbes',2,3,SAT,10,(log(.1,150),log(100,2000)),on('vbe_sat_vs_ic','','_100C'),y=1e-3,label='VBEsat - IC',crossing=True),fig('vbeon',2,4,ONV(6),650,(lin(0,1200),log(.1,150)),on('vbe_on_vs_ic','_100C',''),y=1e-3,swap=True,label='IC - VBE',crossing=True),
        fig('ft',2,5,'VCE 10 V',label='fT - IC',crossing=True),fig('cap',2,6,'1 MHz',label='Cob/Cib - VCB/VEB',crossing=True)],
  gaps=dict(storage_time_ns='The sheet gives no switching times.',fall_time_ns='The sheet gives no switching times.',cob_pF='Not in the table; the typical curve is in cob_vs_vcb.',cib_pF='Not in the table; the typical curve is in cib_vs_veb.',vbe_on_V='Not in the table; the typical curve is in vbe_on_vs_ic.'),
  notes=['This is the SOT-23 part of that name; the original 2SC1815 is a TO-92 with the pins emitter, collector, base. Check the package of the board.'],parts={'2SC1815':{}}),
dict(maker='onsemi (Fairchild)',file='C236949',revision='BC337 / BC338 Rev. 1.5, September 2015',package=CBE|dict(name='TO-92 (Fairchild)',loc='p. 2 pin list; the drawings on p. 4 and 5 are pictures, the body is that of CASE 29'),what='45 V 800 mA NPN transistor in TO-92',rows='''vceo_max_V|2|//45|1|collector to emitter, base open
vces_max_V|2|//50|1|collector to emitter, base shorted
vebo_max_V|2|//5|1|emitter to base
ic_max_A|2|//800|0.001|continuous
pd_W|3|//625|0.001|TA 25 C; derate 5.0 mW/C
theta_ja_K_W|3|//200|1|FR-4 board 76 x 114 mm, minimum land pattern
tj_max_C|2|//150|1|
hfe_ratio|3|{h}|1|IC 100 mA, VCE 1 V
hfe_300mA_ratio|3|{h3}//|1|IC 300 mA, VCE 1 V
vce_sat_V|3|//0.7|1|IC 500 mA, IB 50 mA
vbe_on_V|3|//1.2|1|IC 300 mA, VCE 1 V
ft_MHz|3|/100/|1|IC 10 mA, VCE 5 V, f 50 MHz
cob_pF|3|/12/|1|VCB 10 V, IE 0, 1 MHz
ices_nA|3|/2/100|1|VCE 45 V, base shorted''',figs=[],
  gaps=NOFIG|dict(cib_pF='Not in the table.',storage_time_ns='The sheet gives no switching times.',fall_time_ns='The sheet gives no switching times.'),
  parts={'BC33716TA':dict(h='100//250',h3='60'),'BC33725TA':dict(h='160//400',h3='100'),'BC33740TA':dict(h='250//630',h3='170')}),
]
S666 = dict(name='SOT666 (Nexperia)',body_mm=[1.6,1.2,.55],pins=NEX['pins'],loc='p. 1 pinning table, p. 2 ordering information; the footprint was not taken over',note=NEX['note'].split('centre. ')[1])
NOSWITCH = dict(storage_time_ns='The sheet gives no switching times.',fall_time_ns='The sheet gives no switching times.')
SHEETS += [
dict(maker='Nexperia',file='C282521',revision='27 December 2022',package=S666,polarity='P',what='dual 45 V 100 mA PNP transistor in SOT666',rows='''vceo_max_V|2|//45|1|collector to emitter, base open
vcbo_max_V|2|//50|1|collector to base
vebo_max_V|2|//5|1|emitter to base
ic_max_A|2|//100|0.001|continuous
icm_A|2|//200|0.001|single pulse, up to 1 ms
pd_W|2|//200|0.001|per transistor, TA 25 C, standard footprint
pd_package_W|2|//300|0.001|package, TA 25 C, standard footprint
tj_max_C|2|//150|1|
theta_ja_K_W|2|//416|1|per transistor, standard footprint
hfe_ratio|3|200//450|1|IC 2 mA, VCE 5 V
vce_sat_V|3|//100|0.001|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|3|//400|0.001|IC 100 mA, IB 5 mA, pulsed
vbe_sat_V|3|/755/|0.001|IC 10 mA, IB 0.5 mA
vbe_on_V|3|600/655/750|0.001|IC 2 mA, VCE 5 V
cob_pF|3|//2.2|1|VCB 10 V, IE 0, 1 MHz
cib_pF|3|/10/|1|VEB 0.5 V, IC 0, 1 MHz
ft_MHz|3|100//|1|IC 10 mA, VCE 5 V, f 100 MHz
icbo_nA|3|//15|1|VCB 30 V''',
  figs=[fig('hfe',3,2,ONV(5),1,(loose(.01,1000),lin(0,1000)),label='Fig. 1',crossing=True),fig('vbeon',3,3,ONV(5),1,(loose(.01,1000),lin(0,-1200)),y=1e-3,label='Fig. 2',crossing=True),
        fig('vces',4,1,'IC/IB 20',10,(loose(.1,1000),loose(10,10000)),y=1e-3,label='Fig. 3',crossing=True),fig('vbes',4,2,'IC/IB 20',1,(loose(.1,1000),lin(0,-1200)),y=1e-3,label='Fig. 4',crossing=True)],
  gaps=NOSWITCH|dict(cob_vs_vcb='The sheet draws none.')|dict(lands_mm='The sheet dimensions the two middle lands of the footprint without saying where they lie; not taken over.'),notes=['The thermal resistance is printed per transistor, but 125 K of rise over 416 K/W is the 300 mW of the whole package, not the 200 mW of one transistor.'],parts={'BC857BV':{}}),
dict(maker='LGE',file='C5455746',revision='BC549B,C BC550B,C, undated',package=CBE|dict(name='TO-92 (LGE, CASE 29-04 style 17)',loc='p. 1 pin drawing; body of CASE 29'),what='{v} V 100 mA low-noise NPN transistor in TO-92',rows='''vceo_max_V|1|//{v}|1|collector to emitter, base open
vcbo_max_V|1|//{cb}|1|collector to base
vebo_max_V|1|//5.0|1|emitter to base
ic_max_A|1|//100|0.001|continuous
pd_W|1|//625|0.001|TA 25 C; derate 5.0 mW/C
tj_max_C|1|-55//150|1|operating and storage
theta_ja_K_W|1|//200|1|
theta_jc_K_W|1|//83.3|1|junction to case
hfe_ratio|2|{h}|1|IC 2 mA, VCE 5 V
hfe_10uA_ratio|2|{h0}|1|IC 10 uA, VCE 5 V
vce_sat_V|2|/0.075/0.25|1|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|2|/0.25/0.6|1|IC 100 mA, IB 5 mA
vbe_sat_V|2|/1.1/|1|IC 100 mA, IB 5 mA
vbe_on_V|2|0.55/0.62/0.7|1|IC 2 mA, VCE 5 V
ft_MHz|2|/250/|1|IC 10 mA, VCE 5 V, f 100 MHz
cob_pF|2|/2.5/|1|VCB 10 V, IE 0, 1 MHz
icbo_nA|1|//15|1|VCB 30 V''',
  figs=[fig('norm',3,0,ONV(10),2,(log(.2,200),log(.2,2)),['hfe_normalized_vs_ic'],label='Figure 2',crossing=True),fig('ft',3,2,ONV(10),1,(log(.5,50),loose(10,500)),label='Figure 4',crossing=True),fig('cap',3,3,'1 MHz',label='Figure 5',crossing=True)],
  gaps=NOSWITCH|dict(hfe_vs_ic='The sheet draws the gain normalized: hfe_normalized_vs_ic.',cib_pF='Not in the table; the typical curve is in cib_vs_veb.',**{k:'Figure 3 draws all three voltages in one frame; not taken over.' for k in ('vce_sat_vs_ic','vbe_on_vs_ic')}),
  parts={'BC549B':dict(v='30',cb='30',h='200/290/450',h0='100/150/'),'BC549C':dict(v='30',cb='30',h='420/500/800',h0='100/270/'),'BC550B':dict(v='45',cb='50',h='200/290/450',h0='100/150/'),'BC550C':dict(v='45',cb='50',h='420/500/800',h0='100/270/')}),
]
S901X = {'cib_pF':NOSW['cib_pF'],'storage_time_ns':NOSW['storage_time_ns'],'fall_time_ns':NOSW['fall_time_ns']}
SHEETS += [
dict(maker='JSCJ',file='C2910274',revision='Rev. - 2.1',what='dual 45 V 100 mA NPN transistor in SOT-563',
  package=dict(name='SOT-563 (JSCJ), dual',body_mm=[1.6,1.2,.6],pins={'1':'E1','2':'B1','3':'C2','4':'E2','5':'B2','6':'C1'},
    lands_mm=[[n,x*.5,y*.7,.3,.3] for n,x,y in ((1,-1,1),(2,0,1),(3,1,1),(4,1,-1),(5,0,-1),(6,-1,-1))],
    loc='p. 2 Suggested Pad Layout: pads 0.3 x 0.3, pitch 0.5, rows 1.4 between centres; body D and E1 middles, height A maximum. Pin functions from the circuit on p. 1',note='Top view, y down, origin at the pattern centre. The two transistors are not said to be matched.'),
  rows='''vceo_max_V|1|//45|1|collector to emitter, base open
vcbo_max_V|1|//50|1|collector to base
vebo_max_V|1|//6|1|emitter to base
ic_max_A|1|//0.1|1|continuous
pd_W|1|//0.15|1|TA 25 C; the sheet does not say whether for one transistor or both
tj_max_C|1|-55//150|1|operating junction and storage
theta_ja_K_W|1|//833|1|junction to ambient; no board stated
hfe_ratio|1|200//450|1|IC 2 mA, VCE 5 V
vce_sat_V|1|//100|0.001|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|1|//300|0.001|IC 100 mA, IB 5 mA
vbe_sat_V|1|/700/|0.001|IC 10 mA, IB 0.5 mA
vbe_sat_100mA_V|1|/900/|0.001|IC 100 mA, IB 5 mA
vbe_on_V|1|580/660/700|0.001|IC 2 mA, VCE 5 V
vbe_on_10mA_V|1|//770|0.001|IC 10 mA, VCE 5 V
ft_MHz|1|100//|1|IC 10 mA, VCE 5 V, f 100 MHz
cob_pF|1|//4.5|1|VCB 10 V, IE 0, f 1 MHz
icbo_nA|1|//15|1|VCB 30 V, IE 0
iebo_nA|1|//100|1|VEB 5 V, IC 0
nf_dB|1|//10|1|VCE 5 V, RS 2 k ohm, f 1 kHz, bandwidth 200 Hz; no collector current stated''',figs=[],
  gaps=NOFIG|NOSWITCH|dict(cib_pF='Not in the sheet.'),parts={'BC847BV':{}}),
dict(maker='JSCJ',file='C62892',revision='C,Oct,2015',what='two 50 V 100 mA NPN transistors, each with a built-in 4.7 k ohm series base resistor and no base-emitter resistor, in SOT-363',
  package=dict(name='SOT-363 (JSCJ), dual',body_mm=[2.1,1.25,1.1],pins={'1':'E1','2':'B1 (input, through R1)','3':'C2','4':'E2','5':'B2 (input, through R1)','6':'C1'},
    lands_mm=[[n,x*.65,y*.97,.4,.8] for n,x,y in ((1,-1,1),(2,0,1),(3,1,1),(4,1,-1),(5,0,-1),(6,-1,-1))],
    loc='p. 3 Suggested Pad Layout: pads 0.40 x 0.80, pitch 0.65, rows 1.94 between centres; body D and E middles, height A maximum. Pin functions from the circuit on p. 1',note='Top view, y down, origin at the pattern centre.'),
  rows='''vceo_max_V|1|//50|1|collector to emitter
vcbo_max_V|1|//50|1|collector to base
vebo_max_V|1|//5|1|emitter to base pin
ic_max_A|1|//100|0.001|continuous
pd_W|1|//150|0.001|TA 25 C; the sheet does not say whether for one transistor or both
tj_max_C|1|-55//150|1|junction 150 C; storage from -55 C
icbo_nA|1|//0.5|1000|VCB 50 V
iebo_nA|1|//0.5|1000|VEB 4 V
hfe_ratio|1|100//600|1|IC 1 mA, VCE 5 V
vce_sat_V|1|//0.3|1|IC 5 mA, IB 0.25 mA
ft_MHz|1|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz
r1_kohm|1|3.29/4.7/6.11|1|built in, from the base pin to the base; there is no base-emitter resistor''',figs=[],
  gaps={k:'Drawn on p. 2; not taken over.' for k in ('hfe_vs_ic','vce_sat_vs_ic','vbe_on_vs_ic','cob_vs_vcb')}|dict(vbe_on_V='The base is behind R1; the sheet gives no input voltage.',cob_pF='Not in the table; a typical curve is drawn on p. 2 and not taken over.',cib_pF='Not in the table; a typical curve is drawn on p. 2 and not taken over.',
    theta_ja_K_W='Not in the sheet; the power limit pd_W falls to zero at 150 C.',storage_time_ns='The sheet gives no switching times.',fall_time_ns='The sheet gives no switching times.'),
  notes=['Two DTC143T chips in one package, as the sheet says; every value is for one of them unless its condition says otherwise. No resistor from base to emitter: the driver must pull the input low.'],parts={'UMH3N':{}}),
dict(maker='JSCJ',file='C6749',revision='B,Nov,2011',package=dict(name='SOT-23 (JSCJ)',body_mm=[2.9,1.3,1.0],pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin list; this sheet draws no outline or land pattern, the body is that of the JSCJ SOT-23 in the SS8050 sheet'),
  what='25 V 500 mA NPN transistor in SOT-23',rows=JSCJ.replace('//417','//416')+'cob_pF|1|//8|1|VCB 6 V, f 1 MHz\nvbe_on_V|1|//0.7|1|IC 10 mA, VCB 1 V as printed',
  figs=[fig('hfe',2,1,ONV(1),3,(log(1,500),log(10,1000)),on('hfe_vs_ic','_100C',''),label='h_FE - I_C'),fig('vces',2,2,SAT,200,(log(1,500),log(10,500)),on('vce_sat_vs_ic','_100C',''),y=1e-3,label='V_CEsat - I_C'),
        fig('vbes',2,3,SAT,10,(log(1,500),lin(0,1.2)),on('vbe_sat_vs_ic','','_100C'),label='V_BEsat - I_C'),fig('vbeon',2,4,ONV(1),.6,(lin(0,1),log(.1,100)),on('vbe_on_vs_ic','_100C',''),swap=True,label='I_C - V_BE'),fig('cap',2,5,'1 MHz',.5,(log(.1,20),log(1,100)),label='C_ob / C_ib - V_CB / V_EB')],
  gaps=S901X|dict(lands_mm=NO_LANDS),notes=[RANKS],parts={'S9013':dict(ic='500',k='0.001',i1='50',i2='500',ib='50',h2='40',vs='0.6',ft='150//',ftc='IC 20 mA, VCE 6 V, f 30 MHz')}),
dict(maker='JSCJ',file='C8543',revision='C,Oct,2014',polarity='P',package=JSCJ23,what='25 V 500 mA PNP transistor in SOT-23',
  rows=''.join(l+'\n' for l in JSCJ.splitlines() if not l.startswith('hfe_{i2}')).replace('//417','//416')+'cob_pF|1|//5|1|VCB 10 V, f 1 MHz',
  figs=[],
  gaps=S901X|{k:'Drawn on p. 2 in a form the reader could not calibrate; not taken over.' for k in ('hfe_vs_ic','vce_sat_vs_ic')}|dict(vbe_on_V='Not in the sheet: only VBE(sat).',vbe_on_vs_ic='The sheet draws none.',cob_vs_vcb='Drawn on p. 2; not taken over.'),notes=[RANKS],parts={'S9012':dict(ic='500',k='0.001',i1='50',i2='500',ib='50',vs='0.6',ft='150//',ftc='IC 20 mA, VCE 6 V, f 30 MHz')}),
dict(maker='Blue Rocket',file='C358534',revision='Rev.E Mar.-2016',polarity='P',package=dict(name='TO-92 (Blue Rocket)',body_mm=[4.6,3.6,4.7],pins={'1':'C','2':'B','3':'E'},loc='p. 1 pinning and p. 4 dimensions A, C (middles) and B (maximum)',note='Through-hole; leads 1.27 mm apart; the sheet gives no hole pattern.'),
  what='60 V 600 mA PNP switching transistor in TO-92',rows='''vceo_max_V|2|//60|1|collector to emitter, base open
vcbo_max_V|2|//60|1|collector to base
vebo_max_V|2|//5.0|1|emitter to base
ic_max_A|2|//600|0.001|continuous
pd_W|2|//625|0.001|TA 25 C
tj_max_C|2|-55//150|1|junction 150 C; storage from -55 C
hfe_ratio|2|100//300|1|IC 150 mA, VCE 10 V, pulsed
hfe_500mA_ratio|2|50//|1|IC 500 mA, VCE 10 V, pulsed
hfe_10mA_ratio|2|100//|1|IC 10 mA, VCE 10 V
hfe_1mA_ratio|2|100//|1|IC 1.0 mA, VCE 10 V
hfe_0A1m_ratio|2|75//|1|IC 0.1 mA, VCE 10 V
vce_sat_V|2|//0.4|1|IC 150 mA, IB 15 mA, pulsed
vce_sat_500mA_V|2|//1.6|1|IC 500 mA, IB 50 mA, pulsed
vbe_sat_V|2|//1.3|1|IC 150 mA, IB 15 mA, pulsed
vbe_sat_500mA_V|2|//2.6|1|IC 500 mA, IB 50 mA, pulsed
ft_MHz|2|200//|1|IC 50 mA, VCE 20 V, f 100 MHz
cob_pF|2|//30|1|VCB 10 V, IE 0
icbo_nA|2|//0.1|1000|VCB 50 V
t_on_ns|2|//0.05|1000|VCC 30 V, IC 150 mA, IB1 15 mA, VBE(off) printed as -1.5 V, which would be forward bias for a PNP
t_off_ns|2|//0.1|1000|VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA''',figs=[],
  gaps=NOFIG|dict({k:'The sheet gives the sum only: t_off_ns.' for k in ('storage_time_ns','fall_time_ns')},theta_ja_K_W='The sheet gives the power rating only.',cib_pF='Not in the sheet.'),
  notes=['The pins are collector, base, emitter: the reverse of the original metal-can order and of many TO-92 parts. Check the footprint.'],parts={'2N2907A':{}}),
dict(maker='Nexperia',file='C396099',revision='Rev. 06, 28 August 2009',package=NEX|dict(loc='p. 10 Fig. 15 reflow footprint: solder lands 0.6 x 0.6, the middle ones 0.4 x 0.6, outer columns 1.5 and rows 1.8 apart; p. 2 pinning table; body from the SOT363 of the BC847BS sheet'),what='matched dual 45 V 100 mA NPN transistor in SOT363',rows='''vceo_max_V|3|//45|1|collector to emitter, base open
vcbo_max_V|3|//50|1|collector to base
vebo_max_V|3|//6|1|emitter to base
ic_max_A|3|//100|0.001|continuous
icm_A|3|//200|0.001|single pulse, up to 1 ms
pd_W|3|//200|0.001|per transistor, TA 25 C, standard footprint
pd_package_W|3|//300|0.001|package, TA 25 C, standard footprint
tj_max_C|3|//150|1|
theta_ja_K_W|3|//625|1|per transistor, standard footprint
theta_ja_package_K_W|4|//416|1|package, standard footprint
hfe_ratio|4|200/290/450|1|IC 2 mA, VCE 5 V
hfe_10uA_ratio|4|/250/|1|IC 10 uA, VCE 5 V
hfe_match_ratio|5|0.9/1/|1|smaller over larger gain of the two, IC 2 mA, VCE 5 V
vbe_match_mV|5|//2|1|larger minus smaller VBE of the two, IC 2 mA, VCE 5 V
vce_sat_V|4|/50/200|0.001|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|4|/200/400|0.001|IC 100 mA, IB 5 mA
vbe_sat_V|4|/760/|0.001|IC 10 mA, IB 0.5 mA
vbe_sat_100mA_V|4|/910/|0.001|IC 100 mA, IB 5 mA
vbe_on_V|4|610/660/710|0.001|IC 2 mA, VCE 5 V
cob_pF|4|//1.5|1|VCB 10 V, IE 0, 1 MHz
cib_pF|4|/11/|1|VEB 0.5 V, IC 0, 1 MHz
ft_MHz|5|100/250/|1|IC 10 mA, VCE 5 V, f 100 MHz
icbo_nA|4|//15|1|VCB 30 V''',
  figs=[fig('vbeon',7,1,ONV(5),1,(loose(.1,1000),lin(.4,1)),['vbe_on_vs_ic'],label='Fig 5',crossing=True),fig('ft',7,2,'VCE 5 V',ends=(loose(1,100),loose(10,1000)),label='Fig 6',crossing=True)],
  gaps=dict(storage_time_ns='The sheet gives no switching times.',fall_time_ns='The sheet gives no switching times.',hfe_vs_ic='Drawn (Fig 2) without letters the reader can read; not taken over.',vce_sat_vs_ic='Drawn (Fig 4) without letters the reader can read; not taken over.',cob_vs_vcb='Drawn (Fig 7); not taken over.'),parts={'BCM847BS':{}}),
]
SHEETS += [
dict(file='2n5088',revision='2001 Fairchild Semiconductor, Rev. A, under an onsemi cover page',package=dict(name='TO-92 (Fairchild)',pins={'1':'E','2':'B','3':'C'},
    loc='p. 2 drawing, round side up: E, B, C from left to right seen on the flat side, leads down. The sheet numbers no pin; 1 to 3 are the usual TO-92 numbers in that order, as 2N3904',note='Through-hole; the sheet gives neither the body size nor a hole pattern.'),
  what='30 V 100 mA high-gain NPN transistor in TO-92',card=3,rows=limits('30','35','4.5','100').replace('|1|//','|2|//')+'''pd_W|2|//625|0.001|TA 25 C; derate 5.0 mW/C
tj_max_C|2|-55//150|1|operating and storage
theta_jc_K_W|2|//83.3|1|junction to case, face not stated
theta_ja_K_W|2|//200|1|junction to ambient
hfe_ratio|3|300//900|1|IC 0.1 mA, VCE 5.0 V
hfe_1mA_ratio|3|350//|1|IC 1.0 mA, VCE 5.0 V
hfe_10mA_ratio|3|300//|1|IC 10 mA, VCE 5.0 V, pulsed
vce_sat_V|3|//0.5|1|IC 10 mA, IB 1.0 mA
vbe_on_V|3|//0.8|1|IC 10 mA, VCE 5.0 V
ft_MHz|3|50//|1|IC 0.5 mA, VCE 5.0 V (the sheet prints "5.0 mA"), f 20 MHz
cob_pF|3|//4.0|1|VCB 5.0 V, IE 0, f 100 kHz; named collector-base capacitance
cib_pF|3|//10|1|VEB 0.5 V (printed VBE), IC 0, f 100 kHz
icbo_nA|3|//50|1|VCB 20 V, IE 0
iebo_nA|3|//50|1|VEB 3.0 V, IC 0
nf_dB|3|//3.0|1|IC 100 uA, VCE 5.0 V, RS 10 k ohm, 10 Hz to 15.7 kHz''',
  figs=[fig('hfe',4,(130.4,183.7,287.,285.6),ONV(5),3,(log(.01,100),lin(0,1200)),on('hfe_vs_ic','_125C','','_m40C'),label='Typical Pulsed Current Gain'),
        fig('vces',4,(344.9,184.4,502.9,287.4),SAT,20,(log(.1,100),lin(.01,.3)),on('vce_sat_vs_ic','_125C','','_m40C'),label='Collector-Emitter Saturation Voltage'),
        fig('vbes',4,(126.,364.4,287.5,470.6),SAT,1,(log(.1,100),lin(.1,1.1)),on('vbe_sat_vs_ic','_m40C','','_125C'),label='Base-Emitter Saturation Voltage'),
        fig('vbeon',4,(342.8,364.7,505.8,471.8),ONV(5),1,(log(.1,40),lin(.1,1.1)),on('vbe_on_vs_ic','_m40C','','_125C'),label='Base-Emitter ON Voltage')],
  gaps=NOSWITCH|dict(cob_vs_vcb='The sheet draws no capacitance.',body_mm='Not in the sheet.'),
  notes=['The figures are of the family 2N5088, MMBT5088, 2N5089, MMBT5089: the sheet does not say which gain grade is drawn.','The sheet names the three TO-92 leads but numbers none; the pin numbers here are the usual ones, 1 to 3 from left to right seen on the flat side with the leads down (E, B, C, as 2N3904).'],parts={'2N5088':{}}),
dict(maker='Central Semiconductor',folder='central',file='2N2219-19A',revision='R1 (31-July 2013)',package=dict(name='TO-39 (Central Semiconductor, REV: R1)',body_mm=[9.4,9.4,6.6],pins={'1':'E','2':'B','3':'C'},
    loc='p. 2 mechanical outline: diameter A and height D, maxima; lead code',note='Through-hole metal can; leads on a circle of 5.08 mm; the sheet gives no hole pattern and does not say what the can is connected to.'),
  what='40 V 800 mA NPN switching transistor in TO-39',rows=limits('40','75','6.0','800')+'''pd_W|1|//800|0.001|TA 25 C
pd_case_W|1|//3.0|1|TC 25 C
tj_max_C|1|-65//200|1|operating and storage
hfe_ratio|1|100//300|1|IC 150 mA, VCE 10 V
hfe_0A1m_ratio|1|35//|1|IC 0.1 mA, VCE 10 V
hfe_1mA_ratio|1|50//|1|IC 1.0 mA, VCE 10 V
hfe_10mA_ratio|1|75//|1|IC 10 mA, VCE 10 V
hfe_150mA_1V_ratio|1|50//|1|IC 150 mA, VCE 1.0 V
hfe_500mA_ratio|1|40//|1|IC 500 mA, VCE 10 V
vce_sat_V|1|//0.3|1|IC 150 mA, IB 15 mA
vce_sat_500mA_V|1|//1.0|1|IC 500 mA, IB 50 mA
vbe_sat_V|1|//1.2|1|IC 150 mA, IB 15 mA
vbe_sat_500mA_V|1|//2.0|1|IC 500 mA, IB 50 mA
ft_MHz|2|300//|1|IC 20 mA, VCE 20 V
cob_pF|2|//8.0|1|VCB 10 V, f 100 kHz
t_on_ns|2|//35|1|VCC 30 V, IC 150 mA, IB 15 mA
t_off_ns|2|//285|1|VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
icbo_nA|1|//10|1|VCB 60 V
icev_nA|1|//10|1|VCE 60 V, VEB 3.0 V
iebo_nA|1|//10|1|VEB 3.0 V''',figs=[],
  gaps={k:'Page 3 draws the typical curves as pictures; not digitized.' for k in ('hfe_vs_ic','vce_sat_vs_ic','vbe_on_vs_ic','cob_vs_vcb')}|{k:'The sheet gives the sum only: t_off_ns.' for k in ('storage_time_ns','fall_time_ns')}|dict(
    theta_ja_K_W='The sheet gives the power rating only.',cib_pF='Not in the table.'),parts={'2N2219A':{}}),
dict(maker='Motorola',file='C3197480',revision='REV 1, Motorola Small-Signal Transistors, FETs and Diodes Device Data p. 2-88 to 2-90',polarity='P',package=dict(name='TO-92 (TO-226AA, Motorola CASE 29-04 style 17)',body_mm=[5.2,4.19,5.33],pins={'1':'C','2':'B','3':'E'},
    loc='p. 1 pin drawing and symbol; p. 16 outline 029-04, style 17, body maxima',note='Through-hole; the sheet gives no hole pattern.'),
  what='{v} V 100 mA PNP amplifier transistor in TO-92',rows='''vceo_max_V|1|//{v}|1|collector to emitter, base open
vcbo_max_V|1|//{cb}|1|collector to base
vebo_max_V|1|//5.0|1|emitter to base
ic_max_A|1|//100|0.001|continuous
pd_W|1|//350|0.001|TA 25 C; derate 2.8 mW/C
pd_case_W|1|//1.0|1|TC 25 C; derate 8.0 mW/C
tj_max_C|1|-55//150|1|operating and storage
theta_ja_K_W|1|//357|1|junction to ambient
theta_jc_K_W|1|//125|1|junction to case, face not stated
hfe_ratio|2|{h}|1|IC 2.0 mA, VCE 5.0 V
{h0}vce_sat_V|2|/0.10/0.3|1|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|2|/0.25/|1|IC 100 mA, IB 5.0 mA
vbe_sat_V|2|/0.7/|1|IC 10 mA, IB 0.5 mA
vbe_sat_100mA_V|2|/1.0/|1|IC 100 mA, IB 5.0 mA
vbe_on_V|2|0.55/0.62/0.7|1|IC 2.0 mA, VCE 5.0 V
ft_MHz|2|/{ft}/|1|IC 10 mA, VCE 5.0 V, f 100 MHz
cob_pF|2|//6.0|1|VCB 10 V, 1 MHz; named common base capacitance
ices_nA|1|/0.2/15|1|VCE {i} V, VBE 0
ices_125C_uA|1|/0.2/4.0|1|VCE {i} V, VBE 0, 125 C; the typical value is printed in uA as here
nf_dB|2|/2.0/10|1|IC 0.2 mA, VCE 5.0 V, RS 2.0 k ohm, f 1.0 kHz''',
  figs=[fig('norm',3,0,ONV(10),2,(log(.2,200),log(.2,2)),['hfe_normalized_vs_ic'],label='Figure 1',crossing=True),fig('ft',3,2,ONV(10),1,(log(.5,50),log(20,400)),label='Figure 3',crossing=True),
        fig('cap',3,3,'',ends=(log(.4,40),log(1,10)),label='Figure 4',crossing=True)],
  gaps=NOSWITCH|dict(hfe_vs_ic='The sheet draws the gain normalized: hfe_normalized_vs_ic.',**{k:'Figure 2 draws all three voltages in one frame; not taken over.' for k in ('vce_sat_vs_ic','vbe_on_vs_ic')}),
  notes=['An old data-book sheet, served today by a distributor under the order code BC307CZL1; whether the part is still made is not known.'],
  parts={'BC307':dict(v='45',cb='50',h='120//800',h0='',ft='280',i='50'),**{m:dict(v=v,cb=cb,h=h,h0=f'hfe_10uA_ratio|2|/{a}/|1|IC 10 uA, VCE 5.0 V\nhfe_100mA_ratio|2|/{b}/|1|IC 100 mA, VCE 5.0 V\n',ft=ft,i=i)
    for m,v,cb,h,a,b,ft,i in (('BC307B','45','50','200/290/460','150','180','280','50'),('BC307C','45','50','420/500/800','270','300','280','50'),('BC308C','25','30','420/500/800','270','300','320','30'))}}),
dict(file='bc559',revision='BC559/D, August, 2006, Rev. 3, marked obsolete',polarity='P',package=CBE|dict(name='TO-92 (onsemi CASE 29-04 style 17)',loc='p. 5 case outline 029-04 issue AD, style 17, body maxima'),what='{v} V 100 mA low-noise PNP transistor in TO-92',rows='''vceo_max_V|2|//{v}|1|collector to emitter, base open
vcbo_max_V|2|//{cb}|1|collector to base
vebo_max_V|2|//5.0|1|emitter to base
ic_max_A|2|//100|0.001|continuous
pd_W|2|//625|0.001|TA 25 C; derate 5.0 mW/C
pd_case_W|2|//1.5|1|TC 25 C; derate 12 mW/C
tj_max_C|2|-55//150|1|operating and storage
theta_ja_K_W|2|//200|1|junction to ambient
theta_jc_K_W|2|//83.3|1|junction to case, face not stated
hfe_ratio|3|{h}|1|IC 2.0 mA, VCE 5.0 V
{h0}vce_sat_V|3|/0.075/0.25|1|IC 10 mA, IB 0.5 mA
vce_sat_100mA_V|3|/0.25/|1|IC 100 mA, IB 5.0 mA, pulsed
vbe_sat_V|3|/1.1/|1|IC 100 mA, IB 5.0 mA
vbe_on_V|3|0.55/0.62/0.7|1|IC 2.0 mA, VCE 5.0 V
vbe_on_10uA_V|3|/0.52/|1|IC 10 uA, VCE 5.0 V
vbe_on_100uA_V|3|/0.55/|1|IC 100 uA, VCE 5.0 V
ft_MHz|3|/250/|1|IC 10 mA, VCE 5.0 V, f 100 MHz
cob_pF|3|/2.5/|1|VCB 10 V, IE 0, 1 MHz
icbo_nA|2|//15|1|VCB 30 V, IE 0
icbo_125C_uA|2|//5.0|1|VCB 30 V, IE 0, 125 C
iebo_nA|2|//15|1|VEB 4.0 V, IC 0
nf_dB|3|/0.5/2.0|1|IC 200 uA, VCE 5.0 V, RS 2.0 k ohm, f 1.0 kHz''',
  figs=[fig('norm',4,0,ONV(10),2,(log(.2,200),log(.2,2)),['hfe_normalized_vs_ic'],label='Figure 1',crossing=True),fig('ft',4,2,ONV(10),1,(log(.5,50),log(10,500)),label='Figure 3',crossing=True),fig('cap',4,3,'',ends=(log(.4,40),log(1,10)),label='Figure 4',crossing=True)],
  gaps=NOSWITCH|dict(hfe_vs_ic='The sheet draws the gain normalized: hfe_normalized_vs_ic.',cib_pF='Not in the table; the typical curve is in cib_vs_veb.',**{k:'Figure 2 draws all three voltages in one frame; not taken over.' for k in ('vce_sat_vs_ic','vbe_on_vs_ic')}),
  notes=['onsemi marks the sheet obsolete; other makers sell a BC559 with data sheets of their own.'],
  parts={'BC559':dict(v='30',cb='30',h='120//800',h0=''),**{m:dict(v=v,cb=cb,h=h,h0=f'hfe_10uA_ratio|3|{a}|1|IC 10 uA, VCE 5.0 V\n') for m,v,cb,h,a in (('BC559B','30','30','180/290/460','100/150/'),('BC559C','30','30','380/500/800','100/270/'),('BC560C','45','50','380/500/800','100/270/'))}}),
dict(maker='ROHM',file='C190246',revision='20150527 - Rev.003',what='50 V 100 mA NPN digital transistor, built-in 4.7 k ohm series base and 47 k ohm base-emitter resistors, in SOT-323',
  package=dict(name='SOT-323 (ROHM UMT3, SC-70)',body_mm=[2.0,1.25,1.0],pins={'1':'E','2':'B (input, through R1)','3':'C'},loc='p. 1 inner circuit; p. 9 dimensions, middles of D and E, maximum of A',
    note="The sheet numbers the emitter 1 and the input 2, other than most makers' parts of this case: compare the pin places, not the numbers."),
  rows='''vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|0.001|collector current; the output current of the whole part has the same limit
vi_fwd_max_V|2|//30|1|input, forward: across R1 and the base
vi_rev_max_V|2|//5|1|input, reverse: across R1 and R2 or the emitter junction; the sheet prints -5
pd_W|2|//200|0.001|TA 25 C, each terminal on a reference land
tj_max_C|2|//150|1|junction
hfe_ratio|2|80//|1|IC 10 mA, VCE 5 V; of the whole part, its resistors included
vce_sat_V|2|/100/300|0.001|IC 5 mA, IB 0.25 mA into the input pin
vi_off_V|2|//0.5|1|VCE 5 V, IC 100 uA; the part is off at or below this
vi_on_V|2|1.3//|1|VCE 0.3 V, IC 5 mA; the part is on at or above this
ii_mA|2|//1.8|1|input current, input 5 V
iceo_nA|2|//500|1|VCE 50 V, input at 0 V
ft_MHz|2|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz; of the built-in transistor
r1_kohm|2|3.29/4.7/6.11|1|built in, from the input pin to the base
r2_kohm|1|/47/|1|built in, from the base to the emitter; nominal, p. 2 gives R2/R1 8 to 12, 10 typical''',figs=[],
  gaps=NOSWITCH|{k:'The curves are pictures, which the reader does not take.' for k in ('hfe_vs_ic','vce_sat_vs_ic')}|dict(vebo_max_V='The base is not a pin; the reverse limit of the input is vi_rev_max_V.',vbe_on_V='The base is behind R1; the input voltages are vi_off_V and vi_on_V.',
    vbe_on_vs_ic='The base is behind R1; the input voltage against current is a figure of the sheet.',cob_pF='The sheet gives no capacitances.',cib_pF='The sheet gives no capacitances.',cob_vs_vcb='The sheet draws none.',theta_ja_K_W='The sheet gives power ratings only.',
    lands_mm='The sheet draws the areas of the terminals and says that they are not a pattern of soldering pads.'),parts={'DTC143ZUA':{}}),
dict(maker='LRC',file='C150982',revision='LMUN22xxLT1G Series, 16 pages, undated',what='50 V 100 mA NPN digital transistor, built-in 2.2 k ohm series base and 47 k ohm base-emitter resistors, in SOT-23',
  package=dict(name='SOT-23 (TO-236, LRC)',body_mm=[2.92,1.3,1.11],pins={'1':'B (input, through R1)','2':'E','3':'C'},lands_mm=[[1,-.95,1.,.8,.9],[2,.95,1.,.8,.9],[3,0,-1.,.8,.9]],
    loc='p. 16 outline (A 2.80-3.04 and B 1.20-1.40 mm, middles, height C maximum) and footprint: pads 0.8 x 0.9 mm, pitch 1.9, rows 2.0 between centres; pins from the circuit on p. 1',note='Top view, y down, origin at the pattern centre.'),
  rows='''vceo_max_V|1|//50|1|collector to emitter
vcbo_max_V|1|//50|1|collector to base
ic_max_A|1|//100|0.001|continuous
pd_W|1|//246|0.001|TA 25 C, FR-4 board, minimum footprint
tj_max_C|2|-55//150|1|operating and storage
theta_ja_K_W|2|//508|1|FR-4 board, minimum footprint
hfe_ratio|2|80/140/|1|IC 5.0 mA, VCE 10 V; of the whole part, its resistors included
vce_sat_V|2|//0.25|1|IC 10 mA, IB 1 mA
vol_V|3|//0.2|1|VCC 5.0 V, VB 2.5 V, RL 1.0 k ohm
voh_V|3|4.9//|1|VCC 5.0 V, VB 0.5 V, RL 1.0 k ohm
icbo_nA|2|//100|1|VCB 50 V, IE 0
iceo_nA|2|//500|1|VCE 50 V, IB 0
iebo_mA|2|//0.2|1|VEB 6.0 V, IC 0
r1_kohm|3|1.54/2.2/2.86|1|built in, from the input pin to the base
r1_r2_ratio|3|0.038/0.047/0.056|1|R1 divided by R2''',figs=[],
  gaps=NOSWITCH|{k:'The sheet draws curves for other types of the series, none for LMUN2235LT1G.' for k in ('hfe_vs_ic','vce_sat_vs_ic','cob_vs_vcb')}|dict(vebo_max_V='The base is not a pin; the sheet gives no reverse limit of the input.',vbe_on_V='The base is behind R1; the table gives output levels for one input voltage (vol_V, voh_V).',
    vbe_on_vs_ic='The base is behind R1.',cob_pF='Not in the sheet for this type.',cib_pF='Not in the sheet.',ft_MHz='The sheet gives no transition frequency.'),parts={'LMUN2235LT1G':{}}),
dict(maker='LRC',file='C5383045',revision='Rev.B Jun. 2022',what='50 V 100 mA NPN digital transistor, built-in 10 k ohm series base and 10 k ohm base-emitter resistors, in SOT-23',
  package=dict(name='SOT-23 (TO-236, LRC)',body_mm=[2.9,1.3,1.11],pins={'1':'B (input, through R1)','2':'E','3':'C'},lands_mm=[[1,-.95,1.,.8,.9],[2,.95,1.,.8,.9],[3,0,-1.,.8,.9]],
    loc='p. 5 outline (D and E nominal, height A maximum) and soldering footprint: pads 0.8 x 0.9 mm, pitch 1.9, rows 2.0 between centres; pins from the circuit on p. 1',note='Top view, y down, origin at the pattern centre.'),
  rows='''vceo_max_V|1|//50|1|collector to emitter
vcbo_max_V|1|//50|1|collector to base
ic_max_A|1|//100|0.001|continuous
vi_fwd_max_V|1|//40|1|input voltage forward, "Vin" of the marking table
vi_rev_max_V|1|//10|1|input voltage reverse, "Vin" of the marking table
pd_W|1|//246|0.001|TA 25 C, FR-5 board, minimum pad; derate 1.5 mW/C
tj_max_C|1|-55//150|1|junction and storage
theta_ja_K_W|1|//508|1|FR-5 board, minimum pad
hfe_ratio|2|35/60/|1|IC 5.0 mA, VCE 10 V; of the whole part, its resistors included
vce_sat_V|2|//0.25|1|IC 10 mA, IB 0.3 mA
vi_on_V|2|3.0//|1|IC 10 mA, VCE 0.3 V; the part is on at or above this
vi_off_V|2|//0.5|1|IC 100 uA, VCE 5 V; the part is off at or below this
vol_V|2|//0.2|1|VCC 5.0 V, VB 2.5 V, RL 1.0 k ohm
voh_V|2|4.9//|1|VCC 5.0 V, VB 0.5 V, RL 1.0 k ohm
icbo_nA|2|//100|1|VCB 50 V, IE 0
iceo_nA|2|//500|1|VCE 50 V, IB 0
iebo_mA|2|//0.5|1|VEB 6.0 V, IC 0
r1_kohm|2|7/10/13|1|built in, from the input pin to the base
r1_r2_ratio|2|0.8/1/1.2|1|R1 divided by R2''',
  figs=[fig('hfe',3,1,ONV(10),.01,names=on('hfe_vs_ic','_150C','_85C','','_m55C'),x=1,label='DC Current Gain',crossing=True),fig('cap',3,3,'1 MHz',names=['cob_vs_vcb'],y=1e12,label='Capacitance vs. VR',crossing=True)],
  gaps=NOSWITCH|dict(vebo_max_V='The base is not a pin; the reverse limit of the input is vi_rev_max_V.',vbe_on_V='The base is behind R1; the input voltages are vi_off_V and vi_on_V.',vbe_on_vs_ic='The base is behind R1; the input voltage against current is drawn on p. 3 and not taken over.',
    vce_sat_vs_ic='Drawn on p. 3; not taken over.',cob_pF='Not in the table; typical curve in cob_vs_vcb.',cib_pF='Not in the sheet.',ft_MHz='The sheet gives no transition frequency.'),parts={'LMUN2211LT1G':{}}),
dict(maker='ROHM',folder='rohm',file='dtc014tubtl-e',revision='20160426 - Rev.003',what='50 V 100 mA NPN digital transistor, a built-in 10 k ohm series base resistor and no base-emitter resistor, in {pk}',
  package={'by part':{m:dict(name=n,body_mm=b,pins={'1':'B (input, through R1)','2':'E','3':'C'},loc=f'p. {q} dimensions D and E middles, height A maximum; pins from the circuit on p. 1',note='The sheet draws the areas of the terminals and says that they are not a pattern of soldering pads.')
    for m,n,b,q in (('DTC014TM','SOT-723 (SC-105AA, ROHM VMT3)',[1.2,.8,.55],4),('DTC014TEB','SOT-416FL (SC-89, ROHM EMT3F)',[1.6,.86,.85],5),('DTC014TUB','SOT-323FL (SC-85, ROHM UMT3F)',[2.0,1.25,1.05],6))}},
  rows='''vceo_max_V|2|//50|1|collector to emitter
vcbo_max_V|2|//50|1|collector to base
vebo_max_V|2|//5|1|emitter to base pin
ic_max_A|2|//100|0.001|continuous, of the built-in transistor
pd_W|2|//{pd}|0.001|TA 25 C, each terminal on a reference land
tj_max_C|2|//150|1|
hfe_ratio|2|100//600|1|IC 5 mA, VCE 10 V
vce_sat_V|2|/50/150|0.001|IC 5 mA, IB 0.5 mA
ft_MHz|2|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz; of the built-in transistor
icbo_nA|2|//500|1|VCB 50 V
iebo_nA|2|//500|1|VEB 4 V
r1_kohm|2|7/10/13|1|built in, from the base pin to the base; there is no base-emitter resistor''',figs=[],
  gaps=NOSWITCH|{k:'Drawn on p. 3 as a picture; not digitized.' for k in ('hfe_vs_ic','vce_sat_vs_ic','vbe_on_vs_ic')}|dict(vbe_on_V='The base is behind R1; the sheet gives no input voltage limits, only the typical curve on p. 3.',cob_pF='Not in the sheet.',cob_vs_vcb='The sheet draws none.',cib_pF='Not in the sheet.',
    theta_ja_K_W='Not in the sheet; it gives the power limit pd_W at 25 C and a junction limit of 150 C.',lands_mm='The sheet draws terminal areas and says they are not a pattern of soldering pads.'),
  notes=['No resistor from base to emitter: the driver must pull the input low.'],parts={'DTC014TM':dict(pd='150',pk='SOT-723'),'DTC014TEB':dict(pd='150',pk='SOT-416FL'),'DTC014TUB':dict(pd='200',pk='SOT-323FL')}),
]
PARTS = {mpn:(s,col) for s in SHEETS for mpn,col in s['parts'].items()}
UNIT = {'hfe':('ic_A','hfe_ratio'),'norm':('ic_A','hfe_normalized_ratio'),'vce':('ic_A','vce_V'),'vbe':('ic_A','vbe_V'),'ft_':('ic_A','ft_MHz'),'vi_':('ic_A','vi_V'),'cob':('vcb_V','c_pF'),'cib':('veb_V','c_pF')}
FIGURES = {}
THROUGH = re.compile(r'TO-(?!236|243|252|253|261|263)|E-Line|SC-(43|64|67|72)|[23]-|case ')          # cases with leads for holes


def guided(fig,guide,near=.012,step=.004):
    """{curve: points} where curves cross or a label interrupts them: guide = {curve: [(x, y)]}, a rough course read by eye. It only
    chooses: a piece of the drawing goes to the curve it follows from end to end within `near` of the frame, and the points, one per
    `step` of the axis, are the drawing's; what follows none (arrow heads, letters) is left out."""
    fx,fy = figcurves.unit(fig)
    course = {n:[(fx(a),fy(b)) for a,b in g] for n,g in guide.items()}
    def off(q,g):
        out = []
        for (xa,ya),(xb,yb) in zip(g,g[1:]):
            t = min(max(((q[0]-xa)*(xb-xa)+(q[1]-ya)*(yb-ya))/((xb-xa)**2+(yb-ya)**2),0.),1.)
            out.append(math.hypot(q[0]-xa-t*(xb-xa),q[1]-ya-t*(yb-ya)))
        return min(out)
    got = {n:{} for n in course}
    for t in fig['traces']:
        far = {n:max(off((fx(x),fy(y)),g) for x,y in t['points']) for n,g in course.items()}
        n = min(far,key=far.get)
        if far[n]<=near:
            for (xa,ya),(xb,yb) in zip(t['points'],t['points'][1:]):
                pa,pb = fx(xa),fx(xb)
                for i in range(math.ceil(min(pa,pb)/step),math.floor(max(pa,pb)/step)+1):
                    if pa!=pb:
                        w = (i*step-pa)/(pb-pa)
                        got[n].setdefault(i,[]).append(fy(ya)+w*(fy(yb)-fy(ya)))
    x0,x1,y0,y1 = fig['limits']
    back = lambda kind,a,b,v:a*(b/a)**v if kind=='log' else a+(b-a)*v
    return {n:[(back(fig['x'],x0,x1,i*step),back(fig['y'],y0,y1,sum(v)/len(v))) for i,v in sorted(c.items())] for n,c in got.items()}


def drawn(pdf,f):
    """{curve key: [(x, y)]} of one declared figure, with the figure and its caption number."""
    key = (str(pdf),f['page'],repr(f['ends']),repr(f['how']))
    if isinstance(f['place'],tuple):                    # a frame in page points, where no reader parts the plots; curves are strokes of 1 pt
        g,cs = figauto.boxed(pdf,f['page'],f['place'],f['ends'],len(f['names']),1.)
        return named(f,g,cs)
    if key not in FIGURES:
        FIGURES[key] = figvec.figures(str(pdf),f['page'],tol=.03,ends={'':f['ends']} if f['ends'] else None,**f['how'])
    figs = FIGURES[key]
    g = figs[f['place']] if f['place']<len(figs) else {'title':'','error':f'only {len(figs)} figures'}
    if 'limits' not in g:
        raise ValueError(f"p. {f['page']} figure {f['place']} ({g['title'][:40]}): {g['error']}")
    if f.get('guide'):
        return guided(g,f['guide']),g,f['label']
    cs = figcurves.chains(g,lap=.03) if f['how'].get('ribbons') or f['chained'] else figcurves.curves(g)      # ribbons: drawn as filled outlines
    return named(f,g,cs)


def named(f,g,cs):
    """The curves of a figure under their declared names, by their order at `at`."""
    at = f['at'] if f['at'] is not None else max(c[0][0] for c in cs)
    here = sorted((c for c in cs if c[0][0]<=at<=c[-1][0]),key=lambda c:-abs(figcurves.value(c,at)))
    if len(here)!=len(f['names']):
        raise ValueError(f"p. {f['page']} figure {f['place']}: {len(here)} curves at {at:g}, {len(f['names'])} named; they start at {[round(c[0][0],5) for c in cs]}")
    if f['names']==['cib_vs_veb','cob_vs_vcb']:         # the emitter junction is drawn to about 5 V, the collector junction further
        here.sort(key=lambda c:c[-1][0])
    if f['swap']:                                       # drawn as current over voltage
        here = [[(b,a) for a,b in c] for c in here]
        g = {**g,'limits':(*g['limits'][2:],*g['limits'][:2]),'x':g['y'],'y':g['x']}
        if f.get('floor') and g['x']=='linear':         # a current this near zero is below what the drawing resolves
            here = [[q for q in c if q[0]>g['limits'][1]/200] for c in here]
    return {n:c for n,c in zip(f['names'],here) if n},g,f['label'] or 'Figure '+re.search(r'Fig(?:ure|\.)? ?(\d+)',g['title'])[1]


def condition(cond,key):
    """(VCE or None, IC/IB or None) a curve was drawn at."""
    if 'sat' in key:
        return None,float(re.search(r'IC/IB (\d+)',cond)[1])
    return (float(re.search(r'VCE (\d+)',cond)[1]) if re.search(r'VCE \d',cond) else None),None


def same_bias(curve,row,key):
    """Whether a table row was tested at the collector voltage, or the ratio IC/IB, its curve was drawn at; True where the curve has neither."""
    volts = lambda t:float(m[1]) if (m := re.search(r'V(?:CE|CB) ([\d.]+) V',t)) else None
    if 'sat' in key:
        ib = amps(row.replace('IB ','IC ',1).split(',',1)[-1].replace(' IB ',' IC ')) if ' IB ' in row else None
        drawn = re.search(r'IC/IB ([\d.]+)',curve)
        return not drawn or bool(ib) and abs(amps(row)/ib/float(drawn[1])-1)<.02
    return key[0]=='c' or volts(curve) is None or volts(row)==volts(curve)


def amps(text):
    m = re.search(r'IC ([\d.]+) ([um]?)A',text)
    return float(m[1])*{'u':1e-6,'m':1e-3,'':1}[m[2]] if m else None


def on_curve(points,x):
    v = figcurves.value([(math.log(a),b) for a,b in points],math.log(x)) if points[0][0]>0 else None
    return v


def record(mpn,cache,parts=None):
    s,col = (parts or PARTS)[mpn]
    polarity = s.get('polarity','N')
    maker = s.get('maker','onsemi')
    pdf = cache/s.get('folder','onsemi' if maker=='onsemi' else 'lcsc')/(s['file']+'.pdf') if 'read' not in s else cache/(s['file']+'.pdf')
    url = f"https://www.onsemi.com/pdf/datasheet/{s['file']}-d.pdf" if maker=='onsemi' else next(f for f in (pdf.with_suffix('.url'),Path(f'{pdf}.url')) if f.exists()).read_text().strip()
    fill = lambda t:re.sub(r'\{(\w+)\}',lambda m:col[m[1]],t)
    rows = s['read'](pdf,fill(s['rows'])) if 'read' in s else declared(pdf,fill(s['rows']).strip())     # read: partgen_bjt_makers.py, whose file names its folder
    for k,p in rows.items():
        p['loc'] = re.match(r'p\. \d+',p['loc'])[0]+(' Maximum ratings' if re.match(r'(vceo|vcbo|vebo|ic|icm|ib|io|vi_fwd|vi_rev)_(max_)?[AV]|tj_|pd_',k) else ' Thermal characteristics' if k.startswith('theta') else ' Figure 1' if k.startswith('r_base') else ' Summary' if k=='r2_kohm' else ' Electrical characteristics')
    p = {}
    for k,row in rows.items():
        p[k] = row
        note = dict(src='ds',loc=row['loc'],method='text')
        if k=='hfe_ratio':
            p['hfe_at_A'] = dict(typ=amps(row['cond']),cond='collector current of hfe_ratio',**note)
        if k=='vce_sat_V':
            ib = float(re.search(r'IB ([\d.]+) mA',row['cond'])[1])*1e-3
            p['vce_sat_at_A'] = dict(typ=amps(row['cond']),cond='collector current of vce_sat_V',**note)
            p['vce_sat_beta_ratio'] = dict(typ=sig(amps(row['cond'])/ib,4),cond='IC/IB of vce_sat_V',**{**note,'method':'computed'})
    C,notes,gaps = {},[],dict(s.get('gaps',{}))
    for f in s['figs']:
        got,g,name = drawn(pdf,f)
        for key,c in got.items():
            x,y = UNIT['norm' if 'normal' in key else key[:3]]
            t = re.search(r'_(m?\d+)C$',key)
            t = int(t[1].replace('m','-')) if t else 25
            cond = f['cond']
            if ';' in cond:
                cond = 'IC/IB '+re.search(r'IC/IB (\d+)',cond)[1] if 'sat' in key else 'VCE '+re.search(r'VCE (\d+)',cond)[1]+' V'
            if '_1V' in key:
                cond = 'VCE 1 V'
            few,e = figread.fewer([q for q in c if not f['start'] or q[0]>=f['start']],g)
            pts = [[sig(abs(a)*f['x']),sig(abs(b)*f['y'])] for a,b in few]
            pts = [q for i,q in enumerate(pts) if not i or q[0]>pts[i-1][0]]
            C[key] = dict(x=x,y=y,points=pts,cond=', '.join(q for q in (cond,f'{t} C','typical') if q),method='digitized',src='ds',loc=f"p. {f['page']} {name}",uncertainty='line vertices read from the PDF vectors, axes from the grid; '+(f['wide']+'; ' if f['wide'] else '')+figread.said(e))
    # curve against table
    where = {'hfe':'hfe_vs_ic','ft_':'ft_vs_ic'}
    for k,row in p.items():
        key = 'vbe_on_vs_ic' if k.startswith('vbe_on') else 'vbe_sat_vs_ic' if k.startswith('vbe_sat') else 'vce_sat_vs_ic' if k.startswith('vce_sat') else 'cob_vs_vcb' if k=='cob_pF' else 'cib_vs_veb' if k=='cib_pF' else where.get(k[:3])
        if key not in C or k.endswith(('_at_A','beta_ratio')) or 'MHz_ratio' in k or 'match' in k or not same_bias(C[key]['cond'],row['cond'],key):
            continue
        x = float(re.search(r'V(?:CB|EB|BE) ([\d.]+) V',row['cond'])[1]) if key[0]=='c' else amps(row['cond'])
        v = figcurves.value(C[key]['points'],x)
        if v is None:
            continue
        lo,hi,typ = row.get('min'),row.get('max'),row.get('typ')
        if typ and abs(v/typ-1)>.15:
            notes.append(f'{k}: the typical curve ({C[key]["cond"]}) reads {sig(v,3):g}, the table {typ:g} typical ({row["cond"]}): {key}, the figure and the table disagree.')
        elif hi and v>hi*1.02 or lo and v<lo*.98:
            notes.append(f'{k}: the typical curve ({C[key]["cond"]}) reads {sig(v,3):g}, outside the table limit of {hi if hi and v>hi else lo:g} ({row["cond"]}): {key}, the figure and the table disagree.')
    date = lambda path:datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
    source = lambda i,kind,url,rev,path:dict(id=i,kind=kind,url=url,revision=rev,retrieved=date(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    sources,models = [source('ds','datasheet',url,s['revision'],pdf)],[]
    if 'card' in s:             # the sheet prints the model card itself
        printed = partgen_fet.text(pdf,s['card'])
        words = re.search(r'Spice Model\s+(NPN|PNP) *(\([^)]*\))',printed)
        cards = spicebjt.read(f".model {mpn} {words[1]} {' '.join(words[2].split())}")
        sources.append(source('model','model',url,f"SPICE card printed on p. {s['card']} of the data sheet",pdf))
        notes.append('The model printed in the data sheet against its curves, 25 C. '+'. '.join(evaluate(p,C,cards,mpn,pdf))+'.')
        models.append(dict(kind='spice',url=url,note=f"The card is printed on p. {s['card']}; key values in params model_*, terminal curves evaluated in curves *_model."))
    elif 'model' in col:
        path = cache/'onsemi'/(col['model']+'.lib')
        cards = spicebjt.read(path.read_text(errors='replace'))
        if any(c['type']!=polarity for c in cards.values()):
            raise ValueError(f'{path.name}: polarity')
        url = f"https://www.onsemi.com/download/models/lib/{col['model']}.lib"
        name = ', '.join(cards)
        sources.append(source('model','model',url,f'onsemi PSpice library, .model {name}, as served',path))
        said = evaluate(p,C,cards,name,path)
        notes.append('Maker\'s model against the data sheet curves, 25 C. '+'. '.join(said)+'.')
        models.append(dict(kind='spice',url=url,note=f'.model {name}; key values in params model_*, terminal curves evaluated in curves *_model; get the whole card from the maker. Not committed.'))
    else:
        gaps['spice_model'] = 'The sheet names no SPICE model and none was fetched.' if maker!='onsemi' else 'onsemi\'s model library path returned no file under this part\'s name'+('; the TIP120 file covers the 60 V NPN type only.' if s['file']=='tip120' else '.')
    if 'lands_mm' not in s['package'].get('by part',{mpn:s['package']})[mpn] and 'lands_mm' not in gaps:
        gaps['lands_mm'] = 'Through-hole part: the data sheet gives no hole pattern.' if THROUGH.match(next(iter(s['package'].get('by part',{'':s['package']}).values()))['name']) else 'The data sheet gives no pad layout.'
    if 'vbe_on_V' not in p and ('vbe_on_V' not in gaps or any(k.startswith('vbe_sat') for k in p)):
        gaps['vbe_on_V'] = 'The table limits VBE(sat) only (vbe_sat_V)'+('; the typical curve is in vbe_on_vs_ic.' if 'vbe_on_vs_ic' in C else '.')
    if 'cib_pF' not in p and 'cib_pF' not in gaps:
        gaps['cib_pF'] = 'Not in the table'+('; the typical curve is in cib_vs_veb.' if 'cib_vs_veb' in C else '.')
    gaps['stock'] = 'No distributor listing looked up.'
    gaps = [dict(key=k,reason=v) for k,v in gaps.items() if k not in p and k not in C]
    h,v = p['hfe_ratio'],p.get('vce_sat_V')
    sat = f"VCE(sat) {v['max']:g} V max ({v['cond'].split(', pulsed')[0]})" if v else 'no saturation voltage in the sheet'
    summary = (f"{mpn}: {fill(s['what'])}; hFE {h['min']:g}"+(f"-{h['max']:g}" if 'max' in h else ' or more')+f" ({h['cond'].split(',')[0]}), {sat}, "
        +('maker SPICE model evaluated.' if models else 'no SPICE model.'))
    return dict(schema='haslam.part/1',mpn=mpn,manufacturer=maker,**{'class':'bjt'},polarity=polarity,status='research record',summary=summary,family=s.get('family') or f"{maker} {s['file'].upper() if maker=='onsemi' else mpn}",variants=[],sources=sources,
        package={**s['package'].get('by part',{mpn:s['package']})[mpn],'src':'ds'},params=p,curves=C,models=models,gaps=gaps,notes=s.get('notes',[])+([NORMAL] if 'hfe_normalized_vs_ic' in C else [])+notes)


def evaluate(p,C,cards,name,path):
    """Adds the model's key values and terminal curves; returns how far they lie from the drawn ones."""
    first,*rest = cards.values()
    if rest:                # onsemi's Darlington macro model: Q1 C B 4, Q2 C 4 E area, R1 B 4, R2 4 E
        t = path.read_text(errors='replace')
        area = float(re.search(r'^Q2 1 4 3 \S+ ([\d.]+)',t,re.M)[1])
        r1,r2 = float(re.search(r'^R1 2 4 (\S+)',t,re.M)[1]),float(re.search(r'^R2 4 3 (\S+)',t,re.M)[1])
        card = spicebjt.Darlington(first,rest[0],area,r1,r2)
    else:
        card = first
    say = dict(src='model',loc=f'.model {name}',method='model')
    if not rest:
        for key,arg,k in (('is_A','is',1),('bf_ratio','bf',1),('tf_ns','tf',1e9),('tr_ns','tr',1e9),('cje_pF','cje',1e12),('cjc_pF','cjc',1e12)):
            if first.get(arg):
                p['model_'+key] = dict(typ=sig(first[arg]*k,6),cond=f'.model {name}: {arg.upper()}',**say)
    said = []
    top = p['ic_max_A']['max']
    for key in ('hfe_vs_ic','vbe_on_vs_ic','vce_sat_vs_ic','vbe_sat_vs_ic'):
        for t in (25,125,150):
            full = key+TAG(t)
            if full not in C:
                continue
            vce,ratio = condition(C[full]['cond'],key)
            if vce is None and ratio is None:
                vce = 1.
            pts = []
            for i,_ in C[full]['points']:
                if i>2*top or rest and len(C[full]['points'])>12 and i not in [q[0] for q in C[full]['points'][::3]]:
                    continue
                try:
                    out = spicebjt.saturated(card,i,ratio,t) if ratio else spicebjt.active(card,i,vce,t)
                except (ValueError,AttributeError):
                    continue
                pts.append([i,sig(i/out[0] if key[0]=='h' else out[0] if key[:3]=='vce' else out[1])])
            if len(pts)<2:
                continue
            C[full+'_model'] = dict(x='ic_A',y=C[full]['y'],points=pts,cond=f"{'IC/IB %g'%ratio if ratio else 'VCE %g V'%vce}, {t} C, maker's model by the Gummel-Poon equations",method='model',src='model',loc=f'.model {name}')
            if t==25:
                drawn_at = dict(map(tuple,C[full]['points']))
                near = [(i,v,drawn_at[i]) for i,v in pts if .001*top<=i<=top]
                if near:
                    i,v,c = max(near,key=lambda q:abs(q[1]/q[2]-1) if key[0]=='h' else abs(q[1]-q[2]))
                    label = {'hfe':'hFE','vbe':'VBE','vce':'VCE(sat)'}[key[:3]]+(' on' if 'on' in key[:6] else ' saturated' if key.startswith('vbe') else '')
                    said.append(f'{label}: largest gap from 0.1 % to 100 % of rated IC at {i:g} A, model {sig(v,3):g}, curve {sig(c,3):g}')
    if not rest:
        for key,which in (('cob_vs_vcb','c'),('cib_vs_veb','e')):
            if key in C:
                pts = [[v,sig(spicebjt.junction(card,which,v)*1e12)] for v,_ in C[key]['points']]
                C[key+'_model'] = dict(x=C[key]['x'],y='c_pF',points=pts,cond='depletion capacitance of the maker\'s model, without package capacitance',method='model',src='model',loc=f'.model {name}')
                (v,m),(_,c) = max(zip(pts,C[key]['points']),key=lambda q:abs(q[0][1]/q[1][1]-1))
                said.append(f'{key[:3].capitalize()}: up to {m/c-1:+.0%} (at {v:g} V)'+(', so take it from the curve, not from the model' if abs(m/c-1)>.5 else ''))
    if not said:            # normalized gain only: compare at the table's point
        said.append('no comparable curve')
    vce = float(re.search(r'VCE ([\d.]+)',p['hfe_ratio']['cond'])[1])
    i = p['hfe_at_A']['typ']
    h = i/spicebjt.active(card,i,vce)[0]
    row = p['hfe_ratio']
    inside = row.get('min',0)<=h<=row.get('max',1e9)
    p['model_hfe_ratio'] = dict(typ=sig(h,4),cond=row['cond']+', 25 C; evaluated from the maker\'s model',**say)
    said.append(f'hFE at the table\'s {i:g} A, {vce:g} V: model {sig(h,3):g}, '+('inside' if inside else 'OUTSIDE')+' the limits')
    return said


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'bjt')
    a = a.parse_args(argv)
    a.out.mkdir(parents=True,exist_ok=True)
    bad = 0
    for mpn in PARTS if 'all' in a.part else a.part:
        try:
            rec = json.loads(json.dumps(junction.absolute(record(mpn,a.cache))))
            problems = partlib.check(modelcheck.state(rec),a.out/partlib.filename(mpn))+[f'missing {k}' for k in partlib.missing(rec)]
        except ValueError as e:
            problems = [str(e)]
        if problems:
            print(f'FAILED {mpn}: {problems}')
            bad += 1
            continue
        partlib.write(a.out/partlib.filename(mpn),rec)
        print(rec['summary'])
        for n in rec.get('notes',[]):
            print('   -',n)
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
