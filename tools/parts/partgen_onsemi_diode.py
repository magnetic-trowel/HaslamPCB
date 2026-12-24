# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for onsemi, Vishay and other makers' diodes from the data sheet and onsemi's SPICE models.

    python partgen_onsemi_diode.py CACHE_DIR PART [PART ...] | all [--out records/diode]

CACHE_DIR/onsemi holds `<file>.pdf` and `<model>.lib`, CACHE_DIR/vishay the sheets with maker='Vishay',
CACHE_DIR/lcsc copies of other makers' sheets under their LCSC part code, each with its address in `<code>.url`. Nothing is downloaded and nothing from the cache is
committed.

Table rows are declared per sheet (partgen_fet.declared: every number must be printed on its page), with
the parts of one sheet as columns. The curves come from the vector figures (figvec.py); a figure whose
labels sit off its grid has its axis ends declared here, which figvec checks against labels and grid.
Curves are told apart by their order at a common current or voltage. Models are evaluated with PSpice's
diode equations (spicediode.py). Curve against table and model against curve are written into the record.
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
from partgen_fet import declared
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
    return dict(name='SOT-23-3 (TO-236-3, onsemi CASE 318)',body_mm=[2.9,1.3,1.0],pins=dict(zip('123',pins)),
        lands_mm=[[1,-.95,.975,.56,.95],[2,.95,.975,.56,.95],[3,0,-.975,.56,.95]],
        loc='case outline 318 "Recommended mounting footprint": pads 0.56 x 0.95 mm, pitch 0.95, 2.90 mm over the pad rows. Body nominal',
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
  vf=(3,'Figure 1.',[150,100,25],1,(lin(.5,1.2),log(.1,10))),ir=(3,'Figure 2.',[25,100,150],1e6,None),cj=(3,'Figure 3.',(lin(0,200),log(1,100))),ambient='TC',fit=(.2,2),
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
if_avg_A|1|//715|0.001|average rectified over any 20 ms, FR-5 board; the continuous rating is 215 mA
if_dc_A|1|//215|0.001|forward current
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
  package=two('SOD123 (Diodes Incorporated)',[2.65,1.55,1.05],3.15,.9,.95,'p. 4 "Suggested Pad Layout": X 0.900, Y 0.950, X1 4.050 over both; body E x D x A typical',note=CATHODE1),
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
  package=two('SOD-323 (Hottech)',[1.7,1.3,.85],2.15,.7,.7,'p. 3 "SOD-323 Suggested Pad Layout": pads 0.7 x 0.7 mm, centres 2.15 mm apart; body E x D x A2 middles',note=CATHODE1),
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
  package=two('SOD-323 (Jingdao)',[1.6,1.3,.95],2.6,1.2,1.2,'p. 3 "The recommended mounting pad size": pads 1.2 x 1.2 mm, gap 1.4 mm; body E x D x A middles'),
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
  package=two('SOD323 (Nexperia)',[1.7,1.25,.95],2.2,.6,.6,'p. 7 "Reflow soldering footprint for SOD323": solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; p. 6 body, middles'),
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
  package=two('SOD123F (Nexperia)',[2.6,1.6,1.1],2.8,1.2,1.2,'p. 5 "Reflow soldering footprint for SOD123F": solder lands 1.2 x 1.2 mm, centres 2.8 mm apart; body as named in table 3'),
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
  package=two('SC-90 (SOD323F, Nexperia)',[1.7,1.25,.725],2.2,.6,.6,'p. 8 "Reflow soldering footprint for SC-90 (SOD323F)": solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; p. 7 body, middles'),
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
  vf=(5,'Fig. 3. Forward current as a function of forward voltage',[150,125,85,25,-40],1,(lin(0,1.2),powers(1e-4,1))),ir=(5,'Fig. 4. Reverse current as a function of reverse voltage',[25,60,85,125],1e6,(lin(0,100),powers(1e-9,1e-2))),
  cj=(5,'Fig. 5. Diode capacitance as a function of reverse voltage',None),fit=(.02,.2),what='100 V 250 mA Schottky diode in SOD-323F'),
'BAT60AE6327':dict(maker='Infineon',file='C117485',revision='BAT60A..., 2007-04-19',ambient='TA',
  package=two('SOD323 (Infineon)',[1.7,1.25,.9],2.5,.8,.6,'p. 5 "Foot Print": pads 0.8 x 0.6 mm, gap 1.7 mm; body nominal',note=CATHODE1),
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
  package=two('SOD323 (Infineon)',[1.7,1.25,.9],2.5,.8,.6,'p. 5 "Foot Print": pads 0.8 x 0.6 mm, gap 1.7 mm; body nominal',note=CATHODE1),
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
  package=two('SC-90 (SOD323F, Nexperia)',[1.7,1.25,.725],2.2,.6,.6,'p. 5 "Reflow soldering footprint for SC-90 (SOD323F)": solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; p. 4 body, middles'),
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
    ('EH','SOD-123F','375','60','330',two('SOD123F (Nexperia)',[2.6,1.6,1.1],2.8,1.2,1.2,'p. 7 "Reflow soldering footprint SOD123F": solder lands 1.2 wide between the 1.6 and 4.0 mm marks; p. 6 body, middles')),
    ('EJ','SOD-323F','360','55','350',two('SC-90 (SOD323F, Nexperia)',[1.7,1.25,.725],2.2,.6,.6,'p. 7 "Reflow soldering footprint SOD323F": solder lands 0.60 wide between the 1.60 and 2.80 mm marks; p. 6 body, middles')))},
'PMEG6020AELRX':dict(maker='Nexperia',file='C552938',revision='PMEG6020AELR, 1 January 2023',ambient='Tamb',
  package=two('SOD123W (CFP3, Nexperia)',[2.6,1.7,1.0],2.8,1.2,1.2,'p. 9 Fig. 17 "Reflow soldering footprint for CFP3": solder lands 1.2 x 1.2 mm, 2.8 mm between their centres; p. 2 body, nominal'),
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
'PMEG10010ELR':dict(maker='Nexperia',file='C179426',revision='PMEG10010ELR, 1 January 2023',ambient='Tamb',
  package=two('SOD123W (CFP3, Nexperia)',[2.6,1.7,1.0],2.8,1.2,1.2,'p. 10 Fig. 17 "Reflow soldering footprint for CFP3": solder lands 1.2 x 1.2 mm, 2.8 mm between their centres; p. 2 body, nominal'),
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
  package=two('SOD123 (Diodes Incorporated)',[2.65,1.55,1.05],3.15,.9,.95,'p. 4 "Suggested Pad Layout": X 0.90, Y 0.95, X1 4.05 over both; body typical'),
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
  package=dict(name='SMA (DO-214AC, MDD)',body_mm=[4.15,2.55,2.15],loc='p. 1 outline, middles of the printed limits; the sheet gives no land pattern',note='Cathode band at pin 1. The onsemi SMA land in MBRA340T3G (2.0 x 2.0 mm pads at 2.0 mm) fits this outline.'),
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
  package=dict(name='SMC (DO-214AB, MDD)',body_mm=[7.1,6.25,2.65],loc='p. 1 outline: body 6.50-7.10 x 5.60-6.25 x 2.00-2.65 mm, maxima; the sheet gives no land pattern',note='Cathode band at pin 1.'),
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
'1N4448W':dict(maker='JSCJ',file='C8601',revision='C,Jul,2012',ambient='Ta',package=dict(name='SOD-123 (JSCJ)',body_mm=[2.69,1.6,1.145],loc='the sheet draws the package without dimensions: the body is that of the Star Sea SOD-123 (LCSC C89640, p. 1), middles',note='The sheet gives no land pattern. The cathode is at the band.'),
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
  package=two('SOD-123FL (MDD)',[2.75,1.8,1.125],3.2,1.2,1.2,'p. 3 "Suggested Pad Layout": A 1.2, B 1.2, C 3.2 between centres, E 4.4 over both; p. 1 body, middles',note=CATHODE1),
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
PARTS = {}
for _name,_f in SHEETS.items():
    for _mpn,_c in _f.get('parts',{_name:_f.get('columns',{})}).items():
        PARTS[_mpn] = (_f,_c)


def figure(pdf,spec,strokes=None,f={}):
    page,caption,ends = spec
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
    """{temperature: curve} for curves listed in ascending value of x (at a common y) or of y (at a common x)."""
    if len(curves)!=len(temps):
        raise ValueError(f'{what}: {len(curves)} curves, {len(temps)} expected')
    if x_for:                       # forward: voltage at the lowest current every curve reaches
        at = max(min(p[1] for p in c) for c in curves)*1.05
        key = lambda c:figcurves.crossing(c,at)
    else:
        at = max(c[0][0] for c in curves)
        key = lambda c:figcurves.value(c,at)
    return {t:c for t,c in zip(temps,sorted(curves,key=key)) if t is not None}         # None: the curve of another part in the figure


def smooth(points,fig,most=40):
    return [[sig(x),sig(y)] for x,y in figcurves.thin(points,fig,most=most)[0]]


def record(mpn,cache):
    f,col = PARTS[mpn]
    maker = f.get('maker','onsemi')
    copy = re.fullmatch(r'C\d+',f['file'])          # LCSC's copy of the maker's sheet
    pdf = cache/('lcsc' if copy else {'STMicroelectronics':'st'}.get(maker,maker.lower()))/(f['file']+'.pdf')
    p = declared(pdf,re.sub(r'\{(\w+)\}',lambda m:col[m[1]],f['rows'].strip()))
    for k,v in p.items():
        v['loc'] = re.match(r'p\. \d+',v['loc'])[0]+(' Maximum ratings' if k[:3] in ('vrr','vrs','if_','ifs','ifr','tj_','dv_','pd_','vr_') else ' Thermal characteristics' if k.startswith('theta') else ' Electrical characteristics')
    C,notes,amb = {},[],f.get('ambient','TJ')
    vr = p['vrrm_V']['max']
    how = 'traced from the pixels of a picture, axes from its grid lines; ' if 'eye' in f else 'line vertices read from the PDF vectors, axes from the grid; '
    def put(key,x,y,points,t,cap,page,unc):
        points = [q for i,q in enumerate(points) if not i or q[0]>max(r[0] for r in points[:i])]
        C[key] = dict(x=x,y=y,points=points,cond=f'{amb} {t:g} C, typical',method='digitized',src='ds',loc=f'p. {page} {cap.rstrip(".")}',uncertainty=how+unc)
    # forward
    page,cap,temps,k,ends = f['vf']
    fig,cs = figure(pdf,(page,cap,ends),f.get('strokes'),f)
    vs = f.get('vscale',1)
    if f.get('swapped'):
        at = max(c[0][0] for c in cs)
        if len(cs)!=len(temps):
            raise ValueError(f'{cap}: {len(cs)} curves')
        fwd = dict(zip(temps,sorted(cs,key=lambda c:figcurves.value(c,at))))
        fwd = {t:[(i*k,v*vs) for i,v in figcurves.thin(c,fig,most=40)[0]] for t,c in fwd.items()}
    else:
        fwd = {t:[(i*k,v*vs) for v,i in figcurves.thin(c,fig,most=40)[0]] for t,c in ordered(cs,temps,cap,True).items()}
    if 'cut' in f:
        fwd = {t:[q for q in c if q[0]<=f['cut']] for t,c in fwd.items()}
    if 'vf_high' in f:              # the 25 C curve to high current is a figure of its own
        page5,cap5 = f['vf_high']
        g,(c,) = figure(pdf,(page5,cap5,None))
        top = [(i*k,v) for i,v in figcurves.thin(c,g,most=30)[0]]
        fwd[25] = [q for q in fwd[25] if q[0]<top[0][0]]+top
    for t,c in fwd.items():
        put('vf_vs_if'+TAG(t),'if_A','vf_V',[[sig(i),sig(v)] for i,v in c],t,cap+(' and '+f['vf_high'][1] if t==25 and 'vf_high' in f else ''),page,'about +/- 5 mV')
    def vf(t,i):
        a = np.array(fwd[t])
        return float(np.interp(math.log(i),np.log(a[:,0]),a[:,1])) if a[0,0]<=i<=a[-1,0]*1.001 else None
    # reverse
    for name in ('ir','ir2'):
        if name not in f:
            continue
        page,cap,temps,k,ends = f[name]
        fig,cs = figure(pdf,(page,cap,ends),f.get('strokes'),f)
        if f['file'] in ('1n5817','1n5820'):        # three parts in one figure, told apart by where they end
            cs = [c for c in join(cs) if abs(c[-1][0]-vr)<(4.5 if vr<40 else 2)]
        for t,c in ordered(cs,temps,cap).items():
            pts = [(x*vr/100 if f.get('percent') else x,y*k) for x,y in c]
            above = pts[0][0]>vr         # 1N4001: the shared figure starts just above its rating
            if above:
                pts = pts[:2]
            elif pts[-1][0]>vr*1.003:
                y = figcurves.value([(x,math.log(y)) for x,y in pts],vr)
                pts = [q for q in pts if q[0]<vr]+[(vr,math.exp(y))]
            put('ir_vs_vr'+TAG(t),'vr_V','ir_uA',[[sig(x),sig(y)] for x,y in figcurves.thin(pts,dict(x='linear',y='log',limits=(0,vr,pts[0][1]/2,pts[-1][1]*2)),most=20)[0]],t,cap,page,'about +/- 5 %')
            if above:
                C['ir_vs_vr'+TAG(t)]['cond'] += f'; the figure starts at {pts[0][0]:.3g} V, above this part\'s {vr:g} V rating'
            if f.get('percent'):
                C['ir_vs_vr'+TAG(t)]['cond'] += f'; x converted from percent of rated VRRM, {vr:g} V'
    # capacitance
    if 'cj' in f:
        page,cap,ends = f['cj']
        fig,cs = figure(pdf,(page,cap,ends),f.get('strokes'),f)
        if f['file'] in ('1n5817','1n5820'):
            cs = [c for c in cs if abs(c[-1][0]/vr-1)<.05]
        if 'cj_place' in f:             # several parts in one figure, from the lowest curve up
            cs = [sorted(cs,key=lambda c:c[0][1])[f['cj_place']]]
        c, = cs
        cj = [[sig(max(x,0)),sig(y)] for x,y in figcurves.thin(c,fig,most=30)[0] if x<=vr*1.01]
        put('cj_vs_vr','vr_V','cj_pF',cj,25,cap,page,'about +/- 2 %')
        C['cj_vs_vr']['cond'] += ', 1 MHz'
        xs,ys = np.array(cj).T
        if 'cj_pF' not in p:
            p['cj_pF'] = dict(typ=sig(float(np.interp(4,xs,ys)),3),cond='VR 4 V, 1 MHz, 25 C; read off the typical curve, the table gives no value',src='ds',loc=C['cj_vs_vr']['loc'],method='digitized',uncertainty='+/- 3 %')
        g = np.linspace(0,xs[-1],4000)
        charge = lambda y:float(((y[1:]+y[:-1])/2*np.diff(g)).sum())
        q = charge(np.interp(g,xs,ys))/1e3
        p['qc_nC'] = dict(typ=sig(q,3),cond=f'junction charge, integral of the typical capacitance curve from 0 to {xs[-1]:.3g} V'+('' if xs[0]<.2 else f', held constant below {xs[0]:g} V'),src='ds',loc=C['cj_vs_vr']['loc'],method='computed')
    if 'surge' in f:
        page,cap,ends = f['surge']
        fig,(c,) = figure(pdf,(page,cap,ends))
        C['ifsm_vs_cycles'] = dict(x='cycles_count',y='ifsm_A',points=smooth(c,fig,12),cond='8.3 ms half sine, 60 Hz',method='digitized',src='ds',loc=f'p. {page} {cap.rstrip(".")}',uncertainty=how+'about +/- 2 %')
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
            p[key] = dict(typ=sig(val),cond=f'{what} of the least-squares line VF = V0 + Rd*IF, {amb} {t} C typical, max residual {miss:.1f} mV',src='ds',loc=f'fit to curves.vf_vs_if{TAG(t)} over {sig(i[0],3):g}-{sig(end,3):g} A',method='fit')
    # curve against table
    def rated(cond,unit):
        m = re.search(unit+r' ([\d.]+) (m?)[AV]\b',cond)
        return float(m[1])*(1e-3 if m[2] else 1) if m else vr if 'rated VR' in cond else None
    for key,row in list(p.items()):
        t = re.search(r'\b(-?\d+) C\b',row.get('cond',''))
        t = int(t[1]) if t else 25
        got = None
        if re.match(r'vf_(?!knee)',key) and t in fwd:
            got = vf(t,rated(row['cond'],'IF'))
        elif re.match(r'ir_',key) and 'ir_vs_vr'+TAG(t) in C:
            a = np.array(C['ir_vs_vr'+TAG(t)]['points'])
            v = rated(row['cond'],'VR')
            got = float(np.exp(np.interp(v,a[:,0],np.log(a[:,1])))) if a[0,0]<=v<=a[-1,0]*1.03 else None
        elif key=='cj_pF' and 'cj' in f and row.get('method')!='digitized':
            v = rated(row['cond'],'VR')
            got = float(np.interp(v,xs,ys))
        if got is None:
            continue
        if 'typ' in row and abs(got/row['typ']-1)>(.1 if key[:2]!='ir' else .3):
            notes.append(f'{key}: the typical curve reads {sig(got,3):g}, the table {row["typ"]:g} typical ({got/row["typ"]-1:+.0%}). Both are kept.')
        if 'max' in row and got>row['max']*1.02:
            notes.append(f'{key}: the typical curve reads {sig(got,3):g}, above the table maximum of {row["max"]:g}.')
    if 'shared' in f:
        notes.append(f'Forward curves: {f["shared"]}, while their limits differ; the vf rows are this part\'s own.')
    date = lambda path:datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
    source = lambda i,kind,url,rev,path:dict(id=i,kind=kind,url=url,revision=rev,retrieved=date(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    sources = [source('ds','datasheet',f"https://www.onsemi.com/pdf/datasheet/{f['file']}-d.pdf" if maker=='onsemi' else pdf.with_suffix('.url').read_text().strip() if copy else ('' if '//' in f['address'] else 'https://www.vishay.com/docs/')+f['address'],f['revision'],pdf)]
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
        pts = [[v,sig(spicediode.capacitance(cards,v)*1e12)] for v,_ in cj]
        C['cj_vs_vr_model'] = dict(x='vr_V',y='cj_pF',points=pts,cond='depletion capacitance CJO/(1 + VR/VJ)^M of the maker\'s model',method='model',src='model',loc=f'.model {name}')
        v,d = max(((v,m/c-1) for (v,c),(_,m) in zip(cj,pts)),key=lambda q:abs(q[1]))
        qm = charge(np.array([spicediode.capacitance(cards,x)*1e12 for x in g]))/1e3
        said.append(f'CJ up to {d:+.0%} off the curve (at {v:g} V); junction charge {sig(qm,3):g} nC against {p["qc_nC"]["typ"]:g} nC')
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
        gaps.append(dict(key='spice_model',reason='onsemi\'s model library path returns no file under this part\'s name.' if maker=='onsemi' else 'The sheet names no SPICE model; '+('none was looked for elsewhere.' if copy else 'Vishay\'s model list was not searched for it.')))
    if 'cj' not in f:
        gaps += [dict(key='cj_vs_vr',reason=f['cj_why']),dict(key='qc_nC',reason='No capacitance curve to integrate.')]
    if 'ir' not in f:
        gaps.append(dict(key='ir_vs_vr',reason=f['ir_why']))
    if 'qrr_nC' not in p:
        gaps.append(dict(key='qrr_nC',reason='Only a recovery time in a small-signal test is published, no charge.' if 'trr_ns' in p else 'No reverse-recovery data published'+('; qc_nC is the junction charge from the capacitance curve.' if 'cj' in f else '.')))
    if 'theta_K_W' not in p:
        gaps.append(dict(key='theta_K_W',reason=f['theta_why'] if 'theta_why' in f else 'The sheet gives no thermal resistance, only 225 mW at 25 C ambient derated by 1.8 mW/C.' if mpn!='BAT54LT1G' else 'The sheet gives no thermal resistance, only 200 mW at 25 C ambient derated by 1.6 mW/C.'))
    gaps += [dict(key=x,reason=y) for x,y in f.get('why',{}).items()]
    if 'lands_mm' not in col.get('package',f['package']):
        gaps.append(dict(key='lands_mm',reason='Axial part: the data sheet gives no hole pattern.' if 'eye' not in f or 'xial' in col.get('package',f['package'])['name'] else 'The data sheet gives no land pattern.'))
    if len([k for k in C if re.fullmatch(r'ir_vs_vr(_\w+)?',k)])<2:
        gaps.append(dict(key='ir_vs_vr_hot',reason='Leakage is drawn at 25 C only; the hot limit is a table row.'))
    gaps.append(dict(key='stock',reason='No distributor listing looked up.'))
    row = p['vf_V']
    summary = (f"{mpn}: {f['what'].format(**col)}; VF {row.get('typ',row['max']):g} V {'typ' if 'typ' in row else 'max'} ({row['cond'].split(',')[0]}), IR {p['ir_uA']['max']:g} uA max at 25 C, "
        f"CJ {p['cj_pF'].get('typ',p['cj_pF'].get('max')):g} pF, {'maker SPICE model evaluated' if models else 'no SPICE model'}.")
    package = {**{k:v for k,v in col.get('package',f['package']).items() if v is not None},'src':'ds'}
    return dict(schema='haslam.part/1',mpn=mpn,manufacturer=maker,**{'class':'diode'},status='research record',summary=summary,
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


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'diode')
    a = a.parse_args(argv)
    bad = 0
    for mpn in PARTS if 'all' in a.part else a.part:
        try:
            rec = record(mpn,a.cache)
        except ValueError as e:
            print(f'FAILED {mpn}: {e}')
            bad += 1
            continue
        path = a.out/partlib.filename(mpn)
        problems = partlib.check(partlib.annotate(rec),path)
        if problems:
            print(f'FAILED {mpn}: {problems}')
            bad += 1
            continue
        partlib.write(path,rec)
        print(rec['summary'])
        for n in rec['notes']:
            print('   -',n)
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
