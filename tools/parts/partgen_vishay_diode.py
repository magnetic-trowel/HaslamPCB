# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Vishay diodes from the data sheet and Vishay's SPICE models.

    python partgen_vishay_diode.py CACHE_DIR PART [PART ...] | all [--out records/diode]

CACHE_DIR holds the data sheets, model text files and Design Tools tabs named in PARTS. Nothing is
downloaded and nothing from the cache is committed.

Table rows and packages are declared in PARTS, because the tables merge cells across parts and
columns; every declared number must be printed on page 1 or 2 or the part is refused. The curves are
read from the vector figures (figvec.py), the temperatures assigned in the order the figure labels
them. Models are evaluated with PSpice's diode equations (spicediode.py) at the points of the data
sheet curves. Curve against table and model against curve are compared and written into the record.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

import figcurves
import figvec
from diode_order import VOLTS,misplaced
import modelcheck
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import spicediode

TAG = lambda t:'' if t==25 else f'_{t}C' if t>0 else f'_m{-t}C'
KA = {'1':'K (cathode, colour band)','2':'A (anode)'}
SMP = dict(name='SMP (DO-220AA), Vishay outline',body_mm=[3.61,2.18,1.15],pins=KA,
    lands_mm=[[1,-.6985,0,2.67,2.54],[2,1.6525,0,.762,1.27]],
    loc='p.4 Mounting pad layout: 2.67 x 2.54 mm and 0.762 x 1.27 mm pads, gap 0.635 mm; outline body 3.19-3.61 x 1.88-2.18 x 0.85-1.15 mm, 3.70-4.00 mm over the leads',
    note='The large pad is the cathode: the colour band is on the side of the wide bottom tab. Origin at the centre of the land pattern extent (4.067 mm), not the body centre. body_mm lists outline maxima. Pin numbers assigned here (cathode = 1).')
SOD123 = dict(name='SOD-123, Vishay outline',body_mm=[2.85,1.70,1.35],pins={'1':'K (cathode, cathode bar)','2':'A (anode)'},
    lands_mm=[[1,-1.675,0,.85,.85],[2,1.675,0,.85,.85]],
    loc='p.4 Foot print recommendation: pads 0.85 x 0.85 mm, gap 2.5 mm; outline 2.7 +/- 0.15 x 1.55 +/- 0.15 x 1.175 +/- 0.175 mm, 3.7 +/- 0.15 mm over the leads',
    note='body_mm lists outline maxima. Pin 1 = cathode, as in the p.1 circuit drawing.')
LEAD = 'junction to lead'
PULSE = ', pulse test 300 us, 1 % duty cycle'
R = 'p.1 Maximum Ratings, '
E = 'p.2 Electrical Characteristics, '
H = 'p.2 Thermal Characteristics, '
A = 'p.1 Absolute Maximum Ratings, '

# rows: key, values as printed, factor to the key's unit, condition, place
PARTS = {
 'SS3H10-E3/57T': dict(pdf='ss3h9.pdf',doc='88752/ss3h9.pdf',revision='SS3H9, SS3H10, Document Number 88752, Revision 13-Nov-2025',tab=88752,
    models=[('pspice','98084/_p_ss3h10.txt','_p_ss3h10.txt','PSPICE .MODEL ss3h10, Vishay General Semiconductor Taiwan, 2016/6/7')],
    what='100 V 3 A high-barrier Schottky rectifier in SMC (DO-214AB)',family='Vishay SS3H9, SS3H10 (SMC, 3 A, 90-100 V); marking MS10',
    variants=['SS3H10-E3/9AT: same part on a 3500-piece 13" reel'],
    package=dict(name='SMC (DO-214AB), Vishay outline',body_mm=[7.11,6.22,2.62],pins=KA,lands_mm=[[1,-3.205,0,1.72,3.2],[2,3.205,0,1.72,3.2]],
        loc='p.4 Mounting Pad Layout: pad width 1.52 mm MIN, height 3.20 mm MIN, gap 4.69 mm MAX, outer extent 8.13 mm REF; outline 6.60-7.11 x 5.59-6.22 x 2.06-2.62 mm',
        note='The pad layout gives only limits: gap 4.69 mm and outer extent 8.13 mm give a pad width of 1.72 mm. body_mm lists outline maxima. Pin numbers assigned here (cathode = 1).'),
    rows=[('vrrm_V',dict(max=100),1,'repetitive peak reverse voltage',R+'VRRM'),('vr_dc_V',dict(max=100),1,'DC blocking voltage',R+'VDC'),
        ('if_avg_A',dict(max=3.0),1,'average forward rectified current at TL = 115 C; Fig. 1 holds 3 A to a case temperature of 125 C, then falls linearly to 0 at 175 C',R+'IF(AV); p.3 Fig. 1'),
        ('ifsm_A',dict(max=100),1,'8.3 ms single half sine-wave superimposed on rated load; Fig. 2 falls to 25 A at 100 cycles, 60 Hz',R+'IFSM; p.3 Fig. 2'),
        ('irrm_A',dict(max=1.0),1,'peak repetitive reverse surge current, tp 2 us, 1 kHz',R+'IRRM'),('dv_dt_V_us',dict(max=10000),1,'critical rate of rise of reverse voltage',R+'dV/dt'),
        ('tj_max_C',dict(min=-65,max=175),1,'operating junction and storage temperature',R+'TJ, TSTG'),
        ('vf_V',dict(max=.8),1,'IF 3 A, TJ 25 C'+PULSE,E+'VF'),('vf_125C_V',dict(max=.65),1,'IF 3 A, TJ 125 C'+PULSE,E+'VF'),
        ('ir_uA',dict(max=20),1,'VR 100 V, TJ 25 C, pulse <= 40 ms',E+'IR'),('ir_125C_uA',dict(max=4),1e3,'VR 100 V, TJ 125 C, pulse <= 40 ms (printed in mA)',E+'IR'),
        ('theta_K_W',dict(typ=20),1,LEAD+', TL 25 C',H+'RthJL'),('theta_ja_K_W',dict(typ=50),1,'junction to ambient, PCB with 14 x 14 mm copper pad areas',H+'RthJA'),
        ('mass_g',dict(typ=.235),1,'unit weight','p.2 Ordering Information')],
    vf=('Fig. 3',[-40,25,125,150,175]),ir=('Fig. 4',[-40,25,125,150,175],1),cj='Fig. 5',cj4=None,zth='Fig. 6',fit=(.5,3),
    notes=['The table rates 3 A at a lead temperature of 115 C; Fig. 1 keeps 3 A to a case temperature of 125 C. if_avg_A cites both.']),
 'SS2PH10-M3/84A': dict(pdf='ss2ph9.pdf',doc='84682/ss2ph9.pdf',revision='SS2PH9, SS2PH10, Document Number 84682, Revision 08-Mar-2022',tab=84682,
    models=[('spice','89855/ss2ph10.txt','ss2ph10.txt','SPICE3 subcircuit ss2ph10, Thomatronik GmbH (no version line)'),
        ('pspice','98082/_p_ss2ph10.txt','_p_ss2ph10.txt','PSPICE .MODEL ss2ph10, Vishay General Semiconductor Taiwan, 2020/4/8')],
    what='100 V 2 A high-barrier Schottky rectifier in SMP (DO-220AA)',family='Vishay SS2PH9, SS2PH10 (SMP, 2 A, 90-100 V); marking 210',
    variants=['SS2PH10-M3/85A: same part on a 10 000-piece 13" reel'],package=SMP,
    rows=[('vrrm_V',dict(max=100),1,'repetitive peak reverse voltage',R+'VRRM'),
        ('if_avg_A',dict(max=2.0),1,'average forward rectified current; Fig. 1: 2 A to a lead temperature of 150 C, then linear to 0 at 175 C',R+'IF(AV); p.3 Fig. 1'),
        ('ifsm_A',dict(max=50),1,'8.3 ms single half sine-wave superimposed on rated load',R+'IFSM'),
        ('eas_J',dict(max=11.25),1e-3,'non-repetitive avalanche energy, TJ 25 C, IAS 1.5 A, L 10 mH (printed in mJ)',R+'EAS'),('dv_dt_V_us',dict(max=10000),1,'voltage rate of change at rated VR',R+'dV/dt'),
        ('tj_max_C',dict(min=-55,max=175),1,'operating junction and storage temperature',R+'TJ, TSTG'),
        ('vf_V',dict(typ=.77,max=.8),1,'IF 2 A, TJ 25 C'+PULSE,E+'VF'),('vf_125C_V',dict(typ=.62,max=.66),1,'IF 2 A, TJ 125 C'+PULSE,E+'VF'),
        ('ir_uA',dict(typ=.1,max=1.0),1,'VR 100 V, TJ 25 C, pulse <= 40 ms',E+'IR'),('ir_125C_uA',dict(typ=60,max=500),1,'VR 100 V, TJ 125 C, pulse <= 40 ms',E+'IR'),
        ('cj_pF',dict(typ=65),1,'VR 4 V, 1 MHz',E+'CJ'),
        ('theta_K_W',dict(typ=15),1,LEAD+', PCB with 15 x 15 mm copper pad areas',H+'RthJL'),('theta_jc_K_W',dict(typ=25),1,'junction to the top centre of the body',H+'RthJC'),
        ('theta_ja_K_W',dict(typ=110),1,'junction to ambient, PCB with 15 x 15 mm copper pad areas',H+'RthJA'),('mass_g',dict(typ=.024),1,'unit weight','p.2 Ordering Information')],
    vf=('Fig. 3',[-40,25,125,150,175]),ir=('Fig. 4',[-40,25,125,150,175],1),cj='Fig. 5',cj4=65,zth='Fig. 6',surge=('Fig. 2',50),fit=(.5,2)),
 'V3PM10-M3/H': dict(pdf='v3pm10.pdf',doc='87465/v3pm10.pdf',revision='V3PM10, Document Number 87465, Revision 08-Mar-2022',tab=87465,
    models=[('pspice','98332/p_v3pm10.txt','p_v3pm10.txt','PSpice .MODEL V3PM10, Vishay, Nov 11, 2021')],
    what='100 V 3 A trench MOS barrier Schottky rectifier in SMP (DO-220AA)',family='Vishay V3PM10 (SMP, TMBS); marking 3MB',
    variants=['V3PM10-M3/I: same part on a 10 000-piece 13" reel','V3PM10HM3/H, V3PM10HM3/I: AEC-Q101 qualified'],package=SMP,
    rows=[('vrrm_V',dict(max=100),1,'repetitive peak reverse voltage',R+'VRRM'),
        ('if_avg_A',dict(max=3),1,'DC forward current, mounted on 10 x 10 mm copper pad area PCB; Fig. 1 (RthJM 15 C/W): 3 A to a mount temperature of 146 C, then linear to 0 at 175 C',R+'IF(AV) (1); p.3 Fig. 1'),
        ('if_free_air_A',dict(max=2.1),1,'DC forward current, free air, recommended copper pad area',R+'IF(AV) (2)'),
        ('ifsm_A',dict(max=80),1,'10 ms single half sine-wave superimposed on rated load',R+'IFSM'),
        ('tj_max_C',dict(min=-40,max=175),1,'operating junction temperature',R+'TJ'),('tstg_C',dict(min=-55,max=175),1,'storage temperature',R+'TSTG'),
        ('vf_V',dict(typ=.67,max=.75),1,'IF 3 A, TA 25 C'+PULSE,E+'VF'),('vf_1A5_V',dict(typ=.56),1,'IF 1.5 A, TA 25 C'+PULSE,E+'VF'),
        ('vf_125C_V',dict(typ=.58,max=.66),1,'IF 3 A, TA 125 C'+PULSE,E+'VF'),('vf_1A5_125C_V',dict(typ=.49),1,'IF 1.5 A, TA 125 C'+PULSE,E+'VF'),
        ('ir_uA',dict(max=.2),1e3,'VR 100 V, TA 25 C, pulse <= 5 ms (printed in mA)',E+'IR'),('ir_125C_uA',dict(typ=1.5,max=4.0),1e3,'VR 100 V, TA 125 C, pulse <= 5 ms (printed in mA)',E+'IR'),
        ('ir_70V_uA',dict(typ=.001),1e3,'VR 70 V, TA 25 C (printed in mA)',E+'IR'),('ir_70V_125C_uA',dict(typ=.8),1e3,'VR 70 V, TA 125 C (printed in mA)',E+'IR'),
        ('cj_pF',dict(typ=300),1,'VR 4 V, 1 MHz',E+'CJ'),
        ('theta_K_W',dict(typ=15),1,'junction to mount, PCB with specific copper pad areas',H+'RthJM'),('theta_ja_K_W',dict(typ=125),1,'junction to ambient, free air, recommended PCB, 1 oz pad area',H+'RthJA'),
        ('mass_g',dict(typ=.024),1,'unit weight','p.2 Ordering Information')],
    vf=('Fig. 3',[-40,25,100,125,150,175]),ir=('Fig. 4',[-40,25,100,125,150,175],1e3),cj='Fig. 5',cj4=300,zth='Fig. 6',fit=(.5,3)),
 'V8PM10-M3/H': dict(pdf='v8pm10.pdf',doc='87620/v8pm10.pdf',revision='V8PM10, Document Number 87620, Revision 29-Jan-2019',tab=87620,
    models=[('pspice','98299/p_v8pm10.txt','p_v8pm10.txt','PSpice .MODEL cards V8DM10 (25 C) and V8DM10-125 (125 C behaviour with .temp 27), Vishay, Mar 29, 2021')],
    what='100 V 8 A trench MOS barrier Schottky rectifier in SMPC (TO-277A)',family='Vishay V8PM10 (SMPC, TMBS); marking 8M10',
    variants=['V8PM10-M3/I: same part on a 6500-piece 13" reel','V8PM10HM3/H, V8PM10HM3/I: AEC-Q101 qualified'],
    package=dict(name='SMPC (TO-277A), Vishay outline',body_mm=[6.15,4.35,1.2],pins={'1':'A (anode, right lead)','2':'A (anode, left lead)','3':'K (cathode, large pad)'},
        lands_mm=[[1,1.04,2.765,1.4,1.27],[2,-1.04,2.765,1.4,1.27],[3,0,-1.04,4.8,4.72]],
        loc='p.4 Mounting Pad Layout: cathode pad 4.80 x 4.72 mm MIN, anode pads 1.40 x 1.27 mm MIN with centres 1.04 mm either side of the centre line, overall 6.80 mm; outline body 4.25-4.35 x 6.05-6.15 x 1.00-1.20 mm',
        note='Drawn as in the data sheet: cathode up, pins 2 and 1 left and right at the bottom. Origin at the centre of the land pattern extent (6.80 mm). The sheet labels the cathode K; 3 is assigned here. Join both anode leads on the board. body_mm lists outline maxima.'),
    rows=[('vrrm_V',dict(max=100),1,'repetitive peak reverse voltage',R+'VRRM'),
        ('if_avg_A',dict(max=8),1,'DC forward current, mounted on 30 x 30 mm pad areas, aluminium PCB; Fig. 1: 8 A to a mount temperature of 154 C, then linear to 0 at 175 C',R+'IF(AV) (1); p.3 Fig. 1'),
        ('if_free_air_A',dict(max=3.7),1,'DC forward current, free air, recommended pad area',R+'IF(AV) (2)'),
        ('ifsm_A',dict(max=140),1,'10 ms single half sine-wave superimposed on rated load',R+'IFSM'),
        ('tj_max_C',dict(min=-40,max=175),1,'operating junction temperature',R+'TJ'),('tstg_C',dict(min=-55,max=175),1,'storage temperature',R+'TSTG'),
        ('vf_V',dict(typ=.69,max=.75),1,'IF 8 A, TA 25 C'+PULSE,E+'VF'),('vf_4A_V',dict(typ=.57),1,'IF 4 A, TA 25 C'+PULSE,E+'VF'),
        ('vf_125C_V',dict(typ=.6,max=.66),1,'IF 8 A, TA 125 C'+PULSE,E+'VF'),('vf_4A_125C_V',dict(typ=.5),1,'IF 4 A, TA 125 C'+PULSE,E+'VF'),
        ('ir_uA',dict(max=.06),1e3,'VR 100 V, TA 25 C, pulse <= 5 ms (printed in mA)',E+'IR'),('ir_125C_uA',dict(typ=3,max=8),1e3,'VR 100 V, TA 125 C, pulse <= 5 ms (printed in mA)',E+'IR'),
        ('ir_70V_uA',dict(typ=.01),1e3,'VR 70 V, TA 25 C (printed in mA)',E+'IR'),('ir_70V_125C_uA',dict(typ=1.5),1e3,'VR 70 V, TA 125 C (printed in mA)',E+'IR'),
        ('cj_pF',dict(typ=800),1,'VR 4 V, 1 MHz',E+'CJ'),
        ('theta_K_W',dict(typ=4),1,'junction to mount, 30 x 30 mm aluminium PCB',H+'RthJM'),('theta_ja_K_W',dict(typ=75),1,'junction to ambient, free air, recommended PCB, 2 oz pad area',H+'RthJA'),
        ('mass_g',dict(typ=.1),1,'unit weight','p.2 Ordering Information')],
    vf=('Fig. 3',[-40,25,100,125,150,175]),ir=('Fig. 4',[-40,25,100,125,150,175],1e3),cj='Fig. 5',cj4=800,zth='Fig. 6',fit=(1,8)),
 'VSSA310S-E3/61T': dict(pdf='vssa310s.pdf',doc='89138/vssa310s.pdf',revision='VSSA310S, Document Number 89138, Revision 02-Nov-2020',tab=89138,
    models=[('pspice','98633/p_vssa310s.txt','p_vssa310s.txt','PSPICE .MODEL VSSA310S, Vishay General Semiconductor Taiwan, 2023/7/3')],
    what='100 V 3 A trench MOS barrier Schottky rectifier in SMA (DO-214AC)',family='Vishay VSSA310S (SMA, TMBS); marking V3B',
    variants=['VSSA310S-E3/5AT: same part on a 7500-piece 13" reel'],
    package=dict(name='SMA (DO-214AC), Vishay outline',body_mm=[4.5,2.79,2.29],pins=KA,lands_mm=[[1,-1.79,0,1.7,1.68],[2,1.79,0,1.7,1.68]],
        loc='p.4 Mounting Pad Layout: pad width 1.52 mm MIN, height 1.68 mm MIN, gap 1.88 mm MAX, outer extent 5.28 mm REF; outline 3.99-4.50 x 2.54-2.79 x 1.98-2.29 mm',
        note='The pad layout gives only limits: gap 1.88 mm and outer extent 5.28 mm give a pad width of 1.70 mm. body_mm lists outline maxima. Pin numbers assigned here (cathode = 1).'),
    rows=[('vrrm_V',dict(max=100),1,'repetitive peak reverse voltage',R+'VRRM'),('v_br_V',dict(min=100),1,'IR 1 mA, TA 25 C',E+'VBR'),
        ('if_avg_A',dict(max=3.0),1,'DC forward current, 10 x 10 mm pad areas, 1 oz FR4; Fig. 1: 3 A to a mount temperature of 100 C, then linear to 0 at 150 C',R+'IF (1); p.3 Fig. 1'),
        ('if_free_air_A',dict(max=1.7),1,'DC forward current, free air, recommended copper pad area',R+'IF (2)'),
        ('ifsm_A',dict(max=60),1,'10 ms single half sine-wave superimposed on rated load',R+'IFSM'),
        ('eas_J',dict(max=24),1e-3,'non-repetitive avalanche energy, TJ 25 C, L 60 mH (printed in mJ)',R+'EAS'),('irrm_A',dict(max=1.0),1,'peak repetitive reverse current, tp 2 us, 1 kHz, TJ 38 C',R+'IRRM'),
        ('tj_max_C',dict(min=-40,max=150),1,'operating junction and storage temperature',R+'TJ, TSTG'),
        ('vf_V',dict(typ=.71,max=.8),1,'IF 3 A, TA 25 C'+PULSE,E+'VF'),('vf_125C_V',dict(typ=.62,max=.7),1,'IF 3 A, TA 125 C'+PULSE,E+'VF'),
        ('ir_uA',dict(typ=3.5,max=150),1,'VR 100 V, TA 25 C, pulse <= 40 ms',E+'IR'),('ir_125C_uA',dict(typ=2.2,max=15),1e3,'VR 100 V, TA 125 C, pulse <= 40 ms (printed in mA)',E+'IR'),
        ('ir_70V_uA',dict(typ=1.0),1,'VR 70 V, TA 25 C',E+'IR'),('ir_70V_125C_uA',dict(typ=.95),1e3,'VR 70 V, TA 125 C (printed in mA)',E+'IR'),
        ('cj_pF',dict(typ=175),1,'VR 4 V, 1 MHz',E+'CJ'),
        ('theta_K_W',dict(typ=25),1,'junction to mount, PCB with 10 x 10 mm copper pad areas',H+'RthJM'),('theta_ja_K_W',dict(typ=135),1,'junction to ambient, free air, recommended PCB, 1 oz pad area',H+'RthJA'),
        ('mass_g',dict(typ=.064),1,'unit weight','p.2 Ordering Information')],
    vf=('Fig. 3',[-40,25,100,125,150]),ir=('Fig. 4',[-40,25,100,125,150],1e3),cj='Fig. 5',cj4=175,zth='Fig. 6',fit=(.5,3)),
 'SS3P6-M3/84A': dict(pdf='ss3p5.pdf',doc='88997/ss3p5.pdf',revision='SS3P5, SS3P6, Document Number 88997, Revision 08-Mar-2022',tab=88997,
    models=[('spice','89859/ss3p6.txt','ss3p6_89859.txt','SPICE3 subcircuit ss3p6, Thomatronik GmbH (no version line); 89860/ss3p6.txt is the same model in PSPICE syntax')],
    what='60 V 3 A Schottky rectifier in SMP (DO-220AA)',family='Vishay SS3P5, SS3P6 (SMP, 3 A, 50-60 V); marking 36',
    variants=['SS3P6-M3/85A: same part on a 10 000-piece 13" reel','SS3P6HM3/84A, SS3P6HM3/85A: automotive grade'],package=SMP,
    rows=[('vrrm_V',dict(max=60),1,'repetitive peak reverse voltage',R+'VRRM'),
        ('if_avg_A',dict(max=3.0),1,'average forward rectified current; Fig. 1: 3 A to a lead temperature of 125 C, then linear to 0 at 150 C',R+'IF(AV); p.3 Fig. 1'),
        ('ifsm_A',dict(max=45),1,'8.3 ms single half sine-wave superimposed on rated load; Fig. 3 falls to 13 A at 100 cycles, 60 Hz',R+'IFSM; p.3 Fig. 3'),
        ('eas_J',dict(max=11.25),1e-3,'non-repetitive avalanche energy, TJ 25 C, IAS 1.5 A, L 10 mH (printed in mJ)',R+'EAS'),('dv_dt_V_us',dict(max=10000),1,'voltage rate of change at rated VR',R+'dV/dt'),
        ('tj_max_C',dict(min=-55,max=150),1,'operating junction and storage temperature',R+'TJ, TSTG'),
        ('vf_V',dict(typ=.71,max=.78),1,'IF 3 A, TJ 25 C'+PULSE,E+'VF'),('vf_125C_V',dict(typ=.61,max=.65),1,'IF 3 A, TJ 125 C'+PULSE,E+'VF'),
        ('ir_uA',dict(max=100),1,'VR 60 V, TJ 25 C, pulse <= 40 ms',E+'IR'),('ir_125C_uA',dict(typ=2.0,max=10),1e3,'VR 60 V, TJ 125 C, pulse <= 40 ms (printed in mA)',E+'IR'),
        ('cj_pF',dict(typ=80),1,'VR 4 V, 1 MHz',E+'CJ'),
        ('theta_K_W',dict(typ=15),1,LEAD+' (terminal of the cathode band), PCB with 15 x 15 mm copper pad areas',H+'RthJL'),('theta_jc_K_W',dict(typ=20),1,'junction to the top centre of the body',H+'RthJC'),
        ('theta_ja_K_W',dict(typ=115),1,'junction to ambient, PCB with 15 x 15 mm copper pad areas',H+'RthJA'),('mass_g',dict(typ=.024),1,'unit weight','p.2 Ordering Information')],
    vf=('Fig. 4',[-40,25,125,150]),ir=('Fig. 7',[-40,25,125,150],1),cj='Fig. 5',cj4=80,zth='Fig. 6',fit=(.5,3)),
 'BAV21W-E3-08': dict(pdf='bav19w_bav20w_bav21w.pdf',doc='86372/bav19w_bav20w_bav21w.pdf',revision='BAV19W, BAV20W, BAV21W, Document Number 86372, Rev. 1.1, 26-Jan-2024',tab=86372,
    models=[('pspice','86421/spice_vishay_bav19w_bav20w_bav21w.txt','spice_vishay_bav19w_bav20w_bav21w.txt','PSpice subcircuit BAV19-20-21W, Vishay Semiconductor GmbH, September 2025')],
    what='200 V (250 V repetitive) 200 mA silicon switching diode in SOD-123',family='Vishay BAV19W (100 V), BAV20W (150 V), BAV21W (200 V); marking AU',
    variants=['BAV21W-E3-18: 10 000-piece 13" reel','BAV21W-HE3_A-08, BAV21W-HE3_A-18: AEC-Q101 qualified'],package=SOD123,
    rows=[('vrrm_V',dict(max=250),1,'repetitive peak reverse voltage',A+'VRRM, BAV21W'),('vr_dc_V',dict(max=200),1,'continuous reverse voltage',A+'VR, BAV21W'),
        ('if_avg_A',dict(max=200),1e-3,'half wave rectification with resistive load, infinite heatsink (printed in mA)',A+'IF(AV)'),('if_dc_A',dict(max=300),1e-3,'DC forward current, infinite heatsink (printed in mA)',A+'IF'),
        ('ifrm_A',dict(max=625),1e-3,'repetitive peak, f >= 50 Hz, 180 degrees, infinite heatsink (printed in mA)',A+'IFRM'),('ifsm_A',dict(max=1),1,'t < 1 s, Tj 25 C',A+'IFSM'),
        ('ptot_W',dict(max=300),1e-3,'FR-4 board with recommended soldering footprint, Tamb 25 C; Fig. 2 falls linearly to 0 at 150 C (printed in mW)',A+'Ptot; p.3 Fig. 2'),
        ('tj_max_C',dict(min=-55,max=150),1,'junction temperature; min is the operating range','p.2 Thermal Characteristics, Tj, Top'),('tstg_C',dict(min=-65,max=150),1,'storage temperature','p.2 Thermal Characteristics, Tstg'),
        ('vf_V',dict(max=1),1,'IF 100 mA, Tamb 25 C',E+'VF'),('vf_200mA_V',dict(max=1.25),1,'IF 200 mA, Tamb 25 C',E+'VF'),
        ('ir_uA',dict(max=100),1e-3,'VR 200 V, Tamb 25 C (printed in nA)',E+'IR, BAV21W'),('ir_100C_uA',dict(max=15),1,'VR 200 V, Tj 100 C',E+'IR, BAV21W'),
        ('rf_ohm',dict(typ=5),1,'dynamic forward resistance, IF 10 mA',E+'rf'),('cj_pF',dict(typ=.5),1,'VR 0 V, 1 MHz',E+'CD'),
        ('trr_ns',dict(max=50),1,'IF 30 mA, IR 30 mA, iR 3 mA, RL 100 ohm',E+'trr'),
        ('theta_K_W',dict(typ=300),1,LEAD+', infinite heat sink',H+'RthJL'),('theta_ja_K_W',dict(typ=420),1,'junction to ambient, JEDEC 51-3, FR-4 with recommended soldering footprint',H+'RthJA'),
        ('mass_g',dict(typ=10.6),1e-3,'package weight (printed in mg)','p.1 Mechanical Data')],
    vf=('Fig. 1',[25,100,150]),ir=('Fig. 4',[25,100,150],1),cj='Fig. 3',cj4=None,small=True,fit=(.01,.1),
    notes=['Fig. 4 stops at 50 V; leakage at 200 V is known only by its limits (0.1 uA at 25 C, 15 uA at 100 C).','The sheet covers BAV19W, BAV20W and BAV21W with one set of curves.']),
 '1N4148W-E3-08': dict(pdf='1n4148w.pdf',doc='86356/1n4148w.pdf',revision='1N4148W, Document Number 86356, Rev. 1.0, 16-Nov-2023',tab=86356,models=[],
    what='75 V (100 V repetitive) 250 mA fast silicon switching diode in SOD-123',family='Vishay 1N4148W (SOD-123); marking AH',
    variants=['1N4148W-E3-18: 10 000-piece 13" reel','1N4148W-HE3_A-08, 1N4148W-HE3_A-18: AEC-Q101 qualified'],package=SOD123,
    rows=[('vrrm_V',dict(max=100),1,'repetitive peak reverse voltage',A+'VRRM'),('vr_dc_V',dict(max=75),1,'reverse voltage',A+'VR'),
        ('if_avg_A',dict(max=250),1e-3,'half wave rectification with resistive load, f >= 50 Hz, infinite heatsink (printed in mA)',A+'IF(AV)'),('if_dc_A',dict(max=300),1e-3,'continuous forward current, infinite heatsink (printed in mA)',A+'IF'),
        ('ifsm_A',dict(max=500),1e-3,'tp < 1 s, infinite heatsink (printed in mA)',A+'IFSM'),('ifsm_1us_A',dict(max=2),1,'tp 1 us, infinite heatsink',A+'IFSM'),
        ('ptot_W',dict(max=280),1e-3,'FR-4 board with recommended soldering footprint, Tamb 25 C; Fig. 2 falls linearly to 0 at 150 C (printed in mW)',A+'Ptot; p.3 Fig. 2'),
        ('tj_max_C',dict(min=-55,max=150),1,'junction temperature; min is the operating range','p.2 Thermal Characteristics, Tj, Top'),('tstg_C',dict(min=-65,max=150),1,'storage temperature','p.2 Thermal Characteristics, Tstg'),
        ('vf_V',dict(max=1.2),1,'IF 100 mA, Tamb 25 C',E+'VF'),('vf_10mA_V',dict(max=1),1,'IF 10 mA, Tamb 25 C',E+'VF'),
        ('ir_uA',dict(max=1),1,'VR 75 V, Tamb 25 C',E+'IR'),('ir_20V_uA',dict(max=25),1e-3,'VR 20 V, Tamb 25 C (printed in nA)',E+'IR'),
        ('ir_100V_uA',dict(max=100),1,'VR 100 V, Tamb 25 C',E+'IR'),('ir_20V_150C_uA',dict(max=50),1,'VR 20 V, TJ 150 C',E+'IR'),
        ('cj_pF',dict(max=1.5),1,'VF = VR = 0 V',E+'CD'),('vfr_V',dict(max=2.5),1,'voltage rise when switching on, 50 mA pulses, tp 0.1 us, rise time < 30 ns',E+'Vfr'),
        ('trr_ns',dict(max=4),1,'IF 10 mA, iR 1 mA, VR 6 V, RL 100 ohm',E+'trr'),
        ('theta_K_W',dict(typ=330),1,LEAD+', infinite heat sink',H+'RthJL'),('theta_ja_K_W',dict(typ=440),1,'junction to ambient, JEDEC 51-3, FR-4 with recommended soldering footprint',H+'RthJA'),
        ('mass_g',dict(typ=10.6),1e-3,'package weight (printed in mg)','p.1 Mechanical Data')],
    vf=('Fig. 1',[25,100,150]),ir=('Fig. 4',[25,100,150],1),cj='Fig. 3',cj4=None,small=True,fit=(.01,.1),
    notes=['The capacitance table row is a maximum at 0 V (1.5 pF); the typical curve reads about 0.45 pF there.']),
 'BAT46W-E3-08': dict(pdf='bat46w.pdf',doc='86406/bat46w.pdf',revision='BAT46W, Document Number 86406, Rev. 1.1, 20-Nov-2025',tab=86406,models=[],
    what='100 V 200 mA small-signal Schottky diode in SOD-123',family='Vishay BAT46W (SOD-123); marking LH',
    variants=['BAT46W-E3-18: 10 000-piece 13" reel','BAT46W-HE3_A-08, BAT46W-HE3_A-18: AEC-Q101 qualified'],package=SOD123,
    rows=[('vrrm_V',dict(max=100),1,'repetitive peak reverse voltage',A+'VRRM'),('v_br_V',dict(min=100),1,'IR 100 uA, pulsed',E+'V(BR)'),
        ('if_avg_A',dict(max=200),1e-3,'forward continuous current, infinite heatsink; no half-wave average rating is given (printed in mA)',A+'IF'),
        ('ifrm_A',dict(max=350),1e-3,'repetitive peak, infinite heatsink (printed in mA)',A+'IFRM'),('ifsm_A',dict(max=750),1e-3,'surge, duty cycle tp/T < 0.5, infinite heatsink; pulse length not stated (printed in mA)',A+'IFSM'),
        ('ptot_W',dict(max=270),1e-3,'FR-4 board with recommended soldering footprint, Tamb 25 C; Fig. 2 falls linearly to 0 at 125 C (printed in mW)',A+'Ptot; p.3 Fig. 2'),
        ('tj_max_C',dict(min=-55,max=125),1,'junction temperature; min is the operating range','p.2 Thermal Characteristics, Tj, Top'),('tstg_C',dict(min=-65,max=150),1,'storage temperature','p.2 Thermal Characteristics, Tstg'),
        ('vf_V',dict(max=1000),1e-3,'IF 250 mA, pulse <= 300 us (printed in mV)',E+'VF'),('vf_10mA_V',dict(max=450),1e-3,'IF 10 mA, pulse <= 300 us (printed in mV)',E+'VF'),('vf_0A1m_V',dict(max=250),1e-3,'IF 0.1 mA, pulse <= 300 us (printed in mV)',E+'VF'),
        ('ir_uA',dict(max=5),1,'VR 75 V, Tamb 25 C',E+'IR'),('ir_50V_uA',dict(max=2),1,'VR 50 V, Tamb 25 C',E+'IR'),('ir_10V_uA',dict(max=.8),1,'VR 10 V, Tamb 25 C',E+'IR'),
        ('ir_60C_uA',dict(max=20),1,'VR 75 V, Tj 60 C',E+'IR'),('cj_pF',dict(typ=10),1,'VR 0 V, 1 MHz',E+'CD'),('cj_1V_pF',dict(typ=6),1,'VR 1 V, 1 MHz',E+'CD'),
        ('theta_K_W',dict(typ=270),1,LEAD+', infinite heatsink',H+'RthJL'),('theta_ja_K_W',dict(typ=370),1,'junction to ambient, JEDEC 51-3, FR-4 with recommended soldering footprint',H+'RthJA'),
        ('mass_g',dict(typ=10.6),1e-3,'package weight (printed in mg)','p.1 Mechanical Data')],
    vf=('Fig. 1',[25,60]),ir=('Fig. 4',[25,60],1),cj='Fig. 3',cj4=None,small=True,fit=(.002,.02),
    notes=['The curves and hot limits stop at 60 C, below the 125 C junction limit: leakage above 60 C has to be extrapolated.']),
}


def sig(x,n=4):
    return float(f'{x:.{n}g}')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def printed(pdf):
    """Every number printed on pages 1 and 2."""
    t = subprocess.run(['pdftotext','-layout','-f','1','-l','2',str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    t = re.sub(r'(?<=\d) (?=000\b)','',t)
    return {float(x) for x in re.findall(r'\d+(?:\.\d+)?',t)}


def interp(points,xs,logx,logy,span):
    """The traces' value at the given x; an x just past the end of the line (1 % of the axis, a
    line's own width) takes the end value, one further out is left out."""
    fx,fy = (np.log10 if logx else np.asarray),(np.log10 if logy else np.asarray)
    pts = np.array(sorted(set(points)))
    u,v = fx(pts[:,0]),fy(pts[:,1])
    out = []
    for x in xs:
        q = float(fx(np.array(x,float))) if not logx or x>0 else -math.inf
        if u[0]-.01*span<=q<=u[-1]+.01*span:
            y = float(np.interp(q,u,v))
            out.append([x,sig(10**y if logy else y)])
    return out


def filled(points,drawn,tol):
    """The curve at round values of x, and between them the points of the line drawn that straight lines from one to the next need to
    stay within tol of it (figcurves.chords)."""
    line = []
    lo,hi = points[0][0],points[-1][0]
    for q in sorted([tuple(p) for p in points]+[q for q in drawn if lo<q[0]<hi]):
        if not line or q[0]>line[-1][0]:
            line.append(q)
    fixed = {p[0]:p[1] for p in points}
    line = [(x,fixed.get(x,y)) for x,y in line]
    at = [k for k,q in enumerate(line) if q[0] in fixed]
    out = [line[0]]
    for a,b in zip(at,at[1:]):
        out += figcurves.chords(line[a:b+1],tol)[1:]
    return [[sig(x),sig(y)] for x,y in out]


def record(mpn,cache):
    f = PARTS[mpn]
    pdf,small = cache/f['pdf'],f.get('small',False)
    seen = printed(pdf)
    p,C,notes = {},{},[]
    for key,vals,k,cond,loc in f['rows']:
        for v in vals.values():
            if abs(v) not in seen:
                raise ValueError(f'{mpn} {key}: {v} is not printed on pages 1-2')
        p[key] = {**{n:sig(v*k,6) for n,v in vals.items()},'cond':cond,'src':'ds','loc':loc}
    figs = {}
    for page in (3,4):
        for g in figvec.figures(str(pdf),page):
            # a caption beside its figure can lose its first word
            m = re.search(r'(?:Fig\. )?(\d+) - ',g['title'])
            if m and not g.get('error'):
                figs['Fig. '+m[1]] = (g,page)
    def place(n,what):
        return f'p.{figs[n][1]} {n} {what}'
    def traces(n,count):
        g = figs[n][0]
        t = [x['points'] for x in g['traces'] if len(x['points'])>3 and x['width']>1]
        if len(t)==count+1 and count==1:
            t = [t[0]+t[1]]             # one curve drawn in two pieces
        if len(t)!=count:
            raise ValueError(f'{mpn} {n}: {len(t)} traces, {count} expected')
        return t
    def curve(key,x,y,points,cond,loc,uncertainty):
        C[key] = dict(x=x,y=y,points=points,cond=cond,method='digitized',src='ds',loc=loc,uncertainty=uncertainty)
    read = 'line vertices read from the PDF vectors, axes calibrated on the grid; '
    # forward: hottest curve furthest left at the bottom of the figure
    n,temps = f['vf']
    unit = 1e-3 if small else 1
    ts = traces(n,len(temps))
    ts = sorted(ts,key=lambda t:-min(q[0] for q in t))
    grid = [a*10**e for e in range(-5,2) for a in (1,2,3,5)]+[.8,1.5,4,8]
    raw = {}
    for c,t in zip(temps,ts):
        inv = [(i*unit,v) for v,i in figcurves.dense(t,figs[n][0])]
        raw[c] = lambda i,inv=inv:interp(inv,[i],True,False,3)[0][1]
        pts = interp(inv,sorted({sig(g,3) for g in grid}),True,False,3)
        curve('vf_vs_if'+TAG(c),'if_A','vf_V',filled(pts,inv,figcurves.slack(figs[n][0],0,lambda v:VOLTS)),f'TJ {c} C, typical',place(n,'Typical Forward Characteristics'),read+'about +/- 5 mV')
    n,temps,k = f['ir']
    ts = sorted(traces(n,len(temps)),key=lambda t:min(q[1] for q in t))
    vr = p['vrrm_V']['max']
    for c,t in zip(temps,ts):
        t = [(x if small else x*vr/100,y*k) for x,y in figcurves.dense(t,figs[n][0])]
        xs = [v for v in ([1,5,10,20,30,40,50,60,75,80,100] if small else [vr*q/100 for q in range(10,101,10)])]
        curve('ir_vs_vr'+TAG(c),'vr_V','ir_uA',filled(interp(t,xs,False,True,max(q[0] for q in t)),t,figcurves.slack(figs[n][0],1,lambda y:.03*y,k)),f'TJ {c} C, typical'+('' if small else f'; x converted from percent of rated VRRM, 100 % = {vr:g} V'),
            place(n,'Typical Reverse Characteristics'),read+'about +/- 3 %')
    n = f['cj']
    t, = traces(n,1)
    lin = figs[n][0]['x']=='linear'
    xs = ([0]if lin else [.1,.2,.5])+[1,2,4,5,10,20,30,40,50,60,80,100]
    pts = filled(interp(t,xs,not lin,not lin,100 if lin else 3),figcurves.dense(t,figs[n][0]),figcurves.slack(figs[n][0],1,lambda y:.02*y))
    curve('cj_vs_vr','vr_V','cj_pF',pts,'TJ 25 C, 1 MHz, typical',place(n,'Typical Junction Capacitance'),read+'about +/- 2 %')
    fig4 = dict(map(tuple,pts)).get(4)
    if 'cj_pF' not in p:
        p['cj_pF'] = dict(typ=fig4,cond='VR 4 V, 1 MHz, TJ 25 C, typical curve; the table gives no value',src='ds',loc=place(n,'Typical Junction Capacitance'),method='digitized',uncertainty='+/- 2 %')
    # stored junction charge from 0 V to the end of the curve, the bias below the first point held at its value
    arr = np.array(sorted(set(t)))
    end = end_v = min(vr,arr[-1,0])
    v = np.concatenate([[0],np.geomspace(max(arr[0,0],.05),end,400)])
    c = np.interp(v,arr[:,0],arr[:,1]) if lin else 10**np.interp(np.log10(np.maximum(v,arr[0,0])),*np.log10(arr).T)
    q = float(((c[1:]+c[:-1])/2*np.diff(v)).sum())/1e3
    p['qc_nC'] = dict(typ=sig(q,3),cond=f'junction charge, integral of the typical CJ curve from 0 to {round(end):g} V',src='ds',loc=place(n,'Typical Junction Capacitance'),method='computed')
    if 'zth' in f:
        n = f['zth']
        ts = [t for t in (x['points'] for x in figs[n][0]['traces'] if x['width']>1)]
        t, = ts
        pts = filled(interp(t,[.01,.02,.05,.1,.2,.5,1,2,5,10,20,50,100],True,True,4),figcurves.dense(t,figs[n][0]),figcurves.slack(figs[n][0],1,lambda y:.03*y))
        curve('zth_vs_time','time_s','zth_K_W',pts,'typical transient thermal impedance, junction to ambient',place(n,'Typical Transient Thermal Impedance'),read+'about +/- 3 %')
    if 'surge' in f:
        n,_ = f['surge']
        t = max((x['points'] for x in figs[n][0]['traces']),key=len)
        curve('ifsm_vs_cycles','cycles_count','ifsm_A',filled(interp(t,[1,2,5,10,20,50,100],True,False,2),figcurves.dense(t,figs[n][0]),figcurves.slack(figs[n][0],1,lambda y:.01*y)),'maximum non-repetitive peak forward surge current, 50 Hz',place(n,'Maximum Non-Repetitive Peak Forward Surge Current'),read+'about +/- 1 %')
    # the straight-line forward model the converter solver wants
    lo,hi = f['fit']
    hot = max((c for c in raw if 25<c<=125),default=None)
    for c in (25,hot):
        i = np.linspace(lo,hi,12)
        y = np.array([raw[c](x) for x in i])
        rd,v0 = np.polyfit(i,y,1)
        miss = float(np.abs(v0+rd*i-y).max())*1e3
        tag = TAG(c)
        for key,val,what in (('vf_knee_fit'+tag+'_V',v0,'V0'),('rd_fit'+tag+'_ohm',rd,'Rd')):
            p[key] = dict(typ=sig(val),cond=f'{what} of the least-squares line VF = V0 + Rd*IF, TJ {c} C typical, max residual {miss:.1f} mV',src='ds',loc=f'fit to curves.vf_vs_if{tag} over {lo:g}-{hi:g} A',method='fit')
    # curve against table
    rated = float(re.search(r'IF ([\d.]+) (m?A)',p['vf_V']['cond'])[1])*(1e-3 if ' mA' in p['vf_V']['cond'] else 1)
    def against(name,table,value,what):
        if table and abs(value/table-1)>.1:
            notes.append(f'{name}: the typical curve reads {sig(value,3):g} at {what}, the table gives {table:g} typ ({value/table-1:+.0%}). Both are kept.')
    try:
        against('VF, V',p['vf_V'].get('typ'),raw[25](rated),f'{rated:g} A, 25 C')
    except IndexError:
        notes.append(f'The forward curves stop below {rated:g} A, the current of the vf_V limit.')
    if 125 in raw and 'vf_125C_V' in p:
        against('VF at 125 C, V',p['vf_125C_V'].get('typ'),raw[125](rated),f'{rated:g} A')
    against('CJ, pF',f['cj4'],fig4 or 1,'4 V')
    for c in (25,125):
        key = 'ir_vs_vr'+TAG(c)
        for row in ('ir'+TAG(c)+'_uA','ir_70V'+TAG(c)+'_uA'):
            if key in C and 'typ' in p.get(row,{}):
                at = float(re.search(r'VR ([\d.]+) V',p[row]['cond'])[1])
                got = dict(map(tuple,C[key]['points'])).get(at)
                if got:
                    against(f'IR at {c} C, uA',p[row]['typ'],got,f'{at:g} V')
        if key in C and 'ir'+TAG(c)+'_uA' in p and C[key]['points'][-1][1]>p['ir'+TAG(c)+'_uA']['max']:
            notes.append(f'The typical leakage curve at {c} C ends above the table maximum.')
    # models
    date = lambda path:datetime.date.fromtimestamp(Path(path).stat().st_mtime).isoformat()
    sources = [dict(id='ds',kind='datasheet',url='https://www.vishay.com/docs/'+f['doc'],revision=f['revision'],retrieved=date(pdf),sha256=sha(pdf))]
    tab = cache/f"t{f['tab']}.html"
    sources.append(dict(id='tools',kind='web',url=f"https://www.vishay.com/en/product/{f['tab']}/tab/designtools-ppg/",revision='product page, Design Tools tab, read for the model list',retrieved=date(tab),sha256=sha(tab)))
    models,gaps = [],[]
    for sid,doc,file,title in f['models']:
        path = cache/file
        text = path.read_text(errors='replace')
        cards = spicediode.read(text)
        sources.append(dict(id=sid,kind='model',url='https://www.vishay.com/docs/'+doc,revision=title,retrieved=date(path),sha256=sha(path)))
        warm = {25:cards}
        if any(c.endswith('-125') for c in cards):          # V8PM10: one card per temperature
            warm = {25:{k:c for k,c in cards.items() if not k.endswith('-125')},125:{k:c for k,c in cards.items() if k.endswith('-125')}}
        elif hot:
            warm[hot] = cards
        for c in warm[25]:
            card = warm[25][c]
            tag = sid if len(warm[25])==1 else f'{sid}_{c.lower()}'
            label = f'.model {c}'
            for key,name,k in (('is_A','is',1),('n_ratio','n',1),('rs_ohm','rs',1),('cjo_pF','cjo',1e12),('tt_ns','tt',1e9)):
                if card.get(name):
                    rest = dict(is_A=('eg','xti','ikf','isr','nr','bv','ibv','tnom'),rs_ohm=('trs1',),cjo_pF=('vj','m')).get(key,())
                    extra = ', '.join(f'{r.upper()} {card[r]:g}' for r in rest if r in card)
                    p[f'{tag}_{key}'] = dict(typ=sig(card[name]*k,6),cond=f'{label}: {name.upper()}'+(f' ({extra})' if extra else ''),src=sid,loc=label,method='model')
        said = []
        for c,cc in warm.items():
            at = 27 if len(warm[25])==1 and c==125 and cc is not cards else c
            base = C['vf_vs_if'+TAG(c)]['points']
            pts = [[i,sig(spicediode.forward(cc,i,at))] for i,_ in base]
            key = f'vf_vs_if_{sid}'+TAG(c)
            C[key] = dict(x='if_A',y='vf_V',points=pts,cond=f'TJ {c} C, vendor model evaluated with PSpice diode equations'+('; the 125 C card at its nominal 27 C, as the file directs' if at!=c else ''),method='model',src=sid,loc=', '.join('.model '+k for k in cc))
            i,d = max(((i,m-v) for (i,v),(_,m) in zip(base,pts) if .02<=i/p['if_avg_A']['max']<=2),key=lambda q:abs(q[1]))
            j = min(p['if_avg_A']['max'],base[-1][0])
            a,b = raw[c](j)*1e3,spicediode.forward(cc,j,at)*1e3
            said.append(f'VF at {c} C, {j:g} A: model {b:.0f} mV, curve {a:.0f} mV; largest gap from 2 % to 200 % of rated current {d*1e3:+.0f} mV at {i:g} A')
        pts = [[v,sig(spicediode.capacitance(warm[25],v)*1e12)] for v,_ in C['cj_vs_vr']['points']]
        C[f'cj_vs_vr_{sid}'] = dict(x='vr_V',y='cj_pF',points=pts,cond='depletion capacitance CJO/(1 + VR/VJ)^M of the vendor model, nominal temperature',method='model',src=sid,loc=', '.join('.model '+k for k in warm[25]))
        v,d = max(((v,m/c-1) for (v,c),(_,m) in zip(C['cj_vs_vr']['points'],pts)),key=lambda q:abs(q[1]))
        grid = np.linspace(0,end_v,2001)
        c = np.array([spicediode.capacitance(warm[25],x) for x in grid])
        qm = float(((c[1:]+c[:-1])/2*np.diff(grid)).sum())*1e9
        said.append(f"CJ up to {d:+.0%} off the curve (at {v:g} V); junction charge to {round(end_v):g} V {sig(qm,3):g} nC against {p['qc_nC']['typ']:g} nC")
        notes.append(f'Vendor model ({sid}) against the data sheet curves. '+'. '.join(said)+'.')
        end = C['ir_vs_vr']['points'][-1]
        leak = -spicediode.current(warm[25],-end[0])*1e6
        if not .5<leak/end[1]<2:
            notes.append(f'The {sid} model leaks {sig(leak,2):g} uA at {end[0]:g} V, 25 C against {end[1]:g} uA on the curve: take leakage from ir_vs_vr, not from the model.')
        differs = spicediode.ngspice_differs(cards)
        if differs:
            notes.append(f'Do not run the {sid} card unchanged in ngspice 41: it '+', '.join(differs)+'. The *_'+sid+' curves here use the PSpice equations.')
        models.append(dict(kind='spice',url='https://www.vishay.com/docs/'+doc,note=title+'. Card values in params '+sid+'_*, evaluated curves *_'+sid+'. Not committed.'))
    if 'trr_ns' in p:
        gaps.append(dict(key='qrr_nC',reason='Only a reverse recovery time in a small-signal test is published, no charge.'))
    else:
        gaps.append(dict(key='qrr_nC',reason='No reverse-recovery data published; qc_nC is the junction charge from the CJ curve.'))
    if not models:
        gaps.append(dict(key='spice_model',reason=f"Vishay's Design Tools tab for this part (product {f['tab']}) lists no SPICE model."))
    if 'surge' not in f:
        gaps.append(dict(key='ifsm_vs_cycles',reason='No surge curve digitized; the single-pulse rating is ifsm_A.'))
    if 'zth' not in f:
        gaps.append(dict(key='zth_vs_time',reason='No transient thermal impedance published.'))
    gaps.append(dict(key='vf_max_vs_if',reason='Only typical forward curves are published; the maxima are the table rows.'))
    gaps.append(dict(key='stock',reason='No distributor listing looked up.'))
    cj = p['cj_pF']
    summary = (f"{mpn}: {f['what']}; VF {p['vf_V'].get('typ',p['vf_V']['max']):g} V {'typ' if 'typ' in p['vf_V'] else 'max'} at {rated:g} A, IR {p['ir_uA']['max']:g} uA max at 25 C, "
        f"CJ {cj.get('typ',cj.get('max')):g} pF, {'vendor SPICE model evaluated' if models else 'no vendor SPICE model'}.")
    package = {**{k:v for k,v in f['package'].items() if k not in ('loc','note')},'src':'ds','loc':f['package']['loc'],'note':f['package']['note']}
    return dict(schema='haslam.part/1',mpn=mpn,manufacturer='Vishay Semiconductors' if small else 'Vishay General Semiconductor',**{'class':'diode'},status='research record',summary=summary,
        family=f['family'],variants=f['variants'],sources=sources,package=package,params=p,curves=C,models=models,gaps=gaps,notes=f.get('notes',[])+notes)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'diode')
    a = a.parse_args(argv)
    for mpn in PARTS if 'all' in a.part else a.part:
        rec = record(mpn,a.cache)
        path = a.out/partlib.filename(mpn)
        problems = partlib.check(modelcheck.state(rec),path)+misplaced(rec['curves'])
        if problems:
            raise SystemExit(f'{mpn}: {problems}')
        partlib.write(path,rec)
        print(rec['summary'])
        for n in rec.get('notes',[]):
            print('   -',n)


if __name__=='__main__':
    sys.exit(main())
