# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md, class `zener`) for Zener diode series from the data sheet.

    python partgen_zener.py CACHE_DIR PART [PART ...] | all

CACHE_DIR/lcsc holds the sheets under their LCSC part code, each with its address in `<code>.url`. Nothing is
downloaded and nothing from the cache is committed.

One sheet covers a whole series, one table row per nominal voltage; the row is parsed, not retyped. The typical
figures of such sheets have the nominal voltage as the x axis (dynamic impedance, capacitance, temperature
coefficient): each record holds what those curves say at its own voltage. `vz_vs_iz` is the integral of the typical
impedance over the current, through the nominal voltage at the test current; where the sheet draws voltage against
current for each type instead, it holds that curve as drawn. The generator prints how far such a curve lies from the
nominal voltage at the test current, and how the computed curves of onsemi's BZX84C fit the table's limits at its two
other currents. onsemi's SPICE models are marked as licensed software: a record links to them, and nothing is read from them.
"""
import argparse
import datetime
import functools
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import figcurves
import junction
import figvec
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import declared
from partgen_onsemi_diode import S425,TWO
from partgen_regulator import STOCK,sig
from partgen_regulator import text as _text

KA = {'1':'cathode','2':'anode'}
F = {}

F['C82088'] = dict(maker='onsemi',revision='MMSZ5221BT1/D, March 2015, Rev. 14',printed='Rev. 14',pages=(3,4),
 row=re.compile(r'^ *(MMSZ52\d\d[BC])T1G(?:/T3G)? +\w\w +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) *$',re.M),suffix='T1G',
 what='500 mW Zener diode',package=dict(name='SOD-123 (onsemi CASE 425)',body_mm=S425['body_mm'],pins=KA,lands_mm=TWO(3.275,.91,1.22)),
 land='p. 7 case outline 425 soldering footprint: pads 0.91 x 1.22 mm, gap 2.36 mm, 4.19 mm over both; body maxima',
 rows='''pd_W|1|//500|.001|lead at 75 C; derate 6.7 mW/K above
theta_ja_K_W|1|//340|1|FR-5 board, minimum footprint
theta_K_W|1|//150|1|junction to lead
tj_max_C|1|-55//150|1|junction and storage
vf_V|3|//0.9|1|10 mA, 25 C
vf_at_mA|3|//10|1|test current of vf_V''',
 zz=(5,4,{1:(2.397,239.3),5:(2.382,61.22),20:(2.485,18.83)}),cj=(6,0,{'0':(2.436,344.1),'1':(2.397,254.5),'half':(2.415,239.8)}),
 tc=((5,0,(2.461,-1.633)),(5,1,(12.19,7.57))),vf=(5,5,(.6706,1.001),'drawn for the 75 V part MMSZ5267B'),vf_own={91.:((.6843,1.012),'drawn for this part')},pulse=(5,3,(.3043,49.1)))
F['C894530'] = dict(maker='onsemi',revision='MM3Z2V4T1/D, September 2014, Rev. 11',printed='Rev. 11',pages=(2,),
 row=re.compile(r'^ *(MM3Z\w+?)T1G +\w\w +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([−-]?[\d.]+) +([−-]?[\d.]+) +([\d.]+) *$',re.M),suffix='T1G',
 what='300 mW Zener diode',package=dict(name='SOD-323 (onsemi CASE 477)',body_mm=[1.8,1.35,1.0],pins=KA,lands_mm=TWO(2.225,.63,.83)),
 land='p. 5 case outline 477 soldering footprint: pads 0.63 x 0.83 mm, gap 1.60 mm, 2.85 mm over both; body maxima',
 rows='''pd_W|1|//300|.001|FR-4 board, 25 C; derate 2.4 mW/K above
theta_ja_K_W|1|//416|1|FR-4 board, 1 cm2 pad, single sided
tj_max_C|1|-65//150|1|junction and storage
vf_V|2|//0.9|1|10 mA, 25 C
vf_at_mA|2|//10|1|test current of vf_V''',
 ends={'Figure 1':(('log',3,80),('log',1,1000)),'Figure 3':(('log',4,70),('log',1,1000))},
 zz=(3,0,{1:(3.02,280.55),5:(3.02,71.79)}),cj=(3,2,{'0':(4.0,217.29),'1':(4.0,162.48),'half':(4.0,137.29)}),
 vf=(3,1,(.6706,1.014),'one curve for the series'))
F['C85181'] = dict(maker='Diodes Incorporated',revision='DS18010 Rev. 28 - 2, October 2017',printed='Rev. 28 - 2',pages=(2,3),
 row=re.compile(r'^ *(MMSZ52\d\dB) +\w\w +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d,]+) +([\d.]+) +([\d.]+) *$',re.M),suffix='-7-F',izk=.25,nominal_first=True,
 what='500 mW Zener diode',package=dict(name='SOD123 (Diodes Incorporated)',body_mm=[2.85,1.7,1.35],pins=KA,lands_mm=TWO(3.15,.9,.95)),
 land='p. 4 suggested pad layout: X 0.900, X1 4.050, Y 0.950 mm; body maxima',
 rows='''pd_W|2|//500|.001|lead at 75 C; 0.37 W at 25 C ambient
theta_ja_K_W|2|/338/|1|sheet note 5 board
tj_max_C|2|-65//150|1|operating and storage
vf_V|2|//0.9|1|10 mA, 25 C
vf_at_mA|2|//10|1|test current of vf_V''',drawn=lambda *a:drawn_mmsz(*a))

def why_figures(zz,knee,cj,tc=''):
    """Gap reasons of a sheet whose typical figures are drawn over the nominal voltage: what each covers."""
    return dict(zz_vs_iz=f'the sheet gives maxima at two currents for this voltage; {zz}',vz_vs_iz=f'needs the typical impedance over current; {knee} draw a few breakdown curves without naming their types',
        cj_vs_vr=cj,cj_pF=cj,tempco_mV_K=tc)


F['C82088']['why'] = why_figures('Figure 5 draws the typical impedance from 2.4 to 90 V','Figures 9 and 10','Figure 7 draws typical capacitance from 2.4 to 92 V','Figure 1 starts at 2.46 V and the table has none')
F['C894530']['why'] = why_figures('Figure 1 draws the typical impedance from 3.0 to 80 V','Figures 5 and 6','Figure 3 draws typical capacitance from 4.0 to 69 V')


# Table-only series: the sheet gives one table row per type and no typical figure that can be read per voltage.
# Each entry has `parse`, which returns {mpn: row}; a row holds nom, vmin, vmax, izt, zzt, izk, zzk, ir, vr, tc0, tc1,
# cmax, izsm (absent when the sheet has none), more (further currents: mA, least V, most V, most ohm), page, plus `tcat` the current of the temperature coefficient.
NUM = r'(-?[\d.]+)'


def _f(x):
    return float(x.replace('−','-').replace(',',''))


def voltage(name):
    """Nominal voltage of a type designation such as 5V1, 10 or 3V3."""
    return float(name.replace('V','.')) if 'V' in name else float(name)


def text(pdf,page):
    return _text(pdf,page).replace('\u2212','-')


def parse_bzt52c(pdf,f):
    out = {}
    row = re.compile(r'^\s*(BZT52C\w+)\s+(\w\w)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+'+NUM+r'\s+(-?[\d.]+|-)\s+(\d+)\s*$',re.M)
    for m in row.finditer(text(pdf,2)):
        name,mark,nom,lo,hi,izt,zzt,zzk,izk,ir,vr,tc0,tc1,iztc = m.groups()
        r = dict(nom=_f(nom),vmin=_f(lo),vmax=_f(hi),izt=_f(izt),zzt=_f(zzt),izk=_f(izk),zzk=_f(zzk),ir=_f(ir),vr=_f(vr),tc0=_f(tc0),tcat=_f(iztc),page=2)
        if tc1!='-':
            r['tc1'] = _f(tc1)
        if not r['vmin']<r['nom']<r['vmax'] or abs(r['nom']-voltage(name[6:]))>1e-9 or r['izt']!=r['tcat']:
            raise ValueError(f'{name}: row does not hold together: {r}')
        out[name+f['suffix']] = r
    return out


def parse_nexperia(pdf,f):
    out,first = {},re.compile(r'^\s*(\d+V?\d*)\s+([ABC])\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+'+NUM+r'\s+([\d.]+)\s+(\d+)\s+([\d.]+)\s*$')
    more = re.compile(r'^\s*([ABC])\s+([\d.]+)\s+([\d.]+)\s*$')
    for page,izt,izk in ((5,5.,1.),(6,5.,1.),(7,2.,.5)):
        shared,name = None,None
        for line in text(pdf,page).splitlines():
            if m:=first.match(line):
                name,sel,lo,hi,rk,rt,ir,vr,tc0,tc1,cd,iz = m.groups()
                shared = dict(nom=voltage(name),izt=izt,izk=izk,zzk=_f(rk),zzt=_f(rt),ir=_f(ir),vr=_f(vr),tc0=_f(tc0),tc1=_f(tc1),tcat=izt,cmax=_f(cd),izsm=_f(iz),page=page)
            elif m:=more.match(line):
                sel,lo,hi = m.groups()
            else:
                continue
            if shared is None:
                raise ValueError(f'p. {page}: row before any type')
            r = dict(shared,vmin=_f(lo),vmax=_f(hi))
            if not r['vmin']<r['vmax'] or not r['vmin']<=r['nom']*1.1 or not r['vmax']>=r['nom']*.9:
                raise ValueError(f'BZX84-{sel}{name}: {r}')
            out.setdefault(f'BZX84-{sel}{name}',r)
    return out


def parse_onsemi_bzx84(pdf,f):
    out = {}
    c = re.compile(r'^\s*(BZX84C\w+?LT1)(?:/T3)?G\s+(\w+)\s+'+r'\s+'.join([NUM]*3+[r'(\d+)']+[NUM]*2+[r'(\d+)']+[NUM]*2+[r'(\d+)']+[NUM]*4+[r'(\d+)'])+r'\s*$',re.M)
    for m in c.finditer(text(pdf,3)):
        name,mark,lo,nom,hi,zzt,v2l,v2h,zzk,v3l,v3h,zz3,ir,vr,tc0,tc1,cd = m.groups()
        r = dict(nom=_f(nom),vmin=_f(lo),vmax=_f(hi),zzt=_f(zzt),zzk=_f(zzk),ir=_f(ir),vr=_f(vr),tc0=_f(tc0),tc1=_f(tc1),cmax=_f(cd),page=3)
        big = r['nom']>=27
        r.update(izt=2. if big else 5.,izk=.5 if big else 1.,tcat=2. if big else 5.,more=((.1 if big else 1.,_f(v2l),_f(v2h),None),(10. if big else 20.,_f(v3l),_f(v3h),_f(zz3))))
        if not r['vmin']<r['nom']<r['vmax'] or abs(r['nom']-voltage(name[6:-3]))>1e-9:
            raise ValueError(f'{name}: {r}')
        out[name+'G'] = r
    b = re.compile(r'^\s*(BZX84B\w+?LT1G)(?:,\s*T3G)?\s+(\w+)\s+'+r'\s+'.join([NUM]*3+[r'(\d+)',NUM,NUM,NUM,NUM,r'(\d+)'])+r'\s*$',re.M)
    for m in b.finditer(text(pdf,4)):
        name,mark,lo,nom,hi,zzt,ir,vr,tc0,tc1,cd = m.groups()
        r = dict(nom=_f(nom),vmin=_f(lo),vmax=_f(hi),zzt=_f(zzt),ir=_f(ir),vr=_f(vr),tc0=_f(tc0),tc1=_f(tc1),cmax=_f(cd),page=4)
        big = r['nom']>=27
        r.update(izt=2. if big else 5.,tcat=2. if big else 5.)
        if not r['vmin']<r['nom']<r['vmax'] or abs(r['nom']-voltage(name[6:-4]))>1e-9:
            raise ValueError(f'{name}: {r}')
        out[name] = r
    return out


SOT23_ON = dict(name='SOT-23 (TO-236, onsemi CASE 318-08)',body_mm=[3.04,1.4,1.11],pins={'1':'anode','2':'no connection','3':'cathode'},
 lands_mm=[[1,-1.,-.95,.9,.8],[2,-1.,.95,.9,.8],[3,1.,0,.9,.8]])
SOT23_NX = dict(name='SOT-23 (TO-236AB, Nexperia SOT23)',body_mm=[3.0,1.4,1.1],pins={'1':'anode','2':'not connected','3':'cathode'},
 lands_mm=[[1,-1.,-.95,.7,.6],[2,-1.,.95,.7,.6],[3,1.,0,.7,.6]])

DIODES_MODEL = "the maker's SPICE page, which lists files such as BZT52C5V1.spice.txt and MMSZ5231B.spice.txt, and its product pages refuse automated requests (403)"
T = {}
T['C151588'] = dict(maker='Diodes Incorporated',revision='DS18004 Rev. 38 - 2, October 2017',printed='Rev. 38 - 2',parse=parse_bzt52c,suffix='-7-F',
 family='Diodes BZT52C series, planar die construction Zener diode, 500 mW',what='500 mW Zener diode',
 package=dict(name='SOD-123 (Diodes Incorporated SOD123)',body_mm=[2.85,1.7,1.35],pins=KA,lands_mm=TWO(3.15,.9,.95)),
 land='p. 4 package outline (maxima) and suggested pad layout: X 0.900, X1 4.050, Y 0.950 mm',
 rows='''pd_W|2|//500|.001|lead at 75 C; 0.37 W at 25 C ambient on FR-4 with 1 inch2 copper (note 8)
theta_ja_K_W|2|/338/|1|FR-4 board, 1 inch2 copper pad (note 8)
theta_jl_K_W|2|/150/|1|junction to lead, infrared scan method (note 9)
tj_max_C|2|-65//150|1|operating and storage
vf_V|2|//0.9|1|10 mA, 25 C
vf_at_mA|2|//10|1|test current of vf_V''',
 test='short pulse test (note 10)',
 doubts=[dict(kind='document',keys=['theta_jl_K_W','pd_W'],says='p. 2 thermal table gives RthJL 150 C/W, while note 7, attached to the 500 mW rating at TL 75 C, says RthJL = 132 C/W.',
    used='as printed at the place each value names; nothing is corrected.')],
 drawn=lambda *a:drawn_bzt52c(*a),
 why=dict(zz_vs_iz='the sheet gives maxima at two currents only and no typical impedance figure',vz_vs_iz='Fig. 2 to 4 draw the breakdown of 23 types; this one is not among them',spice_model=DIODES_MODEL))
T['C294621'] = dict(maker='Nexperia',revision='BZX84_SER Rev. 7, 1 January 2023',printed='Rev. 7',parse=parse_nexperia,suffix='',
 family='Nexperia BZX84 series, voltage regulator diodes, planar, 250 mW',what='250 mW Zener diode',package=SOT23_NX,
 land='p. 10 Fig. 11 outline: body maxima, pins 1 and 2 on one side and 3 alone on the other; functions from p. 2 Table 2. p. 11 Fig. 12 reflow footprint: solder lands 0.7 x 0.6 mm, 1.9 mm between the two on one side, rows 2 mm apart. Origin at the pattern centre, y down, the drawing turned a quarter turn',
 rows='''ppk_W|4|//40|1|non-repetitive, tp 100 us square wave, Tj 25 C before the surge (PZSM)
pd_W|4|//250|.001|Tamb up to 25 C, FR4 board, single-sided 70 um copper, standard footprint
theta_ja_K_W|4|//500|1|in free air, FR4 board, single-sided 70 um copper, standard footprint
theta_jl_K_W|4|//330|1|junction to the solder point of the cathode tab
tj_max_C|4|//150|1|junction temperature
vf_V|4|//0.9|1|10 mA, 25 C, pulse test tp up to 100 us
vf_at_mA|4|//10|1|test current of vf_V''',
 test='25 C',drawn=lambda *a:drawn_nexperia(*a),
 why=dict(zz_vs_iz='the sheet gives maxima at two test currents only and no typical impedance figure',cj_vs_vr='the sheet gives capacitance at VR 0 V only',
   spice_model="the maker's product pages and its folder of SPICE models refuse automated requests (403)"))
T['C154784'] = dict(maker='onsemi',revision='BZX84C2V4LT1/D, October 2016, Rev. 22',printed='Rev. 22',parse=parse_onsemi_bzx84,suffix='',
 family='onsemi BZX84 series, Zener voltage regulator diode, 250 mW SOT-23',what='250 mW Zener diode',package=SOT23_ON,
 land='p. 7 case 318-08 outline, maxima; soldering footprint of the same page: pads 0.90 x 0.80 mm, 2.90 mm over both rows (rows 2.00 mm apart), pitch 0.95 mm to the centre line. Origin at the pattern centre, y down, the drawing turned a quarter turn',
 rows='''pd_W|2|//250|.001|FR-5 board 25 C; derate 2.0 mW/K above (300 mW on alumina)
theta_ja_K_W|2|//500|1|FR-5 board; 417 K/W on alumina
tj_max_C|2|-65//150|1|junction and storage
vf_V|3|//0.90|1|10 mA, 25 C
vf_at_mA|3|//10|1|test current of vf_V''',
 test='pulse test, 25 C (note 3)',
 ends={'Figure 2':(('log',10,100),('log',1,100))},
 zz=(5,2,{1:(2.397,239.8),5:(2.379,61.34),20:(2.485,18.87)}),cj=(6,0,{'0':(2.436,345.),'1':(2.4,254.4),'half':(2.415,239.7)}),
 tc=((5,0,(2.462,-1.626)),(5,1,(12.16,7.556))),vf=(5,3,(.6706,1.004),'drawn for the 75 V part of the MMBZ52xxB series'),
 why=dict(zzk_ohm='the table of the tight-tolerance types gives the impedance at one current only',zzk_at_mA='the table of the tight-tolerance types gives the impedance at one current only'))


def _checked(name,r,nominal):
    if not r['vmin']<r['nom']<r['vmax'] or abs(r['nom']-nominal)>1e-9:
        raise ValueError(f'{name}: row does not hold together: {r}')
    return r


def parse_1n47(pdf,f):
    out,row = {},re.compile(r'^\s*(1N47\d\dA)\s+'+r'\s+'.join([NUM]*10)+r'\s*$',re.M)
    for page in (2,3):
        for m in row.finditer(text(pdf,page)):
            lo,nom,hi,izt,zzt,zzk,izk,ir,vr,izsm = map(_f,m.groups()[1:])
            out[m[1]] = _checked(m[1],dict(nom=nom,vmin=lo,vmax=hi,izt=izt,zzt=zzt,zzk=zzk,izk=izk,ir=ir,vr=vr,izsm=izsm/1e3,page=page),nom)
    return out


def parse_bzx585(pdf,f):
    out = {}
    first = re.compile(r'^\s*(\d+V?\d*)\s+B\s+'+r'\s+'.join([NUM]*13)+r'\s*$')
    more = re.compile(r'^\s*C\s+([\d.]+)\s+([\d.]+)\s*$')
    for page,izt,izk in ((4,5.,1.),(5,5.,1.),(6,2.,.5)):
        shared = None
        for line in text(pdf,page).splitlines():
            if m:=first.match(line):
                name,(lo,hi,kt,kx,tt,tx,ir,vr,tc0,tct,tc1,cd,iz) = m[1],map(_f,m.groups()[1:])
                shared = dict(nom=voltage(name),izt=izt,izk=izk,zzt=tx,zzt_typ=tt,zzk=kx,zzk_typ=kt,ir=ir,vr=vr,tc0=tc0,tct=tct,tc1=tc1,tcat=izt,cmax=cd,izsm=iz,page=page)
                kind = 'B'
            elif m:=more.match(line):
                kind,(lo,hi) = 'C',map(_f,m.groups())
            else:
                continue
            out[f'BZX585-{kind}{name}'] = _checked(name,dict(shared,vmin=lo,vmax=hi),voltage(name))
    return out


def parse_zmm(pdf,f):
    out = {}
    row = re.compile(r'^\s*ZMM (\d+V?\d*)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\.\.\.([\d.]+)\s+<([\d.]+)\s+<([\d.]+)\s+([\d.]+)\s+<([\d.]+)\s+<([\d.]+)\s+([\d.]+)\s+'+NUM+r'\.\.\.\+?'+NUM+r'\s*$',re.M)
    for page in (2,3):
        for m in row.finditer(text(pdf,page)):
            nom,izt,lo,hi,zzt,zzk,izk,ir,hot,vr,tc0,tc1 = map(_f,m.groups()[1:])
            out['ZMM'+m[1]] = _checked(m[1],dict(nom=nom,vmin=lo,vmax=hi,izt=izt,zzt=zzt,zzk=zzk,izk=izk,ir=ir,ir_hot=hot,vr=vr,tc0=sig(tc0*nom*10,4),tc1=sig(tc1*nom*10,4),tcat=izt,page=page),voltage(m[1]))
    return out


def parse_mm1w(pdf,f):
    out,row = {},re.compile(r'^\s*(MM1W(\d+V?\d*))\s+(F\w\w)\s+'+r'\s+'.join([NUM]*7)+r'\s*$',re.M)
    for page in (2,3):
        for m in row.finditer(re.sub(r'(?<=\d) ?\. ?(?=\d)','.',text(pdf,page))):       # digits are set apart around the point
            lo,nom,hi,izt,zzt,ir,vr = map(_f,m.groups()[3:])
            out[m[1]] = _checked(m[1],dict(nom=nom,vmin=lo,vmax=hi,izt=izt,zzt=zzt,ir=ir,vr=vr,page=page),voltage(m[2]))
    return out


SOD523_NX = dict(name='SOD-523 (SC-79, Nexperia SOD523)',body_mm=[1.2,.8,.65],pins=KA,lands_mm=TWO(1.4,.5,.6))
T['C140851'] = dict(maker='onsemi',revision='Fairchild 1N4728A - 1N4758A Rev. H3, April 2009, with an onsemi cover page',printed='Rev. H3',parse=parse_1n47,suffix='',hz='',
 family='onsemi (Fairchild) 1N4728A to 1N4758A, Zener diode, 1 W, DO-41 glass',what='1 W Zener diode',
 package=dict(name='DO-41 axial (glass case)',pins=KA),land='p. 2, case and the band that marks the cathode; pin numbers assigned here (cathode = 1). The sheet has no dimensioned drawing',
 rows="""pd_W|2|//1.0|1|lead at 50 C, lead length 3/8 inch; derate 6.67 mW/K above
tj_max_C|2|-65//200|1|operating and storage""",
 test='junction in thermal equilibrium, lead at 30 C, 3/8 inch lead length (note 1)',izsm='square wave surge, 8.3 ms (note 2)',
 why=dict(zz_vs_iz='the sheet gives maxima at two currents and no figures',vz_vs_iz='the sheet has no figures',cj_pF='the sheet gives no capacitance',cj_vs_vr='the sheet gives no capacitance',tempco_mV_K='the sheet gives no temperature coefficient',
  vf_V='the sheet gives no forward voltage; without it no simulation model can be built from this record',vf_at_mA='the sheet gives no forward voltage',theta_ja_K_W='the sheet gives only a derating of 6.67 mW/K against the lead temperature above 50 C',body_mm='the sheet has no dimensioned drawing of the case',
  lands_mm='axial leads; the sheet has no dimensioned drawing',spice_model="no model under these names was in the maker's files at hand; the sheet names none"))
T['C426826'] = dict(maker='Nexperia',revision='BZX585_SER Rev. 6, 4 December 2020',printed='Rev. 6',parse=parse_bzx585,suffix='',
 family='Nexperia BZX585 series, voltage regulator diodes, planar, 300 mW',what='300 mW Zener diode',package=SOD523_NX,
 land='p. 9 Fig. 11 outline: body 1.15-1.25 x 0.75-0.85 x 0.58-0.65 mm, middles, height the maximum. p. 10 Fig. 12 reflow footprint: solder lands 0.5 x 0.6 mm, centres 1.4 mm apart',
 rows="""ppk_W|3|//40|1|non-repetitive, tp 100 us square wave, Tamb 25 C before the surge (PZSM)
pd_W|3|//300|.001|Tamb 25 C, FR4 board, 35 mm2 copper at the cathode tab
theta_ja_K_W|3|//350|1|in free air, FR4 board, 35 mm2 copper at the cathode tab
theta_jl_K_W|3|//65|1|junction to the solder point of the cathode tab
tj_max_C|3|-65//150|1|junction temperature
vf_V|4|//0.9|1|10 mA, 25 C, pulse test tp up to 300 us
vf_at_mA|4|//10|1|test current of vf_V
vf_100mA_V|4|//1.1|1|100 mA, 25 C, pulse test tp up to 300 us""",
 test='25 C',izsm='non-repetitive, tp 100 us square wave, Tj 25 C before the surge',
 why=dict(zz_vs_iz='the sheet gives the resistance at two test currents only and no figure over current',vz_vs_iz='the sheet draws no breakdown curve',cj_vs_vr='the sheet gives capacitance at VR 0 V only',
   spice_model="the maker's product pages and its folder of SPICE models refuse automated requests (403)"))
T['C8062'] = dict(maker='Semtech Electronics',revision='ZMM 1...ZMM200, dated 20/09/2005',printed='20/09/2005',parse=parse_zmm,suffix='',hz='',
 family='Semtech Electronics ZMM series, silicon planar Zener diode, 500 mW',what='500 mW Zener diode',
 package=dict(name='MiniMELF (LL-34)',body_mm=[3.5,1.45,1.5],pins=KA),land='p. 1 drawing: 3.5 +/- 0.1 mm long, 1.45 +/- 0.05 mm in diameter, the last figure the maximum; the band marks the cathode, pin numbers assigned here (cathode = 1). No land pattern is given',
 rows="""pd_W|1|//500|.001|electrodes kept at 25 C ambient
tj_max_C|1|//175|1|junction temperature
vf_V|1|//1|1|100 mA, 25 C
vf_at_mA|1|//100|1|test current of vf_V""",
 theta=dict(max=300.,cond='electrodes kept at ambient temperature; printed 0.3 K/mW',src='ds',loc='p. 1 characteristics'),test='pulse of 20 ms, 25 C',tc_note='; the table prints percent per kelvin, converted here with the nominal voltage',
 notes=['The table is headed "smaller than" for the resistances and leakage currents; they are stored as maxima.'],
 why=dict(zz_vs_iz='p. 5 and 6 draw typical curves for some types; they are not digitized here',vz_vs_iz='p. 3 and 4 draw typical breakdown curves for some types; they are not digitized here',cj_pF='p. 5 draws the capacitance over the nominal voltage at VR 1 V and 2 V; it is not digitized here',
  cj_vs_vr='the sheet draws the capacitance at VR 1 V and 2 V only',lands_mm='the sheet gives no land pattern',spice_model='the sheet names no SPICE model; none was looked for elsewhere'))
T['C22435086'] = dict(maker='Zhuhai Hongjiacheng (R+O)',revision='MM1W3V3 THRU MM1W330, Rev:2.1',printed='Rev:2.1',parse=parse_mm1w,suffix='',hz='',
 family='Zhuhai Hongjiacheng (R+O) MM1W3V3 to MM1W330, silicon Zener diode, 1 W',what='1 W Zener diode',
 package=dict(name='SOD-123 (Zhuhai Hongjiacheng)',body_mm=[2.7,1.6,1.35],pins=KA,lands_mm=TWO(3.27,.91,1.22)),
 land='p. 4 outline: B 2.55-2.85, C 1.40-1.80 mm, middles, D 1.35 mm maximum; suggested pads J 0.91 mm least, K (gap) 2.36 mm most, M 1.22 mm least. The band marks the cathode (p. 1 diagram: terminal 1)',
 rows="""pd_W|1|//1000|.001|case at 75 C
theta_ja_K_W|1|/375/|1|the sheet states no board
tj_max_C|1|-55//150|1|junction temperature
vf_V|1|//1.2|1|200 mA, 25 C
vf_at_mA|1|//200|1|test current of vf_V""",test='25 C',
 notes=['1 W holds for a case at 75 C; with the 375 K/W to ambient of the same table the junction reaches 150 C at 0.33 W in 25 C air.'],
 why=dict(zzk_ohm='the table has no impedance at a low current, although p. 1 defines it',zzk_at_mA='the table has no impedance at a low current',zz_vs_iz='the sheet gives one maximum and no figure',vz_vs_iz='the sheet draws no breakdown curve',cj_pF='the sheet gives no capacitance',
  cj_vs_vr='the sheet gives no capacitance',tempco_mV_K='the sheet gives no temperature coefficient',spice_model='the sheet names no SPICE model; none was looked for elsewhere'))


@functools.lru_cache(maxsize=None)
def table_rows(cache):
    return {m:(k,r) for k,t in T.items() for m,r in t['parse'](cache/'lcsc'/(k+'.pdf'),t).items()}


def compare_limits(mpn,r,c,notes):
    """The computed typical curve of a BZX84C type against the table's voltage limits at its two other currents."""
    pts = [(math.log(i),x) for i,x in c['points']]
    for i,lo,hi,_ in r['more']:
        got = figcurves.value(pts,math.log(i))
        if got is None:
            continue
        LIMITS.append((max(lo-got,got-hi)/r['nom'],mpn,i,got,lo,hi))
        if not lo<=got<=hi:
            notes.append(f"vz_vs_iz: figure and table disagree: the curve computed from the typical impedance gives {got:.3g} V at {i:g} mA, the table {lo:g} to {hi:g} V.")


LIMITS = []


def table_record(mpn,cache,file,r):
    f,pdf = T[file],cache/'lcsc'/(file+'.pdf')
    if f['printed'] not in ' '.join(re.sub(r'\s+',' ',text(pdf,i)) for i in (1,2)).replace('−','-').replace('Rev. 28 -2','Rev. 28 - 2'):
        raise ValueError(f'{mpn}: {f["printed"]} is not on p. 1 or 2')
    v,P,C,notes,doubts,why = r['nom'],{},{},list(f.get('notes',[])),[],dict(f['why'])
    loc = f"p. {r['page']} electrical characteristics"
    def put(key,cond,**k):
        P[key] = dict(**{a:sig(b,6) for a,b in k.items()},cond=cond,src='ds',loc=loc)
    put('vz_V',f"{r['izt']:g} mA, {f['test']}",min=r['vmin'],typ=v,max=r['vmax'])
    if f['maker']=='Nexperia':
        P['vz_V']['note'] = 'the table prints the minimum and maximum only; the typical value is the voltage of the type designation'
        P['vz_V']['cond'] += ', tolerance sub-row of the type'
    put('vz_at_mA','test current of vz_V and zz_ohm',typ=r['izt'])
    hz = f.get('hz','' if f['maker']=='Nexperia' else ', 1 kHz')
    put('zz_ohm',f"{r['izt']:g} mA{hz}",**({'typ':r['zzt_typ']} if 'zzt_typ' in r else {}),max=r['zzt'])
    if 'zzk' in r:
        put('zzk_ohm',f"{r['izk']:g} mA{hz}",**({'typ':r['zzk_typ']} if 'zzk_typ' in r else {}),max=r['zzk'])
        put('zzk_at_mA','test current of zzk_ohm',typ=r['izk'])
    put('ir_uA',f"VR {r['vr']:g} V, 25 C",max=r['ir'])
    put('ir_at_V','test voltage of ir_uA',typ=r['vr'])
    if 'ir_hot' in r:
        put('ir_125C_uA',f"VR {r['vr']:g} V, 125 C",max=r['ir_hot'])
    tc = {k:r[a] for k,a in (('min','tc0'),('typ','tct'),('max','tc1')) if a in r}
    if tc:
        put('tempco_mV_K',f"at {r['tcat']:g} mA"+('' if 'tc1' in r else '; the sheet prints no maximum (-)')+f.get('tc_note',''),**tc)
    if 'cmax' in r:
        put('cj_pF','VR 0 V, 1 MHz',max=r['cmax'])
    if 'izsm' in r:
        put('izsm_A',f.get('izsm','non-repetitive, tp 100 us square wave, Tj 25 C'),max=r['izsm'])
    for i,lo,hi,z in r.get('more',()):
        at = f'{i:g}mA'.replace('.','p')
        put(f'vz_{at}_V',f"{i:g} mA, {f['test']}",min=lo,max=hi)
        if z:
            put(f'zz_{at}_ohm',f'{i:g} mA, 1 kHz',max=z)
    P.update(declared(pdf,f['rows']),**({'theta_ja_K_W':dict(f['theta'])} if 'theta' in f else {}))
    figures_over_voltage(cache,file,f,r,P,C,notes,doubts,loc)
    if 'drawn' in f:
        got = f['drawn'](cache,file,r)
        P.update(got['params'])
        C.update(got['curves'])
        why.update(got['why'])
    if 'more' in r and 'vz_vs_iz' in C:
        compare_limits(mpn,r,C['vz_vs_iz'],notes)
    models = []
    if f['maker']=='onsemi' and 'spice_model' not in why:
        why['spice_model'] = f"onsemi's model library path returned no file under this part's name ({mpn[:-1].lower()}.lib)"
        lib = cache/'onsemi'/(mpn[:-1].lower()+'.lib')
        if lib.exists():
            models.append(dict(kind='spice',url=f'https://www.onsemi.com/download/models/lib/{lib.name}',note=partlib.MARKED))
    P = {k:P[k] for k in sorted(P,key=lambda k:partlib.REQUIRED['zener'].index(k) if k in partlib.REQUIRED['zener'] else 99)}
    pk = dict(f['package'],src='ds',loc=f['land'])
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'zener'},status='research record',
        summary=f"{mpn}: {v:g} V, {r['vmin']:g} to {r['vmax']:g} V, {f['what']}, {f['package']['name'].split(' (')[0]}, at most {r['zzt']:g} ohm at {r['izt']:g} mA.",
        family=f['family'],variants=[dict(mpn=mpn,note='this record; the series is one record per type')],
        sources=[dict(id='ds',kind='datasheet',url=pdf.with_suffix('.url').read_text().strip(),revision=f['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
            sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),note=f"copy of the maker's sheet kept by LCSC under {file}")],
        params=P,curves=C,package=pk,models=models,notes=notes)
    if doubts or f.get('doubts'):
        rec['ambiguities'] = doubts+f.get('doubts',[])
    if mpn.startswith('BZX84C') and f['maker']=='onsemi' and r['izk']==.5:
        rec['ambiguities'] = doubts+[dict(kind='document',keys=['zzk_ohm','zzk_at_mA'],says='p. 3, table of 27 V and above: the header of the second impedance column reads IZT4 = 0.5 mA while the header of the voltage columns before it reads IZT2 = 0.1 mA.',
            used='zzk_ohm is stored at 0.5 mA, the current printed over the impedance column itself.')]
    if mpn=='BZX84C3V9LT1G':
        rec['ambiguities'] = rec.get('ambiguities',[])+[dict(kind='document',keys=['tempco_mV_K'],says='p. 3 prints a temperature coefficient of -3.5 to -2.5 mV/K for this type, while the types below and above it (2V4 to 4V3) all have -3.5 to 0; Figure 1 reads -0.6 mV/K typical at 3.9 V. The -2.5 may be a misprint for 0.',
            used='the limits as printed; the typical value of the figure lies outside them and is not stored.')]
    rec = json.loads(json.dumps({k:x for k,x in rec.items() if x}))
    rec['gaps'] = [dict(key=k,reason=why[k]) for k in partlib.missing(rec)]+([] if models else [dict(key='spice_model',reason=why['spice_model'])])+[STOCK]
    return rec


def rows(file,cache):
    """{type number: the row's values} of a series table."""
    f,out = F[file],{}
    for page in f['pages']:
        for m in f['row'].finditer(text(cache/'lcsc'/(file+'.pdf'),page)):
            v = [float(x.replace(',','').replace('−','-')) for x in m.groups()[1:]]
            keys = ('nom','min','max','izt','zzt','zzk','ir','vr') if f.get('nominal_first') else ('min','nom','max','izt','zzt','zzk','izk','ir','vr','tc0','tc1','cmax')
            out.setdefault(m[1]+f['suffix'],dict(zip(keys,v),page=page))
    return out


def curve(cache,file,page,index,start,spread=.01):
    f = {**F,**T}[file]
    g = figvec.figures(cache/'lcsc'/(file+'.pdf'),page,tol=.03,ends=f.get('ends'))[index]
    hit = [c for c in figcurves.curves(g) if all(abs(a/b-1)<spread for a,b in zip(c[0],start))]
    if not hit:
        raise ValueError(f'{file} p. {page} figure {index}: no curve starts at {start}')
    return max(hit,key=len)


def at(points,x,slack=1.05):
    """Log-log value; a curve that starts or ends within `slack` of x gives its end value."""
    if x<points[0][0]:
        return points[0][1] if points[0][0]/x<slack else None
    if x>points[-1][0]:
        return points[-1][1] if x/points[-1][0]<slack else None
    for (a,b),(c,d) in zip(points,points[1:]):
        if a<=x<=c:
            return d if a==c else math.exp(math.log(b)+math.log(x/a)/math.log(c/a)*math.log(d/b))


def integral(zz,i0,i1):
    """Volts from i0 to i1 (mA) along an impedance curve [(mA, ohm)] that is a power law between its points."""
    if i1<i0:
        return -integral(zz,i1,i0)
    total = 0.
    for (a,b),(c,d) in zip(zz,zz[1:]):
        lo,hi = max(a,i0),min(c,i1)
        if lo<hi:
            n = math.log(d/b)/math.log(c/a)
            k = b/a**n
            total += k*(math.log(hi/lo) if abs(n+1)<1e-9 else (hi**(n+1)-lo**(n+1))/(n+1))
    return total*1e-3


def figures_over_voltage(cache,file,f,r,P,C,notes,doubts,loc):
    """What the figures drawn over the nominal voltage say at this record's voltage: adds to params P, curves C, notes and doubts."""
    v = r['nom']
    fig = lambda page,index:f'p. {page} figure {index+1} of the page'
    read = dict(src='ds',method='digitized',uncertainty='2 % of the axis')
    have = P.get('tempco_mV_K')
    for page,index,start in f.get('tc',()):
        c = curve(cache,file,page,index,start,spread=.02)
        if c[0][0]*.98<=v<=c[-1][0]*1.01:
            typ = dict(typ=sig(figcurves.value(c,min(max(v,c[0][0]),c[-1][0])),3),cond='at the test current, -55 to 150 C, typical',loc=fig(page,index),**read)
            if 'typ' in P.get('tempco_mV_K',{}):            # two figures meet at this voltage: the first is stored, the second named
                P['tempco_mV_K']['cond'] += f"; {fig(page,index)} begins at this voltage and reads {typ['typ']:g}"
            elif not have or 'min' not in have:
                P['tempco_mV_K'] = typ
            elif have['min']<=typ['typ']<=have['max']:
                P['tempco_mV_K'] = dict(have,typ=typ['typ'],cond=have['cond']+' (limits); typical read from the figure for -55 to 150 C',loc=typ['loc']+' (typ), '+have['loc']+' (min, max)',**{k:read[k] for k in ('method','uncertainty')})
            else:
                doubts.append(dict(kind='figure',keys=['tempco_mV_K'],says=f"{typ['loc']} reads {typ['typ']:g} mV/K typical at {v:g} V, the table gives {have['min']:g} to {have['max']:g} mV/K.",
                    used='the limits of the table; the value of the figure is given here only.'))
    if 'zz' in f:
        page,index,which = f['zz']
        zz = [(i,at(curve(cache,file,page,index,s),v)) for i,s in sorted(which.items())]
        zz = [(i,sig(z,3)) for i,z in zz if z]
        if len(zz)>1:
            C['zz_vs_iz'] = dict(x='iz_mA',y='zz_ohm',points=[list(q) for q in zz],cond='25 C, 1 kHz, typical, read at this nominal voltage',loc=fig(page,index),**read)
            lo,hi = zz[0][0],zz[-1][0]
            if lo<=r['izt']<=hi:
                span = sorted({lo,hi,r['izt'],*(i for i in (1.5,2,3,5,7,10,15) if lo<i<hi)})
                C['vz_vs_iz'] = dict(x='iz_mA',y='vz_V',points=[[i,sig(v+integral(zz,r['izt'],i),5)] for i in span],src='ds',method='computed',loc=fig(page,index)+' and '+loc,
                    cond=f"25 C at the junction, typical: nominal voltage at {r['izt']:g} mA plus the integral of zz_vs_iz")
                typ = at(zz,r['izt'])
                if typ>r['zzt']:
                    notes.append(f"The typical impedance of the figure at {r['izt']:g} mA, {typ:.3g} ohm, is above the {r['zzt']:g} ohm maximum of the table: the figure is a series average.")
    if 'cj' in f:
        page,index,which = f['cj']
        c = {k:at(curve(cache,file,page,index,s),v) for k,s in which.items()}
        pts = sorted((dict([('0',0.),('1',1.),('half',v/2)])[k],sig(x,3)) for k,x in c.items() if x)
        if len(pts)==3 and all(b[0]>a[0]+.3 and b[1]<a[1] for a,b in zip(pts,pts[1:])) or len(pts)==3 and (pts:=[pts[0],pts[-1]]) and pts[1][1]<pts[0][1]:
            C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=[list(q) for q in pts],cond='25 C, 1 MHz, typical, read at this nominal voltage; the last point is half of it',loc=fig(page,index),**read)
            P['cj_pF'] = dict(typ=pts[0][1],cond='VR 0 V, 1 MHz, typical'+(f"; the table gives {r['cmax']:g} max" if 'cmax' in r else ''),loc=fig(page,index),**read)
            if 'cmax' in r and pts[0][1]>r['cmax']:
                del P['cj_pF']['typ']
                notes.append(f"The capacitance figure reads {pts[0][1]:g} pF at 0 V, above the {r['cmax']:g} pF maximum of the table: the figure is a series average.")
            if 'cmax' in r:
                P['cj_pF'].update(max=r['cmax'],loc=fig(page,index)+' (typ), '+loc+' (max)')
    if 'cmax' in r and 'cj_pF' not in P:
        P['cj_pF'] = dict(max=sig(r['cmax'],6),cond='VR 0 V, 1 MHz',src='ds',loc=loc)
    if 'vf' in f:
        page,index,start,say = f['vf']
        start,say = f.get('vf_own',{}).get(v,(start,say))
        c = curve(cache,file,page,index,start)
        c = sorted((y,x) for x,y in c)
        pts = [[i,sig(figcurves.value(c,i),4)] for i in (1.5,2,3,5,7,10,20,30,50,70,100,200,300) if c[0][0]<=i<=c[-1][0]]
        C['vf_vs_if'] = dict(x='if_mA',y='vf_V',points=pts,cond=f'25 C, typical, {say}',loc=fig(page,index),**read)
    if 'pulse' in f:
        page,index,start = f['pulse']
        P['ppk_W'] = dict(typ=sig(at(curve(cache,file,page,index,start),1.),3),cond='rectangular pulse of 1 ms, 25 C, not repetitive: the maximum of the figure',loc=fig(page,index),**read)


@functools.lru_cache(maxsize=None)
def outlines(pdf,page,colour):
    """The page's shapes filled with a colour that starts with `colour` (red, in percent), in page points."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    out = []
    for tag in re.findall(r'<path\b[^>]*>',re.sub(r'<defs>.*?</defs>','',svg,flags=re.S),re.S):
        if f'fill:rgb({colour}' in tag:
            if 'matrix' in tag:
                raise ValueError(f'p. {page}: a filled shape under a transform')
            for part in re.search(r'\sd="([^"]*)"',tag)[1].split('M')[1:]:
                out.append(figvec.outline(part))
    return out


def scan(shapes,at,lo,hi,down=False,join=.15,widest=3):
    """Middles of the strokes that a horizontal line at height `at` (down: a vertical line) crosses between lo and hi.
    For curves drawn as filled outlines, whole or cut into slivers."""
    spans = []
    for s in shapes:
        s = [(b,a) for a,b in s] if down else s
        x = sorted(a[0]+(b[0]-a[0])*(at-a[1])/(b[1]-a[1]) for a,b in zip(s,s[1:]+s[:1]) if (a[1]-at)*(b[1]-at)<0)
        spans += [q for q in zip(x[::2],x[1::2]) if lo<=q[0] and q[1]<=hi]
    out = []
    for a,b in sorted(spans):
        if out and a<=out[-1][1]+join:
            out[-1][1] = max(out[-1][1],b)
        else:
            out.append([a,b])
    if any(b-a>widest for a,b in out):
        raise ValueError(f'two strokes run into each other at {at:.1f}')
    return [(a+b)/2 for a,b in out]


@functools.lru_cache(maxsize=None)
def plots(pdf,page,ends=(),tol=.02):
    return figvec.figures(str(pdf),page,tol=tol,ends=dict(ends))


def scale(g):
    """(value to page points, page points to value) of the two axes of a figure."""
    to = []
    for kind,(a,b),(p,q) in ((g['x'],g['limits'][:2],(g['frame'][0],g['frame'][2])),(g['y'],g['limits'][2:],(g['frame'][3],g['frame'][1]))):
        f,i = (math.log10,lambda u:10**u) if kind=='log' else (lambda u:u,lambda u:u)
        to.append((lambda v,f=f,a=a,b=b,p=p,q=q:p+(f(v)-f(a))/(f(b)-f(a))*(q-p),lambda x,f=f,i=i,a=a,b=b,p=p,q=q:i(f(a)+(x-p)/(q-p)*(f(b)-f(a)))))
    return to


def filled_over_x(pdf,page,index,ends,x,keep,colour='12.199',widest=3):
    """The y values of the filled curves of a figure at x (or within 1 % of it, for a curve that ends there), smallest first.
    Letters and dashes have the colour of the curves: keep(x0, x1, y0, y1), the box of a shape in axis units, says which are curves."""
    g = plots(pdf,page,ends)[index]
    (px,vx),(_,vy) = scale(g)
    x0,y0,x1,y1 = g['frame']
    shapes = []
    for s in outlines(pdf,page,colour):
        (a,b),(c,d) = ((min(q),max(q)) for q in zip(*s))
        if a>x0-2 and b<x1+2 and c>y0-2 and d<y1+2 and b>a and keep(vx(a),vx(b),vy(d),vy(c)):
            shapes.append(s)
    for near in (x,x*.99,x*1.01):
        got = scan(shapes,px(near),y0+1,y1-1,down=True,widest=widest)
        if got:
            return sorted(vy(q) for q in got)
    return []


def rising(points):
    """Voltage over current without the backward steps of the drawing (less than its stroke is wide)."""
    out = []
    for i,v in points:
        if out and v<out[-1][1]-.03*max(1,v/10):
            raise ValueError(f'the voltage falls to {v:.4g} V at {i:g} mA')
        out.append([i,sig(max(v,out[-1][1]) if out else v,4)])
    return out


def knee(points,r,loc,cond,error):
    """vz_vs_iz as drawn, compared with the table row at the test current."""
    c = dict(x='iz_mA',y='vz_V',points=rising(points),cond=cond,src='ds',loc=loc,method='digitized',uncertainty=f'about {error:g} V, half the width of the drawn line or 0.5 % of the axis')
    got = figcurves.value([(math.log(i),v) for i,v in c['points']],math.log(r['izt']))
    lo,hi = r.get('vmin',r.get('min')),r.get('vmax',r.get('max'))
    c['note'] = f"At the test current of {r['izt']:g} mA the figure reads {got:.4g} V, {(got/r['nom']-1)*100:+.1f} % from the nominal {r['nom']:g} V."
    if not lo-error<=got<=hi+error:
        c['note'] = f"Figure and table disagree: at {r['izt']:g} mA the figure reads {got:.4g} V, the table gives {lo:g} to {hi:g} V."
    DEVIATION.append((abs(got/r['nom']-1),got,r['nom'],loc))
    return c


DEVIATION = []


def traces_at(g,levels):
    """{lowest voltage of the trace at a level: [(level, voltage)]} of a voltage-current figure whose curves are strokes."""
    out = []
    for t in g['traces']:
        q = t['points'] if t['points'][0][1]<t['points'][-1][1] else t['points'][::-1]
        top = max(y for _,y in q)
        if top<min(levels) or len(q)<5:
            continue
        pts = []
        for i in levels:
            hit = [a+(c-a)*(i-b)/(d-b) for (a,b),(c,d) in zip(q,q[1:]) if b!=d and min(b,d)<=i<=max(b,d)]
            if hit:
                pts.append((i,hit[-1]))
        out.append(pts)
    return sorted(out,key=lambda p:p[0][1])


LEVELS = (1,2,3,5,7,10,15,20,25,30,40,47)


def knees(g,names,levels=LEVELS):
    got = traces_at(g,levels)
    if len(got)!=len(names):
        raise ValueError(f'{len(got)} curves for {len(names)} labels')
    return dict(zip(names,got))


def capacitance_1_2(pdf,page,index,ends,v,loc):
    """Diodes' figure of capacitance over nominal voltage, one line at VR 1 V and one at 2 V: (params, curves) or None."""
    c = filled_over_x(pdf,page,index,ends,v,lambda a,b,c,d:b/a>1.12 or a<2.34)
    if len(c)!=2:
        return None
    two,one = (sig(x,3) for x in c)
    read = dict(src='ds',method='digitized',loc=loc,uncertainty='3 %: logarithmic axes, the grid is drawn to 1 % of the axis')
    return (dict(cj_pF=dict(typ=one,cond='VR 1 V, 1 MHz, 25 C, typical, read at this nominal voltage',**read),cj_at_V=dict(typ=1.,cond='bias of cj_pF',src='ds',loc=loc)),
        dict(cj_vs_vr=dict(x='vr_V',y='cj_pF',points=[[1.,one],[2.,two]],cond='1 MHz, 25 C, typical, read at this nominal voltage',**read)))


BZT_ENDS = (((3,190,600),(('log',1,100),('log',10,1000))),)
BZT_LOW = (2.,2.4,2.7,3.,3.3,3.6,3.9,4.3,4.7,5.1,5.6,6.2,6.8,7.5)


def drawn_bzt52c(cache,file,r):
    pdf,v = cache/'lcsc'/(file+'.pdf'),r['nom']
    g,out = plots(pdf,3,BZT_ENDS),dict(params={},curves={},why={})
    cond = 'TJ 25 C, typical, the curve labelled with this type'
    if v in BZT_LOW:                        # Fig. 2 is cut into slivers of colour 7.449; 5 mA carries a dashed line and is read beside it
        (_,vx),(py,_) = scale(g[1])
        x0,_,x1,_ = g[1]['frame']
        def level(i):
            q = scan(outlines(pdf,3,'7.449'),py(i),x0+1,x1-1)
            if len(q)!=len(BZT_LOW):
                raise ValueError(f'Fig. 2: {len(q)} curves at {i} mA')
            return vx(q[BZT_LOW.index(v)])
        pts = [(i,(level(4.7)+level(5.3))/2 if i==5 else level(i)) for i in (1,2,3,5,7,10,15,19.5)]
        out['curves']['vz_vs_iz'] = knee(pts,r,'p. 3 Fig. 2',cond,.05)
    elif v in (names:=(10.,12.,15.,18.,22.,27.,33.,36.)):
        out['curves']['vz_vs_iz'] = knee(knees(g[2],names)[v],r,'p. 3 Fig. 3',cond,.2)
    elif v==39:
        l, = [q for _,_,w,ls in figvec._paths(subprocess.run(['pdftocairo','-svg','-f','3','-l','3',str(pdf),'-'],check=True,capture_output=True).stdout.decode()) for q in ls
              if not figvec._straight(q) and g[3]['frame'][0]<q[0][0]<g[3]['frame'][2] and abs(q[0][1]-g[3]['frame'][3])<1 and abs(q[1][1]-g[3]['frame'][1])<1]
        (_,vx),(py,_) = scale(g[3])
        (a,b),(c,d) = l[:2]
        out['curves']['vz_vs_iz'] = knee([(i,vx(a+(c-a)*(py(i)-b)/(d-b))) for i in (1,2,3,5,7,9.9)],r,'p. 3 Fig. 4',cond,.5)
    got = capacitance_1_2(pdf,3,4,BZT_ENDS,v,'p. 3 Fig. 5')
    if got:
        out['params'],curves = got
        out['curves'].update(curves)
    else:
        say = 'Fig. 5 draws typical capacitance at VR 1 V and 2 V over the nominal voltage; '+('it starts at 2.3 V' if v<2.3 else 'it ends at 42 V' if v>42 else
            'near this voltage one or both of its lines are dashed, in two branches that do not meet')
        out['why'].update(cj_pF=say,cj_vs_vr=say)
    return out


MMSZ_ENDS = (((3,450,400),(('log',1,100),('log',10,1000))),((3,190,600),(('log',1,100),('log',1,1000))),((3,450,600),(('linear',0,40),('linear',-.08,.14))))


def drawn_mmsz(cache,file,r):
    pdf,v = cache/'lcsc'/(file+'.pdf'),r['nom']
    g,out = plots(pdf,3,MMSZ_ENDS),dict(params={},curves={},why={})
    cond = 'TJ 25 C, typical, the curve labelled with this voltage'
    for k,names,error in ((1,(5.6,6.8,8.2),.05),(2,(10.,12.,15.,18.,22.,27.,33.,36.,39.),.2)):
        if v in names:
            out['curves']['vz_vs_iz'] = knee(knees(g[k],names)[v],r,f'p. 3 Figure {k+1}',cond,error)
    out['why']['vz_vs_iz'] = 'Figures 2 and 3 draw the breakdown of 12 voltages; this one is not among them'
    got = capacitance_1_2(pdf,3,3,MMSZ_ENDS,v,'p. 3 Figure 4')
    if got:
        out['params'],curves = got
        out['curves'].update(curves)
    else:
        out['why'].update({k:'Figure 4 draws typical capacitance over the nominal voltage from 5.4 V up' for k in ('cj_pF','cj_vs_vr')})
    z = filled_over_x(pdf,3,4,MMSZ_ENDS,v,lambda a,b,c,d:not (a>11 and b<24 and c>110 and d<160),widest=40)
    if len(z)==1:
        out['params']['zz_1mA_ohm'] = dict(typ=sig(z[0],3),cond='1 mA, typical, read at this nominal voltage',src='ds',loc='p. 3 Figure 5',method='digitized',uncertainty='5 %: logarithmic axes, the grid is drawn to 1 % of the axis')
    out['why']['zz_vs_iz'] = 'the sheet gives maxima at two currents and draws the typical impedance at 1 mA only (Figure 5, zz_1mA_ohm)'
    t = filled_over_x(pdf,3,5,MMSZ_ENDS,v,lambda *box:True,colour='7.449',widest=40)
    if len(t)==1:
        out['params']['tempco_mV_K'] = dict(typ=sig(t[0]*v*10,3),cond=f'at the test current, typical; {t[0]:.3g} %/C read at this nominal voltage, times the voltage',src='ds',loc='p. 3 Figure 6',method='digitized',uncertainty=f'0.002 %/C, {.02*v:.2g} mV/K')
    else:
        out['why']['tempco_mV_K'] = 'Figure 6 draws the temperature coefficient from 3.6 to 36 V; the table has none'
    return out


NX_ENDS = {8:(((8,420,170),(('linear',.4,1.),('log!',1e-3,1e3))),((8,170,420),(('linear',.4,1.),('log!',1e-3,1e3))),((8,420,420),(('linear',.4,1.),('log!',1e-3,1e3)))),
 9:(((9,120,150),(('linear',.4,1.),('log!',1e-3,1e3))),((9,420,150),(('log!',.1,100),('linear',-2,.5))),((9,170,420),(('log!',.1,100),('linear',-4,12))),((9,420,420),(('linear',0,8),('log!',1e-9,.1)))),
 10:(((10,170,170),(('linear',0,25),('log!',1e-8,.1))),((10,420,170),(('linear',20,80),('log!',1e-9,.1))))}
NX_KNEES = ((9,3,'Fig. 8',.04,(2.4,2.7,3.,3.3,3.6,3.9,4.3,4.7,5.1,5.6,6.2,6.8)),(10,0,'Fig. 9',.12,(7.5,8.2,9.1,10.,11.,12.,13.,15.,16.,18.,20.,22.,24.)),
    (10,1,'Fig. 10',.3,(27.,30.,33.,36.,39.,43.,47.,51.,56.,62.,68.,75.)))
NX_TC = ((9,1,'Fig. 6',(4.7,4.3,3.9,3.6,3.3,3.,2.7,2.4),.02),(9,2,'Fig. 7',(5.1,5.6,6.2,6.8,7.5,8.2,9.1,10.,11.,12.,13.,15.),.1))
NX_VF = {2.4:(8,1,'Fig. 2'),6.8:(8,2,'Fig. 3'),7.5:(8,3,'Fig. 4'),75.:(9,0,'Fig. 5')}


def drawn_nexperia(cache,file,r):
    pdf,v = cache/'lcsc'/(file+'.pdf'),r['nom']
    out = dict(params={},curves={},why={})
    fig = lambda page,index:plots(pdf,page,NX_ENDS[page])[index]
    for page,index,name,error,names in NX_KNEES:
        if v in names:
            cs = sorted((sorted((y*1e3,x) for x,y in t['points']) for t in fig(page,index)['traces']),key=lambda c:c[-1][1])
            if len(cs)!=len(names):
                raise ValueError(f'{name}: {len(cs)} curves for {len(names)} labels')
            c = cs[names.index(v)]
            log = [(math.log(i),x) for i,x in c]
            pts = [(i,figcurves.value(log,math.log(i))) for i in (2e-6,1e-5,1e-4,1e-3,1e-2,.1,.3,1,2,5,10,15,19) if c[0][0]<=i<=c[-1][0]]
            out['curves']['vz_vs_iz'] = knee(pts,r,f'p. {page} {name}','Tj 25 C, typical, one curve for the A, B and C types of this voltage',error)
    for page,index,name,names,error in NX_TC:
        if v in names:
            g = fig(page,index)
            left = {}
            for t in g['traces']:                       # each curve is two pieces that meet at 0.25 mA
                a,b = t['points'][0],t['points'][-1]
                left.setdefault('b' if b[0]>1 else 'a',[]).append(t['points'])
            c = sorted(left['b'],key=lambda q:q[0][1])
            if len(c)!=len(names):
                raise ValueError(f'{name}: {len(c)} curves for {len(names)} labels')
            c = c[names.index(v)]
            head = [q for q in left.get('a',[]) if abs(q[-1][1]-c[0][1])<1e-6]
            c = (head[0][:-1] if len(head)==1 else [])+c
            pts = [[i,sig(figcurves.value(c,i),3)] for i in (.11,.2,.3,.5,1,2,5,10,14.9,20,30,50) if c[0][0]<=i<=c[-1][0]]
            curve = out['curves']['tempco_vs_iz'] = dict(x='iz_mA',y='tempco_mV_K',points=pts,cond='Tj 25 to 150 C, typical, one curve for the A, B and C types of this voltage',src='ds',loc=f'p. {page} {name}',method='digitized',uncertainty=f'{error:g} mV/K')
            got = figcurves.value(pts,r['izt'])
            if not r['tc0']-error<=got<=r['tc1']+error:
                curve['note'] = f"Figure and table disagree: the figure reads {got:.3g} mV/K at {r['izt']:g} mA, the table gives {r['tc0']:g} to {r['tc1']:g} mV/K."
    if v in NX_VF:
        page,index,name = NX_VF[v]
        c, = [sorted((y,x) for x,y in t['points']) for t in fig(page,index)['traces']]
        c = [(math.log(i),x) for i,x in c]
        out['curves']['vf_vs_if'] = dict(x='if_mA',y='vf_V',points=[[i,sig(figcurves.value(c,math.log(i)),4)] for i in (.01,.1,1,2,3,5,7,10,20,30,50,70,100,200)],cond='Tj 25 C, typical, drawn for the A, B and C types of this voltage',src='ds',loc=f'p. {page} {name}',method='digitized',uncertainty='0.003 V')
    return out


def record(mpn,cache):
    hit = table_rows(cache).get(mpn)
    if hit:
        return table_record(mpn,cache,*hit)
    file,r = next((k,q[mpn]) for k in F for q in [rows(k,cache)] if mpn in q)
    f,pdf = F[file],cache/'lcsc'/(file+'.pdf')
    if f['printed'] not in ' '.join(re.sub(r'\s+',' ',text(pdf,i)) for i in (1,2)).replace('−','-').replace('Rev. 28 -2','Rev. 28 - 2'):
        raise ValueError(f'{mpn}: {f["printed"]} is not on p. 1 or 2')
    v,P,C,notes,doubts,why = r['nom'],{},{},[],[],dict(f.get('why',{}))
    loc = f"p. {r['page']} electrical characteristics"
    def put(key,cond,**k):
        P[key] = dict(**{a:sig(b,6) for a,b in k.items()},cond=cond,src='ds',loc=loc)
    put('vz_V',f"{r['izt']:g} mA, junction in thermal equilibrium" if f['maker']=='onsemi' else f"{r['izt']:g} mA",min=r['min'],typ=v,max=r['max'])
    put('vz_at_mA','test current of vz_V and zz_ohm',typ=r['izt'])
    put('zz_ohm',f"{r['izt']:g} mA"+(', 1 kHz' if f['maker']=='onsemi' else ''),max=r['zzt'])
    izk = r.get('izk',f.get('izk'))
    put('zzk_ohm',f'{izk:g} mA'+(', 1 kHz' if f['maker']=='onsemi' else ''),max=r['zzk'])
    put('zzk_at_mA','test current of zzk_ohm',typ=izk)
    put('ir_uA',f"VR {r['vr']:g} V, 25 C",max=r['ir'])
    put('ir_at_V','test voltage of ir_uA',typ=r['vr'])
    P.update(declared(pdf,f['rows']))
    if 'theta_K_W' in P:
        P['theta_jl_K_W'] = P.pop('theta_K_W')
    if 'tc0' in r:
        put('tempco_mV_K','at the test current',min=r['tc0'],max=r['tc1'])
    figures_over_voltage(cache,file,f,r,P,C,notes,doubts,loc)
    if 'drawn' in f:
        got = f['drawn'](cache,file,r)
        P.update(got['params'])
        C.update(got['curves'])
        why.update(got['why'])
    if mpn=='MMSZ5232B-7-F':
        low,high = C['vz_vs_iz']['points'][0],next(q for q in C['vz_vs_iz']['points'] if q[0]>=r['izt'])
        doubts.append(dict(kind='figure',keys=['zz_1mA_ohm','vz_vs_iz'],says=f"p. 3 Figure 5 gives {P['zz_1mA_ohm']['typ']:g} ohm at 1 mA for 5.6 V, but the breakdown curve of Figure 2 rises by {high[1]-low[1]:.2g} V from {low[0]:g} to {high[0]:g} mA, which needs about ten times that impedance.",
            used='both, as drawn; zener.py takes the impedance from the breakdown curve.'))
    P = {k:P[k] for k in sorted(P,key=lambda k:partlib.REQUIRED['zener'].index(k) if k in partlib.REQUIRED['zener'] else 99)}
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'zener'},status='research record',
        summary=f"{mpn}: {v:g} V {(r['max']-r['min'])/2/v*100:.0f} % {f['what']}, {f['package']['name'].split(' (')[0]}, at most {r['zzt']:g} ohm at {r['izt']:g} mA.",
        family=f"{'MMSZ52xx' if 'MMSZ' in mpn else 'MM3Z'} series of {f['maker']}",variants=[dict(mpn=mpn,note='this record; the series is one record per voltage')],
        sources=[dict(id='ds',kind='datasheet',url=pdf.with_suffix('.url').read_text().strip(),revision=f['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
            sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),note=f"copy of the maker's sheet kept by LCSC under {file}")],
        params=P,curves=C,notes=notes,ambiguities=doubts,package=dict(f['package'],src='ds',loc=f['land']))
    rec = json.loads(json.dumps({k:x for k,x in rec.items() if x}))
    rec['gaps'] = [dict(key=k,reason=why[k]) for k in partlib.missing(rec)]+[dict(key='spice_model',reason="the maker's model library returns no file under this part's name" if f['maker']=='onsemi' else DIODES_MODEL),STOCK]
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_args(argv)
    every = [m for k in F for m in rows(k,a.cache)]+list(table_rows(a.cache))
    if a.mpn==['new']:
        a.mpn = list(table_rows(a.cache))
    folder = partlib.ROOT/'zener'
    folder.mkdir(exist_ok=True)
    for mpn in every if a.mpn==['all'] else a.mpn:
        partlib.write(folder/partlib.filename(mpn),junction.absolute(record(mpn,a.cache)))
    if DEVIATION:
        far = max(DEVIATION)
        print(f'{len(DEVIATION)} voltage curves read; largest deviation from the nominal voltage at the test current {far[0]:.1%}: {far[1]:.4g} V for {far[2]:g} V in {far[3]}')
    if LIMITS:
        out = [q for q in LIMITS if q[0]>0]
        print(f'{len(LIMITS)} points of computed curves compared with the limits at other currents, {len(out)} outside: '+'; '.join(f'{m} {i:g} mA {g:.3g} V ({lo:g} to {hi:g})' for _,m,i,g,lo,hi in sorted(out,reverse=True)))


if __name__=='__main__':
    sys.exit(main())
