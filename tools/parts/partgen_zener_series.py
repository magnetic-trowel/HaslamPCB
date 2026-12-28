# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of the parts library (class `zener`) from the Zener series sheets of many makers, a few voltages of each series.

    python partgen_zener_series.py CACHE_DIR SERIES [SERIES ...] | all [--check]

CACHE_DIR/<folder>/<file>.pdf holds each sheet with its address in `<file>.pdf.url`; nothing is downloaded and nothing from the
cache is committed. Each entry of S names the columns of the maker's table (and in `at` its temperature, if that is not 25 C); a row is parsed, not retyped, and a line that starts
like a type but does not have all the columns is printed. `take` lists the nominal voltages that get a record: the series
is what counts as independent evidence, not the number of its voltages.

Figures over the nominal voltage (impedance at several currents, capacitance at several biases, temperature coefficient) give
each record what they say at its voltage; `vz_vs_iz` is then the integral of the typical impedance (partgen_zener.integral).
Where a sheet draws the breakdown of named types, the record holds the curve of its own type, and the curve must lie
within the table's limits at the test current; one that does not is left out, and the gap says so.
"""
import argparse
import datetime
import functools
import hashlib
import json
import math
import re
from pathlib import Path

import figauto
import figcurves

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import declared
from partgen_onsemi_diode import AXIAL,DO35,TWO
from partgen_regulator import STOCK,sig
from partgen_zener import KA,_f,at,integral,rising,text

L,N = lambda a,b:('log!',a,b),lambda a,b:('linear!',a,b)
USUAL = (3.3,5.1,6.8,12.,18.,24.,36.)
S = {}
RATING = ('pd_W','tj_max_C','ppk_W')


def sot(name,body,row,pitch,w,h,note=None):
    """SOT-23 with the anode at 1 and the cathode alone on the other side: rows `row` apart, pads w across the rows, h along them."""
    return dict(name=name,body_mm=body,pins={'1':'anode','2':'not connected','3':'cathode'},
        lands_mm=[[1,-row/2,-pitch,w,h],[2,-row/2,pitch,w,h],[3,row/2,0.,w,h]],note=note)


def two(name,body,pitch,w,h,note=None):
    return dict(name=name,body_mm=body,pins=KA,lands_mm=TWO(pitch,w,h),note=note)


BAND = 'Pin numbers assigned here (cathode = 1); the sheet marks the cathode by a band only.'
NUMBERS = 'Pin numbers assigned here as usual for SOT-23; the sheet draws the diode from the left lead of the pair to the single lead and prints no numbers.'


def typical(vf='0.9',ma='10',page=1,pd='500',theta=None,tj='-65//150',cond='25 C',pd_cond='25 C ambient',theta_cond='junction to ambient',vf_page=None,theta_kind='typ'):
    """The ratings common to all types as rows of partgen_fet.declared."""
    out = [f'pd_W|{page}|//{pd}|.001|{pd_cond}',f'tj_max_C|{page}|{tj}|1|junction temperature',f'vf_V|{vf_page or page}|//{vf}|1|{ma} mA, {cond}',f'vf_at_mA|{vf_page or page}|//{ma}|1|test current of vf_V']
    if theta:
        out.append(f'theta_ja_K_W|{page}|'+(f'/{theta}/' if theta_kind=='typ' else f'//{theta}')+f'|1|{theta_cond}')
    return '\n'.join(out)


# ---------------------------------------------------------------- the sheets
NO_TC = 'neither the table nor a figure of the sheet gives a temperature coefficient'
NO_CJ = 'the sheet gives no capacitance'
NO_VF = {k:'the sheet gives no forward voltage; without it no simulation model can be built from this record' for k in ('vf_V','vf_at_mA')}
MINMAX = ('150 min','150','70 min','70','25 min',25,'0 min','0')      # lines of a forward figure with a minimum and a maximum at each temperature, by rising voltage at 2 mA
STEP = 'the lines of {} step between {} and {} V, near this voltage, so that one value cannot be read'
TSC = dict(folder='tsc',maker='Taiwan Semiconductor',model='no SPICE model is named in the sheet; the maker\'s model pages were not searched')
S['ts-bzt52c'] = dict(TSC,suffix=' RHG',file='BZT52C_SER',revision='Version G1804',printed='G1804',rx=r'(BZT52C\w+)',cols='mark vmin nom vmax izt zzt zzk izk ir vr',pages=(2,),
    family='Taiwan Semiconductor BZT52C series, Zener diode, 500 mW',what='500 mW Zener diode',package=two('SOD-123F (Taiwan Semiconductor)',[2.7,1.7,1.15],2.86,1.34,1.8,BAND),
    land='p. 6 package outline SOD-123F, maxima; suggested pad layout: pads 1.34 x 1.80 mm, centres 2.86 mm, 4.20 mm over both',rows=typical('1',theta='350'),
    zz=(5,'^^Fig.6',(L(1,100),L(1,1000)),5.,(1,5),(1.95,60)),zzlines=3,     # the reader mixes the 20 mA line with its neighbours
    cj=(5,'^^Fig.5',(L(1,100),L(1,1000)),20.,(1,'half'),(2.4,44),(9.5,12.5)),vf=(4,'^^Fig.1',(N(.4,1.2),L(1,1000))),
    why=dict(zz_vs_iz='only the 5 mA and 20 mA lines of Fig. 6 reach this voltage, and the reader does not separate the 20 mA line',tempco_mV_K=NO_TC,vz_vs_iz='the impedance lines of Fig. 6 do not cover this voltage at two currents, and the breakdown curves of Fig. 2 and 3 carry no names'))
S['ts-mmsz52b'] = dict(TSC,suffix=' RHG',file='MMSZ5221B_SER',revision='Version I2503',printed='I2503',rx=r'(MMSZ52\d\dB)',cols='mark vmin nom vmax izt zzt zzk izk ir vr',pages=(2,),
    family='Taiwan Semiconductor MMSZ52xxB series, Zener diode, 500 mW',what='500 mW Zener diode',package=two('SOD-123F (Taiwan Semiconductor)',[2.7,1.7,1.15],3.3,.8,.8,BAND),
    land='p. 6 package outline SOD-123F, maxima; suggested pad layout: pads 0.80 x 0.80 mm, gap 2.50, centres 3.30, 4.10 mm over both',rows=typical('0.9',theta='330'),
    zz=(5,'^^Fig.6',(L(1,100),L(1,1000)),5.,(1,5,20),(3.,69)),cj=(5,'^^Fig.5',(L(1,100),L(1,1000)),20.,(1,'half'),(2.6,48),(10.9,14)),vf=(4,'^^Fig.1',(N(.4,1.2),L(1,1000))),
    why=dict(tempco_mV_K=NO_TC,vz_vs_iz='the impedance lines of Fig. 6 end at 70 V, and the breakdown curves of Fig. 2 and 3 carry no names'))
S['ts-bzv55c'] = dict(TSC,suffix=' L0G',file='BZV55C_SER',revision='Version H2301',printed='H2301',rx=r'(BZV55C\w+)',cols='vmin nom vmax izt zzt zzk izk ir vr',pages=(2,),
    family='Taiwan Semiconductor BZV55C series, hermetically sealed glass Zener diode, 500 mW',what='500 mW Zener diode',package=two('MiniMELF (Taiwan Semiconductor MMELF)',[3.7,1.6,1.6],3.5,1.25,2.,BAND),
    land='p. 5 package outline MMELF, maxima; suggested pad layout: pads 1.25 x 2.00 mm, centres 3.50 mm',rows=typical('1',tj='-65//175',theta='300'),
    zz=(4,'^^Fig.3',(L(1,100),L(.1,1000)),5.,(1,2,5,10),(2.,43)),cj=(4,'^^Fig.2',(N(0,80),L(1,1000)),50.,(0,2,5,20,25),(5.,75),None),vf=(4,'^^Fig.4',(N(.5,1),L(.1,1000))),
    why=dict(tempco_mV_K=NO_TC,cj_pF='Fig. 2 draws capacitance over the Zener voltage from about 5 V up',cj_vs_vr='Fig. 2 draws capacitance over the Zener voltage from about 5 V up',vz_vs_iz='Fig. 3 ends at 44 V'))
S['ts-bzx84c'] = dict(TSC,suffix=' RFG',file='BZX84C_SER',revision='Version F2001',printed='F2001',rx=r'(BZX84C\w+)',cols='mark nom vmin vmax izt zzt zzk izk ir vr tc0 tc1',pages=(2,),take=(3.3,4.7,5.6,6.8,12.,18.,24.,36.),
    family='Taiwan Semiconductor BZX84C series, Zener diode, 300 mW',what='300 mW Zener diode',package=sot('SOT-23 (Taiwan Semiconductor)',[3.04,1.4,1.12],2.1,.98,1.,.85,NUMBERS),
    land='p. 5 package outline SOT-23, maxima; suggested pad layout: pads 1.00 x 0.85 mm, rows 2.10 mm apart, 0.98 mm to the centre line, 3.10 mm over both',rows=typical('0.9',pd='300',theta='417'),
    knee=((4,'^^Fig. 2',(N(0,10),N(0,50)),(2.7,3.3,3.9,4.7,5.6,6.8),.1,(5,7,10,15,20,30,40,45)),),
    why=dict(zz_vs_iz='the sheet gives maxima at two currents and no impedance figure',vz_vs_iz='Fig. 2 and 3 name 16 types; this one is not among them or its line could not be separated from the test-current line',
        cj_pF='Fig. 4 draws capacitance over the nominal voltage as dashed and solid pieces that do not meet; it was not read',cj_vs_vr='Fig. 4 draws capacitance over the nominal voltage as dashed and solid pieces that do not meet; it was not read',vf_vs_if=''))
S['ts-1sma47'] = dict(TSC,file='1SMA4737_SER',revision='Version P2102',printed='P2102',rx=r'(1SMA(?:47\d\d|\d+Z))',cols='mark nom izt zzt zzk izk ir vr izsm_mA',pages=(2,),take=(7.5,9.1,15.,20.,27.,39.,51.),tol=(5,'p. 2 note 1'),
    fignames={(6, (182, 267)): 'p. 6 Fig.8'},
    family='Taiwan Semiconductor 1SMA47xx series, glass passivated Zener diode, 1 W',what='1 W Zener diode',package=two('SMA (DO-214AC, Taiwan Semiconductor)',[4.6,2.83,2.5],3.93,1.52,1.68,BAND),
    land='p. 7 package outline DO-214AC, maxima; suggested pad layout: pads 1.52 x 1.68 mm, gap 2.41, centres 3.93, 5.45 mm over both',
    rows='pd_W|1|//1.25|1|TA 60 C, RthJA below 76.8 K/W (the sheet prints 1 W at 25 C in the row before)\ntj_max_C|1|-55//175|1|junction temperature\nppk_W|1|//60|1|tp 100 us square pulse, TA 25 C before the surge',
    zz=(4,'^^Fig.4',(L(1,100),L(1,1000)),20.,(1,5,20),(3.,34)),cj=(5,'^^Fig.5',(L(1,100),L(10,1000)),20.,(0,1,'half'),(4.,42),(9.4,11.1)),
    vf=(4,'^^Fig.2',(N(.4,1.1),L(1,1000)),MINMAX,'the maximum line of the two that the figure draws'),tcr=((5,'^^Fig.6',(N(2,12),N(-4,12))),(6,(182,267),(L(10,100),L(1,100)))),
    doubts=[dict(kind='document',keys=['pd_W'],says='p. 1 prints 1 W at TA 25 C and 1.25 W at TA 60 C for the same RthJA; the derating curve of Fig. 1 is flat at 1.25 W up to 50 C.',used='1.25 W, as printed.')],
    why=dict(theta_ja_K_W='the sheet states its power ratings for RthJA below 76.8 K/W but gives no value of its own',vf_V='Fig. 2 draws typical forward curves (minimum and maximum lines); the tables give no forward limit',vf_at_mA='the tables give no forward voltage limit and so no test current',
        zz_vs_iz='Fig. 4 draws all three currents up to 35 V',vz_vs_iz='Fig. 4 covers this voltage at 1 and 5 mA only, below the test current of the type'))
PJ = dict(folder='panjit',maker='Panjit',model='no SPICE model is named in the sheet; the maker\'s model pages were not searched')
PJ52 = dict(PJ,cols='nom vmin vmax zzt izt zzk izk ir vr mark',pages=(2,3),
    why=dict(zz_vs_iz='the sheet gives maxima at two currents and no impedance figure',vz_vs_iz='the sheet draws neither impedance nor breakdown curves',cj_pF=NO_CJ,cj_vs_vr=NO_CJ,
        vf_V='the sheet gives forward voltage as typical curves only (Fig. 4)',vf_at_mA='no forward voltage limit, so no test current',theta_ja_K_W='the ratings table has no thermal resistance; see pd_W and tj_max_C'))
S['pj-mmsz52b'] = dict(PJ52,file='MMSZ5221B_SER',revision='MMSZ5221B_SERIES-REV.09, March 28, 2024',printed='REV.09',rx=r'(MMSZ52\d\dB)',
    fignames={(4, (180, 170)): 'p. 4 Fig.1', (4, (425, 230)): 'p. 4 Fig.2', (4, (425, 390)): 'p. 4 Fig.4'},
    family='Panjit MMSZ52xxB series, planar die construction Zener diode, 500 mW',what='500 mW Zener diode',package=two('SOD-123 (Panjit)',[2.8,1.8,1.35],3.28,.97,1.22),
    land='p. 1 package drawing SOD-123, maxima, pin 1 cathode; p. 5 mounting pad layout: pads 0.97 x 1.22 mm, gap 2.31, 4.25 mm over both',
    rows='pd_W|1|//500|.001|mounted on 100 cm2 of 1 mm copper (note A)\ntheta_ja_K_W|1|/430/|1|typical, FR4 board, single-sided copper, mini pad (note B)\ntheta_ja_large_K_W|1|/325/|1|typical, 100 cm2 copper (note A)\ntj_max_C|1|-55//150|1|junction and storage',
    tc=((4,(180,170),(N(2,12),N(-3,8))),(4,(425,230),(L(10,100),L(1,100)))),vf=(4,(425,390),(N(.4,1.2),L(1,1000)),(150,75,25,5)))
S['pj-mmsz52bs'] = dict(PJ52,file='MMSZ5221BS_SER',revision='MMSZ5221BS_SERIES-REV.06, March 28, 2024',printed='REV.06',rx=r'(MMSZ52\d\dBS)',
    family='Panjit MMSZ52xxBS series, planar die construction Zener diode, 200 mW',what='200 mW Zener diode',package=two('SOD-323 (Panjit)',[1.95,1.35,.9],2.17,.73,.5),
    land='p. 1 package drawing SOD-323, maxima, pin 1 cathode; p. 5 mounting pad layout: pads 0.73 x 0.50 mm, centres 2.17, 2.90 mm over both',
    rows='pd_W|1|//200|.001|TA 25 C, mounted on 5 mm2 land areas of 0.013 mm copper (note A)\ntj_max_C|1|-55//150|1|junction and storage',
    tc=((4,'Fig.2',(L(10,100),L(1,100))),),vf=(4,'Fig.4',(N(.4,1.2),L(1,1000)),(150,75,25,5)))
S['pj-mmbz52b'] = dict(PJ52,file='MMBZ5221B_SER',revision='MMBZ5221B_SERIES-REV.02, March 28, 2024',printed='REV.02',rx=r'(MMBZ52\d\dB)',
    fignames={(4, (425, 240)): 'p. 4 Fig.2'},
    family='Panjit MMBZ52xxB series, planar die construction Zener diode, 410 mW',what='410 mW Zener diode',package=sot('SOT-23 (Panjit)',[3.04,1.4,1.1],2.,.95,.9,.8,NUMBERS),
    land='p. 1 package drawing SOT-23, maxima; p. 5 mounting pad layout: pads 0.90 x 0.80 mm, rows 2.00 mm apart, 0.95 mm to the centre line',
    rows='pd_W|1|//410|.001|TA 25 C, mounted on 100 mm2 of 1 mm copper (note A)\ntj_max_C|1|-55//150|1|junction and storage',
    tc=((4,(425,240),(L(10,100),L(1,100))),),vf=(4,'Fig.4',(N(.4,1.2),L(1,1000)),(150,75,25,5)))
S['pj-bzt52c'] = dict(PJ,file='BZT52-C_SER',revision='BZT52-C2V4_SERIES-REV.06S, November 8, 2017',printed='REV.06S',rx=r'(BZT52-C\w+)',cols='nom vmin vmax zzt izt zzk izk ir vr mark',pages=(2,),take=(5.1,6.8,9.1,12.,15.,24.,30.),
    family='Panjit BZT52-C series, planar die construction Zener diode, 410 mW',what='410 mW Zener diode',package=two('SOD-123 (Panjit)',[2.8,1.8,1.35],3.28,.97,1.22),
    land='p. 1 package drawing SOD-123, maxima, pin 1 cathode; p. 4 mounting pad layout: pads 0.97 x 1.22 mm, gap 2.31, 4.25 mm over both',
    rows='pd_W|1|//410|.001|TA 25 C, FR-4 board, single-sided copper, 100 cm2 pad (note A)\ntheta_ja_K_W|1|/510/|1|typical, junction to ambient\ntj_max_C|1|-55//150|1|junction and storage',
    cj0=(3,'Fig.2',(L(1,100),L(10,1000)),(2.4,15.)),knee=((3,'Fig.4',(N(0,35),N(0,20)),(9.1,12.,13.,15.,22.,24.,30.),.15,(1,2,5,10,15,19)),),
    why=dict(tempco_mV_K=NO_TC,**NO_VF,zz_vs_iz='the sheet gives maxima at two currents and no impedance figure',
        vz_vs_iz='Fig. 3 draws this voltage among eleven lines crossed by label arrows; its line was not separated',cj_pF='Fig. 2 draws capacitance at VR 0 V up to a Zener voltage of 15 V',cj_vs_vr='Fig. 2 draws capacitance at VR 0 V only'))
S['pj-1sma47'] = dict(PJ,file='1SMA4728_SER',revision='1SMA4728_SERIES-REV.10S, May 15, 2020',printed='REV.10S',rx=r'(1SMA47\d\d)',cols='nom vmin vmax zzt izt zzk izk ir vr mark',pages=(2,),take=(3.3,5.1,6.8,12.,18.,24.,33.),
    fignames={(3, (195, 425)): 'p. 3 Figure 2', (4, (385, 440)): 'p. 4 Figure 7', (5, (410, 235)): 'p. 5 Figure 9', (5, (426, 440)): 'p. 5 Figure 10'},
    family='Panjit 1SMA47xx series, Zener diode, passivated junction, 1 W',what='1 W Zener diode',package=two('SMA (DO-214AC, Panjit)',[4.6,2.9,2.44],3.73,2.07,2.06),
    land='p. 1 package drawing SMA, maxima, pin 1 cathode; p. 6 mounting pad layout: pads 2.07 x 2.06 mm, gap 1.66, 5.80 mm over both',
    rows='pd_W|1|//1.0|1|TA 50 C, mounted on 5 mm2 land areas of 0.013 mm copper (note A)\ntheta_ja_K_W|1|/150/|1|typical, minimum recommended pad layout (note D)\ntj_max_C|1|-55//150|1|junction and storage\nifsm_A|1|//10|1|8.3 ms single half sine wave on rated load',
    zz=(4,(385,440),(L(1,100),L(1,1000)),20.,(1,5,20),(3.13,24)),cj=(5,(410,235),(L(1,100),L(4,400)),20.,(0,1,'half'),(3.5,38),(9.5,11.5)),vf=(5,(426,440),(N(.4,1.1),L(1,1000)),MINMAX,'the maximum line of the two that the figure draws'),tcr=((3,(195,425),(N(2,12),N(-4,12))),),
    why=dict(tempco_mV_K='FIGURE 2 draws ranges of the temperature coefficient; part a covers 6.8 to 12 V, the axis of part b does not read (its labels are not in a scale)',vf_V='FIGURE 10 draws forward curves; the tables give no forward limit',vf_at_mA='the tables give no forward limit and so no test current',
        zz_vs_iz='FIGURE 7 draws all three currents from 3.1 to 24 V',vz_vs_iz='the lines of FIGURE 7 cover currents of 1 to 20 mA, below the test current of this type'))
CE = dict(folder='central',maker='Central Semiconductor',model='the sheet names no SPICE model; the maker\'s model page was not searched',cols='vmin nom vmax izt zzt zzk izk ir vr tcp mark',pages=(1,2),tcwhat='the maximum of the table',
    why={k:'the sheet has tables only, no figures, and no typical impedance or capacitance' for k in ('zz_vs_iz','vz_vs_iz','cj_vs_vr','cj_pF')})
S['ce-cmhz52b'] = dict(CE,file='CMHZ5221B_SER',revision='R10, 18-January 2024',printed='R10 (18-January 2024)',rx=r'(CMHZ52\d\dB)',
    family='Central Semiconductor CMHZ52xxB series, silicon Zener diode, 500 mW',what='500 mW Zener diode',package=two('SOD-123 (Central Semiconductor)',[2.8,1.8,1.35],3.4,.9,1.2),
    land='p. 2 mechanical outline SOD-123, maxima, lead 1 cathode; p. 3 mounting pad geometry: pads 0.9 x 1.2 mm, gap 2.5, 4.3 mm over both',
    rows='pd_W|1|//500|.001|lead at 75 C\ntheta_jl_K_W|1|//150|1|junction to lead\ntj_max_C|1|//150|1|maximum operating junction temperature\nvf_V|1|//0.9|1|10 mA, 25 C, all types\nvf_at_mA|1|//10|1|test current of vf_V',
    why=dict(CE['why'],theta_ja_K_W='the sheet gives the resistance from junction to lead only (theta_jl_K_W)'))
S['ce-cmpz52b'] = dict(CE,file='CMPZ5221B_SER',revision='R10, 3-February 2010',printed='R10 (3-February 2010)',rx=r'(CMPZ52\d\dB)',
    family='Central Semiconductor CMPZ52xxB series, silicon Zener diode, 350 mW',what='350 mW Zener diode',package=dict(name='SOT-23 (Central Semiconductor)',body_mm=[3.05,1.4,1.09],pins={'1':'anode','2':'no connection','3':'cathode'}),
    land='p. 2 mechanical outline SOT-23, maxima, and its lead code; the sheet has no pad layout',
    rows='pd_W|1|//350|.001|25 C ambient\ntj_max_C|1|-65//150|1|operating and storage junction temperature\nvf_V|1|//0.9|1|10 mA, 25 C, all types\nvf_at_mA|1|//10|1|test current of vf_V',
    why=dict(CE['why'],theta_ja_K_W='the sheet gives no thermal resistance, only the power rating at 25 C ambient'))
VI = dict(folder='vishay',maker='Vishay Semiconductors',suffix='-E3-08',model="the maker's site refuses automated requests, so its model pages were not read")
S['vi-bzt52'] = dict(VI,file='BZT52_SER',revision='Document 85760, Rev. 1.9, 20-Feb-18',printed='Rev. 1.9',rx=r'(BZT52C\w+)',cols='mark vmin nom vmax izt izk vr ir_nA zztyp zzt zzk tc0 tc1 _ _',pages=(2,),take=(3.3,5.1,6.8,12.,18.,24.,36.,39.,43.),tc_e4=True,
    family='Vishay BZT52 series, silicon planar Zener diode, 500 mW',what='500 mW Zener diode',package=two('SOD-123 (Vishay)',[2.85,1.7,1.35],3.35,.85,.85,BAND),
    land='p. 7 package dimensions SOD-123, maxima, cathode bar; mounting pad layout: pads 0.85 x 0.85 mm, gap 2.5 mm',
    rows='pd_W|1|//500|.001|ceramic substrate 0.7 mm, 5 mm2 pads, 25 C ambient; 410 mW with 2.5 mm2 pads\ntheta_ja_K_W|1|//300|1|junction to ambient air, valid if the electrodes are kept at ambient temperature\ntj_max_C|1|//150|1|junction temperature',
    zzi=((4,'Fig. 5 ',(L(.1,10),L(10,1000)),(36.,39.,43.,51.)),),vf=(4,'Fig. 1 ',(N(0,1),L(1e-5,1000)),(100,25)),
    why=dict(vf_V='the sheet gives typical forward curves only (Fig. 1)',vf_at_mA='no forward voltage limit in the sheet, so no test current',cj_pF=NO_CJ,cj_vs_vr=NO_CJ,
        zz_vs_iz='Fig. 3 and 4 draw dynamic resistance for named voltages with lines that run into each other; this voltage was not read or is not among them',vz_vs_iz='needs the dynamic resistance over current of this type, which was not read; the sheet has no breakdown curves'))
S['vi-bzx84'] = dict(VI,file='BZX84_SER',revision='Document 86338, Rev. 1.1, 24-Jan-2024',printed='Rev. 1.1',rx=r'(BZX84C\w+)',cols='mark vmin nom vmax izt izk ir vr zzt zzk tc0 tc1',pages=(2,),tc_e4=True,
    family='Vishay BZX84 series, silicon planar Zener diode, 300 mW',what='300 mW Zener diode',package=sot('SOT-23 (Vishay)',[3.,1.4,1.12],2.,.95,.9,.7),
    land='p. 4 package dimensions SOT-23, maxima; footprint recommendation: pads 0.9 x 0.7 mm, rows 2 mm apart, 0.95 mm to the centre line; pin functions p. 1',
    rows='pd_W|2|//300|.001|FR-4 board with the recommended soldering footprint\ntheta_ja_K_W|2|//420|1|JEDEC 51-3, FR-4 board with the recommended soldering footprint\ntheta_jl_K_W|2|//250|1|junction to lead\ntj_max_C|2|//150|1|junction temperature',
    why=dict({k:'the sheet has tables, a derating and a thermal impedance figure only' for k in ('zz_vs_iz','vz_vs_iz','cj_vs_vr','cj_pF')},**NO_VF))
S['vi-mmsz52'] = dict({**VI,'suffix':'B-E3-08'},file='MMSZ52_SER',revision='Document 85774, Rev. 2.0, 20-Feb-18',printed='Rev. 2.0',rx=r'(MMSZ52\d\d)',cols='mark nom izt izk ir vr zzt zzk tcp',pages=(2,),tol=(5,'p. 1'),tcwhat='the typical value of the table',tckind='typ',
    family='Vishay MMSZ5225 to MMSZ5267 series, silicon planar Zener diode, 500 mW',what='500 mW Zener diode',package=two('SOD-123 (Vishay)',[2.85,1.7,1.35],3.35,.85,.85,BAND),
    land='p. 4 package dimensions SOD-123, maxima, cathode bar; mounting pad layout: pads 0.85 x 0.85 mm, gap 2.5 mm',
    rows='pd_W|1|//500|.001|lead at 75 C, FR-4 or FR-5 board with minimum recommended pads\ntheta_ja_K_W|1|//340|1|junction to ambient air, FR-4 or FR-5 board with minimum recommended pads\ntj_max_C|1|//150|1|junction temperature\nvf_V|2|//0.9|1|10 mA, 25 C\nvf_at_mA|2|//10|1|test current of vf_V',
    knee=((3,'Fig. 5',(N(0,10),N(0,100)),(5.1,5.6,6.,6.2,6.8,7.5,8.2,8.7,9.1),.06,(1,2,5,10,20,30,50,70,99)),(3,'Fig. 6',(N(0,6),N(0,200)),(3.,3.3,3.6,3.9,4.3,4.7),.06,(5,10,20,30,50,70,100,150,190)),(3,'Fig. 4',(N(0,20),N(0,50)),(10.,11.,12.,13.,14.,15.,16.),.15,(1,2,5,10,20,30,40,49)),
        (3,'Fig. 3',(N(0,30),N(0,30)),(17.,18.,19.,20.,22.,24.),.2,(1,2,5,10,15,19)),(3,'Fig. 2',(N(0,60),N(0,20)),(25.,27.,28.,30.,33.,36.,39.,43.,47.),.4,(1,2,5,10,15,19))),
    why=dict(zz_vs_iz='the sheet gives maxima at two currents and no impedance figure',vz_vs_iz='the breakdown curve of this type was not read',cj_pF=NO_CJ,cj_vs_vr=NO_CJ))
MC = dict(folder='mcc',suffix='-TP',maker='Micro Commercial Components',model='the sheet names no SPICE model; the maker\'s model pages were not searched')
S['mc-bzx84'] = dict(MC,file='BZX84_SER',revision='Rev.3-3-09202019',printed='Rev.3-3-09202019',rx=r'(BZX84C\w+)',cols='vmin nom vmax izt zzt izk zzk ir vr mark',pages=(2,),take=(3.3,4.7,5.6,6.8,12.,18.,24.,36.),
    family='Micro Commercial BZX84C series, planar die construction Zener diode, 350 mW',what='350 mW Zener diode',package=sot('SOT-23 (Micro Commercial)',[3.04,1.4,1.1],2.,.95,.9,.8,NUMBERS),
    land='p. 1 dimensions, maxima, and internal structure; suggested solder pad layout: pads 0.900 x 0.800 mm, rows 2.000 mm apart, 0.950 mm to the centre line',
    rows='pd_W|1|//350|.001|mounted on 5.0 mm2 land areas of 0.013 mm copper (note 1)\ntheta_ja_K_W|1|//357|1|junction to ambient\ntj_max_C|1|-55//150|1|operating junction temperature\nvf_V|1|//0.9|1|10 mA\nvf_at_mA|1|//10|1|test current of vf_V',
    knee=((4,'^^Fig. 2',(N(0,10),N(0,50)),(2.7,3.3,3.9,4.7,5.6,6.8,'C6V2 at 8.2 V'),.06,(1,2,5,10,20,30,40)),(4,'^^Fig. 3',(N(0,40),N(0,30)),(10.,12.,15.,18.,22.,27.,33.,36.),.2,(1,2,5,8))),
    why=dict(tempco_mV_K=NO_TC,zz_vs_iz='the sheet gives maxima at two currents and no impedance figure',cj_pF=NO_CJ,cj_vs_vr=NO_CJ,vz_vs_iz='Fig. 2 and 3 name 15 types; this one is not among them'))
S['mc-mmsz52b'] = dict(MC,file='MMSZ52_SER',revision='Rev.3-4-08012020',printed='Rev.3-4-08012020',rx=r'(MMSZ52\d\dB)',cols='nom izt zzt zzk izk ir vr tcp mark',pages=(2,),tol=(5,'p. 2 note 4: suffix B'),tcwhat='the maximum of the table',
    family='Micro Commercial MMSZ52xxB series, planar die construction Zener diode, 500 mW',what='500 mW Zener diode',package=two('SOD-123 (Micro Commercial)',[2.85,1.8,1.35],3.27,.91,1.22,BAND),
    land='p. 1 dimensions, maxima, cathode mark; suggested solder pad layout: pads 0.91 x 1.22 mm, gap 2.36 mm',
    rows='pd_W|1|//500|.001|mounted on 5.0 mm2 land areas of 0.013 mm copper (note 3)\ntheta_ja_K_W|1|//340|1|FR-4 board, minimum recommended solder pad layout (note 2)\ntj_max_C|1|-65//150|1|operating junction temperature\nvf_V|1|//0.9|1|10 mA\nvf_at_mA|1|//10|1|test current of vf_V',
    knee=((4,'^^Fig. 2',(N(0,10),N(0,50)),(2.7,3.3,3.9,4.7,5.6,6.8,8.2,'8.2 V, drawn twice'),.06,(1,2,5,10,20,30,37)),(4,'^^Fig. 3',(N(0,40),N(0,30)),(10.,12.,15.,18.,22.,27.,33.,36.),.2,(1,2,3.4,5,7,9))),
    why=dict(zz_vs_iz='the sheet gives maxima at two currents and no impedance figure',cj_pF=NO_CJ,cj_vs_vr=NO_CJ,vz_vs_iz='Fig. 2 to 4 name 18 voltages; this one is not among them'))
S['cj-mmsz52c'] = dict(folder='jscj',maker='JSCJ',model='the sheet names no SPICE model',file='MMSZ52C_SER',revision='Rev. - 2.1',printed='Rev. - 2.1',rx=r'(MMSZ52\d\dC)',cols='mark nom vmin vmax izt zzt zzk izk ir vr',pages=(2,),
    fignames={(3, (135, 500)): 'p. 3 figure "Typical Capacitance"', (3, (385, 500)): 'p. 3 figure "Effect of Zener Voltage on Zener Impedance"'},
    family='JSCJ MMSZ52xxC series, planar die construction Zener diode, 500 mW',what='500 mW Zener diode',package=two('SOD-123 (JSCJ)',[2.8,1.7,1.25],3.24,.8,1.,BAND),
    land='p. 4 package outline SOD-123, maxima, cathode band at the minus lead; suggested pad layout: pads 0.8 x 1 mm, centres 3.24 mm',
    rows='pd_W|1|//500|.001|1 in2 FR-4 board with 2 oz copper, still air, 25 C (note 1)\ntheta_ja_K_W|1|//250|1|junction to ambient air\ntj_max_C|1|-55//150|1|operation junction and storage\nvf_V|1|//0.9|1|10 mA, pulse of at most 1 ms\nvf_at_mA|1|//10|1|test current of vf_V',
    cj=(3,(135,500),(L(1,100),L(1,1000)),20.,(0,1,'half'),(3.,39),None),zzpair=(3,(385,500),(L(1,100),L(1,3000)),(3.,39)),
    why=dict(tempco_mV_K='the figure "Temperature Coefficients" draws one wavy line over the nominal voltage; the reader did not separate it from its grid',vz_vs_iz='the integral needs the impedance between 0.25 mA and the test current, given at these two ends only'))
NX = dict(folder='nexperia',maker='Nexperia',model="the maker's product pages and its folder of SPICE models refuse automated requests (403)",izsm='non-repetitive, tp 100 us square wave, Tj 25 C before the surge')
NXK = lambda a,b:((a,'Fig. 8',(N(0,8),L(1e-9,.1)),(2.4,2.7,3.,3.3,3.6,3.9,4.3,4.7,5.1,5.6,6.2,6.8),.04,1e3),(b,'Fig. 9',(N(0,25),L(1e-8,.1)),(7.5,8.2,9.1,10.,11.,12.,13.,15.,16.,18.,20.,22.,24.),.12,1e3),
    (b,'Fig. 10',(N(20,80),L(1e-9,.1)),(27.,30.,33.,36.,39.,43.,47.,51.,56.,62.,68.,75.),.3,1e3))
NXR = lambda ppk,pd,ja,sp,page=4:f'ppk_W|{page}|//{ppk}|1|non-repetitive, tp 100 us square wave, Tj 25 C before the surge (PZSM)\npd_W|{page}|//{pd}|.001|Tamb up to 25 C, FR4 board, single-sided copper, standard footprint\ntheta_ja_K_W|{page}|//{ja}|1|in free air, FR4 board, single-sided copper, standard footprint\ntheta_jsp_K_W|{page}|//{sp}|1|junction to the solder point of the cathode tab\ntj_max_C|{page}|//150|1|junction temperature'
S['nx-bzt52h'] = dict(NX,file='BZT52H_SER',revision='BZT52H_SER Rev. 7, 1 January 2023',printed='Rev. 7',prefix='BZT52H',sel='C',blocks=((5,5.,1.),(6,5.,1.),(7,2.,.5)),cols='nom vmin vmax zzk zzt ir vr tc0 tc1 cmax izsm',
    family='Nexperia BZT52H series, general-purpose Zener diode, 375 mW',what='375 mW Zener diode',package=two('SOD-123F (Nexperia SOD123F)',[2.7,1.7,1.2],2.8,1.2,1.2),
    land='p. 11 Fig. 11 outline, maxima, pin 1 at the marking band; pin 1 cathode from p. 2 Table 2. Fig. 12 reflow footprint: solder lands 1.2 x 1.2 mm, centres 2.8 mm apart; the 1.1 x 1.1 mm of the same drawing is the paste',
    rows=NXR(40,375,330,70)+'\nvf_V|4|//0.9|1|10 mA, 25 C, pulse test tp up to 300 us\nvf_at_mA|4|//10|1|test current of vf_V',knee=NXK(10,10),vf=(9,'Fig. 3',(N(.4,1),L(1e-3,1000))),
    why=dict(zz_vs_iz='the sheet gives maxima at two test currents only and no typical impedance figure',cj_vs_vr='the sheet gives capacitance at VR 0 V only'))
S['nx-bzx384'] = dict(NX,file='BZX384_SER',revision='BZX384_SER Rev. 4, 1 January 2023',printed='Rev. 4',prefix='BZX384',sel='C',blocks=((5,5.,1.),(6,5.,1.),(7,2.,.5)),cols='nom vmin vmax zzk zzt ir vr tc0 tc1 cmax izsm',
    family='Nexperia BZX384 series, voltage regulator diode, 300 mW',what='300 mW Zener diode',package=two('SOD-323 (Nexperia SOD323)',[1.8,1.35,1.1],2.2,.6,.6),
    land='p. 10 Fig. 11 outline, maxima, pin 1 at the marking band; pin 1 cathode from p. 2 Table 2. p. 11 Fig. 12 reflow footprint: solder lands 0.6 x 0.6 mm, 2.2 mm between centres',
    rows=NXR(40,300,415,110)+'\nvf_V|4|//0.9|1|10 mA, 25 C, pulse test tp up to 100 us\nvf_at_mA|4|//10|1|test current of vf_V',knee=NXK(9,10),vf=(9,'Fig. 5',(N(.4,1),L(1e-3,1000)),None,'drawn for the 75 V types'),
    why=dict(zz_vs_iz='the sheet gives maxima at two test currents only and no typical impedance figure',cj_vs_vr='the sheet gives capacitance at VR 0 V only'))
S['nx-bzx84j'] = dict(NX,file='BZX84J_SER',revision='BZX84J_SER Rev. 2, 1 August 2011',printed='Rev. 2',prefix='BZX84J',sel='C',blocks=((4,5.,1.),(5,5.,1.),(6,2.,.5)),cols='nom vmin vmax zzk zzt ir vr tc0 tc1 cmax izsm',
    family='Nexperia BZX84J series, single Zener diode, 550 mW',what='550 mW Zener diode',package=two('SOD-323F (SC-90, Nexperia SOD323F)',[1.8,1.35,.8],2.2,.6,.6),
    land='p. 9 Fig. 7 outline, maxima, pin 1 at the marking band; pin 1 cathode from p. 1 pinning table. Fig. 8 reflow footprint: solder lands 0.6 x 0.6 mm, 2.2 mm between centres',
    rows=NXR(40,550,230,55,3).replace('standard footprint','1 cm2 cathode pad')+'\nvf_V|1|//1.1|1|100 mA, 25 C\nvf_at_mA|1|//100|1|test current of vf_V',vf=(7,'Fig 2',(N(.6,1),N(0,300))),
    why=dict(zz_vs_iz='the sheet gives maxima at two test currents only and no typical impedance figure',vz_vs_iz='the sheet has neither breakdown curves nor a typical impedance',cj_vs_vr='the sheet gives capacitance at VR 0 V only'))
S['nx-bzv55'] = dict(NX,file='BZV55_SER',revision='BZV55_SER Rev. 5, 26 January 2011',printed='Rev. 5',prefix='BZV55',sel='C',blocks=((4,5.,1.),(5,5.,1.),(6,2.,.5)),cols='nom vmin vmax zzktyp zzk zztyp zzt tc0 tcm tc1 cmax izsm',leak=(3,r'BZV55-B/C{} +VR = (\S+) V +- +- +(\S+) +(.)A'),
    family='Nexperia BZV55 series, voltage regulator diode, hermetically sealed glass, 400 mW',what='400 mW Zener diode',package=two('MiniMELF (Nexperia SOD80C)',[3.7,1.6,1.6],3.3,1.,1.7),take=(3.3,5.1,6.8,12.,18.,24.,36.,56.),
    land='p. 8 Fig. 6 outline, maxima, marking band; pin 1 cathode from p. 2 pinning table. p. 9 Fig. 7 reflow footprint: solder lands 1.70 mm wide, 2.30 mm between them and 4.30 mm over both, so 1.00 mm long with centres 3.30 mm apart; the 0.90 x 1.60 mm of the same drawing is the paste',
    rows='ppk_W|2|//40|1|non-repetitive, tp 100 us square wave, Tj 25 C before the surge (PZSM)\npd_W|2|//400|.001|Tamb up to 50 C (note 2 of the table names the board)\ntheta_ja_K_W|2|//380|1|in free air (note 1 of the table names the board)\ntheta_jsp_K_W|2|//300|1|junction to solder point\ntj_max_C|2|//200|1|junction temperature\nvf_V|3|//0.9|1|10 mA, 25 C\nvf_at_mA|3|//10|1|test current of vf_V',
    vf=(7,'Fig 3',(N(.6,1),N(0,300))),pair=True,why=dict(cj_vs_vr='the sheet gives capacitance at VR 0 V only'))
S['nx-pdzb'] = dict(NX,file='PDZ-B_SER',revision='PDZ-B_SER Rev. 5, 21 December 2022',printed='Rev. 5',rx=r'(PDZ[\d.]+B)',cols='vmin vmax zzk zzt ir vr tcm cmax izsm',pages=(4,),izt=5.,izk=.5,named=r'PDZ([\d.]+)B',
    family='Nexperia PDZ-B series, single Zener diode, 400 mW',what='400 mW Zener diode',package=two('SOD-323 (Nexperia SOD323)',[1.8,1.35,1.1],2.2,.6,.6),
    land='p. 7 Fig. 8 outline, maxima, pin 1 at the marking bar, which indicates the cathode. p. 8 Fig. 9 reflow footprint: solder lands 0.6 x 0.6 mm, 2.2 mm between centres',
    rows='pd_W|3|//400|.001|Tamb 25 C, FR4 board, single-sided copper, standard footprint\ntheta_ja_K_W|3|//340|1|FR4 board, single-sided copper, standard footprint\ntheta_jsp_K_W|3|//130|1|junction to solder point, in free air\ntj_max_C|3|//150|1|junction temperature\nvf_V|3|//0.9|1|10 mA, 25 C, pulse test tp up to 300 us\nvf_at_mA|3|//10|1|test current of vf_V',
    vf=(5,'Fig. 2',(N(.6,1),N(0,300))),why=dict(zz_vs_iz='the sheet gives maxima at two test currents only and no typical impedance figure',vz_vs_iz='the sheet has neither breakdown curves nor a typical impedance',cj_vs_vr='the sheet gives capacitance at VR 0 V only'))
ON = dict(folder='onsemi',maker='onsemi',model="onsemi's model library was not searched for this series")
S['on-mm5z'] = dict(ON,file='MM5Z2V4T1_SER',revision='MM5Z2V4T1/D, April 2025, Rev. 19',printed='Rev. 19',rx=r'(MM5Z\w+T1G)(?:/T5G)?',cols='mark vmin nom vmax v2lo v2hi zzt zzk izk ir vr tc0 tc1 cmax',pages=(3,),named=r'MM5Z(\d+)V(\d*)T1G',izt=lambda v:5. if v<=24 else 2.,second=lambda v:1. if v<=24 else .5,
    family='onsemi MM5Z series, Zener voltage regulator, 500 mW',what='500 mW Zener diode',package=two('SOD-523 (onsemi CASE 502)',[1.3,.9,.7],1.32,.48,.4),
    land='p. 4 case outline 502, maxima, style 1 pin 1 cathode; recommended mounting footprint: pads 0.48 x 0.40 mm, 1.80 mm over both',
    rows='pd_W|1|//500|.001|FR-4 board (note 1), 25 C; derate 4.0 mW/K above\ntheta_ja_K_W|1|//250|1|FR-4 board (note 1)\ntj_max_C|1|-65//150|1|junction and storage\nvf_V|3|//0.9|1|10 mA, 25 C, all types\nvf_at_mA|3|//10|1|test current of vf_V',
    why={k:'the sheet has tables and a derating figure only; the table gives maxima of impedance at two currents and of capacitance at 0 V' for k in ('zz_vs_iz','vz_vs_iz','cj_vs_vr')})
S['on-mmbz52b'] = dict(ON,file='MMBZ5221BLT1_SER',revision='MMBZ5221BLT1/D, November 2026, Rev. 17',printed='Rev. 17',rx=r'(MMBZ52\d\dBLT1G)(?:/T3G)?',cols='mark vmin nom vmax izt zzt zzk izk ir vr',pages=(2,3),
    fignames={(4, (190, 170)): 'p. 4 Figure 1', (4, (440, 170)): 'p. 4 Figure 2', (4, (190, 415)): 'p. 4 Figure 3', (5, (190, 170)): 'p. 5 Figure 5'},
    family='onsemi MMBZ52xxB series, Zener voltage regulator, 225 mW',what='225 mW Zener diode',package=dict(sot('SOT-23 (TO-236, onsemi CASE 318)',[3.04,1.4,1.11],1.95,.95,.95,.56),pins={'1':'anode','2':'no connection','3':'cathode'}),
    land='p. 7 case outline 318, maxima; recommended mounting footprint: pads 0.95 x 0.56 mm, 2.90 mm over both rows, pitch 0.95 mm to the centre line; pinout p. 2',
    rows='pd_W|1|//225|.001|FR-5 board, 25 C; derate 1.8 mW/K above\ntheta_ja_K_W|1|//556|1|FR-5 board (note 1); 417 K/W on alumina\ntj_max_C|1|-65//150|1|junction and storage\nvf_V|2|//0.9|1|10 mA, 25 C, all types (table heading; the symbol drawing says 0.95 V)\nvf_at_mA|2|//10|1|test current of vf_V',
    zz=(4,(190,415),(L(1,100),L(1,1000)),5.,(1,5,20),(2.5,90)),cj=(5,(190,170),(L(1,100),L(1,1000)),20.,(0,1,'half'),(2.5,90),(9.9,12.8)),tc=((4,(190,170),(N(2,12),N(-3,8))),(4,(440,170),(L(10,100),L(1,100)))),
    why=dict(tempco_mV_K='Figures 1 and 2 were not read at this voltage'))
S['on-1smb59b'] = dict(ON,at='lead at 30 C',file='1SMB5913BT3_SER',revision='1SMB5913BT3/D, August 2021, Rev. 10',printed='Rev. 10',rx=r'(1SMB59\d\dBT3G)',cols='mark vmin nom vmax izt zzt zzk izk ir vr izm_mA',pages=(3,),take=(3.3,5.1,8.2,12.,18.,24.,36.),
    family='onsemi 1SMB59xxB series, Zener voltage regulator, 3 W',what='3 W Zener diode',package=two('SMB (onsemi CASE 403A-03)',[4.6,3.95,2.47],4.42,2.159,2.743),
    land='p. 6 case outline 403A-03, maxima; polarity band at the cathode, pin 1 as in the other sheets of this case; soldering footprint: pads 2.159 x 2.743 mm, gap 2.261 mm',
    rows='pd_W|1|//3.0|1|lead at 75 C, zero lead length; 0.55 W at 25 C ambient\ntheta_ja_K_W|1|//226|1|junction to ambient, board of the note\ntheta_jl_K_W|1|//25|1|junction to lead\ntj_max_C|1|-65//150|1|junction and storage\nvf_V|2|//1.5|1|200 mA, 25 C, all types\nvf_at_mA|2|//200|1|test current of vf_V',
    zz=(5,'Figure 7',(L(5,100),L(2,200)),30.,(1,10,20),(7.1,75)),cj=(5,'Figure 9',(L(5,100),L(10,1000)),20.,(0,'half'),(8.8,81),None),tc=((4,'Figure 3',(N(2,12),N(-4,10))),(4,'Figure 4',(L(10,200),L(10,200)))),
    why=dict(zz_vs_iz='Figure 7 draws the impedance from 7 V up',vz_vs_iz='Figure 5 draws breakdown curves without naming them, and Figure 7 covers 1 to 20 mA from 7 V up, below the test current of this type',cj_pF='Figure 9 draws capacitance at zero bias from 8.8 V up',cj_vs_vr='Figure 9 draws capacitance at both biases from 8.8 V up'))
S['on-1sma59b'] = dict(ON,at='lead at 30 C',file='1SMA5913BT3_SER',revision='1SMA5913BT3/D, August 2021, Rev. 11',printed='Rev. 11',rx=r'(1SMA59\d\dBT3G)',cols='mark vmin nom vmax izt zzt zzk izk ir vr izm_mA',pages=(2,),take=(3.3,5.1,8.2,12.,18.,24.,36.),
    family='onsemi 1SMA59xxB series, Zener voltage regulator, 1.5 W',what='1.5 W Zener diode',package=two('SMA (onsemi CASE 403D)',[4.57,2.92,2.2],4.,2.,2.),
    land='p. 5 case outline 403D, maxima, style 1 pin 1 cathode; recommended mounting footprint: pads 2.00 x 2.00 mm, centres 4.00 mm',
    rows='pd_W|1|//1.5|1|lead at 75 C, zero lead length (note 1); 0.5 W at 25 C ambient\ntheta_ja_K_W|1|//250|1|junction to ambient (note 2)\ntheta_jl_K_W|1|//50|1|junction to lead\ntj_max_C|1|-65//150|1|junction and storage\nvf_V|2|//1.2|1|200 mA, 25 C, all types\nvf_at_mA|2|//200|1|test current of vf_V',
    cj=(4,'Figure 7',(L(5,100),L(10,1000)),20.,(0,'half'),(8.8,81),None),tc=((3,'Figure 4',(N(2,12),N(-4,10))),(3,'Figure 5',(L(10,100),L(10,100)))),
    why=dict(zz_vs_iz='Figure 6 draws typical impedance over an axis labelled 10 to 100 V with the peak of its lines near 16 V, while the sheet of the 1SMB59xx series of the same maker draws the same lines with the peak at 9 V: the axis is in doubt and the figure is not read',vz_vs_iz='Figures 2 and 3 draw breakdown curves without naming their types',cj_pF='Figure 7 draws capacitance at zero bias from 8.8 V up',cj_vs_vr='Figure 7 draws capacitance at both biases from 8.8 V up'))
S['on-1n53b'] = dict(ON,file='1N5333B_SER',revision='1N5333B/D, July 2024, Rev. 19',printed='Rev. 19',rx=r'(1N53\d\dB)',cols='mark vmin nom vmax izt zzt zzk izk ir vr irsm_A dvz izm_mA',pages=(2,3),take=(3.3,5.1,6.8,12.,18.,24.,36.),
    family='onsemi 1N53xxB series, Surmetic 40 Zener voltage regulator, 5 W',what='5 W Zener diode',package=dict(name='Axial Surmetic 40 (onsemi CASE 017AA)',body_mm=[8.89,3.68,3.68],pins=KA,note=AXIAL.format('0.94-1.09 mm')+' Pin numbers assigned here (cathode = 1); the band indicates the cathode.'),
    land='p. 7 case outline 017AA, maxima',
    rows='pd_W|1|//5|1|lead at 25 C, lead length 3/8 in; derate 40 mW/K above\ntheta_jl_K_W|1|//25|1|junction to lead\nvf_V|2|//1.2|1|1 A, 25 C, all types\ntj_max_C|1|//150|1|DC operation (note 1); 200 C for pulsed conditions with low duty cycle',vf_at=(1000.,'p. 2 table heading: IF = 1.0 A'),
    tcr=((4,'Figure 2',(N(3,10),N(-2.77,10.18))),),
    why=dict(theta_ja_K_W='the sheet gives the resistance from junction to lead only (theta_jl_K_W); the rest is the leads and the board',
        tempco_mV_K='Figure 2 draws the range up to 10 V; Figure 3 draws it from 10 V up on an axis whose ends carry no labels, so it was not read',zz_vs_iz='the table gives maxima at two currents and there is no impedance figure',vz_vs_iz='Figures 7 and 8 draw breakdown curves without naming their types',cj_pF=NO_CJ,cj_vs_vr=NO_CJ))
S['on-1n59b'] = dict(ON,at='lead at 30 C',file='1N5913B_SER',revision='1N5913B/D, July 2024, Rev. 9',printed='Rev. 9',rx=r'(1N59\d\dB), *G',cols='mark vmin nom vmax izt zzt zzk izk ir vr izm_mA',pages=(3,),take=(3.3,5.1,6.8,12.,18.,24.,36.),
    family='onsemi 1N59xxB series, Surmetic 30 Zener voltage regulator, 3 W',what='3 W Zener diode',package=dict(name='DO-41 axial (onsemi CASE 59-10)',body_mm=[5.2,2.7,2.7],pins=KA,note=AXIAL.format('0.71-0.86 mm')),
    land='p. 7 case outline 59-10, maxima, style 1 pin 1 cathode',
    rows='pd_W|1|//3|1|lead at 75 C, lead length 3/8 in; 1 W at 50 C ambient\ntj_max_C|1|-65//200|1|operating and storage\nvf_V|2|//1.5|1|200 mA, 25 C, all types\nvf_at_mA|2|//200|1|test current of vf_V',
    tcr=((6,'Figure 5',(N(3,12),N(-4,10))),(6,'Figure 6',(L(10,1000),L(10,1000)))),
    why=dict(theta_ja_K_W='the ratings table gives derating only (24 mW/K from the lead, 6.67 mW/K from ambient)',
        zz_vs_iz='the sheet gives maxima at two currents only',vz_vs_iz='the sheet draws breakdown curves without naming their types',cj_pF=NO_CJ,cj_vs_vr=NO_CJ))
S['on-1n52b'] = dict(ON,file='1N5221B_SER',revision='1N5221B/D, November 2023, Rev. 5',printed='Rev. 5',rx=r'(1N52\d\dB)',cols='vmin nom vmax zzt izt zzk izk ir vr tcp',pages=(2,),take=(3.3,5.1,6.8,12.,18.,24.),tcwhat='the column TC of the table',tckind='typ',
    family='onsemi 1N52xxB series, Zener diode, 500 mW',what='500 mW Zener diode',package=dict(DO35),land='p. 5 case outline 017AG, maxima',
    rows='pd_W|1|//500|.001|derate 4.0 mW/K above 50 C\ntj_max_C|1|-65//200|1|operating junction temperature\nvf_V|2|//1.2|1|200 mA\nvf_at_mA|2|//200|1|test current of vf_V',
    why=dict(theta_ja_K_W='the ratings table gives a derating of 4.0 mW/K above 50 C and no thermal resistance',**{k:'the sheet has tables only, no figures of impedance, breakdown or capacitance' for k in ('zz_vs_iz','vz_vs_iz','cj_vs_vr','cj_pF')}))


# ---------------------------------------------------------------- reading
def paper(cache,f):
    return cache/f['folder']/(f['file']+'.pdf')


def split(line):
    line = re.sub(r'(?<=\d),(?=\d{3})','',re.sub(r'±\s+','±',line.replace('\u2212','-').replace('\uf02d','-').replace('–','-')))
    return re.sub(r'\bto\b|[<>()]',' ',line).split()


@functools.lru_cache(maxsize=None)
def table(cache,key):
    """({mpn: row}, [lines that begin like a type and do not hold all the columns])."""
    f,out,odd = S[key],{},[]
    pdf,cols = paper(cache,f),f['cols'].split()
    def keep(mpn,cells,**more):
        r = {}
        for c,x in zip(cols,cells):
            if c in ('_','mark') or x=='-':
                continue
            r[c] = (-abs(_f(x[1:])),abs(_f(x[1:]))) if x[0]=='±' else _f(x.lstrip('+'))
        r.update(more)
        out.setdefault(mpn,r)
    if 'blocks' in f:                   # Nexperia: a row per voltage, one line per tolerance letter, the shared values on the first
        for page,izt,izk in f['blocks']:
            shared = None
            for line in text(pdf,page).splitlines():
                c = split(line)
                if len(c)==len(cols)+1 and re.fullmatch(r'\d+(V\d*)?',c[0]) and c[1] in 'ABC':
                    shared,sel = [c[0].replace('V','.')]+c[2:],c[1]
                    name = c[0]
                elif shared and len(c)==3 and c[0] in ('A','B','C'):
                    shared,sel = [shared[0],*c[1:],*shared[3:]],c[0]
                else:
                    if c and re.fullmatch(r'\d+V\d',c[0]):
                        odd.append(line.strip())
                    continue
                keep(f"{f['prefix']}-{sel}{name}",shared,izt=izt,izk=izk,page=page)
        out = {m:r for m,r in out.items() if m.startswith(f"{f['prefix']}-{f['sel']}")}
    else:
        for page in f['pages']:
            for line in text(pdf,page).splitlines():
                m = re.match(r'\s*'+f['rx']+r'\s+(.*)',line)
                if not m:
                    continue
                c = split(m[2])
                if len(c)!=len(cols):
                    odd.append(line.strip())
                    continue
                keep(m[1],c,page=page)
    for m,r in list(out.items()):
        if 'named' in f:
            q = re.fullmatch(f['named'],m).groups()
            r.setdefault('nom',float('.'.join(x for x in q if x)))
        v = r['nom']
        for k in ('izt','izk'):
            if k in f:
                r[k] = f[k](v) if callable(f[k]) else f[k]
        if 'ir_nA' in r:
            r['ir'] = r.pop('ir_nA')/1e3
        if 'tol' in f:
            r['vmin'],r['vmax'] = v*(1-f['tol'][0]/100),v*(1+f['tol'][0]/100)
        if 'leak' in f:
            page,pattern = f['leak']
            name = m.split('-')[1][1:]
            if v>=15:
                r['ir'],r['vr'] = .05,sig(.7*v,4)
                if 'VR = 0.7VZ(nom) - - 50 nA' not in ' '.join(text(pdf,page).split()):
                    raise ValueError('leakage row of 15 V and above')
            else:
                h = re.search(pattern.format(name).replace(' +',r'\s+').replace(' ',r'\s*'),text(pdf,page))
                r['ir'],r['vr'] = _f(h[2])*(1e-3 if h[3]=='n' else 1.),_f(h[1])
        if not (r['vmin']<r['vmax'] and r['vmin']*.93<=v<=r['vmax']*1.07 and r['zzt']<=r.get('zzk',1e9) and r.get('vr',0)<v):
            raise ValueError(f'{m}: the row does not hold together: {r}')
    return {m+f.get('suffix',''):r for m,r in out.items()},odd


@functools.lru_cache(maxsize=None)
def lines(cache,key,page,place,ends,n,spread=.25):
    return figauto.read(paper(cache,S[key]),page,place,n,ends=ends,span=spread)


def over(cache,key,spec,n,order=True):
    """The n lines of a figure over the nominal voltage, from the top at the voltage spec[3] down."""
    g,c = lines(cache,key,spec[0],spec[1],spec[2],n)
    return g,sorted(c,key=lambda q:-at(q,spec[3]))


def value_of(points,v,log=True):
    if log:
        return at(points,v,slack=1.02)
    return figcurves.value(points,v)


def record(cache,key,mpn):
    f,r = S[key],table(cache,key)[0][mpn]
    pdf,v = paper(cache,f),r['nom']
    front = ' '.join(' '.join(text(pdf,i).split()) for i in (1,2))
    if f['printed'] not in front:
        raise ValueError(f"{mpn}: {f['printed']} is not on p. 1 or 2")
    P,C,notes,doubts,why = {},{},[],list(f.get('doubts',[])),dict(f['why'])
    loc = f"p. {r['page']} electrical characteristics"
    def put(k,cond,**x):
        P[k] = dict(**{a:sig(b,6) for a,b in x.items()},cond=cond,src='ds',loc=loc)
    put('vz_V',f"{r['izt']:g} mA, {f.get('at','25 C')}",min=r['vmin'],typ=v,max=r['vmax'])
    if 'tol' in f:
        P['vz_V'].update(note=f"the table prints the nominal voltage; the limits are the tolerance of {f['tol'][0]} % ({f['tol'][1]})")
    elif 'blocks' in f or 'nom' not in f['cols'].split():
        P['vz_V']['note'] = 'the table prints the minimum and maximum only; the typical value is the voltage of the type designation'
        if not r['vmin']<=v<=r['vmax']:
            mid = sig((r['vmin']+r['vmax'])/2,4)
            P['vz_V'].update(typ=mid,note=f'the table prints the minimum and maximum only; the designation, {v:g} V, lies outside them, so the typical value is their middle')
            r = dict(r,nom=mid)
            v = mid
    put('vz_at_mA','test current of vz_V and zz_ohm',typ=r['izt'])
    put('zz_ohm',f"{r['izt']:g} mA",**({'typ':r['zztyp']} if 'zztyp' in r else {}),max=r['zzt'])
    put('zzk_ohm',f"{r['izk']:g} mA",**({'typ':r['zzktyp']} if 'zzktyp' in r else {}),max=r['zzk'])
    put('zzk_at_mA','test current of zzk_ohm',typ=r['izk'])
    if 'vr' in r:
        put('ir_uA',f"VR {r['vr']:g} V, {f.get('at','25 C')}",max=r['ir'])
        put('ir_at_V','test voltage of ir_uA',typ=r['vr'])
    else:
        why['ir_uA'] = why['ir_at_V'] = 'the table prints a dash for the leakage of this type'
    if 'leak' in f:
        P['ir_uA']['loc'] = P['ir_at_V']['loc'] = f"p. {f['leak'][0]} Table 7"
    if 'ir_nA' in f['cols'] and 'vr' in r:
        P['ir_uA']['cond'] = f"VR {r['vr']:g} V, {f.get('at','25 C')}; the sheet states that VR exceeds this voltage at this current"
    if f.get('tc_e4'):
        put('tempco_mV_K',f"at {r['izt']:g} mA; the sheet prints {r['tc0']:g} to {r['tc1']:g} in units of 1e-4 per C, times the nominal voltage",min=r['tc0']*v*.1,max=r['tc1']*v*.1)
    elif 'tcp' in r:
        t = r['tcp']
        if isinstance(t,tuple):
            put('tempco_mV_K',f"at {r['izt']:g} mA; the sheet prints +-{t[1]:g} %/C, times the nominal voltage",min=t[0]*v*10,max=t[1]*v*10)
        else:
            side = 'typ' if f.get('tckind')=='typ' else 'max' if t>0 else 'min'
            put('tempco_mV_K',f"at {r['izt']:g} mA; {f['tcwhat']}, {t:+g} %/C, times the nominal voltage",**{side:t*v*10})
    elif 'tc0' in r or 'tcm' in r:
        put('tempco_mV_K',f"at {r['izt']:g} mA",**{a:r[b] for a,b in (('min','tc0'),('typ','tcm'),('max','tc1')) if b in r})
    if 'cmax' in r:
        put('cj_pF','VR 0 V, 1 MHz',max=r['cmax'])
    if 'izsm' in r:
        put('izsm_A',f['izsm'],max=r['izsm'])
    if 'izsm_mA' in r:
        put('izsm_A','not repetitive, half sine or square pulse of 1/120 s',max=r['izsm_mA']/1e3)
    if 'irsm_A' in r:
        put('izsm_A','peak, non-recurrent square wave of 8.3 ms, TA 25 C (note 4)',max=r['irsm_A'])
    if 'izm_mA' in r:
        put('izm_mA','maximum DC current',max=r['izm_mA'])
    if 'v2lo' in r:
        i = f['second'](v)
        put(f"vz_{i:g}mA_V".replace('.','p'),f'{i:g} mA, 25 C',min=r['v2lo'],max=r['v2hi'])
    P.update(declared(pdf,f['rows']))
    for k in P:
        if k in RATING:
            P[k]['loc'] = P[k]['loc'].split(' ')[0]+' '+P[k]['loc'].split(' ')[1]+' ratings'
    if 'vf_at' in f:
        P['vf_at_mA'] = dict(max=f['vf_at'][0],cond='test current of vf_V',src='ds',loc=f['vf_at'][1])
    figures(cache,key,f,r,P,C,notes,doubts,why)
    P = {k:P[k] for k in sorted(P,key=lambda k:partlib.REQUIRED['zener'].index(k) if k in partlib.REQUIRED['zener'] else 99)}
    pk = {k:x for k,x in dict(f['package'],src='ds',loc=f['land']).items() if x}
    url = pdf.with_name(pdf.name+'.url').read_text().strip()
    note = ' It is a copy kept by LCSC.' if 'lcsc.com' in url else ''
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'zener'},status='research record',
        summary=f"{mpn}: {v:g} V, {P['vz_V']['min']:g} to {P['vz_V']['max']:g} V, {f['what']}, {pk['name'].split(' (')[0]}, at most {r['zzt']:g} ohm at {r['izt']:g} mA.",
        family=f['family'],variants=[dict(mpn=mpn,note='this record; the sheet covers the whole series, of which the library holds a few voltages')],
        sources=[dict(id='ds',kind='datasheet',url=url,revision=f['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),note='data sheet of the series.'+note)],
        params=P,curves=C,package=pk,models=[],notes=notes,ambiguities=doubts)
    rec = json.loads(json.dumps({k:x for k,x in rec.items() if x}))
    for k in partlib.missing(rec):
        if not why.get(k):
            raise ValueError(f'{mpn}: no reason for the missing {k}')
    rec['gaps'] = [dict(key=k,reason=why[k]) for k in partlib.missing(rec)]+[dict(key='spice_model',reason=f['model']),STOCK]
    return rec


def where(page,place):
    return f"p. {page} "+(place.removeprefix('^^').strip() if isinstance(place,str) else f"plot around ({place[0]:g}, {place[1]:g}) pt of the page")


def figures(cache,key,f,r,P,C,notes,doubts,why):
    v = r['nom']
    names = f.get('fignames',{})
    say = lambda page,place:names.get((page,place)) or where(page,place)
    read = dict(src='ds',method='digitized',uncertainty='3 % of the value on logarithmic axes: half the width of the drawn line and of the labels\' fit')
    # impedance over the nominal voltage at several currents
    if 'zz' in f and f['zz'][5][0]*.98<=v<=f['zz'][5][1]*1.02:
        page,place,ends,x0,amps,_ = f['zz']
        g,c = over(cache,key,f['zz'],f.get('zzlines',len(amps)))
        zz = [(i,value_of(q,v)) for i,q in zip(amps,c)]
        zz = [(i,sig(z,3)) for i,z in zz if z]
        if any(b[1]>a[1] for a,b in zip(zz,zz[1:])):
            raise ValueError(f"{key} {v:g} V: the impedance read from {say(page,place)} rises with current: {zz}")
        if len(zz)>1:
            C['zz_vs_iz'] = dict(x='iz_mA',y='zz_ohm',points=[list(q) for q in zz],cond='25 C, typical, read at this nominal voltage',loc=say(page,place),**read)
            lo,hi = zz[0][0],zz[-1][0]
            if lo<=r['izt']<=hi:
                span = sorted({lo,hi,r['izt'],*(i for i in (1.5,2,3,5,7,10,15) if lo<i<hi)})
                C['vz_vs_iz'] = dict(x='iz_mA',y='vz_V',points=[[i,sig(v+integral(zz,r['izt'],i),5)] for i in span],src='ds',method='computed',loc=say(page,place)+' and the table of electrical characteristics',
                    cond=f"25 C at the junction, typical: nominal voltage at {r['izt']:g} mA plus the integral of zz_vs_iz")
                typ = at(zz,r['izt'])
                if typ>r['zzt']:
                    notes.append(f"The typical impedance of the figure at {r['izt']:g} mA, {typ:.3g} ohm, is above the {r['zzt']:g} ohm maximum of the table: the figure is a series average.")
            else:
                why['vz_vs_iz'] = f"the typical impedance is drawn for {lo:g} to {hi:g} mA, and the test current of this type, {r['izt']:g} mA, lies outside"
    if 'zzi' in f:
        for page,place,ends,volts in f['zzi']:
            if v in volts:
                g,c = lines(cache,key,page,place,ends,len(volts))
                q = sorted(c,key=lambda q:at(q,1.))[volts.index(v)]
                zz = [(i,sig(at(q,i),3)) for i in (.25,.5,1,2,5,9.5) if at(q,i)]
                C['zz_vs_iz'] = dict(x='iz_mA',y='zz_ohm',points=[list(p) for p in zz],cond='25 C, typical, the line labelled with this voltage',loc=say(page,place),**read)
                span = [i for i,_ in zz]
                C['vz_vs_iz'] = dict(x='iz_mA',y='vz_V',points=[[i,sig(v+integral(zz,r['izt'],i),5)] for i in span],src='ds',method='computed',loc=say(page,place)+' and the table of electrical characteristics',
                    cond=f"25 C at the junction, typical: nominal voltage at {r['izt']:g} mA plus the integral of zz_vs_iz")
    if 'zzpair' in f:                   # one line at the knee current, one at the test current of each type
        page,place,ends,_ = f['zzpair']
        g,c = lines(cache,key,page,place,ends,2)
        top,low = sorted(c,key=lambda q:-at(q,5.))
        pts = [(r['izk'],sig(at(top,v,slack=1.02),3)),(r['izt'],sig(at(low,v,slack=1.02),3))]
        C['zz_vs_iz'] = dict(x='iz_mA',y='zz_ohm',points=[list(p) for p in pts],cond='25 C, 1 kHz, typical, read at this nominal voltage: the line at 0.25 mA and the line at the test current of each type',loc=say(page,place),**read)
    if f.get('pair'):                   # typical impedance at two currents in the table
        pts = [(r['izk'],r['zzktyp']),(r['izt'],r['zztyp'])]
        C['zz_vs_iz'] = dict(x='iz_mA',y='zz_ohm',points=[list(p) for p in pts],cond='25 C, typical, the two test currents of the table',src='ds',method='table',loc=f"p. {r['page']} Table 8")
        C['vz_vs_iz'] = dict(x='iz_mA',y='vz_V',points=[[i,sig(v+integral(pts,r['izt'],i),5)] for i in sorted({r['izk'],r['izt'],2.}) if i<=r['izt']],src='ds',method='computed',loc=f"p. {r['page']} Table 8",
            cond=f"25 C at the junction, typical: nominal voltage at {r['izt']:g} mA plus the integral of zz_vs_iz, a power law between the two currents")
    # capacitance
    if 'cj' in f:
        page,place,ends,x0,bias,(a,b),step = f['cj']
        if step and step[0]<v<step[1]:
            why['cj_pF'] = why['cj_vs_vr'] = STEP.format(say(page,place),*step)
        elif not a*.98<=v<=b*1.02:
            why.setdefault('cj_pF',f'{say(page,place)} draws capacitance over the nominal voltage from {a:g} to {b:g} V')
            why.setdefault('cj_vs_vr',f'{say(page,place)} draws capacitance over the nominal voltage from {a:g} to {b:g} V')
        else:
            g,c = over(cache,key,f['cj'],len(bias))
            got = [(v/2 if u=='half' else float(u),value_of(q,v,ends[0][0]!='linear!')) for u,q in zip(bias,c)]
            pts = []
            for u,q in sorted((u,sig(q,3)) for u,q in got if q):
                if not pts or u>pts[-1][0]+.3 and q<pts[-1][1]:
                    pts.append((u,q))
            if len(pts)>1:
                C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=[list(q) for q in pts],cond='25 C, typical, read at this nominal voltage'+('; the last point is half of it' if bias[-1]=='half' else ''),loc=say(page,place),**read)
                u,q = pts[0]
                P['cj_pF'] = dict(typ=q,cond=f'VR {u:g} V, 25 C, typical, read at this nominal voltage',loc=say(page,place),**read)
                if u:
                    P['cj_at_V'] = dict(typ=u,cond='bias of cj_pF',src='ds',loc=say(page,place))
            else:
                why['cj_pF'] = why['cj_vs_vr'] = f'{say(page,place)}: fewer than two of its lines can be told apart at this voltage'
    if 'cj0' in f:
        page,place,ends,(a,b) = f['cj0']
        if a<=v<=b:
            g,(c,) = lines(cache,key,page,place,ends,1)
            P['cj_pF'] = dict(typ=sig(at(c,v,slack=1.02),3),cond='VR 0 V, 25 C, typical, read at this nominal voltage',loc=say(page,place),**read)
    # temperature coefficient: one typical line, or the two lines of a range
    if 'tempco_mV_K' not in P:
        for page,place,ends in f.get('tc',()):
            g,(c,) = lines(cache,key,page,place,ends,1)
            if c[0][0]*.99<=v<=c[-1][0]*1.01:
                t = figcurves.value(c,min(max(v,c[0][0]),c[-1][0])) if ends[0][0]=='linear!' else at(c,v)
                P.setdefault('tempco_mV_K',dict(typ=sig(t,3),cond='at the test current, typical, read at this nominal voltage',loc=say(page,place),src='ds',method='digitized',uncertainty='1 % of the axis on linear axes, 3 % of the value on logarithmic ones'))
        if 'tc' in f:
            why.setdefault('tempco_mV_K','the figures of the temperature coefficient do not cover this voltage: '+' and '.join(say(p,q) for p,q,_ in f['tc']))
        for page,place,ends in f.get('tcr',()):
            g,c = lines(cache,key,page,place,ends,2)
            if all(q[0][0]*.995<=v<=q[-1][0]*1.005 for q in c) and 'tempco_mV_K' not in P:
                t = sorted(figcurves.value(q,min(max(v,q[0][0]),q[-1][0])) if ends[0][0]=='linear!' else at(q,v) for q in c)
                P['tempco_mV_K'] = dict(min=sig(t[0],3),max=sig(t[1],3),cond='at the test current; the two lines of the range drawn over the nominal voltage',loc=say(page,place),src='ds',method='digitized',uncertainty='1 % of the axis on linear axes, 3 % of the value on logarithmic ones')
        if 'tcr' in f:
            why.setdefault('tempco_mV_K','the figures of the temperature coefficient range do not cover this voltage: '+' and '.join(say(p,q) for p,q,_ in f['tcr']))
    # forward curve
    if 'vf' in f:
        page,place,ends,*more = f['vf']
        temps = more[0] if more and more[0] else (25,)
        extra = more[1] if len(more)>1 else 'one curve for the series'
        g,c = lines(cache,key,page,place,ends,len(temps))
        level = max(max(q[0][1],1e-9) for q in c)*2
        c = sorted(c,key=lambda q:figcurves.value(sorted((y,x) for x,y in q),level))          # the hottest conducts at the least voltage
        q = sorted((y,x) for x,y in c[temps.index(25)])
        log = [(math.log(y),x) for y,x in q if y>0]
        pts = [[i,sig(figcurves.value(log,math.log(i)),4)] for i in (.01,.1,1,2,3,5,7,10,20,30,50,70,100,200,300,400) if log[0][0]<=math.log(i)<=log[-1][0]]
        if ends[1][0]=='linear!':
            pts = [p for p in pts if p[0]>=10]
        C['vf_vs_if'] = dict(x='if_mA',y='vf_V',points=pts,cond=f'25 C, {extra}' if 'maximum line' in extra else f'25 C, typical, {extra}',loc=say(page,place),src='ds',method='digitized',uncertainty='10 mV: half the width of the drawn line and of the labels\' fit')
    # breakdown curves of named types
    for page,place,ends,volts,error,levels in f.get('knee',()):
        if v not in volts:
            continue
        g,c = lines(cache,key,page,place,ends,len(volts))
        k = 1.
        if not isinstance(levels,tuple):
            k,levels = levels,(1e-5,1e-4,1e-3,1e-2,.1,1,2,5,10,15,19)
        c = sorted((sorted((y*k,x) for x,y in q) for q in c),key=lambda q:q[-1][1])
        q = c[volts.index(v)]
        levels = sorted({*levels,r['izt']})
        if ends[1][0]=='log!':
            q = [(math.log(y),x) for y,x in q if y>0]
            pts = [(i,figcurves.value(q,math.log(i))) for i in levels]
        else:
            pts = [(i,figcurves.value(q,i)) for i in levels]
        pts = rising([(i,x) for i,x in pts if x is not None])
        got = dict((i,x) for i,x in pts).get(r['izt'])
        if got is None:
            why['vz_vs_iz'] = f"the curve of {say(page,place)} ends below the test current of {r['izt']:g} mA"
            continue
        if not r['vmin']-error<=got<=r['vmax']+error:
            why['vz_vs_iz'] = f"the curve drawn for this type in {say(page,place)} reads {got:.4g} V at {r['izt']:g} mA, outside the {r['vmin']:g} to {r['vmax']:g} V of the table, so it is left out"
            continue
        C['vz_vs_iz'] = dict(x='iz_mA',y='vz_V',points=pts,cond='25 C, typical, the curve labelled with this voltage',src='ds',loc=say(page,place),method='digitized',uncertainty=f'about {error:g} V, half the width of the drawn line or 0.5 % of the axis',
            note=f"At the test current of {r['izt']:g} mA the figure reads {got:.4g} V, {(got/v-1)*100:+.1f} % from the nominal {v:g} V.")


def chosen(cache,key):
    f = S[key]
    rows,odd = table(cache,key)
    take = f.get('take',USUAL)
    have = {}
    for m,r in rows.items():
        have.setdefault(r['nom'],m)
    near = lambda v:next((have[u] for u in sorted(have,key=lambda u:abs(u-v)) if abs(u/v-1)<.015),None)
    return [near(v) for v in take if near(v)],[v for v in take if not near(v)],odd


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('series',nargs='+')
    ap.add_argument('--check',action='store_true',help='compare with the committed records instead of writing')
    a = ap.parse_args(argv)
    for key in S if a.series==['all'] else a.series:
        mpns,absent,odd = chosen(a.cache,key)
        print(f"{key}: {len(table(a.cache,key)[0])} rows, {len(mpns)} records"+(f'; no type for {absent}' if absent else ''))
        for line in odd:
            print('   not a full row:',line[:140])
        for m in mpns:
            try:
                rec = record(a.cache,key,m)
            except ValueError as e:
                print('  ',m,'FAILED',e)
                continue
            path = partlib.ROOT/'zener'/partlib.filename(m)
            if path.exists() and json.loads(path.read_text())['manufacturer']!=rec['manufacturer']:
                print('  ',m,'exists from another maker')
                continue
            if a.check:
                same = path.exists() and json.loads(path.read_text())==json.loads(json.dumps(partlib.annotate(rec)))
                print('  ',m,'same' if same else 'DIFFERS')
                continue
            partlib.write(path,rec)
            print('  ',m,sorted(rec.get('curves',{})),[g['key'] for g in rec['gaps'][:-2]])


if __name__=='__main__':
    main()
