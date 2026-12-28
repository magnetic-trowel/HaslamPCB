# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for onsemi, Vishay and other makers' diodes from the data sheet and onsemi's SPICE models.

    python partgen_onsemi_diode.py CACHE_DIR PART [PART ...] | all [--out records/diode]

CACHE_DIR/onsemi holds `<file>.pdf` and `<model>.lib`, CACHE_DIR/vishay the sheets with maker='Vishay',
CACHE_DIR/lcsc copies of other makers' sheets under their LCSC part code, each with its address in `<code>.url`.
An entry with `folder` names the folder itself; the address is then in `<file>.pdf.url` (partgen_diode_series.py). Nothing is downloaded and nothing from the cache is
committed.

Table rows are declared per sheet (partgen_fet.declared: every number must be printed on its page), with
the parts of one sheet as columns. The curves come from the vector figures (figvec.py); a figure whose
labels sit off its grid has its axis ends declared here, which figvec checks against labels and grid.
Curves are told apart by their order at a common current or voltage. Models are evaluated with PSpice's
diode equations (spicediode.py). Curve against table and model against curve are written into the record.
"""
import argparse
import contextlib
import datetime
import functools
import hashlib
import io
import itertools
import json
import math
import multiprocessing
import re
import sys
from pathlib import Path

import numpy as np

import diode_tables
import figauto
import curvecheck
import figcurves
import junction
import figvec
import modelcheck
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import spicediode
from partgen_fet import declared
from diode_order import VOLTS,misplaced,parted
from partgen_vishay_diode import TAG,sig

lin,log,powers = (lambda a,b:('linear',a,b)),(lambda a,b:('log',a,b)),(lambda a,b:('log!',a,b))       # powers: labels printed as 10 and a raised digit
KA = {'1':'K (cathode band)','2':'A (anode)'}
TWO = lambda pitch,w,h:[[1,-pitch/2,0,w,h],[2,pitch/2,0,w,h]]
AXIAL = 'Axial leads: no land pattern is given; the hole spacing is the designer\'s choice. Lead diameter {}. body_mm is length x diameter x diameter, maxima.'
DO41 = dict(name='DO-41 axial (onsemi CASE 59-10)',body_mm=[5.2,2.7,2.7],pins=KA,loc='case outline 59-10',note=AXIAL.format('0.71-0.86 mm'))
DO201 = dict(name='DO-201AD axial (onsemi CASE 267-05)',body_mm=[9.5,5.3,5.3],pins=KA,loc='case outline 267-05',note=AXIAL.format('1.20-1.30 mm'))
DO35 = dict(name='DO-35 axial (onsemi CASE 017AG)',body_mm=[4.56,1.91,1.91],pins=KA,loc='case outline 017AG',note=AXIAL.format('0.460-0.533 mm'))
S498 = dict(name='SOD-123FL (onsemi CASE 498)',body_mm=[2.9,1.8,.98],pins=KA,lands_mm=TWO(2.95,1.25,1.22),
    loc='case outline 498 "Recommended mounting footprint": pads 1.25 x 1.22 mm, 4.20 mm over both; body maxima')
S425 = dict(name='SOD-123 (onsemi CASE 425)',body_mm=[2.84,1.8,1.35],pins=KA,lands_mm=TWO(3.27,.91,1.22),
    loc='case outline 425 "Recommended mounting footprint": pads 0.91 x 1.22 mm, centres 3.27 mm apart; body maxima')
SMA = dict(name='SMA (onsemi CASE 403D)',body_mm=[4.57,2.92,2.2],pins=KA,lands_mm=TWO(4.,2.,2.),
    loc='case outline 403D "Recommended mounting footprint": pads 2.00 x 2.00 mm, centres 4.00 mm apart; body maxima')
SMA_AE = dict(name='SMA (onsemi CASE 403AE)',body_mm=[4.75,2.95,2.5],pins=KA,lands_mm=TWO(4.3,2.65,1.75),
    loc='case outline 403AE "Land pattern recommendation": pads 2.65 x 1.75 mm, centres 4.30 mm apart; body maxima')
SMB = dict(name='SMB (onsemi CASE 403A-03)',body_mm=[4.6,3.95,2.47],pins=KA,lands_mm=TWO(4.42,2.159,2.743),
    loc='case outline 403A-03 "Soldering footprint": pads 2.159 x 2.743 mm, gap 2.261 mm; body maxima')
S477 = dict(name='SOD-323 (onsemi CASE 477)',body_mm=[1.8,1.35,1.0],pins=KA,lands_mm=TWO(2.23,.63,.83),
    loc='case outline 477 "Recommended mounting footprint": pads 0.630 x 0.830 mm, centres 2.230 mm apart; body maxima')
S477AB = dict(name='SOD-323FL (onsemi CASE 477AB)',body_mm=[1.8,1.35,.9],pins=KA,lands_mm=TWO(2.25,.65,.5),
    loc='case outline 477AB "Recommended mounting footprint": pads 0.65 x 0.50 mm, 2.90 mm over both; body maxima')
S502 = dict(name='SOD-523 (onsemi CASE 502)',body_mm=[1.3,.9,.7],pins=KA,lands_mm=TWO(1.32,.48,.4),
    loc='case outline 502 "Recommended mounting footprint": pads 0.48 x 0.40 mm, 1.80 mm over both; body maxima')
SOD80 = dict(name='MiniMELF (SOD-80), Vishay outline',body_mm=[3.7,1.6,1.6],pins=KA,lands_mm=TWO(3.75,1.25,2.),
    loc='p. 3 "Foot print recommendation": pads at least 1.25 x 2.00 mm, gap at most 2.5 mm, 5.0 mm over both; body maxima',note='Pin numbers assigned here (cathode = 1).')
DO35_VISHAY = dict(name='DO-35 (DO-204AH) axial, Vishay outline',body_mm=[3.9,1.7,1.7],pins=KA,loc='p. 3 package dimensions',note=AXIAL.format('0.4-0.6 mm')+' Pin numbers assigned here (cathode = 1).')
def two(name,body,pitch,w,h,loc,pins=KA,note=None):
    return dict(name=name,body_mm=body,pins=pins,lands_mm=TWO(pitch,w,h),loc=loc,note=note)
CATHODE1 = 'Pin numbers assigned here (cathode = 1); the sheet marks the cathode by a band only.'
def sot23(*pins):
    return dict(name='SOT-23-3 (TO-236-3, onsemi CASE 318)',body_mm=[2.9,1.3,1.11],pins=dict(zip('123',pins)),
        lands_mm=[[1,-.95,.975,.56,.95],[2,.95,.975,.56,.95],[3,0,-.975,.56,.95]],
        loc='case outline 318 "Recommended mounting footprint": pads 0.56 x 0.95 mm, pitch 0.95, 2.90 mm over the pad rows. Body D x E nominal, height the maximum (nominal 1.00)',
        note='Top view, y down, origin at the pattern centre.'+(' Two diodes: every rating and curve in this record is for one of them.' if None not in pins else ''))
PULSE = ', pulse 300 us, 2 % duty'

# rows: key | page | min/typ/max | factor | condition; {name} takes the part's own entry in `parts`.
# vf, ir: page, caption, temperatures (forward: hottest first; reverse: coldest first), factor to A or uA,
# axis ends or None. cj: page, caption, axis ends.
AXIAL_ROWS = '''vrrm_V|2|//{vr}|1|repetitive and working peak, DC blocking
vrsm_V|2|//{vrsm}|1|non-repetitive peak
'''
BAT_ROWS = '''vrrm_V|1|//30|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//200|0.001|DC forward current; no half-wave average rating is given
ifrm_A|1|//300|0.001|1 s pulses, 66 % duty
ifsm_A|1|//600|0.001|tp below 10 ms
tj_max_C|1|-55//150|1|junction temperature
v_br_V|2|30//|1|IR 10 uA
cj_pF|2|/7.6/10|1|total capacitance, VR 1 V, 1 MHz
ir_uA|2|/{ir}/2.0|1|VR 25 V, 25 C
vf_V|2|/0.52/0.80|1|IF 100 mA, 25 C
vf_30mA_V|2|/0.41/0.50|1|IF 30 mA, 25 C
vf_10mA_V|2|/0.35/0.40|1|IF 10 mA, 25 C
vf_1mA_V|2|/0.29/0.32|1|IF 1 mA, 25 C
vf_0A1m_V|2|/0.22/0.24|1|IF 0.1 mA, 25 C
trr_ns|2|//5.0|1|IF = IR = 10 mA, to 1 mA
'''
def bat(file,rev,what,package,ir,theta,temps,**k):
    return dict(file=file,revision=rev,package=package,rows=BAT_ROWS+theta,columns=dict(ir=ir),what=what,fit=(.01,.1),
        vf=(3,'Figure 2.',[150,125,85,25,-40,-55],1e-3,None),ir=(3,'Figure 3.',temps,1,None),cj=(3,'Figure 4.',None),ambient='TA',**k)

SHEETS = {
'1N5817':dict(file='1n5817',revision='1N5817/D, August 2021, Rev. 11',package=DO41,
  rows=AXIAL_ROWS+'''if_avg_A|2|//1.0|1|average rectified, VR(equiv) at most 0.2 VR, lead 90 C, 80 C/W on a board
ifsm_A|2|//25|1|one 60 Hz half cycle at rated load, lead 70 C
tj_max_C|2|-65//125|1|with reverse voltage applied
tj_peak_forward_C|2|//150|1|peak, forward current applied
theta_K_W|5|/36/46|1|junction to case RthJ (p. 5); the leads add 100 C/W per inch typical, 120 maximum
theta_ja_K_W|2|//80|1|junction to ambient, on a board
vf_V|2|//{vf}|1|IF 1.0 A, lead 25 C'''+PULSE+'''
vf_0A1_V|2|//{vf01}|1|IF 0.1 A, lead 25 C'''+PULSE+'''
vf_3A_V|2|//{vf3}|1|IF 3.0 A, lead 25 C'''+PULSE+'''
ir_uA|2|//1.0|1000|rated VR, lead 25 C (printed in mA)
ir_100C_uA|2|//10|1000|rated VR, lead 100 C (printed in mA)''',
  vf=(5,'Figure 7.',[100,25],1,(lin(.1,1.1),log(.02,20))),ir=(5,'Figure 9.',[25,75,100,125],1e3,(lin(0,40),log(.03,30))),cj=(6,'Figure 10.',(log(.4,40),log(10,200))),
  strokes=1.2,cut=5,fit=(.1,1),shared='the three parts share one forward figure',
  parts={'1N5817G':dict(vr='20',vrsm='24',vf='0.45',vf01='0.32',vf3='0.75',model='1n5817'),'1N5818G':dict(vr='30',vrsm='36',vf='0.55',vf01='0.33',vf3='0.875',model='1n5818'),
    '1N5819G':dict(vr='40',vrsm='48',vf='0.6',vf01='0.34',vf3='0.9',model='1n5819')},
  what='{vr} V 1 A Schottky rectifier, axial DO-41',notes=['The forward figure draws the 25 C and 100 C curves on top of each other between about 1.5 and 5 A; both are recorded to 5 A.']),
'1N5820':dict(file='1n5820',revision='1N5820/D, November 2023, Rev. 11',package=DO201,
  rows=AXIAL_ROWS+'''if_avg_A|2|//3.0|1|average rectified, VR(equiv) at most 0.2 VR, lead 95 C, 28 C/W on a board
ifsm_A|2|//80|1|one 60 Hz half cycle at rated load, lead 75 C
tj_max_C|2|-65//125|1|with reverse voltage applied
theta_K_W|5|/10/16|1|junction to case RthJ (p. 5, note 4); the leads add 42 C/W per inch typical, 48 maximum
theta_ja_K_W|2|//28|1|junction to ambient, 2.5 x 2.5 inch copper (note 5, method 3)
vf_V|2|//{vf}|1|IF 3.0 A, lead 25 C'''+PULSE+'''
vf_1A_V|2|//{vf1}|1|IF 1.0 A, lead 25 C'''+PULSE+'''
vf_9A4_V|2|//{vf9}|1|IF 9.4 A, lead 25 C'''+PULSE+'''
ir_uA|2|//2.0|1000|rated VR, lead 25 C (printed in mA)
ir_100C_uA|2|//20|1000|rated VR, lead 100 C (printed in mA)''',
  vf=(6,'Figure 7.',[100,25],1,(lin(0,1.4),log(.05,50))),ir=(6,'Figure 9.',[25,75,100,125],1e3,(lin(0,40),log(.01,100))),cj=(6,'Figure 10.',(log(.4,40),log(60,600))),
  fit=(.3,3),shared='the three parts share one forward figure',
  parts={'1N5820G':dict(vr='20',vrsm='24',vf='0.475',vf1='0.370',vf9='0.850'),'1N5821G':dict(vr='30',vrsm='36',vf='0.500',vf1='0.380',vf9='0.900'),
    '1N5822G':dict(vr='40',vrsm='48',vf='0.525',vf1='0.390',vf9='0.950')},what='{vr} V 3 A Schottky rectifier, axial DO-201AD'),
'1N4001':dict(file='1n4001',revision='1N4001/D, June 2024, Rev. 18',package=DO41,
  rows=AXIAL_ROWS+'''if_avg_A|2|//1.0|1|average rectified, 60 Hz resistive load, TA 75 C
ifsm_A|2|//30|1|one cycle at rated load
tj_max_C|2|-65//150|1|operating and storage
theta_K_W|4|/50/|1|junction to ambient, 1.5 x 1.5 inch copper, 3/8 inch leads (note 1, method 3); no junction-to-lead value is given
theta_ja_K_W|4|/65/|1|junction to ambient, method 1, 1/4 inch leads (52 at 1/8 inch, 72 at 1/2 inch)
vf_V|2|/0.93/1.1|1|IF 1.0 A, 25 C
ir_uA|2|/0.05/10|1|rated VR, 25 C
ir_100C_uA|2|/1.0/50|1|rated VR, 100 C''',
  vf=(3,'Figure 1.',[150,100,25],1,(lin(.5,1.2),log(.1,10))),ir=(3,'Figure 2.',[25,100,150],1e6,None),cj=(3,'Figure 3.',(lin(0,200),log(1,100))),ambient=dict(vf='TC',ir='TC',cj='TJ'),fit=(.2,2),
  parts={'1N4001G':dict(vr='50',vrsm='60'),'1N4002G':dict(vr='100',vrsm='120'),'1N4003G':dict(vr='200',vrsm='240'),'1N4004G':dict(vr='400',vrsm='480'),
    '1N4005G':dict(vr='600',vrsm='720'),'1N4006G':dict(vr='800',vrsm='1000'),'1N4007G':dict(vr='1000',vrsm='1200')},
  what='{vr} V 1 A standard-recovery rectifier, axial DO-41',notes=['Standard recovery: the sheet gives no recovery time. Not for switching nodes.','Figures 1 to 3 are drawn once for 1N4001 to 1N4007; the leakage curve is kept to this part\'s rated voltage.']),
'S1M':dict(file='s1m',revision='S1M/D, August 2021, Rev. 3',package=SMA_AE,
  rows='''vrrm_V|2|//{vr}|1|repetitive peak
if_avg_A|2|//1.0|1|average rectified, TA 100 C
ifsm_A|2|//30|1|8.3 ms half sine
tj_max_C|2|-55//150|1|operating junction
theta_K_W|2|/25/|1|junction to lead characterization (psi JL), 2.65 x 1.75 mm lands
theta_ja_K_W|2|/170/|1|2.65 x 1.75 mm lands
theta_ja_5x5_K_W|2|/85/|1|5 x 5 mm lands
vf_V|2|//1.1|1|IF 1.0 A
trr_ns|2|/1.8/|1000|IF 0.5 A, IR 1.0 A, to 0.25 A (printed in us)
ir_uA|2|//1.0|1|rated VR, TA 25 C
ir_125C_uA|2|//50|1|rated VR, TA 125 C
cj_pF|2|/6.6/|1|VR 4 V, 1 MHz''',
  vf=(3,'Figure 2.',[25],1,None),ir=(3,'Figure 4.',[25,75,125],1,None),percent=True,cj=(3,'Figure 5.',None),surge=(3,'Figure 3.',None),fit=(.1,1),
  parts={'S1G':dict(vr='400'),'S1J':dict(vr='600'),'S1M':dict(vr='1000')},what='{vr} V 1 A standard-recovery rectifier in SMA',
  notes=['M7, M4 and similar names are other makers\' marks for the same class of part; this record is onsemi\'s S1 series only.']),
'MBR120VLSFT1G':dict(file='mbr120vlsft1',revision='MBR120VLSFT1/D, June 2025, Rev. 5',package=S498,model='mbr120vlsft1',
  rows='''vrrm_V|2|//20|1|repetitive and working peak, DC blocking
if_avg_A|2|//1.0|1|average rectified at rated VR, lead 119 C
ifsm_A|2|//45|1|60 Hz half wave at rated load
tj_max_C|2|-65//125|1|operating junction
dv_dt_V_us|2|//1000|1|rated VR
theta_K_W|2|/26/|1|junction to lead, minimum pads (21 with 700 mm2 of copper)
theta_ja_K_W|2|/325/|1|minimum pads
theta_ja_700mm2_K_W|2|/82/|1|700 mm2 of copper
vf_V|2|//0.340|1|IF 1.0 A, 25 C'''+PULSE+'''
vf_0A5_V|2|//0.315|1|IF 0.5 A, 25 C'''+PULSE+'''
vf_0A1_V|2|//0.275|1|IF 0.1 A, 25 C'''+PULSE+'''
vf_85C_V|2|//0.300|1|IF 1.0 A, 85 C'''+PULSE+'''
ir_uA|2|//0.60|1000|VR 20 V, 25 C (printed in mA)
ir_85C_uA|2|//15|1000|VR 20 V, 85 C (printed in mA)''',
  vf=(3,'Figure 1.',[125,85,25,-55],1,None),ir=(3,'Figure 3.',[25,85,125],1e6,None),cj=(4,'Figure 7.',None),fit=(.1,1),
  what='20 V 1 A very-low-VF Schottky rectifier in SOD-123FL',notes=['High leakage (0.6 mA at 25 C, 15 mA at 85 C, 20 V): check thermal runaway against Figure 8 of the sheet.']),
'MBR120LSFT1G':dict(file='mbr120lsft1',revision='MBR120LSFT1/D, January 2024, Rev. 5',package=S498,model='mbr120lsft1',
  rows='''vrrm_V|2|//20|1|repetitive and working peak, DC blocking
if_avg_A|2|//1.0|1|average rectified at rated VR, lead 115 C
ifrm_A|2|//2.0|1|rated VR, 100 kHz square wave, lead 110 C
ifsm_A|2|//50|1|60 Hz half wave
tj_max_C|2|-55//125|1|operating junction
dv_dt_V_us|2|//10,000|1|rated VR, 25 C
theta_K_W|2|/26/|1|junction to lead, minimum pads (21 with 700 mm2 of copper)
theta_ja_K_W|2|/325/|1|minimum pads
theta_ja_700mm2_K_W|2|/82/|1|700 mm2 of copper
vf_V|2|//0.45|1|IF 1.0 A, 25 C, pulse 250 us, 2 % duty
vf_0A1_V|2|//0.34|1|IF 0.1 A, 25 C
vf_3A_V|2|//0.65|1|IF 3.0 A, 25 C
vf_85C_V|2|//0.415|1|IF 1.0 A, 85 C
ir_uA|2|//0.40|1000|VR 20 V, 25 C (printed in mA)
ir_10V_uA|2|//0.10|1000|VR 10 V, 25 C (printed in mA)
ir_85C_uA|2|//25|1000|VR 20 V, 85 C (printed in mA)''',
  vf=(3,'Figure 1.',[125,85,25,-40],1,(lin(.1,.9),log(.1,10))),ir=(3,'Figure 3.',[25,85,125],1e6,(lin(0,20),log(1e-6,.1))),cj=(4,'Figure 7.',(lin(0,20),log(10,1000))),fit=(.1,1),
  what='20 V 1 A low-VF Schottky rectifier in SOD-123FL'),
'MBR120ESFT1G':dict(file='mbr120esft1',revision='MBR120ESFT1/D, January 2024, Rev. 5',package=S498,model='mbr120esft1',
  rows='''vrrm_V|2|//20|1|repetitive and working peak, DC blocking
if_avg_A|2|//1.0|1|average rectified at rated VR, lead 140 C
ifrm_A|2|//2.0|1|rated VR, 20 kHz square wave, lead 125 C
ifsm_A|2|//40|1|60 Hz half wave
tj_max_C|2|-65//150|1|operating junction
dv_dt_V_us|2|//10,000|1|rated VR, 25 C
theta_K_W|2|/26/|1|junction to lead, minimum pads (21 with 700 mm2 of copper)
theta_ja_K_W|2|/325/|1|minimum pads
theta_ja_700mm2_K_W|2|/82/|1|700 mm2 of copper
vf_V|2|//0.530|1|IF 1.0 A, 25 C, pulse 250 us, 2 % duty
vf_0A1_V|2|//0.455|1|IF 0.1 A, 25 C
vf_2A_V|2|//0.595|1|IF 2.0 A, 25 C
vf_100C_V|2|//0.455|1|IF 1.0 A, 100 C
ir_uA|2|//10|1|VR 20 V, 25 C
ir_10V_uA|2|//1.0|1|VR 10 V, 25 C
ir_100C_uA|2|//1600|1|VR 20 V, 100 C''',
  vf=(3,'Figure 1.',[150,100,25,-40],1,(lin(.2,.8),log(.1,10))),ir=(3,'Figure 3.',[25,100,150],1e6,(lin(0,20),log(1e-8,.1))),cj=(4,'Figure 7.',(lin(0,20),log(10,1000))),fit=(.1,1),
  what='20 V 1 A low-leakage Schottky rectifier in SOD-123FL'),
'MBRA140T3G':dict(file='mbra140t3',revision='MBRA140T3/D, February 2020, Rev. 12',package=SMA,model='mbra140t3',
  rows='''vrrm_V|2|//40|1|repetitive and working peak, DC blocking
if_avg_A|2|//1.0|1|average rectified at rated VR, case 95 C
ifrm_A|2|//2.0|1|rated VR, 20 kHz square wave, case 100 C
ifsm_A|2|//30|1|60 Hz half wave at rated load
tj_max_C|2|-55//125|1|operating junction
dv_dt_V_us|2|//10,000|1|rated VR, 25 C
theta_K_W|2|/35/|1|junction to lead, 2 inch board with 1 inch square of pad
theta_ja_K_W|2|/86/|1|2 inch board with 1 inch square of pad
vf_V|2|//0.55|1|IF 1.0 A, 25 C, pulse 250 us, 2 % duty
vf_2A_V|2|//0.71|1|IF 2.0 A, 25 C
vf_100C_V|2|//0.505|1|IF 1.0 A, 100 C
ir_uA|2|//0.5|1000|VR 40 V, 25 C (printed in mA)
ir_20V_uA|2|//0.1|1000|VR 20 V, 25 C (printed in mA)
ir_100C_uA|2|//10|1000|VR 40 V, 100 C (printed in mA)''',
  vf=(3,'Figure 1.',[125,85,25,-40],1,(lin(0,1.2),log(.1,10))),ir=(3,'Figure 3.',[25,85,125],1e6,(lin(0,40),log(1e-6,.1))),cj=(4,'Figure 8.',None),fit=(.1,1),
  what='40 V 1 A Schottky rectifier in SMA'),
'SS16T3G':dict(file='ss16',revision='SS16/D, August 2023, Rev. 10',package=SMA,model='ss16',
  rows='''vrrm_V|2|//60|1|repetitive and working peak, DC blocking
if_avg_A|2|//1.0|1|average rectified at rated VR, case 105 C
ifsm_A|2|//40|1|60 Hz half wave at rated load
tj_max_C|2|-55//150|1|operating junction
dv_dt_V_us|2|//10,000|1|rated VR, 25 C
theta_K_W|2|/35/|1|junction to lead, 2 inch board with 1 inch square of pad
theta_ja_K_W|2|/86/|1|2 inch board with 1 inch square of pad
vf_V|2|//0.72|1|IF 1.0 A, 25 C, pulse 250 us, 2 % duty
vf_0A1_V|2|//0.51|1|IF 0.1 A, 25 C
ir_uA|2|//0.2|1000|VR 60 V, 25 C (printed in mA)
ir_100C_uA|2|//5.0|1000|VR 60 V, 100 C (printed in mA)''',
  vf=(3,'Figure 1.',[150,100,25],1,(lin(.2,1.6),log(.01,10))),ir=(3,'Figure 2.',[25,75,100,125,150],1e3,(lin(0,70),log(.001,10))),cj=(3,'Figure 4.',(lin(0,100),log(20,200))),fit=(.1,1),
  what='60 V 1 A Schottky rectifier in SMA',notes=['The figure marks the bottom of the forward-current axis "0"; its grid puts it at 0.01 A, which is what the curves use.']),
'SS24T3G':dict(file='ss24',revision='SS24T3/D, October 2025, Rev. 11 (SS22, SS24)',package=SMB,
  rows='''vrrm_V|2|//40|1|repetitive and working peak, DC blocking
if_avg_A|2|//2.0|1|average rectified at rated VR, lead 132 C
ifrm_A|2|//3.0|1|rated VR, 100 kHz square wave, case 127 C
ifsm_A|2|//75|1|60 Hz half wave at rated load
tj_max_C|2|-55//150|1|operating junction
dv_dt_V_us|2|//10,000|1|rated VR, 25 C
theta_K_W|2|/24/|1|junction to lead, minimum pads
theta_ja_K_W|2|/80/|1|1 x 0.5 inch of pad on each lead
vf_V|2|//0.50|1|IF 2.0 A, 25 C, pulse 250 us, 2 % duty
vf_125C_V|2|//0.46|1|IF 2.0 A, 125 C
ir_uA|2|//0.4|1000|VR 40 V, 25 C (printed in mA)
ir_100C_uA|2|//5.7|1000|VR 40 V, 100 C (printed in mA)''',
  vf=(3,'Figure 1.',[125,100,25,-40],1,None),ir=(3,'Figure 3.',[25,100,125],1e6,(lin(0,40),log(1e-6,.1))),cj=(4,'Figure 7.',(lin(0,40),log(10,1000))),fit=(.2,2),
  what='40 V 2 A Schottky rectifier in SMB'),
'MBR0520LT1G':dict(file='mbr0520lt1',revision='MBR0520LT1/D, October 2024, Rev. 7',package=S425,model='mbr0520lt1',
  rows='''vrrm_V|2|//20|1|repetitive and working peak, DC blocking
if_avg_A|2|//0.5|1|average rectified at rated VR, lead 90 C
ifsm_A|2|//5.5|1|60 Hz half wave at rated load
tj_max_C|2|-65//125|1|operating junction
dv_dt_V_us|2|//1000|1|rated VR
theta_K_W|2|/150/|1|junction to lead
theta_ja_K_W|2|/206/|1|1 x 0.5 inch of pad on each lead
vf_V|2|//0.385|1|IF 0.5 A, 25 C'''+PULSE+'''
vf_0A1_V|2|//0.300|1|IF 0.1 A, 25 C'''+PULSE+'''
vf_100C_V|2|//0.330|1|IF 0.5 A, 100 C'''+PULSE+'''
ir_uA|2|//250|1|VR 20 V, 25 C
ir_10V_uA|2|//75|1|VR 10 V, 25 C
ir_100C_uA|2|//8|1000|VR 20 V, 100 C (printed in mA)''',
  vf=(3,'Figure 1.',[100,75,25,-25],1,(lin(.05,.5),log(.01,2.11))),ir=(3,'Figure 4.',[-25,25],1,(lin(0,25),log(.01,100))),ir2=(3,'Figure 2.',[75,100],1,(lin(0,25),log(100,1e4))),cj=(3,'Figure 3.',None),fit=(.05,.5),
  what='20 V 0.5 A low-VF Schottky rectifier in SOD-123'),
'MBR0530T1G':dict(file='mbr0530t1',revision='MBR0530T1/D, October 2024, Rev. 9',package=S425,
  rows='''vrrm_V|2|//30|1|repetitive and working peak, DC blocking
if_avg_A|2|//0.5|1|average rectified at rated VR, lead 100 C
ifsm_A|2|//5.5|1|60 Hz half wave at rated load
tj_max_C|2|-65//125|1|operating junction
dv_dt_V_us|2|//1000|1|rated VR
theta_K_W|2|/150/|1|junction to lead
theta_ja_K_W|2|/206/|1|1 x 0.5 inch of pad on each lead
vf_V|2|//0.43|1|IF 0.5 A, 25 C'''+PULSE+'''
vf_0A1_V|2|//0.375|1|IF 0.1 A, 25 C'''+PULSE+'''
ir_uA|2|//130|1|VR 30 V, 25 C
ir_15V_uA|2|//20|1|VR 15 V, 25 C''',
  vf=(2,'Figure 1.',[125,75,25,-40],1,(lin(.15,.55),log(.01,3))),ir=(2,'Figure 2.',[25,75,125],1,(lin(0,40),('log!',.433,1e4))),cj=(3,'Figure 3.',None),fit=(.05,.5),
  what='30 V 0.5 A Schottky rectifier in SOD-123'),
'NSR0320MW2T1G':dict(file='nsr0320mw2t1',revision='NSR0320MW2T1/D, April 2022, Rev. 8',package=S477,model='nsr0320mw2t1',
  rows='''vrrm_V|1|//23|1|peak reverse voltage
vr_dc_V|1|//20|1|reverse voltage
if_avg_A|1|//1|1|DC forward current; no average rating is given
ifsm_A|1|//5|1|8.3 ms half sine
tj_max_C|1|-55//125|1|junction
theta_K_W|1|/322/|1|junction to lead, 175 mm2 of 1 oz copper
theta_ja_K_W|1|/500/|1|175 mm2 of 1 oz copper
cj_pF|2|/25/29|1|total capacitance, VR 5 V, 1 MHz
ir_uA|2|/10/50|1|VR 15 V, 25 C
ir_85C_uA|2|/450/|1|VR 15 V, 85 C
vf_V|2|/0.45/0.50|1|IF 900 mA, 25 C
vf_100mA_V|2|/0.30/0.35|1|IF 100 mA, 25 C
vf_10mA_V|2|/0.24/0.27|1|IF 10 mA, 25 C''',
  vf=(2,'Figure 1.',[150,85,25,-45,-55],1e-3,(lin(0,.6),log(1,1000))),ir=(2,'Figure 2.',[25,85,125],1,None),cj=(2,'Figure 3.',None),fit=(.1,.9),ambient='TA',
  what='20 V 1 A low-VF Schottky diode in SOD-323',notes=['Figure 2 also draws 150 C, but it leaves the figure at 4 V and is not recorded.']),
'BAT54LT1G':bat('bat54lt1','BAT54LT1/D, November 2024, Rev. 18','30 V 200 mA Schottky diode in SOT-23',sot23('A (anode)','not connected','K (cathode)'),'0.2','',[25,85,125,150]),
'BAT54SLT1G':bat('bat54slt1','BAT54SLT1/D, May 2021, Rev. 18','30 V 200 mA dual series Schottky diode in SOT-23',sot23('A1 (anode of diode 1)','K2 (cathode of diode 2)','K1 A2 (cathode of diode 1, anode of diode 2)'),'0.15','',[25,55,85,125,150]),
'BAT54CLT1G':bat('bat54clt1','BAT54CLT1/D, October 2024, Rev. 13','30 V 200 mA dual common-cathode Schottky diode in SOT-23',sot23('A1 (anode 1)','A2 (anode 2)','K (common cathode)'),'0.5',
  'theta_K_W|1|/508/|1|junction to ambient, note 1 (minimum pad); no junction-to-lead value\ntheta_ja_K_W|1|/311/|1|junction to ambient, FR-4 with a 1 x 1 inch pad',[25,85,125,150]),
'BAT54ALT1G':bat('bat54alt1','BAT54ALT1/D, November 2024, Rev. 16','30 V 200 mA dual common-anode Schottky diode in SOT-23',sot23('K1 (cathode 1)','K2 (cathode 2)','A (common anode)'),'0.2','',[25,85,125,150]),
'BAV99LT1G':dict(file='bav99lt1',revision='BAV99LT1/D, September 2026, Rev. 14',model='bav99lt1',package=sot23('A1 (anode of diode 1)','K2 (cathode of diode 2)','K1 A2 (cathode of diode 1, anode of diode 2)'),
  rows='''vrrm_V|1|//100|1|repetitive peak
if_avg_A|1|//215|0.001|DC forward current; used here because the sheet's average rating is higher than it
if_avg_20ms_A|1|//715|0.001|average rectified over any 20 ms, FR-5 board, as printed
ifrm_A|1|//450|0.001|repetitive peak
ifsm_A|1|//0.5|1|1 s
ifsm_1ms_A|1|//1.0|1|1 ms
ifsm_1us_A|1|//2.0|1|1 us
pd_W|1|//225|0.001|FR-5 board, TA 25 C; derate 1.8 mW/C
tj_max_C|1|-65//150|1|junction and storage
theta_K_W|1|//556|1|junction to ambient, FR-5 board; no junction-to-lead value
theta_ja_K_W|1|//417|1|junction to ambient, alumina
v_br_V|2|100//|1|I 100 uA
ir_uA|2|//1.0|1|VR 100 V, 25 C
ir_70V_150C_uA|2|//50|1|VR 70 V, 150 C
ir_25V_150C_uA|2|//30|1|VR 25 V, 150 C
cj_pF|2|//1.5|1|VR 0 V, 1 MHz
vf_V|2|//1250|0.001|IF 150 mA, 25 C
vf_50mA_V|2|//1000|0.001|IF 50 mA, 25 C
vf_10mA_V|2|//855|0.001|IF 10 mA, 25 C
vf_1mA_V|2|//715|0.001|IF 1 mA, 25 C
trr_ns|2|//6.0|1|IF = IR = 10 mA, to 1 mA, 100 ohm
vfr_V|2|//1.75|1|forward recovery, IF 10 mA, tr 20 ns''',
  vf=(2,'Figure 1.',[150,125,85,55,25,-40,-55],1e-3,None),ir=(2,'Figure 2.',[25,55,85,125,150],1,None),cj=(2,'Figure 3.',None),fit=(.01,.1),ambient='TA',what='100 V 215 mA dual series switching diode in SOT-23'),
'BAS16LT1G':dict(file='bas16lt1',revision='BAS16LT1/D, September 2026, Rev. 16',model='bas16',package=sot23('A (anode)','not connected','K (cathode)'),
  rows='''vrrm_V|1|//100|1|continuous reverse voltage; no separate repetitive rating
if_avg_A|1|//200|0.001|peak forward current as rated; no average rating is given
ifrm_A|1|//1.0|1|200 ns pulses at 40 kHz
ifsm_A|1|//1.8|1|10 ms square wave
ifsm_1ms_A|1|//3.0|1|1 ms square wave
pd_W|1|//225|0.001|FR-5 board, TA 25 C; derate 1.8 mW/C
tj_max_C|1|-55//150|1|junction and storage
theta_K_W|1|//556|1|junction to ambient, FR-5 board; no junction-to-lead value
theta_ja_K_W|1|//417|1|junction to ambient, alumina
v_br_V|2|100//|1|I 100 uA
ir_uA|2|//1.0|1|VR 100 V, 25 C
ir_75V_150C_uA|2|//50|1|VR 75 V, 150 C
cj_pF|2|//2.0|1|VR 0 V, 1 MHz
vf_V|2|//1250|0.001|IF 150 mA, 25 C
vf_50mA_V|2|//1000|0.001|IF 50 mA, 25 C
vf_10mA_V|2|//855|0.001|IF 10 mA, 25 C
vf_1mA_V|2|//715|0.001|IF 1 mA, 25 C
trr_ns|2|//6.0|1|IF = IR = 10 mA, 50 ohm
qrr_nC|2|//45|0.001|stored charge, IF 10 mA to VR 5 V, 500 ohm (printed in pC)
vfr_V|2|//1.75|1|forward recovery, IF 10 mA, tr 20 ns''',
  vf=(3,'Figure 2.',[150,125,85,55,25,-40,-55],1e-3,None),ir=(3,'Figure 3.',[25,55,85,125,150],1,(lin(0,70),log(.001,10))),cj=(3,'Figure 4.',None),fit=(.01,.1),ambient='TA',what='100 V 200 mA switching diode in SOT-23'),
'1N4148WS':dict(file='1n4148ws',revision='1N4148WS/D, November 2024, Rev. 4',package=S477AB,
  rows='''vrrm_V|1|//75|1|repetitive peak
vrsm_V|1|//100|1|non-repetitive peak
if_avg_A|1|//150|0.001|continuous forward current IO
ifrm_A|1|//300|0.001|repetitive peak
ifsm_A|1|//1.0|1|1 s
ifsm_1us_A|1|//4.0|1|1 us
pd_W|1|//200|0.001|TC 25 C
tj_max_C|1|//150|1|operating junction
theta_K_W|1|//500|1|junction to ambient, minimum land pad; no junction-to-lead value
theta_ja_K_W|1|//500|1|junction to ambient, minimum land pad
v_br_V|1|100//|1|IR 100 uA
ir_uA|1|//5|1|VR 75 V, 25 C
ir_20V_uA|1|//25|0.001|VR 20 V, 25 C (printed in nA)
vf_V|1|//1|1|IF 10 mA, 25 C
cj_pF|1|//4|1|VR 0 V, 1 MHz
trr_ns|1|//4|1|IF 10 mA, IR 60 mA, to 1 mA, 100 ohm''',
  vf=(2,'Figure 2.',[150,85,25,-40],1e-3,None),swapped=True,ir=(2,'Figure 4.',[-40,25,150],1e-3,(lin(10,100),('log!',.1,1e5))),cj=(2,'Figure 1.',None),fit=(.01,.1),ambient='TA',what='75 V 150 mA switching diode in SOD-323FL'),
'1N914':dict(file='1n914',revision='1N914/D, September 2024, Rev. 6 (1N91x, 1N4x48, FDLL914, FDLL4x48)',package=DO35,model='1n914',
  rows='''vrrm_V|2|//100|1|repetitive
if_avg_A|2|//200|0.001|average rectified; falls from 25 C to about 33 mA at 150 C ambient (Figure 9)
if_dc_A|2|//300|0.001|DC forward current
ifrm_A|2|//400|0.001|recurrent peak
ifsm_A|2|//1.0|1|1 s
ifsm_1us_A|2|//4.0|1|1 us
pd_W|2|//500|0.001|TA 25 C
tj_max_C|2|-55//175|1|operating junction
theta_K_W|2|//300|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|2|//300|1|junction to ambient
v_br_V|2|100//|1|IR 100 uA
ir_uA|2|//5.0|1|VR 75 V, 25 C
ir_20V_uA|2|//0.025|1|VR 20 V, 25 C
ir_20V_150C_uA|2|//50|1|VR 20 V, 150 C
vf_V|2|//1.0|1|IF 10 mA, 25 C
cj_pF|2|//4.0|1|VR 0 V, 1 MHz
trr_ns|2|//4.0|1|IF 10 mA, VR 6 V, to 1 mA, 100 ohm''',
  vf=(3,'Figure 6.',[65,25,-40],1e-3,None),vscale=1e-3,swapped=True,vf_high=(3,'Figure 5.'),ir=(3,'Figure 2.',[25],1e-3,None),cj=(4,'Figure 7.',None),fit=(.01,.1),ambient='TA',
  parts={'1N914':{},'1N4148':{}},what='100 V 200 mA switching diode, DO-35',notes=['The sheet covers 1N914 and 1N4148 with the same limits and one set of curves; they differ in name only here.','The figures give leakage at 25 C only; the sheet\'s rule is that it doubles every 10 C.']),
'RB521S30T1G':dict(file='rb521s30t1',revision='RB521S30T1/D, October 2024, Rev. 12',package=S502,model='rb521s30t1',
  rows='''vrrm_V|1|//30|1|reverse voltage; no separate repetitive rating
if_avg_A|1|//200|0.001|DC forward current; no average rating is given
ifsm_A|1|//1.0|1|60 Hz, one cycle
pd_W|1|//200|0.001|FR-5 board, minimum pad, TA 25 C; derate 1.57 mW/C
tj_max_C|1|-55//125|1|junction and storage
theta_K_W|1|//635|1|junction to ambient, FR-5 minimum pad; no junction-to-lead value
theta_ja_K_W|1|//635|1|junction to ambient, FR-5 minimum pad
ir_uA|2|//30.0|1|VR 10 V, 25 C
vf_V|2|//0.50|1|IF 200 mA, 25 C''',
  vf=(2,'Figure 1.',[125,75,25,-25],1,(lin(0,.6),('log!',1e-6,1))),ir=(2,'Figure 2.',[-25,25,75,125],1e6,(lin(0,30),('log!',1e-9,1e-2))),cj=(2,'Figure 3.',None),fit=(.02,.2),ambient='TA',
  what='30 V 200 mA low-VF Schottky diode in SOD-523'),
'BAT54HT1G':bat('bat54ht1','BAT54HT1/D, November 2024, Rev. 9','30 V 200 mA Schottky diode in SOD-323',S477,'0.2',
  'theta_K_W|1|//635|1|junction to ambient, FR-4 minimum pad; no junction-to-lead value\ntheta_ja_K_W|1|//635|1|junction to ambient, FR-4 minimum pad',[25,85,125,150]),
'BAS40LT1G':dict(file='bas40lt1',revision='BAS40LT1/D, September 2026, Rev. 14',package=sot23('A (anode)','not connected','K (cathode)'),
  rows='''vrrm_V|1|//40|1|reverse voltage; no separate repetitive rating
if_avg_A|1|//120|0.001|continuous forward current; no average rating is given
ifsm_A|1|//600|0.001|t up to 10 ms
ifsm_1s_A|1|//200|0.001|t up to 1 s
pd_W|1|//225|0.001|TA 25 C; derate 1.8 mW/C
tj_max_C|1|-55//150|1|operating junction and storage
theta_K_W|1|//508|1|junction to ambient, FR-4 minimum pad; no junction-to-lead value
theta_ja_K_W|1|//311|1|junction to ambient, FR-4 with a 1 x 1 inch pad
v_br_V|2|40//|1|IR 10 uA
cj_pF|2|//5.0|1|total capacitance, VR 1 V, 1 MHz
ir_uA|2|//1.0|1|VR 25 V, 25 C
vf_V|2|//1.0|1|IF 40 mA, 25 C
vf_10mA_V|2|//500|0.001|IF 10 mA, 25 C
vf_1mA_V|2|//380|0.001|IF 1 mA, 25 C''',
  vf=(2,'Figure 1.',[150,125,85,25,-40,-55],1e-3,None),ir=(2,'Figure 2.',[25,85,125,150],1,(lin(0,25),log(.001,100))),cj=(2,'Figure 3.',None),fit=(.004,.04),ambient='TA',
  what='40 V 120 mA Schottky diode in SOT-23'),
'BAS70-04LT1G':dict(file='bas70-04lt1',revision='BAS70-04LT1/D, September 2026, Rev. 15',package=sot23('A1 (anode of diode 1)','K2 (cathode of diode 2)','K1 A2 (cathode of diode 1, anode of diode 2)'),
  rows='''vrrm_V|1|//70|1|reverse voltage; no separate repetitive rating
if_avg_A|1|//70|0.001|forward current; no average rating is given
ifsm_A|1|//100|0.001|t up to 1 s
pd_W|1|//225|0.001|TA 25 C; derate 1.8 mW/C
tj_max_C|1|-55//150|1|operating junction and storage
theta_K_W|1|//508|1|junction to ambient, FR-4 minimum pad; no junction-to-lead value
theta_ja_K_W|1|//311|1|junction to ambient, FR-4 with a 1 x 1 inch pad
v_br_V|2|70//|1|IR 10 uA
cj_pF|2|//2.0|1|total capacitance, VR 0 V, 1 MHz
ir_uA|2|//10|1|VR 70 V, 25 C
ir_50V_uA|2|//0.1|1|VR 50 V, 25 C
vf_V|2|//1000|0.001|IF 15 mA, 25 C
vf_10mA_V|2|//750|0.001|IF 10 mA, 25 C
vf_1mA_V|2|//410|0.001|IF 1 mA, 25 C''',
  vf=(2,'Figure 1.',[150,125,85,25,-40,-55],1e-3,(lin(0,1),log(.1,100))),ir=(2,'Figure 2.',[25,85,125,150],1,(lin(0,50),log(.001,100))),cj=(2,'Figure 3.',None),fit=(.002,.02),ambient='TA',
  what='70 V 70 mA dual series Schottky diode in SOT-23'),
'BAV70LT1G':dict(file='bav70lt1',revision='BAV70LT1/D, September 2026, Rev. 15',package=sot23('A1 (anode 1)','A2 (anode 2)','K (common cathode)'),
  rows='''vrrm_V|1|//100|1|reverse voltage; no separate repetitive rating
if_avg_A|1|//200|0.001|forward current; no average rating is given
ifrm_A|1|//1.5|1|1 s pulses, 66 % duty
ifsm_A|1|//2.5|1|10 ms square wave
ifsm_1ms_A|1|//4.5|1|1 ms square wave
ifsm_1us_A|1|//31|1|1 us square wave
pd_W|1|//225|0.001|FR-5 board, TA 25 C; derate 1.8 mW/C
tj_max_C|1|-55//150|1|junction and storage
theta_K_W|1|//556|1|junction to ambient, FR-5 board; no junction-to-lead value
theta_ja_K_W|1|//417|1|junction to ambient, alumina
v_br_V|2|100//|1|I 100 uA
ir_uA|2|//1.0|1|VR 100 V, 25 C
ir_70V_150C_uA|2|//100|1|VR 70 V, 150 C
ir_25V_150C_uA|2|//60|1|VR 25 V, 150 C
cj_pF|2|//1.5|1|VR 0 V, 1 MHz
vf_V|2|//1250|0.001|IF 150 mA, 25 C
vf_50mA_V|2|//1000|0.001|IF 50 mA, 25 C
vf_10mA_V|2|//855|0.001|IF 10 mA, 25 C
vf_1mA_V|2|//715|0.001|IF 1 mA, 25 C
trr_ns|2|//6.0|1|IF = IR = 10 mA, to 1 mA, 100 ohm''',
  vf=(3,'Figure 2.',[150,125,85,55,25,-40,-55],1e-3,None),ir=(3,'Figure 3.',[25,55,85,125,150],1,None),cj=(3,'Figure 4.',None),fit=(.01,.1),ambient='TA',
  what='100 V 200 mA dual common-cathode switching diode in SOT-23'),
'BAV199LT1G':dict(file='bav199lt1',revision='BAV199LT1/D, September 2026, Rev. 13',package=sot23('A1 (anode of diode 1)','K2 (cathode of diode 2)','K1 A2 (cathode of diode 1, anode of diode 2)'),
  rows='''vrrm_V|1|//70|1|repetitive peak
if_avg_A|1|//215|0.001|DC forward current; used here because the sheet's average rating is higher than it
if_avg_20ms_A|1|//715|0.001|average rectified over any 20 ms, FR-5 board, as printed
ifrm_A|1|//450|0.001|repetitive peak
ifsm_A|1|//1.0|1|1 ms
ifsm_1us_A|1|//2.0|1|1 us
ifsm_1s_A|1|//0.5|1|1 s
pd_W|1|//225|0.001|FR-5 board, TA 25 C; derate 1.8 mW/C
tj_max_C|1|-65//150|1|junction and storage
theta_K_W|1|//556|1|junction to ambient, FR-5 board; no junction-to-lead value
theta_ja_K_W|1|//417|1|junction to ambient, alumina
v_br_V|2|70//|1|I 100 uA
ir_uA|2|//5.0|0.001|VR 70 V, 25 C (printed in nA)
ir_150C_uA|2|//80|0.001|VR 70 V, 150 C (printed in nA)
cj_pF|2|//2.0|1|VR 0 V, 1 MHz
vf_V|2|//1250|0.001|IF 150 mA, 25 C
vf_50mA_V|2|//1100|0.001|IF 50 mA, 25 C
vf_10mA_V|2|//1000|0.001|IF 10 mA, 25 C
vf_1mA_V|2|//900|0.001|IF 1 mA, 25 C
trr_ns|2|//3.0|1000|IF = IR = 10 mA, to 1 mA (printed as 3.0 us)''',
  vf=(3,'Figure 2.',[150,25,-55],1e-3,None),ir=(3,'Figure 4.',[-55,25,150],1e-3,None),cj=(3,'Figure 3.',None),fit=(.01,.1),ambient='TA',
  what='70 V 215 mA dual series low-leakage diode in SOT-23'),
'LL4148':dict(maker='Vishay',file='ll4148',address='85557/ll4148.pdf',revision='Rev. 2.2, 25-Jun-2024 (LL4148, LL4448), document 85557',package=SOD80,
  rows='''vrrm_V|1|//100|1|repetitive peak
vr_dc_V|1|//75|1|reverse voltage
if_avg_A|1|//150|0.001|average forward current, VR 0
if_dc_A|1|//300|0.001|forward continuous current
ifrm_A|1|//500|0.001|repetitive peak
ifsm_A|1|//2|1|tp 1 us
pd_W|1|//500|0.001|electrodes kept at ambient temperature
tj_max_C|1|//175|1|junction
theta_K_W|1|//300|1|junction to ambient, electrodes kept at ambient temperature; no junction-to-lead value
theta_ja_K_W|1|//300|1|junction to ambient, electrodes kept at ambient temperature
v_br_V|2|100//|1|IR 100 uA, tp 0.3 ms
ir_uA|2|//5|1|VR 75 V, 25 C
ir_20V_uA|2|//25|0.001|VR 20 V, 25 C (printed in nA)
ir_20V_150C_uA|2|//50|1|VR 20 V, 150 C
vf_V|2|/0.860/1|1|IF 50 mA, 25 C
cj_pF|2|//4|1|VR 0 V, 1 MHz
trr_ns|2|//8|1|IF = IR = 10 mA, to 1 mA
trr_6V_ns|2|//4|1|IF 10 mA, VR 6 V, to 0.1 IR, 100 ohm''',
  vf=(2,'Fig. 1 ',[150,75,25],1e-3,None),ir=(2,'Fig. 2 ',[25,75,150],1,None),cj=(2,'Fig. 3 ',None),fit=(.01,.1),
  what='100 V 150 mA switching diode in MiniMELF'),
'BAT42':dict(maker='Vishay',file='bat42',address='85660/bat42.pdf',revision='Rev. 2.2, 12-May-2025 (BAT42, BAT43), document 85660',package=DO35_VISHAY,
  rows='''vrrm_V|1|//30|1|repetitive peak
if_avg_A|1|//200|0.001|forward continuous current; no average rating is given
ifrm_A|1|//500|0.001|tp below 1 s, duty below 0.5
ifsm_A|1|//4|1|tp below 10 ms
pd_W|1|//200|0.001|TA 65 C, leads at ambient 4 mm from the case
tj_max_C|1|//125|1|junction
theta_K_W|1|//300|1|junction to ambient, leads at ambient 4 mm from the case; no junction-to-lead value
theta_ja_K_W|1|//300|1|junction to ambient, leads at ambient 4 mm from the case
v_br_V|2|30//|1|IR 100 uA, pulsed
ir_uA|2|//0.5|1|VR 25 V, 25 C
ir_100C_uA|2|//100|1|VR 25 V, 100 C
vf_V|2|//1000|0.001|IF 200 mA, 25 C
{low}
cj_pF|2|/7/|1|VR 1 V, 1 MHz
trr_ns|2|//5|1|IF = IR = 10 mA, to 1 mA, 100 ohm''',
  vf=(2,'Fig. 2 ',[75,25],1e-3,None),ir=(2,'Fig. 3 ',[25,50,75,100,125],1,None),cj=(2,'Fig. 4 ',None),fit=(.02,.2),shared='BAT42 and BAT43 share one forward figure',
  parts={'BAT42':dict(low='vf_50mA_V|2|//650|0.001|IF 50 mA, 25 C\nvf_10mA_V|2|//400|0.001|IF 10 mA, 25 C'),
    'BAT43':dict(low='vf_15mA_V|2|//450|0.001|IF 15 mA, 25 C\nvf_2mA_V|2|260//330|0.001|IF 2 mA, 25 C')},
  what='30 V 200 mA Schottky diode, DO-35'),
}
SHEETS.update({
'1N5819HW-7-F':dict(maker='Diodes Incorporated',file='C82544',revision='DS30217 Rev. 21 - 2, April 2023 (1N5819HW)',ambient='TA',
  package=two('SOD123 (Diodes Incorporated)',[2.65,1.55,1.35],3.15,.9,.95,'p. 4 "Suggested Pad Layout": X 0.900, Y 0.950, X1 4.050 over both; body E x D typical, height A the maximum (typical 1.05)',note=CATHODE1),
  rows="""vrrm_V|2|//40|1|repetitive and working peak, DC blocking, at IR 1.0 mA
if_avg_A|2|//1.0|1|average rectified output, 60 Hz half wave, resistive or inductive load
ifrm_A|2|//1.5|1|tp up to 1 ms, duty 0.5
ifsm_A|2|//25|1|8.3 ms half sine on rated load
pd_W|2|//550|0.001|1 in2 of 2 oz Cu, TA 25 C
theta_K_W|2|/225/|1|junction to ambient, 1 in2 of 2 oz Cu; no junction-to-lead value
theta_ja_K_W|2|/225/|1|junction to ambient, 1 in2 of 2 oz Cu
tj_max_C|2|//150|1|operating and storage
v_br_V|2|40//|1|IR 1.0 mA
vf_V|2|//0.450|1|IF 1.0 A, 25 C
vf_100mA_V|2|//0.320|1|IF 0.1 A, 25 C
vf_3A_V|2|//0.750|1|IF 3.0 A, 25 C
ir_uA|2|//1.0|1000|VR 40 V, 25 C
ir_100C_uA|2|//10|1000|VR 40 V, 100 C
ir_4V_uA|2|/10/50|1|VR 4 V, 25 C
ir_4V_100C_uA|2|/1/2|1000|VR 4 V, 100 C
ir_6V_uA|2|/15/75|1|VR 6 V, 25 C
ir_6V_100C_uA|2|/1.5/3|1000|VR 6 V, 100 C
cj_pF|2|/50/60|1|VR 4 V, 1 MHz""",at={'Fig. 1 Typical Forward Characteristics':0,'Fig. 2 Typical Reverse Characteristics':1,'Fig. 3 Total Capacitance vs. Reverse Voltage':2},
  how={'Fig. 3 Total Capacitance vs. Reverse Voltage':dict(ribbons=True)},vscale=1e-3,
  vf=(3,'Fig. 1 Typical Forward Characteristics',[150,125,100,85,75,25,0,-55],1,None),ir=(3,'Fig. 2 Typical Reverse Characteristics',[-55,0,25,75,85,100,125,150],1,None),
  cj=(3,'Fig. 3 Total Capacitance vs. Reverse Voltage',(lin(0,40),log(10,1000))),fit=(.1,1),what='40 V 1 A Schottky diode in SOD-123'),
'1N5819WS':dict(maker='Hottech',file='C191023',revision='1N5817WS - 1N5819WS, 4 pages, no revision printed',ambient='TA',
  package=two('SOD-323 (Hottech)',[1.7,1.3,1.0],2.15,.7,.7,'p. 3 "SOD-323 Suggested Pad Layout": pads 0.7 x 0.7 mm, centres 2.15 mm apart; body E x D middles, height A the maximum',note=CATHODE1),
  rows="""vrrm_V|1|//40|1|recurrent peak and DC blocking
if_avg_A|1|//1.0|1|average forward rectified, 60 Hz half wave, resistive or inductive load
ifsm_A|1|//25|1|8.3 ms half sine on rated load, TL 70 C
theta_K_W|1|/80/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|1|/80/|1|junction to ambient
tj_max_C|1|-50//125|1|operating and storage
vf_V|1|//0.60|1|IF 1.0 A, 25 C
vf_3A_V|1|//0.90|1|IF 3.0 A, 25 C
ir_uA|1|//0.5|1000|VR 40 V, 25 C
ir_100C_uA|1|//10|1000|VR 40 V, 100 C
cj_pF|1|/110/|1|VR 4.0 V, 1 MHz""",at={'Forward Characteristics':0,'Reverse Characteristics':1,'Capacitance Characteristics':2},vscale=1e-3,
  vf=(2,'Forward Characteristics',[100,25],1e-3,None),ir=(2,'Reverse Characteristics',[25,100],1000,None),cj=(2,'Capacitance Characteristics',None),fit=(.1,1),
  notes=['The leakage and capacitance figures end at 20 V, half the rating (they are shared by the 20, 30 and 40 V parts): between 20 V and 40 V only the table maxima hold.',
   'The power derating figure gives 250 mW at 25 C, which does not agree with 80 K/W and 125 C (1.25 W); take the lower for a small footprint.'],what='40 V 1 A Schottky diode in SOD-323'),
**{f'B58{n}WS':dict(maker='Jingdao Microelectronics',file='C123899',revision='SOD323-S-B5817WS~B5819WS-1A40V, 2016.10',
  package=two('SOD-323 (Jingdao)',[1.6,1.3,1.1],2.6,1.2,1.2,'p. 3 "The recommended mounting pad size": pads 1.2 x 1.2 mm, gap 1.4 mm; body E x D middles, height A the maximum (0.8 to 1.1)'),
  rows=f"""vrrm_V|1|//{v}|1|repetitive peak and DC blocking
if_avg_A|1|//1|1|average forward rectified
ifsm_A|1|//9|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating and storage
vf_V|1|//{a}|1|IF 1 A, 25 C
vf_3A_V|1|//{b}|1|IF 3 A, 25 C
ir_uA|1|//1|1000|VR {v} V, 25 C
ir_100C_uA|1|//10|1000|VR {v} V, 100 C""",at={'Fig.3 Typical Forward Characteristic':2,'Fig.2 Typical Reverse Characteristics':1,'Fig.4 Typical Junction Capacitance':3},
  how={k:dict(dashes=True) for k in ('Fig.3 Typical Forward Characteristic','Fig.2 Typical Reverse Characteristics','Fig.4 Typical Junction Capacitance')},
  vf=(2,'Fig.3 Typical Forward Characteristic',[125,25],1,None),ir=(2,'Fig.2 Typical Reverse Characteristics',[25,75,125],1,(lin(0,100),powers(1,1e4))),percent=True,
  cj=(2,'Fig.4 Typical Junction Capacitance',None),fit=(.1,1),theta_why='The sheet gives no thermal resistance, only a current derating against case temperature (1 A to 75 C, zero at 150 C).',
  shared='the 20, 30 and 40 V parts share one figure',notes=['The surge figure starts at 25 A for one cycle; the table says 9 A. The table is kept.','The table gives 110 pF typical without a bias; cj_pF is read from the curve.']+([f'The shared forward curve reads 0.60 V at 1 A, above this part\'s own {a} V maximum: it fits the 40 V part, and overstates the loss of this one.'] if n<19 else []),
  what=f'{v} V 1 A Schottky diode in SOD-323') for n,v,a,b in ((17,20,0.45,0.75),(18,30,0.55,0.875),(19,40,0.6,0.9))},
'BAS316,115':dict(maker='Nexperia',file='C109218',revision='BAS316 v.7, 1 July 2022',ambient='Tamb',
  package=two('SOD323 (Nexperia)',[1.7,1.25,1.1],2.2,.6,.6,'p. 7 "Reflow soldering footprint for SOD323": solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; p. 6 body, middles, height the maximum (0.8 to 1.1)'),
  rows="""vrrm_V|3|//100|1|repetitive peak, Tj 25 C
if_avg_A|3|//250|0.001|forward current; no average rating is given
ifrm_A|3|//500|0.001|tp up to 0.5 ms, duty 0.25
ifsm_A|3|//4|1|1 us square wave, Tj 25 C before
ifsm_1ms_A|3|//1|1|1 ms square wave, Tj 25 C before
ifsm_1s_A|3|//0.5|1|1 s square wave, Tj 25 C before
pd_W|3|//400|0.001|solder point up to 90 C
tj_max_C|3|//150|1|junction
theta_K_W|3|//150|1|junction to solder point of the cathode tab
vf_V|4|//1.25|1|IF 150 mA, 25 C
vf_1mA_V|4|//715|0.001|IF 1 mA, 25 C
vf_10mA_V|4|//855|0.001|IF 10 mA, 25 C
vf_50mA_V|4|//1|1|IF 50 mA, 25 C
ir_uA|4|//0.5|1|VR 80 V, 25 C
ir_25V_uA|4|//30|0.001|VR 25 V, 25 C (printed in nA)
ir_25V_150C_uA|4|//30|1|VR 25 V, 150 C
ir_80V_150C_uA|4|//50|1|VR 80 V, 150 C
cj_pF|4|//1.5|1|VR 0 V, 1 MHz
trr_ns|4|//4|1|IF = IR = 10 mA, to 1 mA, 100 ohm""",at={'Fig. 1. Forward current as a function of forward voltage':2,'Fig. 3. Reverse current as a function of reverse voltage':1,'Fig. 4. Diode capacitance as a function of reverse voltage':2},
  vf=(4,'Fig. 1. Forward current as a function of forward voltage',[150,85,25,-40],1e-3,(lin(0,1.4),powers(.1,1000))),ir=(5,'Fig. 3. Reverse current as a function of reverse voltage',[-40,25,85,150],1,(lin(0,100),powers(1e-5,100))),
  cj=(5,'Fig. 4. Diode capacitance as a function of reverse voltage',None),fit=(.01,.1),what='100 V 250 mA switching diode in SOD-323'),
'PMEG4005EH,115':dict(maker='Nexperia',file='C133636',revision='PMEG4005EH, 1 October 2022',ambient='Tamb',
  package=two('SOD123F (Nexperia)',[2.6,1.6,1.2],2.8,1.2,1.2,'p. 5 "Reflow soldering footprint for SOD123F": solder lands 1.2 x 1.2 mm, centres 2.8 mm apart; p. 4 body, middles, height the maximum (1.0 to 1.2)'),
  rows="""vrrm_V|2|//40|1|reverse voltage, Tamb 25 C; the sheet gives no separate repetitive rating
if_avg_A|2|//0.5|1|forward current, solder point up to 55 C
ifrm_A|2|//7|1|tp up to 1 ms, duty up to 0.25
ifsm_A|2|//10|1|8 ms square wave, Tj 25 C before
pd_W|2|//375|0.001|Tamb 25 C, standard footprint; 830 mW with 1 cm2 cathode pad
tj_max_C|2|//150|1|junction
theta_K_W|2|//60|1|junction to solder point
theta_ja_K_W|2|//150|1|junction to ambient, 1 cm2 cathode pad
theta_ja_min_pad_K_W|2|//330|1|junction to ambient, standard footprint
vf_V|3|/420/470|0.001|IF 500 mA, 25 C
vf_1mA_V|3|/155/210|0.001|IF 1 mA, 25 C
vf_10mA_V|3|/220/270|0.001|IF 10 mA, 25 C
vf_100mA_V|3|/295/350|0.001|IF 100 mA, 25 C
ir_uA|3|/30/100|1|VR 40 V, 25 C
ir_10V_uA|3|/7/20|1|VR 10 V, 25 C
cj_pF|3|/43/50|1|VR 1 V, 1 MHz""",at={'Fig. 1. Forward current as a function of forward voltage':2,'Fig. 2. Reverse current as a function of reverse voltage':3,'Fig. 3. Diode capacitance as a function of reverse voltage':1},
  vf=(3,'Fig. 1. Forward current as a function of forward voltage',[150,125,85,25,-40],1e-3,(lin(0,.6),powers(.01,1000))),ir=(3,'Fig. 2. Reverse current as a function of reverse voltage',[-40,25,85,125,150],1,(lin(0,40),powers(1e-3,1e5))),
  cj=(4,'Fig. 3. Diode capacitance as a function of reverse voltage',None),fit=(.05,.5),what='40 V 0.5 A Schottky diode in SOD-123F'),
'BAT46WJ,115':dict(maker='Nexperia',file='C114696',revision='BAT46WJ, 1 October 2022',ambient='Tamb',
  package=two('SC-90 (SOD323F, Nexperia)',[1.7,1.25,.8],2.2,.6,.6,'p. 8 "Reflow soldering footprint for SC-90 (SOD323F)": solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; p. 7 body, middles, height the maximum (0.65 to 0.80)'),
  rows="""vrrm_V|2|//100|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|2|//250|0.001|forward current; no average rating is given
ifsm_A|2|//2.5|1|below 10 ms square wave, Tj 25 C before
pd_W|2|//400|0.001|Tamb 25 C, standard footprint; 715 mW with 1 cm2 cathode pad
tj_max_C|2|//150|1|junction
theta_K_W|2|//35|1|junction to solder point of the cathode tab
theta_ja_K_W|2|//175|1|junction to ambient, 1 cm2 cathode pad
theta_ja_min_pad_K_W|2|//310|1|junction to ambient, standard footprint
vf_V|4|/710/850|0.001|IF 250 mA, 25 C
vf_10mA_V|4|/315/350|0.001|IF 10 mA, 25 C
vf_50mA_V|4|/415/475|0.001|IF 50 mA, 25 C
ir_uA|4|/2/9|1|VR 100 V, 25 C
ir_10V_uA|4|/0.3/0.8|1|VR 10 V, 25 C
ir_50V_uA|4|/0.7/2|1|VR 50 V, 25 C
ir_75V_uA|4|/1/4|1|VR 75 V, 25 C
ir_60C_uA|4|//120|1|VR 100 V, 60 C
ir_85C_uA|4|//600|1|VR 100 V, 85 C
cj_pF|4|//21|1|VR 1 V, 1 MHz
cj_0V_pF|4|//39|1|VR 0 V, 1 MHz
trr_ns|4|/5.9/|1|IF = IR = 10 mA, to 1 mA, 100 ohm""",at={'Fig. 3. Forward current as a function of forward voltage':1,'Fig. 4. Reverse current as a function of reverse voltage':2,'Fig. 5. Diode capacitance as a function of reverse voltage':3},
  how={k:dict(strokes=.4,reach=.08,whole=.2) for k in ('Fig. 3. Forward current as a function of forward voltage','Fig. 4. Reverse current as a function of reverse voltage','Fig. 5. Diode capacitance as a function of reverse voltage')},
  crossing=(.165,25,-40),vf_joint={25:(.1655,.208)},remarks=dict.fromkeys(('vf_vs_if','vf_vs_if_m40C'),'The curves of 25 C and -40 C cross between 0.11 and 0.2 A; the numbers (4) and (5) at both ends of the lines say which is which. There the two lines are one, and either curve may be off by 10 mV.'),
  vf=(5,'Fig. 3. Forward current as a function of forward voltage',[150,125,85,25,-40],1,(lin(0,1.2),powers(1e-4,1))),ir=(5,'Fig. 4. Reverse current as a function of reverse voltage',[25,60,85,125],1e6,(lin(0,100),powers(1e-9,1e-2))),
  cj=(5,'Fig. 5. Diode capacitance as a function of reverse voltage',None),fit=(.02,.2),what='100 V 250 mA Schottky diode in SOD-323F'),
'BAT60AE6327':dict(maker='Infineon',file='C117485',revision='BAT60A..., 2007-04-19',ambient='TA',
  package=two('SOD323 (Infineon)',[1.7,1.25,1.1],2.5,.8,.6,'p. 5 "Foot Print": pads 0.8 x 0.6 mm, gap 1.7 mm; body nominal, height the maximum (0.9 +0.2 -0.1)',note=CATHODE1),
  rows="""vrrm_V|1|//10|1|diode reverse voltage at TA 25 C; derated above it (figure "Permissible reverse voltage", 1.5 V DC at 85 C on 160 K/W)
if_avg_A|1|//3|1|forward current; no average rating is given
ifsm_A|1|//5|1|up to 10 ms
pd_W|1|//1350|0.001|solder point up to 28 C
tj_max_C|1|//150|1|junction; operating range only to 85 C ambient
theta_K_W|2|//90|1|junction to solder point
vf_V|2|0.22/0.3/0.37|1|IF 1000 mA, 25 C
vf_10mA_V|2|0.1/0.12/0.15|1|IF 10 mA, 25 C
vf_100mA_V|2|0.15/0.2/0.23|1|IF 100 mA, 25 C
ir_uA|2|/0.3/1|1000|VR 5 V, 25 C
ir_8V_uA|2|/0.6/2.6|1000|VR 8 V, 25 C
ir_80C_uA|2|/18/|1000|VR 5 V, 80 C
cj_pF|2|/20/35|1|VR 5 V, 1 MHz""",at={'Forward current IF = f(VF)':1,'Reverse current IR = f(VR)':0},
  vf=(3,'Forward current IF = f(VF)',[125,85,25,-40],1,(lin(0,.8),powers(1e-5,1))),ir=(3,'Reverse current IR = f(VR)',[-40,25,85],1e6,(lin(0,11),powers(1e-7,.1))),
  cj_why='The sheet has no capacitance figure; CT is tabulated at 5 V only.',fit=(.1,.79),what='10 V 3 A Schottky diode in SOD-323 with very low forward voltage and high leakage'),
'1N5711':dict(maker='STMicroelectronics',file='1n5711',address='https://www.st.com/resource/en/datasheet/1n5711.pdf',revision='October 2001 - Ed: 1B',ambient='Tamb',
  package=dict(name='DO-35 axial (ST)',body_mm=[4.5,2.0,2.0],pins=KA,loc='p. 3 outline: length A and diameter B, maxima',note=AXIAL.format('0.458-0.558 mm')),
  rows='''vrrm_V|1|//70|1|repetitive peak
if_avg_A|1|//15|0.001|continuous, Ta 25 C
pd_W|1|//430|0.001|Ta 25 C, on an infinite heat sink with 4 mm leads
tj_max_C|1|//200|1|junction and storage
theta_ja_K_W|1|//400|1|junction to ambient, on an infinite heat sink with 4 mm leads
theta_K_W|1|//400|1|junction to ambient, on an infinite heat sink with 4 mm leads; no junction-to-lead value
vf_V|1|//1|1|IF 15 mA, 25 C
vf_1mA_V|1|//0.41|1|IF 1 mA, 25 C
ir_uA|1|//0.2|1|VR 50 V, 25 C
cj_pF|1|//2|1|VR 0 V, 1 MHz''',vf=(2,'Fig. 1',[150,25,-55],1e-3,None),ir=(2,'Fig. 4',[25,75,125],1,None),cj=(2,'Fig. 2',None),
  eye={'Fig. 1':(('linear','log',(0,1.2,.01,100)),[[(0.052, 0.0135), (0.07, 0.0275), (0.095, 0.056), (0.13, 0.132), (0.167, 0.268), (0.199, 0.46), (0.235, 0.726), (0.301, 1.48), (0.385, 3.01), (0.452, 4.96), (0.503, 7.08), (0.57, 11.7), (0.618, 16.6)], [(0.239, 0.0135), (0.253, 0.0275), (0.272, 0.056), (0.295, 0.132), (0.323, 0.268), (0.348, 0.46), (0.371, 0.726), (0.417, 1.48), (0.484, 3.01), (0.55, 4.96), (0.612, 7.08)], [(0.375, 0.0135), (0.382, 0.0275), (0.394, 0.056), (0.407, 0.132), (0.424, 0.268), (0.439, 0.46), (0.456, 0.726), (0.486, 1.48), (0.528, 3.01), (0.575, 4.96), (0.612, 7.08)]]),
       'Fig. 4':(('linear','log',(0,70,.01,100)),[[(6.6, 0.0162), (14.8, 0.0339), (21.5, 0.0442), (27.5, 0.0535), (31.9, 0.0604), (36.4, 0.0692), (42.4, 0.0832), (46.9, 0.0953), (52.8, 0.116), (57.3, 0.133), (63.3, 0.167), (67.8, 0.207)], [(3.6, 0.173), (6.6, 0.211), (14.8, 0.308), (24.5, 0.416), (31.9, 0.511), (42.4, 0.638), (46.9, 0.715), (57.3, 0.91), (63.3, 1.07), (67.8, 1.25)], [(3.6, 4.42), (6.6, 5.1), (14.8, 6.31), (24.5, 7.6), (31.9, 8.39), (42.4, 9.96), (52.8, 12.0), (57.3, 13.4), (63.3, 16.2), (67.8, 19.2)]]),
       'Fig. 2':(('linear','linear',(0,70,0,2)),[[(0.8, 1.222), (1.8, 1.09), (3.0, 1.005), (4.5, 0.921), (6.9, 0.844), (12.2, 0.756), (15.3, 0.727), (24.6, 0.681), (35.3, 0.65), (44.6, 0.634), (53.8, 0.625), (64.6, 0.625)]])},fit=(.0005,.007),why=dict(ifsm_A='The sheet gives no surge rating.'),
  notes=['The figures are pictures: the curves were traced pixel by pixel between the grid lines. The 25 C and -55 C forward curves meet at 7 mA and cannot be told apart above, so both end there; the sheet gives at most 1 V at 15 mA.'],
  what='70 V 15 mA Schottky signal diode, DO-35'),
'MBR540-D-AR':dict(maker='Jilin Sino-Microelectronics',file='C272410',revision='201806D',ambient='Tj',package=DO201,
  rows='''vrrm_V|2|//40|1|repetitive peak
if_avg_A|2|//5|1|average, case at 100 C
ifsm_A|2|//120|1|8.3 ms half sine
tj_max_C|2|//150|1|junction
theta_K_W|2|//{jc}|1|junction to case
theta_ja_K_W|2|//{ja}|1|junction to ambient
vf_V|2|/0.51/0.58|1|IF 5 A, 25 C
vf_125C_V|2|/0.46/0.5|1|IF 5 A, 125 C
ir_uA|2|//50|1|VR 40 V, 25 C
ir_125C_uA|2|//30|1000|VR 40 V, 125 C''',vf=(3,'IF vs VF',[125,75,25],1,None),ir=(3,'IR vs VR',[25,75,125],1,None),cj=(3,'CJ vs VR',None),
  eye={'IF vs VF':(('linear','log',(0,1,1e-4,100)),[[(0.0095, 0.000127), (0.0262, 0.000427), (0.0453, 0.00113), (0.0691, 0.00286), (0.1001, 0.00756), (0.1263, 0.0163), (0.1502, 0.0338), (0.1764, 0.07), (0.2145, 0.185), (0.2551, 0.469), (0.292, 0.934), (0.3361, 1.65), (0.3838, 2.67), (0.4482, 4.34), (0.493, 5.54)], [(0.0548, 0.000127), (0.0882, 0.000427), (0.1144, 0.00113), (0.143, 0.00286), (0.174, 0.00756), (0.1979, 0.0163), (0.2193, 0.0338), (0.2431, 0.07), (0.2765, 0.185), (0.3099, 0.469), (0.3445, 0.934), (0.3814, 1.65), (0.4195, 2.67), (0.4768, 4.34), (0.514, 5.54)], [(0.1406, 0.000127), (0.1716, 0.000427), (0.199, 0.00113), (0.2241, 0.00286), (0.2503, 0.00756), (0.2694, 0.0163), (0.2884, 0.0338), (0.3099, 0.07), (0.3385, 0.185), (0.3695, 0.469), (0.3993, 0.934), (0.4267, 1.65), (0.4601, 2.67), (0.5054, 4.34), (0.536, 5.54)]]),
       'IR vs VR':(('linear','log',(0,50,.1,1e4)),[[(6.03, 1.32), (8.77, 1.36), (13.78, 1.73), (18.79, 2.3), (23.93, 2.54), (28.82, 3.28), (33.83, 4.44), (41.35, 6.76)], [(6.03, 47.8), (8.77, 53.8), (13.78, 67), (23.93, 93.8), (28.82, 109), (33.83, 134), (38.84, 164), (41.35, 187)], [(6.03, 811), (13.78, 1040), (18.79, 1260), (23.93, 1460), (28.82, 1650), (36.34, 2120), (38.84, 2270), (41.35, 2510)]]),
       'CJ vs VR':(('log','log',(1,100,100,1000)),[[(1.67, 607), (2.19, 535), (3.32, 436), (4.37, 383), (5.38, 346), (6.61, 312), (8.36, 279), (13.18, 223), (17.36, 194), (22.87, 170), (26.25, 159), (34.59, 139)]])},fit=(1,5.5),
  notes=['The figures are pictures: the curves were traced pixel by pixel between the grid lines. The sheet labels all three reverse curves "Tj=25 C"; they are taken as 125, 75 and 25 C from the top, the temperatures of the forward figure, and the table limits agree with that order.'],
  parts={'MBR540-D-AR':dict(jc='25',ja='70',case='DO-201AD'),'MBR540-XC-AR':dict(jc='40',ja='140',case='SMB',package=dict(name='SMB (Jilin Sino)',body_mm=[4.5,3.6,2.6],pins=KA,loc='p. 5 drawing: D 4.3 to 4.7, E 3.4 to 3.8 (middles), A2 2.60 maximum. The sheet has no land pattern',note='Pin numbers assigned here (cathode = 1).')),
         'MBR540-XE-AR':dict(jc='37',ja='120',case='SMC',package=dict(name='SMC (Jilin Sino)',body_mm=[6.9,6.0,3.0],pins=KA,loc='p. 6 drawing: D 6.7 to 7.1, E 5.8 to 6.2 (middles), A1 3.00 maximum. The sheet has no land pattern',note='Pin numbers assigned here (cathode = 1).'))},
  what='40 V 5 A Schottky rectifier in {case}'),
'BAT20JFILM':dict(maker='STMicroelectronics',file='C155590',revision='April 2004 - Ed: 1',ambient='Tj',
  package=dict(name='SOD-323 (ST)',body_mm=[1.66,1.23,1.13],pins=KA,loc='p. 5: D 1.52-1.8, E 1.11-1.35 (middles), A 1.13 maximum. The sheet has no land pattern',note='Pin numbers assigned here (cathode = 1).'),
  rows="""vrrm_V|1|//23|1|repetitive peak
if_avg_A|1|//1|1|average, duty 0.38
if_rms_A|1|//2|1|as printed, "repetitive peak forward current"
ifsm_A|1|//5|1|10 ms sinusoidal
tj_max_C|1|//150|1|operating junction
theta_K_W|2|//600|1|junction to ambient on epoxy board without a copper heat sink; no junction-to-lead value
theta_ja_K_W|2|//600|1|junction to ambient on epoxy board without a copper heat sink
vf_V|2|/0.54/0.62|1|IF 1 A, 25 C
vf_10mA_V|2|/0.28/0.31|1|IF 10 mA, 25 C
vf_100mA_V|2|/0.35/0.40|1|IF 100 mA, 25 C
ir_uA|2|/3.00/12|1|VR 15 V, 25 C
ir_5V_uA|2|/0.65/2|1|VR 5 V, 25 C
ir_8V_uA|2|/0.88/3|1|VR 8 V, 25 C
ir_23V_uA|2|/60/|1|VR 23 V, 25 C (note 1)
ir_85C_uA|2|/120/250|1|VR 15 V, 85 C
cj_pF|2|/20/30|1|VR 5 V, 1 MHz""",at={'Fig. 7-1':0,'Fig. 4':3,'Fig. 6':5},how={k:dict(dashes=True) for k in ('Fig. 7-1','Fig. 4','Fig. 6')},
  vf=(4,'Fig. 7-1',[150,85,25],1,(lin(0,1.3),powers(1e-4,10))),ir=(3,'Fig. 4',[25,85,150],1,(lin(0,24),powers(.1,1e4))),cj=(3,'Fig. 6',None),fit=(.1,1),
  what='23 V 1 A Schottky diode in SOD-323 for boost converters'),
'BAT85,133':dict(maker='Nexperia',file='C134301',revision='BAT85, 24 July 2012',ambient='Tamb',
  package=dict(name='DO-34 (SOD68) axial, Nexperia outline',body_mm=[3.04,1.6,1.6],pins=KA,loc='p. 5 package outline: body length G1 and diameter D, maxima',note=AXIAL.format('0.55 mm maximum')),
  rows="""vrrm_V|2|//30|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|2|//200|0.001|average, 20 kHz, duty up to 0.5, on a board with 4 mm leads
ifrm_A|2|//300|0.001|repetitive peak, up to 1 s, duty up to 0.5
ifsm_A|2|//5|1|up to 10 ms, Tj 25 C before
tj_max_C|2|//125|1|junction
theta_K_W|2|//320|1|junction to ambient on the standard footprint; no junction-to-lead value
theta_ja_K_W|2|//320|1|junction to ambient, FR-4, standard footprint
vf_V|3|//800|0.001|IF 100 mA, 25 C
vf_100uA_V|3|//240|0.001|IF 0.1 mA, 25 C
vf_1mA_V|3|//320|0.001|IF 1 mA, 25 C
vf_10mA_V|3|//400|0.001|IF 10 mA, 25 C
vf_30mA_V|3|//500|0.001|IF 30 mA, 25 C
ir_uA|3|//2|1|VR 25 V, 25 C
cj_pF|3|//10|1|VR 1 V, 1 MHz
trr_ns|3|//4|1|IF = IR = 10 mA, to 1 mA, 100 ohm""",at={'Fig. 1. Forward current as a function of forward voltage':1,'Fig. 2. Reverse current as a function of reverse voltage':2,'Fig. 3. Diode capacitance as a function of reverse voltage':1},
  vf=(3,'Fig. 1. Forward current as a function of forward voltage',[125,85,25],1e-3,(lin(0,1.2),powers(.1,1e3))),ir=(3,'Fig. 2. Reverse current as a function of reverse voltage',[-40,25,85],1e-3,(lin(0,30),powers(.1,1e5))),
  cj=(4,'Fig. 3. Diode capacitance as a function of reverse voltage',None),fit=(.001,.2),what='30 V 200 mA Schottky diode in DO-34'),
'BAT165E6327':dict(maker='Infineon',file='C151511',revision='BAT165..., 2007-04-19',ambient='TA',
  package=two('SOD323 (Infineon)',[1.7,1.25,1.1],2.5,.8,.6,'p. 5 "Foot Print": pads 0.8 x 0.6 mm, gap 1.7 mm; body nominal, height the maximum (0.9 +0.2 -0.1)',note=CATHODE1),
  rows="""vrrm_V|1|//40|1|diode reverse voltage at TA 25 C; derated above it (figure "Permissible reverse voltage")
if_avg_A|1|//500|0.001|average rectified, 50/60 Hz sine
if_A|1|//750|0.001|forward current
ifsm_A|1|//2.5|1|up to 10 ms
pd_W|1|//600|0.001|solder point up to 93 C
tj_max_C|1|//150|1|junction
theta_K_W|1|//95|1|junction to solder point
vf_V|2|0.44/0.58/0.74|1|IF 750 mA, 25 C
vf_10mA_V|2|0.23/0.315/0.4|1|IF 10 mA, 25 C
vf_100mA_V|2|0.32/0.39/0.47|1|IF 100 mA, 25 C
vf_250mA_V|2|0.35/0.44/0.54|1|IF 250 mA, 25 C
ir_uA|2|//50|1|VR 40 V, 25 C
ir_30V_uA|2|//12|1|VR 30 V, 25 C
ir_65C_uA|2|//900|1|VR 40 V, 65 C
cj_pF|2|/8.4/12|1|VR 10 V, 1 MHz""",at={'Forward current IF = f(VF)':3,'Reverse current IR = f(VR)':2,'Diode capacitance CT = f(VR)':0},
  vf=(3,'Forward current IF = f(VF)',[85,65,45,25,0,-20,-40],1,(lin(0,.8),powers(1e-5,1))),ir=(3,'Reverse current IR = f(VR)',[25,85,125],1e6,(lin(0,40),powers(1e-8,1e-2))),
  cj=(3,'Diode capacitance CT = f(VR)',None),fit=(.05,.75),what='40 V 0.75 A Schottky diode in SOD-323'),
'PMEG4005EJ,115':dict(maker='Nexperia',file='C426868',revision='PMEG4005EJ, 1 October 2022',ambient='Tamb',
  package=two('SC-90 (SOD323F, Nexperia)',[1.7,1.25,.8],2.2,.6,.6,'p. 5 "Reflow soldering footprint for SC-90 (SOD323F)": solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; p. 4 body, middles, height the maximum (0.65 to 0.80)'),
  rows="""vrrm_V|2|//40|1|reverse voltage, Tamb 25 C; the sheet gives no separate repetitive rating
if_avg_A|2|//0.5|1|forward current, solder point up to 55 C
ifrm_A|2|//7|1|tp up to 1 ms, duty up to 0.25
ifsm_A|2|//10|1|8 ms square wave, Tj 25 C before
pd_W|2|//360|0.001|Tamb 25 C, standard footprint; 830 mW with 1 cm2 cathode pad
tj_max_C|2|//150|1|junction
theta_K_W|2|//55|1|junction to solder point
theta_ja_K_W|2|//150|1|junction to ambient, 1 cm2 cathode pad
theta_ja_min_pad_K_W|2|//350|1|junction to ambient, standard footprint
vf_V|3|/420/470|0.001|IF 500 mA, 25 C
vf_1mA_V|3|/155/210|0.001|IF 1 mA, 25 C
vf_10mA_V|3|/220/270|0.001|IF 10 mA, 25 C
vf_100mA_V|3|/295/350|0.001|IF 100 mA, 25 C
ir_uA|3|/30/100|1|VR 40 V, 25 C
ir_10V_uA|3|/7/20|1|VR 10 V, 25 C
cj_pF|3|/43/50|1|VR 1 V, 1 MHz""",at={'Fig. 1. Forward current as a function of forward voltage':2,'Fig. 2. Reverse current as a function of reverse voltage':3,'Fig. 3. Diode capacitance as a function of reverse voltage':1},
  vf=(3,'Fig. 1. Forward current as a function of forward voltage',[150,125,85,25,-40],1e-3,(lin(0,.6),powers(.01,1000))),ir=(3,'Fig. 2. Reverse current as a function of reverse voltage',[-40,25,85,125,150],1,(lin(0,40),powers(1e-3,1e5))),
  cj=(4,'Fig. 3. Diode capacitance as a function of reverse voltage',None),fit=(.05,.5),what='40 V 0.5 A Schottky diode in SOD-323F'),
**{f'PMEG2020{k},115':dict(maker='Nexperia',file='C841776',revision='PMEG2020EH; PMEG2020EJ, Rev. 04, 15 January 2010',ambient='Tamb',package=pk,
  rows=f"""vrrm_V|3|//20|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|3|//2|1|forward current, solder point up to 55 C
ifrm_A|3|//7|1|tp up to 1 ms, duty up to 0.5
ifsm_A|3|//9|1|8 ms square wave
pd_W|3|//{p}|0.001|Tamb 25 C, standard footprint; 830 mW with 1 cm2 cathode pad
tj_max_C|3|//150|1|junction
theta_K_W|3|//{js}|1|junction to solder point
theta_ja_K_W|3|//150|1|junction to ambient, 1 cm2 cathode pad
theta_ja_min_pad_K_W|3|//{ja}|1|junction to ambient, standard footprint
vf_V|4|/450/525|0.001|IF 2 A, 25 C
vf_1A_V|4|/370/430|0.001|IF 1 A, 25 C
vf_100mA_V|4|/260/290|0.001|IF 0.1 A, 25 C
vf_10mA_V|4|/200/220|0.001|IF 0.01 A, 25 C
ir_uA|4|/45/200|1|VR 20 V, 25 C
ir_10V_uA|4|/20/80|1|VR 10 V, 25 C
ir_5V_uA|4|/15/50|1|VR 5 V, 25 C
cj_pF|4|/50/60|1|VR 5 V, 1 MHz""",at={'Fig 1. Forward current as a function of forward voltage':0,'Fig 2. Reverse current as a function of reverse voltage':1,'Fig 3. Diode capacitance as a function of reverse voltage':2},
  vf=(5,'Fig 1. Forward current as a function of forward voltage',[125,85,25,-40],1e-3,(lin(0,.5),powers(.1,1e4))),ir=(5,'Fig 2. Reverse current as a function of reverse voltage',[-40,25,85,125],1e3,(lin(0,20),powers(1e-6,1e2))),
  cj=(5,'Fig 3. Diode capacitance as a function of reverse voltage',None),fit=(.1,2),what=f'20 V 2 A Schottky diode in {w}') for k,w,p,js,ja,pk in (
    ('EH','SOD-123F','375','60','330',two('SOD123F (Nexperia)',[2.6,1.6,1.2],2.8,1.2,1.2,'p. 7 "Reflow soldering footprint SOD123F": solder lands 1.2 wide between the 1.6 and 4.0 mm marks; p. 6 body, middles, height the maximum (1.0 to 1.2)')),
    ('EJ','SOD-323F','360','55','350',two('SC-90 (SOD323F, Nexperia)',[1.7,1.25,.8],2.2,.6,.6,'p. 7 "Reflow soldering footprint SOD323F": solder lands 0.60 wide between the 1.60 and 2.80 mm marks; p. 6 body, middles, height the maximum (0.65 to 0.80)')))},
'PMEG6020AELRX':dict(maker='Nexperia',file='C552938',revision='PMEG6020AELR, 1 January 2023',ambient=dict(vf='Tj',ir='Tj',cj='Tamb'),
  package=two('SOD123W (CFP3, Nexperia)',[2.6,1.7,1.1],2.8,1.2,1.2,'p. 9 Fig. 17 "Reflow soldering footprint for CFP3": solder lands 1.2 x 1.2 mm, 2.8 mm between their centres; p. 2 body, nominal, height the maximum (p. 8, 0.9 to 1.1)'),
  rows="""vrrm_V|2|//60|1|reverse voltage, 25 C; the sheet gives no separate repetitive rating
if_avg_A|2|//2|1|20 kHz square wave, duty 0.5, solder point up to 165 C
if_dc_A|2|//2.83|1|DC, solder point at 160 C
ifsm_A|2|//50|1|8.3 ms half sine, Tj 25 C before
pd_W|2|//680|0.001|Tamb 25 C, standard footprint; 1.15 W with 1 cm2 cathode pad
tj_max_C|2|//175|1|junction
theta_K_W|3|//18|1|junction to solder point
theta_ja_K_W|3|//130|1|junction to ambient, 1 cm2 cathode pad
theta_ja_min_pad_K_W|3|//220|1|junction to ambient, standard footprint
vf_V|4|/600/670|0.001|IF 2 A, 25 C
vf_1A_V|4|/545/610|0.001|IF 1 A, 25 C
vf_100mA_V|4|/450/510|0.001|IF 0.1 A, 25 C
vf_125C_V|4|/510/630|0.001|IF 2 A, 125 C
ir_uA|4|/235/700|0.001|VR 60 V, 25 C
ir_40V_uA|4|/50/|0.001|VR 40 V, 25 C
ir_10V_uA|4|/15/|0.001|VR 10 V, 25 C
ir_125C_uA|4|/285/1400|1|VR 60 V, 125 C
cj_pF|4|/220/|1|VR 1 V, 1 MHz
cj_4V_pF|4|/135/|1|VR 4 V, 1 MHz
cj_10V_pF|4|/88/|1|VR 10 V, 1 MHz
trr_ns|4|/9/|1|IF 0.5 A, IR 0.5 A, measured at 0.1 A""",at={'Fig. 4. Forward current as a function of forward voltage':2,'Fig. 5. Reverse current as a function of reverse voltage':3,'Fig. 6. Diode capacitance as a function of reverse voltage':4},
  vf=(5,'Fig. 4. Forward current as a function of forward voltage',[175,150,125,85,25,-40],1,(lin(0,1),powers(1e-4,10))),ir=(5,'Fig. 5. Reverse current as a function of reverse voltage',[-40,25,85,125,150,175],1e6,(lin(0,60),powers(1e-12,1e-2))),
  cj=(5,'Fig. 6. Diode capacitance as a function of reverse voltage',None),fit=(.1,2),what='60 V 2 A low-leakage Schottky diode in SOD-123W'),
'PMEG10010ELR':dict(maker='Nexperia',file='C179426',revision='PMEG10010ELR, 1 January 2023',ambient=dict(vf='Tj',ir='Tj',cj='Tamb'),
  package=two('SOD123W (CFP3, Nexperia)',[2.6,1.7,1.1],2.8,1.2,1.2,'p. 10 Fig. 17 "Reflow soldering footprint for CFP3": solder lands 1.2 x 1.2 mm, 2.8 mm between their centres; p. 2 body, nominal, height the maximum (p. 9, 0.9 to 1.1)'),
  rows="""vrrm_V|2|//100|1|reverse voltage, 25 C; the sheet gives no separate repetitive rating
if_avg_A|2|//1|1|20 kHz square wave, duty 0.5, solder point up to 170 C (ceramic board, ambient up to 135 C)
if_dc_A|2|//1.4|1|DC, solder point at 165 C
ifsm_A|2|//50|1|8.3 ms half sine, Tj 25 C before
pd_W|2|//680|0.001|Tamb 25 C, standard footprint; 1.15 W with 1 cm2 cathode pad
tj_max_C|2|//175|1|junction
theta_K_W|3|//18|1|junction to solder point
theta_ja_K_W|3|//130|1|junction to ambient, 1 cm2 cathode pad
theta_ja_min_pad_K_W|3|//220|1|junction to ambient, standard footprint
v_br_V|5|100//|1|IR 1 mA, 25 C
vf_V|5|/710/770|0.001|IF 1 A, 25 C
vf_0A7_V|5|/675/740|0.001|IF 0.7 A, 25 C
vf_0A5_V|5|/640/710|0.001|IF 0.5 A, 25 C
vf_100mA_V|5|/505/565|0.001|IF 0.1 A, 25 C
vf_125C_V|5|/575/680|0.001|IF 1 A, 125 C
ir_uA|5|/40/150|0.001|VR 100 V, 25 C
ir_60V_uA|5|/12/|0.001|VR 60 V, 25 C
ir_10V_uA|5|/4/|0.001|VR 10 V, 25 C
ir_125C_uA|5|/70/500|1|VR 100 V, 125 C (printed in uA, the 25 C rows in nA)
cj_pF|5|/70/|1|VR 1 V, 1 MHz
cj_4V_pF|5|/42/|1|VR 4 V, 1 MHz
cj_10V_pF|5|/28/|1|VR 10 V, 1 MHz
trr_ns|5|/3.7/|1|IF 0.5 A, IR 1 A, measured at 0.25 A""",at={'Fig. 4. Forward current as a function of forward voltage':1,'Fig. 5. Reverse current as a function of reverse voltage':2,'Fig. 6. Diode capacitance as a function of reverse voltage':3},
  vf=(6,'Fig. 4. Forward current as a function of forward voltage',[175,150,125,85,25,-40],1,(lin(0,1.2),powers(1e-4,10))),ir=(6,'Fig. 5. Reverse current as a function of reverse voltage',[-40,25,85,125,150,175],1e6,(lin(0,100),powers(1e-11,1e-2))),
  cj=(6,'Fig. 6. Diode capacitance as a function of reverse voltage',None),fit=(.1,1),family='Nexperia PMEG10010ELR, Schottky barrier rectifier (planar, integrated guard ring, clip-bonded), low leakage',what='100 V 1 A low-leakage Schottky diode in SOD-123W'),
'B0520LW-7-F':dict(maker='Diodes Incorporated',file='C155367',revision='DS30051 Rev. 18 - 2, October 2022',ambient='TA',
  package=two('SOD123 (Diodes Incorporated)',[2.65,1.55,1.35],3.15,.9,.95,'p. 4 "Suggested Pad Layout": X 0.90, Y 0.95, X1 4.05 over both; body E x D typical, height A the maximum (typical 1.05)'),
  rows="""vrrm_V|2|//20|1|repetitive peak, working peak and DC blocking
if_avg_A|2|//0.5|1|average rectified
ifsm_A|2|//5.5|1|8.3 ms half sine on rated load
pd_W|2|//410|0.001|TA 25 C, 2 oz copper pads of 0.75 x 1 inch
tj_max_C|2|-65//125|1|operating and storage
theta_K_W|2|/244/|1|junction to ambient (note 5); no junction-to-lead value
theta_ja_K_W|2|/244/|1|junction to ambient (note 5)
vf_V|2|//0.385|1|IF 0.5 A, 25 C
vf_100mA_V|2|//0.300|1|IF 0.1 A, 25 C
vf_100C_V|2|//0.330|1|IF 0.5 A, 100 C
vf_100mA_100C_V|2|//0.220|1|IF 0.1 A, 100 C
ir_uA|2|//250|1|VR 20 V, 25 C
ir_10V_uA|2|//75|1|VR 10 V, 25 C
ir_100C_uA|2|//8.0|1000|VR 20 V, 100 C
ir_10V_100C_uA|2|//5.0|1000|VR 10 V, 100 C
cj_pF|2|/170/|1|VR 0 V, 1 MHz""",at={'Fig. 2 Typical Forward Characteristics':1,'Fig. 3 Total Capacitance vs. Reverse Voltage':2},how={'Fig. 2 Typical Forward Characteristics':dict(strokes=.4),'Fig. 3 Total Capacitance vs. Reverse Voltage':dict(ribbons=True)},
  vf=(3,'Fig. 2 Typical Forward Characteristics',[125,100,85,25,-55],1,(lin(0,500),powers(1e-5,1))),vscale=1e-3,ir_why='The sheet has no leakage figure; the limits are table rows.',
  cj=(3,'Fig. 3 Total Capacitance vs. Reverse Voltage',(lin(0,20),powers(1,1000))),fit=(.05,.5),what='20 V 0.5 A Schottky diode in SOD-123 with low forward voltage'),
'MBRS540T3G':dict(file='mbrs540t3',revision='MBRS540T3/D, February, 2026, Rev. 13',package=dict(name='SMC (onsemi CASE 403AC)',body_mm=[7.15,6.25,2.61],pins=KA,lands_mm=TWO(6.5,2.25,3.79),
    loc='case outline 403AC "Recommended soldering footprint": pads 2.25 x 3.79 mm, 8.75 over both; body maxima'),
  rows="""vrrm_V|2|//40|1|repetitive peak, working peak and DC blocking
if_avg_A|2|//5|1|average, at rated VR, TC 105 C
ifrm_A|2|//10|1|at rated VR, 20 kHz square wave, TC 80 C
ifsm_A|2|//190|1|60 Hz half wave on rated load
tj_max_C|2|-65//150|1|operating junction
theta_K_W|2|/12/|1|junction to lead, minimum pad
theta_ja_K_W|2|/64/|1|junction to ambient, 700 mm2 of 2 oz copper
theta_ja_min_pad_K_W|2|/111/|1|junction to ambient, minimum pad
vf_V|2|//0.50|1|IF 5.0 A, 25 C
ir_uA|2|//0.3|1000|VR 40 V, 25 C
ir_100C_uA|2|//15|1000|VR 40 V, 100 C""",at={'Figure 1. Typical Forward Voltage':0,'Figure 3. Typical Reverse Current':2,'Figure 7. Capacitance':0},
  vf=(3,'Figure 1. Typical Forward Voltage',[125,100,25,-40,-55],1,None),ir=(3,'Figure 3. Typical Reverse Current',[-55,25,100,125],1e6,(lin(0,40),powers(1e-10,.1))),
  cj=(4,'Figure 7. Capacitance',(lin(0,40),log(100,1000))),fit=(.5,5),what='40 V 5 A Schottky rectifier in SMC'),
**{f'SS3{n}':dict(maker='MDD (Microdiode)',file='C15874',revision='SS32 THRU SS3200, Rev:2024A5',
  package=two('SMA (DO-214AC, MDD)',[4.5,2.8,2.45],3.93,1.52,1.68,'p. 3 "Suggested Pad Layout": B 1.52, A 1.68, C 3.93 between centres, E 5.45 over both; p. 1 body 3.80-4.50 x 2.30-2.80 x 1.85-2.45 mm, maxima',note=CATHODE1),
  rows=f"""vrrm_V|1|//{v}|1|repetitive peak and DC blocking
if_avg_A|1|//3.0|1|average forward rectified, lead temperature up to 100 C (Fig. 1)
ifsm_A|1|//80|1|8.3 ms half sine on rated load
theta_K_W|1|/70/|1|junction to ambient, 5.0 x 5.0 mm copper pads; no junction-to-lead value
theta_ja_K_W|1|/70/|1|junction to ambient, 5.0 x 5.0 mm copper pads
tj_max_C|1|-55//125|1|operating
vf_V|1|//{a}|1|IF 3.0 A, 25 C
ir_uA|1|//{b}|1000|VR {v} V, 25 C
ir_125C_uA|1|//{c}|1000|VR {v} V, 125 C
cj_pF|1|/{cj}/|1|VR 4.0 V, 1 MHz""",at={'Fig.3 Typical Forward Characteristic':2,'Fig.2 Typical Reverse Characteristics':1,'Fig.4 Typical Junction Capacitance':3},
  how={k:dict(dashes=True) for k in ('Fig.3 Typical Forward Characteristic','Fig.2 Typical Reverse Characteristics','Fig.4 Typical Junction Capacitance')},
  vf=(2,'Fig.3 Typical Forward Characteristic',[25 if k==place else None for k in range(4)],1,None),ir=(2,'Fig.2 Typical Reverse Characteristics',[None,25,None,75,None,100] if v<80 else [25,None,75,None,100,None],1,(lin(0,100),powers(1,1e4))),percent=True,
  cj=(2,'Fig.4 Typical Junction Capacitance',None),cj_place=1 if v<60 else 0,fit=(.3,3),
  notes=['The forward figure draws 25 C only.'],
  what=f'{v} V 3 A Schottky diode in SMA') for n,v,a,b,c,cj,place in (('2',20,'0.55','0.5','5',250,0),('3',30,'0.55','0.5','5',250,0),('5',50,'0.70','0.5','5',180,0),('6',60,'0.70','0.5','5',180,1),
    ('8',80,'0.85','0.3','3.0',180,2),('10',100,'0.85','0.3','3.0',180,2),('150',150,'0.85','0.3','3.0',180,3),('200',200,'0.95','0.3','3.0',180,3))},
**{f'SS3{n}C':dict(maker='MDD (Microdiode)',file='C13763',revision='SS32C THRU SS3200C, Rev:2025A4',
  package=two('SMC (DO-214AB, MDD)',[7.1,6.25,2.65],7.9,4.1,4.3,'p. 3 "Suggested Pad Layout": B 4.1, A 4.3, C 7.9 between centres, E 12 over both; p. 1 body 6.50-7.10 x 5.60-6.25 x 2.00-2.65 mm, maxima',note=CATHODE1),
  rows=f"""vrrm_V|1|//{v}|1|repetitive peak and DC blocking
if_avg_A|1|//3.0|1|average forward rectified; Fig. 1 holds 3.0 A to a case temperature of 100 C
ifsm_A|1|//80|1|8.3 ms half sine on rated load
theta_K_W|1|/50/|1|junction to ambient, 5.0 x 5.0 cm copper pads; no junction-to-lead value
theta_ja_K_W|1|/50/|1|junction to ambient, 5.0 x 5.0 cm copper pads
tj_max_C|1|-55//150|1|operating
vf_V|1|//{a}|1|IF 3.0 A, 25 C
ir_uA|1|//{b}|1000|VR {v} V, 25 C
ir_100C_uA|1|//{c}|1000|VR {v} V, 100 C
cj_pF|1|/{cj}/|1|VR 4.0 V, 1 MHz""",at={'Fig.3 Typical Forward Characteristic':2,'Fig.2 Typical Reverse Characteristics':1,'Fig.4 Typical Junction Capacitance':3},
  how={k:dict(dashes=True) for k in ('Fig.3 Typical Forward Characteristic','Fig.2 Typical Reverse Characteristics','Fig.4 Typical Junction Capacitance')},
  vf=(2,'Fig.3 Typical Forward Characteristic',[25 if k==place else None for k in range(4)],1,None),ir=(2,'Fig.2 Typical Reverse Characteristics',[None,25,None,75,None,100] if v<80 else [25,None,75,None,100,None],1,(lin(0,100),powers(1,1e4))),percent=True,
  cj=(2,'Fig.4 Typical Junction Capacitance',None),cj_place=1 if v<=60 else 0,fit=(.3,3),
  notes=['The forward figure draws 25 C only, in four groups: SS32C/SS34C, SS36C, SS38C/SS310C and SS3150C/SS3200C. Its legend does not name SS35C, which has no record.','The table cells are merged: VF 0.55 V covers SS32C to SS34C, 0.70 V SS35C and SS36C, 0.85 V SS38C and SS310C, 0.95 V SS3150C and SS3200C; leakage and capacitance split between SS36C and SS38C. The SMA sheet (SS32 to SS3200) groups the high voltages differently.'],
  family='MDD SS32C to SS3200C, Schottky barrier rectifier (metal silicon junction, majority carrier)',what=f'{v} V 3 A Schottky diode in SMC') for n,v,a,b,c,cj,place in (('2',20,'0.55','0.5','5.0',450,0),('3',30,'0.55','0.5','5.0',450,0),('4',40,'0.55','0.5','5.0',450,0),('6',60,'0.70','0.5','5.0',450,1),
    ('8',80,'0.85','0.3','3.0',350,2),('10',100,'0.85','0.3','3.0',350,2),('150',150,'0.95','0.3','3.0',350,3),('200',200,'0.95','0.3','3.0',350,3))},
'1N4448W':dict(maker='JSCJ',file='C8601',revision='C,Jul,2012',ambient='Ta',package=dict(name='SOD-123 (JSCJ)',body_mm=[2.69,1.6,1.35],loc='the sheet draws the package without dimensions: the body is that of the Star Sea SOD-123 (LCSC C89640, p. 1), middles, height the maximum (0.94 to 1.35)',pins=KA,note='The sheet gives no land pattern. '+CATHODE1),
  rows="""vrrm_V|1|//75|1|repetitive peak and DC blocking
if_avg_A|1|//250|0.001|average rectified
ifsm_A|1|//4.0|1|1 us
ifsm_1s_A|1|//1.5|1|1 s
pd_W|1|//500|0.001|
theta_K_W|1|//250|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|1|//250|1|junction to ambient
tj_max_C|1|-55//150|1|operating and storage
vf_V|1|//1.0|1|IF 100 mA, 25 C
vf_5mA_V|1|0.62//0.72|1|IF 5 mA, 25 C
vf_10mA_V|1|//0.855|1|IF 10 mA, 25 C
vf_150mA_V|1|//1.25|1|IF 150 mA, 25 C
ir_uA|1|//2.5|1|VR 75 V, 25 C
ir_20V_uA|1|//25|0.001|VR 20 V, 25 C
cj_pF|1|//4|1|VR 0 V, 1 MHz
trr_ns|1|//4|1|IF = IR = 10 mA, to 0.1 IR, 100 ohm""",at={'Forward Characteristics':0,'Reverse Characteristics':1,'Capacitance Characteristics':2},
  vf=(2,'Forward Characteristics',[100,25],1e-3,None),ir=(2,'Reverse Characteristics',[25,100],1e-3,None),cj=(2,'Capacitance Characteristics',None),fit=(.02,.2),what='75 V 250 mA switching diode in SOD-123'),
'SM4007PL':dict(maker='MDD (Microdiode)',file='C64898',revision='SM4001PL THRU SM4007PL, Rev:2025A4',
  package=two('SOD-123FL (MDD)',[2.75,1.8,1.35],3.2,1.2,1.2,'p. 3 "Suggested Pad Layout": A 1.2, B 1.2, C 3.2 between centres, E 4.4 over both; p. 1 body, middles, height the maximum (0.90 to 1.35)',note=CATHODE1),
  rows="""vrrm_V|1|//1000|1|repetitive peak and DC blocking
if_avg_A|1|//1.0|1|average forward rectified, 60 Hz half wave, lead temperature as in the derating figure (1 A to 125 C)
ifsm_A|1|//25|1|8.3 ms half sine on rated load
theta_K_W|1|/180/|1|junction to ambient, 9.5 mm lead length as printed; no junction-to-lead value
theta_ja_K_W|1|/180/|1|junction to ambient, 9.5 mm lead length as printed
tj_max_C|1|-55//150|1|operating
vf_V|1|//1.1|1|IF 1.0 A, 25 C
ir_uA|1|//10|1|VR 1000 V, 25 C
ir_125C_uA|1|//50|1|VR 1000 V, 125 C
cj_pF|1|/4/|1|VR 4.0 V, 1 MHz""",at={'Fig.3 Typical Forward Characteristic':2,'Fig.2 Typical Instaneous Reverse Characteristics':1,'Fig.4 Typical Junction Capacitance':3},
  how={k:dict(dashes=True) for k in ('Fig.3 Typical Forward Characteristic','Fig.2 Typical Instaneous Reverse Characteristics','Fig.4 Typical Junction Capacitance')},
  vf=(2,'Fig.3 Typical Forward Characteristic',[150,100,25],1,None),ir=(2,'Fig.2 Typical Instaneous Reverse Characteristics',[25,75,125,150],1,None),cj=(2,'Fig.4 Typical Junction Capacitance',None),fit=(.1,1),
  notes=['Standard-recovery part: no recovery time is published. Do not use it as a switching rectifier.','The leakage figure ends at 800 V.','The surge figure starts at 30 A for one cycle; the table says 25 A. The table is kept.'],what='1000 V 1 A rectifier in SOD-123FL'),
})
NX = {      # Nexperia packages: body in the middle of the outline's limits, its height the maximum, solder lands of the reflow footprint; both drawings viewed
'SOD-128':two('SOD-128 (CFP5, Nexperia)',[3.8,2.5,1.1],4.4,1.4,2.1,'package outline: body 3.6-4.0 x 2.3-2.7 x 0.9-1.1 mm, middles, height the maximum; reflow footprint: solder lands 1.4 x 2.1 mm, centres 4.4 mm apart'),
'SOD-123W':two('SOD-123W (CFP3, Nexperia)',[2.6,1.7,1.1],2.8,1.2,1.2,'package outline: body 2.4-2.8 x 1.5-1.9 x 0.9-1.1 mm, middles, height the maximum; reflow footprint: solder lands 1.2 x 1.2 mm, centres 2.8 mm apart'),
'SOD-123F':two('SOD-123F (Nexperia)',[2.6,1.6,1.2],2.8,1.2,1.2,'package outline: body 2.5-2.7 x 1.5-1.7 x 1.0-1.2 mm, middles, height the maximum; reflow footprint: solder lands 1.2 x 1.2 mm, centres 2.8 mm apart'),
'SOD-323F':two('SOD-323F (SC-90, Nexperia)',[1.7,1.25,.8],2.2,.6,.6,'package outline: body middles, height the maximum (0.65-0.80 mm); reflow footprint: solder lands 0.6 x 0.6 mm, centres 2.2 mm apart'),
'SOD-323':two('SOD-323 (SC-76, Nexperia)',[1.7,1.25,1.1],2.2,.6,.6,'package outline: body 1.6-1.8 x 1.15-1.35 x 0.8-1.1 mm, middles, height the maximum; reflow footprint: solder lands 0.6 x 0.6 mm, centres 2.2 mm apart'),
'SOD-123':two('SOD-123 (Nexperia)',[2.675,1.6,1.3],3.27,.91,1.22,'package outline: body 2.55-2.80 x 1.5-1.7 x 1.0-1.3 mm, middles, height the maximum; reflow footprint: Cu pads 0.91 x 1.22 mm, centres 3.27 mm apart'),
'DSN1006U-2':dict(name='DSN1006U-2 (SOD995, Nexperia)',body_mm=[1.0,.6,.3],pins=KA,lands_mm=[[1,-.37,0,.47,.6],[2,.3,0,.6,.6]],
    loc='package outline: body 0.95-1.05 x 0.55-0.65 x 0.24-0.30 mm, middles, height the maximum; reflow footprint: solder lands 0.47 x 0.6 mm (pin 1) and 0.6 x 0.6 mm (pin 2), centres 0.37 and 0.3 mm from the middle'),
'DSN1006-2':two('DSN1006-2 (SOD993, Nexperia)',[1.0,.6,.3],.65,.35,.6,'package outline: body 0.95-1.05 x 0.55-0.65 x 0.24-0.30 mm, middles, height the maximum; reflow footprint: solder lands 0.35 x 0.6 mm, centres 0.65 mm apart'),
'DFN1006D-2':two('DFN1006D-2 (SOD882D, Nexperia)',[1.0,.6,.4],.8,.5,.7,'package outline: body 0.95-1.05 x 0.55-0.65 mm, middles, height 0.4 mm maximum; reflow footprint: solder lands 1.3 mm over both, 0.3 mm gap, 0.7 mm wide'),
'DFN1006-2':two('DFN1006-2 (SOD882, Nexperia)',[.985,.585,.5],.7,.4,.7,'package outline: body 0.95-1.02 x 0.55-0.62 x 0.46-0.50 mm, middles, height the maximum; reflow footprint: solder lands 0.4 x 0.7 mm, centres 0.7 mm apart'),
'DO-34':dict(name='DO-34 (SOD68) axial, Nexperia',body_mm=[3.04,1.6,1.6],pins=KA,loc='package outline: glass body at most 3.04 mm long and 1.6 mm in diameter',note='Leads at most 0.55 mm in diameter, at least 25.4 mm each side.'),
}
def nx3(kind,*pins):
    body,lands,loc = {'SOT-23':([2.9,1.3,1.1],[[1,-.95,1.,.6,.7],[2,.95,1.,.6,.7],[3,0,-1.,.6,.7]],'package outline: body 2.8-3.0 x 1.2-1.4 x 0.9-1.1 mm, middles, height the maximum; reflow footprint: solder lands 0.6 x 0.7 mm, 1.9 mm between pins 1 and 2, rows 2 mm apart'),
        'SOT-323':([2.0,1.25,1.1],[[1,-.65,.925,.6,.55],[2,.65,.925,.6,.55],[3,0,-.925,.6,.55]],'package outline: body 1.8-2.2 x 1.15-1.35 x 0.8-1.1 mm, middles, height the maximum; reflow footprint: solder lands 0.6 x 0.55 mm, 1.3 mm between pins 1 and 2, rows 1.85 mm apart')}[kind]
    return dict(name=f'{kind} (Nexperia)',body_mm=body,pins=dict(zip('123',pins)),lands_mm=lands,loc=loc,
        note='Top view, y down, origin at the pattern centre.'+('' if 'not connected' in pins else ' Two diodes: every rating and curve in this record is for one of them unless its condition says otherwise.'))
SINGLE,SERIES,CATHODES,ANODES = ('A (anode)','not connected','K (cathode)'),('A1 (anode of diode 1)','K2 (cathode of diode 2)','K1 A2 (cathode of diode 1, anode of diode 2)'),('A1 (anode 1)','A2 (anode 2)','K (common cathode)'),('K1 (cathode 1)','K2 (cathode 2)','A (common anode)')
def nexperia(mpn,file,package,what=None,technology='Schottky',part=None,rows='',**k):
    """A sheet in Nexperia's template: tables and figures are read by diode_tables.nexperia; rows given here replace a row read (key|page|//||: drop it)."""
    ask = {**({'part':part} if part else {}),**k.pop('ask',{})}
    case = package if isinstance(package,str) else package['name'].split()[0]
    return {mpn:dict(maker='Nexperia',file=file,template='nexperia',auto=True,ask=ask,rows=rows,package=NX[package] if isinstance(package,str) else package,
        what=what or f'{technology} rectifier in {case}',technology=technology,**k)}
for _d in (
    nexperia('PMEG3030EP,115','C255587','SOD-128'),nexperia('PMEG6030EVPX','C489223','SOD-128'),nexperia('PMEG2010ER,115','C82288','SOD-123W'),
    nexperia('PMEG3015EJ','C32798641','SOD-323F'),nexperia('PMEG4010CEJ,115','C50704','SOD-323F',part='PMEG4010CEJ'),
    nexperia('PMEG3030BEP,115','C455073','SOD-128',rows='ir_10V_uA|4|//||',read={'ir_10V_uA':('ir_vs_vr',10,'VR 10 V, 25 C; read off the typical curve, the table prints 9 mA')},
        doubts=[dict(kind='document',keys=['ir_10V_uA','ir_vs_vr'],says='Table 7 prints 9 mA typical leakage at 10 V, 25 C, between 6 uA at 5 V and 55 uA at 30 V in the same table; the typical curve reads 9.9 uA there. The unit is taken for a misprint of uA.',used='the value of the curve; the printed 9 mA is in no param')]),
    nexperia('PMEG6050ELPX','C46642913','SOD-128'),nexperia('PMEG6045ETPX','C552943','SOD-128'),nexperia('PMEG6030ELP-QX','C5709691','SOD-128'),nexperia('PMEG10030ELP-QX','C6736535','SOD-128'),
    nexperia('PMEG4020ER,115','C255588','SOD-123W'),nexperia('PMEG4020ETR,115','C552913','SOD-123W'),nexperia('PMEG10020AELRX','C552793','SOD-123W'),
    nexperia('PMEG1030EJ,115','C133633','SOD-323F',part='PMEG1030EJ'),nexperia('PMEG6010CEJ,115','C406049','SOD-323F',part='PMEG6010CEJ'),
    nexperia('PMEG2020AEA,115','C389354','SOD-323'),nexperia('PMEG4005AEA,115','C426867','SOD-323'),nexperia('PMEG1020EA,115','C426863','SOD-323',vscale=1e-3),
    nexperia('PMEG2010EA,115','C193668','SOD-323',rows='''theta_ja_min_pad_K_W|2|//220|1|junction to ambient, FR4 board, 10 x 10 mm copper
theta_ja_K_W|2|//180|1|junction to ambient, FR4 board, 40 x 40 mm copper
theta_K_W|2|//180|1|junction to ambient, FR4 board, 40 x 40 mm copper; no junction-to-lead value'''),
    nexperia('PMEG3010AESAYL','C552857','DSN1006U-2'),nexperia('PMEG4010ESBYL','C478156','DSN1006-2'),nexperia('PMEG2010BELD,315','C552820','DFN1006D-2'),nexperia('PMEG3005EL,315','C282565','DFN1006-2'),
    nexperia('BAS16H,115','C130413','SOD-123F','switching diode in SOD-123F','switching diode'),nexperia('BAS16J,115','C282360','SOD-323F','switching diode in SOD-323F','switching diode'),
    nexperia('BAS16GWX','C179340','SOD-123','switching diode in SOD-123','switching diode',rows='vfr_V|5|//1.75|1|peak forward recovery, IF 10 mA, tr 20 ns'),
    nexperia('BAT54H,115','C426769','SOD-123F','Schottky diode in SOD-123F'),nexperia('RB751V40,115','C553814','SOD-323','Schottky diode in SOD-323'),
    nexperia('BAT760,115','C117941','SOD-323',rows='''theta_ja_min_pad_K_W|2|//220|1|junction to ambient, FR4 board, 10 x 10 mm copper
theta_ja_K_W|2|//180|1|junction to ambient, FR4 board, 40 x 40 mm copper
theta_K_W|2|//180|1|junction to ambient, FR4 board, 40 x 40 mm copper; no junction-to-lead value'''),
    nexperia('BAT86,133','C549297','DO-34','Schottky diode in DO-34'),
    nexperia('BAV99,215','C2500',nx3('SOT-23',*SERIES),'series pair of switching diodes in SOT-23','switching diode',rows='''if_avg_A|3|//215|0.001|forward current, one diode loaded; no average rating is given
if_both_A|3|//125|0.001|forward current, both diodes loaded'''),
    nexperia('BAT54C,215','C37704',nx3('SOT-23',*CATHODES),'common-cathode pair of Schottky diodes in SOT-23',part='BAT54C'),nexperia('BAT54S,215','C47546',nx3('SOT-23',*SERIES),'series pair of Schottky diodes in SOT-23'),
):
    assert not set(_d)&set(SHEETS),_d
    SHEETS.update(_d)

def series(parts,**k):
    """One SHEETS entry per part of a shared sheet: parts {mpn: {the part's own columns and SHEETS fields}}, k: what they share."""
    for mpn,own in parts.items():
        assert mpn not in SHEETS,mpn
        SHEETS[mpn] = {'auto':True,**k,**own,'columns':own}
# Diodes Incorporated
DI = 'Diodes Incorporated'
SMA_DI = two('SMA (DO-214AC, Diodes Incorporated)',[4.3,2.605,2.4],4.,2.5,1.7,'package outline SMA: B 4.00-4.60, A 2.29-2.92, J 1.96-2.40 mm, middles, height the maximum; suggested pad layout SMA: C 4.00, X 2.50, Y 1.70, G 1.50, X1 6.50 mm',note=CATHODE1)
SMA_DI2 = {**SMA_DI,'body_mm':[4.3,2.605,2.3],'loc':SMA_DI['loc'].replace('1.96-2.40','2.01-2.30')}
SMB_DI = two('SMB (DO-214AA, Diodes Incorporated)',[4.315,3.62,2.5],4.3,2.5,2.3,'package outline SMB: length 4.06-4.57, width 3.30-3.94, height 2.00-2.50 mm, middles, height the maximum; suggested pad layout SMB: centres 4.30, pads 2.50 x 2.30, gap 1.80, 6.80 mm over both',note=CATHODE1)
def met(amps,hot,where):
    """Two lines of the figure that run together and part again: the file draws each line in pieces, one line after the other, which says how they go on."""
    return dict(crossing=(amps,25,hot),remarks=dict.fromkeys(('vf_vs_if',f'vf_vs_if_{hot}C'),
        f'The lines of 25 C and {hot} C run together between {where} and cross there: the figure draws each line in pieces, one line after the other, and so the one that starts as 25 C ends at the higher voltage.'))
def di_grades(form,volts,low,high,amps,tt,surge,theta,tmin,leak,hot,ct,**k):
    """A B1xx/B2xx/B3xx sheet: the grades up to 40 V share one set of figures (low), the others another (high)."""
    k['rows'] = f"""vrrm_V|2|//{{vr}}|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//{amps}.0|1|average rectified output, 60 Hz half wave, resistive or inductive load{tt}
ifsm_A|2|//{surge}|1|8.3 ms single half sine wave superimposed on rated load
theta_K_W|2|/{theta[0]}/|1|junction to {theta[1]}
tj_max_C|2|-{tmin}//150|1|operating
vf_V|2|/{{vft}}/{{vfm}}|1|IF {amps}.0 A, 25 C
ir_uA|2|//{leak}|1|rated VR, 25 C
ir_100C_uA|2|//{hot}|1000|rated VR, 100 C
cj_pF|2|{ct}, 1 MHz
""".replace('|1000|1|','|1000|')+k.get('rows','')
    case = k['package']['name'][:3]
    series({form.format(f'{v//10}0'):dict(vr=v,**{'vft':''}|(low if v<=40 else high)) for v in volts},maker=DI,fit=(amps/10,amps),what=f'{{vr}} V {amps} A Schottky rectifier in {case}',**k)
for _form,_pkg in (('B1{}-13-F',SMA_DI),('B1{}B-13-F',SMB_DI)):
    di_grades(_form,(20,30,40,50,60),dict(vfm='0.5',vf=(2,'Figure 1',[150,125,100,85,25,-55],1,None),**met(3.1,85,'2.4 and 3.4 A'),ir=(3,'Figure 3',[25,85,100,125,150],1,None)),
        dict(vfm='0.7',vf=(2,'Figure 2',[150,125,75,25,-25],1,None),ir=(3,'Figure 4',[25,75,125,150],1,None)),1,', terminal 130 C',30,(20,'terminal, PC board with 5.0 mm2 copper pads, 0.013 mm thick'),65,'0.5|1000',10,'/110/|1|VR 4 V',
        file='C24784',revision='DS13002 Rev. 20-2, April 2023',package=_pkg,family='Diodes Incorporated B120-B160, Schottky barrier rectifier',ambient=dict(vf='TA',ir='TA',cj='TJ'),
        cj=(3,(200,380),(('log!',.1,100),('log!',10,1000))),labels={(200,380):'Figure 5','Figure 1':'Figure 1 Typical Forward Characteristics','Figure 2':'Figure 2 Typical Forward Characteristics','Figure 3':'Figure 3 Typical Reverse Characteristics','Figure 4':'Figure 4 Typical Reverse Characteristics'})
di_grades('B3{}B-13-F',(20,30,40,50,60),dict(vfm='0.50',vf=(2,'Figure 1',[125,75,25,-25],1,None),ir=(3,'Figure 3',[-25,25,75,125],1,None)),
    dict(vfm='0.70',vf=(2,'Figure 2',[125,25],1,(('linear!',0,1),('log!',.01,10))),ir=(3,'Figure 4',[25,70,125],1,None)),3,', terminal 100 C',100,(25,'terminal, glass epoxy board with 2x3 mm copper pad'),55,'0.5|1000',20,'//200|1|VR 4 V',
    file='C134449',revision='DS30924 Rev. 10-2, April 2013',package=SMB_DI,family='Diodes Incorporated B320B-B360B, Schottky barrier rectifier',ambient=dict(vf='TA',ir='TA',cj='T'),
    rows='theta_ja_K_W|2|/95/|1|junction to ambient, glass epoxy board with 2x3 mm copper pad\n',
    cj=(3,'Figure 5',None),eye={'Figure 5':(('log','log',(.1,100,1,1000)),[[(0.102,338),(0.127,338),(0.198,338),(0.254,342),(0.325,345),(0.506,346),(0.631,344),(0.832,336),(1.07,327),(1.33,309),(1.66,289),(2.07,267),(2.58,243),(3.22,219),(4.12,197),(5.14,180),(6.59,161),(8.22,148),(10.3,138),(12.8,128),(16.0,119),(19.9,111),(24.8,104),(30.9,98.2),(38.6,91.3),(40.8,90.4)]])},labels={'Figure 5':'Figure 5 Total Capacitance vs. Reverse Voltage','Figure 1':'Figure 1 Typical Forward Characteristics','Figure 2':'Figure 2 Typical Forward Characteristics','Figure 3':'Figure 3 Typical Reverse Characteristics','Figure 4':'Figure 4 Typical Reverse Characteristics'})
for _form,_pkg,_theta in (('B2{}A-13-F',SMA_DI2,25),('B2{}-13-F',SMB_DI,20)):
    di_grades(_form,(20,30,40,50,60),dict(vfm='0.50',vf_place=(2,0)),dict(vfm='0.70',vf_place=(2,1)),2,'',50,(_theta,'lead; the sheet names no mounting'),65,'0.5|1000',20,'//200|1|VR 40 V',
        file='C12889',revision='DS13004 Rev. 22-2, July 2015',package=_pkg,family='Diodes Incorporated B220-B260, Schottky barrier rectifier',ambient='TJ',vf=(3,'Fig. 1',[25],1,(('linear!',0,1),('log!',.01,10))),percent=True,
        ir=(3,(450,150),[25,75,100],1e3,(('linear!',0,140),('log!',.001,100))),cj=(3,'Fig. 3',(('log!',.1,100),('log!',10,1000))),labels={'Fig. 1':'Fig. 1 Typical Forward Characteristics',(450,150):'Fig. 2 Typical Reverse Characteristics','Fig. 3':'Fig. 3 Total Capacitance vs. Reverse Voltage'})
series({f'B2{v}-13-F':dict(vr=v) for v in (70,80,90,100)},maker=DI,file='C110479',revision='DS30021 Rev. 13-2, October 2023',package=SMB_DI,family='Diodes Incorporated B270-B2100, high-voltage Schottky barrier rectifier',ambient='TJ',fit=(.2,2),
    what='{vr} V 2 A Schottky rectifier in SMB',rows="""vrrm_V|2|//{vr}|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//2.0|1|average rectified output, 60 Hz half wave, resistive or inductive load, terminal 125 C
ifsm_A|2|//50|1|8.3 ms single half sine wave superimposed on rated load
theta_K_W|2|/15/|1|junction to terminal, terminals kept at ambient temperature
tj_max_C|2|-65//150|1|operating
vf_V|2|//0.79|1|IF 2.0 A, 25 C
vf_100C_V|2|//0.69|1|IF 2.0 A, 100 C
ir_uA|2|//7.0|1|rated VR, 25 C
ir_100C_uA|2|//2.0|1000|rated VR, 100 C
cj_pF|2|/75/|1|VR 4 V, 1 MHz""",cut=6.2,remarks=dict(vf_vs_if='Ends at 6.2 A: above, the line of the figure turns level and then down while the voltage rises, which is not the diode.'),
    ir_line={25:[(.3,4.083e-5),(1,4.187e-5),(2,4.367e-5),(5,4.899e-5),(7.5,5.389e-5),(10,5.928e-5),(12.5,6.412e-5),(15,6.994e-5),(17.5,7.46e-5),(22,7.957e-5),(25,8.346e-5),(30,8.827e-5),(42,1.013e-4),(50,1.086e-4),(58,1.165e-4),(65,1.232e-4),(70,1.289e-4),(78,1.402e-4),
        (83,1.479e-4),(88,1.599e-4),(90,1.654e-4),(94,1.716e-4),(96,1.754e-4),(98,1.82e-4),(99,1.856e-4),(100,1.895e-4)]},
    vf=(3,'Fig. 1',[25],1,(('linear!',0,1),('log!',.01,10))),ir=(3,(450,150),[25,100,125],1e3,(('linear!',0,100),('log!',1e-5,100))),cj=(3,'Fig. 3',(('log!',.1,100),('log!',10,1000))),
    labels={'Fig. 1':'Fig. 1 Typical Forward Characteristics',(450,150):'Fig. 2 Typical Reverse Characteristics','Fig. 3':'Fig. 3 Total Capacitance vs. Reverse Voltage'})
# Diodes Incorporated, one part a sheet
DI_123 = two('SOD-123 (Diodes Incorporated)',[2.65,1.55,1.35],3.15,.9,.95,'package outline SOD123: E 2.65, D 1.55 mm typical, height A 1.35 mm maximum (typical 1.05); suggested pad layout SOD123: X 0.900, Y 0.950, X1 4.050 mm over both',note=CATHODE1)
DI_P123 = dict(name='PowerDI123 (Diodes Incorporated)',body_mm=[2.8,1.78,1.],pins={'1':'K (cathode, large tab)','2':'A (anode)'},lands_mm=[[1,.85,0,2.4,1.5],[2,-1.525,0,1.05,1.5]],
    loc='package outline PowerDI123: E1 2.80, D 1.78 mm typical, height A 1.00 mm maximum (typical 0.98); suggested pad layout PowerDI123: X 1.05, X1 2.40, G 0.65, X2 4.10, Y and Y1 1.50 mm',note='Origin at the middle of the 4.10 mm the pads span; the large pad is the cathode tab. Pin numbers assigned here.')
DI_P5 = dict(name='PowerDI5 (Diodes Incorporated)',body_mm=[5.37,3.966,1.15],pins={'1':'A (anode, left lead)','2':'A (anode, right lead)','3':'K (cathode, bottom-side heat sink)'},
    lands_mm=[[3,0,-1.126,3.36,4.86],[1,-.92,2.856,1.39,1.4],[2,.92,2.856,1.39,1.4]],loc='package outline PowerDI5: E1 5.37, D 3.966 mm typical, height A 1.15 mm maximum (typical 1.10); suggested pad layout PowerDI5: large pad 3.360 x 4.860, two small pads 1.390 x 1.400 at 1.840 pitch, gap 0.852 mm',
    note='Origin at the middle of the 7.112 mm the pads span; small pads taken as centred on the large one, as drawn. Pin numbers assigned here; the anode leads are joined on the board.')
SMC_DI = two('SMC (DO-214AB, Diodes Incorporated)',[6.855,5.905,2.5],6.9,2.5,3.3,'package outline SMC: B 6.60-7.11, A 5.59-6.22, J 2.00-2.50 mm, middles, height the maximum; suggested pad layout SMC: C 6.90, X 2.50, Y 3.30, G 4.40, X1 9.40 mm',note=CATHODE1)
def di(mpn,file,revision,package,rows,**k):
    series({mpn:{}},maker=DI,file=file,revision=revision,package=package,rows=rows,labels={k[x][1]:k[x][1]+' '+t for x,t in (('vf','Typical Forward Characteristics'),('ir','Typical Reverse Characteristics'),('cj','Total Capacitance vs. Reverse Voltage'))},**k)
LIN = lambda a,b:('linear!',a,b)
LOG = lambda a,b:('log!',a,b)
di('B140HW-7','C134429','DS30670 Rev. 12-2, April 2023',DI_123,"""vrrm_V|2|//40|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//1.0|1|average forward, 60 Hz half wave; derated from 55 C ambient in Fig. 5
ifsm_A|2|//16|1|8.3 ms single half sine wave superimposed on rated load
pd_W|2|/500/|0.001|1 inch square 2 oz copper pad
theta_K_W|2|/250/|1|junction to ambient, 1 inch square 2 oz copper pad; no junction-to-lead value
theta_ja_K_W|2|/250/|1|junction to ambient, 1 inch square 2 oz copper pad
tj_max_C|2|-65//150|1|operating
v_br_V|2|40//|1|IR 40 uA
vf_V|2|/0.52/0.55|1|IF 1 A, 25 C
vf_100C_V|2|/0.48/0.51|1|IF 1 A, 100 C
ir_5V_uA|2|//10|1|VR 5 V, 25 C
ir_uA|2|//40|1|VR 40 V, 25 C
ir_100C_uA|2|/0.2/5|1000|VR 40 V, 100 C""",family='Diodes Incorporated B140HW, Schottky barrier rectifier',what='40 V 1 A Schottky rectifier in SOD-123',fit=(.1,1),ambient=dict(vf='T',ir='T',cj='TJ'),vscale=1e-3,
    vf=(3,'Fig.1',[150,125,100,85,75,25,-55],1,None),ir=(3,'Fig.2',[25,75,85,100,125,150],1,None),cj=(3,'Fig. 4',(LOG(.1,100),LOG(10,1000))))
di('MBR180S1-7','C526660','DS37775 Rev. 3-2, July 2022',DI_123,"""vrrm_V|2|//80|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//1.0|1|average rectified output, 60 Hz half wave
ifsm_A|2|//24|1|8.3 ms single half sine wave superimposed on rated load
theta_K_W|2|/95/|1|junction to case, FR-4, 2 oz copper, minimum recommended pads
theta_ja_K_W|2|/275/|1|junction to ambient, FR-4, 2 oz copper, minimum recommended pads
tj_max_C|2|-55//175|1|operating
v_br_V|2|80//|1|IR 1.0 mA
vf_V|2|/0.74/0.80|1|IF 1.0 A, 25 C
vf_125C_V|2|/0.59/|1|IF 1.0 A, 125 C
ir_uA|2|/0.6/5|1|VR 80 V, 25 C
ir_125C_uA|2|/400/|1|VR 80 V, 125 C
cj_pF|2|/20/|1|VR 5 V, 1 MHz""",family='Diodes Incorporated MBR180S1, Schottky barrier rectifier',what='80 V 1 A Schottky rectifier in SOD-123',fit=(.1,1),ambient='T',vscale=1e-3,
    vf=(3,'Figure 1',[175,150,125,85,25,-55],1,None),ir=(3,'Figure 2',[-55,25,85,125,150,175],1,None),cj=(3,'Figure 3',(LIN(0,40),LOG(10,100))))
PDS_POLYIMIDE = 'polyimide board, 2 oz copper, cathode pad 9.4 x 7.2 mm, anode pad 2.7 x 1.6 mm'
di('PDS5100H-13','C141284','DS30471 Rev. 25-2, January 2017',DI_P5,f"""vrrm_V|2|//100|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//5|1|average rectified output, 60 Hz half wave
ifsm_A|2|//250|1|8.3 ms single half sine wave superimposed on rated load
pd_W|2|/2.5/|1|{PDS_POLYIMIDE}
theta_K_W|2|//5|1|junction to case, polyimide 10 x 10 cm copper board
theta_ja_min_pad_K_W|2|/85/|1|junction to ambient, FR-4, 2 oz copper, minimum recommended pads
theta_ja_K_W|2|/45/|1|junction to ambient, {PDS_POLYIMIDE}
tj_max_C|2|-65//175|1|operating
v_br_V|2|100//|1|IR 3.5 uA
vf_V|2|/0.67/0.71|1|IF 5 A, 25 C
vf_125C_V|2|/0.55/0.58|1|IF 5 A, 125 C
vf_10A_V|2|/0.75/0.80|1|IF 10 A, 25 C
vf_10A_125C_V|2|/0.62/0.66|1|IF 10 A, 125 C
ir_uA|2|/0.3/3.5|1|VR 100 V, 25 C
ir_125C_uA|2|/0.5/4.5|1000|VR 100 V, 125 C""",family='Diodes Incorporated PDS5100H, high-voltage Schottky barrier rectifier',what='100 V 5 A Schottky rectifier in PowerDI5',fit=(.5,5),ambient=dict(vf='TJ',ir='TJ',cj='T'),
    patch={25:(.0018,.0115,[(.0022,.299),(.0028,.3068),(.0036,.3148),(.0048,.3235),(.0065,.3325),(.0085,.3399)]),-65:(10.6,14,[(11.5,.8052),(12.5,.8208),(13.5,.8343)])},      # an arrow head touches the line of 25 C; the line of -65 C has a joint
    vf=(3,'Fig. 2',[175,125,85,25,-65],1,(LIN(0,1),LOG(1e-5,100))),ir=(3,'Fig. 3',[-65,25],1e6,(LIN(0,100),LOG(1e-10,1e-6))),ir2=(3,'Fig. 4',[85,125,175],1e6,(LIN(0,100),LOG(1e-6,.01))),cj=(3,'Fig. 5',(LIN(0,30),LIN(0,800))))
di('PDS1045-13','C154759','DS30539 Rev. 15-2, June 2015',DI_P5,f"""vrrm_V|2|//45|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//10|1|average rectified output, 60 Hz half wave
ifsm_A|2|//275|1|8.3 ms single half sine wave superimposed on rated load
theta_ja_min_pad_K_W|2|/85/|1|junction to ambient, FR-4, 2 oz copper, minimum recommended pads
theta_ja_K_W|2|/50/|1|junction to ambient, {PDS_POLYIMIDE}
theta_K_W|2|//0.8|1|junction to soldering point
tj_max_C|2|-65//125|1|operating, VR up to 80 % of VRRM; 150 C with VR up to 50 % of VRRM
v_br_V|2|45//|1|IR 600 uA
vf_5A_V|2|/0.40/0.45|1|IF 5 A, 25 C
vf_V|2|/0.45/0.51|1|IF 10 A, 25 C
vf_5A_125C_V|2|/0.29/0.35|1|IF 5 A, 125 C
vf_125C_V|2|/0.37/0.43|1|IF 10 A, 125 C
ir_35V_uA|2|/0.03/0.3|1000|VR 35 V, 25 C
ir_35V_100C_uA|2|/10/25|1000|VR 35 V, 100 C
ir_uA|2|/0.1/0.6|1000|VR 45 V, 25 C
ir_125C_uA|2|/65/150|1000|VR 45 V, 125 C""",family='Diodes Incorporated PDS1045, Schottky barrier rectifier',what='45 V 10 A Schottky rectifier in PowerDI5',fit=(1,10),tiled=True,ambient=dict(vf='TJ',ir='TJ',cj='T'),
    vf=(3,'Fig. 2',[125,85,25,-65],1,(LIN(0,.6),LOG(1e-5,100))),ir=(3,'Fig. 3',[-65,25,85,125],1e6,(LIN(0,45),LOG(1e-9,.1079))),cj=(3,'Fig. 4',(LIN(0,30),LIN(100,2000))))
di('PDS1040-13','C110512','DS30538 Rev. 12-2, March 2021',{**DI_P5,'note':DI_P5['note'].replace('Pin numbers assigned here; the','Pin numbers from the pin-out on p. 1, the left pin being pin 1 as in the sister sheets; the')},f"""vrrm_V|2|//40|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//10|1|average rectified output, 60 Hz half wave
ifsm_A|2|//275|1|8.3 ms single half sine wave superimposed on rated load
theta_ja_min_pad_K_W|2|/95/|1|junction to ambient, FR-4, 2 oz copper, minimum recommended pads
theta_ja_K_W|2|/50/|1|junction to ambient, {PDS_POLYIMIDE}
theta_K_W|2|//1.5|1|junction to soldering point
tj_max_C|2|-65//150|1|operating, VR up to 80 % of VRRM; 180 C with VR up to 50 % of VRRM
v_br_V|2|40//|1|IR 1 mA
vf_8A_V|2|/0.45/0.49|1|IF 8 A, 25 C
vf_V|2|/0.47/0.51|1|IF 10 A, 25 C
vf_8A_125C_V|2|//0.41|1|IF 8 A, 125 C
vf_125C_V|2|/0.42/0.49|1|IF 10 A, 125 C
ir_35V_uA|2|/0.02/0.3|1000|VR 35 V, 25 C
ir_35V_100C_uA|2|/5.5/25|1000|VR 35 V, 100 C
ir_uA|2|/0.03/0.7|1000|VR 40 V, 25 C
ir_100C_uA|2|/6.5/50|1000|VR 40 V, 100 C""",family='Diodes Incorporated PDS1040, Schottky barrier rectifier',what='40 V 10 A Schottky rectifier in PowerDI5',fit=(1,10),tiled=True,ambient=dict(vf='TJ',ir='TJ',cj='T'),
    vf=(3,'Fig. 2',[150,125,100,85,25,-65],1,(LIN(0,.7),LOG(1e-5,100))),ir=(3,'Fig. 3',[-65,25],1e6,(LIN(0,40),LOG(1e-10,1e-4))),ir2=(3,'Fig. 4',[85,100,125,150],1e6,(LIN(0,40),LOG(1e-4,1))),cj=(3,'Fig. 5',(LIN(0,40),LOG(100,10000))))
di('DFLS130L-7','C110493','DS30492 Rev. 5-2, August 2022',DI_P123,"""vrrm_V|2|//30|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//1.0|1|average forward, 60 Hz half wave, terminal 121 C
ifsm_A|2|//50|1|8.3 ms single half sine wave superimposed on rated load
pd_W|2|//1.67|1|1 x 1 inch copper pad on a 2 x 2 inch GETEK board, ambient 25 C
theta_ja_K_W|2|/60/|1|junction to ambient, 1 x 1 inch copper pad on a 2 x 2 inch GETEK board
theta_ja_min_pad_K_W|2|/180/|1|junction to ambient, FR-4, recommended pads
theta_K_W|2|/10/|1|junction to soldering point of the cathode tab, calculated by the maker
tj_max_C|2|-40//125|1|operating
v_br_V|2|30//|1|IR 1.0 mA
vf_0A1_V|2|/0.210/|1|IF 0.1 A, 25 C
vf_1A_V|2|/0.310/|1|IF 1.0 A, 25 C
vf_V|2|/0.328/0.36|1|IF 1.5 A, 25 C
ir_5V_uA|2|/0.260/|1000|VR 5 V, 25 C
ir_uA|2|//1.0|1000|VR 30 V, 25 C
cj_pF|2|/76/|1|VR 10 V, 1 MHz""",family='Diodes Incorporated DFLS130L, Schottky barrier rectifier',what='30 V 1 A Schottky rectifier in PowerDI123',fit=(.1,1.5),tiled=True,ambient=dict(vf='TA',ir='TA',cj='T'),
    vf=(3,'Fig. 1',[125,100,85,25,-40],1,(LIN(0,1),LOG(.001,10))),ir=(3,'Fig. 2',[-40,25,85,100],1e3,(LIN(0,30),LOG(1e-4,100))),cj=(3,'Fig. 3',(LIN(0,30),LIN(0,300))))
di('DFLS1100-7','C107674','DS30497 Rev. 14-2, February 2021',DI_P123,"""vrrm_V|2|//100|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//1.0|1|average forward, 60 Hz half wave
ifsm_A|2|//50|1|8.3 ms single half sine wave superimposed on rated load
theta_K_W|2|/21/|1|junction to case, FR-4, 2 oz copper, minimum recommended pads
theta_js_K_W|2|//7|1|junction to soldering point of the cathode tab, calculated by the maker
theta_ja_K_W|2|/125/|1|junction to ambient, FR-4, 2 oz copper, minimum recommended pads
tj_max_C|2|-55//175|1|operating
v_br_V|2|100//|1|IR 1 mA
vf_V|2|//0.77|1|IF 1.0 A, 25 C
vf_125C_V|2|/0.58/0.62|1|IF 1.0 A, 125 C
vf_2A_V|2|//0.86|1|IF 2.0 A, 25 C
vf_2A_125C_V|2|/0.65/0.7|1|IF 2.0 A, 125 C
ir_50V_uA|2|//0.10|1|VR 50 V, 25 C
ir_uA|2|//0.35|1|VR 100 V, 25 C
ir_125C_uA|2|//0.35|1000|VR 100 V, 125 C
cj_pF|2|/36/|1|VR 5 V, 1 MHz""",family='Diodes Incorporated DFLS1100, high-voltage Schottky barrier rectifier',what='100 V 1 A Schottky rectifier in PowerDI123',fit=(.1,1),ambient=dict(vf='TA',ir='TA',cj='T'),
    vf=(3,'Fig. 2',[175,150,125,75,25,-55],1,None),ir=(3,'Fig. 3',[-55,25,75,125,150,175],1,(LIN(0,100),LOG(1e-4,1000))),cj=(3,'Fig. 4',(LIN(0,30),LIN(0,100))))
di_grades('B5{}C-13-F',(20,30,40,50,60),dict(vfm='0.55',vft='0.475',vf=(2,'Figure 1',[150,125,100,85,25,-55],1,None),**met(14,85,'9 and 15 A'),ir=(2,'Figure 2',[25,85,100,125,150],1e3,None),cj=(3,'Figure 3',None)),
    dict(vfm='0.70',vft='0.575',vf=(3,'Figure 4',[150,125,100,75,25],1,None),**met(5.7,75,'5 and 6.5 A'),ir=(3,'Figure 5',[25,75,100,125,150],1e3,None),cj=(3,'Figure 6',None)),5,'; derated from 110 C terminal in Figure 7',100,(10,'terminal'),55,'0.5|1000',20,'//300|1|VR 4 V',
    file='C110488',revision='DS13012 Rev. 18-2, March 2023',package=SMC_DI,family='Diodes Incorporated B520C-B560C, Schottky barrier rectifier',ambient=dict(vf='TA',ir='TA',cj='T'),percent=True,
    rows='theta_ja_K_W|2|/50/|1|junction to ambient, PC board with 8.0 mm2 copper pads, 0.033 mm thick\n',
    notes=['The reverse figure names its axis "instantaneous reverse voltage (V)" from 20 to 100, which conflicts with ratings of 20 to 60 V: read here as percent of rated VRRM, the name of the same axis in the B320A series.'],
    labels={f'Figure {n}':f'Figure {n} Typical {w}' for n,w in ((1,'Forward Characteristics'),(2,'Reverse Characteristics'),(4,'Forward Characteristics'),(5,'Reverse Characteristics'))}|{f'Figure {n}':f'Figure {n} Total Capacitance vs. Reverse Voltage' for n in (3,6)})
# onsemi, one table layout for the whole house style
SMC = dict(name='SMC (onsemi CASE 403AC)',body_mm=[7.15,6.25,2.61],pins=KA,lands_mm=TWO(6.5,2.25,3.79),loc='case outline 403AC "Recommended soldering footprint": pads 2.25 x 3.79 mm, 8.75 over both; body maxima')
SMA_FL = dict(name='SMA-FL (onsemi CASE 403AA)',body_mm=[4.3,2.6,1.1],pins=KA,lands_mm=TWO(4.26,1.3,1.76),loc='case outline 403AA "Recommended mounting footprint": pads 1.30 x 1.76 mm, 5.56 over both; body nominal, height the maximum (nominal 1.00)')
POWERMITE = dict(name='POWERMITE (onsemi CASE 457)',body_mm=[1.96,1.9,1.15],pins={'1':'K (cathode, the large heat tab)','2':'A (anode lead)'},lands_mm=[[1,-.6985,0,2.67,2.54],[2,1.6525,0,.762,1.27]],
    loc='case outline 457 "Recommended mounting footprint": cathode land 2.670 x 2.540 mm, gap 0.635 mm, anode land 0.762 x 1.270 mm; body nominal, height the maximum (nominal 1.00)',note='Origin at the middle of the 4.067 mm the lands span.')
def tabbed(case,one,three,tab='K (cathode, tab)',**k):
    d = {'DPAK':dict(name='DPAK (onsemi CASE 369C)',body_mm=[6.54,6.1,2.38],lands_mm=[[1,-2.285,4.39,1.6,3.],[3,2.285,4.39,1.6,3.],[4,0,-2.79,5.8,6.2]],
            loc='case outline 369C "Recommended mounting footprint": tab 5.80 x 6.20 mm, leads 1.60 x 3.00 mm, 6.17 over the leads, 2.58 between tab and leads; body nominal, height the maximum (nominal 2.28)'),
         'D2PAK':dict(name='D2PAK (onsemi CASE 418B-04)',body_mm=[9.97,9.145,4.83],lands_mm=[[1,-2.54,6.3255,1.016,3.504],[3,2.54,6.3255,1.016,3.504],[4,0,-3.8875,10.49,8.38]],
            loc='case outline 418B-04 "Soldering footprint": tab 10.49 x 8.38 mm, leads 1.016 x 3.504 mm at 5.080 pitch, 16.155 over all; body the middles of B 9.65-10.29 and A 8.64-9.65, height the maximum of C 4.06-4.83')}[case]
    return {**d,'pins':{'1':one,'3':three,'4':tab},'note':'Pin 2 is cut short, has no land and is not drawn in the circuit. Origin at the middle of the land pattern.'}
DUAL = 'A1 (anode, diode 1)','A2 (anode, diode 2)','K (common cathode, tab)'
BOTH = 'A (anode)','A (anode, joined to pin 1 in the circuit drawing)'
SO8FL = dict(name='SO-8FL (DFN5 5 x 6, onsemi CASE 488AA)',body_mm=[6.15,5.15,1.1],pins={'1':'A (anode)','2':'A (anode)','3':'A (anode)','4':'not connected','5':'K (cathode, exposed pad)'},
    lands_mm=[[1,-2.7475,-1.905,1.,.75],[2,-2.7475,-.635,1.,.75],[3,-2.7475,.635,1.,.75],[4,-2.7475,1.905,1.,.75],[5,.745,0,4.055,4.56],[5,-.405,0,.905,5.55],[5,3.01,-1.905,.475,.75],[5,3.01,1.905,.475,.75]],
    loc='case outline 488AA "Recommended soldering footprint": pins 1-4 0.750 x 1.000 mm at 1.270 pitch, 0.965 below the pad; pad 4.560 wide, 4.530 tall, widened by 0.495 a side over 0.905, two ears 0.475 tall; body nominal, height the maximum (nominal 1.00)',
    note='The pad land is the union of four overlapping rectangles. Origin at the middle of the 6.495 mm the lands span. Style 2; the marking diagram calls pin 4 "not used".')
MIN = 'minimum recommended pads on FR-4'
INCH = '1 inch square pad size (1 x 0.5 inch for each lead) on FR-4'
CU700 = '700 mm2 (about 1 inch square) copper, 1 oz FR-4'
def on(mpn,file,revision,package,what,volts,io,surge,tj,theta,vf,ir,vffig,irfig,cjfig,ifrm=None,rows='',pages=(2,2,2),peak='repetitive peak, working peak and DC blocking',words=('Forward Voltage','Reverse Current'),name='',**k):
    """An onsemi rectifier. io, ifrm, surge: 'value; condition'. theta: lines 'key value condition' (a value with a slash states typical and maximum itself).
    vf: 'amperes@temperature=maximum' or '=typical/maximum', the rated point first; ir: likewise in volts and milliamperes, a value ending in u in microamperes.
    Figures: (letters before the temperatures in the figure, page, number, temperatures, factor to A or uA, axis ends); cjfig: (letters or None if the figure names no temperature, page, number, axis ends, frequency named)."""
    out = [f'vrrm_V|{pages[0]}|//{volts}|1|{peak}']
    for key,v in (('if_avg_A',io),('ifrm_A',ifrm),('ifsm_A',surge)):
        if v:
            v,c = v.split('; ')
            out.append(f'{key}|{pages[0]}|//{v}|1|{c}')
    out.append(f'tj_max_C|{pages[0]}|{tj}|1|operating junction')
    for line in theta.strip().splitlines() if theta else ():
        key,v,c = line.strip().split(' ',2)
        out.append(f'{key}|{pages[1]}|{"/"+v if "/" in v else f"/{v}/"}|1|{c}')
    for q,sym,unit,items in (('vf','IF','A',vf),('ir','VR','V',ir)):
        rated = items.split('@')[0]
        for item in items.split(';'):
            at,v = item.strip().split('=')
            x,t = at.split('@')
            own = f'{float(x):g}'
            key = q+('' if x==rated else '_'+(own.replace('.',unit) if '.' in own else own+unit))+('' if t=='25' else f'_{t}C')+('_V' if q=='vf' else '_uA')
            small = v.endswith('u')
            v = v.rstrip('u')
            out.append(f"{key}|{pages[2]}|/{v if '/' in v else '/'+v}|{1 if q=='vf' or small else 1000}|{sym} {x} {unit}, {t} C")
    spot = lambda n:n if isinstance(n,tuple) else f'Figure {n}'
    k['labels'] = {spot(f[2]):f'Figure {f[2]} {w}' for f,w in ((vffig,words[0]),(irfig,words[1]),(cjfig,'Capacitance')) if f}
    if cjfig:
        k['cj'],k['cj_f'] = (cjfig[1],spot(cjfig[2]),cjfig[3]),cjfig[4]
    amps = float(io.split(';')[0])
    series({mpn:{}},**{**dict(maker='onsemi',file=file,revision=f'{file.upper()}/D, {revision}',package=package,rows='\n'.join(out+([rows.strip()] if rows else [])),fit=(amps/10,amps),what=what,family=f'onsemi {name or file.upper()}, Schottky power rectifier',
        ambient=dict(vf=vffig[0],ir=irfig[0],cj=cjfig and cjfig[0]),vf=(vffig[1],f'Figure {vffig[2]}',*vffig[3:]),ir=(irfig[1],f'Figure {irfig[2]}',*irfig[3:])),**k})
A60 = '60 Hz half wave, single phase, on rated load'
on('MBRS130LT3G','mbrs130lt3','October 2019, Rev. 11',SMB,'30 V 1 A Schottky rectifier in SMB',30,'1.0; TL 120 C','40; '+A60,'-65//125',f"""theta_K_W 12 junction to lead
    theta_ja_min_pad_K_W 228.8 junction to ambient, minimum pad, 1 oz copper
    theta_ja_K_W 71.3 junction to ambient, 1 inch pad, 1 oz copper""",'1.0@25=0.395; 2.0@25=0.445','30@25=1.0; 30@100=10',
    ('TJ',2,1,[100,25],1,(LIN(0,.7),LOG(.1,10))),('TJ',3,3,[25,100],1e3,None),(None,3,7,None,None),rows='if_avg_110C_A|2|//2.0|1|TL 110 C')
on('MBRS140T3G','mbrs140t3','November 2025, Rev. 15',SMB,'40 V 1 A Schottky rectifier in SMB',40,'1.0; TL 115 C','40; '+A60,'-65//125','theta_K_W 12 junction to lead, TL 25 C','1.0@25=0.6','40@25=1.0; 40@100=10',
    ('TC',2,1,[125,100,25,-40,-55],1,None),('TJ',3,3,[25,75,100,125],1e3,None),(None,3,4,(LIN(0,40),LIN(0,200)),None))
for _m,_v in (('MBRS1100T3G',100),('MBRS190T3G',90)):
    on(_m,'mbrs1100t3','December 2025, Rev. 17',SMB,f'{_v} V 1 A Schottky rectifier in SMB',_v,'1.0; TL 163 C','50; '+A60,'-65//175','theta_K_W 22 junction to lead, TL 25 C','1.0@25=0.75',f'{_v}@25=0.5; {_v}@100=5.0',
        ('TJ',3,1,[150,100,25],1,None),('TJ',3,2,[25,100,125,150],1,None),(None,3,5,None,None),rows='if_avg_148C_A|2|//2.0|1|TL 148 C\ndv_dt_kV_us|2|//10|1|voltage rate of change',name='MBRS1100T3, MBRS190T3',
        notes=['The sheet says of its reverse figure: typical for the highest voltage device of the group, 100 V.'])
on('MBRS230LT3G','mbrs230lt3','February 2020, Rev. 6',SMB,'30 V 2 A Schottky rectifier in SMB',30,'2.0; at rated VR, TC 110 C','40; '+A60,'-55//125',f"""theta_K_W 18.6 junction to lead, {MIN}
    theta_ja_K_W 135 junction to ambient, {MIN}""",'2.0@25=0.50; 2.0@125=0.45; 4.0@25=0.60; 4.0@125=0.63','30@25=1; 30@125=75; 15@25=0.31; 15@125=35',
    ('TJ',2,1,[125,100,25,-55],1,None),('TJ',3,3,[25,100,125],1e6,None),None,ifrm='4.0; at rated VR, 20 kHz square wave, TC 105 C',cj_why='The sheet has no capacitance figure or value.')
on('MBRS240LT3G','mbrs240lt3','January 2020, Rev. 9',SMB,'40 V 2 A Schottky rectifier in SMB',40,'2.0; at rated VR, TC 100 C','25; '+A60,'-55//150',f"""theta_K_W 18 junction to lead, {MIN}
    theta_ja_K_W 78 junction to ambient, {INCH}""",'2.0@25=0.43; 2.0@125=0.375; 4.0@25=0.54; 4.0@125=0.55','40@25=2.0; 40@100=60; 20@25=0.5; 20@100=40',
    ('TJ',3,1,[125,85,25,-40],1,None),('TJ',3,3,[25,85,125],1e6,None),('TJ',4,7,None,None),ifrm='4.0; at rated VR, 20 kHz square wave, TC 105 C')
on('MBRS260T3G','mbrs260t3','February 2020, Rev. 10',SMB,'60 V 2 A Schottky rectifier in SMB',60,'2.0; at rated VR, TL 95 C','60; '+A60,'-55//125',f"""theta_K_W 24 junction to lead, {MIN}
    theta_ja_K_W 80 junction to ambient, {INCH}""",'2.0@25=0.63; 2.0@125=0.55; 1.0@25=0.51; 1.0@125=0.475','60@25=0.2; 60@125=20',
    ('TA',3,1,[150,125,75,25,-40],1,(LIN(0,.8),LOG(.1,10))),('TA',3,3,[25,75,125,150],1e6,(LIN(0,60),LOG(1e-7,.1))),('',3,4,(LIN(0,60),LOG(10,100)),'1 MHz'))
on('MBRS2040LT3G','mbrs2040lt3','October 2025, Rev. 8',SMB,'40 V 2 A Schottky rectifier in SMB',40,'2.0; at rated VR, TC 103 C','70; '+A60,'-55//125',f"""theta_K_W 22.5 junction to lead, {MIN}
    theta_ja_K_W 78 junction to ambient, {INCH}""",'2.0@25=0.43; 2.0@125=0.34; 4.0@25=0.50; 4.0@125=0.45','40@25=0.8; 40@100=20; 20@25=0.1; 20@100=6.0',
    ('TJ',3,1,[125,100,25,-40],1,None),('TJ',3,3,[25,100,125],1e6,None),('TJ',4,7,None,None),ifrm='4.0; at rated VR, 20 kHz square wave, TC 104 C')
on('MBRS410LT3G','mbrs410lt3','February 2026, Rev. 8',SMC,'10 V 4 A Schottky rectifier in SMC',10,'4.0; TL 110 C','150; '+A60,'-65//125',"""theta_K_W 12 junction to lead, minimum pad
    theta_1in_K_W 7.0 junction to lead, 1 inch pad
    theta_ja_min_pad_K_W 109 junction to ambient, minimum pad
    theta_ja_K_W 59 junction to ambient, 1 inch pad""",'4.0@25=0.33; 4.0@100=0.225; 2.0@25=0.31; 2.0@100=0.200; 8.0@25=0.35; 8.0@100=0.250','10@25=5.0; 10@100=200; 5.0@25=2.0; 5.0@100=100',
    ('T',3,1,[125,100,75,25,-40],1,(LIN(0,.5),LOG(.1,100))),('T',3,3,[25,75,100,125],1e6,(LIN(0,10),LOG(1e-4,1))),('',3,4,(LIN(0,10),LOG(1000,10000)),'1 MHz'))
on('MBRS3100T3G','mbrs3100t3','July 2023, Rev. 8',SMC,'100 V 3 A Schottky rectifier in SMC',100,'3.0; at rated VR, TL 100 C','130; '+A60,'-65//175',"""theta_K_W 11 junction to lead
    theta_ja_K_W 85 junction to ambient, 600 mm2 copper, one layer of 1 oz
    theta_jt_K_W 3.0 characteristic junction to case top, 600 mm2 copper, one layer of 1 oz""",'3.0@25=0.79; 3.0@125=0.62; 6.0@25=0.90; 6.0@125=0.70','100@25=0.05; 100@125=5.0',
    ('T',3,1,[125,75,25],1,(LIN(.2,.9),LOG(.1,10))),('T',3,3,[25,75,125],1e6,None),('TJ',3,4,None,None))
on('MBRS3200T3G','mbrs3200t3','September 2025, Rev. 11',SMB,'200 V 3 A Schottky rectifier in SMB',200,'3.0; TL 150 C','100; '+A60,'-65//175',f"""theta_K_W 13 junction to lead, {MIN}
    theta_ja_K_W 62 junction to ambient, {INCH}""",'3.0@25=0.84; 3.0@150=0.59; 4.0@25=0.86','200@25=1.0; 200@150=5.0',
    ('TA',2,1,[175,150,100,25],1,(LIN(.2,1.3),LOG(.1,100))),('TA',3,3,[25,100,150,175],1e6,None),('TC',3,5,None,'1 MHz'))
on('MBRS3201T3G','mbrs3201t3','January 2025, Rev. 8',SMC,'200 V 3 A Schottky rectifier in SMC',200,'3; at rated VR, TC 70 C','100; half sine, pulse width printed as 83 ms','-55//150',"""theta_K_W 12 junction to lead
    theta_ja_K_W 60 junction to ambient""",'3@25=0.84; 3@150=0.59','200@25=1.0; 200@150=5.0',
    ('T',2,1,[150,100,25],1,None),('T',3,3,[25,100,150],1e6,(LIN(0,200),LOG(1e-9,.1))),(None,3,5,None,None),rows='trr_ns|2|//35|1|IF 1 A, di/dt 100 A/us, VR 30 V')
on('MBRS4201T3G','mbrs4201t3','January 2025, Rev. 9',SMC,'200 V 4 A Schottky rectifier in SMC',200,'4; at rated VR, TL 70 C','100; '+A60,'-55//150','theta_K_W 11 junction to lead','4@25=0.86; 4@150=0.61','200@25=1.0; 200@150=5.0',
    ('T',3,1,[150,100,25],1,(LIN(.2,1.2),LOG(.1,100))),('T',3,3,[25,100,150],1e6,(LIN(0,200),LOG(1e-9,.1))),(None,3,5,None,None),rows='trr_ns|2|//35|1|IF 1.0 A, di/dt 100 A/us, VR 30 V',peak='working peak reverse voltage, the only one stated')
E120 = '1.0@25=0.530; 1.0@100=0.455; 0.1@25=0.455; 0.1@100=0.360; 2.0@25=0.595; 2.0@100=0.540'
on('MBRA120ET3G','mbra120et3','February 2020, Rev. 6',SMA,'20 V 1 A Schottky rectifier in SMA',20,'1.0; at rated VR, TC 125 C','40; '+A60,'-55//150',"""theta_K_W 34 junction to lead, two pads of 5 x 5 mm on FR-4
    theta_1in_K_W 20 junction to lead, two pads of 1 x 1/2 inch on FR-4
    theta_ja_min_pad_K_W 138 junction to ambient, two pads of 5 x 5 mm on FR-4
    theta_ja_K_W 77 junction to ambient, two pads of 1 x 1/2 inch on FR-4""",E120,'20@25=10u; 20@100=1600u; 10@25=1.0u; 10@100=500u; 5.0@25=0.5u; 5.0@100=300u',
    ('T',3,1,[150,125,100,25,-40],1,None),('T',3,3,[25,75,100,125,150],1e6,None),('TJ',4,8,None,None))
INCH2 = '2 inch square FR-4 board with 1 inch square total pad size'
on('MBRA130LT3G','mbra130lt3','October 2019, Rev. 10',SMA,'30 V 1 A Schottky rectifier in SMA',30,'1.0; at rated VR, TC 105 C','25; '+A60,'-55//125',f"""theta_K_W 35 junction to lead, {INCH2}
    theta_ja_K_W 86 junction to ambient, {INCH2}""",'1.0@25=0.41; 1.0@100=0.35; 2.0@25=0.47; 2.0@100=0.43','30@25=1.0; 30@100=25; 15@25=0.4; 15@100=12',
    ('TJ',3,1,[125,85,25,-40],1,None),('TJ',3,3,[25,85,125],1e6,None),('TJ',4,8,None,None),ifrm='2.0; at rated VR, 100 kHz square wave, TC 105 C')
on('MBRA160T3G','mbra160t3','December 2022, Rev. 15',SMA,'60 V 1 A Schottky rectifier in SMA',60,'1.0; at rated VR, TL 105 C','60; '+A60,'-55//150',f"""theta_K_W 35 junction to lead, {INCH2}
    theta_ja_K_W 86 junction to ambient, {INCH2}""",'1.0@25=0.510; 1.0@125=0.475','60@25=0.2; 60@125=20',
    ('T',3,1,[125,75,25],1,None),('T',3,3,[25,75,125],1e6,None),('',3,4,None,None),rows='if_avg_70C_A|2|//2.1|1|at rated VR, TL 70 C')
SQ3 = 'on a 3 inch square FR-4 board'
on('MBRA210ET3G','mbra210et3','August 2008, Rev. 6',SMA,'10 V 2 A Schottky rectifier in SMA',10,'2.0; at rated VR, TC 125 C','100; '+A60,'-65//150',f"""theta_K_W 22 junction to lead, minimum pads {SQ3}
    theta_1in_K_W 15 junction to lead, 1 inch square copper {SQ3}
    theta_ja_min_pad_K_W 150 junction to ambient, minimum pads {SQ3}
    theta_ja_K_W 81 junction to ambient, 1 inch square copper {SQ3}""",'2.0@25=0.500; 2.0@100=0.385; 0.1@25=0.405; 0.1@100=0.275; 1.0@25=0.480; 1.0@100=0.355','10@25=50u; 10@100=500u; 5.0@25=15u; 5.0@100=200u',
    ('T',3,1,[125,100,75,25,-40],1,(LIN(.1,.7),LOG(.1,100))),('T',3,3,[25,75,100,125],1e6,(LIN(0,10),LOG(1e-7,1e-3))),(None,4,6,None,None))
on('MBRA210LT3G','mbra210lt3','October 2019, Rev. 7',SMA,'10 V 2 A Schottky rectifier in SMA',10,'2.0; at rated VR, TL 110 C','160; '+A60,'-55//125',"""theta_K_W 22 junction to lead, minimum pad
    theta_1in_K_W 15 junction to lead, 1 inch pad
    theta_ja_min_pad_K_W 150 junction to ambient, minimum pad
    theta_ja_K_W 81 junction to ambient, 1 inch pad""",'2.0@25=0.350; 2.0@100=0.26; 0.1@25=0.260; 0.1@100=0.15; 1.0@25=0.325; 1.0@100=0.23','10@25=0.70; 10@100=60; 5.0@25=0.25; 5.0@100=40',
    ('T',2,1,[125,100,75,25],1,(LIN(.05,.45),LOG(.1,100))),('T',3,3,[25,75,100,125],1e6,(LIN(0,10),LOG(1e-5,.1))),('',3,6,(LIN(0,10),LOG(100,10000)),'1 MHz'))
HIGHEST = ['The sheet says of its reverse figure: typical for the highest voltage device of the group, 60 V.']
for _v in (20,30,40,50,60):
    on(f'MBRD3{_v}T4G','mbrd320','August 2024, Rev. 13',tabbed('DPAK',*BOTH),f'{_v} V 3 A Schottky rectifier in DPAK',_v,'3; TC 125 C','75; '+A60,'-65//175',"""theta_K_W /6 junction to case
        theta_ja_K_W /80 junction to ambient, minimum recommended pads""",'3@25=0.6; 3@125=0.45; 6@25=0.7; 6@125=0.625',f'{_v}@25=0.2; {_v}@125=20',
        ('TJ',4,1,[150,125,75,25],1,None),('TJ',4,2,[25,75,100,125,150],1e3,None),('TJ',5,6,(LIN(0,70),LOG(10,1000)),None),ifrm='6; square wave, duty 0.5, TC 125 C',rows='irrm_A|2|//1|1|repetitive reverse surge, 2 us, 1 kHz\ndv_dt_V_us|2|//10,000|1|at rated VR',
        name='MBRD320, 330, 340, 350, 360',notes=HIGHEST)
for _v in (20,40,50,60):
    on(f'MBRD6{_v}CTT4G','mbrd620ct','October 2025, Rev. 17',tabbed('DPAK',*DUAL),f'dual {_v} V 3 A per diode Schottky rectifier, common cathode, in DPAK',_v,'3; per diode, TC 130 C','75; per diode, '+A60,'-65//175',"""theta_K_W /6 junction to case, per diode
        theta_ja_K_W /80 junction to ambient, per diode, minimum recommended pads""",'3@25=0.7; 3@125=0.65; 6@25=0.9; 6@125=0.85',f'{_v}@25=0.1; {_v}@125=15',
        ('TC',3,1,[175,150,125,75,25],1,None),('TJ',3,2,[25,75,125,150,175],1e3,None),('TJ',4,6,(LIN(0,70),LOG(10,1000)),None),ifrm='6; per diode, square wave, duty 0.5, TC 130 C',rows='if_avg_package_A|2|//6|1|both diodes, TC 130 C\nirrm_A|2|//1|1|repetitive reverse surge, 2 us, 1 kHz',
        name='MBRD620CT, 630CT, 640CT, 650CT, 660CT',notes=HIGHEST)
on('MBRD835LT4G','mbrd835l','December 2025, Rev. 15',tabbed('DPAK',*BOTH),'35 V 8 A Schottky rectifier in DPAK',35,'8.0; TC 88 C','75; '+A60,'-65//150',"""theta_K_W 2.8 junction to case
    theta_ja_K_W 80 junction to ambient, minimum recommended pads""",'8@25=0.51; 8@125=0.41','35@25=1.4; 35@100=35',
    ('TJ',3,2,[125,75,25],1,(LIN(0,.6),LOG(.01,30))),('TJ',3,4,[25,75,100,125],1e3,(LIN(0,35),LOG(.01,200))),('TJ',4,5,(LOG(.4,60),LOG(100,2000)),None),ifrm='16; square wave, duty 0.5, TC 80 C',cj_count=2,cj_place=0)
on('MBRD1035CTLT4G','mbrd1035ctl','February 2026, Rev. 15',tabbed('DPAK',*DUAL),'dual 35 V 5 A per diode Schottky rectifier, common cathode, in DPAK',35,'5.0; per diode, TC 115 C','50; whole package, '+A60,'-55//150',"""theta_K_W 3.0 junction to case, per diode
    theta_ja_K_W 137 junction to ambient, per diode, minimum pads on FR-4""",'5@25=0.47; 5@100=0.41; 10@25=0.56; 10@100=0.55','35@25=2.0; 35@100=30; 17.5@25=0.20; 17.5@100=5.0',
    ('TJ',4,1,[125,100,25,-40],1,None),('TJ',4,3,[25,100,125],1e6,None),('TJ',5,7,None,None),ifrm='10; per diode, square wave, duty 0.5, TC 115 C',rows='if_avg_package_A|2|//10|1|both diodes, TC 115 C')
on('MBRD5H100T4G','mbrd5h100','December 2025, Rev. 11',tabbed('DPAK','not connected','A (anode)'),'100 V 5 A Schottky rectifier in DPAK',100,'5; TC 171 C','105; '+A60,'-65//175',"""theta_K_W 1.6 junction to case, minimum recommended pads on FR-4
    theta_ja_K_W 95.8 junction to ambient, minimum recommended pads on FR-4""",'5@25=0.71; 5@125=0.60','100@25=3.5u; 100@125=4.5',
    ('T',3,1,[150,125,25],1,None),('T',3,3,[25,125,150],1e3,None),('TJ',3,5,(LIN(0,100),LIN(0,1200)),'1 MHz'),ifrm='10; square wave, duty 0.5, TC 171 C')
NOCJ = 'The sheet has no capacitance figure or value.'
on('MBRB1545CTT4G','mbrb1545ct','November 2024, Rev. 14',tabbed('D2PAK',*DUAL),'dual 45 V 7.5 A per diode Schottky rectifier, common cathode, in D2PAK',45,'7.5; per diode','150; per diode, '+A60,'-65//175',f"""theta_K_W 2.0 junction to case, per diode
    theta_ja_K_W 50 junction to ambient, per diode, {MIN}""",'15@25=0.84; 15@125=0.72; 7.5@125=0.57','45@25=0.1; 45@125=15',
    ('T',3,1,[125,85,25],1,None),('T',3,2,[25,85,125],1e3,None),None,ifrm='15; per diode, at rated VR, 20 kHz square wave, TC 166 C',rows='if_avg_package_A|2|//15|1|both diodes, at rated VR, TC 167 C\nirrm_A|2|//1.0|1|repetitive reverse surge, 2.0 us, 1.0 kHz',cj_why=NOCJ)
on('MBRB2545CTT4G','mbrb2545ct','July 2025, Rev. 13',tabbed('D2PAK',*DUAL),'dual 45 V 15 A per diode Schottky rectifier, common cathode, in D2PAK',45,'15; per diode','150; per diode, '+A60,'-65//175',f"""theta_K_W 1.5 junction to case, per diode
    theta_ja_K_W 50 junction to ambient, per diode, {MIN}""",'15@25=0.62; 15@125=0.50/0.57; 30@25=0.82; 30@125=0.65/0.72','45@25=0.2; 45@125=9.0/25',
    ('TJ',3,1,[150,125,25],1,None),('TJ',3,2,[25,75,100,125,150],1e3,None),None,ifrm='30; per diode, at rated VR, 20 kHz square wave, TC 160 C',rows='if_avg_package_A|2|//30|1|both diodes, at rated VR, TC 164 C\nirrm_A|2|//1.0|1|repetitive reverse surge, 2.0 us, 1.0 kHz',cj_why=NOCJ)
STRETCHED = 'The printed current scale of the forward figure is uneven above 20 A; the curves end at 20 A and the axis is set by the lines from 0.4 A to 20 A.'
on('MBRB20100CTT4G','mbrb20100ct','July 2025, Rev. 11',tabbed('D2PAK',*DUAL),'dual 100 V 10 A per diode Schottky rectifier, common cathode, in D2PAK',100,'10; per diode','150; per diode, '+A60,'-65//175',f"""theta_K_W 2.0 junction to case, per diode
    theta_ja_K_W 50 junction to ambient, per diode, {MIN}""",'10@25=0.85; 10@125=0.75; 20@25=0.95; 20@125=0.85','100@25=0.1; 100@125=6.0',
    ('TJ',3,1,[150,125,100,25],1,(LIN(0,1),LOG(.4,40))),('TJ',3,2,[25,100,125,150],1e3,None),None,ifrm='20; per diode, at rated VR, 20 kHz square wave, TC 150 C',rows='if_avg_package_A|2|//20|1|both diodes, at rated VR, TC 155 C',cj_why=NOCJ,notes=[STRETCHED])
on('MBRB2060CTT4G','mbrb2060ct','July 2025, Rev. 11',tabbed('D2PAK',*DUAL),'dual 60 V 10 A per diode Schottky rectifier, common cathode, in D2PAK',60,'10; per diode','150; per diode, '+A60,'-65//175',f"""theta_K_W 2.0 junction to case, per diode
    theta_ja_K_W 50 junction to ambient, per diode, {MIN}""",'20@25=0.95; 20@125=0.85','60@25=0.15; 60@125=35',
    ('TJ',3,1,[150,125,100,25],1,(LIN(0,1),LOG(.4,40))),('TJ',3,2,[25,100,125,150],1e3,(LIN(0,140),LOG(.005,50))),None,ifrm='20; per diode, at rated VR, 20 kHz square wave, TC 100 C',rows='if_avg_package_A|2|//20|1|both diodes, at rated VR, TC 110 C\nirrm_A|2|//0.5|1|repetitive reverse surge, 2.0 us, 1.0 kHz',cj_why=NOCJ,
    notes=[STRETCHED,'The sheet lists MBRB2060CTT4G as discontinued.'])
on('MBRB20200CTT4G','mbrb20200ct','December 2026, Rev. 10',tabbed('D2PAK',*DUAL),'dual 200 V 10 A per diode Schottky rectifier, common cathode, in D2PAK',200,'10; per diode, at rated VR, TC 134 C','150; per diode, '+A60,'-65//150','theta_K_W 2.0 junction to case, per diode','10@25=0.9; 10@125=0.8; 20@25=1.0; 20@125=0.9','200@25=1.0; 200@125=2',
    ('TJ',3,1,[150,125,100,25],1,None),('TJ',3,2,[25,100,125,150],1,None),('TJ',3,6,None,None),ifrm='20; per diode, at rated VR, 20 kHz square wave, TC 137 C',rows='if_avg_package_A|2|//20|1|both diodes, at rated VR, TC 134 C\nirrm_A|2|//1.0|1|repetitive reverse surge, 2.0 us, 1.0 kHz\ncj_pF|2|//500|1|VR 5.0 V, 1.0 MHz, TC 25 C, per diode')
on('MBRB2535CTLT4G','mbrb2535ctl','May 2024, Rev. 8',tabbed('D2PAK',*DUAL),'dual 35 V 12.5 A per diode Schottky rectifier, common cathode, in D2PAK',35,'12.5; per diode, at rated VR, TC 110 C','150; per diode, '+A60,'-65//125',f"""theta_K_W 1.0 junction to case, per diode
    theta_ja_K_W 84 junction to ambient, per diode, {MIN}""",'12.5@25=0.47; 12.5@125=0.41; 25@25=0.55','35@25=10; 35@125=500',
    ('TJ',3,1,[125,25],1,(LIN(0,1),LOG(.1,100))),('TJ',3,2,[25,100,125],1e3,None),None,ifrm='25; per diode, at rated VR, 20 kHz square wave, TC 90 C',rows='irrm_A|2|//1.0|1|repetitive reverse surge, 2.0 us, 1.0 kHz',cj_why=NOCJ,
    notes=['The last label of the forward figure reads 10; its grid makes it 1.0 V.'])
on('MBRB3030CTT4G','mbrb3030ct','February 2006, Rev. 6',tabbed('D2PAK',*DUAL),'dual 30 V 15 A per diode Schottky rectifier, common cathode, in D2PAK',30,'15; per diode, at rated VR, TC 134 C','200; '+A60,'-55//175',f"""theta_K_W 1.0 junction to case
    theta_ja_K_W 50 junction to ambient, {MIN}""",'15@25=0.54; 15@150=0.47; 30@25=0.67; 30@150=0.66','30@25=0.6; 30@150=145; 10@150=46',
    ('TJ',3,2,[150,100,25],1,None),('TJ',3,4,[25,100,150],1e6,None),('TJ',3,5,(LOG(.4,40),LOG(500,7000)),None),pages=(1,2,2),ifrm='30; per diode, 20 kHz square wave, TC 137 C',rows='if_avg_package_A|1|//30|1|both diodes, at rated VR, TC 134 C\nirrm_A|1|//2.0|1|repetitive reverse surge, 2.0 us, 1.0 kHz',cj_count=2,cj_place=0)
on('MBRB4030T4G','mbrb4030','February 2025, Rev. 8',tabbed('D2PAK','A (anode)','A (anode, to be joined to pin 1)'),'30 V 40 A Schottky rectifier in D2PAK',30,'40; at rated VR, TC 115 C, pins 1 and 3 connected','300; '+A60,'-65//175',f"""theta_K_W 1.0 junction to case
    theta_ja_K_W 50 junction to ambient, minimum recommended pads""",'40@25=0.55; 40@150=0.45; 20@25=0.46; 20@150=0.34','30@25=0.35; 30@125=150',
    ('TJ',3,2,[150,100,25],1,None),('TJ',3,4,[25,100,150],1e6,None),('TJ',3,5,(LOG(.5,60),LOG(1000,10000)),None),ifrm='80; at rated VR, 20 kHz square wave, TC 112 C',rows='irrm_A|2|//2.0|1|repetitive reverse surge, 2.0 us, 1.0 kHz',cj_count=2,cj_place=0,
    notes=['The sheet is stamped discontinued, not recommended for new design.'])
TIP = """theta_K_W 26 junction to lead, minimum recommended pads on FR-4
    theta_1in_K_W 21 junction to lead, 1 inch pad, 700 mm2 copper
    theta_ja_min_pad_K_W 325 junction to ambient, minimum recommended pads on FR-4
    theta_ja_K_W 82 junction to ambient, 1 inch pad, 700 mm2 copper"""
H100 = f"""theta_K_W 23 characteristic junction to lead, {CU700}
    theta_ja_min_pad_K_W 330 junction to ambient, about 20 mm2 copper, 1 oz FR-4
    theta_ja_K_W 85 junction to ambient, {CU700}"""
on('MBR130T1G','mbr130t1','June 2025, Rev. 6',S425,'30 V 1 A Schottky rectifier in SOD-123',30,'1.0; at rated VR, TL 65 C','5.5; '+A60,'-65//125','theta_K_W 108 junction to lead, 3.5 x 1.5 inch FR-4 or FR-5 board with 1 inch copper pad\ntheta_ja_K_W 230 junction to ambient, same board','1.0@25=0.47/; 0.1@25=0.35; 0.7@25=0.45','30@25=60u; 5@25=10u',
    ('TJ',3,2,[125,75,25],1,(LIN(.2,.65),LOG(.1,10))),('TJ',3,3,[25,75,125],1e6,None),(None,3,4,None,None))
on('MBR130LSFT1G','mbr130lsft1','November 2023, Rev. 5',S498,'30 V 1 A Schottky rectifier in SOD-123FL',30,'1.0; at rated VR, TL 117 C','40; '+A60,'-55//125',TIP,'1.0@25=0.38; 1.0@100=0.30; 0.1@25=0.29; 0.1@100=0.18; 0.7@25=0.36; 0.7@100=0.27','30@25=1.0; 30@100=25',
    ('TJ',3,1,[125,100,25,-55],1,None),('TJ',3,3,[-55,25,100,125],1e6,None),('TJ',4,7,None,None),ifrm='2.0; at rated VR, 100 kHz square wave, TL 110 C')
on('MBR230LSFT1G','mbr230lsft1','January 2024, Rev. 2',S498,'30 V 2 A Schottky rectifier in SOD-123FL',30,'2.0; at rated VR, TL 105 C','40; '+A60,'-55//125',TIP,'2.0@25=0.43; 2.0@100=0.37; 1.0@25=0.38; 1.0@100=0.30','30@25=1.0; 30@100=25',
    ('TJ',3,1,[125,100,25,-55],1,None),('TJ',3,3,[-55,25,100,125],1e6,None),('TJ',4,7,None,None),ifrm='4.0; at rated VR, 100 kHz square wave, TL 95 C')
V140 = '1.0@25=0.55; 1.0@85=0.515; 0.1@25=0.36; 0.1@85=0.30; 3.0@25=0.85; 3.0@85=0.88'
on('MBR140SFT1G','mbr140sft1','April 2023, Rev. 7',S498,'40 V 1 A Schottky rectifier in SOD-123FL',40,'1.0; at rated VR, TL 112 C','30; '+A60,'-55//125',TIP,V140,'40@25=0.5; 40@85=25; 20@25=0.15; 20@85=18',
    ('TJ',3,1,[125,85,25,-40],1,(LIN(.1,1),LOG(.1,10))),('TJ',3,3,[25,85,125],1e6,None),('TJ',4,7,None,None),ifrm='2.0; at rated VR, 100 kHz square wave, TL 95 C')
for _m,_a,_s,_t in (('MBR1H100SFT3G',1,'January 2025, Rev. 3',162),('MBR2H100SFT3G',2,'January 2024, Rev. 3',146)):
    on(_m,_m[:-3].lower(),_s,S498,f'100 V {_a} A Schottky rectifier in SOD-123FL',100,f'{_a}.0; TL {_t} C','50; '+A60,'-65//175',H100,*(('1.0@25=0.76; 1.0@125=0.61; 2.0@25=0.84; 2.0@125=0.68',) if _a==1 else ('2.0@25=0.84; 2.0@125=0.68; 1.0@25=0.76; 1.0@125=0.61',)),'100@25=40u; 100@125=0.5',
        ('T',3,1,[150,125,25],1,None),('T',3,3,[25,125,150],1e3,None),('TJ',4,7,None,None))
on('MBR2H200SFT1G','mbr2h200sf','January 2024, Rev. 2',S498,'200 V 2 A Schottky rectifier in SOD-123FL',200,'2.0; TL 108 C','30; '+A60,'-55//150',H100,'2.0@25=0.94; 2.0@125=0.78; 1.0@25=0.86; 1.0@125=0.71','200@25=200u; 200@125=2',
    ('TL',3,1,[150,125,25,-55],1,None),('TL',3,3,[-55,25,125,150],1e6,(LIN(0,200),LOG(1e-11,1e-3))),('TL',3,5,None,None),ifrm='4.0; at rated VR, 20 kHz square wave, TC 105 C',words=('Instantaneous Forward Characteristics','Reverse Characteristics'))
on('NRVTS260ESFT1G','C223581','September, 2017, Rev. 4',S498,'60 V 2 A trench Schottky rectifier in SOD-123FL',60,'2.0; TL 128 C','50; '+A60+', surge applied at rated load conditions','-65//175',"""theta_K_W 24.4 junction to lead, 700 mm2 of 1 oz copper on FR-4
    theta_ja_K_W 85 junction to ambient, 700 mm2 of 1 oz copper on FR-4
    theta_ja_min_pad_K_W 330 junction to ambient, about 20 mm2 of 1 oz copper on FR-4""",'2.0@25=0.65; 2.0@125=0.58; 1.0@25=0.55; 1.0@125=0.47','60@25=12u; 60@125=3',
    ('TA',3,1,[175,150,125,85,25,-55],1,(LIN(.1,1.5),LOG(.1,100))),('TA',3,3,[25,85,125,150,175],1e6,(LIN(10,60),LOG(1e-7,1e-1))),('TJ',3,5,(LOG(.1,60),LOG(10,1000)),None),ifrm='4.0; 20 kHz square wave, TL 137 C',name='NTS260ESF',words=('Typical Instantaneous Forward','Typical Reverse Characteristics'))
SHEETS['NRVTS260ESFT1G']['revision'] = 'NTS260ESF/D, September, 2017, Rev. 4'
PM = """theta_K_W 23 junction to tab (cathode), minimum recommended pads on FR-4
    theta_anode_K_W 35 junction to lead (anode), minimum recommended pads on FR-4
    theta_ja_K_W 277 junction to ambient, minimum recommended pads on FR-4"""
on('MBRM110ET1G','mbrm110e','January 2012, Rev. 3',POWERMITE,'10 V 1 A Schottky rectifier in POWERMITE',10,'1.0; at rated VR, TL 100 C','50; '+A60,'-55//150',PM,E120,'10@25=1.0u; 10@100=500u; 5.0@25=0.5u; 5.0@100=300u',
    ('TJ',2,1,[150,100,25,-40],1,(LIN(.2,.8),LOG(.1,10))),('TJ',3,3,[25,100,150],1e6,None),('TJ',3,7,None,None))
on('MBRM110LT1G','mbrm110l','January 2012, Rev. 2',POWERMITE,'10 V 1 A Schottky rectifier in POWERMITE',10,'1.0; TL 115 C, 35 K/W junction to lead','50; '+A60,'-55//125',PM,'1.0@25=0.365; 1.0@100=0.275; 0.1@25=0.280; 0.1@100=0.175; 2.0@25=0.415; 2.0@100=0.325','10@25=0.5; 10@100=60; 5.0@25=0.2; 5.0@100=30',
    ('TJ',2,1,[125,100,75,25,-55],1,(LIN(.1,.7),LOG(.1,10))),('TJ',3,3,[25,75,100,125],1e6,None),('TJ',3,6,(LIN(0,10),LIN(100,500)),'1 MHz'))
on('MBRM120ET1G','mbrm120e','November 2024, Rev. 4',POWERMITE,'20 V 1 A Schottky rectifier in POWERMITE',20,'1.0; at rated VR, TC 130 C','50; '+A60,'-65//150',PM,E120,'20@25=10u; 20@100=1600u; 10@25=1.0u; 10@100=500u; 5.0@25=0.5u; 5.0@100=300u',
    ('TJ',3,1,[150,100,25,-40],1,(LIN(.2,.8),LOG(.1,10))),('TJ',3,3,[25,100,150],1e6,None),('TJ',4,7,None,None),ifrm='2.0; at rated VR, 20 kHz square wave, TC 135 C')
on('MBRM120LT1G','mbrm120l','July 2025, Rev. 8',POWERMITE,'20 V 1 A Schottky rectifier in POWERMITE',20,'1.0; at rated VR, TC 135 C','50; '+A60,'-55//125',PM,'1.0@25=0.45; 1.0@85=0.415; 0.1@25=0.34; 0.1@85=0.26; 3.0@25=0.65; 3.0@85=0.67','20@25=0.40; 20@85=25; 10@25=0.10; 10@85=18',
    ('TJ',3,1,[125,85,25,-40],1,(LIN(.1,.9),LOG(.1,10))),('TJ',3,3,[25,85],1e6,None),('TJ',4,7,(LIN(0,20),LOG(10,1000)),None),ifrm='2.0; at rated VR, 100 kHz square wave, TC 135 C')
on('MBRM130LT1G','mbrm130l','November 2024, Rev. 6',POWERMITE,'30 V 1 A Schottky rectifier in POWERMITE',30,'1.0; at rated VR, TC 135 C','50; '+A60,'-55//125',PM,'1.0@25=0.38; 1.0@85=0.33; 0.1@25=0.30; 0.1@85=0.20; 3.0@25=0.52; 3.0@85=0.50','30@25=0.41; 30@85=11; 20@25=0.13; 20@85=5.3; 10@25=0.05; 10@85=3.2',
    ('TJ',2,1,[150,125,85,25,-40],1,None),('TJ',3,3,[25,85],1e6,None),('TJ',3,7,None,None),ifrm='2.0; at rated VR, 100 kHz square wave, TC 135 C')
on('MBRM140T1G','mbrm140','July 2025, Rev. 5',POWERMITE,'40 V 1 A Schottky rectifier in POWERMITE',40,'1.0; at rated VR, TC 110 C','50; '+A60,'-55//125',PM,V140,'40@25=0.5; 40@85=25; 20@25=0.15; 20@85=18',
    ('TJ',3,1,[125,85,25,-40],1,(LIN(.1,1),LOG(.1,10))),('TJ',4,3,[25,85],1e6,None),('TJ',4,7,None,None),ifrm='2.0; at rated VR, 100 kHz square wave, TC 110 C')
on('MBRM1H100T3G','mbrm1h100','November 2024, Rev. 1',POWERMITE,'100 V 1 A Schottky rectifier in POWERMITE',100,'1.0; TL 168 C','50; '+A60,'-65//175',f"""theta_K_W 12 characteristic junction to lead, {CU700}
    theta_ja_min_pad_K_W 260 junction to ambient, about 20 mm2 copper, 1 oz FR-4
    theta_ja_K_W 75 junction to ambient, {CU700}""",'1.0@25=0.76; 1.0@125=0.61; 2.0@25=0.84; 2.0@125=0.68','100@25=20u; 100@125=1.0',
    ('T',3,1,[150,125,25],1,None),('T',3,3,[25,125,150],1e3,None),('TJ',4,7,None,None))
on('MBRAF3200T3G','mbraf3200t3','July 2023, Rev. 4',SMA_FL,'200 V 3 A Schottky rectifier in SMA-FL',200,'3.0; TL 100 C','100; '+A60,'-65//150',f"""theta_K_W 25 junction to lead, {INCH}
    theta_ja_K_W 90 junction to ambient, {INCH}
    theta_jt_K_W 34 characteristic junction to case top, 600 mm2 copper, one layer of 1 oz""",'3.0@25=0.84; 3.0@150=0.62; 4.0@25=0.86','200@25=1.0; 200@150=6.0',
    ('TC',2,1,[150,100,25],1,(LIN(.2,1.2),LOG(.1,100))),('TC',2,3,[25,100,150],1e6,None),('TC',3,5,None,'1 MHz'),pages=(1,2,2))
on('MBRAF440T3G','mbraf440t3','July 2025, Rev. 4',SMA_FL,'40 V 4 A Schottky rectifier in SMA-FL',40,'4.0; at rated VR, TL 107 C','100; '+A60,'-55//150',f"""theta_K_W 25 junction to lead, {INCH}
    theta_ja_K_W 90 junction to ambient, {INCH}""",'4.0@25=0.485; 4.0@100=0.435','40@25=0.3; 40@100=15',
    ('TJ',3,1,[125,100,25,-55],1,None),('TJ',3,3,[-55,25,100,125],1e6,None),('TJ',3,6,(LIN(0,40),LOG(100,1000)),None))
TRENCH = dict(words=('Instantaneous Forward Characteristics','Reverse Characteristics'))
on('NTSAF545T3G','ntsaf545','November 2018, Rev. 3',SMA_FL,'45 V 5 A trench Schottky rectifier in SMA-FL',45,'5.0; at rated VR, TL 90 C','100; '+A60,'-65//150',f"""theta_K_W 25 characteristic junction to lead, {INCH}
    theta_ja_K_W 90 junction to ambient, {INCH}""",'5@25=0.485/0.6; 5@125=0.41/0.55','45@25=3.5/9.5u; 45@125=2.5/9',
    ('TA',3,1,[150,125,25,-55],1,(LIN(.1,.7),LOG(.1,100))),('TA',3,3,[25,125,150],1e6,(LIN(5,45),LOG(1e-7,.1))),('TJ',3,5,(LOG(.1,45),LOG(100,2000)),None),ifrm='10; at rated VR, 20 kHz square wave, TL 72 C',family='onsemi NTSAF545, trench-based Schottky rectifier',**TRENCH)
STAMPED = ['The sheet is stamped discontinued, not recommended for new design.']
FL600 = '600 mm2 of 1 oz copper on an FR-4 board'
on('NTS10100EMFST1G','nts10100emfs','May 2024, Rev. 3',SO8FL,'100 V 10 A trench Schottky rectifier in SO-8FL',100,'10; at rated VR, TC 165 C','200; '+A60,'-55//175',f'theta_K_W 2.0/ junction to case, steady state, {FL600}','10@25=0.650/0.720; 10@125=0.570/0.610; 5@25=0.540/; 5@125=0.500/','100@25=5.0/50u; 100@125=3.8/15; 70@25=1.4/u; 70@125=1.6/',
    ('TA',3,1,[175,150,125,25,-55],1,(LIN(0,1),LOG(.1,100))),('TA',3,3,[25,125,150,175],1e6,(LIN(0,100),LOG(1e-7,1))),('TJ',3,5,None,None),ifrm='20; at rated VR, 20 kHz square wave, TC 163 C',family='onsemi NTS10100EMFS, trench-based Schottky rectifier',notes=STAMPED,**TRENCH)
on('NTS12120EMFST1G','nts12120emfs','May 2024, Rev. 2',SO8FL,'120 V 12 A trench Schottky rectifier in SO-8FL',120,'12; at rated VR, TC 165 C','200; '+A60,'-55//175',f'theta_K_W 2.0/ junction to case, steady state, {FL600}','12@25=0.735/0.83; 12@125=0.588/0.69; 6@25=0.6/; 6@125=0.515/','120@25=3.75/55u; 120@125=3.87/30; 90@25=1.73/u; 90@125=2.4/',
    ('TA',3,1,[175,150,125,25,-55],1,None),('TA',3,3,[25,125,150,175],1e6,(LIN(0,120),LOG(1e-7,1))),('TJ',3,(190,560),(LOG(.1,120),LOG(10,10000)),None),ifrm='24; at rated VR, 20 kHz square wave, TC 163 C',family='onsemi NTS12120EMFS, trench-based Schottky rectifier',notes=STAMPED,
    **TRENCH)
SHEETS['NTS12120EMFST1G']['labels'][190,560] = 'Figure 5 Typical Junction Capacitance'
on('MBR8H100MFST1G','mbr8h100mfs','June 2024, Rev. 5',SO8FL,'100 V 8 A Schottky rectifier in SO-8FL',100,'8.0; at rated VR, TC 165 C','75; '+A60,'-55//175',f"""theta_K_W /2.2 junction to case, steady state, {FL600}
    theta_ja_K_W /53.1 junction to ambient, steady state, {FL600}""",'8@25=0.81/0.90; 8@125=0.68/0.76','100@25=0.06/2u; 100@125=180/300u',
    ('TA',2,1,[175,150,125,25,-40],1,None),('TA',2,3,[-40,25,125,150,175],1e6,(LIN(0,100),LOG(1e-12,1))),('TJ',3,5,None,None),pages=(1,2,2),ifrm='16; at rated VR, 20 kHz square wave, TC 162 C',**TRENCH)
on('NSR1020MW2T1G','nsr1020mw2t1','October 2025, Rev. 4',S477,'20 V 1 A Schottky diode in SOD-323',20,'1; continuous direct current','5; 8.3 ms half sine wave','//125','','1@25=0.54','15@25=40u',
    ('T',2,1,[150,85,25,-45,-55],1e-3,(LIN(0,.6),LOG(1,1000))),('T',2,2,[25,85,125],1,(LIN(0,25),LOG(1,10000))),(None,2,3,None,None),pages=(1,1,2),peak='reverse voltage; peak reverse voltage 30 V',ifrm='2; period 1.5 s, duty cycle 66.7 %',
    rows='vf_0A5_V|2|//0.44|1|IF 500 mA, 25 C\nvf_0A1_V|2|//0.33|1|IF 100 mA, 25 C\nvf_0A01_V|2|//0.26|1|IF 10 mA, 25 C\nvf_0A001_V|2|//0.20|1|IF 1 mA, 25 C\npd_W|1|//200|0.001|TA 25 C, derated by 2.0 mW/C above\ncj_pF|2|/25/29|1|VR 5.0 V, 1.0 MHz, 25 C',words=('Forward Voltage','Leakage Current'),family='onsemi NSR1020MW2, Schottky barrier diode',
    theta_why='The sheet gives no thermal resistance, only 200 mW at 25 C ambient derated by 2.0 mW/C.',notes=['The 150 C reverse curve leaves the figure at about 5 V and is not taken.'])
def ultra(mpn,file,revision,package,what,volts,io,surge,theta,vf,ir,vffig,irfig,cjfig,trr,tfr=None,irm=None,rows='',tj='-65//175',**k):
    """An onsemi ultrafast rectifier: trr the maximum at 1.0 A and 50 A/us, or that and the one at 0.5 A to 1.0 A; tfr the forward recovery time; irm the typical recovery peak."""
    a,b = trr if isinstance(trr,tuple) else (trr,None)
    vr = ', VR 30 V' if file in ('murs120t3','murd320','murd620ct') else ''
    out = [f'trr_ns|2|//{a}|1|IF 1.0 A, di/dt 50 A/us{vr}']
    if b:
        out.append(f"trr_irr_ns|2|//{b}|1|IF 0.5 A, IR 1.0 A, recovered to 0.25 A{vr if file!='murs120t3' else ''}")
    if tfr:
        out.append(f'tfr_ns|2|//{tfr}|1|IF 1.0 A, di/dt 100 A/us, recovery to 1.0 V')
    if irm:
        out.append(f'irm_A|2|/{irm}/|1|peak reverse recovery current, IF 1.0 A, di/dt 50 A/us')
    on(mpn,file,revision,package,what,volts,io,surge,tj,theta,vf,ir,vffig,irfig,cjfig,rows='\n'.join(out+([rows] if rows else [])),**{**dict(family=f"onsemi {k.pop('name',file.upper())}, ultrafast power rectifier"),**k})
MURA = 'theta_K_W /24/ junction to lead, minimum recommended pads on FR-4, printed as PsiJL\ntheta_ja_K_W /216/ junction to ambient, minimum recommended pads on FR-4'
TOP = lambda v:f'\ntheta_jt_K_W /{v}/ junction to case top, minimum recommended pads on FR-4, printed as PsiJCT'
def mura(mpn,file,revision,volts,amps,io2,tl,surge,theta,vf,ir,vft,irt,trr,name,irends=None):
    ultra(mpn,file,revision,SMA,f'{volts} V {amps} A ultrafast rectifier in SMA',volts,f'{amps}.0; TL {tl[amps-1]} C',f'{surge}; '+A60,MURA+theta,f'{amps}.0@25={vf[0]}; {amps}.0@150={vf[1]}',f'{volts}@25={ir[0]}u; {volts}@150={ir[1]}u',
        ('TC',3,3,vft,1,None),('TJ',3,1,irt,1,irends),(None,4,5,None,None),trr,rows=f'if_avg_{tl[2-amps]}C_A|2|//{3-amps}.0|1|TL {tl[2-amps]} C',name=name)
for _v in (50,100):
    mura(f'MURA1{_v//10:02d}T3G','mura105t3','April 2023, Rev. 9',_v,1,2,(155,135),50,'',('0.875','0.66'),('2.0','50'),[175,100,25],[25,100,175],30,'MURA105T3G, MURA110T3G')
    mura(f'MURA2{_v//10:02d}T3G','mura205t3','May 2023, Rev. 9',_v,2,1,(155,135),50,'',('0.94','0.74'),('2.0','50'),[175,100,25],[25,100,175],30,'MURA205T3G, MURA210T3G')
for _v in (150,200):
    mura(f'MURA1{_v//10}T3G','mura115t3','August 2023, Rev. 12',_v,1,2,(155,135),40,TOP(14),('0.875','0.71'),('2.0','50'),[175,150,100,25,-65],[25,100,150,175],35,'MURA115T3G, MURA120T3G')
mura('MURA160T3G','mura160t3','August 2023, Rev. 10',600,1,2,(145,110),30,TOP(16),('1.25','1.05'),('5.0','150'),[150,100,25],[25,100,150],75,'MURA160T3G')
for _v in (300,400):
    mura(f'MURA2{_v//10}T3G','mura230t3','April 2023, Rev. 6',_v,2,1,(150,125),35,'',('1.30','1.05'),('5.0','150'),[175,100,25],[25,100,175],65,'MURA230T3G, MURA240T3G')
mura('MURA260T3G','mura260t3','August 2023, Rev. 9',600,2,1,(145,110),30,'',('1.45','1.20'),('5.0','150'),[175,100,25],[25,100,175],75,'MURA260T3G')
def highest(v):
    return [f'The sheet says of its reverse figure: typical for the highest voltage device of the group, {v} V.']
MURS1 = 'MURS105T3G, 110T3G, 120T3G, 140T3G, 160T3G'
GRID7 = dict.fromkeys(('ir_vs_vr','ir_vs_vr_100C','ir_vs_vr_175C'),'The numbers at the ends of the current axis, 0.004 and 400 uA, do not fit the grid lines between them; read by all grid lines, which are uneven by 5 to 10 %.')
for _v in (50,100):
    ultra(f'MURS1{_v//10:02d}T3G','murs120t3','September 2025, Rev. 21',SMB,f'{_v} V 1 A ultrafast rectifier in SMB',_v,'1.0; continuous, TL 159 C','35; '+A60,'theta_K_W 13 junction to lead, TL 25 C','1.0@25=0.875; 1.0@150=0.71',f'{_v}@25=2.0u; {_v}@150=50u',
        ('TC',4,1,[175,100,25],1,None),('TJ',4,2,[25,100,175],1,None),(None,4,3,None,None),(35,25),25,'0.75',rows='if_dc_139C_A|2|//2.0|1|continuous, TL 139 C',name=MURS1,notes=highest(200))
for _v in (400,600):
    ultra(f'MURS1{_v//10}T3G','murs120t3','September 2025, Rev. 21',SMB,f'{_v} V 1 A ultrafast rectifier in SMB',_v,'1.0; continuous, TL 159 C','35; '+A60,'theta_K_W 13 junction to lead, TL 25 C','1.0@25=1.25; 1.0@150=1.05',f'{_v}@25=5.0u; {_v}@150=150u',
        ('TC',5,6,[175,100,25],1,None),('TJ',5,7,[25,100,175],1,(LIN(0,700),LOG(.00383,387))),(None,5,8,None,None),(75,50),50,'1.60',rows='if_dc_139C_A|2|//2.0|1|continuous, TL 139 C',name=MURS1,cj_to=24,remarks=dict(GRID7,cj_vs_vr='Ends at 24 V, 0.5 pF: above, the line is as thick as its height over the axis (0.24 pF) and runs into it.'),notes=highest(600)+['The printed capacitance curve falls to nearly zero between 24 V and 40 V, which no junction does; take it below about 10 V only.'])
ultra('MURS220T3G','murs220t3','August 2023, Rev. 7',SMB,'200 V 2 A ultrafast rectifier in SMB',200,'2.0; TL 145 C','40; '+A60,'theta_K_W 13 junction to lead\ntheta_ja_K_W 66 junction to ambient, 650 mm2 copper pad, 2 oz','2.0@25=0.95; 2.0@150=0.77','200@25=2.0u; 200@150=50u',
    ('TC',3,1,[175,100,25],1,None),('TJ',3,3,[25,100,175],1,None),(None,4,5,None,None),(35,25),25)
for _v in (300,400):
    ultra(f'MURS2{_v//10}T3G','murs230t3','February 2025, Rev. 12',SMB,f'{_v} V 2 A ultrafast rectifier in SMB',_v,'2.0; TL 125 C','35; '+A60,'theta_K_W 13 junction to lead, TL 25 C','2.0@25=1.30; 2.0@150=1.05',f'{_v}@25=5.0u; {_v}@150=150u',
        ('TC',3,1,[175,100,25],1,None),('TJ',3,3,[25,100,150,175],1,None),(None,4,6,None,None),(65,50),50,rows='if_avg_150C_A|2|//1.0|1|TL 150 C',name='MURS230T3G, MURS240T3G',notes=highest(400)+(['The sheet lists MURS230T3G as discontinued.'] if _v==300 else []))
ultra('MURS260T3G','murs260t3','April 2023, Rev. 7',SMB,'600 V 2 A ultrafast rectifier in SMB',600,'2.0; TL 125 C','35; '+A60,'theta_K_W 13 junction to lead, TL 25 C','2.0@25=1.45; 2.0@150=1.20','600@25=5.0u; 600@150=150u',
    ('TC',2,1,[175,100,25],1,None),('TJ',3,3,[25,100,175],1,None),(None,3,5,None,None),(75,50),50,pages=(1,2,2))
for _v,_t,_t4,_vf,_ir,_f,_r in ((200,140,130,('0.875','0.71','0.89'),('5.0','150'),(3,1,2,5),((35,25),25)),(400,130,115,('1.25','1.05','1.28'),('10','250'),(4,6,7,10),((75,50),50)),(600,130,115,('1.25','1.05','1.28'),('10','250'),(4,6,7,10),((75,50),50))):
    ultra(f'MURS3{_v//10}T3G','murs320t3','November 2025, Rev. 22',SMC,f'{_v} V 3 A ultrafast rectifier in SMC',_v,f'3.0; TL {_t} C','100; '+A60,'theta_K_W 11 junction to lead',f'3.0@25={_vf[0]}; 3.0@150={_vf[1]}; 4.0@25={_vf[2]}',f'{_v}@25={_ir[0]}u; {_v}@150={_ir[1]}u',
        ('TJ',_f[0],_f[1],[175,100,25],1,None),('TJ',_f[0],_f[2],[25,100,175],1,None if _v==200 else (LIN(0,700),LOG(.00346,352))),(None,_f[0],_f[3],None,None),*_r,'0.8',rows=f'if_avg_{_t4}C_A|2|//4.0|1|TL {_t4} C',name='MURS320T3G, 340T3G, 360T3G',remarks={} if _v==200 else GRID7,notes=highest(600) if _v>200 else [])
ultra('MURD320T4G','murd320','January 2025, Rev. 13',tabbed('DPAK',*BOTH),'200 V 3 A ultrafast rectifier in DPAK',200,'3.0; TC 158 C','75; '+A60,"theta_K_W 6 junction to case\ntheta_ja_K_W 80 junction to ambient, minimum recommended pads",'3@25=0.95; 3@125=0.75','200@25=5u; 200@125=500u',
    ('TJ',2,1,[175,150,100,25],1,None),('TJ',2,2,[25,100,150,175],1,None),('TJ',3,6,None,None),(35,25),ifrm='6.0; square wave, duty 0.5, TC 158 C',pages=(1,2,2))
ultra('MURD620CTT4G','murd620ct','October 2025, Rev. 16',tabbed('DPAK',*DUAL),'dual 200 V 3 A per diode ultrafast rectifier, common cathode, in DPAK',200,'3.0; per diode, TC 140 C','50; '+A60,"theta_K_W 9 junction to case\ntheta_ja_K_W 80 junction to ambient, minimum recommended pads",'3@25=1; 3@125=0.96; 6@25=1.2; 6@125=1.13','200@25=5u; 200@125=250u',
    ('TJ',3,1,[175,150,100,25],1,None),('TJ',3,2,[25,100,150,175],1,None),('TJ',4,6,None,None),(35,25),ifrm='6.0; per diode, square wave, duty 0.5, TC 145 C',rows='if_avg_package_A|2|//6.0|1|both diodes, TC 140 C')
for _f,_v,_rev,_p,_th,_vf,_ir,_tr,_n in (('murb1620ct',200,'January 2025, Rev. 8',(2,2,2),'/3',('0.975','0.895'),('5','250'),(35,25),highest(200)),
        ('murb1660ct',600,'June 2024, Rev. 11',(2,2,2),'/2.0',('1.50','1.20'),('10','500'),(60,50),['The sheet lists MURB1660CTT4G as discontinued; NRVUB1660CTT4G is the orderable name.'])):
    ultra(f'{_f.upper()}T4G',_f,_rev,tabbed('D2PAK',*DUAL),f'dual {_v} V 8 A per diode ultrafast rectifier, common cathode, in D2PAK',_v,'8.0; per diode, at rated VR, TC 150 C','100; per diode, '+A60,f'theta_K_W {_th} junction to case, per diode\ntheta_ja_K_W /50 junction to ambient, per diode',
        f'8@25={_vf[0]}; 8@150={_vf[1]}',f'{_v}@25={_ir[0]}u; {_v}@150={_ir[1]}u',('TJ',2,1,[175 if _v==200 else 150,100,25],1,(LIN(.2,1.2) if _v==200 else LIN(.4,1.8),LOG(.1,100))),('TJ',2,2,[25,100,175 if _v==200 else 150],1,(LIN(0,200) if _v==200 else LIN(100,600),LOG(.01,1e4))),('TJ',3,6,(LOG(1,100),LOG(10,1000)),None),_tr,
        ifrm='16; per diode, at rated VR, 20 kHz square wave, TC 150 C',rows='if_avg_package_A|2|//16|1|both diodes, at rated VR, TC 150 C',name=_f.upper(),notes=_n)
for _m,_v,_t,_vf,_ir,_f,_r in (('MUR110G',100,130,('0.875','0.710'),('2.0','50'),(3,1,2,5),((35,25),25)),('MUR120G',200,130,('0.875','0.710'),('2.0','50'),(3,1,2,5),((35,25),25)),
        ('MUR140RLG',400,120,('1.25','1.05'),('5.0','150'),(4,6,7,10),((75,50),50)),('MUR160G',600,120,('1.25','1.05'),('5.0','150'),(4,6,7,10),((75,50),50))):
    ultra(_m,'mur120','September 2025, Rev. 13',DO41,f'{_v} V 1 A ultrafast rectifier in DO-41',_v,f'1.0; square wave, TA {_t} C, mounting method 3','35; '+A60,'',f'1.0@25={_vf[0]}; 1.0@150={_vf[1]}',f'{_v}@25={_ir[0]}u; {_v}@150={_ir[1]}u',
        ('TJ',_f[0],_f[1],[175,100,25],1,(LIN(.3,1.3 if _v<300 else 2.3),LOG(.01,10))),('TJ',_f[0],_f[2],[25,100,175],1,None if _v<300 else (LIN(0,700),LOG(.004,400))),('TJ',_f[0],_f[3],None if _v<300 else (LIN(0,50),LOG(2,20)),None),*_r,'0.85',name='MUR105 to MUR160',notes=highest(200 if _v<300 else 600),
        rows='theta_ja_K_W|5|/50/|1|junction to ambient, still air, mounting method 3: leads 3/8 inch, on 1.5 x 1.5 inch copper surface\\ntheta_ja_short_K_W|5|/52/|1|junction to ambient, still air, mounting method 1, leads 1/8 inch\\ntheta_ja_long_K_W|5|/87/|1|junction to ambient, still air, mounting method 2, vector pins, leads 1/2 inch'.replace('\\n','\n'),
        theta_why='The sheet gives junction to ambient for three mountings only, no resistance to lead.')
S369AS = dict(name='DPAK-3 (TO-252, onsemi CASE 369AS)',body_mm=[6.54,6.1,2.39],pins={'1':'K (cathode)','3':'A (anode)','4':'K (cathode, tab)'},
    lands_mm=[[1,-2.286,4.1125,1.25,2.85],[3,2.286,4.1125,1.25,2.85],[4,0,-2.2875,5.55,6.5]],loc='case outline 369AS "Recommended mounting footprint": tab 5.55 x 6.50 mm, leads 1.250 x 2.85 mm at 4.572 pitch, 6.40 between the middles of tab and leads; body nominal, height the maximum (nominal 2.29)',
    note='Diode version: no centre lead. Origin at the middle of the 11.075 mm the lands span.')
S418BK = dict(name='D2PAK-2L (TO-263-2L, onsemi CASE 418BK)',body_mm=[10.16,8.69,4.83],pins={'1':'K (cathode)','2':'A (anode)','3':'K (cathode, tab)'},
    lands_mm=[[1,-2.54,6.4125,1.05,3.8],[2,2.54,6.4125,1.05,3.8],[3,0,-3.5875,10.67,9.45]],loc='case outline 418BK "Land pattern recommendation": tab 10.67 x 9.45 mm, leads 1.05 x 3.80 at 5.08 pitch, 10.00 between the middles of tab and leads; body nominal, height the maximum (nominal 4.57)',
    note='Origin at the middle of the 16.625 mm the lands span.')
def sic(mpn,revision,volts,io,io2,ifsm,ifm,theta,vf,ir,qc,cj,vffig,irfig,qcfig,cjfig,pages=(1,2,2),ifrm=None,rows='',package=S369AS,**k):
    """An onsemi silicon carbide Schottky diode: the table gives VF and IR at 25, 125 and 175 C, the charge at one voltage and the capacitance at three."""
    amps,v = io.split(';')[0],str(volts)
    t = lambda q,x:'; '.join(f'{x}@{t}={y}' for t,y in zip((25,125,175),q.split()))
    (q,qv),c = qc,cj.split()
    file = mpn.lower()
    out = [f'if_avg_{"135C" if "@" not in io2 else io2.split("@")[1]+"C"}_A|{pages[0]}|//{io2.split("@")[0]}|1|continuous, TC {(io2+"@135").split("@")[1]} C',f'ifsm_10us_A|{pages[0]}|//{ifm[0]}|1|pulse of 10 us, TC 25 C',f'ifsm_10us_150C_A|{pages[0]}|//{ifm[1]}|1|pulse of 10 us, TC 150 C',f'qc_{qv}V_nC|2|/{q}/|1|total capacitive charge, VR {qv} V, 25 C']
    out += [f'cj{"" if not i else "_"+w[0]+"V"}_pF|2|/{w[1]}/|1|total capacitance, VR {w[0]} V, 100 kHz, 25 C' for i,w in enumerate(x.split('=') for x in c)]
    on(mpn,file,revision,package,f'{volts} V {float(amps):g} A silicon carbide Schottky diode in {package["name"].split(" (")[0]}',volts,io,ifsm,'-55//175',f'theta_K_W {theta} junction to case',t(vf,amps),t(ir,v),vffig,irfig,cjfig,ifrm=ifrm,rows='\n'.join(out+([rows] if rows else [])),pages=pages,
        peak='peak repetitive reverse voltage',words=('Forward Characteristics','Reverse Characteristics'),family=f'onsemi {mpn}, silicon carbide (SiC) Schottky diode',crossed=True,even=.2,**k)
    SHEETS[mpn]['qc'] = (qcfig[0],f'Figure {qcfig[1]}',qcfig[2])
    SHEETS[mpn]['labels'][f'Figure {qcfig[1]}'] = f'Figure {qcfig[1]} Capacitive Charge vs. Reverse Voltage'
HALF = 'half sine pulse of 8.3 ms, TC 25 C'
ALLT = [-55,25,75,125,175]
sic('FFSD0665B','December 2023, Rev. 5',650,'6.0; continuous, TC 154 C','9.1','28; '+HALF,(493,442),'2.0','1.38/1.7 1.53/2.0 1.67/2.4','0.5/40u 1.0/80u 2.0/160u',(16,400),'1=259 200=29 400=22',('TJ',3,1,ALLT,1,None),('TJ',3,2,ALLT,1e6,(LIN(0,650),LOG(1e-9,1e-6))),(3,5,None),('',3,6,None,None),rows='eas_J|1|//24.5|0.001|single pulse avalanche, 25 C, 9.9 A, 0.5 mH')
EAS = 'eas_J|{}|//{}|0.001|single pulse avalanche, 25 C, {} A, 0.5 mH'.format
SICB = '1.38/1.7 1.6/2.0 1.72/2.4'
SICA = '1.45/1.75 1.7/2.0 2.0/2.4'
IRB = '0.5/40u 1.0/80u 2.0/160u'
IRA = '/200u /300u /400u'
def sicfigs(irscale,irx,iry,qx,qy,cjy,cj=(3,6),vfends=None):
    """The figure page they share: 1 forward, 2 reverse, 5 or 6 the charge, 6 or 7 the capacitance."""
    return ('TJ',3,1,ALLT,1,vfends),('TJ',3,2,ALLT,irscale,(irx,iry)),(3,cj[1]-1,(LIN(0,qx),LIN(0,qy))),('',*cj,(LOG(.1,qx),LOG(*cjy)),None)
sic('FFSD0865B','December 2023, Rev. 5',650,'8.0; continuous, TC 153 C','11.6','42; '+HALF,(577,538),'1.64','1.39/1.7 1.55/2.0 1.71/2.4',IRB,(22,400),'1=336 200=39 400=30',*sicfigs(1e6,LIN(100,650),LOG(1e-9,1e-6),650,30,(10,1000)),rows=EAS(1,33,11.5))
sic('FFSD1065B','December 2023, Rev. 5',650,'10; continuous, TC 150 C','13.5','45; '+HALF,(650,570),'/1.53',SICB,'0.5/40u 1/80u 2/160u',(25,400),'1=424 300=39 600=35',*sicfigs(1e6,LIN(200,650),LOG(1e-9,1e-5),650,40,(10,1000)),pages=(2,2,2),rows=EAS(2,49,14),boxed={'Figure 6':((360.8,510.5,516.4,640.1),1)})
sic('FFSB0665B','October 2023, Rev. 3',650,'6.0; continuous, TC 150 C','8.0','45; '+HALF,(523,467),'/2.46','1.38/1.7 1.53/2.0 1.67/2.4',IRB,(16,400),'1=259 200=29 400=22',*sicfigs(1e6,LIN(0,650),LOG(1e-9,1e-6),650,25,(10,1000)),rows=EAS(1,24.5,9.9),package=S418BK)
sic('FFSB0865B','October 2023, Rev. 3',650,'8.0; continuous, TC 147 C','10.1','56; '+HALF,(577,533),'/2.05','1.39/1.7 1.55/2.0 1.71/2.4',IRB,(22,400),'1=336 200=39 400=30',*sicfigs(1e6,LIN(100,650),LOG(1e-9,1e-6),650,30,(10,1000)),rows=EAS(1,33,11.5),package=S418BK)
sic('FFSB1065B','October 2023, Rev. 2',650,'10; continuous, TC 146 C','27@25','45; '+HALF,(650,570),'/1.9',SICB,'0.5/40u 1/80u 2/160u',(25,400),'1=421 200=46 400=35',*sicfigs(1e6,LIN(200,650),LOG(1e-9,1e-5),650,40,(10,1000)),pages=(2,2,2),rows=EAS(2,49,14),package=S418BK)
sic('FFSB2065B','October 2023, Rev. 3',650,'20; continuous, TC 142 C','22.8','84; '+HALF,(882,798),'/0.98',SICB,'0.5/40u 1/80u 2/160u',(51,400),'1=866 300=80 600=70',*sicfigs(1e6,LIN(100,650),LOG(1e-9,1e-5),650,90,(50,2000)),pages=(2,2,2),rows=EAS(2,94,19.4),package=S418BK,notes=['The capacitance axis is printed 50 to 5000 pF, but the decade marks and the table put its top at 2000 pF; read so.'],boxed={'Figure 6':((343.1,526.8,534.6,680.4),.9)})
sic('FFSD08120A','December 2023, Rev. 6',1200,'8; continuous, TC 168 C','22.5','77; '+HALF,(530,480),'/0.57',SICA,IRA,(55,800),'1=538 400=50 800=40',*sicfigs(1,LIN(200,1200),LOG(1e-3,10),1000,80,(10,5000),(4,7)),pages=(2,2,2),ifrm='45; half sine pulse of 8.3 ms',rows=EAS(2,80,18))
sic('FFSD10120A','December 2023, Rev. 6',1200,'10; continuous, TC 164 C','22','90; '+HALF,(850,800),'/0.53',SICA,IRA,(62,800),'1=612 400=58 800=47',*sicfigs(1,LIN(200,1200),LOG(1e-3,10),1000,80,(10,5000),(4,7)),pages=(2,2,2),ifrm='35; half sine pulse of 8.3 ms',rows=EAS(2,100,20))
sic('FFSB10120A','October 2023, Rev. 3',1200,'10; continuous, TC 164 C','21','90; '+HALF,(850,800),'/0.53',SICA,IRA,(62,800),'1=612 400=58 800=47',*sicfigs(1,LIN(200,1200),LOG(1e-3,10),1000,80,(10,5000),vfends=(LIN(0,4),LIN(0,10))),pages=(2,2,2),ifrm='35; half sine pulse of 8.3 ms',rows=EAS(2,100,20),package=S418BK,doubts=[dict(kind='figure',keys=['vf_vs_if','vf_vs_if_125C','vf_vs_if_175C'],says='Figure 1: the labels of the voltage axis stand wider apart than its grid lines, so that 4 V lies outside the frame. Read by the grid the curves are those of FFSD10120A, whose labels do meet the grid.',used='the grid, the frame ending at 4 V')])
sic('FFSB20120A','October 2023, Rev. 3',1200,'20; continuous, TC 157 C','32','135; '+HALF,(1190,990),'/0.45',SICA,IRA,(120,800),'1=1220 400=111 800=88',*sicfigs(1,LIN(200,1200),LOG(1e-3,10),1000,150,(50,5000),vfends=(LIN(0,3),LIN(0,20))),pages=(2,2,2),ifrm='74; half sine pulse of 8.3 ms',rows=EAS(2,200,29),package=S418BK,doubts=[dict(kind='figure',keys=['vf_vs_if','vf_vs_if_125C','vf_vs_if_175C'],says='Figure 1: the labels of the voltage axis stand wider apart than its grid lines, so that 3 V lies outside the frame. Read by the grid the 175 C curve meets the table (1.96 V against 2.0 V), read by the labels it does not (1.8 V).',used='the grid, the frame ending at 3 V')])
# the maker's own models, by the file name onsemi serves them under
for _m in 'mbrs130lt3 mbrs140t3 mbrs190t3 mbrs230lt3 mbrs240lt3 mbrs260t3 mbrs2040lt3 mbrs410lt3 mbrs3100t3 mbra120et3 mbra160t3 mbra210et3 mbra210lt3 mbr140sft1 mura160t3 murs140t3 murs220t3 murs230t3 murs240t3 murs340t3 murs360t3'.split():
    SHEETS[_m.upper()+'G']['model'] = _m
for _m in 'mbrd320 mbrd350 mbrd640ct mbrd650ct mbrd660ct mbrd835l mbrb2545ct mbrb20100ct murb1660ct'.split():
    SHEETS[_m.upper()+'T4G']['model'] = _m
SHEETS['MBRB4030T4G']['model_why'] = "onsemi's library file mbrb4030.lib holds the model of another part, Dmbrb3030ctt4; it is not taken."
# Microdiode (MDD): one page of ratings with merged cells, one of figures that group the voltages, one with the pads
def pads(name,body,a,b,c,loc):
    return dict(name=name,body_mm=body,pins=KA,lands_mm=TWO(c,b,a),loc=f'p. 3 "Suggested Pad Layout": A {a}, B {b}, C {c} mm between centres; {loc}',note=CATHODE1)
MDD_SMA = pads('SMA (DO-214AC, MDD)',[4.15,2.55,2.45],1.68,1.52,3.93,'p. 1 body, middles of the printed limits, height the maximum (1.85-2.45 mm)')
MDD_SMC = pads('SMC (DO-214AB, MDD)',[6.8,5.925,2.65],4.3,4.1,7.9,'p. 1 body, middles of the printed limits, height the maximum (2.00-2.65 mm)')
def mdd(mpn,file,revision,package,volts,amps,knee,surge,theta,tj,vf,ir,hot,cj,cjp,forward,place,reverse,rows='',vfcap='Fig.3 Typical Forward Characteristic',ircap='Fig.2 Typical Reverse Characteristics',cjcap='Fig.4 Typical Junction Capacitance',
        irends=None,irunit=1000,pad='5.0 x 5.0 cm copper pads',kind='Schottky',family='',forced=None,**k):
    """forward: how many curves the forward figure holds, place: this part's from the lowest voltage up; reverse: the temperatures of the leakage curves from the lowest up, None another part's."""
    out = [f'vrrm_V|1|//{volts}|1|repetitive peak and DC blocking',f'if_avg_A|1|//{amps}|1|average forward rectified; {knee}',f'ifsm_A|1|//{surge}|1|8.3 ms half sine on rated load',f'theta_K_W|1|/{theta}/|1|junction to ambient, {pad}; no junction-to-lead value',
        f'theta_ja_K_W|1|/{theta}/|1|junction to ambient, {pad}',f'tj_max_C|1|-55//{tj}|1|operating',f'vf_V|1|//{vf}|1|IF {amps} A, 25 C',f'ir_uA|1|//{ir}|{irunit}|VR {volts} V, 25 C',f'ir_{hot[1]}C_uA|1|//{hot[0]}|{irunit}|VR {volts} V, {hot[1]} C',f'cj_pF|1|/{cj}/|1|VR 4.0 V, 1 MHz']
    f = lambda c:'^^'+c
    amp = float(amps)
    series({mpn:{}},**{**dict(maker='MDD (Microdiode)',file=file,revision=revision,package=package,rows='\n'.join(out+([rows] if rows else [])),ambient=dict(vf='',ir='TJ',cj='TJ'),labels={f(c):c for c in (vfcap,ircap,cjcap)},percent=True,
        vf=(2,f(vfcap),[25],1,forced and forced[1]),vf_place=(forward,place),ir=(2,f(ircap),reverse,1,irends),cj=(2,f(cjcap),None),cj_count=cjp[0],cj_place=cjp[1],fit=(amp/10,amp),what=f'{volts} V {amp:g} A {kind} rectifier in {package["name"].split(" (")[0]}',
        family=f'MDD {family}',**({'boxed':{f(vfcap):(forced[0],1.5)}} if forced else {})),**k})
UPPER,LOWER,ALL3 = [None,25,None,75,None,100],[25,None,75,None,100,None],[25,75,100]
METAL = ', Schottky barrier rectifier (metal silicon junction, majority carrier)'
MERGED = 'The forward figure draws 25 C only, one curve for each group of voltages; the table cells are merged the same way: '
for _n,_v,_vf,_ir,_hot,_cj,_pl in (('2',20,'0.55','0.3','10.0',110,0),('3',30,'0.55','0.3','10.0',110,0),('5',50,'0.70','0.3','10.0',80,1),('6',60,'0.70','0.3','10.0',80,1),('8',80,'0.85','0.2','5.0',80,2),('10',100,'0.85','0.2','5.0',80,2),('150',150,'0.9','0.1','2.0',80,3),('200',200,'0.9','0.1','2.0',80,3)):
    mdd('SS1'+_n,'C2480','SS12 THRU SS1200, Rev:2025A5',MDD_SMA,_v,'1.0','Fig. 1 holds it to a case temperature of 100 C',25,'90.0',150,_vf,_ir,(_hot,100),_cj,(2,1 if _v<50 else 0),4,_pl,UPPER if _v<80 else LOWER,family='SS12 to SS1200'+METAL,
        notes=[MERGED+'SS12 to SS14, SS15 and SS16, SS18 and SS110, SS1150 and SS1200. The leakage figure has one pair of curves for SS12 to SS16 and one for SS18 to SS1200, against percent of the rated voltage.'])
for _n,_v,_vf,_ir,_hot,_cj,_pl in (('2',20,'0.55','0.5','5',220,0),('3',30,'0.55','0.5','5',220,0),('4',40,'0.55','0.5','5',220,0),('6',60,'0.70','0.5','5',80,1),('8',80,'0.85','0.3','3',80,2),('150',150,'0.95','0.3','3',80,3),('200',200,'0.95','0.3','3',80,3)):
    mdd('SS2'+_n,'C14996','SS22 THRU SS2200, Rev:2024A4',MDD_SMA,_v,'2.0','Fig. 1 holds it to a case temperature of 100 C',50,'80.0',125 if _v<60 else 150,_vf,_ir,(_hot,100),_cj,(2,1 if _v<60 else 0),4,_pl,UPPER if _v<60 else LOWER,family='SS22 to SS2200'+METAL,
        notes=[MERGED+'SS22 to SS24, SS26, SS28 and SS210, SS2150 and SS2200. SS25 has no record: the figures put it with SS22 to SS24, the table with SS26. The leakage figure splits between SS25 and SS26, the leakage limits between SS26 and SS28.'])
for _n,_v,_vf,_cj,_pl in (('2',20,'0.55',500,0),('3',30,'0.55',500,0),('6',60,'0.70',300,1),('8',80,'0.85',300,2),('10',100,'0.85',300,2),('150',150,'0.85',300,2),('200',200,'0.85',300,2)):
    mdd('SS5'+_n,'C22452','SS52 THRU SS5200, Rev:2024A4',MDD_SMA,_v,'5.0','Fig. 1 holds it to a case temperature of 75 C',120,'60.0',125 if _v<60 else 150,_vf,'1.0',('50',100),_cj,(2,1 if _v<60 else 0),3,_pl,ALL3,family='SS52 to SS5200'+METAL,
        forced=((85.42,378.81,251.,498.07),(LIN(0,2),LOG(.1,30))),notes=[MERGED+'SS52 to SS54, SS56, SS58 to SS5200. SS55 has no record: the figures put it with SS52 to SS54, the table with SS56.'])
for _n,_v,_s,_vf,_cj,_pl in (('2',20,175,'0.55',600,0),('3',30,175,'0.55',600,0),('4',40,175,'0.55',600,0),('6',60,175,'0.70',400,1),('8',80,150,'0.85',400,2),('10',100,150,'0.85',400,2),('150',150,150,'0.85',400,2),('200',200,150,'0.85',400,2)):
    mdd('SS5'+_n+'C','C24138','SS52C THRU SS5200C, Rev:2024A3',MDD_SMC,_v,'5.0','derated with the case temperature in Fig. 1',_s,'35',125 if _v<60 else 150,_vf,'1.0',('50',100),_cj,(2,1 if _v<60 else 0),3,_pl,ALL3,family='SS52C to SS5200C'+METAL,
        forced=((76.9,385.16,248.7,508.8),(LIN(0,2),LOG(.1,30))),notes=[MERGED+'SS52C to SS54C, SS56C, SS58C to SS5200C. SS55C has no record: the legends of the forward and capacitance figures do not name it.'])
for _n,_v,_vf,_pl in (('A',50,'1',0),('B',100,'1',0),('C',150,'1',0),('D',200,'1',0),('E',300,'1.25',1),('G',400,'1.25',1),('J',600,'1.7',2)):
    mdd('ES1'+_n,'C445494','ES1A THRU ES1J, Rev:2024A3',MDD_SMA,_v,'1.0','derated with the case temperature in Fig. 2',30,'75.0',150,_vf,'5',('100',125),'15.0',(1,0),3,_pl,[25,75,125],rows='trr_ns|1|//35|1|IF 0.5 A, IR 1.0 A, recovered to 0.25 A',
        vfcap='Fig.4 Typical Forward Characteristics',ircap='Fig.3 Typical Reverse Characteristics',cjcap='Fig.5 Typical Junction Capacitance',irends=(LIN(0,100),LOG(.1,300)),irunit=1,pad='2.54 x 2.54 cm copper pads',kind='super fast',
        family='ES1A to ES1J, super fast recovery rectifier (glass passivated chip)',notes=['The forward figure draws 25 C only, one curve for each of ES1A to ES1D, ES1E and ES1G, and ES1J.'])
# Vishay General Semiconductor by LCSC's copies: the ratings on p. 1, tables on p. 2, figures on p. 3
ASSIGNED = 'Pin numbers assigned here (cathode = 1).'
VG_SMC = dict(name='SMC (DO-214AB), Vishay outline',body_mm=[7.11,6.22,2.62],pins=KA,lands_mm=TWO(6.41,1.72,3.2),loc='p. 4 mounting pad layout: pad width 1.52 mm min, height 3.20 mm min, gap 4.69 mm max, 8.13 mm over both; body maxima',note='Gap and extent give a pad width of 1.72 mm. '+ASSIGNED)
VG_SMA = dict(name='SMA (DO-214AC), Vishay outline',body_mm=[4.5,2.79,2.29],pins=KA,lands_mm=TWO(3.58,1.7,1.68),loc='p. 3 mounting pad layout: pad width 1.52 mm min, height 1.68 mm min, gap 1.88 mm max, 5.28 mm over both; body maxima',note='Gap and extent give a pad width of 1.70 mm. '+ASSIGNED)
VG_MICRO = dict(name='MicroSMP (DO-219AD), Vishay outline',body_mm=[2.3,1.4,.73],pins=KA,lands_mm=[[1,-.65,0,2.,1.1],[2,1.25,0,.8,.8]],loc='p. 3 mounting pad layout: cathode pad 2.00 x 1.10 mm, gap 0.50 mm, anode pad 0.80 x 0.80 mm; body maxima',note='Origin at the middle of the 3.30 mm the lands span. '+ASSIGNED)
VG_SLIM = dict(name='SlimSMA (DO-221AC), Vishay outline',body_mm=[4.35,2.7,1.],pins=KA,lands_mm=TWO(4.32,1.2,1.52),loc='p. 4 mounting pad layout: pads 1.20 mm min x 1.52 mm min, gap 3.12 mm max, 5.52 mm over both; body maxima',note=ASSIGNED)
def vsh(mpn,file,revision,package,what,volts,io,surge,tj,theta,vf,ir,cj,vffig,irfig,cjfig=5,rows='',irunit=1000,**k):
    """vf, ir: 'amperes@temperature=typ/max; ...', the rated point first. vffig: (letters, temperatures); irfig the same, lowest curve first."""
    amps = io.split(';')[0]
    out = [f'vrrm_V|1|//{volts}|1|repetitive peak reverse voltage',f'if_avg_A|1|//{amps}|1|{io.split("; ")[1]}',f'ifsm_A|1|//{surge.split("; ")[0]}|1|{surge.split("; ")[1]}',f'tj_max_C|1|{tj}|1|operating junction',*([f'cj_pF|2|/{cj}/|1|VR 4.0 V, 1 MHz, 25 C'] if cj else [])]
    for line in theta.strip().splitlines():
        key,v,c = line.strip().split(' ',2)
        out.append(f'{key}|2|/{v}/|1|{c}')
    for q,sym,unit,items in (('vf','IF','A',vf),('ir','VR','V',ir)):
        rated = items.split('@')[0]
        for item in items.split('; '):
            at,v = item.split('=')
            x,t = at.split('@')
            small = v.endswith('u')
            v = v.rstrip('u')
            out.append(f"{q}{'' if x==rated else '_'+x.replace('.',unit)+('' if '.' in x else unit)}{'' if t=='25' else f'_{t}C'}_{'V' if q=='vf' else 'uA'}|2|/{v if '/' in v else '/'+v}|{1 if q=='vf' or small else 1000}|{sym} {x} {unit}, {t} C")
    cap = lambda n:f'Fig. {n} -'
    series({mpn:{}},**{**dict(maker='Vishay',file=file,revision=revision,package=package,rows='\n'.join(out+([rows] if rows else [])),ambient=dict(vf=vffig[0],ir=irfig[0],cj='TJ'),percent=True,what=what,
        labels={cap(3):'Fig. 3 Typical Instantaneous Forward Characteristics',cap(4):'Fig. 4 Typical Reverse Characteristics',cap(cjfig):f'Fig. {cjfig} Typical Junction Capacitance'},
        vf=(3,cap(3),vffig[1],1,None),ir=(3,cap(4),irfig[1],irunit,None),cj=(3,cap(cjfig),None),fit=(float(amps)/10,float(amps))),**k})
SINE = '8.3 ms single half sine wave on rated load'
TL_FIG = 'average forward rectified, at the lead temperature of Fig. 1'
for _n,_v in (('A',50),('B',100),('C',150),('D',200)):
    vsh(f'ES3{_n}-E3/57T','C68337','ES3A to ES3D, 21-Jul-17, document 88589',VG_SMC,f'{_v} V 3 A ultrafast rectifier in SMC (DO-214AB)',_v,'3.0; average forward rectified, TL 100 C','100; '+SINE,'-55//150','theta_K_W 12 junction to lead, 8.0 x 8.0 mm copper pads\ntheta_ja_K_W 47 junction to ambient, 8.0 x 8.0 mm copper pads',
        '3.0@25=0.90',f'{_v}@25=10u; {_v}@100=500u','45',('TJ',[150,125,100,25]),('TJ',[25,100,125,150]),irunit=1,family='Vishay ES3A, ES3B, ES3C, ES3D, surface mount ultrafast plastic rectifier (glass passivated)',
        rows='trr_ns|2|//30|1|IF 3.0 A, VR 30 V, dI/dt 50 A/us, to 10 % of IRM, TJ 25 C\ntrr_100C_ns|2|//50|1|IF 3.0 A, VR 30 V, dI/dt 50 A/us, to 10 % of IRM, TJ 100 C\ntrr_irr_ns|2|//20|1|IF 0.5 A, IR 1.0 A, recovered to 0.25 A\nqrr_nC|2|//15|1|IF 3.0 A, VR 30 V, dI/dt 50 A/us, TJ 25 C\nqrr_100C_nC|2|//35|1|IF 3.0 A, VR 30 V, dI/dt 50 A/us, TJ 100 C')
for _n,_v,_w in (('F',300,225),('G',400,300)):
    vsh(f'ES3{_n}-E3/57T','C145198','ES3F, ES3G, 25-Feb-16, document 88590',VG_SMC,f'{_v} V 3 A ultrafast rectifier in SMC (DO-214AB)',_v,'3.0; average forward rectified, TL 110 C','100; '+SINE,'-55//150','theta_K_W 15 junction to lead, 5.0 x 5.0 mm land areas\ntheta_ja_K_W 50 junction to ambient, 5.0 x 5.0 mm land areas',
        '3.0@25=1.1',f'{_w}@25=10u; {_w}@100=350u','30',('TJ',[150,125,100,25]),('TJ',[25,100,125,150]),6,irunit=1,family='Vishay ES3F, ES3G, surface mount ultrafast plastic rectifier (glass passivated)',
        rows=f'vr_work_V|1|//{_w}|1|working peak reverse voltage, at which the leakage is stated\ntrr_ns|2|//50|1|IF 1.0 A, VR 30 V, dI/dt 100 A/us, to 0.1 IRM\ntrr_irr_ns|2|//35|1|IF 0.5 A, IR 1.0 A, recovered to 0.25 A\nirm_A|2|//3.0|1|peak reverse recovery current, IF 1.0 A, VR 30 V, dI/dt 100 A/us\nqrr_nC|2|//50|1|IF 1.0 A, VR 30 V, dI/dt 100 A/us')
for _n,_v in (('2',20),('3',30),('4',40),('5',50),('6',60)):
    _low = _v<50
    vsh(f'SS1{_n}-E3/61T','C47460','SS12 to SS16, 04-Aug-15, document 88746',VG_SMA,f'{_v} V 1 A Schottky rectifier in SMA (DO-214AC)',_v,'1.0; '+TL_FIG,'40; '+SINE,'-65//150','theta_K_W 28 junction to lead, 5.0 x 5.0 mm copper pads\ntheta_ja_K_W 88 junction to ambient, 5.0 x 5.0 mm copper pads',
        f"1.0@25={'0.50' if _low else '0.75'}",f"{_v}@25=0.2; {_v}@100={'6.0' if _low else '5.0'}",'',('TJ',[150,None,25,None] if _low else [None,150,None,25]),('TJ',[None,25,None,75,None,None,125,150] if _low else [25,None,75,None,125,150,None,None]),
        family='Vishay SS12, SS13, SS14, SS15, SS16, surface mount Schottky barrier rectifier',rows='dv_dt_kV_us|1|//10|1|at rated VR',even=.1,cj_count=2,cj_place=1 if _low else 0,
        notes=['The figures draw one curve for SS12 to SS14 (solid) and one for SS15 and SS16 (broken).'])
for _v,_n in ((50,5),(60,6)):
    vsh(f'MSS1P{_n}-M3/89A','C2927415','MSS1P5, MSS1P6, 03-Aug-2020, document 89018',VG_MICRO,f'{_v} V 1 A Schottky rectifier in MicroSMP (DO-219AD)',_v,'1.0; '+TL_FIG.replace('lead','')
        .replace('  ',' '),'25; '+SINE,'-55//150','theta_K_W 30 junction to lead (terminal of the cathode band), 6.0 x 6.0 mm copper pads\ntheta_ja_K_W 125 junction to ambient, 6.0 x 6.0 mm copper pads\ntheta_jc_K_W 40 junction to the top centre of the body',
        '1.0@25=0.56/0.68; 1.0@125=0.52/0.60; 0.5@25=0.45/; 0.5@125=0.40/',f'{_v}@25=20/150u; {_v}@125=7.0/12','40',('TJ',[150,125,25,-40]),('TJ',[-40,25,125,150]),family='Vishay MSS1P5, MSS1P6, surface mount Schottky barrier rectifier')
TMBS = 'surface mount TMBS (trench MOS barrier Schottky) rectifier'
THIN = 'theta_K_W 20 junction to mount, FR-4, 2 oz standard footprint\ntheta_ja_K_W 130 junction to ambient, free air, FR-4, 2 oz standard footprint'
SINE10 = '10 ms single half sine wave on rated load'
vsh('V1P6-M3/H','C3757499','V1P6, 03-Aug-2020, document 87524',VG_MICRO,'60 V 1 A trench Schottky rectifier in MicroSMP (DO-219AD)',60,'1.0; direct forward current','25; '+SINE10,'-40//150',THIN,'1.0@25=0.52/0.60; 1.0@125=0.45/0.53; 0.5@25=0.45/; 0.5@125=0.35/','60@25=0.15; 60@125=1/5','130',
    ('TJ',[150,125,100,25,-40]),('TJ',[-40,25,100,125,150]),family='Vishay V1P6, '+TMBS,notes=['The thermal table of this sheet is headed V1PM10.'])
vsh('V1PM10-M3/H','C5299675','V1PM10, 03-Aug-2020, document 87664',VG_MICRO,'100 V 1 A trench Schottky rectifier in MicroSMP (DO-219AD)',100,'1.0; direct forward current','25; '+SINE10,'-40//175',THIN,'1.0@25=0.69/0.77; 1.0@125=0.58/0.66; 0.5@25=0.58/; 0.5@125=0.50/','100@25=50u; 100@125=0.5/1.5; 70@25=1/u; 70@125=0.2/','100',
    ('TA',[175,150,125,100,25,-40]),('TA',[-40,25,100,125,150,175]),family='Vishay V1PM10, '+TMBS,cj_count=2,cj_place=1)
vsh('VSSAF510-M3/H','C7149668','VSSAF510, 04-May-2018, document 87610',VG_SLIM,'100 V 5 A trench Schottky rectifier in SlimSMA (DO-221AC)',100,'5.0; average forward rectified, on 30 x 30 mm pad area','100; '+SINE10,'-40//150','theta_K_W 12 junction to mount, 30 x 30 mm pad area\ntheta_ja_K_W 115 junction to ambient, free air, recommended pads, 2 oz',
    '5.0@25=0.66/0.75; 5.0@125=0.59/0.68; 2.5@25=0.54/; 2.5@125=0.48/','100@25=0.5; 100@125=5/20; 70@25=0.01/; 70@125=2/','440',('TA',[150,125,100,25]),('TA',[25,100,125,150]),family='Vishay VSSAF510, '+TMBS,rows='if_avg_free_air_A|1|//2.2|1|free air, recommended copper pads')
# JSCJ (Jiangsu Changjing) switching duals: one sheet, three pinnings
for _m,_k,_pins in (('BAW56','common anode',{'1':'K1 (cathode 1)','2':'K2 (cathode 2)','3':'A (common anode)'}),('BAV70','common cathode',{'1':'A1 (anode 1)','2':'A2 (anode 2)','3':'K (common cathode)'}),
        ('BAV99','two in series',{'1':'A1 (anode of diode 1)','2':'K2 (cathode of diode 2)','3':'K1 A2 (cathode of diode 1, anode of diode 2)'})):
    series({_m:{}},maker='JSCJ',file='C68978',revision='Rev. 2.1',family='JSCJ BAW56, BAV70 and BAV99, switching diode',what=f'70 V 200 mA dual switching diode, {_k}, in SOT-23',ambient='Ta',fit=(.01,.2),
        package=dict(name='SOT-23 (JSCJ)',body_mm=[2.9,1.3,1.15],pins=_pins,lands_mm=[[1,-.95,1.01,.6,.8],[2,.95,1.01,.6,.8],[3,0,-1.01,.6,.8]],loc='p. 3 "SOT-23 Suggested Pad Layout": pads 0.60 x 0.80 mm, 1.90 between pins 1 and 2, 2.02 between the rows; body D, E middles, height A the maximum (0.90-1.15)',
            note='Top view, y down, origin at the pattern centre. The sheet does not say whether its ratings are for one diode or both.'),
        rows="""vrrm_V|1|//70|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//200|0.001|forward current; no average rectified rating is given
ifsm_A|1|//2.0|1|non-repetitive peak, 8.3 ms
pd_W|1|//225|0.001|Ta 25 C
theta_K_W|1|/26/|1|junction to case
theta_ja_K_W|1|/556/|1|junction to ambient
tj_max_C|1|-55//150|1|operating and storage
v_br_V|1|70//|1|IR 100 uA
vf_V|1|//1.25|1|IF 150 mA, 25 C
vf_50mA_V|1|//1|1|IF 50 mA, 25 C
vf_10mA_V|1|//0.855|1|IF 10 mA, 25 C
vf_1mA_V|1|//0.715|1|IF 1 mA, 25 C
ir_uA|1|//2.5|1|VR 70 V, 25 C
cj_pF|1|//1.5|1|VR 0 V, 1 MHz
trr_ns|1|//6|1|IF = IR = 10 mA, to 0.1 IR, 100 ohm""",
        vf=(2,'^^Forward +Characteristics',[100,25],.001,(LIN(0,1.6),LOG(.1,300))),ir=(2,'^^Reverse +Characteristics',[25,100],.001,(LIN(0,80),LOG(1,1000))),cj=(2,'^^Capacitance Characteristics',(LIN(0,20),LIN(1,1.4))),
        labels={'^^Forward +Characteristics':'Forward Characteristics','^^Reverse +Characteristics':'Reverse Characteristics','^^Capacitance Characteristics':'Capacitance Characteristics'})
di('PDS760-13','C96113','DS30477 Rev. 14-2, May 2024',DI_P5,f"""vrrm_V|2|//60|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//7|1|average rectified output, 60 Hz half wave
ifsm_A|2|//275|1|8.3 ms single half sine wave superimposed on rated load
theta_K_W|2|//1.5|1|junction to soldering point
theta_ja_min_pad_K_W|2|/85/|1|junction to ambient, FR-4, 2 oz copper, minimum recommended pads
theta_ja_K_W|2|/45/|1|junction to ambient, {PDS_POLYIMIDE}
tj_max_C|2|-65//150|1|operating
v_br_V|2|60//|1|IR 0.2 mA
vf_3A5_V|2|/0.48/0.54|1|IF 3.5 A, 25 C
vf_3A5_125C_V|2|/0.41/0.47|1|IF 3.5 A, 125 C
vf_V|2|/0.56/0.62|1|IF 7 A, 25 C
vf_125C_V|2|/0.50/0.56|1|IF 7 A, 125 C
ir_uA|2|/6/200|1|VR 60 V, 25 C
ir_125C_uA|2|/4/20|1000|VR 60 V, 125 C""",family='Diodes Incorporated PDS760, Schottky barrier rectifier',what='60 V 7 A Schottky rectifier in PowerDI5',fit=(.7,7),ambient=dict(vf='TJ',ir='TJ',cj='T'),
    notes=['The two lowest marks of the forward current axis are printed 10 uA over 100 uA; they are read as 100 uA over 10 uA, the decades the grid draws.'],
    vf=(3,'Fig. 2',[150,125,85,25,-65],1,(LIN(0,.9),LOG(1e-5,100))),ir=(3,'Fig. 3',[-65,25,85,125,150],1e6,(LIN(0,60),LOG(1e-9,.1))),cj=(3,'Fig. 4',(LIN(0,30),LIN(0,1200))),tiled=True)
di('BAT46W-7-F','C83152','DS30044 Rev. 20-2, November 2023',DI_123,"""vrrm_V|2|//100|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//150|0.001|forward continuous current; no half-wave average rating is given
ifrm_A|2|//350|0.001|up to 1.0 s, duty below 50 %
ifsm_A|2|//750|0.001|10 ms
pd_W|2|//200|0.001|FR-4, recommended pads
theta_K_W|2|/420/|1|junction to ambient, FR-4, recommended pads; no junction-to-terminal value
theta_ja_K_W|2|/420/|1|junction to ambient, FR-4, recommended pads
theta_ja_polyimide_K_W|2|/370/|1|junction to ambient, polyimide, recommended pads
tj_max_C|2|-55//125|1|operating
v_br_V|2|100//|1|IR 100 uA
vf_0A1m_V|2|//0.25|1|IF 0.1 mA, 25 C
vf_10mA_V|2|//0.45|1|IF 10 mA, 25 C
vf_V|2|//1.00|1|IF 250 mA, 25 C
ir_uA|2|//2.0|1|VR 75 V, 25 C
ir_50V_uA|2|//1.0|1|VR 50 V, 25 C
ir_10V_uA|2|//0.5|1|VR 10 V, 25 C
ir_60C_uA|2|//20|1|VR 75 V, 60 C
cj_pF|2|/20/|1|VR 0 V, 1 MHz
cj_1V_pF|2|/12/|1|VR 1.0 V, 1 MHz""",family='Diodes Incorporated BAT46W, surface-mount Schottky barrier diode',what='100 V 150 mA Schottky diode in SOD-123',fit=(.01,.15),ambient=dict(vf='TA',ir='TA',cj='T'),vf_joint={25:(1.05,1.26),-55:(1.05,1.26)},
    vf=(3,'Figure 1',[125,85,60,25,-55],.001,(LIN(0,1.8),LOG(.001,1e4))),ir=(3,'Figure 2',[-55,25,60,85,125],1,(LIN(0,100),LOG(1e-4,1000))),cj=(3,'Figure 3',(LIN(0,30),LIN(0,25))),tiled=True)
def ds(mpn,file,revision,package,what,volts,io,surge,tj,theta,vbr,vft,irt,ct,**k):
    """A Diodes Incorporated sheet with ratings on p. 2. vft, irt: 'amperes@temperature=typ/max; ...', the rated point first; irt in mA, u: uA."""
    amps,where = (io+'; average rectified output, 60 Hz half wave').split('; ')[:2]
    out = [f'vrrm_V|2|//{volts}|1|peak repetitive, working peak and DC blocking',f'if_avg_A|2|//{amps}|1|{where}',f'ifsm_A|2|//{surge}|1|8.3 ms single half sine wave superimposed on rated load',f'tj_max_C|2|{tj}|1|operating',f'v_br_V|2|{volts}//|1|IR {vbr}']
    for line in theta.strip().splitlines():
        key,v,c = line.strip().split(' ',2)
        out.append(f'{key}|2|{v}|1|{c}')
    for q,sym,unit,items in (('vf','IF','A',vft),('ir','VR','V',irt)):
        rated = items.split('@')[0]
        for item in items.split('; '):
            at,v = item.split('=')
            x,t = at.split('@')
            small = v.endswith('u')
            own = '' if x==rated else '_'+(x.rstrip('0').rstrip('.') if '.' in x else x)+unit
            out.append(f"{q}{own}{'' if t=='25' else f'_{t}C'}_{'V' if q=='vf' else 'uA'}|2|/{v.rstrip('u')}|{1 if q=='vf' or small else 1000}|{sym} {float(x):g} {unit}, {t} C")
    if ct:
        out.append(f'cj_pF|2|/{ct[0]}/|1|VR {ct[1]} V, 1 MHz')
    k = {**dict(tiled=True,fit=(float(amps)/10,float(amps)),family=f'Diodes Incorporated {mpn.rsplit("-",1)[0]}, Schottky barrier rectifier'),**k}
    di(mpn,file,revision,package,'\n'.join(out),what=what,**k)
P5TH = lambda js,fr,po,la:f"""theta_K_W //{js} junction to soldering point
theta_ja_min_pad_K_W /{fr}/ junction to ambient, FR-4, 2 oz copper, minimum recommended pads
theta_ja_K_W /{la}/ junction to ambient, {PDS_POLYIMIDE}"""
TJJ,TAA = dict(vf='TJ',ir='TJ',cj='T'),dict(vf='TA',ir='TA',cj='T')
ds('PDS540-13','C110513','DS30482 Rev. 14-2, June 2015',DI_P5,'40 V 5 A Schottky rectifier in PowerDI5',40,'5',150,'-65//150',P5TH('4.0',90,65,50),'0.5 mA','5@25=0.48/0.52; 5@125=0.43/0.47; 10@25=0.57/0.65; 10@125=0.55/0.59','40@25=0.015/0.25; 40@100=3/15; 40@125=10/40',None,ambient=TJJ,
    vf=(3,'Fig. 2',[150,125,100,85,25,-65],1,(LIN(0,1),LOG(1e-5,100))),ir=(3,'Fig. 3',[-65,25],1,(LIN(0,40),LOG(.001,100))),ir2=(3,'Fig. 4',[85,100,125,150],1000,(LIN(0,40),LOG(.01,100))),cj=(3,'Fig. 5',(LIN(0,40),LIN(0,800))))
ds('PDS1040L-13','C154714','DS30486 Rev. 13-2, June 2015',DI_P5,'40 V 10 A low forward voltage Schottky rectifier in PowerDI5',40,'10',275,'-65//130',P5TH('1.5',85,65,50),'600 uA','10@25=0.44/0.49; 10@125=0.35/0.43; 8@25=0.42/0.47; 8@125=0.32/0.41; 6@25=0.41/0.46; 6@125=0.30/0.35','40@25=0.07/0.6; 40@100=12.5/25',None,ambient=TJJ,
    vf=(3,'Fig. 2',[150,125,100,85,25,-65],1,(LIN(0,.6),LOG(1e-5,100))),ir=(3,'Fig. 3',[-65,25],1e6,(LIN(0,40),LOG(1e-10,1e-4))),ir2=(3,'Fig. 4',[85,100,125,150],1000,(LIN(0,40),LOG(1,1000))),cj=(3,'Fig. 5',(LIN(0,40),LOG(100,1e4))))
ds('PDS3100-13','C154881','DS30487 Rev. 14-2, January 2017',DI_P5,'100 V 3 A Schottky rectifier in PowerDI5',100,'3',90,'-65//150',P5TH('6.0',95,70,50),'0.2 mA','3@25=0.71/0.76; 3@100=0.61/0.65; 3@125=0.57/0.61; 6@25=0.78/0.84; 6@100=0.68/0.75; 6@125=0.64/0.68','100@25=2/100u; 100@100=0.4/5; 100@125=2/20',None,ambient=TJJ,vf_joint={-65:(10,12.6)},
    vf=(3,'Fig. 2',[150,125,100,85,25,-65],1,(LIN(0,1.3),LOG(1e-5,100))),ir=(3,'Fig. 3',[-65,25],1,(LIN(0,100),LOG(1e-4,10))),ir2=(3,'Fig. 4',[85,100,125,150],1000,(LIN(0,100),LOG(.01,10))),cj=(3,'Fig. 5',(LIN(0,40),LIN(0,300))))
CALC = 'junction to soldering point of the cathode tab, calculated by the maker'
ds('DFLS160-7','C177023','DS30548 Rev. 9-2, August 2022',DI_P123,'60 V 1 A Schottky rectifier in PowerDI123',60,'1.0; average forward, 60 Hz half wave',50,'-65//150',f"""theta_K_W //6 {CALC}
theta_ja_K_W /125/ junction to ambient, polyimide board 1 x 1 inch, 2 oz copper on both sides, minimum recommended pads
theta_jc_K_W //18 junction to case, FR-4, cathode pad 1.8 x 2.5 mm, anode pad 1.8 x 1.2 mm, 1 oz copper; the sheet calls it typical but prints it as a maximum""",'0.2 mA','1.0@25=/0.50','60@25=/0.1',(67,10),ambient=TAA,
    notes=['The left end of the reverse voltage axis in Fig. 2 is printed 5 V; the even grid of 10 V marks puts it at 10 V, and so it is read.'],
    vf=(3,'Fig. 1',[150,125,100,25,-65],1,(LIN(0,1.5),LOG(.001,100))),ir=(3,'Fig. 2',[-65,25,100,125,150],1,(LIN(10,60),LOG(1e-4,1.087e5))),cj=(3,'Fig. 3',(LIN(0,30),LIN(0,250))))
ds('DFLS2100-7','C154727','DS31475 Rev. 5-2, July 2022',DI_P123,'100 V 2 A Schottky rectifier in PowerDI123',100,'2.0',50,'-55//175',f"""theta_K_W //7 {CALC}
theta_ja_K_W /125/ junction to ambient, FR-4, 2 oz copper, minimum recommended pads""",'1 uA','2.0@25=/0.86; 1.0@25=/0.77','100@25=/1u',(36,5),ambient=TAA,
    vf=(2,'Fig. 2',[175,150,125,75,25,-55],1,(LIN(0,1),LOG(1e-5,10))),ir=(3,'Fig. 3',[-55,25,75,125,150,175],1,(LIN(0,100),LOG(1e-4,1000))),cj=(3,'Fig. 4',(LIN(0,30),LIN(0,100))))
for _m,_c,_r,_v,_io,_s,_t,_b,_vf,_ir,_cj in (('DFLS220L-7','C211432','DS30517 Rev. 6-2, August 2022',20,'2.0; average forward, 60 Hz half wave',40,'-55//125','25.4 x 25.4 mm copper pad on a 50.8 x 50.8 mm GETEK board','2.0@25=0.375/0.42; 1.0@25=0.32/0.36','20@25=/1.0; 5@25=0.26/',75),
        ('DFLS230L-7','C124194','DS30515 Rev. 7-2, July 2022',30,'2.0; average forward, 60 Hz half wave, terminal 121 C',33,'-40//125','1 x 1 inch copper pad on a 2 x 2 inch GETEK board','2.0@25=0.375/0.420; 1.0@25=0.310/','30@25=/1.0; 5@25=0.260/',76)):
    ds(_m,_c,_r,DI_P123,f'{_v} V 2 A low forward voltage Schottky rectifier in PowerDI123',_v,_io,_s,_t,f"""theta_K_W /10/ {CALC}
theta_ja_K_W /60/ junction to ambient, {_b}
theta_ja_min_pad_K_W /180/ junction to ambient, FR-4, recommended pads""",'1.0 mA',_vf,_ir,(_cj,10),ambient=TAA,
        vf=(3,'Fig. 1',[125,100,85,25,-40],1,(LIN(0,1),LOG(.001,10))),ir=(3,'Fig. 2',[-40,25,85,100],1000,(LIN(0,30),LOG(1e-4,100))),cj=(3,'Fig. 3',(LIN(0,30),LIN(0,300))))
di('SDM02U30LP3-7B','C151629','DS35774 Rev. 6-2, August 2022',dict(name='DFN0603-2 (X3-DFN0603-2, Diodes Incorporated)',body_mm=[.62,.32,.3],pins=KA,lands_mm=TWO(.38,.23,.3),loc='package outline X3-DFN0603-2: D 0.62, E 0.32, A 0.30 mm typical; suggested pad layout X3-DFN0603-2: C 0.380, X 0.230, X1 0.610, Y 0.300 mm',note=CATHODE1),"""vrrm_V|2|//30|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//100|0.001|average rectified output
ifsm_A|2|//2|1|8.33 ms half sine
pd_W|2|//250|0.001|FR-4, recommended pads
theta_K_W|2|/500/|1|junction to ambient, FR-4, recommended pads; no junction-to-terminal value
theta_ja_K_W|2|/500/|1|junction to ambient, FR-4, recommended pads
tj_max_C|2|-65//150|1|operating
vf_V|2|//0.37|1|IF 10 mA, 25 C
vf_125C_V|2|/0.20/|1|IF 10 mA, 125 C
ir_uA|2|//7|1|VR 10 V, 25 C
ir_30V_uA|2|/4/|1|VR 30 V, 25 C""",family='Diodes Incorporated SDM02U30LP3, ultra-small surface mount Schottky diode',what='30 V 100 mA Schottky diode in DFN0603',fit=(.01,.1),ambient=TAA,tiled=True,
    vf=(2,'Figure 2',[150,125,85,25,-55],.001,(LIN(0,.7),LOG(.01,100))),ir=(3,'Figure 3',[-55,25,85,125],1,(LIN(0,30),LOG(1e-4,1e4))),cj=(3,'Figure 5',(LIN(0,30),LOG(1,10))))
for _m,_p,_n,_jl,_ja,_j1,_c1 in (('MBRS360T3G',SMC,'SMC',11,136,71,''),('MBRS360BT3G',SMB,'SMB',15,145,73,'; the sheet calls it typical')):
    on(_m,'mbrs360t3','September 2025, Rev. 17',_p,f'60 V 3 A Schottky rectifier in {_n}',60,'3.0; TL 137 C','125; '+A60,'-65//175',f"""theta_K_W {_jl} junction to lead, minimum recommended pads, FR-4
theta_ja_min_pad_K_W {_ja} junction to ambient, minimum recommended pads, FR-4
theta_ja_K_W {_j1} junction to ambient, 1 inch square pad (1 x 0.5 inch for each lead), FR-4{_c1}""",'3.0@25=0.63','60@25=0.1; 60@100=12',('TJ',3,1,[175,150,100,25,-40],1,None),('TJ',3,3,[25,100,150,175],1e6,(LIN(0,60),LOG(1e-7,1))),('TJ',4,7,(LIN(0,70),LOG(10,1000)),None),
        rows='if_avg_127C_A|2|//4.0|1|TL 127 C',name='MBRS360T3G, MBRS360BT3G',words=('Typical Forward Voltage','Typical Reverse Current'))
for _m,_t,_s,_c,_a in (('SBRB1045T4G','D2PAK',150,'1.0',50),('MBRD1045T4G','DPAK',70,'2.43',68)):
    on(_m,'mbrb1045','February 2026, Rev. 13',tabbed(_t,*BOTH),f'45 V 10 A Schottky rectifier in {_t}',45,'10; TC 135 C',f'{_s}; '+A60,'-65//175',f"""theta_K_W {_c} junction to case, minimum recommended pads, FR-4
theta_ja_K_W {_a} junction to ambient, minimum recommended pads, FR-4""",'20@25=0.84; 20@125=0.72; 10@125=0.57','45@25=0.1; 45@125=15',('TJ',4,2,[150,100,25],1,None),('TJ',4,4,[25,75,100,125,150],1000,(LIN(0,50),LOG(.001,100))),(None,5,5,(LIN(0,50),LIN(0,1400)),None),
        ifrm='20; square wave, duty 0.5, TC 135 C',name='SBRB1045T4G, MBRD1045T4G',words=('Typical Forward Voltage','Typical Reverse Current'),notes=['The table has no forward voltage at 10 A and 25 C.'])
for _d in (nexperia('PMEG3020EH,115','C167645','SOD-123F',part='PMEG3020EH'),nexperia('PMEG3020EJ,115','C167645','SOD-323F',part='PMEG3020EJ'),nexperia('PMEG3020EP,115','C513108','SOD-128')):
    SHEETS.update(_d)
# onsemi NSR20F in the 0603 chip package
DSN2 = dict(name='0603 (DSN2 1.6 x 0.8 mm, onsemi CASE 152AB)',body_mm=[1.6,.8,.31],pins=KA,lands_mm=[[1,-.64,0,.52,.7],[2,.275,0,1.05,.7]],
    loc='case outline 152AB "Mounting footprint": pads 0.52 and 1.05 mm x 0.70 mm, 1.70 mm over both, the origin 0.80 mm from the outer edge of pad 2; body D x E nominal, height the maximum (0.25 to 0.31)')
for _v,_c,_r,_vf1,_vf2,_ir,_pg,_f,_g,_j in ((30,'C145508','September 2024, Rev. 5','0.42','0.48',20,3,1,2,(LIN(0,30),LIN(0,450))),(40,'C153761','March 2025, Rev. 4','0.47','0.55',15,2,2,1,(LIN(0,40),LIN(0,400)))):
    series({f'NSR20F{_v}NXT5G':{}},maker='onsemi',file=_c,revision=f'NSR20F{_v}/D, {_r}',package=DSN2,what=f'{_v} V 2 A Schottky diode in a 0603 chip package',family=f'onsemi NSR20F{_v}NX, Schottky barrier diode in a chip scale package',fit=(.2,2),ambient=dict(vf='TJ',ir='',cj='TA'),
        rows=f"""vrrm_V|1|//{_v}|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//2.0|1|DC forward current; no average rating is given
ifrm_A|1|//4.0|1|1 s pulses, duty 66 %
ifsm_A|1|//28|1|60 Hz, one cycle
theta_ja_min_pad_K_W|2|//213|1|junction to ambient, 4 inch square FR-4, 50 mm2 of 1 oz copper, one side
theta_ja_K_W|2|//80|1|junction to ambient, 4 inch square FR-4, 1 inch2 of 1 oz copper, one side
theta_K_W|2|//80|1|junction to ambient, 1 inch2 of 1 oz copper; no junction-to-lead value
tj_max_C|2|//150|1|junction
vf_V|2|//{_vf2}|1|IF 2.0 A, 25 C
vf_1A_V|2|//{_vf1}|1|IF 1.0 A, 25 C
ir_uA|2|//150|1|VR {_v} V, 25 C
ir_10V_uA|2|//{_ir}|1|VR 10 V, 25 C""",
        doubts=[dict(kind='document',keys=['theta_ja_min_pad_K_W'],says='Page 1 lists "Power dissipation of 665 mW with minimum trace"; the thermal table on page 2 prints 586 mW with the smaller copper area.',used='the table')],
        labels={f'Figure {_f}':f'Figure {_f} Forward Voltage' if _v==30 else 'Figure 2 Forward Current vs. Forward Voltage',f'Figure {_g}':f'Figure {_g} Typical Reverse Current' if _v==30 else 'Figure 1 Reverse Current vs. Reverse Voltage','Figure 3':'Figure 3 Typical Capacitance' if _v==30 else 'Figure 3 Capacitance'},
        vf=(_pg,f'Figure {_f}',[150,125,75,25,-25],1,None),ir=(_pg,f'Figure {_g}',[-25,25,75,125,150],1,None),cj=(_pg,'Figure 3',_j),cj_f=None)
# STMicroelectronics BAT48: one sheet, two surface-mount packages
for _m,_c,_ja,_p in (('BAT48ZFILM','C2935154',500,two('SOD-123 (STMicroelectronics)',[2.7,1.55,1.45],3.35,.65,.57,'p. 5 Table 6: D 2.55-2.85, E 1.40-1.70 mm, middles, A 1.45 mm maximum; Figure 9 footprint: pads 0.65 x 0.57 mm, gap 2.70, 4.00 mm over both',note=CATHODE1)),
        ('BAT48JFILM','C2798199',550,two('SOD-323 (STMicroelectronics)',[1.66,1.28,1.17],2.14,1.06,.54,'p. 6 Table 7: D 1.52-1.80, E 1.11-1.45 mm, middles, A 1.17 mm maximum; Figure 10 footprint: pads 1.06 x 0.54 mm, gap 1.08, 3.20 mm over both',note=CATHODE1))):
    series({_m:{}},maker='STMicroelectronics',file=_c,revision='Doc ID 12634 Rev 2, July 2011',package=_p,what=f'40 V 350 mA small signal Schottky diode in {_p["name"].split(" (")[0]}',family='STMicroelectronics BAT48, small signal Schottky diode',boxed={'Figure 6':((334.8,316.8,512.,429.4),.7),'Figure 3':((103.5,123.7,281.7,235.),.7),'Figure 5':((91.,316.8,282.4,430.1),.7)},fit=(.02,.2),ambient='Tj',
        rows=f"""vrrm_V|2|//40|1|repetitive peak
if_avg_A|2|//350|0.001|continuous forward current; average current against ambient temperature in Figure 2
ifsm_A|2|//2|1|10 ms half sine, non-repetitive
tj_max_C|2|-40//150|1|operating
theta_ja_K_W|2|//{_ja}|1|junction to ambient, epoxy board with the recommended pads; the table does not say whether typical or maximum
theta_K_W|2|//{_ja}|1|junction to ambient, epoxy board with the recommended pads; no junction-to-lead value for this package
v_br_V|3|40//|1|IR 25 uA, 25 C
ir_1V5_uA|3|//1|1|VR 1.5 V, 25 C
ir_10V_uA|3|//2|1|VR 10 V, 25 C
ir_20V_uA|3|//5|1|VR 20 V, 25 C
ir_uA|3|//25|1|VR 40 V, 25 C
ir_1V5_60C_uA|3|//10|1|VR 1.5 V, 60 C
ir_10V_60C_uA|3|//15|1|VR 10 V, 60 C
ir_20V_60C_uA|3|//25|1|VR 20 V, 60 C
ir_60C_uA|3|//50|1|VR 40 V, 60 C
vf_0A1m_V|3|//0.25|1|IF 0.1 mA, 25 C
vf_1mA_V|3|//0.3|1|IF 1 mA, 25 C
vf_10mA_V|3|//0.4|1|IF 10 mA, 25 C
vf_50mA_V|3|//0.5|1|IF 50 mA, 25 C
vf_V|3|//0.75|1|IF 200 mA, 25 C
vf_500mA_V|3|//0.9|1|IF 500 mA, 25 C
cj_0V_pF|3|/30/|1|VR 0 V, 1 MHz
cj_pF|3|/18/|1|VR 1 V, 1 MHz""",labels={'Figure 6':'Figure 6 Forward voltage drop versus forward current','Figure 3':'Figure 3 Reverse leakage current versus reverse applied voltage','Figure 5':'Figure 5 Junction capacitance versus reverse applied voltage'},
        vf=(4,'Figure 6',[125,25],1,(LIN(0,1),LOG(1e-4,1))),ir=(4,'Figure 3',[25,50,75,100,125],1,(LIN(0,40),LOG(.1,1e4))),cj=(4,'Figure 5',(LIN(0,40),LIN(0,35))))
# Comchip, MCC, PANJIT
series({'CDBU0520-HF':{}},maker='Comchip',file='C2886028',revision='QW-G1080 REV:B',what='20 V 0.5 A Schottky diode in 0603/SOD-523F',family='Comchip CDBU0520-HF, SMD Schottky barrier diode',notes=['The table prints 100 pF typical at 0 V; Fig. 3 starts near 50 pF there. Both are kept.'],theta_why='The sheet gives no thermal resistance, only a derating curve of the current against the ambient temperature.',boxed={'Fig.1':((86.3,159.8,227.1,302.6),.9),'Fig.2':((369.41,157.5,511.55,301.25),.9),'Fig.3':((85.8,386.9,227.7,528.5),.9)},fit=(.05,.5),ambient=dict(vf='',ir='',cj='Ta'),
    package=dict(name='0603/SOD-523F (Comchip)',body_mm=[1.7,.9,.85],pins=KA,loc='p. 1 outline: 1.60-1.80 x 0.80-1.00 x 0.70-0.85 mm, middles, height the maximum; terminals 0.30-0.45 x 0.65-0.75 mm, centres 1.25 mm apart; no land pattern is given',note=CATHODE1),
    rows="""vrrm_V|1|//30|1|peak reverse voltage
vr_max_V|1|//20|1|reverse voltage
if_avg_A|1|//0.5|1|average forward rectified
ifsm_A|1|//2|1|8.3 ms single half sine wave on rated load
tj_max_C|1|//125|1|junction
vf_V|1|//0.47|1|IF 500 mA, 25 C
vf_100mA_V|1|//0.36|1|IF 100 mA, 25 C
ir_uA|1|//100|1|VR 20 V, 25 C
cj_0V_pF|1|/100/|1|VR 0 V, 1 MHz""",labels={'Fig.1':'Fig.1 Forward Characteristics','Fig.2':'Fig.2 Reverse Characteristics','Fig.3':'Fig.3 Capacitance Between Terminals Characteristics'},
    vf=(2,'Fig.1',[125,75,25,-25],1e-3,(LIN(0,.7),LOG(1,1000))),ir=(2,'Fig.2',[-25,25,75,100],1e6,(LIN(0,20),LOG(1e-7,.1))),cj=(2,'Fig.3',(LIN(0,20),LIN(0,60))))
series({'SM5819PL-TP':{}},maker='MCC',file='C669023',revision='SM5817PL THRU SM5819PL, Rev.3-1-01012019',what='40 V 1 A Schottky diode in SOD-123FL',family='MCC SM5817PL, SM5818PL, SM5819PL, Schottky barrier diode',boxed={'Fig. 3':((58.2,355.9,277.,518.6),.7),'Fig. 4':((361.4,356.,580.2,518.8),.7)},fit=(.1,1),ambient='TJ',percent=True,
    package=two('SOD-123FL (MCC)',[2.825,1.65,1.35],3.27,.91,1.22,'p. 1 dimensions: B 2.55-3.10, C 1.40-1.90 mm, middles, D 1.35 mm maximum; "Suggested solder pad layout": pads 0.91 x 1.22 mm, gap 2.36 mm',note=CATHODE1),
    rows="""vrrm_V|1|//40|1|recurrent peak and DC blocking
if_avg_A|1|//1.0|1|average forward, TL 90 C
ifsm_A|1|//30|1|8.3 ms half sine
tj_max_C|1|-65//125|1|operating junction
theta_K_W|1|/30/|1|junction to lead, 5 x 5 mm copper pads
theta_jc_K_W|1|/43/|1|junction to case, face not stated, 5 x 5 mm copper pads
theta_ja_K_W|1|/88/|1|junction to ambient, 5 x 5 mm copper pads
vf_V|1|//0.53|1|IF 1 A, 25 C
vf_500mA_V|1|//0.45|1|IF 0.5 A, 25 C
vf_100mA_V|1|/0.33/0.375|1|IF 0.1 A, 25 C
ir_uA|1|//0.05|1000|VR 40 V, 25 C
ir_100C_uA|1|//9.0|1000|VR 40 V, 100 C
ir_15V_uA|1|//20|1|VR 15 V, 25 C
cj_pF|1|/50/|1|VR 4 V, 1 MHz""",labels={'Fig. 3':'Fig. 3 Typical Instantaneous Forward Characteristics','Fig. 4':'Fig. 4 Typical Reverse Leakage Characteristics'},cj_why='The sheet gives one value and no capacitance figure.',
    notes=['The figures do not say which of SM5817PL to SM5819PL they draw.','The sheet rates the repetitive peak forward current "1.2 A (min), 1.5 A (max)" without conditions; it is not taken.'],
    vf=(2,'Fig. 3',[125,75,25],1,(LIN(0,.8),LOG(.01,5))),ir=(2,'Fig. 4',[25,75,125],1,(LIN(20,100),LOG(1,1e4))))
series({'SM5819L2-TP':{}},maker='MCC',file='C6297199',revision='SM5819L2, Rev.3-6-01122022',what='40 V 1 A Schottky diode in DFN1006-2',family='MCC SM5819L2, Schottky barrier rectifier',boxed={'Fig. 1':((57.2,133.4,278.3,298.),.7),'Fig. 2':((359.1,133.4,580.1,298.),.7)},fit=(.1,1),ambient='TJ',percent=True,
    package=two('DFN1006-2 (MCC)',[1.015,.615,.55],.8,.5,.6,'p. 1 dimensions: D 0.95-1.08, E 0.55-0.68 mm, middles, A 0.55 mm maximum; "Suggested solder pad layout": pads 0.5 x 0.6 mm, gap 0.3, centres 0.8 mm apart',note=CATHODE1),
    rows="""vrrm_V|1|//40|1|recurrent peak and DC blocking
if_avg_A|1|//1.0|1|average forward, square wave, duty 0.5
ifsm_A|1|//10|1|8.3 ms half sine
tj_max_C|1|-55//150|1|operating junction
theta_ja_K_W|1|/250/|1|junction to ambient; no board is stated, nor whether typical or maximum
theta_K_W|1|/250/|1|junction to ambient; no board is stated and there is no junction-to-lead value
vf_V|1|//0.6|1|IF 1.0 A, 25 C
vf_500mA_V|1|//0.5|1|IF 500 mA, 25 C
vf_100mA_V|1|//0.4|1|IF 100 mA, 25 C
vf_10mA_V|1|//0.3|1|IF 10 mA, 25 C
ir_uA|1|//0.06|1000|VR 40 V, 25 C
cj_0V_pF|1|/90/|1|VR 0 V, 1 MHz""",labels={'Fig. 1':'Fig. 1 Typical Instantaneous Forward Characteristics','Fig. 2':'Fig. 2 Typical Reverse Leakage Characteristics'},cj_why='The sheet gives one value, at 0 V, and no capacitance figure.',
    vf=(2,'Fig. 1',[125,75,25],1,(LIN(0,.8),LOG(.01,5))),ir=(2,'Fig. 2',[25,75,125],1,(LIN(20,100),LOG(1,1e4))))
LOW125 = ['The 125 C line of Fig. 2 lies only about 2.5 times above the 85 C line and about 28 times below the 150 C line at 30 V: it looks mislabelled. ir_vs_vr_125C follows the figure; a leakage estimated from it is probably too low.']
for _d in (nexperia('PMEG3010CEJ,115','C552863','SOD-323F',part='PMEG3010CEJ',notes=LOW125),nexperia('PMEG3010CEH,115','C552863','SOD-123F',part='PMEG3010CEH',notes=LOW125),nexperia('PMEG4010EJ,115','C552905','SOD-323F',part='PMEG4010EJ'),nexperia('PMEG2010AET,215','C552819',nx3('SOT-23',*SINGLE),what='Schottky rectifier in SOT-23',part='PMEG2010AET'),
        nexperia('1PS76SB10,115','C179319','SOD-323',what='Schottky diode in SOD-323')):
    SHEETS.update(_d)
series({'SS24FL':{}},maker='onsemi',file='C894433',revision='SS26FL/D, June, 2018, Rev. 2',what='40 V 2 A Schottky rectifier in SOD-123FL',fit=(.2,2),ambient='TJ',family='onsemi SS24FL, Schottky barrier rectifier',
    package=two('SOD-123FL (onsemi CASE 425AD)',[2.75,1.725,1.08],2.86,1.34,1.8,'case outline 425AD: D 2.50-3.00, E 1.50-1.95 mm, middles, height A maximum; land pattern recommendation: pads 1.34 x 1.80 mm, centres 2.86 mm apart'),
    rows="""vrrm_V|1|//40|1|peak reverse
if_avg_A|1|//2.0|1|average rectified, TA 75 C
ifsm_A|1|//50|1|8.3 ms, non-repetitive
tj_max_C|1|-55//125|1|operating junction
theta_ja_K_W|2|/140/|1|junction to ambient, minimum recommended pad on FR-4
theta_K_W|2|/140/|1|junction to ambient, minimum recommended pad on FR-4; no junction-to-lead value
v_br_V|2|40//|1|IR 500 uA, 25 C
vf_V|2|//0.55|1|IF 2.0 A, 25 C
ir_uA|2|//100|1|VR 40 V, 25 C
trr_ns|2|/9.495/|1|IF 0.5 A, IR 1 A, to 0.25 A""",
    vf=(3,'Figure 3.',[25],1,(LIN(.4,1.4),LOG(.1,50))),vf_place=(3,0),ir=(3,'Figure 1.',[25,75,125],1,(LIN(0,60),LOG(.1,1e4))),cj=(3,'Figure 2.',(LIN(0,40),LOG(1,1000))),cj_count=3,cj_place=2,cj_f=None,
    notes=['Figure 3 and Figure 2 hold one curve for all grades from 20 to 40 V; Figure 1 holds one set of curves for both parts.','The lowest label of the capacitance axis is printed 0.1; its three equal decades below 1000 end at 1, which is used.','The top of the current axis of Figure 3 is printed 20; its grid lines above 10 A run 20, 30, 40, 50, so 50 A is used.'])
series({'MMDL914T1G':{}},file='mmdl914t1',revision='MMDL914T1/D, January, 2025, Rev. 11',package=S477,what='100 V 200 mA switching diode in SOD-323',fit=(.01,.1),ambient='TA',technology='switching diode',
    rows="""vrrm_V|1|//100|1|reverse voltage; no separate repetitive rating
if_avg_A|1|//200|0.001|forward current; no average rating is given
ifrm_A|1|//1.0|1|200 ns pulses at 40 kHz
ifsm_A|1|//1.8|1|10 ms square wave, TJ 25 C before; the same at 60 Hz
ifsm_1ms_A|1|//3.0|1|1 ms square wave, TJ 25 C before
ifsm_100us_A|1|//6.0|1|100 us square wave, TJ 25 C before
pd_W|1|//200|0.001|FR-5 board, TA 25 C; derate 1.57 mW/C
tj_max_C|1|-55//150|1|junction and storage
theta_ja_K_W|1|//635|1|junction to ambient, minimum pad (note 1 says FR-4, the row above it FR-5)
theta_K_W|1|//635|1|junction to ambient, minimum pad (note 1 says FR-4, the row above it FR-5); no junction-to-lead value
v_br_V|2|100//|1|IR 100 uA
ir_20V_uA|2|//25|0.001|VR 20 V, 25 C
ir_uA|2|//5.0|1|VR 75 V, 25 C
cj_pF|2|//4.0|1|VR 0 V, 1 MHz
vf_V|2|//1.0|1|IF 10 mA, 25 C
trr_ns|2|//4.0|1|IF = IR = 10 mA""",
    vf=(3,'Figure 2.',[85,25,-40],1e-3,None),ir=(3,'Figure 3.',[25,55,85,125,150],1,None),cj=(3,'Figure 4.',None))
series({'SS1040FL_R1_00001':{}},maker='PANJIT',file='C391721',revision='SS1020FL~SS10200FL, June 14, 2017, REV.13',what='40 V 1 A Schottky rectifier in SOD-123FL',family='PANJIT SS1020FL to SS10200FL, surface mount Schottky barrier rectifier',fit=(.1,1),ambient=dict(vf='TJ',ir='TJ',cj=None),percent=True,
    package=two('SOD-123FL (PANJIT)',[2.8,1.8,1.1],3.1,1.15,1.22,'p. 1 outline: 2.70-2.90 x 1.70-1.90 x 0.90-1.10 mm, middles, height the maximum; p. 4 "Mounting pad layout": pads 1.15 x 1.22 mm, centres 3.10 mm apart, 4.25 mm over both',note='Pin 1 is the cathode in the circuit symbol of p. 1, marked by the band.'),
    rows="""vrrm_V|1|//40|1|peak reverse voltage
if_avg_A|1|//1|1|average rectified; derated above a case temperature of 100 C in Fig. 1
if_rms_A|1|//2|1|duty 0.5
ifsm_A|1|//40|1|8.3 ms, non-repetitive
tj_max_C|1|-55//150|1|operating junction
theta_K_W|1|/32/|1|junction to case, FR-4, 100 cm2 copper, one side
theta_ja_min_pad_K_W|1|/200/|1|junction to ambient, FR-4, smallest pads, one side
v_br_V|1|40//|1|IR 500 uA
vf_V|1|//0.55|1|IF 1 A, 25 C
ir_uA|1|//30|1|VR 40 V, 25 C; the row does not say typical or maximum
cj_0V_pF|1|/155/|1|VR 0 V""",labels={'Fig.7':'Fig.7 Typical Forward Characteristics (20 to 40 V)','Fig.3':'Fig.3 Typical Reverse Characteristics (20 to 40 V)','Fig.2':'Fig.2 Typical Junction Capacitance'},
    vf=(2,'Fig.7',[150,125,75,25],1,(LIN(0,.8),LOG(.1,1))),ir=(2,'Fig.3',[25,75,125,150],1000,(LIN(20,100),LOG(1e-4,100))),cj=(2,'Fig.2',(LOG(.1,100),LOG(1,1000))),cj_count=4,cj_place=3,cj_f=None)
PARTS = {}
for _name,_f in SHEETS.items():
    for _mpn,_c in _f.get('parts',{_name:_f.get('columns',{})}).items():
        PARTS[_mpn] = (_f,_c)


_WHOLE = 'each curve of the figure is one line in the file, so the lines touch and part again without crossing'
_NUMBERS = 'the curves come close and part again; the numbers printed at both ends of the lines say which is which'
_PIECES = 'the figure draws one line after the other, and in that order these two touch and part again without crossing'
_RIPPLE = 'the line of the figure, one line in the file, has a ripple'
DRAWN = {           # finds of curvecheck.py that were compared with the page and are what the sheet draws
    'BAS70-04LT1G':{'vf_vs_if / vf_vs_if_m40C':_WHOLE,'vf_vs_if / vf_vs_if_m55C':_WHOLE},
    'BAT54H,115':dict.fromkeys(('vf_vs_if_125C / vf_vs_if','vf_vs_if_85C / vf_vs_if'),_NUMBERS),
    **{m:dict.fromkeys(('vf_vs_if_125C / vf_vs_if_85C','vf_vs_if_125C / vf_vs_if','vf_vs_if_85C / vf_vs_if'),_NUMBERS) for m in ('BAT85,133','BAT86,133')},
    'MBR180S1-7':{'vf_vs_if / vf_vs_if_m55C':_WHOLE},
    'BAT46W-7-F':{'vf_vs_if_60C / vf_vs_if_m55C':_PIECES},
    'PDS3100-13':{'vf_vs_if / vf_vs_if_m65C':_PIECES+'; the typical 0.71 V at 3 A and 0.78 V at 6 A of the table are on the 25 C curve'},
    **{m:dict.fromkeys(('vf_vs_if_150C','vf_vs_if','vf_vs_if_m55C'),'the line of the figure is uneven') for m in ('B520C-13-F','B530C-13-F','B540C-13-F')},
    'FFSB2065B':dict(vf_vs_if='the line of the figure is uneven near its end'),
    **{m:{'vf_vs_if_125C / vf_vs_if':'the lines of the two temperatures come close to each other near 0.3 A and part again without crossing'} for m in ('BAT48ZFILM','BAT48JFILM')},
    **{m:dict(ir_vs_vr_m40C=_RIPPLE) for m in ('PMEG10010ELR','PMEG6020AELRX')},
}
for _m,_d in DRAWN.items():
    PARTS[_m] = ({**PARTS[_m][0],'drawn':_d},*PARTS[_m][1:])


def figure(pdf,spec,strokes=None,f={},n=1):
    page,caption,ends = spec
    if 'reader' in f:                        # the sheet's own way, of a generator that imports this one: reader(pdf, spec, n)
        return f['reader'](pdf,spec,n)
    if caption in f.get('boxed',{}):         # a frame no reader finds: declared, with the width of the curves' strokes
        return figauto.boxed(pdf,page,f['boxed'][caption][0],ends,n,*f['boxed'][caption][1:])
    if f.get('tiled'):                       # curves drawn as filled outlines in tiles, one curve after the other
        return figauto.tiled(pdf,page,caption,ends,n)
    if f.get('auto') and caption not in f.get('eye',{}):                       # found by its caption, n curves wanted
        return figauto.read(pdf,page,caption,n,ends,cut=f.get('clip') if spec[:2]==f['vf'][:2] else None,even=f.get('even',.45))
    if caption in f.get('eye',{}):          # a picture: points read off it, the frame beside them
        (kx,ky,limits),curves = f['eye'][caption]
        return dict(x=kx,y=ky,limits=limits),[list(c) for c in curves]
    if caption in f.get('at',{}):           # named by its place on the page: the text layer has no usable caption
        how = dict(f.get('how',{}).get(caption,{}))
        reach,whole = how.pop('reach',.04),how.pop('whole',None)
        fig = figvec.figures(str(pdf),page,tol=.006,crossing=True,ends={'':ends} if ends else None,**how)[f['at'][caption]]
        if 'limits' not in fig:
            raise ValueError(f'p. {page} {caption}: {fig.get("error")}')
        cs = figcurves.chains(fig,gap=reach,lap=.03) if how.get('ribbons') or how.get('strokes') else figcurves.curves(fig,.25)
        x0,x1 = fig['limits'][:2]
        return fig,[c for c in cs if whole is None or c[0][0]<x0+.35*(x1-x0)]
    rx = re.escape(caption)
    hits = [g for g in figvec.figures(str(pdf),page,tol=.006,ends={rx:ends} if ends else None,strokes=strokes) if re.search(rx,g['title'])]
    if len(hits)!=1 or 'limits' not in hits[0]:
        raise ValueError(f'p. {page} {caption}: {[(g["title"][:40],g.get("error")) for g in hits]}')
    fig = hits[0]
    return fig,(figcurves.chains(fig) if strokes else figcurves.curves(fig,.25))


def ordered(curves,temps,what,x_for=None):
    """{temperature: curve} for curves listed in ascending order of y (at a common x), or forward curves [(current, voltage)] in ascending order
    of voltage at low current, x_for being how closely the figure's voltage can be read."""
    if len(curves)!=len(temps):
        raise ValueError(f'{what}: {len(curves)} curves, {len(temps)} expected')
    if x_for:                       # forward: by the voltage at low current, where two curves first part
        curves = sorted(curves,key=functools.cmp_to_key(lambda a,b:parted(a,b,x_for)))
    else:
        at = max(c[0][0] for c in curves)
        curves = sorted(curves,key=lambda c:figcurves.value(c,at))
    return {t:c for t,c in zip(temps,curves) if t is not None}         # None: the curve of another part in the figure


def stacked(curves,what):
    """Curves from the lowest up, by their height over the range they share (they may start at different places). Curves that cross or are not
    everywhere apart have no such order: ValueError, the entry must say what is what by other means."""
    lo,hi = max(c[0][0] for c in curves),min(c[-1][0] for c in curves)
    if not hi>lo:
        raise ValueError(f'{what}: the curves share no range, their order is unknown')
    at = [lo+(hi-lo)*k/20 for k in range(1,20)]+[lo*(hi/lo)**(k/20) for k in range(1,20) if lo>0]
    out = sorted(curves,key=lambda c:sum(math.log(figcurves.value(c,x)) for x in at))
    for a,b in zip(out,out[1:]):
        above = [figcurves.value(b,x)>figcurves.value(a,x) for x in at]
        if sum(above)<.9*len(at):               # they may run together at an end
            raise ValueError(f'{what}: curves cross, their order is not that of the parts')
    return out


def amps_up(curve,fig,least=0):
    """A forward curve drawn as current over voltage, as [(current, voltage)] along the line drawn."""
    return rising([(i,v) for v,i in figcurves.dense(curve,fig) if v>0 and i>least])


def decimals(v):
    """Decimal places of a printed number."""
    return len(f'{v:g}'.partition('.')[2])


def rising(points):
    """The points whose first value exceeds that of every point before."""
    out = [points[0]]
    for q in points[1:]:
        if q[0]>out[-1][0]:
            out.append(q)
    return out


def steps(points):
    """The points in rising order of x. Where the line is drawn as a vertical step, both ends round to one x: the upper end then goes
    one unit of the fourth digit further, less than the figure can be read to, instead of being lost."""
    out = [points[0]]
    for x,y in points[1:]:
        last = out[-1][0]
        if x==last>0 and y!=out[-1][1]:
            x = float(f'{last+10.**(math.floor(math.log10(last))-3):.4g}')
        if x>last:
            out.append([x,y])
    return out


def record(mpn,cache):
    f,col = PARTS[mpn]
    maker = f.get('maker','onsemi')
    copy = re.fullmatch(r'C\d+',f['file'])          # LCSC's copy of the maker's sheet
    pdf = cache/(f.get('folder') or ('lcsc' if copy else {'STMicroelectronics':'st'}.get(maker,maker.lower())))/(f['file']+'.pdf')
    if 'template' in f:
        read = getattr(diode_tables,f['template'])(pdf,**f.get('ask',{}))
        f = {**{k:v for k,v in read.items() if k not in ('rows','amb')},**f}
        own = {l.split('|')[0] for l in f['rows'].strip().splitlines()} if f.get('rows') else set()
        f['rows'] = '\n'.join([l for l in read['rows'].splitlines() if l.split('|')[0] not in own]+[l for l in f.get('rows','').strip().splitlines() if l.split('|')[2]!='//'])
        f['ambient'] = f.get('ambient') or read['amb']
        if f.pop('show',True):
            for line in read['skipped']:
                print('   not taken:',line)
        missed = [f'{k}: {v}' for k,v in read.items() if k.endswith('_problem') and k[:2] not in f and k[:2]+'_why' not in f]
        if missed:
            raise ValueError('; '.join(missed))
    p = declared(pdf,re.sub(r'\{(\w+)\}',lambda m:str(col[m[1]]),f['rows'].strip()))
    for k,v in p.items():
        v['loc'] = re.match(r'p\. \d+',v['loc'])[0]+(' Maximum ratings' if k[:3] in ('vrr','vrs','if_','ifs','ifr','tj_','dv_','pd_','vr_') else ' Thermal characteristics' if k.startswith('theta') else ' Electrical characteristics')
    C,notes,amb = {},[],f.get('ambient','TJ')
    amb = amb if isinstance(amb,dict) else dict.fromkeys(('vf','ir','cj'),amb)          # which temperature each figure names
    vr = p['vrrm_V']['max']
    how = 'line vertices read from the PDF vectors, axes from the grid; '
    pixels = 'traced from the pixels of a picture, axes from its grid lines; '
    def put(key,x,y,points,t,cap,page,unc):
        way = pixels if cap in f.get('eye',{}) and cap not in f.get('joined',()) else how          # joined: vector curves in pieces, put together beforehand
        cap = f.get('labels',{}).get(cap,cap)
        points = steps(points)
        C[key] = dict(x=x,y=y,points=points,cond=(f'{amb[key[:2]]} {t:g} C'.strip() if amb[key[:2]] is not None else 'the figure names no temperature')+', typical',method='digitized',src='ds',loc=f'p. {page} {cap.rstrip(".")}',uncertainty=way+unc)
    # forward
    page,cap,temps,k,ends = f['vf']
    many,place = f.get('vf_place',(len(temps),None))         # several parts at one temperature: this part's place from the lowest voltage up
    fig,cs = figure(pdf,(page,cap,ends),f.get('strokes'),f,many)
    vs = f.get('vscale',1)
    side = 1 if f.get('swapped') else 0          # the axis that holds the voltage
    near = figcurves.accuracy(fig)[side]*abs(fig['limits'][2*side+1]-fig['limits'][2*side])
    if place is not None:
        cs = [ordered([amps_up(c,fig) for c in cs],range(many),cap,near)[place]]
        cs = [[(v,i) for i,v in c] for c in cs]
    if f.get('swapped'):
        at = max(c[0][0] for c in cs)
        if len(cs)!=len(temps):
            raise ValueError(f'{cap}: {len(cs)} curves')
        fwd = dict(zip(temps,sorted(cs,key=lambda c:figcurves.value(c,at))))
        fwd = {t:[(i*k,v*vs) for i,v in figcurves.dense(c,fig)] for t,c in fwd.items()}
    elif f.get('crossed'):          # curves that cross, on a linear axis: the foot, where the line runs along the axis, is left out
        at = min(max(q[1] for q in c) for c in cs)*.995
        fwd = {t:[(i*k,v*vs) for i,v in c] for t,c in ordered([amps_up(c,fig,.01*at) for c in cs],sorted(temps,reverse=True),cap,near).items()}
    else:
        fwd = {t:[(i*k,v*vs) for i,v in c] for t,c in ordered([amps_up(c,fig) for c in cs],temps,cap,near).items()}
    if 'cut' in f:                  # amperes, for all temperatures or by temperature: above, it is not known which line is which
        top = f['cut'] if isinstance(f['cut'],dict) else dict.fromkeys(fwd,f['cut'])
        fwd = {t:[q for q in c if q[0]<=top.get(t,math.inf)] for t,c in fwd.items()}
    if 'crossing' in f:             # two curves that touch and part again: above these amperes each is the other, by the numbers printed at both ends
        at,one,two = f['crossing']
        fwd[one],fwd[two] = [[q for q in fwd[x] if q[0]<at]+[q for q in fwd[y] if q[0]>=at] for x,y in ((one,two),(two,one))]
    joint = f.get('vf_joint',{})            # where two filled pieces of the line meet, their blunt ends are not the line: (from, to), for all or by temperature
    joint = joint if isinstance(joint,dict) else dict.fromkeys(fwd,joint)
    for t,(a,b) in joint.items():
        fwd[t] = [q for q in fwd[t] if not a<q[0]<b]
    for t,(a,b,points) in f.get('patch',{}).items():       # between these currents the middle of the line as measured on the rendered page
        fwd[t] = [q for q in fwd[t] if q[0]<=a]+points+[q for q in fwd[t] if q[0]>=b]
    for t,(at,points) in f.get('tail',{}).items():         # from this current on read by eye off the pieces the line is drawn in, joined by their slope
        fwd[t] = [q for q in fwd[t] if q[0]<at]+points
    if 'vf_high' in f:              # the 25 C curve to high current is a figure of its own
        page5,cap5 = f['vf_high']
        g,(c,) = figure(pdf,(page5,cap5,None))
        top = [(i*k,v) for i,v in figcurves.dense(c,g)]
        fwd[25] = [q for q in fwd[25] if q[0]<top[0][0]]+top
    tol = figcurves.slack(fig,side,lambda v:VOLTS,vs)
    for t,c in fwd.items():
        c = fwd[t] = figcurves.chords(rising(c),tol)
        put('vf_vs_if'+TAG(t),'if_A','vf_V',[[sig(i),sig(v)] for i,v in c],t,cap+' and '+f['vf_high'][1] if t==25 and 'vf_high' in f else cap,page,'about +/- 5 mV')
    def vf(t,i):
        a = np.array(fwd[t])
        return float(np.interp(i,a[:,0],a[:,1])) if a[0,0]<=i<=a[-1,0]*1.001 else None
    # reverse
    for name in ('ir','ir2'):
        if name not in f:
            continue
        page,cap,temps,k,ends = f[name]
        fig,cs = figure(pdf,(page,cap,ends),f.get('strokes'),f,len(temps))
        if f['file'] in ('1n5817','1n5820'):        # three parts in one figure, told apart by where they end
            cs = [c for c in join(cs) if abs(c[-1][0]-vr)<(4.5 if vr<40 else 2)]
        for t,c in ordered(cs,temps,cap).items():
            pts = [(max(x*vr/100 if f.get('percent') else x,0),y*k) for x,y in f.get('ir_line',{}).get(t) or figcurves.dense(c,fig)]      # ir_line: the middle of the line as measured on the rendered page
            if 'ir_to' in f:             # the drawn curves turn straight up at the rated voltage and run into each other: kept to this part of it
                pts = [q for q in pts if q[0]<=f['ir_to']*vr]
            above = pts[0][0]>vr         # 1N4001: the shared figure starts just above its rating
            if above:
                pts = [(max(x*vr/100 if f.get('percent') else x,0),y*k) for x,y in c[:2]]
            elif pts[-1][0]>vr*1.003:
                y = figcurves.value([(x,math.log(y)) for x,y in pts],vr)
                pts = [q for q in pts if q[0]<vr]+[(vr,math.exp(y))]
            put('ir_vs_vr'+TAG(t),'vr_V','ir_uA',[[sig(x),sig(y)] for x,y in figcurves.chords(rising(pts),figcurves.slack(fig,1,lambda y:.05*y,k))],t,cap,page,'about +/- 5 %')
            if above:
                f = {**f,'notes':[n.replace('the leakage curve is kept to this part\'s rated voltage.',f'the leakage curves start above this part\'s {vr:g} V rating, so only their first two points are kept.') for n in f.get('notes',[])]}
                C['ir_vs_vr'+TAG(t)]['cond'] += f'; the figure starts at {pts[0][0]:.3g} V, above this part\'s {vr:g} V rating'
            if f.get('percent'):
                C['ir_vs_vr'+TAG(t)]['cond'] += f'; x converted from percent of rated VRRM, {vr:g} V'
    # capacitance
    if 'cj' in f:
        page,cap,ends = f['cj']
        fig,cs = figure(pdf,(page,cap,ends),f.get('strokes'),f,f.get('cj_count',1))
        if f['file'] in ('1n5817','1n5820'):
            cs = [c for c in cs if abs(c[-1][0]/vr-1)<.05]
        if 'cj_place' in f:             # several parts in one figure, from the lowest curve up
            if f['cj_place'] is None:
                raise ValueError(f'{cap}: {len(cs)} curves, the entry does not say which one is this part\'s')
            cs = [stacked(cs,cap)[f['cj_place']]]
        c, = cs
        a,b = f.get('cj_joint',(0,0))           # as vf_joint
        c = rising([(max(x,0),y) for x,y in figcurves.dense(c,fig) if not a<x<b])
        c = [q for q in c if q[0]<=f.get('cj_to',math.inf)]                 # above, the line cannot be told from the axis
        if c[-1][0]>vr*1.01:            # a figure shared with higher ratings: end at this part's own
            c = [q for q in c if q[0]<vr]+[(vr,figcurves.value(c,vr))]
        cj = [[sig(x),sig(y)] for x,y in figcurves.chords(c,figcurves.slack(fig,1,lambda y:.02*y))]
        put('cj_vs_vr','vr_V','cj_pF',cj,25,cap,page,'about +/- 2 %')
        hertz = f.get('cj_f','1 MHz')
        C['cj_vs_vr']['cond'] += f', {hertz}' if hertz else ', the figure names no frequency'
        xs,ys = np.array(cj).T
        if 'cj_pF' not in p:
            p['cj_pF'] = dict(typ=sig(float(np.interp(4,xs,ys)),3),cond=('VR 4 V, 1 MHz, 25 C' if hertz else 'VR 4 V'+(', 25 C' if amb['cj'] is not None else ''))+'; read off the typical curve, the table gives no value',src='ds',loc=C['cj_vs_vr']['loc'],method='digitized',uncertainty='+/- 3 %')
        g = np.linspace(0,xs[-1],4000)
        charge = lambda y:float(((y[1:]+y[:-1])/2*np.diff(g)).sum())
        q = charge(np.interp(g,xs,ys))/1e3
        p['qc_nC'] = dict(typ=sig(q,3),cond=f'junction charge, integral of the typical capacitance curve from 0 to {xs[-1]:.3g} V'+('' if xs[0]<.2 else f', held constant below {xs[0]:g} V'),src='ds',loc=C['cj_vs_vr']['loc'],method='computed')
    if 'qc' in f:                   # silicon carbide: the charge the maker measured, against reverse voltage
        page,cap,ends = f['qc']
        fig,(c,) = figure(pdf,(page,cap,ends))
        amb['qc'] = amb['cj']
        put('qc_vs_vr','vr_V','qc_nC',[[sig(x),sig(y)] for x,y in figcurves.chords(rising([(max(x,0),max(y,0)) for x,y in figcurves.dense(c,fig)]),figcurves.slack(fig,1,lambda y:.02*y))],25,cap,page,'about +/- 2 %')
    if 'surge' in f:
        page,cap,ends = f['surge']
        fig,(c,) = figure(pdf,(page,cap,ends))
        C['ifsm_vs_cycles'] = dict(x='cycles_count',y='ifsm_A',points=[[sig(x),sig(y)] for x,y in figcurves.chords(rising(figcurves.dense(c,fig)),figcurves.slack(fig,1,lambda y:.02*y))],cond='8.3 ms half sine, 60 Hz',method='digitized',src='ds',loc=f'p. {page} {cap.rstrip(".")}',uncertainty=how+'about +/- 2 %')
    for key,text in f.get('remarks',{}).items():
        C[key]['note'] = text
    for find,why in f.get('drawn',{}).items():      # {curve, or 'curve / curve': why the find of curvecheck.py is what the sheet draws}
        for key in find.split(' / '):
            C[key]['note'] = ' '.join(filter(None,(C[key].get('note'),curvecheck.DRAWN+why+'.')))
    # the straight-line forward model the converter solver wants
    lo,hi = f['fit']
    hot = max((t for t in fwd if 25<t<=125),default=max(t for t in fwd if t>=25))
    for t in sorted({25,hot}):
        end = min(hi,fwd[t][-1][0])
        i = np.linspace(max(lo,fwd[t][0][0]),end,12)
        y = [vf(t,x) for x in i]
        if None in y:
            raise ValueError(f'forward curve at {t} C does not cover {lo}-{hi} A')
        rd,v0 = np.polyfit(i,y,1)
        miss = float(np.abs(v0+rd*i-np.array(y)).max())*1e3
        for key,val,what in (('vf_knee_fit'+TAG(t)+'_V',v0,'V0'),('rd_fit'+TAG(t)+'_ohm',rd,'Rd')):
            p[key] = dict(typ=sig(val),cond=f'{what} of the least-squares line VF = V0 + Rd*IF, {amb["vf"]} {t} C typical, max residual {miss:.1f} mV',src='ds',loc=f'fit to curves.vf_vs_if{TAG(t)} over {sig(i[0],3):g}-{sig(end,3):g} A',method='fit')
    # curve against table
    def rated(cond,unit):
        m = re.search(unit+r' ([\d.]+) (m?)[AV]\b',cond)
        return float(m[1])*(1e-3 if m[2] else 1) if m else vr if 'rated VR' in cond else None
    for key,(name,x,cond) in f.get('read',{}).items():          # a table row that cannot be used: the curve's value in its place
        c = C[name]
        p[key] = dict(typ=sig(float(np.interp(x,*zip(*c['points']))),2),cond=cond,src='ds',loc=c['loc'],method='digitized',uncertainty=c['uncertainty'].split('; ')[-1])
    against = []
    for key,row in list(p.items()):
        if row.get('method')=='digitized':
            continue
        t = re.search(r'\b(-?\d+) C\b',row.get('cond',''))
        t = int(t[1]) if t else 25
        got = None
        if re.match(r'vf_(?!knee)',key) and t in fwd:
            got = vf(t,rated(row['cond'],'IF'))
        elif re.match(r'ir_',key) and 'ir_vs_vr'+TAG(t) in C:
            a = np.array(C['ir_vs_vr'+TAG(t)]['points'])
            v = rated(row['cond'],'VR')
            got = float(np.interp(v,a[:,0],a[:,1])) if a[0,0]<=v<=a[-1,0]*1.03 else None
        elif re.fullmatch(r'cj_(\w+_)?pF',key) and 'cj' in f and row.get('method')!='digitized':
            v = rated(row['cond'],'VR')
            got = float(np.interp(v,xs,ys))
        elif key[:3]=='qc_' and 'qc' in f and row.get('method')!='computed':
            got = float(np.interp(rated(row['cond'],'VR'),*np.array(C['qc_vs_vr']['points']).T))
        if got is None:
            continue
        if key[:2]=='vf':
            against.append((key,got,row.get('typ'),row.get('max')))
        if key[:2]=='vf' and 'typ' in row and abs(got-row['typ'])>VOLTS+10**-decimals(row['typ'])/2:
            notes.append(f'{key}: the typical curve reads {got:.3f} V, the table {row["typ"]:g} V typical ({(got-row["typ"])*1e3:+.0f} mV, more than reading and rounding explain): figure and table disagree, both are kept.')
        elif 'typ' in row and abs(got/row['typ']-1)>(.1 if key[:2]!='ir' else .3):
            notes.append(f'{key}: the typical curve reads {sig(got,3):g}, the table {row["typ"]:g} typical ({got/row["typ"]-1:+.0%}): figure and table disagree, both are kept.')
        if 'max' in row and (got>row['max']*1.02 or key[:2]=='vf' and sig(got,3)>row['max']):
            notes.append(f'{key}: the typical curve reads {sig(got,3):g}, above the table maximum of {row["max"]:g}: figure and table disagree, both are kept.')
    typed = [(round((g-t)*1e3,1),k) for k,g,t,_ in against if t]
    print(f'   {mpn}: VF curve against table: '+(f'largest deviation from typical {max(typed,key=lambda q:abs(q[0]))[0]:+} mV ({max(typed,key=lambda q:abs(q[0]))[1]}), {len(typed)} rows' if typed
        else 'maxima only, curve to maximum '+', '.join(f'{(g/m):.2f}' for _,g,_,m in against if m)))
    if 'shared' in f:
        notes.append(f'Forward curves: {f["shared"]}, while their limits differ; the vf rows are this part\'s own.')
    date = lambda path:datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
    source = lambda i,kind,url,rev,path:dict(id=i,kind=kind,url=url,revision=rev,retrieved=date(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    sources = [source('ds','datasheet',Path(str(pdf)+'.url').read_text().strip() if 'folder' in f else f"https://www.onsemi.com/pdf/datasheet/{f['file']}-d.pdf" if maker=='onsemi' and not copy else pdf.with_suffix('.url').read_text().strip() if copy else ('' if '//' in f['address'] else 'https://www.vishay.com/docs/')+f['address'],f['revision'],pdf)]
    models,gaps = [],[]
    lib = col.get('model',f.get('model'))
    if lib:
        path = cache/'onsemi'/(lib+'.lib')
        cards = spicediode.read(path.read_text(errors='replace'))
        (name,card), = cards.items()
        url = f'https://www.onsemi.com/download/models/lib/{lib}.lib'
        sources.append(source('model','model',url,f'onsemi PSpice library, .model {name}, as served',path))
        for key,arg,k in (('is_A','is',1),('n_ratio','n',1),('rs_ohm','rs',1),('cjo_pF','cjo',1e12),('tt_ns','tt',1e9)):
            if card.get(arg):
                rest = dict(is_A=('eg','xti','ikf','isr','nr','bv','ibv'),cjo_pF=('vj','m')).get(key,())
                extra = ', '.join(f'{r.upper()} {card[r]:g}' for r in rest if r in card)
                p['model_'+key] = dict(typ=sig(card[arg]*k,6),cond=f'.model {name}: {arg.upper()}'+(f' ({extra})' if extra else ''),src='model',loc=f'.model {name}',method='model')
        said = []
        for t in sorted({25,hot}):
            pts = [[i,sig(spicediode.forward(cards,i,t))] for i,_ in C['vf_vs_if'+TAG(t)]['points']]
            C['vf_vs_if_model'+TAG(t)] = dict(x='if_A',y='vf_V',points=pts,cond=f'TJ {t} C, maker\'s model by PSpice\'s diode equations',method='model',src='model',loc=f'.model {name}')
            top = min(p['if_avg_A']['max'],hi,fwd[t][-1][0])
            i,d = max(((i,m-v) for (i,v),(_,m) in zip(C['vf_vs_if'+TAG(t)]['points'],pts) if .02*top<=i<=2*top),key=lambda q:abs(q[1]))
            if abs(d)>.06:
                notes.append(f'The model misses the forward curve by {d*1e3:+.0f} mV at {t} C: use vf_vs_if{TAG(t)} at that temperature, not the model.')
            said.append(f'VF at {t} C, {top:g} A: model {spicediode.forward(cards,top,t)*1e3:.0f} mV, curve {vf(t,top)*1e3:.0f} mV; largest gap from 2 % to 200 % of that current {d*1e3:+.0f} mV at {i:g} A')
        volts = [v for v,_ in cj] if 'cj' in f else [sig(v) for v in np.linspace(0,vr,21)]
        pts = [[v,sig(spicediode.capacitance(cards,v)*1e12)] for v in volts]
        C['cj_vs_vr_model'] = dict(x='vr_V',y='cj_pF',points=pts,cond='depletion capacitance CJO/(1 + VR/VJ)^M of the maker\'s model',method='model',src='model',loc=f'.model {name}')
        if 'cj' in f:
            v,d = max(((v,m/c-1) for (v,c),(_,m) in zip(cj,pts)),key=lambda q:abs(q[1]))
            qm = charge(np.array([spicediode.capacitance(cards,x)*1e12 for x in g]))/1e3
            said.append(f'CJ up to {d:+.0%} off the curve (at {v:g} V); junction charge {sig(qm,3):g} nC against {p["qc_nC"]["typ"]:g} nC')
        else:
            said.append('The sheet has no capacitance to hold against the model\'s')
        notes.append('Maker\'s model against the data sheet curves. '+'. '.join(said)+'.')
        v,i = C['ir_vs_vr']['points'][-1]
        leak = -spicediode.current(cards,-v)*1e6
        if not .5<leak/i<2:
            notes.append(f'The model leaks {sig(leak,2):g} uA at {v:g} V, 25 C against {i:g} uA on the curve: take leakage from ir_vs_vr, not from the model.')
        if card.get('bv',1e9)<vr:
            notes.append(f'The model breaks down at BV {card["bv"]:g} V, below the {vr:g} V rating: do not simulate it above {card["bv"]:g} V.')
        differs = spicediode.ngspice_differs(cards)
        if differs:
            notes.append('Do not run the card unchanged in ngspice 41: it '+', '.join(differs)+'. The *_model curves here use the PSpice equations.')
        models.append(dict(kind='spice',url=url,note=f'.model {name}; values in params model_*, evaluated curves *_model. Not committed.'))
    else:
        gaps.append(dict(key='spice_model',reason=f['model_why'] if 'model_why' in f else 'onsemi\'s model library path returns no file under this part\'s name.' if maker=='onsemi' else 'The sheet names no SPICE model; '+('none was looked for elsewhere.' if copy else 'Vishay\'s model list was not searched for it.')))
    if 'cj' not in f:
        gaps += [dict(key=q,reason=f['cj_why']) for q in ('cj_pF','cj_vs_vr') if q not in p]+[dict(key='qc_nC',reason='No capacitance curve to integrate.')]
    if 'ir' not in f:
        gaps.append(dict(key='ir_vs_vr',reason=f['ir_why']))
    if 'qrr_nC' not in p:
        gaps.append(dict(key='qrr_nC',reason='Only a recovery time'+(' in a small-signal test' if p['if_avg_A']['max']<.5 else '')+' is published, no charge.' if 'trr_ns' in p else 'No reverse-recovery data published'+('; qc_nC is the junction charge from the capacitance curve.' if 'cj' in f else '.')))
    if 'theta_K_W' not in p:
        if 'theta_why' not in f and f.get('rows','')[:len(BAT_ROWS)]!=BAT_ROWS:
            raise ValueError('no thermal resistance declared and no reason given')
        gaps.append(dict(key='theta_K_W',reason=f['theta_why'] if 'theta_why' in f else 'The sheet gives no thermal resistance, only 225 mW at 25 C ambient derated by 1.8 mW/C.' if mpn!='BAT54LT1G' else 'The sheet gives no thermal resistance, only 200 mW at 25 C ambient derated by 1.6 mW/C.'))
    gaps += [dict(key=x,reason=y) for x,y in f.get('why',{}).items()]
    if 'lands_mm' not in col.get('package',f['package']):
        gaps.append(dict(key='lands_mm',reason='Axial part: the data sheet gives no hole pattern.' if 'xial' in col.get('package',f['package'])['name'] else 'The data sheet gives no land pattern.'))
    if len([k for k in C if re.fullmatch(r'ir_vs_vr(_\w+)?',k)])==1:
        gaps.append(dict(key='ir_vs_vr_hot',reason='Leakage is drawn at 25 C only; the hot limit is a table row.'))
    gaps.append(dict(key='stock',reason='No distributor listing looked up.'))
    row = p['vf_V']
    if 'template' in f:
        amps = p['if_avg_A']['max']
        f['what'] = f'{vr:g} V '+(f'{amps:g} A ' if amps>=1 else f'{amps*1e3:g} mA ')+f['what']
        f['family'] = f.get('family') or f"{maker} {re.split('[,-]',mpn)[0].rstrip('X')}, {f['technology']} ({f['kind']})"
    summary = (f"{mpn}: {f['what'].format(**col)}; VF {row.get('typ') or row['max']:g} V {'typ' if 'typ' in row else 'max'} ({row['cond'].split(',')[0]}), IR {p['ir_uA']['max']:g} uA max at 25 C, "
        +(f"CJ {p['cj_pF'].get('typ',p['cj_pF'].get('max')):g} pF, " if 'cj_pF' in p else 'no capacitance published, ')+f"{'maker SPICE model evaluated' if models else 'no SPICE model'}.")
    package = {**{k:v for k,v in col.get('package',f['package']).items() if v is not None},'src':'ds'}
    return dict(schema='haslam.part/1',mpn=mpn,manufacturer=maker,**({'ambiguities':f['doubts']} if 'doubts' in f else {}),**{'class':'diode'},status='research record',summary=summary,
        family=f.get('family') or maker+' '+(', '.join(f['parts']) if 'parts' in f else mpn),variants=[],sources=sources,package=package,params=p,curves=C,models=models,gaps=gaps,notes=f.get('notes',[])+notes)


def join(curves):
    """Curves still in two pieces: the end of one lies within reach of the start of the other."""
    out = sorted(curves,key=lambda c:c[0][0])
    k = 0
    while k<len(out):
        c = out[k]
        for d in out[k+1:]:
            if -6<d[0][0]-c[-1][0]<6 and abs(math.log(d[-1][1]/c[-1][1]))<.5 and d[0][0]>c[0][0]+15:
                near = figcurves.value(c,d[0][0]) or c[-1][1]
                if abs(math.log(d[0][1]/near))<.12:
                    c.extend(q for q in d if q[0]>c[-1][0])
                    out.remove(d)
                    break
        else:
            k += 1
    return out


STRICT = False          # a find of curvecheck.py stops the record; the older entries, which were looked at once, only print it


def build(job):
    """One part, checked and written: (failed, text to print)."""
    mpn,cache,out = job
    say = io.StringIO()
    with contextlib.redirect_stdout(say):
        try:
            rec = junction.absolute(record(mpn,cache))
            path = out/partlib.filename(mpn)
            problems = partlib.check(modelcheck.state(rec),path)+misplaced(rec['curves'])
            finds = curvecheck.faults(rec)
            odd = [f'{k}: {what} at {where}, {size:.3g}' for k,what,where,size in finds if not curvecheck.explained(rec,k)]
            odd += [f'{k}: declared as drawn, but curvecheck.py finds nothing there' for k in PARTS[mpn][0].get('drawn',{}) if k not in {q[0] for q in finds}]
            if STRICT:
                problems += odd
            elif odd:
                print('   look at the figure:',*odd,sep='\n      ')
        except ValueError as e:
            problems = e
        if problems:
            print(f'FAILED {mpn}: {problems}')
        else:
            partlib.write(path,rec)
            print(rec['summary'])
            for n in rec.get('notes',[]):
                print('   -',n)
    return bool(problems),say.getvalue()


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'diode')
    a.add_argument('--jobs',type=int,default=1,help='parts read at the same time')
    a = a.parse_args(argv)
    bad = 0
    with multiprocessing.Pool(a.jobs) as pool:
        for failed,text in pool.imap(build,[(m,a.cache,a.out) for m in (PARTS if 'all' in a.part else a.part)]):
            print(text,end='',flush=True)
            bad += failed
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
