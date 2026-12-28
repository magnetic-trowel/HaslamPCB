# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for small AOS, onsemi, Vishay and Infineon MOSFETs from the maker's sheet and model.

    python partgen_fet.py CACHE_DIR PART [PART ...|all] [--spice] [--out records/mosfet]

CACHE_DIR holds `aos/<part>.pdf`, `onsemi/<file>.pdf`, `onsemi/<file>.lib`, `vishay/fet/<file>.pdf` and
`infineon/<file>.pdf`. Nothing is downloaded and
nothing from the cache is committed.

AOS sheets share one table layout, which `aos_rows` parses. The others differ, so their rows are declared
in SHEETS and every declared number must be printed on the page it is declared for. Curves come from the
vector figures (figvec.py, figcurves.py). A figure is found by its caption, its curves are told apart by
their order, and each is compared with the table: the difference is written on the curve, and a
capacitance or gate-charge curve more than 40 % off the table stops the part. --spice runs the maker's
model (spicefet.py, needs ngspice) and stores what it measures.
"""
import argparse
import datetime
import functools
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

import figauto
import figcheck
import figcurves
import junction
import figread
import figvec
import modelcheck
import _haslam  # noqa: F401
from haslam.parts import library as partlib
import spicefet

SOT23_ON = dict(name='SOT-23-3 (TO-236-3, onsemi CASE 318)',body_mm=[2.9,1.3,1.0],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.95,.975,.56,.95],[2,.95,.975,.56,.95],[3,0,-.975,.56,.95]],
    loc='case outline 318 "Recommended mounting footprint": pads 0.56 x 0.95 mm, pitch 0.95, 2.90 over the pad rows. Body D x E x A nominal. '
        'Origin at the pattern centre, y down, drain pad at -y as in the top view')
SOT23_527 = dict(name='SOT-23 / SuperSOT-3 (onsemi CASE 527AG)',body_mm=[2.92,1.4,.95],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.95,1.1,1.,1.4],[2,.95,1.1,1.,1.4],[3,0,-1.1,1.,1.4]],
    loc='case outline 527AG "Land pattern recommendation": pads 1.00 x 1.40 mm, columns 1.90 apart, rows 2.20 apart. Body D x E1 x A nominal. '
        'Origin at the pattern centre, y down, drain pad at -y as in the top view')
SOIC8 = dict(name='SOIC-8 (onsemi CASE 751EB)',body_mm=[4.9,3.9,1.75],pins={'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D'},
    lands_mm=[[i+1,round(-1.905+1.27*i,3),2.8,.65,1.75] for i in range(4)]+[[5+i,round(1.905-1.27*i,3),-2.8,.65,1.75] for i in range(4)],
    loc='case outline 751EB "Land pattern recommendation": pads 0.65 x 1.75 mm, pitch 1.27, rows 5.60 apart. Height is the 1.75 maximum. '
        'Drawn as in the top view: pins 1-4 along the bottom from the left, y down')
DPAK = dict(name='DPAK-3 (onsemi CASE 369AA)',body_mm=[6.54,6.1,2.28],pins={'1':'G','2':'D','3':'S','4':'D (tab)'},
    lands_mm=[[1,-2.285,4.39,1.6,3.],[3,2.285,4.39,1.6,3.],[4,0,-2.79,5.8,6.2]],
    loc='case outline 369AA "Recommended mounting footprint": tab 5.80 x 6.20 mm, leads 1.60 x 3.00 mm, 6.17 over the leads, 2.58 between tab and leads. '
        'Lead 2 is cut short and has no land. Origin at the pattern centre, y down')

TO92 = dict(name='TO-92-3 (onsemi CASE 135AN)',body_mm=[4.76,3.62,4.825],
    loc='case outline 135AN: body 4.32-5.20 wide, 3.05-4.19 deep, 4.32-5.33 high (middles); leads in line at 1.27 mm, 0.36-0.56 x 0.30-0.52 mm',
    note='Through-hole, straight leads (CASE 135AR is the lead-formed version). The sheet gives no hole or land pattern, so none is stored.')
TO220 = dict(name='TO-220AB (Infineon PG-TO220-3-U05)',body_mm=[10.16,4.195,15.365],
    loc='TO-220 package outline, PG-TO220-3-U05: E 9.65-10.67, A 3.56-4.83, D 14.22-16.51 (middles); leads in line at 2.54 mm, b 0.38-1.01 x c 0.36-0.61 mm',
    note='Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is the drain.')
TO220_ON = dict(name='TO-220-3 (onsemi CASE 340AT)',body_mm=[10.16,4.35,15.1],
    loc='case outline 340AT: E 9.65-10.67, A 4.00-4.70, D 13.90-16.30 (middles); leads in line at 2.54 mm (e 2.40-2.67), b 0.55-1.00 x c 0.36-0.60 mm',
    note='Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is the drain.')
TO220_FSC = dict(name='TO-220 (Fairchild TO220Y03)',body_mm=[10.0,4.5,15.38],
    loc='drawing MKT-TO220Y03REV1: 9.80-10.20 wide, 4.30-4.70 thick (middles), 15.38 high to the shoulder; leads in line at 2.54 mm (2.34-2.74), 0.70-0.90 x 0.45-0.60 mm',
    note='Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is the drain.')
SSOT6_ON = dict(name='TSOT-23-6 (SuperSOT-6, onsemi CASE 419BL)',body_mm=[2.95,1.5,1.],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D'},
    lands_mm=[[i+1,round(-.95+.95*i,3),1.3,.7,1.] for i in range(3)]+[[4+i,round(.95-.95*i,3),-1.3,.7,1.] for i in range(3)],
    loc='case outline 419BL "Land pattern recommendation": pads at least 0.70 x 1.00 mm, pitch 0.95, rows 2.60 apart. Body D x E1 x A nominal. '
        'Origin at the pattern centre, y down, pins 1-3 along the bottom from the left')
MICRO3 = dict(name='Micro3 (SOT-23, TO-236AB)',body_mm=[2.92,1.3,1.005],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.95,.885,.802,.972],[2,.95,.885,.802,.972],[3,0,-.885,.802,.972]],
    loc='Micro3 package outline, "Recommended footprint": pads 0.802 x 0.972 mm, pitch 0.95, 2.742 over the pad rows. Body D x E1 x A middles. '
        'Origin at the pattern centre, y down, drain pad at -y as in the top view')
SOT23_VISHAY = dict(name='SOT-23 (TO-236, Vishay)',body_mm=[2.92,1.3,1.005],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.95,.984,.559,.724],[2,.95,.984,.559,.724],[3,0,-.984,.559,.724]],
    loc='"Recommended minimum pads for SOT-23" (application note 826): pads 0.559 x 0.724 mm, 2.459 over the columns, 2.692 over the rows. '
        'Origin at the pattern centre, y down, drain pad at -y as in the top view')
SOT323_INF = dict(name='PG-SOT323 (Infineon)',body_mm=[2.,1.25,.9],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.65,.8,.6,.8],[2,.65,.8,.6,.8],[3,0,-.8,.6,.8]],
    loc='"Footprint", reflow soldering: pads 0.6 x 0.8 mm, leads 0.65 either side of the middle, 1.6 between the rows. Read from the drawing: its numbers are not in the text layer. '
        'Origin at the pattern centre, y down, drain pad at -y as in the top view')
SC70_VISHAY = dict(name='SOT-323 (SC-70-3, Vishay)',body_mm=[2.,1.25,1.],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.622,.895,.559,.648],[2,.622,.895,.559,.648],[3,0,-.895,.559,.648]],
    loc='"Recommended minimum pads for SC-70: 3-Lead" (application note 826): pads 0.559 x 0.648 mm, 1.803 over the columns, 2.438 over the rows. '
        'Origin at the pattern centre, y down, drain pad at -y as in the top view')
PINS_BY_PLACE = 'the sheet marks the leads G, S and D by place only, the numbers 1, 2, 3 are those the other SOT-23 records print for the same places. '
SOT23_DIODES = dict(name='SOT23 (Diodes Incorporated)',body_mm=[2.9,1.3,1.025],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.95,1.,.8,.9],[2,.95,1.,.8,.9],[3,0,-1.,.8,.9]],
    loc='"Suggested Pad Layout": X 0.8, Y 0.9, C 2.0 between the rows, X1 1.35 from the centre line to the outer pad edge. Body D x E1 x A typical; '+PINS_BY_PLACE+
        'Origin at the pattern centre, y down, drain pad at -y as in the top view')
SOT523_DIODES = dict(name='SOT523 (Diodes Incorporated)',body_mm=[1.6,.8,.8],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.5,.645,.4,.51],[2,.5,.645,.4,.51],[3,0,-.645,.4,.51]],
    loc='"Suggested Pad Layout": X 0.40, Y 0.51, C 1.29 between the rows, X1 0.70 from the centre line to the outer pad edge. Body D x E1 typical, height A1 + A2 typical; '+PINS_BY_PLACE+
        'Origin at the pattern centre, y down, drain pad at -y as in the top view')
SOT883B = dict(name='DFN1006B-3 (SOT883B)',body_mm=[1.,.6,.37],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.35,-.225,.4,.25],[2,-.35,.225,.4,.25],[3,.35,0,.4,.7]],
    loc='"Reflow soldering footprint": solder lands 0.4 x 0.25 mm (gate, source) and 0.4 x 0.7 mm (drain), 0.7 between the columns, 0.7 over the rows. '
        'Origin at the pattern centre, y down, pin 1 top left as in the transparent top view of table 2')
SOT23_NXP = dict(name='SOT23 (TO-236AB, Nexperia)',body_mm=[2.9,1.3,1.],pins={'1':'G','2':'S','3':'D'},
    lands_mm=[[1,-.95,1.,.6,.7],[2,.95,1.,.6,.7],[3,0,-1.,.6,.7]],
    loc='"Reflow soldering footprint": solder lands 0.6 x 0.7 mm, columns 1.9 apart, rows 2.0 apart. Body D x E x A middles. '
        'Origin at the pattern centre, y down, drain pad at -y')
SOT23_OLD = dict(name='SOT23 (TO-236AB, Philips/Nexperia)',body_mm=[2.9,1.3,1.],pins={'1':'G','2':'S','3':'D'},
    loc='package outline SOT23: D 2.8-3.0, E 1.2-1.4, A 0.9-1.1 (middles). The sheet has no land pattern')
SO8_IR = dict(name='SO-8 (MS-012AA, International Rectifier)',body_mm=[4.9,3.9,1.55],pins={'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D'},
    lands_mm=[[i+1,round(-1.905+1.27*i,3),2.34,.72,1.78] for i in range(4)]+[[5+i,round(1.905-1.27*i,3),-2.34,.72,1.78] for i in range(4)],
    loc='"Footprint": pads 0.72 x 1.78 mm, pitch 1.27, 6.46 over the rows. Body D x E x A middles. '
        'Drawn as in the top view: pins 1-4 along the bottom from the left, y down')
SO8_VISHAY = dict(name='SO-8 (MS-012, Vishay)',body_mm=[4.9,3.9,1.55],pins={'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D'},
    lands_mm=[[i+1,round(-1.905+1.27*i,3),2.527,.559,1.194] for i in range(4)]+[[5+i,round(1.905-1.27*i,3),-2.527,.559,1.194] for i in range(4)],
    loc='"Recommended Minimum Pads": 0.559 x 1.194 mm, pitch 1.27, 6.248 over the rows. Body D x E x A middles (drawing 5498). '
        'Drawn as in the top view: pins 1-4 along the bottom from the left, y down')
PPAK1212 = dict(name='PowerPAK 1212-8 (Vishay, single)',body_mm=[3.3,3.3,1.04],pins={'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D','9':'D (pad)'},
    lands_mm=[[i+1,-1.435,round(-.9925+.6617*i,3),.99,.405] for i in range(4)]+[[5+i,1.55,round(.9925-.6617*i,3),.76,.405] for i in range(4)]+[[9,.557,0,1.725,2.235]],
    loc='"Recommended Minimum Pads": leads 0.99 x 0.405 mm, drain pad 1.725 x 2.235 mm, drain leads 0.76 long and overlapping the pad, 3.86 over all, 2.39 over the four leads. '
        'Body nominal. Pin 1 is taken at the top left; origin at the pattern centre, y down')
SOT23F = dict(name='SOT-23F (Toshiba 2-3Z1S)',body_mm=[2.9,1.8,.8],pins={'1':'G','2':'S','3':'D'},
    loc='Outline drawing: flat leads, 2.4 mm over the leads, pin pitch 0.95; body nominal. The sheet has no land pattern')
MAKERS = {**{k:dict(folder='lcsc',url=None,why='The sheet names no SPICE model and none was fetched.') for k in ('Diodes Incorporated','Nexperia','Toshiba','Fuxin Semiconductor','Fortune Semiconductor')},**dict(
    onsemi=dict(folder='onsemi',url='https://www.onsemi.com/pdf/datasheet/{}-d.pdf',
        why='onsemi serves no SPICE library under this part name (its /download/models/lib/ address returns the documentation page).'),
    Vishay=dict(folder='vishay/fet',url='https://www.vishay.com/docs/{}',why='No SPICE model was fetched: the sheet names none, and the product page was not read.'),
    Infineon=dict(folder='infineon',url='https://www.infineon.com/assets/row/public/documents/24/49/infineon-{}-datasheet-en.pdf',
        why='The sheet names no SPICE model and none was fetched (robots.txt closes *.spi and *.zip).'))}

# part: file, polarity, package and its page, figure numbers' caption order is found by itself.
# rows: key | page | min/typ/max as printed | factor to the key's unit | condition
SHEETS = {
'DMG2301L-7':dict(maker='Diodes Incorporated',file='C102619',polarity='P',package=SOT23_DIODES,pkg_page=6,revision='DS37540 Rev. 4 - 2, June 2021',
 rds_v_top='ID 2.8 A',diode_t=(150,125,85,25,-55),
 figures=dict(rds_t=(3,5,'Figure 6 On-Resistance Variation with Temperature'),rds_v=(3,3,'Figure 4 Typical Transfer Characteristic (RDS(ON) against VGS)'),
  diode=(4,2,'Figure 9 Diode Forward Voltage vs. Current'),cap=(4,3,'Figure 10 Typical Junction Capacitance'),gate=(4,4,'Figure 11 Gate Charge')), temp='2.5/2 4.5/3',
 rows='''vds_max_V|2|//20|1|TA 25 C
vgs_max_V|2|//±8|1|TA 25 C
id_A|2|//3|1|continuous, TA 25 C, VGS 4.5 V, 1 in2 of 2 oz Cu (note 5)
id_70C_A|2|//1|1|continuous, TA 70 C, VGS 4.5 V, as printed
idm_A|2|//10|1|pulsed
is_A|2|//0.75|1|body diode current, t below 5 s
pd_W|2|//1.5|1|TA 25 C, 1 in2 of 2 oz Cu
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//83|1|TA 25 C, 1 in2 of 2 oz Cu, FR-4
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 16 V, VGS 0 V, TJ 25 C
igss_nA|2|//100|1|VGS 6 V, VDS 0 V
vgs_th_V|2|0.4//1.2|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|//120|1|VGS 4.5 V, ID 2.8 A, TA 25 C
rds_on_2V5_mohm|2|//150|1|VGS 2.5 V, ID 2.0 A, TA 25 C
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 0.75 A
ciss_pF|2|/476/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/53/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/45/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|2|/5.5/|1|VDS 6 V, ID 2.8 A, VGS 4.5 V
qgs_nC|2|/0.9/|1|VDS 6 V, ID 2.8 A, VGS 4.5 V
qgd_nC|2|/1.8/|1|VDS 6 V, ID 2.8 A, VGS 4.5 V
td_on_ns|2|/5/|1|VDS 6 V, VGS 4.5 V, RGEN 6 ohm, ID 1 A
tr_ns|2|/10/|1|as td_on_ns
td_off_ns|2|/30/|1|as td_on_ns
tf_ns|2|/20/|1|as td_on_ns'''),
'DMG3402L-7':dict(maker='Diodes Incorporated',file='C96614',polarity='N',ribbons=True,package=SOT23_DIODES,pkg_page=6,revision='DS36077 Rev. 5 - 2, October 2023',
 ends={(4,200,400):(('linear',0,30),('log!',10,1000)),(3,450,600):(('linear!',-50,150),('linear!',0,.1))},
 diode_t=(25,),rds_t_mohm=True,skip=dict(rds_v='The sheet has no RDS(on) against VGS figure.'),
 figures=dict(rds_t=(3,5,'Figure 6 On-Resistance Variation with Temperature'),diode=(4,1,'Figure 8 Diode Forward Voltage vs. Current'),cap=(4,2,'Figure 9 Typical Junction Capacitance'),gate=(4,3,'Figure 10 Gate Charge')), temp='2.5/2 4.5/3 10/6',
 rows='''vds_max_V|2|//30|1|TA 25 C
vgs_max_V|2|//±12|1|TA 25 C
id_A|2|//4.0|1|continuous, TA 25 C (note 5)
is_A|2|//1.5|1|body diode continuous current (note 5)
pd_W|2|//1.4|1|TA 25 C (note 5)
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//90|1|TA 25 C (note 5)
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 30 V, VGS 0 V
igss_nA|2|//100|1|VGS ±12 V, VDS 0 V
vgs_th_V|2|0.6//1.4|1|VDS = VGS, ID 250 uA
rds_on_10V_mohm|2|//52|1|VGS 10 V, ID 4 A, TA 25 C
rds_on_mohm|2|//65|1|VGS 4.5 V, ID 3 A, TA 25 C
rds_on_2V5_mohm|2|//85|1|VGS 2.5 V, ID 2 A, TA 25 C
body_diode_vf_V|2|//1.16|1|VGS 0 V, IS 2.0 A
rg_ohm|2|/2.2/|1|VDS 0 V, VGS 0 V, f 1 MHz
ciss_pF|2|/464/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/49.5/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/43.8/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_10V_nC|2|/11.7/|1|VDS 15 V, ID 4 A, VGS 10 V
qg_nC|2|/5.5/|1|VDS 15 V, ID 4 A, VGS 4.5 V
qgs_nC|2|/1.1/|1|VDS 15 V, ID 4 A, VGS 10 V
qgd_nC|2|/1.8/|1|VDS 15 V, ID 4 A, VGS 10 V
td_on_ns|2|/1.9/|1|VDD 15 V, VGEN 10 V, RGEN 3 ohm, RL 3.75 ohm
tr_ns|2|/1.6/|1|as td_on_ns
td_off_ns|2|/10.3/|1|as td_on_ns
tf_ns|2|/2.0/|1|as td_on_ns'''),
'DMG3418L-7':dict(maker='Diodes Incorporated',file='C151026',polarity='N',ribbons=True,package=SOT23_DIODES,pkg_page=5,revision='DS36366 Rev. 4 - 2, July 2021',
 ends={(4,200,400):(('linear',0,30),('log!',10,1000)),(3,450,600):(('linear!',-50,150),('linear!',0,.1))},
 diode_t=(25,),rds_t_mohm=True,skip=dict(rds_v='The sheet has no RDS(on) against VGS figure.'),
 figures=dict(rds_t=(3,5,'Figure 6 On-Resistance Variation with Temperature'),diode=(4,1,'Figure 8 Diode Forward Voltage vs. Current'),cap=(4,2,'Figure 9 Typical Junction Capacitance'),gate=(4,3,'Figure 10 Gate Charge')), temp='2.5/2 4.5/3 10/6',
 rows='''vds_max_V|2|//30|1|TA 25 C
vgs_max_V|2|//±12|1|TA 25 C
id_A|2|//4.0|1|continuous, TA 25 C (note 5)
id_70C_A|2|//3.1|1|continuous, TA 70 C
idm_A|2|//15|1|pulsed
pd_W|2|//1.4|1|TA 25 C (note 5)
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//90|1|TA 25 C (note 5)
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 30 V, VGS 0 V
igss_nA|2|//100|1|VGS ±12 V, VDS 0 V
vgs_th_V|2|0.5//1.5|1|VDS = VGS, ID 250 uA
rds_on_10V_mohm|2|/25/60|1|VGS 10 V, ID 4 A, TA 25 C
rds_on_mohm|2|/30/70|1|VGS 4.5 V, ID 3 A, TA 25 C
rds_on_2V5_mohm|2|/50/150|1|VGS 2.5 V, ID 2 A, TA 25 C
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS as in the table
ciss_pF|2|/464.3/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/49.5/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/43.8/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|2|/5.5/|1|VDS 15 V, ID 4 A, VGS 4.5 V
qgs_nC|2|/1.1/|1|VDS 15 V, ID 4 A, VGS 4.5 V
qgd_nC|2|/1.8/|1|VDS 15 V, ID 4 A, VGS 4.5 V
td_on_ns|2|/1.9/|1|VDD 15 V, VGEN 10 V, RGEN 3 ohm, RL 3.75 ohm
tr_ns|2|/1.6/|1|as td_on_ns
td_off_ns|2|/10.3/|1|as td_on_ns
tf_ns|2|/2.0/|1|as td_on_ns'''),
'SSM3J334R,LF':dict(maker='Toshiba',file='C396017',polarity='P',package=SOT23F,pkg_page=1,revision='2018-10-04',
 ends={(4,150,400):(('log!',.1,100),('log!',1,1000))},
 vgs_scale=1,rds_t_mohm=True,skip=dict(diode='The reverse drain current figure is drawn on log axes that could not be read.'),
 figures=dict(rds_v=(3,3,'RDS(ON) - VGS, ID 2.0 A'),rds_t=(3,5,'RDS(ON) - Ta'),cap=(4,2,'C - VDS'),gate=(4,3,'Dynamic Input Characteristic')), temp='4/1 4.5/2 10/3', gate_at='VDS 24 V, ID 4 A', vgs_t=(-25, 25, 100), vgs_current='ID 2.0 A',
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//±20|1|TA 25 C
id_A|1|//4|1|continuous, TA 25 C
idm_A|1|//16|1|pulse up to 1 ms, duty up to 1 %
pd_W|1|//1|1|FR-4 board 25.4 x 25.4 x 1.6 mm, 645 mm2 Cu
pd_10s_W|1|//2|1|the same board, t below 10 s
tj_max_C|1|//150|1|channel temperature
bvdss_V|2|30//|1|VGS 0 V, ID 10 mA
idss_uA|2|//1|1|VDS 30 V, VGS 0 V
igss_nA|2|//10|1000|VGS ±16 V, VDS 0 V
vgs_th_V|2|0.8//2.0|1|VDS 10 V, ID 100 uA
gfs_S|2|2.3/4.6/|1|VDS 10 V, ID 1 A
rds_on_10V_mohm|2|/54/71|1|VGS 10 V, ID 3.0 A, TA 25 C
rds_on_mohm|2|/80/105|1|VGS 4.5 V, ID 2.0 A, TA 25 C
rds_on_4V_mohm|2|/89/136|1|VGS 4.0 V, ID 1.0 A, TA 25 C
body_diode_vf_V|2|/0.9/1.2|1|VGS 0 V, IS 4.0 A
ciss_pF|2|/280/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/55/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/40/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|2|/5.9/|1|VDS 15 V, ID 4 A, VGS 10 V
qgs_nC|2|/0.8/|1|VDS 15 V, ID 4 A, VGS 10 V
qgd_nC|2|/1.2/|1|VDS 15 V, ID 4 A, VGS 10 V
t_on_ns|2|/13/|1|VDD 15 V, ID 1 A, VGS 0 to 4.5 V, RG 10 ohm
t_off_ns|2|/22/|1|as t_on_ns'''),
'PMZB200UNEYL':dict(maker='Nexperia',file='C547292',polarity='N',package=SOT883B,pkg_page=10,revision='12 March 2015, Product data sheet',
 vgs_current='ID 1.5 A',vgs_scale=1000,vgs_t=(25,150),diode_t=(150,25),ends={r'C iss':(('log!',.1,100),('log!',1,1000))},
 figures=dict(rds_v=(7,4,'Fig. 10. Drain-source on-state resistance as a function of gate-source voltage'),rds_t=(8,1,'Fig. 12. Normalized drain-source on-state resistance as a function of junction temperature'),
  cap=(8,4,'Fig. 14. Input, output and reverse transfer capacitances as a function of drain-source voltage'),gate=(9,1,'Fig. 15. Gate-source voltage as a function of gate charge'),
  diode=(9,2,'Fig. 17. Source current as a function of source-drain voltage')), temp_drive='the figure states no VGS or ID',
 rows='''vds_max_V|3|//30|1|TJ 25 C
vgs_max_V|3|-8//8|1|gate-source voltage
id_A|3|//1.4|1|continuous, TA 25 C, VGS 4.5 V, 1 cm2 drain pad (note 1)
id_100C_A|3|//0.9|1|continuous, TA 100 C, VGS 4.5 V, 1 cm2 drain pad
idm_A|3|//5|1|TA 25 C, single pulse, 10 us
pd_W|3|//760|0.001|TA 25 C, 1 cm2 drain pad; 350 mW on the standard footprint
tj_max_C|3|-55//150|1|junction temperature
is_A|3|//0.7|1|source current, TA 25 C, 1 cm2 drain pad
theta_ja_K_W|4|/145/165|1|FR-4, single-sided Cu, 1 cm2 drain pad (note 2)
theta_ja_min_pad_K_W|4|/315/360|1|FR-4, single-sided Cu, standard footprint (note 1)
theta_jl_K_W|4|/17/20|1|junction to solder point
bvdss_V|6|30//|1|VGS 0 V, ID 250 uA, TJ 25 C
idss_uA|6|//1|1|VDS 30 V, VGS 0 V, TJ 25 C
igss_nA|6|//5|1000|VGS 8 V, VDS 0 V, TJ 25 C
vgs_th_V|6|0.45/0.7/0.95|1|VDS = VGS, ID 250 uA, TJ 25 C
rds_on_mohm|6|/210/250|1|VGS 4.5 V, ID 1.4 A, TJ 25 C
rds_on_150C_mohm|6|/347/410|1|VGS 4.5 V, ID 1.4 A, TJ 150 C
rds_on_2V5_mohm|6|/240/310|1|VGS 2.5 V, ID 1.2 A, TJ 25 C
rds_on_1V8_mohm|6|/270/380|1|VGS 1.8 V, ID 1 A, TJ 25 C
gfs_S|6|/4.1/|1|VDS 10 V, ID 1 A
ciss_pF|6|/89/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|6|/11/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|6|/9/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|6|/1.6/2.7|1|VDS 15 V, ID 1.5 A, VGS 4.5 V
qgs_nC|6|/0.1/|1|VDS 15 V, ID 1.5 A, VGS 4.5 V
qgd_nC|6|/0.4/|1|VDS 15 V, ID 1.5 A, VGS 4.5 V
td_on_ns|6|/5/|1|VDS 15 V, ID 0.8 A, VGS 4.5 V, RG 6 ohm
tr_ns|6|/10/|1|as td_on_ns
td_off_ns|6|/17/|1|as td_on_ns
tf_ns|6|/3/|1|as td_on_ns
body_diode_vf_V|6|/0.86/1.2|1|VGS 0 V, IS 0.7 A, TJ 25 C'''),
'FS8205':dict(maker='Fortune Semiconductor',file='C32254',polarity='N',revision='FS8205-DS-17_EN, Rev. 1.7, Nov 2011',pkg_page=6,figures={},
 package=dict(name='SOT-23-6 (Fortune), dual with common drain',body_mm=[2.9,1.6,1.45],pins={'1':'S1','2':'D1/D2','3':'S2','4':'G2','5':'D1/D2','6':'G1'},
  loc='package drawing: D and E typical, height A maximum. Pin functions from the pin assignment on p. 3',note='The sheet gives no land pattern. The two drains are joined inside.'),
 skip={k:'Drawn on p. 5 as a small picture (not vector lines); not read.' for k in ('rds_t','diode')}|dict(gate='The sheet has no gate-charge figure.',cap='The sheet has no capacitance figure.',rds_v='The sheet has no RDS(on) against VGS figure.'),
 gap_why={'package.lands_mm':'The sheet gives no land pattern.','body_diode_25C':'Drawn on p. 5 as a small picture (not vector lines); not read.','theta_jc_K_W':'The sheet gives only the value to ambient.',**{k:'The sheet gives no dynamic characteristics.' for k in ('qg_nC','qgs_nC','qgd_nC','ciss_pF','coss_pF','crss_pF','qoss_nC','qrr_nC','rg_ohm')}},
 notes=['Two transistors with a common drain in one package, made for the protection switch of a lithium cell: every value is taken as that of one of them; the sheet does not say so for current and power. In the current path of a pack the two lie in series, so their resistances add.','Every page of the sheet carries the watermark "For Reference Only".'],
 rows='''vds_max_V|3|//20|1|the sheet names no temperature
vgs_max_V|3|//±12|1|gate-source voltage
id_A|3|//6|1|continuous, TA 25 C, 1 in2 copper pad on FR-4
id_70C_A|3|//5|1|continuous, TA 70 C, 1 in2 copper pad on FR-4
idm_A|3|//25|1|pulse width limited by the junction temperature
pd_W|3|//1|1|TA 25 C; derate 0.008 W/C
tj_max_C|3|-55//150|1|operating junction
theta_ja_K_W|3|//125|1|1 in2 copper pad on FR-4
theta_ja_min_pad_K_W|4|//208|1|minimum copper pad; note 3, which does not say whether typical or maximum
bvdss_V|4|20//|1|VGS 0 V, ID 250 uA, TJ 25 C
rds_on_mohm|4|/23/28|1|VGS 4.5 V, ID 4 A, TJ 25 C
rds_on_2V5_mohm|4|/30/37|1|VGS 2.5 V, ID 3 A, TJ 25 C
vgs_th_V|4|0.45//1.2|1|VDS = VGS, ID 250 uA
idss_uA|4|//1|1|VDS 16 V, VGS 0 V, TJ 25 C
idss_70C_uA|4|//25|1|VDS 16 V, VGS 0 V, TJ 70 C
igss_nA|4|//0.1|1000|VGS 10 V, either sign
is_A|4|//0.83|1|continuous body diode current, VS 1.2 V
body_diode_vf_V|4|//1.2|1|VGS 0 V, IS 1.25 A, TJ 25 C'''),
'FS8205A':dict(maker='Fuxin Semiconductor',file='C908265',polarity='N',revision='Ver2.1',pkg_page=4,figures={},
 package=dict(name='SOT-23-6L (Fuxin), dual with common drain',body_mm=[2.92,1.6,1.25],pins={'1':'S1','2':'D1/D2','3':'S2','4':'G2','5':'D1/D2','6':'G1'},
  loc='SOT-23-6L Package Information: D and E1 middles, height A maximum. Pin functions from the marking drawing on p. 1 (dot at S1)',note='The sheet gives no land pattern. The two drains are joined inside.'),
 skip={k:'Drawn on p. 3 as a small picture (not vector lines); not read.' for k in ('gate','rds_t','cap')}|dict(rds_v='The sheet has no RDS(on) against VGS figure.',diode='The sheet has no body-diode figure.'),
 gap_why={'package.lands_mm':'The sheet gives no land pattern.','body_diode_25C':'The sheet has no body-diode figure.','qoss_nC':'Not in the table; the capacitance figure is a small picture and was not read.','theta_ja_K_W':'The sheet gives no thermal resistance, only the power pd_W.','theta_jc_K_W':'The sheet gives no thermal resistance, only the power pd_W.'},
 notes=['Two transistors with a common drain in one package, made for the protection switch of a lithium cell: every value is taken as that of one of them; the sheet does not say so for current and power. Several makers sell an FS8205A or 8205A with other values.'],
 rows='''vds_max_V|2|//20|1|TA 25 C
vgs_max_V|2|//±12|1|TA 25 C
id_A|2|//6|1|continuous, TA 25 C; the sheet names no board
idm_A|2|//25|1|pulsed
pd_W|2|//1.5|1|TA 25 C; the sheet names no board
tj_max_C|2|-55//150|1|junction and storage temperature
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 20 V, VGS 0 V
igss_nA|2|//100|1|VGS 12 V, VDS 0 V
vgs_th_V|2|0.5//1.2|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/18/25|1|VGS 4.5 V, ID 6 A
rds_on_2V5_mohm|2|/23/32|1|VGS 2.5 V, ID 5 A
gfs_S|2|9//|1|VDS 5 V, ID 7 A
ciss_pF|2|/800/|1|VDS 8 V, VGS 0 V, f 1 MHz
coss_pF|2|/155/|1|VDS 8 V, VGS 0 V, f 1 MHz
crss_pF|2|/125/|1|VDS 8 V, VGS 0 V, f 1 MHz
qg_nC|2|/11/|1|VDS 10 V, ID 4 A, VGS 4.5 V
qgs_nC|2|/2.3/|1|VDS 10 V, ID 4 A, VGS 4.5 V
qgd_nC|2|/2.5/|1|VDS 10 V, ID 4 A, VGS 4.5 V
td_on_ns|2|/13/|1|VDD 10 V, ID 1 A, VGS 4 V, RG 10 ohm
tr_ns|2|/54/|1|as td_on_ns
td_off_ns|2|/18/|1|as td_on_ns
tf_ns|2|/11/|1|as td_on_ns
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 4 A'''),
'IRLML2060TRPBF':dict(maker='Infineon',file='C67275',polarity='N',package=MICRO3,pkg_page=8,revision='PD - 97448A, 03/09/12',
 diode_t=(150,25),
 skip=dict(gate='The gate-charge curves are not stroked paths in this PDF; the table values hold.',rds_v='The RDS(on) against VGS figure (Fig 12) has no readable grid in this PDF.'),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance vs. Drain-to-Source Voltage'),diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage')), temp_drive='VGS 10 V, ID 1.2 A',
 rows='''vds_max_V|1|//60|1|TA 25 C
vgs_max_V|1|//±16|1|TA 25 C
id_A|1|//1.2|1|continuous, TA 25 C, VGS 10 V
id_70C_A|1|//0.93|1|continuous, TA 70 C, VGS 10 V
idm_A|1|//4.8|1|pulsed
pd_W|1|//1.25|1|TA 25 C; derate 0.01 W/C
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|//100|1|junction to ambient, steady state, board of note e
theta_ja_10s_K_W|1|//99|1|junction to ambient, t below 10 s, board of note f
bvdss_V|2|60//|1|VGS 0 V, ID 250 uA
idss_uA|2|//20|1|VDS 60 V, VGS 0 V
idss_125C_uA|2|//150|1|VDS 60 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 16 V
vgs_th_V|2|1.0//2.5|1|VDS = VGS, ID 25 uA
rds_on_mohm|2|/356/480|1|VGS 10 V, ID 1.2 A, TJ 25 C
rds_on_4V5_mohm|2|/475/640|1|VGS 4.5 V, ID 0.96 A, TJ 25 C
gfs_S|2|1.6//|1|VDS 25 V, ID 1.2 A
rg_ohm|2|/7.5/|1|internal gate resistance
qg_nC|2|/0.67/|1|VDS 30 V, ID 1.2 A, VGS 4.5 V
qgs_nC|2|/0.18/|1|VDS 30 V, ID 1.2 A, VGS 4.5 V
qgd_nC|2|/0.40/|1|VDS 30 V, ID 1.2 A, VGS 4.5 V
td_on_ns|2|/4.9/|1|VDD 30 V, ID 1.2 A, RG 6.8 ohm, VGS 4.5 V
tr_ns|2|/3.8/|1|as td_on_ns
td_off_ns|2|/3.7/|1|as td_on_ns
tf_ns|2|/2.8/|1|as td_on_ns
ciss_pF|2|/64/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/13/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/6.6/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//1.2|1|continuous body diode current
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 1.2 A, TJ 25 C
trr_ns|2|/14/21|1|VR 30 V, IF 1.3 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/8.3/12|1|VR 30 V, IF 1.3 A, di/dt 100 A/us, TJ 25 C'''),
'IRLML0100TRPBF':dict(maker='Infineon',file='C53658',polarity='N',package=MICRO3,pkg_page=8,revision='PD - 97157, 11/24/09',
 diode_t=(150,25),
 skip=dict(gate='The gate-charge curves are not stroked paths in this PDF; the table values hold.',rds_v='The RDS(on) against VGS figure (Fig 12) has no readable grid in this PDF.'),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage')), temp_drive='VGS 10 V, ID 1.6 A',
 rows='''vds_max_V|1|//100|1|TA 25 C
vgs_max_V|1|//±16|1|TA 25 C
id_A|1|//1.6|1|continuous, TA 25 C, VGS 10 V
id_70C_A|1|//1.3|1|continuous, TA 70 C, VGS 10 V
idm_A|1|//7.0|1|pulsed
pd_W|1|//1.3|1|TA 25 C; derate 0.01 W/C
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|//100|1|junction to ambient, steady state, board of note e
theta_ja_10s_K_W|1|//99|1|junction to ambient, t below 10 s, board of note f
bvdss_V|2|100//|1|VGS 0 V, ID 250 uA
idss_uA|2|//20|1|VDS 100 V, VGS 0 V
idss_125C_uA|2|//250|1|VDS 100 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 16 V
vgs_th_V|2|1.0//2.5|1|VDS = VGS, ID 25 uA
rds_on_mohm|2|/178/220|1|VGS 10 V, ID 1.6 A, TJ 25 C
rds_on_4V5_mohm|2|/190/235|1|VGS 4.5 V, ID 1.3 A, TJ 25 C
gfs_S|2|5.7//|1|VDS 50 V, ID 1.6 A
rg_ohm|2|/1.3/|1|internal gate resistance
qg_nC|2|/2.5/|1|VDS 50 V, ID 1.6 A, VGS 4.5 V
qgs_nC|2|/0.5/|1|VDS 50 V, ID 1.6 A, VGS 4.5 V
qgd_nC|2|/1.2/|1|VDS 50 V, ID 1.6 A, VGS 4.5 V
td_on_ns|2|/2.2/|1|VDD 50 V, ID 1.0 A, RG 6.8 ohm, VGS 4.5 V
tr_ns|2|/2.1/|1|as td_on_ns
td_off_ns|2|/9.0/|1|as td_on_ns
tf_ns|2|/3.6/|1|as td_on_ns
ciss_pF|2|/290/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/27/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/13/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//1.1|1|continuous body diode current
body_diode_vf_V|2|//1.3|1|VGS 0 V, IS 1.1 A, TJ 25 C
trr_ns|2|/20/30|1|VR 50 V, IF 1.1 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/13/20|1|VR 50 V, IF 1.1 A, di/dt 100 A/us, TJ 25 C'''),
'SSM3J358R,LF':dict(maker='Toshiba',file='C146322',polarity='P',package=SOT23F,pkg_page=1,revision='2017-01-24, Rev. 2.0',raster=True,
 rows='''vds_max_V|2|//20|1|TA 25 C
vgs_max_V|2|//±10|1|TA 25 C
id_A|2|//6|1|continuous, TA 25 C
idm_A|2|//20|1|pulse up to 10 ms, duty up to 1 %
pd_W|2|//1|1|FR-4 board 25.4 x 25.4 x 1.6 mm, 645 mm2 Cu
pd_10s_W|2|//2|1|the same board, t up to 10 s
tj_max_C|2|//150|1|channel temperature
bvdss_V|3|20//|1|VGS 0 V, ID 1 mA
idss_uA|3|//1|1|VDS 20 V, VGS 0 V
igss_nA|3|//1|1000|VGS ±8 V, VDS 0 V
vgs_th_V|3|0.3//1|1|VDS 3 V, ID 1 mA
gfs_S|3|12.3/24.6/|1|VDS 3 V, ID 2.0 A
rds_on_8V_mohm|3|/17.5/22.1|1|VGS 8 V, ID 6.0 A, TA 25 C
rds_on_mohm|3|/19.3/25.3|1|VGS 4.5 V, ID 4.0 A, TA 25 C
rds_on_3V6_mohm|3|/20.5/27.7|1|VGS 3.6 V, ID 4.0 A, TA 25 C
rds_on_2V5_mohm|3|/23.8/32.8|1|VGS 2.5 V, ID 4.0 A, TA 25 C
rds_on_1V8_mohm|3|/28.8/49.3|1|VGS 1.8 V, ID 4.0 A, TA 25 C
body_diode_vf_V|4|/0.8/1.1|1|VGS 0 V, IS 6.0 A
ciss_pF|3|/1331/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|3|/135/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|3|/118/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|3|/38.5/|1|VDS 10 V, ID 6.0 A, VGS 8.0 V
qgs_nC|3|/4.1/|1|VDS 10 V, ID 6.0 A, VGS 8.0 V
qgd_nC|3|/3.6/|1|VDS 10 V, ID 6.0 A, VGS 8.0 V
t_on_ns|3|/35/|1|VDD 10 V, ID 1.0 A, VGS 0 to 4.5 V, RG 50 ohm
t_off_ns|3|/393/|1|as t_on_ns'''),
'SSM3J332R,LF':dict(maker='Toshiba',file='C146367',polarity='P',package=SOT23F,pkg_page=1,revision='2014-12-19',
 ends={(4,200,400):(('log!',.1,100),('log!',10,10000)),(3,430,640):(('linear!',-50,150),('linear!',0,200)),(4,440,640):(('linear!',0,1.2),('log!',.001,100))},
 rds_t_mohm=True,vgs_scale=1,vgs_current='ID 2.5 A',vgs_t=(-25,25,100),diode_t=None,
 figures=dict(rds_v=(3,3,'RDS(ON) - VGS, ID 2.5 A'),rds_t=(3,5,'RDS(ON) - Ta'),cap=(4,2,'C - VDS'),gate=(4,3,'Dynamic Input Characteristic')), temp='1.8/0.5 2.5/2.5 4.5/4 10/5', gate_at='VDS 24 V, ID 6 A',
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//12|1|TA 25 C
id_A|1|//6.0|1|continuous, TA 25 C
idm_A|1|//24.0|1|pulse up to 1 ms, duty up to 1 %
pd_W|1|//1|1|FR-4 board 25.4 x 25.4 x 1.6 mm, 645 mm2 Cu
pd_10s_W|1|//2|1|the same board, t below 10 s
tj_max_C|1|//150|1|channel temperature
bvdss_V|2|30//|1|VGS 0 V, ID 10 mA
idss_uA|2|//1|1|VDS 30 V, VGS 0 V
igss_nA|2|//1|1000|VGS ±10 V, VDS 0 V
vgs_th_V|2|0.5//1.2|1|VDS 3 V, ID 1 mA
gfs_S|2|5.7/11.3/|1|VDS 3 V, ID 2.5 A
rds_on_10V_mohm|2|/36.0/42.0|1|VGS 10 V, ID 5.0 A, TA 25 C
rds_on_mohm|2|/42.5/50.0|1|VGS 4.5 V, ID 4.0 A, TA 25 C
rds_on_2V5_mohm|2|/57.5/72.0|1|VGS 2.5 V, ID 2.5 A, TA 25 C
rds_on_1V8_mohm|2|/76.5/144|1|VGS 1.8 V, ID 0.5 A, TA 25 C
body_diode_vf_V|2|/0.90/1.2|1|VGS 0 V, IS 6.0 A
ciss_pF|2|/560/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/80/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/65/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|2|/8.2/|1|VDS 15 V, ID 6.0 A, VGS 4.5 V
qgs_nC|2|/1.1/|1|VDS 15 V, ID 6.0 A, VGS 4.5 V
qgd_nC|2|/2.2/|1|VDS 15 V, ID 6.0 A, VGS 4.5 V
t_on_ns|2|/15/|1|VDD 15 V, ID 2.0 A, VGS 0 to 4.5 V, RG 10 ohm
t_off_ns|2|/75/|1|as t_on_ns'''),
'DMP3099L-7':dict(maker='Diodes Incorporated',file='C155244',polarity='P',ribbons=True,package=SOT23_DIODES,pkg_page=6,revision='DS36081 Rev. 4 - 2, July 2021',
 diode_t=(25,),skip=dict(rds_v='The sheet has no RDS(on) against VGS figure.'),
 figures=dict(rds_t=(4,4,'Figure 5 On-Resistance Variation with Temperature'),cap=(5,2,'Figure 9 Typical Junction Capacitance'),gate=(5,3,'Figure 10 Gate Charge'),diode=(5,1,'Figure 8 Diode Forward Voltage vs. Current')), temp='10/5.3 4.5/4.2',
 rows='''vds_max_V|2|//30|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//3.8|1|TA 25 C, VGS 10 V, 0.5 in2 of 2 oz Cu, t up to 5 s
id_70C_A|2|//2.9|1|TA 70 C, VGS 10 V, 0.5 in2 of 2 oz Cu, t up to 5 s
idm_A|2|//11|1|10 us pulse, duty up to 1 %
pd_W|2|//1.08|1|TA 25 C, 0.5 in2 of 2 oz Cu, t up to 5 s
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//115|1|TA 25 C, 0.5 in2 of 2 oz Cu, FR-4, t up to 5 s
bvdss_V|3|30//|1|VGS 0 V, ID 250 uA
idss_uA|3|//800|0.001|VDS 30 V, VGS 0 V, TJ 25 C
igss_nA|3|//100|1|VGS ±20 V, VDS 0 V
vgs_th_V|3|1.0//2.1|1|VDS = VGS, ID 250 uA
gfs_S|3|/3.6/|1|VDS 5 V, ID 2.7 A
rds_on_10V_mohm|3|//65|1|VGS 10 V, ID 3.8 A, TA 25 C
rds_on_mohm|3|//99|1|VGS 4.5 V, ID 3.0 A, TA 25 C
body_diode_vf_V|3|//1.26|1|VGS 0 V, IS 2.7 A
ciss_pF|3|/563/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|3|/48/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|3|/41/|1|VDS 25 V, VGS 0 V, f 1 MHz
rg_ohm|3|/10.3/|1|VGS 0 V, VDS 0 V, f 1 MHz
qg_nC|3|/11/|1|VDS 15 V, ID 3.8 A, VGS 10 V
qg_4V5_nC|3|/5.2/|1|VDS 15 V, ID 3.8 A, VGS 4.5 V
qgs_nC|3|/1.7/|1|VDS 15 V, ID 3.8 A, VGS 10 V
qgd_nC|3|/1.9/|1|VDS 15 V, ID 3.8 A, VGS 10 V
td_on_ns|3|/4.8/|1|VDS 15 V, VGS 10 V, RG 6.0 ohm, ID 1 A
tr_ns|3|/5.0/|1|as td_on_ns
td_off_ns|3|/31/|1|as td_on_ns
tf_ns|3|/15/|1|as td_on_ns'''),
'DMP3098L-7':dict(maker='Diodes Incorporated',file='C150492',polarity='P',ribbons=True,package=SOT23_DIODES,pkg_page=5,revision='DS31447 Rev. 8 - 2, October 2013',
 diode_t=(25,),ends={(3,450,600):(('linear!',0,30),('log!',10,1000))},
 skip=dict(gate='The sheet has no gate-charge figure.',rds_v='The sheet has no RDS(on) against VGS figure.'),
 figures=dict(rds_t=(3,4,'Fig. 5 On-Resistance Variation with Temperature'),cap=(3,5,'Fig. 6 Typical Capacitance'),diode=(4,1,'Fig. 8 Diode Forward Voltage vs. Current')), temp='4.5/4.2', 
 rows='''vds_max_V|2|//30|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//3.8|1|TA 25 C, VGS 10 V, 0.5 in2 of 2 oz Cu, t up to 5 s
id_70C_A|2|//2.9|1|TA 70 C, VGS 10 V, 0.5 in2 of 2 oz Cu, t up to 5 s
idm_A|2|//11|1|10 us pulse, duty up to 1 %
pd_W|2|//1.08|1|TA 25 C, 0.5 in2 of 2 oz Cu, t up to 5 s
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//115|1|TA 25 C, 0.5 in2 of 2 oz Cu, FR-4, t up to 5 s
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//800|0.001|VDS 30 V, VGS 0 V, TJ 25 C
igss_nA|2|//100|1|VGS ±20 V, VDS 0 V
vgs_th_V|2|1.0/1.8/2.1|1|VDS = VGS, ID 250 uA
gfs_S|2|/3.6/|1|VDS 5 V, ID 2.7 A
rds_on_10V_mohm|2|/56/70|1|VGS 10 V, ID 3.8 A, TA 25 C
rds_on_mohm|2|/98/120|1|VGS 4.5 V, ID 3.0 A, TA 25 C
body_diode_vf_V|2|//1.26|1|VGS 0 V, IS 2.7 A
ciss_pF|2|/336/1008|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/70/210|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/49/147|1|VDS 25 V, VGS 0 V, f 1 MHz
rg_ohm|2|/4.6/|1|VGS 0 V, VDS 0 V, f 1 MHz
qg_nC|2|/7.8/|1|VDS 15 V, ID 3.8 A, VGS 10 V
qg_4V5_nC|2|/4.0/8.0|1|VDS 15 V, ID 3.8 A, VGS 4.5 V
qgs_nC|2|/1.0/|1|VDS 15 V, ID 3.8 A, VGS 10 V
qgd_nC|2|/2.5/|1|VDS 15 V, ID 3.8 A, VGS 10 V
td_on_ns|2|/6.0/12.0|1|VDS 15 V, VGS 10 V, RG 6.0 ohm, ID 1 A
tr_ns|2|/5.0/10.0|1|as td_on_ns
td_off_ns|2|/17.6/35.2|1|as td_on_ns
tf_ns|2|/9.5/19.0|1|as td_on_ns'''),
'DMG2307L-7':dict(maker='Diodes Incorporated',file='C102620',polarity='P',ribbons=True,package=SOT23_DIODES,pkg_page=6,revision='DS35415 Rev. 6 - 3, January 2022',
 diode_t=(25,),notes=['The sheet is stamped "not recommended for new design, use DMP3165L".'],
 ends={(3,200,620):(('linear!',-50,150),('linear!',.6,1.6)),(4,200,620):(('linear!',0,10),('linear!',0,10))},
 skip=dict(rds_v='The sheet has no RDS(on) against VGS figure.'),
 figures=dict(rds_t=(3,4,'Fig. 5 On-Resistance Variation with Temperature'),diode=(4,1,'Fig. 8 Diode Forward Voltage vs. Current'),cap=(4,2,'Fig. 9 Typical Junction Capacitance'),gate=(4,4,'Fig. 11 Gate-Charge Characteristics')), temp='4.5/2 10/2.7',
 rows='''vds_max_V|2|//30|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//3.8|1|continuous, TA 25 C, VGS 10 V, 1 in2 of 2 oz Cu (note 6)
id_70C_A|2|//3.0|1|continuous, TA 70 C, VGS 10 V, 1 in2 of 2 oz Cu (note 6)
idm_A|2|//20|1|pulsed
pd_W|2|//1.36|1|TA 25 C, 1 in2 of 2 oz Cu; 0.76 W on the minimum pads
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//94|1|TA 25 C, 1 in2 of 2 oz Cu, FR-4; 159 on the minimum pads
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 30 V, VGS 0 V, TJ 25 C
igss_nA|2|//100|1|VGS ±20 V, VDS 0 V
vgs_th_V|2|1.0//3.0|1|VDS = VGS, ID 250 uA
gfs_S|2|/4.8/|1|VDS 10 V, ID 2.5 A
rds_on_10V_mohm|2|/70/90|1|VGS 10 V, ID 2.5 A, TA 25 C
rds_on_mohm|2|/105/134|1|VGS 4.5 V, ID 2.5 A, TA 25 C
body_diode_vf_V|2|/0.75/1.0|1|VGS 0 V, IS 1 A
ciss_pF|2|/371.3/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/51.3/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/45.9/|1|VDS 15 V, VGS 0 V, f 1 MHz
rg_ohm|2|/17/|1|VGS 0 V, VDS 0 V, f 1 MHz
qg_nC|2|/8.2/|1|VDS 15 V, ID 3 A, VGS 10 V
qg_4V5_nC|2|/4.0/|1|VDS 15 V, ID 3 A, VGS 4.5 V
qgs_nC|2|/0.9/|1|VDS 15 V, ID 3 A, VGS 10 V
qgd_nC|2|/1.2/|1|VDS 15 V, ID 3 A, VGS 10 V
td_on_ns|2|/4.8/|1|VDS 15 V, VGS 10 V, RL 15 ohm, RG 6 ohm, ID 1 A
tr_ns|2|/7.3/|1|as td_on_ns
td_off_ns|2|/22.4/|1|as td_on_ns
tf_ns|2|/13.4/|1|as td_on_ns'''),
'PMV48XP,215':dict(maker='Nexperia',file='C75560',polarity='P',package=SOT23_NXP,pkg_page=11,revision='21 December 2010, Rev. 1',
 vgs_current='ID 2.4 A',vgs_scale=1000,vgs_t=(25,125),diode_t=(150,25),ends={(8,420,480):(('log!',.1,100),('log!',10,10000))},
 figures=dict(rds_v=(7,3,'Fig 9. Drain-source on-state resistance as a function of gate-source voltage'),rds_t=(8,1,'Fig 11. Normalized drain-source on-state resistance as a function of junction temperature'),
  cap=(8,3,'Fig 13. Input, output and reverse transfer capacitances as a function of drain-source voltage'),gate=(9,0,'Fig 14. Gate-source voltage as a function of gate charge'),
  diode=(9,2,'Fig 16. Source current as a function of source-drain voltage')), temp_drive='the figure states no VGS or ID',
 rows='''vds_max_V|3|//20|1|TA 25 C
vgs_max_V|3|-12//12|1|gate-source voltage
id_A|3|//3.5|1|continuous, TA 25 C, VGS 4.5 V, 6 cm2 drain pad
id_100C_A|3|//2.2|1|continuous, TA 100 C, VGS 4.5 V, 6 cm2 drain pad
idm_A|3|//14|1|TA 25 C, single pulse, 10 us
pd_W|3|//930|0.001|TA 25 C, 6 cm2 drain pad; 510 mW on the standard footprint
is_A|3|//1|1|body diode current, TA 25 C
tj_max_C|3|//150|1|junction temperature
theta_ja_K_W|4|/117/135|1|FR-4, single-sided, 6 cm2 drain pad; 213 typ on the standard footprint
theta_jsp_K_W|4|/25/30|1|junction to solder point
bvdss_V|6|20//|1|VGS 0 V, ID 250 uA
idss_uA|6|//1|1|VDS 20 V, VGS 0 V
igss_nA|6|//100|1|VGS 12 V, VDS 0 V
vgs_th_V|6|0.75/1/1.25|1|VDS = VGS, ID 250 uA
gfs_S|6|/12/|1|VDS 12 V, ID 2 A
rds_on_mohm|6|/48/55|1|VGS 4.5 V, ID 2.4 A, TJ 25 C
rds_on_150C_mohm|6|/70/80|1|VGS 4.5 V, ID 2.4 A, TJ 150 C
rds_on_2V5_mohm|6|/71/81|1|VGS 2.5 V, ID 2 A, TJ 25 C
body_diode_vf_V|6|/0.82/1.2|1|VGS 0 V, IS 2.4 A
ciss_pF|6|/1000/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|6|/130/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|6|/90/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|6|/8.5/11|1|VDS 10 V, ID 1 A, VGS 4.5 V
qgs_nC|6|/1.8/|1|VDS 10 V, ID 1 A, VGS 4.5 V
qgd_nC|6|/1.8/|1|VDS 10 V, ID 1 A, VGS 4.5 V
td_on_ns|6|/11/|1|VDS 10 V, VGS 4.5 V, RG 6 ohm, ID 1 A
tr_ns|6|/13/|1|as td_on_ns
td_off_ns|6|/61/|1|as td_on_ns
tf_ns|6|/23/|1|as td_on_ns'''),
'BSH103,215':dict(maker='Nexperia',file='C329197',polarity='N',package=SOT23_OLD,pkg_page=10,revision='1998 Feb 11, Philips Semiconductors sheet reissued by Nexperia',raster='The axes of the figures in this 1998 sheet could not be read; not digitized.',
 rows='''vds_max_V|4|//30|1|DC
vgs_max_V|4|//±8|1|DC
id_A|4|//0.85|1|DC, solder point at 80 C
idm_A|4|//3.4|1|peak, limited by the junction temperature
pd_W|4|//0.5|1|solder point at 80 C; 0.54 W at TA 25 C on a board of 90 K/W
is_A|4|//0.5|1|body diode current, solder point at 80 C
tj_max_C|4|-55//150|1|junction temperature
theta_jsp_K_W|5|/140/|1|junction to solder point
bvdss_V|6|30//|1|VGS 0 V, ID 10 uA
idss_uA|6|//100|0.001|VDS 24 V, VGS 0 V
igss_nA|6|//100|1|VGS ±8 V, VDS 0 V
vgs_th_V|6|0.4//|1|VDS = VGS, ID 1 mA
rds_on_mohm|6|//0.4|1000|VGS 4.5 V, ID 0.5 A, TJ 25 C
rds_on_2V5_mohm|6|//0.5|1000|VGS 2.5 V, ID 0.5 A, TJ 25 C
body_diode_vf_V|6|//1|1|IS 0.5 A, gate at drain
trr_ns|6|/25/|1|IS 0.5 A, di/dt 100 A/us
ciss_pF|6|/83/|1|VDS 24 V, VGS 0 V, f 1 MHz
coss_pF|6|/27/|1|VDS 24 V, VGS 0 V, f 1 MHz
crss_pF|6|/14/|1|VDS 24 V, VGS 0 V, f 1 MHz
qg_nC|6|/2100/|0.001|VDS 15 V, ID 0.5 A, VGS 4.5 V
qgs_nC|6|/95/|0.001|VDS 15 V, ID 0.5 A, VGS 4.5 V
qgd_nC|6|/670/|0.001|VDS 15 V, ID 0.5 A, VGS 4.5 V
td_on_ns|6|/2.5/|1|VGS 0 to 8 V, VDD 15 V, ID 0.5 A, Rgen 6 ohm
tf_ns|6|/3.5/|1|drain falling at turn-on, as printed: VGS 0 to 8 V, VDD 15 V, ID 0.5 A, Rgen 6 ohm
td_off_ns|6|/20/|1|VGS 8 to 0 V, VDD 15 V, ID 0.5 A, Rgen 6 ohm
tr_ns|6|/7/|1|drain rising at turn-off, as printed: VGS 8 to 0 V, VDD 15 V, ID 0.5 A, Rgen 6 ohm'''),
'Si4425DDY-T1-GE3':dict(maker='Vishay',file='C553962',polarity='P',package=SO8_VISHAY,pkg_page=8,revision='S09-0314-Rev. A, 02-Mar-09, document 64732',
 vgs_current='ID 13 A',diode_t=(150,25), temp='10/13 4.5/13', gate_at='VDS 24 V, ID 13 A',
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//± 20|1|TA 25 C
id_A|1|//13|1|continuous, TA 25 C, 1 in2 FR-4, t = 10 s
id_70C_A|1|//10.4|1|continuous, TA 70 C, 1 in2 FR-4, t = 10 s
id_tc_A|1|//19.7|1|continuous, TC 25 C
idm_A|1|//50|1|pulsed
pd_W|1|//2.5|1|TA 25 C, 1 in2 FR-4, t = 10 s
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_10s_K_W|1|/35/50|1|1 in2 FR-4, 10 s
theta_ja_K_W|1|//85|1|1 in2 FR-4, steady state (note d)
theta_jf_K_W|1|/18/22|1|junction to foot (drain), steady state
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 30 V, VGS 0 V
idss_55C_uA|2|//5|1|VDS 30 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS ±20 V, VDS 0 V
vgs_th_V|2|1.2//2.5|1|VDS = VGS, ID 250 uA
rds_on_10V_mohm|2|/0.0081/0.0098|1000|VGS 10 V, ID 13 A, TJ 25 C
rds_on_mohm|2|/0.0137/0.0165|1000|VGS 4.5 V, ID 10 A, TJ 25 C
gfs_S|2|/40/|1|VDS 15 V, ID 13 A
ciss_pF|2|/2610/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/460/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/395/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|2|/53/80|1|VDS 15 V, ID 13 A, VGS 10 V
qgs_nC|2|/8/|1|VDS 15 V, ID 13 A, VGS 4.5 V
qgd_nC|2|/13/|1|VDS 15 V, ID 13 A, VGS 4.5 V
rg_ohm|2|0.4/2.1/4.2|1|f 1 MHz
td_on_ns|2|/12/20|1|VDD 15 V, RL 1.5 ohm, ID 10 A, VGEN 10 V, Rg 1 ohm
tr_ns|2|/9/15|1|as td_on_ns
td_off_ns|2|/42/63|1|as td_on_ns
tf_ns|2|/9/15|1|as td_on_ns
is_A|2|//4.7|1|continuous body diode current, TC 25 C
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 10 A
trr_ns|2|/20/30|1|IF 10 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/10/20|1|IF 10 A, di/dt 100 A/us, TJ 25 C'''),
'Si7613DN-T1-GE3':dict(maker='Vishay',file='C222429',polarity='P',package=PPAK1212,pkg_page=12,revision='S09-0662-Rev. A, 20-Apr-09, document 64809',
 vgs_current='drain current as stated in the figure',diode_t=(150,25), temp='10/17 4.5/13.6',
 gate_at='VDS 10 V, ID 17 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//± 16|1|TA 25 C
id_A|1|//17|1|continuous, TA 25 C, 1 in2 FR-4, t = 10 s
id_70C_A|1|//13.6|1|continuous, TA 70 C, 1 in2 FR-4, t = 10 s
id_tc_A|1|//35|1|continuous, TC 25 C, package limited
idm_A|1|//60|1|pulsed
pd_W|1|//3.8|1|TA 25 C, 1 in2 FR-4, t = 10 s
tj_max_C|1|-50//150|1|operating junction and storage temperature
theta_ja_10s_K_W|2|/26/33|1|1 in2 FR-4, 10 s
theta_ja_K_W|2|//81|1|1 in2 FR-4, steady state (note b)
theta_jc_K_W|2|/1.9/2.4|1|junction to case (drain), steady state
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 20 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 20 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS ±16 V, VDS 0 V
vgs_th_V|2|1.0//2.2|1|VDS = VGS, ID 250 uA
rds_on_10V_mohm|2|/0.0072/0.0087|1000|VGS 10 V, ID 17 A, TJ 25 C
rds_on_mohm|2|/0.011/0.014|1000|VGS 4.5 V, ID 13.6 A, TJ 25 C
gfs_S|2|/40/|1|VDS 10 V, ID 14.4 A
ciss_pF|2|/2620/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/535/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/455/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|2|/58/87|1|VDS 10 V, ID 17 A, VGS 10 V
qgs_nC|2|/8.8/|1|VDS 10 V, ID 17 A, VGS 4.5 V
qgd_nC|2|/7.6/|1|VDS 10 V, ID 17 A, VGS 4.5 V
rg_ohm|2|0.4/1.9/3.8|1|f 1 MHz
td_on_ns|2|/14/21|1|VDD 10 V, RL 1 ohm, ID 10 A, VGEN 10 V, Rg 1 ohm
tr_ns|2|/7/14|1|as td_on_ns
td_off_ns|2|/42/63|1|as td_on_ns
tf_ns|2|/9/18|1|as td_on_ns
is_A|1|//35|1|continuous body diode current, TC 25 C, package limited
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 10 A
trr_ns|2|/32/48|1|IF 10 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/20/30|1|IF 10 A, di/dt 100 A/us, TJ 25 C'''),
'DMG3415U-7':dict(maker='Diodes Incorporated',file='C96616',polarity='P',ribbons=True,package=SOT23_DIODES,pkg_page=6,revision='DS31735 Rev. 13 - 3, March 2018',
 diode_t=(25,),notes=['The sheet is stamped "not recommended for new design, use DMP2045U".','RG 250 ohm and turn-off of more than 1 us in all: a slow load-switch part with a gate protection diode.'],
 skip=dict(cap='The sheet has no capacitance figure; Coss is tabulated at VDS 10 V only.',rds_v='The sheet has no RDS(on) against VGS figure.'),
 figures=dict(rds_t=(3,4,'Fig. 5 On-Resistance Variation with Temperature'),diode=(4,1,'Fig. 8 Diode Forward Voltage vs. Current'),gate=(4,4,'Fig. 11 Gate Charge')), temp='2.5/5 4.5/10',
 rows='''vds_max_V|2|//20|1|TA 25 C
vgs_max_V|2|//±8|1|TA 25 C
id_A|2|//4.0|1|continuous, TA 25 C, VGS 4.5 V, minimum pads (note 6)
id_70C_A|2|//3.5|1|continuous, TA 70 C, VGS 4.5 V
idm_A|2|//30|1|10 us pulse, duty 1 %
pd_W|2|//0.9|1|TA 25 C, minimum pads
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//139|1|FR-4, minimum recommended pads (note 6)
theta_jc_K_W|2|//32|1|note 6
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 20 V, VGS 0 V
igss_nA|2|//10|1000|VGS 8.0 V, VDS 0 V
vgs_th_V|2|0.3/0.55/1.0|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/31/42.5|1|VGS 4.5 V, ID 4.0 A, TA 25 C
rds_on_2V5_mohm|2|/40/53|1|VGS 2.5 V, ID 3.5 A, TA 25 C
rds_on_1V8_mohm|2|/51/71|1|VGS 1.8 V, ID 2.0 A, TA 25 C
gfs_S|2|/3/|1|VDS 5 V, ID 4 A
ciss_pF|2|/294/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/104/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/25/|1|VDS 10 V, VGS 0 V, f 1 MHz
rg_ohm|2|/250/|1|VDS 0 V, VGS 0 V, f 1 MHz
qg_nC|2|/9.1/|1|VDS 10 V, ID 4 A, VGS 4.5 V
qgs_nC|2|/1.5/|1|VDS 10 V, ID 4 A, VGS 4.5 V
qgd_nC|2|/1.7/|1|VDS 10 V, ID 4 A, VGS 4.5 V
td_on_ns|2|/71/|1|VDS 10 V, VGS 4.5 V, RD 2.5 ohm, RG 3.0 ohm, ID 1 A
tr_ns|2|/117/|1|as td_on_ns
td_off_ns|2|/795/|1|as td_on_ns
tf_ns|2|/393/|1|as td_on_ns'''),
'BSS138-7-F':dict(maker='Diodes Incorporated',file='C40912',polarity='N',ribbons=True,package=SOT23_DIODES,pkg_page=5,revision='DS30144 Rev. 25 - 2, June 2024',
 ends={(3,200,400):(('linear!',-55,145),('linear!',.65,2.45)),(4,200,400):(('linear!',0,1.2),('log!',.001,1)),(4,450,400):(('linear!',0,30),('log!',1,100))},
 temp_drive='VGS 10 V, ID 0.5 A, the upper of the two printed curves',rds_t_at_25=1.045,diode_t=(150,25,-55),skip=dict(rds_v='The sheet has no RDS(on) against VGS figure.',gate='The sheet gives no gate charge, in the table or as a figure.'),
 figures=dict(rds_t=(3,2,'Fig. 3 Drain-Source On-Resistance vs. Junction Temperature'),diode=(4,2,'Fig. 9 Body Diode Current vs. Body Diode Voltage'),cap=(4,3,'Fig. 10 Capacitance vs. Drain-Source Voltage')),
 rows='''vds_max_V|2|//50|1|TA 25 C
vgs_max_V|2|//±20|1|continuous
id_A|2|//200|0.001|continuous, TA 25 C
idm_A|2|//1|1|10 us pulse, duty 1 %
pd_W|2|//300|0.001|TA 25 C, FR-4, suggested pads
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//417|1|FR-4, suggested pads
bvdss_V|2|50/75/|1|VGS 0 V, ID 250 uA
idss_uA|2|//0.5|1|VDS 50 V, VGS 0 V
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|0.5/1.2/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/1.4/3.5|1000|VGS 10 V, ID 0.22 A, TA 25 C
gfs_S|2|100//|0.001|VDS 25 V, ID 0.2 A, f 1 kHz
ciss_pF|2|//50|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|//25|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|//8.0|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|//20|1|VDD 30 V, ID 0.2 A, RGEN 50 ohm
td_off_ns|2|//20|1|as td_on_ns'''),
'BSS138W-7-F':dict(maker='Diodes Incorporated',file='C24553',polarity='N',ribbons=True,package=dict(name='SOT323 (Diodes Incorporated)',body_mm=[2.,1.25,.9],pins={'1':'G','2':'S','3':'D'},lands_mm=[[1,-.65,.95,.47,.6],[2,.65,.95,.47,.6],[3,0,-.95,.47,.6]],loc='"Suggested Pad Layout": X 0.470, Y 0.600, G 1.300 between the rows, Y1 2.500 over them, C 0.650 from the centre line. Body D x E1 x A2 typical; '+PINS_BY_PLACE+'Origin at the pattern centre, y down, drain pad at -y as in the top view'),pkg_page=5,revision='DS30206 Rev. 16 - 2, September 2021',
 ends={(3,200,400):(('linear!',-55,145),('linear!',.65,2.45)),(4,200,400):(('linear!',0,1.2),('log!',.001,1)),(4,450,400):(('linear!',0,30),('log!',1,100))},
 temp_drive='VGS 10 V, ID 0.5 A, the upper of the two printed curves',rds_t_at_25=1.045,diode_t=(150,25,-55),skip=dict(rds_v='The sheet has no RDS(on) against VGS figure.',gate='The sheet gives no gate charge, in the table or as a figure.'),
 figures=dict(rds_t=(3,2,'Fig. 3 Drain-Source On-Resistance vs. Junction Temperature'),diode=(4,2,'Fig. 9 Body Diode Current vs. Body Diode Voltage'),cap=(4,3,'Fig. 10 Capacitance vs. Drain-Source Voltage')),
 rows='''vds_max_V|2|//50|1|TA 25 C
vgs_max_V|2|//±20|1|continuous
id_A|2|//200|0.001|continuous, TA 25 C
pd_W|2|//200|0.001|TA 25 C, FR-4, suggested pads
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//625|1|FR-4, suggested pads
bvdss_V|2|50/75/|1|VGS 0 V, ID 250 uA
idss_uA|2|//0.5|1|VDS 50 V, VGS 0 V
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|0.5/1.2/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/1.4/3.5|1000|VGS 10 V, ID 0.22 A, TA 25 C
gfs_S|2|100//|0.001|VDS 25 V, ID 0.2 A, f 1 kHz
ciss_pF|2|//50|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|//25|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|//8.0|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|//20|1|VDD 30 V, ID 0.2 A, RGEN 50 ohm
td_off_ns|2|//20|1|as td_on_ns'''),
'DMG3414U-7':dict(maker='Diodes Incorporated',file='C260927',polarity='N',ribbons=True,package=SOT23_DIODES,pkg_page=5,revision='DS31739 Rev. 6 - 2, July 2021',
 ends={(4,450,200):(('linear!',.4,1),('log!',.01,10))},
 diode_t=(25,),skip=dict(cap='The output and reverse curves of Fig. 9 run into each other below 5 V and could not be told apart; the table gives all three at VDS 10 V.',rds_v='The sheet has no RDS(on) against VGS figure.',gate='The sheet has no gate-charge figure; the table values hold.'),
 figures=dict(rds_t=(3,4,'Fig. 5 On-Resistance Variation with Temperature'),diode=(4,1,'Fig. 8 Diode Forward Voltage vs. Current')), temp='2.5/5&4.5/6.5',
 rows='''vds_max_V|2|//20|1|TA 25 C
vgs_max_V|2|//±8|1|TA 25 C
id_A|2|//4.2|1|continuous, TA 25 C (note 5)
id_70C_A|2|//3.2|1|continuous, TA 70 C (note 5)
idm_A|2|//30|1|pulsed
pd_W|2|//0.78|1|TA 25 C (note 5)
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//162|1|TA 25 C (note 5)
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 20 V, VGS 0 V, TJ 25 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.5//0.9|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/19/25|1|VGS 4.5 V, ID 8.2 A, TA 25 C
rds_on_2V5_mohm|2|/22/29|1|VGS 2.5 V, ID 3.3 A, TA 25 C
rds_on_1V8_mohm|2|/28/37|1|VGS 1.8 V, ID 2.0 A, TA 25 C
gfs_S|2|/7/|1|VDS 10 V, ID 4 A
body_diode_vf_V|2|/0.6/1|1|VGS 0 V, IS 1 A
ciss_pF|2|/829.9/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/85.3/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/81.2/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|2|/9.6/|1|VDS 10 V, ID 8.2 A, VGS 4.5 V
qgs_nC|2|/1.5/|1|VDS 10 V, ID 8.2 A, VGS 4.5 V
qgd_nC|2|/3.5/|1|VDS 10 V, ID 8.2 A, VGS 4.5 V
td_on_ns|2|/8.1/|1|VDD 10 V, VGS 4.5 V, RL 10 ohm, RG 6 ohm, ID 1 A
tr_ns|2|/8.3/|1|as td_on_ns
td_off_ns|2|/40.1/|1|as td_on_ns
tf_ns|2|/9.6/|1|as td_on_ns'''),
'DMG2305UX-7':dict(maker='Diodes Incorporated',file='C150470',polarity='P',ribbons=True,package=SOT23_DIODES,pkg_page=5,revision='DS36196 Rev. 8 - 2, July 2021',
 diode_t=(25,),
 skip=dict(cap='The sheet has no capacitance figure; Coss is tabulated at VDS 15 V only.',rds_v='The sheet has no RDS(on) against VGS figure.',gate='The sheet has no gate-charge figure; the table values hold.'),
 figures=dict(rds_t=(3,4,'Figure 5 On-Resistance Variation with Temperature'),diode=(4,1,'Figure 8 Diode Forward Voltage vs. Current')), temp='2.5/5 4.5/10',
 rows='''vds_max_V|2|//20|1|TA 25 C
vgs_max_V|2|//±8|1|TA 25 C
id_A|2|//4.2|1|continuous, TA 25 C, VGS 4.5 V, 1 in2 of 2 oz Cu (note 5)
id_70C_A|2|//3.3|1|continuous, TA 70 C, VGS 4.5 V
idm_A|2|//15|1|10 us pulse, duty 1 %
pd_W|2|//1.4|1|TA 25 C, 1 in2 of 2 oz Cu
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//90|1|1 in2 of 2 oz Cu on FR-4, steady state
theta_ja_10s_K_W|2|//64|1|as theta_ja_K_W, t below 10 s
theta_jc_K_W|2|//33|1|junction to case
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 20 V, VGS 0 V, TJ 25 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.5//0.9|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/40/52|1|VGS 4.5 V, ID 4.2 A, TA 25 C
rds_on_2V5_mohm|2|/52/100|1|VGS 2.5 V, ID 3.4 A, TA 25 C
rds_on_1V8_mohm|2|/68/200|1|VGS 1.8 V, ID 2 A, TA 25 C
gfs_S|2|/9/|1|VDS 5 V, ID 4 A
ciss_pF|2|/808/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/85/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/77/|1|VDS 15 V, VGS 0 V, f 1 MHz
rg_ohm|2|/15.2/|1|VGS 0 V, VDS 0 V, f 1 MHz
qg_nC|2|/10.2/|1|VDS 4 V, ID 3.5 A, VGS 4.5 V
qgs_nC|2|/1.3/|1|VDS 4 V, ID 3.5 A, VGS 4.5 V
qgd_nC|2|/2.2/|1|VDS 4 V, ID 3.5 A, VGS 4.5 V
td_on_ns|2|/10.8/|1|VDS 4 V, VGS 4.5 V, RG 6 ohm, ID 1 A
tr_ns|2|/13.7/|1|as td_on_ns
td_off_ns|2|/79.3/|1|as td_on_ns
tf_ns|2|/34.7/|1|as td_on_ns'''),
'DMG1012T-7':dict(maker='Diodes Incorporated',file='C20512',polarity='N',ribbons=True,package=SOT523_DIODES,pkg_page=6,revision='DS31783 Rev. 8 - 2, February 2022',
 diode_t=(25,),
 skip=dict(rds_v='The sheet has no RDS(on) against VGS figure.',gate='The sheet has no gate-charge figure; the table values hold.'),
 figures=dict(rds_t=(3,4,'Fig. 5 On-Resistance Variation with Temperature'),diode=(4,1,'Fig. 8 Diode Forward Voltage vs. Current'),cap=(4,2,'Fig. 9 Typical Capacitance')), temp='2.5/0.5 4.5/1',
 rows='''vds_max_V|2|//20|1|TA 25 C
vgs_max_V|2|//±6|1|TA 25 C
id_A|2|//0.63|1|continuous, TA 25 C, minimum pads (note 6)
id_85C_A|2|//0.45|1|continuous, TA 85 C
idm_A|2|//3|1|pulsed
pd_W|2|//0.28|1|TA 25 C, minimum pads
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//452|1|FR-4, minimum recommended pads (note 6)
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//100|0.001|VDS 20 V, VGS 0 V, TJ 25 C
igss_nA|2|//1.0|1000|VGS 4.5 V, VDS 0 V
vgs_th_V|2|0.5//1.0|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.3/0.4|1000|VGS 4.5 V, ID 0.6 A, TA 25 C
rds_on_2V5_mohm|2|/0.4/0.5|1000|VGS 2.5 V, ID 0.5 A, TA 25 C
rds_on_1V8_mohm|2|/0.5/0.7|1000|VGS 1.8 V, ID 0.35 A, TA 25 C
gfs_S|2|/1.4/|1|VDS 10 V, ID 0.4 A
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 0.15 A
ciss_pF|2|/60.67/|1|VDS 16 V, VGS 0 V, f 1 MHz
coss_pF|2|/9.68/|1|VDS 16 V, VGS 0 V, f 1 MHz
crss_pF|2|/5.37/|1|VDS 16 V, VGS 0 V, f 1 MHz
qg_nC|2|/736.6/|0.001|VDS 10 V, ID 0.25 A, VGS 4.5 V
qgs_nC|2|/93.6/|0.001|VDS 10 V, ID 0.25 A, VGS 4.5 V
qgd_nC|2|/116.6/|0.001|VDS 10 V, ID 0.25 A, VGS 4.5 V
td_on_ns|2|/5.1/|1|VDD 10 V, VGS 4.5 V, RL 47 ohm, RG 10 ohm, ID 0.2 A
tr_ns|2|/7.4/|1|as td_on_ns
td_off_ns|2|/26.7/|1|as td_on_ns
tf_ns|2|/12.3/|1|as td_on_ns'''),
'BSS138':dict(file='bss138',polarity='N',package=SOT23_ON,pkg_page=6,revision='BSS138/D, April 2024, Rev. 7',subckt='BSS138',pins='DGST',
 temp_drive='VGS 10 V, ID 0.22 A',vgs_current='ID 0.22 A',diode_t=(125,25,-55), gate_at='VDS 30 V, ID 0.22 A',
 rows='''vds_max_V|2|//50|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//0.22|1|continuous, TA 25 C (note 1: 350 C/W minimum pad)
idm_A|2|//0.88|1|pulsed
pd_W|2|//0.36|1|TA 25 C, minimum pad; derate 2.8 mW/C
tj_max_C|2|-55//150|1|operating and storage junction temperature
theta_ja_K_W|2|/350/|1|minimum pad (note 1)
bvdss_V|2|50//|1|VGS 0 V, ID 250 uA
idss_uA|2|//0.5|1|VDS 50 V, VGS 0 V
idss_125C_uA|2|//5|1|VDS 50 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|0.8/1.3/1.5|1|VDS = VGS, ID 1000 uA, TA 25 C
rds_on_mohm|2|/0.7/3.5|1000|VGS 10 V, ID 0.22 A, TA 25 C
rds_on_4V5_mohm|2|/1.0/6.0|1000|VGS 4.5 V, ID 0.22 A, TA 25 C
rds_on_125C_mohm|2|/1.1/5.8|1000|VGS 10 V, ID 0.22 A, TJ 125 C
gfs_S|2|0.12/0.5/|1|VDS 10 V, ID 0.22 A
ciss_pF|2|/27/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/13/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/6/|1|VDS 25 V, VGS 0 V, f 1 MHz
rg_ohm|2|/9/|1|VGS 15 mV, f 1 MHz
td_on_ns|3|/2.5/5|1|VDD 30 V, ID 0.29 A, VGS 10 V, RGEN 6 ohm
tr_ns|3|/9/18|1|as td_on_ns
td_off_ns|3|/20/36|1|as td_on_ns
tf_ns|3|/7/14|1|as td_on_ns
qg_nC|3|/1.7/2.4|1|VDS 25 V, ID 0.22 A, VGS 10 V
qgs_nC|3|/0.1/|1|VDS 25 V, ID 0.22 A, VGS 10 V
qgd_nC|3|/0.4/|1|VDS 25 V, ID 0.22 A, VGS 10 V
is_A|3|//0.22|1|continuous body diode current
body_diode_vf_V|3|/0.8/1.4|1|VGS 0 V, IS 0.44 A'''),
'BSS84':dict(file='bss84',polarity='P',package=SOT23_ON,pkg_page=6,revision='BSS84/D, October 2021, Rev. 5',
 temp_drive='VGS 5 V, ID 0.1 A',vgs_current='ID 0.1 A',diode_t=(125,25,-55), gate_at='VDS 30 V, ID 0.1 A',
 rows='''vds_max_V|2|//50|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//0.13|1|continuous, TA 25 C (note 1: 350 C/W minimum pad)
idm_A|2|//0.52|1|pulsed
pd_W|2|//0.36|1|TA 25 C, minimum pad; derate 2.9 mW/C
tj_max_C|2|-55//150|1|operating and storage junction temperature
theta_ja_K_W|2|/350/|1|minimum pad (note 1)
bvdss_V|2|50//|1|VGS 0 V, ID 250 uA
idss_uA|2|//15|1|VDS 50 V, VGS 0 V
idss_125C_uA|2|//60|1|VDS 50 V, VGS 0 V, TJ 125 C
igss_nA|2|//10|1|VGS 20 V, VDS 0 V
vgs_th_V|2|0.8/1.7/2|1|VDS = VGS, ID 1000 uA, TA 25 C
rds_on_mohm|2|/1.2/10|1000|VGS 5 V, ID 0.1 A, TA 25 C
rds_on_125C_mohm|2|/1.9/17|1000|VGS 5 V, ID 0.1 A, TJ 125 C
gfs_S|2|0.05/0.6/|1|VDS 25 V, ID 0.1 A
ciss_pF|2|/73/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/10/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/5/|1|VDS 25 V, VGS 0 V, f 1 MHz
rg_ohm|2|/9/|1|VGS 15 mV, f 1 MHz
td_on_ns|3|/2.5/5.0|1|VDD 30 V, ID 0.27 A, VGS 10 V, RGEN 6 ohm
tr_ns|3|/6.3/13|1|as td_on_ns
td_off_ns|3|/10/20|1|as td_on_ns
tf_ns|3|/4.8/9.6|1|as td_on_ns
qg_nC|3|/0.9/1.3|1|VDS 25 V, ID 0.1 A, VGS 5 V
qgs_nC|3|/0.2/|1|VDS 25 V, ID 0.1 A, VGS 5 V
qgd_nC|3|/0.3/|1|VDS 25 V, ID 0.1 A, VGS 5 V
is_A|3|//0.13|1|continuous body diode current
body_diode_vf_V|3|/0.8/1.2|1|VGS 0 V, IS 0.26 A
trr_ns|3|/10/|1|IF 0.1 A, di/dt 100 A/us
qrr_nC|3|/3/|1|IF 0.1 A, di/dt 100 A/us'''),
'BSS123':dict(file='bss123',polarity='N',package=SOT23_ON,pkg_page=7,revision='BSS123/D, October 2025, Rev. 12',
 temp_drive='VGS 10 V, ID 0.17 A',vgs_current='ID 0.17 A',diode_t=(125,25,-55), gate_at='VDS 70 V, ID 0.17 A',
 rows='''vds_max_V|2|//100|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//0.17|1|continuous, TA 25 C (note 2: 350 C/W minimum pad)
idm_A|2|//0.68|1|pulsed
pd_W|2|//0.36|1|TA 25 C, minimum pad; derate 2.8 mW/C
tj_max_C|2|-55//150|1|operating and storage junction temperature
theta_ja_K_W|2|/350/|1|minimum pad (note 2)
bvdss_V|2|100//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 100 V, VGS 0 V
idss_125C_uA|2|//60|1|VDS 100 V, VGS 0 V, TJ 125 C
igss_nA|2|//50|1|VGS 20 V, VDS 0 V
vgs_th_V|2|0.8/1.7/2|1|VDS = VGS, ID 1000 uA, TA 25 C
rds_on_mohm|2|/1.2/6|1000|VGS 10 V, ID 0.17 A, TA 25 C
rds_on_4V5_mohm|2|/1.3/10|1000|VGS 4.5 V, ID 0.17 A, TA 25 C
rds_on_125C_mohm|2|/2.2/12|1000|VGS 10 V, ID 0.17 A, TJ 125 C
gfs_S|2|0.08/0.8/|1|VDS 10 V, ID 0.17 A
ciss_pF|2|/73/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/7/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/3.4/|1|VDS 25 V, VGS 0 V, f 1 MHz
rg_ohm|2|/2.2/|1|VGS 15 mV, f 1 MHz
td_on_ns|3|/1.7/3.4|1|VDD 30 V, ID 0.28 A, VGS 10 V, RGEN 6 ohm
tr_ns|3|/9/18|1|as td_on_ns
td_off_ns|3|/17/31|1|as td_on_ns
tf_ns|3|/2.4/5|1|as td_on_ns
qg_nC|3|/1.8/2.5|1|VDS 30 V, ID 0.22 A, VGS 10 V
qgs_nC|3|/0.2/|1|VDS 30 V, ID 0.22 A, VGS 10 V
qgd_nC|3|/0.3/|1|VDS 30 V, ID 0.22 A, VGS 10 V
is_A|3|//0.17|1|continuous body diode current
body_diode_vf_V|3|/0.8/1.3|1|VGS 0 V, IS 0.44 A
trr_ns|3|/11/|1|IF 0.17 A, di/dt 100 A/us
qrr_nC|3|/3/|1|IF 0.17 A, di/dt 100 A/us'''),
'2N7002':dict(file='nds7002a',polarity='N',package=SOT23_ON,pkg_page=None,revision='NDS7002A/D, March 2025, Rev. 11 (2N7000, 2N7002, NDS7002A)',model='2n7002',hot_model='The PSpice model is unusable above about 32 C: its transconductance KP = 1.022 - 0.0319*TEMP goes through zero there (an error in the library file). Its 125 C results are not recorded; use it at 25 C only.',
 gate_read='VDS 25 V, ID 0.115 A',
 temp_drive='VGS 10 V, ID 0.5 A',vgs_current=None,diode_t=(125,25,-55),
 rows='''vds_max_V|2|//60|1|TC 25 C
vgs_max_V|2|//±20|1|continuous; 40 V non-repetitive below 50 ms
id_A|2|//115|0.001|continuous, TC 25 C, 2N7002 column
idm_A|2|//800|0.001|pulsed, 2N7002 column
pd_W|2|//200|0.001|2N7002 column; derate 1.6 mW/C
tj_max_C|2|-55//150|1|operating and storage temperature, 2N7002 column
theta_ja_K_W|2|/625/|1|2N7002 column
bvdss_V|2|60//|1|VGS 0 V, ID 10 uA
idss_uA|2|//1|1|VDS 60 V, VGS 0 V
idss_125C_uA|2|//0.5|1000|VDS 60 V, VGS 0 V, TC 125 C (table: 0.5 mA)
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|1/2.1/2.5|1|VDS = VGS, ID 250 uA, TC 25 C
rds_on_mohm|3|/1.2/7.5|1000|VGS 10 V, ID 0.5 A, TC 25 C
rds_on_5V_mohm|3|/1.7/7.5|1000|VGS 5 V, ID 0.05 A, TC 25 C
rds_on_100C_mohm|3|/1.7/13.5|1000|VGS 10 V, ID 0.5 A, TC 100 C
rds_on_5V_100C_mohm|3|/2.4/13.5|1000|VGS 5 V, ID 0.05 A, TC 100 C
gfs_S|3|80/320/|0.001|VDS at least 2 VDS(on), ID 0.2 A
ciss_pF|3|/20/50|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|3|/11/25|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|3|/4/5|1|VDS 25 V, VGS 0 V, f 1 MHz
t_on_ns|3|//20|1|VDD 30 V, RL 150 ohm, ID 0.2 A, VGS 10 V, RGEN 25 ohm
t_off_ns|3|//20|1|as t_on_ns
is_A|3|//115|0.001|continuous body diode current
body_diode_vf_V|4|/0.88/1.5|1|VGS 0 V, IS 0.115 A'''),
'2N7002K':dict(file='2n7002k',polarity='N',package=SOT23_ON,pkg_page=7,revision='2N7002K/D, November 2026, Rev. 21',mpn='2N7002KT1G',
 diode_t=(85,25), temp='4.5/0.2 10/0.2', two_point=True, rds_v_currents=('ID 0.2 A', 'ID 0.5 A'),
 rows='''vds_max_V|1|//60|1|TJ 25 C
vgs_max_V|1|//±20|1|TJ 25 C
id_A|1|//320|0.001|continuous, TA 25 C, minimum pad (380 mA on 1 in2)
idm_A|1|//5.0|1|pulsed, tp 10 us
pd_W|1|//300|0.001|steady state, minimum pad (420 mW on 1 in2)
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_K_W|2|//417|1|steady state, 0.08 in2 of 1 oz Cu (note 4)
theta_ja_1in2_K_W|2|//300|1|steady state, 1 in2 of 1 oz Cu (note 3)
bvdss_V|2|60//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 60 V, VGS 0 V
idss_125C_uA|2|//10|1|VDS 60 V, VGS 0 V, TJ 125 C
igss_uA|2|//10|1|VGS 20 V, VDS 0 V; the gate carries an ESD diode
vgs_th_V|2|1.0//2.3|1|VDS = VGS, ID 250 uA, TJ 25 C
rds_on_mohm|2|/1.33/2.5|1000|VGS 4.5 V, ID 0.2 A, TJ 25 C
rds_on_10V_mohm|2|/1.19/1.6|1000|VGS 10 V, ID 0.5 A, TJ 25 C
gfs_S|2|/530/|0.001|VDS 5 V, ID 0.2 A
ciss_pF|2|/24.5/45|1|VDS 20 V, VGS 0 V, f 1 MHz
coss_pF|2|/4.2/8.0|1|VDS 20 V, VGS 0 V, f 1 MHz
crss_pF|2|/2.2/5.0|1|VDS 20 V, VGS 0 V, f 1 MHz
qg_nC|2|/0.7/|1|VDS 10 V, ID 0.2 A, VGS 4.5 V
qg_th_nC|2|/0.1/|1|VDS 10 V, ID 0.2 A, VGS 4.5 V
qgs_nC|2|/0.3/|1|VDS 10 V, ID 0.2 A, VGS 4.5 V
qgd_nC|2|/0.1/|1|VDS 10 V, ID 0.2 A, VGS 4.5 V
td_on_ns|2|/12.2/|1|VDD 25 V, ID 0.5 A, VGS 10 V, RG 25 ohm
tr_ns|2|/9.0/|1|as td_on_ns
td_off_ns|2|/55.8/|1|as td_on_ns
tf_ns|2|/29/|1|as td_on_ns
is_A|1|//300|0.001|continuous body diode current
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 0.2 A, TJ 25 C'''),
'FDN340P':dict(file='fdn340p',polarity='P',package=SOT23_527,pkg_page=5,revision='FDN340P/D, May 2025, Rev. 9',
 temp_drive='VGS 4.5 V, ID 2 A',vgs_current='ID 1 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 15 V, ID 3.5 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//2|1|continuous, TA 25 C, 250 C/W board (note 1a)
idm_A|1|//10|1|pulsed
pd_W|1|//0.5|1|note 1a
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/250/|1|0.02 in2 of 2 oz Cu (note 1a)
theta_jc_K_W|1|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 16 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4/0.8/1.5|1|VDS = VGS, ID 250 uA, TA 25 C
rds_on_mohm|2|/60/70|1|VGS 4.5 V, ID 2 A, TA 25 C
rds_on_125C_mohm|2|/77/120|1|VGS 4.5 V, ID 2 A, TJ 125 C
rds_on_2V5_mohm|2|/82/110|1|VGS 2.5 V, ID 1.7 A, TA 25 C
gfs_S|2|/9/|1|VDS 4.5 V, ID 2 A
ciss_pF|2|/779/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/121/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/56/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/10/20|1|VDD 10 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/9/10|1|as td_on_ns
td_off_ns|2|/27/43|1|as td_on_ns
tf_ns|2|/11/20|1|as td_on_ns
qg_nC|2|/7.2/10|1|VDS 10 V, ID 3.5 A, VGS 4.5 V
qgs_nC|2|/1.7/|1|VDS 10 V, ID 3.5 A, VGS 4.5 V
qgd_nC|2|/1.5/|1|VDS 10 V, ID 3.5 A, VGS 4.5 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 0.42 A'''),
'NDS331N':dict(file='nds331n',polarity='N',package=SOT23_527,pkg_page=8,revision='NDS331N/D, October 2024, Rev. 8',
 temp_drive='VGS 2.7 V, ID 1.3 A',diode_t=(125,25,-55),skip=dict(rds_v='The sheet has no RDS(on) against VGS figure.'), gate_at='VDS 15 V, ID 1.3 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|continuous
id_A|1|//1.3|1|continuous, 250 C/W board (note 1a)
idm_A|1|//10|1|pulsed
pd_W|1|//0.5|1|note 1a
tj_max_C|1|-55//150|1|operating and storage temperature
theta_ja_K_W|2|/250/|1|0.02 in2 of 2 oz Cu (note 1a)
theta_jc_K_W|2|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
idss_125C_uA|2|//10|1|VDS 16 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.5/0.7/1|1|VDS = VGS, ID 250 uA, TA 25 C
vgs_th_125C_V|2|0.3/0.53/0.8|1|VDS = VGS, ID 250 uA, TJ 125 C
rds_on_mohm|2|/0.15/0.21|1000|VGS 2.7 V, ID 1.3 A, TA 25 C
rds_on_125C_mohm|2|/0.24/0.4|1000|VGS 2.7 V, ID 1.3 A, TJ 125 C
rds_on_4V5_mohm|2|/0.11/0.16|1000|VGS 4.5 V, ID 1.5 A, TA 25 C
gfs_S|2|/3.5/|1|VDS 5 V, ID 1.3 A
ciss_pF|2|/162/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/85/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/28/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/5/20|1|VDD 5 V, ID 1 A, VGS 5 V, RGEN 6 ohm
tr_ns|2|/25/40|1|as td_on_ns
td_off_ns|2|/10/20|1|as td_on_ns
tf_ns|2|/5/20|1|as td_on_ns
qg_nC|2|/3.5/5|1|VDS 5 V, ID 1.3 A, VGS 4.5 V
qgs_nC|2|/0.3/|1|VDS 5 V, ID 1.3 A, VGS 4.5 V
qgd_nC|2|/1/|1|VDS 5 V, ID 1.3 A, VGS 4.5 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|3|/0.8/1.2|1|VGS 0 V, IS 0.42 A'''),
'FDN360P':dict(file='fdn360p',polarity='P',package=SOT23_527,pkg_page=5,revision='FDN360P/D, January 2023, Rev. 8',
 temp_drive='VGS 10 V, ID 2 A',vgs_current='ID 1 A',diode_t=None,vgs_scale=1000,
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//±20|1|TA 25 C
id_A|1|//2|1|continuous, TA 25 C, 250 C/W board (note 1a)
idm_A|1|//10|1|pulsed
pd_W|1|//0.5|1|note 1a
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/250/|1|0.02 in2 of 2 oz Cu (note 1a)
theta_jc_K_W|1|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 24 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 24 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|1/1.9/3|1|VDS = VGS, ID 250 uA, TA 25 C
rds_on_mohm|2|/63/80|1|VGS 10 V, ID 2 A, TA 25 C
rds_on_125C_mohm|2|/90/136|1|VGS 10 V, ID 2 A, TJ 125 C
rds_on_4V5_mohm|2|/100/125|1|VGS 4.5 V, ID 1.5 A, TA 25 C
gfs_S|2|/5/|1|VDS 5 V, ID 2 A
ciss_pF|2|/298/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/83/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/39/|1|VDS 15 V, VGS 0 V, f 1 MHz
td_on_ns|2|/6/12|1|VDD 15 V, ID 1 A, VGS 10 V, RGEN 6 ohm
tr_ns|2|/13/23|1|as td_on_ns
td_off_ns|2|/11/20|1|as td_on_ns
tf_ns|2|/6/12|1|as td_on_ns
qg_nC|2|/6.2/9|1|VDS 15 V, ID 3.6 A, VGS 10 V
qgs_nC|2|/1/|1|VDS 15 V, ID 3.6 A, VGS 10 V
qgd_nC|2|/1.2/|1|VDS 15 V, ID 3.6 A, VGS 10 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 0.42 A'''),
'FDN304P':dict(file='fdn304p',polarity='P',package=SOT23_527,pkg_page=6,revision='FDN304P/D, March 2022, Rev. 3',
 temp_drive='VGS 4.5 V, ID 2.4 A',vgs_current='ID 1.2 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 15 V, ID 2.4 A',
 rows='''vds_max_V|2|//20|1|TA 25 C
vgs_max_V|2|//±8|1|TA 25 C
id_A|2|//2.4|1|continuous, TA 25 C, 250 C/W board (note 1a)
idm_A|2|//10|1|pulsed
pd_W|2|//0.5|1|note 1a
tj_max_C|2|-55//150|1|operating and storage junction temperature
theta_ja_K_W|2|/250/|1|0.02 in2 of 2 oz Cu (note 1a)
theta_jc_K_W|2|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4/0.8/1.5|1|VDS = VGS, ID 250 uA, TA 25 C
rds_on_mohm|2|/36/52|1|VGS 4.5 V, ID 2.4 A, TA 25 C
rds_on_2V5_mohm|2|/47/70|1|VGS 2.5 V, ID 2 A, TA 25 C
rds_on_1V8_mohm|2|/65/100|1|VGS 1.8 V, ID 1.8 A, TA 25 C
gfs_S|2|/12/|1|VDS 5 V, ID 1.25 A
ciss_pF|2|/1312/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/240/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/106/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/15/27|1|VDD 10 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/15/27|1|as td_on_ns
td_off_ns|2|/40/64|1|as td_on_ns
tf_ns|2|/25/40|1|as td_on_ns
qg_nC|3|/12/20|1|VDS 10 V, ID 2.4 A, VGS 4.5 V
qgs_nC|3|/2/|1|VDS 10 V, ID 2.4 A, VGS 4.5 V
qgd_nC|3|/2/|1|VDS 10 V, ID 2.4 A, VGS 4.5 V
is_A|3|//0.42|1|continuous body diode current
body_diode_vf_V|3|/0.6/1.2|1|VGS 0 V, IS 0.42 A'''),
'FDN337N':dict(file='fdn337n',polarity='N',package=SOT23_527,pkg_page=5,revision='FDN337N/D, November 2023, Rev. 5',model='fdn337n',pins='DGST',
 temp_drive='VGS 4.5 V, ID 2.2 A',vgs_current='ID 1.1 A',diode_t=None,vgs_scale=1000,tol=.03, gate_at='VDS 15 V, ID 2.2 A',
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//±8|1|continuous
id_A|1|//2.2|1|continuous, 250 C/W board (note 1a)
idm_A|1|//10|1|pulsed
pd_W|1|//0.5|1|note 1a
tj_max_C|1|-55//150|1|operating and storage temperature
theta_ja_K_W|1|/250/|1|0.02 in2 of 2 oz Cu (note 1a)
theta_jc_K_W|1|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 24 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 24 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4/0.7/1|1|VDS = VGS, ID 250 uA, TA 25 C
rds_on_mohm|2|/0.054/0.065|1000|VGS 4.5 V, ID 2.2 A, TA 25 C
rds_on_125C_mohm|2|/0.08/0.11|1000|VGS 4.5 V, ID 2.2 A, TJ 125 C
rds_on_2V5_mohm|2|/0.07/0.082|1000|VGS 2.5 V, ID 2 A, TA 25 C
gfs_S|2|/13/|1|VDS 5 V, ID 2.2 A
ciss_pF|2|/300/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/145/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/35/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/4/10|1|VDD 5 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/10/18|1|as td_on_ns
td_off_ns|2|/17/28|1|as td_on_ns
tf_ns|2|/4/10|1|as td_on_ns
qg_nC|2|/7/9|1|VDS 10 V, ID 2.2 A, VGS 4.5 V
qgs_nC|2|/1.1/|1|VDS 10 V, ID 2.2 A, VGS 4.5 V
qgd_nC|2|/1.9/|1|VDS 10 V, ID 2.2 A, VGS 4.5 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.65/1.2|1|VGS 0 V, IS 0.42 A'''),
'FDV301N':dict(file='fdv301n',polarity='N',package=SOT23_ON,pkg_page=6,revision='FDV301N/D, May 2025, Rev. 10',
 temp_drive='VGS 2.7 V, ID 0.2 A',vgs_current='ID 0.2 A',diode_t=(125,25,-55), gate_at='VDS 15 V, ID 0.2 A',
 rows='''vds_max_V|2|//25|1|TA 25 C
vgs_max_V|2|-0.3//8|1|TA 25 C; the gate must not go below -0.3 V
id_A|2|//0.22|1|continuous, TA 25 C
idm_A|2|//0.5|1|second current row of the ratings table (pulsed)
pd_W|2|//0.35|1|TA 25 C
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|/357/|1|junction to ambient
bvdss_V|2|25//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 20 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 20 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.70/0.85/1.06|1|VDS = VGS, ID 250 uA, TA 25 C
rds_on_mohm|2|/3.1/4|1000|VGS 4.5 V, ID 0.4 A, TA 25 C
rds_on_2V7_mohm|2|/3.8/5|1000|VGS 2.7 V, ID 0.2 A, TA 25 C
rds_on_2V7_125C_mohm|2|/6.3/9|1000|VGS 2.7 V, ID 0.2 A, TJ 125 C
gfs_S|2|/0.2/|1|VDS 5 V, ID 0.4 A
ciss_pF|3|/9.5/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|3|/6/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|3|/1.3/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|3|/3.2/8|1|VDD 6 V, ID 0.5 A, VGS 4.5 V, RGEN 50 ohm
tr_ns|3|/6/15|1|as td_on_ns
td_off_ns|3|/3.5/8|1|as td_on_ns
tf_ns|3|/3.5/8|1|as td_on_ns
qg_nC|3|/0.49/0.7|1|VDS 5 V, ID 0.2 A, VGS 4.5 V
qgs_nC|3|/0.22/|1|VDS 5 V, ID 0.2 A, VGS 4.5 V
qgd_nC|3|/0.07/|1|VDS 5 V, ID 0.2 A, VGS 4.5 V
is_A|3|//0.29|1|continuous body diode current
body_diode_vf_V|3|/0.8/1.2|1|VGS 0 V, IS 0.29 A'''),
'FDS9926A':dict(file='fds9926a',polarity='N',package=SOIC8|dict(pins={'1':'S2','2':'G2','3':'S1','4':'G1','5':'D1','6':'D1','7':'D2','8':'D2'}),pkg_page=5,revision='FDS9926A/D, April 2024, Rev. 5',
 temp_drive='VGS 4.5 V, ID 6.5 A',vgs_current='ID 3.25 A',diode_t=(125,25,-55),vgs_scale=1000,
 notes=['Two transistors in one package: every value is for one of them unless its condition says otherwise.'], gate_at='VDS 15 V, ID 3 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±10|1|TA 25 C
id_A|1|//6.5|1|continuous, 0.5 in2 of 2 oz copper
idm_A|1|//20|1|pulsed
pd_W|1|//1.6|1|one transistor on, 0.5 in2 of 2 oz copper
pd_package_W|1|//2|1|both transistors on
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|//78|1|0.5 in2 of 2 oz copper; 135 on the minimum pad
theta_jc_K_W|1|//40|1|junction to case (drain pins)
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
bvdss_tempco_mV_C|2|/14/|1|ID 250 uA, referenced to 25 C
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.6/1/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/25/30|1|VGS 4.5 V, ID 6.5 A, TJ 25 C
rds_on_2V5_mohm|2|/35/43|1|VGS 2.5 V, ID 5.4 A, TJ 25 C
rds_on_125C_mohm|2|/35/50|1|VGS 4.5 V, ID 6.5 A, TJ 125 C
gfs_S|2|/22/|1|VDS 5 V, ID 6.5 A
ciss_pF|2|/650/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/150/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/85/|1|VDS 10 V, VGS 0 V, f 1 MHz
rg_ohm|2|/1.4/|1|f 1 MHz
td_on_ns|2|/8/16|1|VDD 10 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/9/17|1|as td_on_ns
td_off_ns|2|/15/26|1|as td_on_ns
tf_ns|2|/4/9|1|as td_on_ns
qg_nC|2|/6.2/9|1|VDS 10 V, ID 3 A, VGS 4.5 V
qgs_nC|2|/1.2/|1|VDS 10 V, ID 3 A, VGS 4.5 V
qgd_nC|2|/1.7/|1|VDS 10 V, ID 3 A, VGS 4.5 V
body_diode_vf_V|2|/0.73/1.3|1|VGS 0 V, IS 1.3 A
trr_ns|2|/15/|1|IF 6.5 A, di/dt 100 A/us
qrr_nC|2|/5/|1|IF 6.5 A, di/dt 100 A/us'''),
'IRF8721PBF':dict(maker='Infineon',file='irf8721',polarity='N',package=SO8_IR,pkg_page=8,revision='PD - 97119, 07/30/07',
 temp_drive='VGS 10 V, ID 14 A',vgs_current='ID 14 A',diode_t=(150,25),vgs_scale=1,
 figures=dict(rds_t=(3,3,'Fig 4'),cap=(4,0,'Fig 5'),gate=(4,1,'Fig 6'),diode=(4,2,'Fig 7'),rds_v=(6,0,'Fig 12')),skip=dict(gate='Figure 6 is drawn as filled outlines mixed with its grid; not taken over. Use qg_nC and its parts.',rds_v='Figure 12 is drawn as filled outlines mixed with its grid; not taken over. The table has the values at VGS 10 V and 4.5 V.'),
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//± 20|1|TA 25 C
id_A|1|//14|1|continuous, TA 25 C, VGS 10 V, 1 in2 FR-4
id_70C_A|1|//11|1|continuous, TA 70 C, VGS 10 V
idm_A|1|//110|1|pulsed
pd_W|1|//2.5|1|TA 25 C
eas_J|2|//68|.001|single pulse
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_jl_K_W|1|//20|1|junction to drain lead
theta_ja_K_W|1|//50|1|1 in2 copper on FR-4
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 24 V, VGS 0 V
idss_125C_uA|2|//150|1|VDS 24 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 20 V
vgs_th_V|2|1.35//2.35|1|VDS = VGS, ID 25 uA
rds_on_mohm|2|/6.9/8.5|1|VGS 10 V, ID 14 A, TJ 25 C
rds_on_4V5_mohm|2|/10.6/12.5|1|VGS 4.5 V, ID 11 A, TJ 25 C
gfs_S|2|27//|1|VDS 15 V, ID 11 A
qg_nC|2|/8.3/12|1|VDS 15 V, ID 11 A, VGS 4.5 V
qgs_nC|2|/2.0/|1|before the threshold; VDS 15 V, ID 11 A, VGS 4.5 V
qgs2_nC|2|/1.0/|1|after the threshold; VDS 15 V, ID 11 A, VGS 4.5 V
qgd_nC|2|/3.2/|1|VDS 15 V, ID 11 A, VGS 4.5 V
qoss_nC|2|/5.0/|1|VDS 16 V, VGS 0 V
rg_ohm|2|/1.8/3.0|1|
td_on_ns|2|/8.2/|1|VDD 15 V, ID 11 A, VGS 4.5 V, RG 1.8 ohm
tr_ns|2|/11/|1|as td_on_ns
td_off_ns|2|/8.1/|1|as td_on_ns
tf_ns|2|/7.0/|1|as td_on_ns
ciss_pF|2|/1040/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/229/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/114/|1|VDS 15 V, VGS 0 V, f 1 MHz
is_A|2|//3.1|1|continuous body diode current
ism_A|2|//112|1|pulsed body diode current
body_diode_vf_V|2|//1.0|1|VGS 0 V, IS 11 A, TJ 25 C
trr_ns|2|/14/21|1|IF 11 A, di/dt 300 A/us, VDD 15 V, TJ 25 C
qrr_nC|2|/15/23|1|IF 11 A, di/dt 300 A/us, VDD 15 V, TJ 25 C'''),
'IRF7404TRPBF':dict(maker='Infineon',file='C2997',polarity='P',package={**SO8_IR,'body_mm':[4.9,3.9,1.75],'loc':SO8_IR['loc'].replace('Body D x E x A middles','Body D x E middles, height A maximum')},pkg_page=8,revision='PD - 95203, 9/30/04',notes=['The recovery charge is printed 71 and 110 uC. At 100 A/us and 69 ns that is impossible; the values are read as nC (qrr_nC).'],
 vgs_scale=1000,diode_t=(150,25),skip=dict(cap='The labels in Fig 5 interrupt the three curves, so they could not be followed whole; the table values at 15 V hold.',gate='The curve of Fig 6 is not drawn as a stroked path in this PDF; the table values hold.',diode='The curves of Fig 7 are not drawn as stroked paths in this PDF; the table value holds.',rds_v='The sheet has no figure of RDS(on) against gate voltage.',rds_t='Fig 4 (normalized, about 1.37 at 150 C) could not be read from the drawing; not digitized.'),
 rows='''vds_max_V|2|//20|1|TJ 25 C
vgs_max_V|1|//± 12|1|gate-source voltage
id_A|1|//6.7|1|continuous, TA 25 C, VGS 4.5 V, on FR-4
id_10s_A|1|//7.7|1|up to 10 s, TA 25 C, VGS 4.5 V, on FR-4
id_70C_A|1|//5.4|1|continuous, TA 70 C, VGS 4.5 V, on FR-4
idm_A|1|//27|1|pulse width limited by the junction temperature
pd_W|1|//2.5|1|TA 25 C, on FR-4
tj_max_C|1|-55//150|1|junction and storage
theta_ja_K_W|1|//50|1|on FR-4, up to 10 s
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//0.040|1000|VGS 4.5 V, ID 3.2 A, TJ 25 C
rds_on_2V7_mohm|2|//0.060|1000|VGS 2.7 V, ID 2.7 A, TJ 25 C
vgs_th_V|2|0.70//|1|VDS = VGS, ID 250 uA
gfs_S|2|6.8//|1|VDS 15 V, ID 3.2 A
idss_uA|2|//1.0|1|VDS 16 V, VGS 0 V, TJ 25 C
idss_125C_uA|2|//25|1|VDS 16 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 12 V, either sign
qg_nC|2|//50|1|VDS 16 V, ID 3.2 A, VGS 4.5 V
qgs_nC|2|//5.5|1|VDS 16 V, ID 3.2 A, VGS 4.5 V
qgd_nC|2|//21|1|VDS 16 V, ID 3.2 A, VGS 4.5 V
td_on_ns|2|/14/|1|VDD 10 V, ID 3.2 A, RG 6.0 ohm, RD 3.1 ohm
tr_ns|2|/32/|1|as td_on_ns
td_off_ns|2|/100/|1|as td_on_ns
tf_ns|2|/65/|1|as td_on_ns
ciss_pF|2|/1500/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/730/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/340/|1|VDS 15 V, VGS 0 V, f 1 MHz
is_A|2|//3.1|1|continuous body diode current
ism_A|2|//27|1|pulsed body diode current
body_diode_vf_V|2|//1.0|1|VGS 0 V, IS 2.0 A, TJ 25 C
trr_ns|2|/69/100|1|IF 3.2 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/71/110|1|IF 3.2 A, di/dt 100 A/us, TJ 25 C; the sheet prints uC, which 69 ns at this slope rules out: read as nC'''),
'IRF7458PBF':dict(maker='Infineon',file='irf7458',polarity='N',package=SO8_IR,pkg_page=7,revision='PD- 95268, 8/17/04',
 temp_drive='VGS 10 V, ID 14 A',vgs_current='ID 14 A',vgs_t=(25,),diode_t=(150,25),vgs_scale=1000,
 figures=dict(rds_t=(3,3,'Fig 4'),cap=(4,0,'Fig 5'),gate=(4,1,'Fig 6'),diode=(4,2,'Fig 7'),rds_v=(6,1,'Fig 13')),
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//± 30|1|TA 25 C
id_A|1|//14|1|continuous, TA 25 C, VGS 10 V, 1 in2 FR-4
id_70C_A|1|//11|1|continuous, TA 70 C, VGS 10 V
idm_A|1|//110|1|pulsed
pd_W|1|//2.5|1|TA 25 C
eas_J|2|//280|.001|single pulse
tj_max_C|1|-55//150|1|junction and storage temperature
theta_jl_K_W|1|//20|1|junction to drain lead
theta_ja_K_W|1|//50|1|1 in2 copper on FR-4
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//20|1|VDS 24 V, VGS 0 V
idss_125C_uA|2|//100|1|VDS 24 V, VGS 0 V, TJ 125 C
igss_nA|2|//200|1|VGS 24 V
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/7.0/9.0|1|VGS 10 V, ID 11 A, TJ 25 C
rds_on_16V_mohm|2|/6.3/8.0|1|VGS 16 V, ID 14 A, TJ 25 C
gfs_S|2|26//|1|VDS 15 V, ID 11 A
qg_nC|2|/39/59|1|VDS 15 V, ID 11 A, VGS 10 V
qgs_nC|2|/11/17|1|VDS 15 V, ID 11 A, VGS 10 V
qgd_nC|2|/8.7/13|1|VDS 15 V, ID 11 A, VGS 10 V
qoss_nC|2|/29/44|1|VDS 16 V, VGS 0 V
td_on_ns|2|/10/|1|VDD 15 V, ID 11 A, VGS 10 V, RG 1.8 ohm
tr_ns|2|/4.6/|1|as td_on_ns
td_off_ns|2|/22/|1|as td_on_ns
tf_ns|2|/5.0/|1|as td_on_ns
ciss_pF|2|/2410/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/1100/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/110/|1|VDS 15 V, VGS 0 V, f 1 MHz
is_A|2|//2.3|1|continuous body diode current
ism_A|2|//110|1|pulsed body diode current
body_diode_vf_V|2|/0.82/1.3|1|VGS 0 V, IS 11 A, TJ 25 C
body_diode_vf_125C_V|2|/0.68/|1|VGS 0 V, IS 11 A, TJ 125 C
trr_ns|2|/51/77|1|IF 11 A, di/dt 100 A/us, VR 20 V, TJ 25 C
qrr_nC|2|/87/130|1|IF 11 A, di/dt 100 A/us, VR 20 V, TJ 25 C'''),
'FDS8449':dict(file='fds8449',polarity='N',package=SOIC8,pkg_page=6,revision='FDS8449/D, June 2024, Rev. 4',model='fds8449',
 temp_drive='VGS 10 V, ID 7.6 A',vgs_current='ID 3.8 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 30 V, ID 7.6 A',
 rows='''vds_max_V|1|//40|1|TA 25 C
vgs_max_V|1|//±20|1|TA 25 C
id_A|1|//7.6|1|continuous, 50 C/W board (note 1a)
idm_A|1|//50|1|pulsed
pd_W|1|//2.5|1|note 1a
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/50/|1|note 1a board
theta_ja_min_pad_K_W|1|/125/|1|note 1b board
theta_jc_K_W|1|/25/|1|junction to the solder surface of the drain pins
eas_J|2|//27|0.001|VDD 40 V, ID 7.3 A, L 1 mH (table: 27 mJ)
bvdss_V|2|40//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 32 V, VGS 0 V
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|1/1.9/3|1|VDS = VGS, ID 250 uA, TA 25 C
rds_on_mohm|2|/26/36|1|VGS 4.5 V, ID 6.8 A, TA 25 C
rds_on_10V_mohm|2|/21/29|1|VGS 10 V, ID 7.6 A, TA 25 C
rds_on_10V_125C_mohm|2|/29/43|1|VGS 10 V, ID 7.6 A, TJ 125 C
gfs_S|2|/21/|1|VDS 10 V, ID 7.6 A
ciss_pF|2|/760/|1|VDS 20 V, VGS 0 V, f 1 MHz
coss_pF|2|/100/|1|VDS 20 V, VGS 0 V, f 1 MHz
crss_pF|2|/60/|1|VDS 20 V, VGS 0 V, f 1 MHz
rg_ohm|2|/1.2/|1|f 1 MHz
td_on_ns|2|/9/18|1|VDD 20 V, ID 1 A, VGS 10 V, RGS 6 ohm
tr_ns|2|/5/10|1|as td_on_ns
tf_ns|2|/3/6|1|as td_on_ns
qg_nC|2|/7.7/11|1|VDS 20 V, ID 7.6 A, VGS 5 V
qgs_nC|2|/2.4/|1|VDS 20 V, ID 7.6 A, VGS 5 V
qgd_nC|2|/2.8/|1|VDS 20 V, ID 7.6 A, VGS 5 V
body_diode_vf_V|2|/0.76/1.2|1|VGS 0 V, IS 2.1 A
trr_ns|2|/17/|1|IF 7.6 A, di/dt 100 A/us
qrr_nC|2|/7/|1|IF 7.6 A, di/dt 100 A/us''',
 notes=['The turn-off delay row prints 23 ns typical against 17 ns maximum, which cannot both hold; it is not recorded.']),
'FDS4435BZ':dict(file='fds4435bz',polarity='P',package=SOIC8,pkg_page=6,revision='FDS4435BZ/D, September 2024, Rev. 5',model='fds4435bz',pins='DGST',
 temp_drive='VGS 10 V, ID 8.8 A',vgs_current='ID 8.8 A',diode_t=(150,25,-55),
 gate_at='VDS 15 V, ID 8.8 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//±25|1|TA 25 C
id_A|1|//8.8|1|continuous, TA 25 C (note 1a)
idm_A|1|//50|1|pulsed
pd_W|1|//1.0|1|TA 25 C, 125 C/W board (note 1b)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/50/|1|1 in2 of 2 oz Cu (note 1a)
theta_jc_K_W|1|/25/|1|junction to case
eas_J|1|//24|0.001|L 1 mH, IAS 7 A, VDD 30 V (note 4; table: 24 mJ)
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 24 V, VGS 0 V
igss_uA|2|//10|1|VGS 25 V, VDS 0 V; the gate carries an ESD diode
vgs_th_V|2|1/2.1/3|1|VDS = VGS, ID 250 uA, TA 25 C
rds_on_mohm|2|/26/35|1|VGS 4.5 V, ID 6.7 A, TA 25 C
rds_on_10V_mohm|2|/16/20|1|VGS 10 V, ID 8.8 A, TA 25 C
rds_on_10V_125C_mohm|2|/22/28|1|VGS 10 V, ID 8.8 A, TJ 125 C
gfs_S|2|/24/|1|VDS 5 V, ID 8.8 A
ciss_pF|2|/1385/1845|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/275/365|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/230/345|1|VDS 15 V, VGS 0 V, f 1 MHz
rg_ohm|2|/4.5/|1|f 1 MHz
td_on_ns|2|/10/20|1|VDD 15 V, ID 8.8 A, VGS 10 V, RGEN 6 ohm
tr_ns|2|/6/12|1|as td_on_ns
td_off_ns|2|/30/48|1|as td_on_ns
tf_ns|2|/12/22|1|as td_on_ns
qg_nC|2|/16/23|1|VDS 15 V, ID 8.8 A, VGS 5 V
qg_10V_nC|2|/28/40|1|VDS 15 V, ID 8.8 A, VGS 10 V
qgs_nC|2|/5.2/|1|VDS 15 V, ID 8.8 A
qgd_nC|2|/7.4/|1|VDS 15 V, ID 8.8 A
body_diode_vf_V|2|/0.9/1.2|1|VGS 0 V, IS 8.8 A
trr_ns|2|/29/44|1|IF 8.8 A, di/dt 100 A/us
qrr_nC|2|/23/35|1|IF 8.8 A, di/dt 100 A/us'''),
'NTD5867NL':dict(file='ntd5867nl',polarity='N',package=DPAK,pkg_page=6,revision='NTD5867NL/D, May 2024, Rev. 4',mpn='NTD5867NLT4G',model='ntd5867nl',
 temp_drive='VGS 10 V, ID 20 A',vgs_current='ID 20 A',diode_t=None,vgs_scale=1000,
 rows='''vds_max_V|1|//60|1|TJ 25 C
vgs_max_V|1|//±20|1|continuous; 30 V non-repetitive below 10 us
id_A|1|//20|1|continuous, TC 25 C
id_100C_A|1|//13|1|continuous, TC 100 C
idm_A|1|//76|1|pulsed, tp 10 us
pd_W|1|//36|1|TC 25 C
tj_max_C|1|-55//150|1|operating junction and storage temperature
eas_J|1|//18|0.001|VDD 50 V, VGS 10 V, IL(pk) 19 A, L 0.1 mH (table: 18 mJ)
theta_jc_K_W|1|//3.5|1|junction to case (drain)
theta_ja_K_W|1|/45/|1|1 in2 of 2 oz Cu (note 1)
bvdss_V|2|60//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 60 V, VGS 0 V
idss_125C_uA|2|//100|1|VDS 60 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|1.5/1.8/2.5|1|VDS = VGS, ID 250 uA, TJ 25 C
rds_on_mohm|2|/33/50|1|VGS 4.5 V, ID 10 A, TJ 25 C
rds_on_10V_mohm|2|/26/39|1|VGS 10 V, ID 10 A, TJ 25 C
gfs_S|2|/8.0/|1|VDS 15 V, ID 10 A
ciss_pF|2|/675/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/68/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/47/|1|VDS 25 V, VGS 0 V, f 1 MHz
qg_nC|2|/7.6/|1|VDS 48 V, ID 20 A, VGS 4.5 V
qg_10V_nC|2|/15/|1|VDS 48 V, ID 20 A, VGS 10 V
qg_th_nC|2|/1.0/|1|VDS 48 V, ID 20 A, VGS 10 V
qgs_nC|2|/2.2/|1|VDS 48 V, ID 20 A, VGS 10 V
qgd_nC|2|/4.3/|1|VDS 48 V, ID 20 A, VGS 10 V
rg_ohm|2|/1.3/|1|gate resistance
td_on_ns|2|/6.5/|1|VDD 48 V, ID 20 A, VGS 10 V, RG 2.5 ohm
tr_ns|2|/12.6/|1|as td_on_ns
td_off_ns|2|/18.2/|1|as td_on_ns
tf_ns|2|/2.4/|1|as td_on_ns
is_A|1|//20|1|continuous body diode current
body_diode_vf_V|2|/0.87/1.2|1|VGS 0 V, IS 10 A, TJ 25 C
trr_ns|2|/17/|1|IF 20 A, di/dt 100 A/us
qrr_nC|2|/12/|1|IF 20 A, di/dt 100 A/us'''),
'2N7000':dict(file='nds7002a',polarity='N',package=TO92,pkg_page=8,leads='SGD',revision='NDS7002A/D, March 2025, Rev. 11 (2N7000, 2N7002, NDS7002A)',model='2n7000',
 gate_read='VDS 25 V, ID 0.115 A',temp_drive='VGS 10 V, ID 0.5 A',vgs_current=None,diode_t=(125,25,-55),
 notes=['The body-diode voltage is tabulated for 2N7002 and NDS7002A only; the figure is common to the three parts.'],
 rows='''vds_max_V|2|//60|1|TC 25 C
vgs_max_V|2|//±20|1|continuous; 40 V non-repetitive below 50 ms
id_A|2|//200|0.001|continuous, TC 25 C, 2N7000 column
idm_A|2|//500|0.001|pulsed, 2N7000 column
pd_W|2|//400|0.001|2N7000 column; derate 3.2 mW/C
tj_max_C|2|-55//150|1|operating and storage temperature, 2N7000 column
theta_ja_K_W|2|/312.5/|1|2N7000 column
bvdss_V|2|60//|1|VGS 0 V, ID 10 uA
idss_uA|2|//1|1|VDS 48 V, VGS 0 V
idss_125C_uA|2|//1|1000|VDS 48 V, VGS 0 V, TC 125 C (table: 1 mA)
igss_nA|2|//10|1|VGS 15 V, VDS 0 V
vgs_th_V|2|0.8/2.1/3|1|VDS = VGS, ID 1 mA, TC 25 C
rds_on_mohm|3|/1.2/5|1000|VGS 10 V, ID 0.5 A, TC 25 C
rds_on_4V5_mohm|3|/1.8/5.3|1000|VGS 4.5 V, ID 0.075 A, TC 25 C
rds_on_125C_mohm|3|/1.9/9|1000|VGS 10 V, ID 0.5 A, TC 125 C
gfs_S|3|100/320/|0.001|VDS 10 V, ID 0.2 A
ciss_pF|3|/20/50|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|3|/11/25|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|3|/4/5|1|VDS 25 V, VGS 0 V, f 1 MHz
t_on_ns|3|//10|1|VDD 15 V, RL 25 ohm, ID 0.5 A, VGS 10 V, RGEN 25 ohm
t_off_ns|3|//10|1|as t_on_ns'''),
'NDS7002A':dict(file='nds7002a',polarity='N',package=SOT23_ON,pkg_page=None,revision='NDS7002A/D, March 2025, Rev. 11 (2N7000, 2N7002, NDS7002A)',model='nds7002a',
 gate_read='VDS 25 V, ID 0.115 A',temp_drive='VGS 10 V, ID 0.5 A',vgs_current=None,diode_t=(125,25,-55),
 rows='''vds_max_V|2|//60|1|TC 25 C
vgs_max_V|2|//±20|1|continuous; 40 V non-repetitive below 50 ms
id_A|2|//280|0.001|continuous, TC 25 C, NDS7002A column
idm_A|2|//1500|0.001|pulsed, NDS7002A column
pd_W|2|//300|0.001|NDS7002A column; derate 2.4 mW/C
tj_max_C|2|-65//150|1|operating and storage temperature, NDS7002A column
theta_ja_K_W|2|/417/|1|NDS7002A column
bvdss_V|2|60//|1|VGS 0 V, ID 10 uA
idss_uA|2|//1|1|VDS 60 V, VGS 0 V
idss_125C_uA|2|//0.5|1000|VDS 60 V, VGS 0 V, TC 125 C (table: 0.5 mA)
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|1/2.1/2.5|1|VDS = VGS, ID 250 uA, TC 25 C
rds_on_mohm|3|/1.2/2|1000|VGS 10 V, ID 0.5 A, TC 25 C
rds_on_5V_mohm|3|/1.7/3|1000|VGS 5 V, ID 0.05 A, TC 25 C
rds_on_125C_mohm|3|/2/3.5|1000|VGS 10 V, ID 0.5 A, TC 125 C
rds_on_5V_125C_mohm|3|/2.8/5|1000|VGS 5 V, ID 0.05 A, TC 125 C
gfs_S|3|80/320/|0.001|VDS at least 2 VDS(on), ID 0.2 A
ciss_pF|3|/20/50|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|3|/11/25|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|3|/4/5|1|VDS 25 V, VGS 0 V, f 1 MHz
t_on_ns|3|//20|1|VDD 30 V, RL 150 ohm, ID 0.2 A, VGS 10 V, RGEN 25 ohm
t_off_ns|3|//20|1|as t_on_ns
is_A|3|//280|0.001|continuous body diode current
body_diode_vf_V|4|/0.88/1.2|1|VGS 0 V, IS 0.4 A'''),
'BS170':dict(file='mmbf170',polarity='N',package=TO92,pkg_page=8,leads='DGS',revision='MMBF170/D, February 2026, Rev. 9 (BS170, MMBF170)',gap_why={'qoss_nC':'No Coss curve to integrate (bitmap figure).'},raster=True,
 rows='''vds_max_V|2|//60|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//500|0.001|continuous
idm_A|2|//1200|0.001|pulsed, BS170 column
pd_W|2|//830|0.001|BS170 column; derate 6.6 mW/C above 25 C
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|/150/|1|BS170 column
bvdss_V|2|60//|1|VGS 0 V, ID 100 uA
idss_uA|2|//0.5|1|VDS 25 V, VGS 0 V
igss_nA|2|//10|1|VGS 15 V, VDS 0 V
vgs_th_V|2|0.8/2.1/3|1|VDS = VGS, ID 1 mA
rds_on_mohm|2|/1.2/5|1000|VGS 10 V, ID 0.2 A
gfs_S|2|/320/|0.001|VDS 10 V, ID 0.2 A
ciss_pF|2|/24/40|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/17/30|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/7/10|1|VDS 10 V, VGS 0 V, f 1 MHz
t_on_ns|2|//10|1|VDD 25 V, ID 0.2 A, VGS 10 V, RGEN 25 ohm
t_off_ns|2|//10|1|as t_on_ns'''),
'MMBF170':dict(file='mmbf170',polarity='N',package=SOT23_ON,pkg_page=10,revision='MMBF170/D, February 2026, Rev. 9 (BS170, MMBF170)',gap_why={'qoss_nC':'No Coss curve to integrate (bitmap figure).'},raster=True,
 rows='''vds_max_V|2|//60|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//500|0.001|continuous
idm_A|2|//800|0.001|pulsed, MMBF170 column
pd_W|2|//300|0.001|MMBF170 column; derate 2.4 mW/C above 25 C
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|/417/|1|MMBF170 column
bvdss_V|2|60//|1|VGS 0 V, ID 100 uA
idss_uA|2|//0.5|1|VDS 25 V, VGS 0 V
igss_nA|2|//10|1|VGS 15 V, VDS 0 V
vgs_th_V|2|0.8/2.1/3|1|VDS = VGS, ID 1 mA
rds_on_mohm|2|/1.2/5|1000|VGS 10 V, ID 0.2 A
gfs_S|2|/320/|0.001|VDS at least 2 VDS(on), ID 0.2 A
ciss_pF|2|/24/40|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/17/30|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/7/10|1|VDS 10 V, VGS 0 V, f 1 MHz
t_on_ns|2|//10|1|VDD 25 V, ID 0.5 A, VGS 10 V, RGEN 50 ohm
t_off_ns|2|//10|1|as t_on_ns'''),
'IRLML6402TRPBF':dict(maker='Infineon',file='irlml6402',polarity='P',package=MICRO3,pkg_page=7,revision='IRLML6402PbF, April 28, 2014',
 temp_drive='VGS 4.5 V, ID 3.7 A',vgs_current='ID 3.7 A',diode_t=(150,25),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),
  gate=(4,1,'Fig 6. Typical Gate Charge Vs. Gate-to-Source Voltage'),diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage'),rds_v=(6,0,'Fig 12. Typical On-Resistance Vs. Gate Voltage')),
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±12|1|TA 25 C
id_A|1|//3.7|1|continuous, TA 25 C, VGS 4.5 V, 1 in2 of 1 oz Cu
id_70C_A|1|//2.2|1|continuous, TA 70 C, VGS 4.5 V
idm_A|1|//22|1|pulsed
pd_W|1|//1.3|1|TA 25 C, 1 in2 of 1 oz Cu; derate 0.01 W/C
eas_J|1|//11|0.001|TJ 25 C, L 1.65 mH, IAS 3.7 A
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|/75/100|1|1 in2 single-layer 1 oz Cu FR-4, steady state
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 20 V, VGS 0 V
idss_70C_uA|2|//25|1|VDS 20 V, VGS 0 V, TJ 70 C
igss_nA|2|//100|1|VGS 12 V
vgs_th_V|2|0.40/0.55/1.2|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.050/0.065|1000|VGS 4.5 V, ID 3.7 A, TJ 25 C
rds_on_2V5_mohm|2|/0.080/0.135|1000|VGS 2.5 V, ID 3.1 A, TJ 25 C
gfs_S|2|6.0//|1|VDS 10 V, ID 3.7 A
qg_nC|2|/8.0/12|1|VDS 10 V, ID 3.7 A, VGS 5 V
qgs_nC|2|/1.2/1.8|1|VDS 10 V, ID 3.7 A, VGS 5 V
qgd_nC|2|/2.8/4.2|1|VDS 10 V, ID 3.7 A, VGS 5 V
td_on_ns|2|/350/|1|VDD 10 V, ID 3.7 A, RG 89 ohm, RD 2.7 ohm
tr_ns|2|/48/|1|as td_on_ns
td_off_ns|2|/588/|1|as td_on_ns
tf_ns|2|/381/|1|as td_on_ns
ciss_pF|2|/633/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/145/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/110/|1|VDS 10 V, VGS 0 V, f 1 MHz
is_A|2|//1.3|1|continuous body diode current
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 1.0 A, TJ 25 C
trr_ns|2|/29/43|1|IF 1.0 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/11/17|1|IF 1.0 A, di/dt 100 A/us, TJ 25 C'''),
'IRLML2502TRPBF':dict(maker='Infineon',file='irlml2502',polarity='N',package=MICRO3,pkg_page=7,revision='IRLML2502PbF, April 24, 2014',
 temp_drive='VGS 4.5 V, ID 4 A',vgs_current='ID 4 A',diode_t=(150,25),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),
  gate=(4,1,'Fig 6. Typical Gate Charge Vs. Gate-to-Source Voltage'),diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage'),rds_v=(6,0,'Fig 11. On-Resistance Vs. Gate Voltage')),
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±12|1|TA 25 C
id_A|1|//4.2|1|continuous, TA 25 C, VGS 4.5 V, FR-4, t up to 5 s
id_70C_A|1|//3.4|1|continuous, TA 70 C, VGS 4.5 V
idm_A|1|//33|1|pulsed
pd_W|1|//1.25|1|TA 25 C; derate 0.01 W/C
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|/75/100|1|surface mounted on FR-4, t up to 5 s
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 16 V, VGS 0 V
idss_70C_uA|2|//25|1|VDS 16 V, VGS 0 V, TJ 70 C
igss_nA|2|//100|1|VGS 12 V
vgs_th_V|2|0.60//1.2|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.035/0.045|1000|VGS 4.5 V, ID 4.2 A, TJ 25 C
rds_on_2V5_mohm|2|/0.050/0.080|1000|VGS 2.5 V, ID 3.6 A, TJ 25 C
gfs_S|2|5.8//|1|VDS 10 V, ID 4.0 A
qg_nC|2|/8.0/12|1|VDS 10 V, ID 4.0 A, VGS 5 V
qgs_nC|2|/1.8/2.7|1|VDS 10 V, ID 4.0 A, VGS 5 V
qgd_nC|2|/1.7/2.6|1|VDS 10 V, ID 4.0 A, VGS 5 V
td_on_ns|2|/7.5/|1|VDD 10 V, ID 1.0 A, RG 6 ohm, RD 10 ohm
tr_ns|2|/10/|1|as td_on_ns
td_off_ns|2|/54/|1|as td_on_ns
tf_ns|2|/26/|1|as td_on_ns
ciss_pF|2|/740/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/90/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/66/|1|VDS 15 V, VGS 0 V, f 1 MHz
is_A|2|//1.3|1|continuous body diode current
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 1.3 A, TJ 25 C
trr_ns|2|/16/24|1|IF 1.3 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/8.6/13|1|IF 1.3 A, di/dt 100 A/us, TJ 25 C'''),
'IRLML6401TRPBF':dict(maker='Infineon',file='irlml6401',polarity='P',package=MICRO3,pkg_page=7,revision='IRLML6401PbF, April 28, 2014',
 temp_drive='VGS 4.5 V, ID 4.3 A',vgs_current='ID 4.3 A',diode_t=(150,25),
 notes=['RDS(on) at VGS 4.5 V has a maximum only in the table; the typical value here is read from Fig 12.'],
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),
  gate=(4,1,'Fig 6. Typical Gate Charge Vs. Gate-to-Source Voltage'),diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage'),rds_v=(6,0,'Fig 12. Typical On-Resistance Vs. Gate Voltage')),
 rows='''vds_max_V|1|//12|1|TA 25 C
vgs_max_V|1|//±8.0|1|TA 25 C
id_A|1|//4.3|1|continuous, TA 25 C, VGS 4.5 V, 1 in2 of 1 oz Cu
id_70C_A|1|//3.4|1|continuous, TA 70 C, VGS 4.5 V
idm_A|1|//34|1|pulsed
pd_W|1|//1.3|1|TA 25 C, 1 in2 of 1 oz Cu; derate 0.01 W/C
eas_J|1|//33|0.001|TJ 25 C, L 3.5 mH, IAS 4.3 A
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|/75/100|1|1 in2 single-layer 1 oz Cu FR-4, steady state
bvdss_V|2|12//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 12 V, VGS 0 V
idss_55C_uA|2|//25|1|VDS 9.6 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 8 V
vgs_th_V|2|0.40/0.55/0.95|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|//0.050|1000|VGS 4.5 V, ID 4.3 A, TJ 25 C
rds_on_2V5_mohm|2|//0.085|1000|VGS 2.5 V, ID 2.5 A, TJ 25 C
rds_on_1V8_mohm|2|//0.125|1000|VGS 1.8 V, ID 2.0 A, TJ 25 C
gfs_S|2|8.6//|1|VDS 10 V, ID 4.3 A
qg_nC|2|/10/15|1|VDS 10 V, ID 4.3 A, VGS 5 V
qgs_nC|2|/1.4/2.1|1|VDS 10 V, ID 4.3 A, VGS 5 V
qgd_nC|2|/2.6/3.9|1|VDS 10 V, ID 4.3 A, VGS 5 V
td_on_ns|2|/11/|1|VDD 6 V, ID 1.0 A, RG 89 ohm, RD 6 ohm
tr_ns|2|/32/|1|as td_on_ns
td_off_ns|2|/250/|1|as td_on_ns
tf_ns|2|/210/|1|as td_on_ns
ciss_pF|2|/830/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/180/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/125/|1|VDS 10 V, VGS 0 V, f 1 MHz
is_A|2|//1.3|1|continuous body diode current
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 1.3 A, TJ 25 C
trr_ns|2|/22/33|1|IF 1.3 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/8.0/12|1|IF 1.3 A, di/dt 100 A/us, TJ 25 C'''),
'Si2302CDS-T1-GE3':dict(maker='Vishay',file='si2302cds',address='68645/si2302cds.pdf',polarity='N',package=SOT23_VISHAY,pkg_page=7,revision='S12-2336-Rev. D, 01-Oct-12, document 68645',
 vgs_current='current not stated',diode_t=(150,25,-55), temp='2.5/3.1 4.5/3.6',
 gate_at='VDS 10 V, ID 3.6 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//2.6|1|continuous, TA 25 C, 1 in2 FR-4, steady state
id_70C_A|1|//2.1|1|continuous, TA 70 C, 1 in2 FR-4, steady state
id_5s_A|1|//2.9|1|TA 25 C, 1 in2 FR-4, t = 5 s
idm_A|1|//10|1|pulsed
pd_W|1|//0.71|1|TA 25 C, 1 in2 FR-4, steady state
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_5s_K_W|1|/120/145|1|1 in2 FR-4, 5 s
theta_ja_K_W|1|/140/175|1|1 in2 FR-4, steady state
theta_jf_K_W|1|/62/78|1|junction to foot (drain), steady state
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//0.1|1|VDS 20 V, VGS 0 V
idss_50C_uA|2|//4|1|VDS 20 V, VGS 0 V, TJ 50 C
idss_70C_uA|2|//15|1|VDS 20 V, VGS 0 V, TJ 70 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.40//0.85|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.045/0.057|1000|VGS 4.5 V, ID 3.6 A, TJ 25 C
rds_on_2V5_mohm|2|/0.056/0.075|1000|VGS 2.5 V, ID 3.1 A, TJ 25 C
gfs_S|2|/13/|1|VDS 5 V, ID 3.6 A
qg_nC|2|/3.5/5.5|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
qgs_nC|2|/0.6/|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
qgd_nC|2|/0.45/|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
rg_ohm|2|2/4/8|1|f 1 MHz
td_on_ns|2|/8/15|1|VDD 10 V, RL 2.78 ohm, ID 3.6 A, VGEN 4.5 V, Rg 1 ohm
tr_ns|2|/7/15|1|as td_on_ns
td_off_ns|2|/30/45|1|as td_on_ns
tf_ns|2|/7/15|1|as td_on_ns
is_A|1|//0.6|1|continuous body diode current, TA 25 C, steady state
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 0.95 A
trr_ns|2|/8.5/15|1|IF 3.6 A, di/dt 100 A/us
qrr_nC|2|/2/4|1|IF 3.6 A, di/dt 100 A/us'''),
'Si2305CDS-T1-GE3':dict(maker='Vishay',file='si2305cd',address='64847/si2305cd.pdf',polarity='P',package=SOT23_VISHAY,pkg_page=8,revision='S10-0720-Rev. C, 29-Mar-10, document 64847',
 vgs_current='ID 4.4 A',rds_v_high=True,diode_t=(150,25), temp='2.5/4.4 4.5/4.4&1.8/4.4',
 gate_at='VDS 4 V, ID 4.4 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//8|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//4.4|1|continuous, TA 25 C, 1 in2 FR-4, t = 5 s
id_70C_A|1|//3.5|1|continuous, TA 70 C, 1 in2 FR-4, t = 5 s
id_tc_A|1|//5.8|1|continuous, TC 25 C
idm_A|1|//20|1|pulsed, 10 us
pd_W|1|//0.96|1|TA 25 C, 1 in2 FR-4, t = 5 s
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_5s_K_W|1|/100/130|1|1 in2 FR-4, 5 s
theta_ja_K_W|1|//175|1|1 in2 FR-4, steady state (note c)
theta_jf_K_W|1|/60/75|1|junction to foot (drain), steady state
bvdss_V|2|8//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 8 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 8 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4//1|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.028/0.035|1000|VGS 4.5 V, ID 4.4 A, TJ 25 C
rds_on_2V5_mohm|2|/0.039/0.048|1000|VGS 2.5 V, ID 3.8 A, TJ 25 C
rds_on_1V8_mohm|2|/0.053/0.065|1000|VGS 1.8 V, ID 2 A, TJ 25 C
gfs_S|2|/17/|1|VDS 4 V, ID 4.4 A
ciss_pF|2|/960/|1|VDS 4 V, VGS 0 V, f 1 MHz
coss_pF|2|/330/|1|VDS 4 V, VGS 0 V, f 1 MHz
crss_pF|2|/300/|1|VDS 4 V, VGS 0 V, f 1 MHz
qg_nC|2|/12/18|1|VDS 4 V, ID 4.4 A, VGS 4.5 V
qg_8V_nC|2|/20/30|1|VDS 4 V, ID 4.4 A, VGS 8 V
qgs_nC|2|/1.5/|1|VDS 4 V, ID 4.4 A, VGS 4.5 V
qgd_nC|2|/3.1/|1|VDS 4 V, ID 4.4 A, VGS 4.5 V
rg_ohm|2|1/5.1/10.2|1|f 1 MHz
td_on_ns|2|/20/30|1|VDD 4 V, RL 1.1 ohm, ID 3.5 A, VGEN 4.5 V, Rg 1 ohm
tr_ns|2|/20/30|1|as td_on_ns
td_off_ns|2|/40/60|1|as td_on_ns
tf_ns|2|/10/15|1|as td_on_ns
is_A|2|//1.4|1|continuous body diode current, TC 25 C
ism_A|2|//20|1|pulsed body diode current
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 3.5 A
trr_ns|2|/35/55|1|IF 3.5 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/14/25|1|IF 3.5 A, di/dt 100 A/us, TJ 25 C'''),
'BSS214NW':dict(maker='Infineon',file='bss214nw',polarity='N',package=SOT323_INF,pkg_page=8,revision='Rev 2.2, 2011-07-13',
 temp_drive='VGS 4.5 V, ID 1.5 A',diode_t=(150,None,25,None),typical=True,rds_t_mohm=True,strokes=1.68,
 skip=dict(rds_v='The sheet draws RDS(on) against drain current for each gate voltage, not against gate voltage.'),
 figures=dict(rds_t=(6,0,'9 Drain-source on-state resistance'),cap=(6,2,'11 Typ. capacitances'),diode=(6,3,'12 Forward characteristics of reverse diode'),gate=(7,1,'14 Typ. gate charge')),
 ends={(6,200,600):(('linear!',0,20),('log!',1,1000)),(6,430,600):(('linear!',0,1.6),('log!',.001,10))},
 gate_at='VDS 10 V, ID 1.5 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//20|1|TJ 25 C
vgs_max_V|1|//±12|1|TJ 25 C
id_A|1|//1.5|1|continuous, TA 25 C, 40 mm2 FR-4
id_70C_A|1|//1.2|1|continuous, TA 70 C, 40 mm2 FR-4
idm_A|1|//6|1|pulsed, TA 25 C
eas_J|1|//3.7|.001|single pulse, ID 1.5 A, RGS 25 ohm
pd_W|1|//0.5|1|TA 25 C, 40 mm2 FR-4
tj_max_C|1|-55//150|1|operating and storage temperature
theta_ja_K_W|2|//250|1|minimal footprint, 40 mm2 FR-4 with 1 mm wide, 70 um thick, 20 mm long traces on both sides
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
vgs_th_V|2|0.7/0.95/1.2|1|VDS = VGS, ID 3.7 uA (the table prints "VDS=0 V"; figure 10 states VDS=VGS)
idss_uA|2|//1|1|VDS 20 V, VGS 0 V, TJ 25 C
idss_150C_uA|2|//100|1|VDS 20 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 12 V, VDS 0 V
rds_on_mohm|2|/106/140|1|VGS 4.5 V, ID 1.5 A, TJ 25 C
rds_on_2V5_mohm|2|/171/250|1|VGS 2.5 V, ID 0.7 A, TJ 25 C
gfs_S|2|/4/|1|ID 1.2 A
ciss_pF|3|/107/143|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|3|/46/62|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|3|/6/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|3|/0.8/|1|VDS 10 V, ID 1.5 A, VGS 5 V
qgs_nC|3|/0.24/|1|VDS 10 V, ID 1.5 A, VGS 5 V
qgd_nC|3|/0.2/|1|VDS 10 V, ID 1.5 A, VGS 5 V
td_on_ns|3|/4.1/|1|VDD 10 V, VGS 4.5 V, ID 1.5 A, RG 6 ohm
tr_ns|3|/7.8/|1|as td_on_ns
td_off_ns|3|/6.8/|1|as td_on_ns
tf_ns|3|/1.4/|1|as td_on_ns
is_A|3|//0.5|1|continuous body diode current, TA 25 C
ism_A|3|//6|1|pulsed body diode current
body_diode_vf_V|3|/0.8/1.1|1|VGS 0 V, IS 1.5 A
trr_ns|3|/8.4/|1|VR 10 V, IF 1.5 A, di/dt 100 A/us
qrr_nC|3|/1.7/|1|VR 10 V, IF 1.5 A, di/dt 100 A/us'''),
'SQS401EN-T1_BE3':dict(maker='Vishay',file='sqs401en',address='65529/sqs401en.pdf',polarity='P',package=PPAK1212,pkg_page=12,revision='S21-1246-Rev. D, 10-Jan-2022, document 65529',
 vgs_t=(25,150),diode_t=(150,25),vgs_scale=1000, temp='10/11 4.5/11',
 rows='''vds_max_V|1|//40|1|TC 25 C
vgs_max_V|1|//± 20|1|TC 25 C
id_A|1|//16|1|continuous, TC 25 C and 125 C; package limited
idm_A|1|//64|1|pulsed, 300 us, duty cycle 2 %
ias_A|1|//26|1|single pulse avalanche current, L 0.1 mH
eas_J|1|//33.8|.001|single pulse, L 0.1 mH
pd_W|1|//62.5|1|TC 25 C
tj_max_C|1|-55//+175|1|operating junction and storage temperature
theta_ja_K_W|1|//81|1|1 in2 FR-4
theta_jc_K_W|1|//2.4|1|junction to case (drain)
bvdss_V|2|40//|1|VGS 0 V, ID 250 uA
vgs_th_V|2|1.5/2.0/2.5|1|VDS = VGS, ID 250 uA
igss_nA|2|//± 100|1|VGS 20 V, VDS 0 V
idss_uA|2|//1|1|VDS 40 V, VGS 0 V
idss_125C_uA|2|//50|1|VDS 40 V, VGS 0 V, TJ 125 C
idss_175C_uA|2|//150|1|VDS 40 V, VGS 0 V, TJ 175 C
rds_on_mohm|2|/0.020/0.029|1000|VGS 10 V, ID 12 A, TJ 25 C
rds_on_125C_mohm|2|/0.030/0.043|1000|VGS 10 V, ID 12 A, TJ 125 C
rds_on_175C_mohm|2|/0.040/0.051|1000|VGS 10 V, ID 12 A, TJ 175 C
rds_on_4V5_mohm|2|/0.035/0.047|1000|VGS 4.5 V, ID 9 A, TJ 25 C
gfs_S|2|/12/|1|VDS 15 V, ID 7 A
ciss_pF|2|/1565/1875|1|VDS 20 V, VGS 0 V, f 1 MHz
coss_pF|2|/245/295|1|VDS 20 V, VGS 0 V, f 1 MHz
crss_pF|2|/170/205|1|VDS 20 V, VGS 0 V, f 1 MHz
qg_nC|2|/17.7/21.2|1|VDS 20 V, ID 9.3 A, VGS 4.5 V
qgs_nC|2|/5.6/6.6|1|VDS 20 V, ID 9.3 A, VGS 4.5 V
qgd_nC|2|/8.1/9.7|1|VDS 20 V, ID 9.3 A, VGS 4.5 V
rg_ohm|2|1.1/2.1/4.1|1|f 1 MHz
td_on_ns|2|/11/14|1|VDD 20 V, RL 14.2 ohm, ID 1.4 A, VGEN 10 V, Rg 1 ohm
tr_ns|2|/10/13|1|as td_on_ns
td_off_ns|2|/36.5/44|1|as td_on_ns
tf_ns|2|/10.2/13|1|as td_on_ns
is_A|1|//16|1|continuous body diode current, TC 25 C; package limited
ism_A|2|//64|1|pulsed body diode current
body_diode_vf_V|2|/0.8/1.1|1|VGS 0 V, IS 8.8 A'''),
'PMGD280UN':dict(maker='Nexperia',file='C135817',polarity='N',pkg_page=10,revision='Rev. 01 — 10 February 2004',strokes=.5,
 package=dict(name='SOT363 (SC-88)',body_mm=[2.,1.25,.95],pins={'1':'S1','2':'G1','3':'D2','4':'S2','5':'G2','6':'D1'},loc='pins from the p. 2 pinning table, body at the middle of the outline limits'),
 diode_t=(150,25),skip=dict(rds_v='The sheet draws RDS(on) against drain current for each gate voltage, not against gate voltage.'),
 figures=dict(rds_t=(7,4,'Fig 8. Normalized drain-source on-state resistance factor'),cap=(8,3,'Fig 11. Input, output and reverse transfer capacitances'),diode=(9,0,'Fig 12. Source (diode forward) current'),gate=(9,1,'Fig 13. Gate-source voltage as a function of gate charge')),
 ends={(8,300,480):(('log!',.1,100),('log!',1,100))},
 notes=['Two transistors in one package: every value is for one of them conducting unless its condition says otherwise.'], temp_drive='the figure states no VGS or ID',
 rows='''vds_max_V|3|//20|1|TJ 25 to 150 C
vgs_max_V|3|//±8|1|DC
id_A|3|//0.87|1|continuous, solder point at 25 C, VGS 4.5 V, one transistor conducting
id_100C_A|3|//0.55|1|continuous, solder point at 100 C, VGS 4.5 V, one transistor conducting
idm_A|3|//1.75|1|pulse up to 10 us, solder point at 25 C
pd_W|3|//0.4|1|solder point at 25 C
tj_max_C|3|-55//150|1|junction temperature
theta_js_K_W|5|//300|1|junction to solder point
bvdss_V|6|20//|1|VGS 0 V, ID 1 uA, TJ 25 C
vgs_th_V|6|0.45/0.7/1|1|VDS = VGS, ID 0.25 mA, TJ 25 C
idss_uA|6|//1|1|VDS 20 V, VGS 0 V, TJ 25 C
idss_150C_uA|6|//100|1|VDS 20 V, VGS 0 V, TJ 150 C
igss_nA|6|/10/100|1|VGS ±8 V, VDS 0 V
rds_on_mohm|6|/280/340|1|VGS 4.5 V, ID 0.2 A, TJ 25 C
rds_on_150C_mohm|6|/448/544|1|VGS 4.5 V, ID 0.2 A, TJ 150 C
rds_on_2V5_mohm|6|/360/430|1|VGS 2.5 V, ID 0.1 A, TJ 25 C
rds_on_1V8_mohm|6|/460/660|1|VGS 1.8 V, ID 0.075 A, TJ 25 C
ciss_pF|6|/45/|1|VDS 20 V, VGS 0 V, f 1 MHz
coss_pF|6|/11/|1|VDS 20 V, VGS 0 V, f 1 MHz
crss_pF|6|/7/|1|VDS 20 V, VGS 0 V, f 1 MHz
qg_nC|6|/0.89/|1|VDS 10 V, ID 1 A, VGS 4.5 V
qgs_nC|6|/0.13/|1|VDS 10 V, ID 1 A, VGS 4.5 V
qgd_nC|6|/0.18/|1|VDS 10 V, ID 1 A, VGS 4.5 V
td_on_ns|6|/4.5/|1|VDD 10 V, RL 10 ohm, ID 1 A, VGS 4.5 V, RG 6 ohm
tr_ns|6|/10/|1|as td_on_ns
td_off_ns|6|/18.5/|1|as td_on_ns
tf_ns|6|/5/|1|as td_on_ns
is_A|3|//0.34|1|continuous body diode current, solder point at 25 C
ism_A|3|//0.69|1|pulsed body diode current, up to 10 us
body_diode_vf_V|6|/0.83/1.2|1|VGS 0 V, IS 0.3 A'''),
'SSM6N58NU,LF':dict(maker='Toshiba',file='C262142',polarity='N',pkg_page=8,revision='2021-09-17',raster=True,
 package=dict(name='UDFN6 (2 x 2 mm, 0.65 mm pitch, two drain pads)',body_mm=[2.,2.,.75],pins={'1':'S1','2':'G1','3':'D2','4':'S2','5':'G2','6':'D1','7':'D1 (pad)','8':'D2 (pad)'},loc='pins from p. 1 and the p. 4 pin condition drawing, body from the p. 8 outline; the sheet numbers the leads only, 7 and 8 are given here to the pads'),
 notes=['Two transistors in one package: every value is for one of them unless its condition says otherwise.'],
 rows='''vds_max_V|2|//30|1|TA 25 C
vgs_max_V|2|//± 12|1|TA 25 C
id_A|2|//4|1|continuous, TA 25 C
idm_A|2|//10|1|pulse up to 10 ms, duty up to 1 %
pd_W|2|//1|1|both transistors, FR-4 board 25.4 x 25.4 x 1.6 mm, 645 mm2 Cu
pd_10s_W|2|//2|1|the same board, t up to 10 s
tj_max_C|2|//150|1|channel temperature
bvdss_V|3|30//|1|VGS 0 V, ID 1 mA
idss_uA|3|//1|1|VDS 24 V, VGS 0 V
igss_nA|3|//10|1000|VGS ±10 V, VDS 0 V
vgs_th_V|3|0.4//1.0|1|VDS 3 V, ID 1 mA
gfs_S|3|/5.2/|1|VDS 3 V, ID 1.0 A
rds_on_mohm|3|/67/84|1|VGS 4.5 V, ID 2.0 A, TA 25 C
rds_on_2V5_mohm|3|/84/117|1|VGS 2.5 V, ID 1.0 A, TA 25 C
rds_on_1V8_mohm|3|/112/180|1|VGS 1.8 V, ID 0.5 A, TA 25 C
ciss_pF|3|/129/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|3|/34/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|3|/13/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|3|/1.8/|1|VDS 15 V, ID 4 A, VGS 4.5 V
qgs_nC|3|/0.3/|1|VDS 15 V, ID 4 A, VGS 4.5 V
qgd_nC|3|/0.8/|1|VDS 15 V, ID 4 A, VGS 4.5 V
t_on_ns|3|/26/|1|VDD 15 V, ID 0.5 A, VGS 0 to 2.5 V, RG 4.7 ohm
t_off_ns|3|/9/|1|as t_on_ns
body_diode_vf_V|4|/0.86/1.2|1|VGS 0 V, IS 4.0 A'''),
'Si2319CDS-T1-GE3':dict(maker='Vishay',file='si2319cd',address='66709/si2319cd.pdf',polarity='P',package=SOT23_VISHAY,pkg_page=8,revision='S10-1286-Rev. A, 31-May-10, document 66709',
 vgs_current='ID 3.1 A',diode_t=(150,25), temp='10/3.1 4.5/2.6',
 gate_at='VDS 20 V, ID 3.1 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//40|1|TA 25 C
vgs_max_V|1|//± 20|1|TA 25 C
id_A|1|//3.1|1|continuous, TA 25 C, 1 in2 FR-4, t = 5 s
id_70C_A|1|//2.5|1|continuous, TA 70 C, 1 in2 FR-4, t = 5 s
id_tc_A|1|//4.4|1|continuous, TC 25 C
idm_A|1|//20|1|pulsed
pd_W|1|//1.25|1|TA 25 C, 1 in2 FR-4, t = 5 s
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_5s_K_W|1|/75/100|1|1 in2 FR-4, 5 s
theta_ja_K_W|1|//166|1|1 in2 FR-4, steady state (note d)
theta_jf_K_W|1|/40/50|1|junction to foot (drain), steady state
bvdss_V|2|40//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 40 V, VGS 0 V
idss_55C_uA|2|//5|1|VDS 40 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|1.2//2.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.064/0.077|1000|VGS 10 V, ID 3.1 A, TJ 25 C
rds_on_4V5_mohm|2|/0.090/0.108|1000|VGS 4.5 V, ID 2.6 A, TJ 25 C
gfs_S|2|/10/|1|VDS 15 V, ID 3.1 A
ciss_pF|2|/595/|1|VDS 20 V, VGS 0 V, f 1 MHz
coss_pF|2|/76/|1|VDS 20 V, VGS 0 V, f 1 MHz
crss_pF|2|/61/|1|VDS 20 V, VGS 0 V, f 1 MHz
qg_nC|2|/13.6/21|1|VDS 20 V, ID 3.1 A, VGS 10 V
qg_4V5_nC|2|/7/11|1|VDS 20 V, ID 3.1 A, VGS 4.5 V
qgs_nC|2|/2.5/|1|VDS 20 V, ID 3.1 A, VGS 4.5 V
qgd_nC|2|/3.2/|1|VDS 20 V, ID 3.1 A, VGS 4.5 V
rg_ohm|2|0.8/4.3/8.6|1|f 1 MHz
td_on_ns|2|/8/16|1|VDD 20 V, RL 8 ohm, ID 2.5 A, VGEN 10 V, Rg 1 ohm
tr_ns|2|/9/18|1|as td_on_ns
td_off_ns|2|/20/30|1|as td_on_ns
tf_ns|2|/8/16|1|as td_on_ns
is_A|2|//2.1|1|continuous body diode current, TC 25 C
ism_A|2|//20|1|pulsed body diode current
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 2.5 A
trr_ns|2|/17/26|1|IF 2.5 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/9/18|1|IF 2.5 A, di/dt 100 A/us, TJ 25 C'''),
'Si2301CDS-T1-GE3':dict(maker='Vishay',file='si2301cds',address='68741/si2301cd.pdf',polarity='P',package=SOT23_VISHAY,pkg_page=7,revision='S10-2430-Rev. C, 25-Oct-10, document 68741',
 vgs_current='ID 2.8 A',diode_t=(150,25,-50), temp='1.8/2.8 4.5/2.8',
 gate_at='VDS 10 V, ID 3 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//2.3|1|continuous, TA 25 C, 1 in2 FR-4, t = 5 s
id_70C_A|1|//1.8|1|continuous, TA 70 C, 1 in2 FR-4, t = 5 s
id_tc_A|1|//3.1|1|continuous, TC 25 C
idm_A|1|//10|1|pulsed
pd_W|1|//0.86|1|TA 25 C, 1 in2 FR-4, t = 5 s
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_5s_K_W|1|/120/145|1|1 in2 FR-4, 5 s
theta_ja_K_W|1|//175|1|1 in2 FR-4, steady state (note d)
theta_jf_K_W|1|/62/78|1|junction to foot (drain), steady state
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 20 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 20 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4//1|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.090/0.112|1000|VGS 4.5 V, ID 2.8 A, TJ 25 C
rds_on_2V5_mohm|2|/0.110/0.142|1000|VGS 2.5 V, ID 2.0 A, TJ 25 C
gfs_S|2|/9.5/|1|VDS 5 V, ID 2.8 A
ciss_pF|2|/405/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/75/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/55/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|2|/5.5/10|1|VDS 10 V, ID 3 A, VGS 4.5 V
qg_2V5_nC|2|/3.3/6|1|VDS 10 V, ID 3 A, VGS 2.5 V
qgs_nC|2|/0.7/|1|VDS 10 V, ID 3 A, VGS 2.5 V
qgd_nC|2|/1.3/|1|VDS 10 V, ID 3 A, VGS 2.5 V
rg_ohm|2|/6.0/|1|f 1 MHz
td_on_ns|2|/11/20|1|VDD 10 V, RL 10 ohm, ID 1 A, VGEN 4.5 V, Rg 1 ohm
tr_ns|2|/35/60|1|as td_on_ns
td_off_ns|2|/30/50|1|as td_on_ns
tf_ns|2|/10/20|1|as td_on_ns
is_A|2|//1.3|1|continuous body diode current, TC 25 C
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 0.7 A
trr_ns|2|/30/50|1|IF 3.0 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/25/50|1|IF 3.0 A, di/dt 100 A/us, TJ 25 C'''),
'Si2302DDS-T1-GE3':dict(maker='Vishay',file='si2302dds',address='63653/si2302dds.pdf',polarity='N',package=SOT23_VISHAY,pkg_page=7,revision='S11-2528-Rev. A, 26-Dec-11, document 63653',
 vgs_current=None,diode_t=(150,25,-55), temp='2.5/3.1 4.5/3.6',
 gate_at='VDS 10 V, ID 3.6 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//2.6|1|continuous, TA 25 C, 1 in2 FR-4, steady state (2.9 A for 5 s)
id_70C_A|1|//2.1|1|continuous, TA 70 C, steady state
idm_A|1|//10|1|pulsed, 300 us
pd_W|1|//0.71|1|TA 25 C, 1 in2 FR-4, steady state
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_5s_K_W|1|/120/145|1|1 in2 FR-4, 5 s
theta_ja_K_W|1|/140/175|1|1 in2 FR-4, steady state
theta_jf_K_W|1|/62/78|1|junction to foot (drain), steady state
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 20 V, VGS 0 V
idss_70C_uA|2|//75|1|VDS 20 V, VGS 0 V, TJ 70 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.40//0.85|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.045/0.057|1000|VGS 4.5 V, ID 3.6 A, TJ 25 C
rds_on_2V5_mohm|2|/0.056/0.075|1000|VGS 2.5 V, ID 3.1 A, TJ 25 C
gfs_S|2|/13/|1|VDS 5 V, ID 3.6 A
qg_nC|2|/3.5/5.5|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
qgs_nC|2|/0.6/|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
qgd_nC|2|/0.45/|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
rg_ohm|2|2/4/8|1|f 1 MHz
td_on_ns|2|/8/15|1|VDD 10 V, RL 2.78 ohm, ID 3.6 A, VGEN 4.5 V, Rg 1 ohm
tr_ns|2|/7/15|1|as td_on_ns
td_off_ns|2|/30/45|1|as td_on_ns
tf_ns|2|/7/15|1|as td_on_ns
is_A|1|//0.6|1|continuous body diode current, steady state
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 0.95 A
trr_ns|2|/8.5/15|1|IF 3.6 A, di/dt 100 A/us
qrr_nC|2|/2/4|1|IF 3.6 A, di/dt 100 A/us'''),
'Si2323DS-T1-GE3':dict(maker='Vishay',file='si2323ds',address='72024/si2323ds.pdf',polarity='P',package=SOT23_VISHAY,pkg_page=7,revision='S09-0133-Rev. D, 02-Feb-09, document 72024',rules=True,
 temp_drive='VGS 4.5 V, ID 4.7 A',vgs_current=None,diode_t=(150,25),skip=dict(rds_v='The figure shows two drain currents (2 A and 4.7 A) at 25 C that merge above VGS 2 V; not digitized.'),
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//3.7|1|continuous, TA 25 C, 1 in2 FR-4, steady state (4.7 A for 5 s)
id_70C_A|1|//2.9|1|continuous, TA 70 C, steady state
idm_A|1|//20|1|pulsed
pd_W|1|//0.75|1|TA 25 C, 1 in2 FR-4, steady state
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_5s_K_W|1|/75/100|1|1 in2 FR-4, 5 s
theta_ja_K_W|1|/120/166|1|1 in2 FR-4, steady state
theta_jf_K_W|1|/40/50|1|junction to foot (drain), steady state
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 16 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.40//1.0|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.031/0.039|1000|VGS 4.5 V, ID 4.7 A, TJ 25 C
rds_on_2V5_mohm|2|/0.041/0.052|1000|VGS 2.5 V, ID 4.1 A, TJ 25 C
rds_on_1V8_mohm|2|/0.054/0.068|1000|VGS 1.8 V, ID 2.0 A, TJ 25 C
gfs_S|2|/16/|1|VDS 5 V, ID 4.7 A
qg_nC|2|/12.5/19|1|VDS 10 V, ID 4.7 A, VGS 4.5 V
qgs_nC|2|/1.7/|1|VDS 10 V, ID 4.7 A, VGS 4.5 V
qgd_nC|2|/3.3/|1|VDS 10 V, ID 4.7 A, VGS 4.5 V
ciss_pF|2|/1020/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/191/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/140/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/25/40|1|VDD 10 V, RL 10 ohm, ID 1.0 A, VGEN 4.5 V, RG 6 ohm
tr_ns|2|/43/65|1|as td_on_ns
td_off_ns|2|/71/110|1|as td_on_ns
tf_ns|2|/48/75|1|as td_on_ns
is_A|1|//0.6|1|continuous body diode current, steady state
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 1.0 A'''),
'Si1308EDL-T1-GE3':dict(maker='Vishay',file='si1308edl',address='63399/si1308edl.pdf',polarity='N',package=SC70_VISHAY,pkg_page=10,revision='S14-1997-Rev. C, 06-Oct-14, document 63399',
 vgs_current='ID 1.5 A',diode_t=(150,25),skip=dict(cap='The sheet prints no capacitance figure, only the values at VDS 15 V.'), temp='10/1.5&4.5/1.5',
 gate_at='VDS 15 V, ID 1.4 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//±12|1|TA 25 C
id_A|1|//1.5|1|continuous, TA 25 C, 1 in2 FR-4, t = 10 s
id_70C_A|1|//1.2|1|continuous, TA 70 C, 1 in2 FR-4, t = 10 s
id_tc_A|1|//1.4|1|continuous, TC 25 C
idm_A|1|//6|1|pulsed, 300 us
pd_W|1|//0.4|1|TA 25 C, 1 in2 FR-4, t = 10 s
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_10s_K_W|1|/250/300|1|1 in2 FR-4, t up to 10 s
theta_ja_K_W|1|//360|1|1 in2 FR-4, steady state (note d)
theta_jf_K_W|1|/225/270|1|junction to foot (drain), steady state
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 30 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 30 V, VGS 0 V, TJ 55 C
igss_uA|2|//20|1|VGS 12 V, VDS 0 V; 1 uA at VGS 4.5 V (gate ESD protection)
vgs_th_V|2|0.6//1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.120/0.144|1000|VGS 4.5 V, ID 1 A, TJ 25 C
rds_on_10V_mohm|2|/0.110/0.132|1000|VGS 10 V, ID 1.4 A, TJ 25 C
rds_on_2V5_mohm|2|/0.142/0.185|1000|VGS 2.5 V, ID 0.5 A, TJ 25 C
gfs_S|2|/5/|1|VDS 10 V, ID 1.4 A
ciss_pF|2|/105/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/23/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/11/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|2|/1.4/2.1|1|VDS 15 V, ID 1.4 A, VGS 4.5 V
qg_10V_nC|2|/2.7/4.1|1|VDS 15 V, ID 1.4 A, VGS 10 V
qgs_nC|2|/0.3/|1|VDS 15 V, ID 1.4 A, VGS 4.5 V
qgd_nC|2|/0.5/|1|VDS 15 V, ID 1.4 A, VGS 4.5 V
rg_ohm|2|1.4/7/14|1|f 1 MHz
td_on_ns|2|/8/16|1|VDD 15 V, RL 13.6 ohm, ID 1.1 A, VGEN 4.5 V, Rg 1 ohm
tr_ns|2|/13/20|1|as td_on_ns
td_off_ns|2|/15/23|1|as td_on_ns
tf_ns|2|/6/12|1|as td_on_ns
is_A|2|//0.4|1|continuous body diode current, TC 25 C
body_diode_vf_V|2|/0.8/1.2|1|IS 1.1 A
trr_ns|2|/8/16|1|IF 1.1 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/3/6|1|IF 1.1 A, di/dt 100 A/us, TJ 25 C'''),
'IRLML0030TRPBF':dict(maker='Infineon',file='irlml0030',polarity='N',package=MICRO3,pkg_page=8,revision='PD - 96278B, 02/29/12',
 temp_drive='VGS 10 V, ID 5.2 A',vgs_current=None,diode_t=(150,25),
 skip=dict(gate='The gate-charge curves are not stroked paths in this PDF; the table values hold.',rds_v='The RDS(on) against VGS figure (Fig 12) has no readable grid in this PDF.'),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),
  diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage')),
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//±20|1|TA 25 C
id_A|1|//5.3|1|continuous, TA 25 C, VGS 10 V
id_70C_A|1|//4.3|1|continuous, TA 70 C, VGS 10 V
idm_A|1|//21|1|pulsed
pd_W|1|//1.3|1|TA 25 C; derate 0.01 W/C
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|//100|1|junction to ambient, steady state, board of note e
theta_ja_10s_K_W|1|//99|1|junction to ambient, t below 10 s, board of note f
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 24 V, VGS 0 V
idss_125C_uA|2|//150|1|VDS 24 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 20 V
vgs_th_V|2|1.3/1.7/2.3|1|VDS = VGS, ID 25 uA
rds_on_mohm|2|/33/40|1|VGS 4.5 V, ID 4.2 A, TJ 25 C
rds_on_10V_mohm|2|/22/27|1|VGS 10 V, ID 5.2 A, TJ 25 C
gfs_S|2|9.5//|1|VDS 10 V, ID 5.2 A
rg_ohm|2|/2.3/|1|internal gate resistance
qg_nC|2|/2.6/|1|VDS 15 V, ID 5.2 A, VGS 4.5 V
qgs_nC|2|/0.8/|1|VDS 15 V, ID 5.2 A, VGS 4.5 V
qgd_nC|2|/1.1/|1|VDS 15 V, ID 5.2 A, VGS 4.5 V
td_on_ns|2|/5.2/|1|VDD 15 V, ID 1.0 A, RG 6.8 ohm, VGS 4.5 V
tr_ns|2|/4.4/|1|as td_on_ns
td_off_ns|2|/7.4/|1|as td_on_ns
tf_ns|2|/4.4/|1|as td_on_ns
ciss_pF|2|/382/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/84/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/39/|1|VDS 15 V, VGS 0 V, f 1 MHz
is_A|2|//1.6|1|continuous body diode current
body_diode_vf_V|2|//1.0|1|VGS 0 V, IS 1.6 A, TJ 25 C
trr_ns|2|/11/17|1|VR 15 V, IF 1.6 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/4.0/6.0|1|VR 15 V, IF 1.6 A, di/dt 100 A/us, TJ 25 C'''),
'IRLML6244TRPBF':dict(maker='Infineon',file='irlml6244',polarity='N',package=MICRO3,pkg_page=8,revision='PD - 97535A, 03/09/12',
 temp_drive='VGS 4.5 V, ID 6.3 A',vgs_current=None,diode_t=(150,25),
 skip=dict(gate='The gate-charge curves are not stroked paths in this PDF; the table values hold.',rds_v='The RDS(on) against VGS figure (Fig 12) has no readable grid in this PDF.'),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),
  diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage')),
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±12|1|TA 25 C
id_A|1|//6.3|1|continuous, TA 25 C
id_70C_A|1|//5.1|1|continuous, TA 70 C
idm_A|1|//32|1|pulsed
pd_W|1|//1.3|1|TA 25 C; derate 0.01 W/C
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|//100|1|junction to ambient, steady state, board of note e
theta_ja_10s_K_W|1|//99|1|junction to ambient, t below 10 s, board of note f
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 16 V, VGS 0 V
idss_125C_uA|2|//150|1|VDS 16 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 12 V
vgs_th_V|2|0.5/0.9/1.1|1|VDS = VGS, ID 10 uA
rds_on_mohm|2|/16.0/21.0|1|VGS 4.5 V, ID 6.3 A, TJ 25 C
rds_on_2V5_mohm|2|/22.0/27.0|1|VGS 2.5 V, ID 5.1 A, TJ 25 C
gfs_S|2|17//|1|VDS 10 V, ID 6.3 A
rg_ohm|2|/1.7/|1|internal gate resistance
qg_nC|2|/8.9/|1|VDS 10 V, ID 6.3 A, VGS 4.5 V
qgs_nC|2|/0.68/|1|VDS 10 V, ID 6.3 A, VGS 4.5 V
qgd_nC|2|/4.4/|1|VDS 10 V, ID 6.3 A, VGS 4.5 V
td_on_ns|2|/4.9/|1|VDD 10 V, ID 1.0 A, RG 6.8 ohm, VGS 4.5 V
tr_ns|2|/7.5/|1|as td_on_ns
td_off_ns|2|/19/|1|as td_on_ns
tf_ns|2|/12/|1|as td_on_ns
ciss_pF|2|/700/|1|VDS 16 V, VGS 0 V, f 1 MHz
coss_pF|2|/140/|1|VDS 16 V, VGS 0 V, f 1 MHz
crss_pF|2|/98/|1|VDS 16 V, VGS 0 V, f 1 MHz
is_A|2|//1.3|1|continuous body diode current
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 6.3 A, TJ 25 C
trr_ns|2|/12/18|1|VR 15 V, IF 1.3 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/5.1/7.7|1|VR 15 V, IF 1.3 A, di/dt 100 A/us, TJ 25 C'''),
'IRLML2244TRPBF':dict(maker='Infineon',file='irlml2244',polarity='P',rds_t_at_25=1.05,package=MICRO3,pkg_page=8,revision='PD - 97631, 1/24/11',
 temp_drive='VGS 4.5 V, ID 4.3 A',vgs_current=None,diode_t=(150,25),
 skip=dict(gate='The gate-charge curves are not stroked paths in this PDF; the table values hold.',rds_v='The RDS(on) against VGS figure (Fig 12) has no readable grid in this PDF.'),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),
  diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage')),
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±12|1|TA 25 C
id_A|1|//4.3|1|continuous, TA 25 C, VGS 4.5 V
id_70C_A|1|//3.4|1|continuous, TA 70 C, VGS 4.5 V
idm_A|1|//18|1|pulsed
pd_W|1|//1.3|1|TA 25 C; derate 0.01 W/C
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|//100|1|junction to ambient, steady state, board of note e
theta_ja_10s_K_W|1|//99|1|junction to ambient, t below 10 s, board of note f
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
idss_125C_uA|2|//150|1|VDS 16 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 12 V
vgs_th_V|2|0.4//1.1|1|VDS = VGS, ID 10 uA
rds_on_mohm|2|/42/54|1|VGS 4.5 V, ID 4.3 A, TJ 25 C
rds_on_2V5_mohm|2|/71/95|1|VGS 2.5 V, ID 3.4 A, TJ 25 C
gfs_S|2|6.5//|1|VDS 10 V, ID 4.3 A
rg_ohm|2|/8.9/|1|internal gate resistance
qg_nC|2|/6.9/|1|VDS 10 V, ID 4.3 A, VGS 4.5 V
qgs_nC|2|/1.0/|1|VDS 10 V, ID 4.3 A, VGS 4.5 V
qgd_nC|2|/2.9/|1|VDS 10 V, ID 4.3 A, VGS 4.5 V
td_on_ns|2|/7.0/|1|VDD 10 V, ID 1 A, RG 6.8 ohm, VGS 4.5 V
tr_ns|2|/12/|1|as td_on_ns
td_off_ns|2|/34/|1|as td_on_ns
tf_ns|2|/25/|1|as td_on_ns
ciss_pF|2|/570/|1|VDS 16 V, VGS 0 V, f 1 kHz as printed
coss_pF|2|/160/|1|VDS 16 V, VGS 0 V, f 1 kHz as printed
crss_pF|2|/110/|1|VDS 16 V, VGS 0 V, f 1 kHz as printed
is_A|2|//1.3|1|continuous body diode current
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 4.3 A, TJ 25 C
trr_ns|2|/21/32|1|VR 16 V, IF 4.3 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/9.0/14|1|VR 16 V, IF 4.3 A, di/dt 100 A/us, TJ 25 C'''),
'IRF540NPBF':dict(maker='Infineon',file='irf540n',polarity='N',package=TO220,pkg_page=8,leads='GDS',revision='Rev. 2.1, 2026-07-24',gap_why={'qoss_nC':'No Coss curve to integrate (bitmap figure).'},raster=True,
 notes=['RDS(on), gate charge and body-diode voltage have maxima only in the table and the figures are bitmaps, so a loss computed from this record is a worst case, not a typical one.'],
 rows='''vds_max_V|2|//100|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
vgs_max_V|1|//±20|1|TC 25 C
id_A|1|//33|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//23|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//110|1|pulsed
pd_W|1|//130|1|TC 25 C; derate 0.87 W/C
eas_J|2|//185|0.001|IAS 16 A, L 1.5 mH, starting TJ 25 C
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//1.15|1|junction to case
theta_cs_K_W|1|/0.50/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|100//|1|VGS 0 V, ID 250 uA
idss_uA|2|//25|1|VDS 100 V, VGS 0 V
idss_150C_uA|2|//250|1|VDS 80 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 20 V
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|//44|1|VGS 10 V, ID 16 A, TJ 25 C
gfs_S|2|21//|1|VDS 50 V, ID 16 A
qg_nC|2|//71|1|VDS 80 V, ID 16 A, VGS 10 V
qgs_nC|2|//14|1|VDS 80 V, ID 16 A, VGS 10 V
qgd_nC|2|//21|1|VDS 80 V, ID 16 A, VGS 10 V
td_on_ns|2|/11/|1|VDD 50 V, ID 16 A, RG 5.1 ohm, VGS 10 V
tr_ns|2|/35/|1|as td_on_ns
td_off_ns|2|/39/|1|as td_on_ns
tf_ns|2|/35/|1|as td_on_ns
ld_nH|2|/4.5/|1|internal drain inductance, between lead 6 mm from package and die
ls_nH|2|/7.5/|1|internal source inductance, between lead 6 mm from package and die
ciss_pF|2|/1960/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/250/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/40/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//33|1|continuous body diode current
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 16 A, TJ 25 C
trr_ns|2|/115/170|1|IF 16 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/505/760|1|IF 16 A, di/dt 100 A/us, TJ 25 C'''),
'IRLZ44NPBF':dict(maker='Infineon',file='irlz44n',polarity='N',package=TO220,pkg_page=8,leads='GDS',revision='Rev. 2.1, 2026-08-12',raster=True,
 notes=['RDS(on), gate charge and body-diode voltage have maxima only in the table and the figures are bitmaps, so a loss computed from this record is a worst case, not a typical one.'],
 rows='''vds_max_V|2|//55|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
id_A|1|//47|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//33|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//160|1|pulsed
pd_W|1|//110|1|TC 25 C
vgs_max_V|1|//±16|1|TJ 25 C
eas_J|1|//210|.001|single pulse
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//1.4|1|junction to case
theta_cs_K_W|1|/0.50/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|55//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//0.022|1000|VGS 10 V, ID 25 A, TJ 25 C
rds_on_5V_mohm|2|//0.025|1000|VGS 5 V, ID 25 A, TJ 25 C
rds_on_4V_mohm|2|//0.035|1000|VGS 4 V, ID 21 A, TJ 25 C
vgs_th_V|2|1.0//2.0|1|VDS = VGS, ID 250 uA
gfs_S|2|21//|1|VDS 25 V, ID 25 A
idss_uA|2|//25|1|VDS 55 V, VGS 0 V
idss_150C_uA|2|//250|1|VDS 44 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 16 V
qg_nC|2|//48|1|VDS 44 V, ID 25 A, VGS 5.0 V
qgs_nC|2|//8.6|1|VDS 44 V, ID 25 A, VGS 5.0 V
qgd_nC|2|//25|1|VDS 44 V, ID 25 A, VGS 5.0 V
td_on_ns|2|/11/|1|VDD 28 V, ID 25 A, RG 3.4 ohm, RD 1.1 ohm, VGS 5.0 V
tr_ns|2|/84/|1|as td_on_ns
td_off_ns|2|/26/|1|as td_on_ns
tf_ns|2|/15/|1|as td_on_ns
ld_nH|2|/4.5/|1|internal drain inductance, between lead 6 mm from package and die
ls_nH|2|/7.5/|1|internal source inductance, between lead 6 mm from package and die
ciss_pF|2|/1700/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/400/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/150/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//47|1|continuous body diode current
ism_A|2|//160|1|pulsed body diode current
body_diode_vf_V|2|//1.3|1|VGS 0 V, IS 25 A, TJ 25 C
trr_ns|2|/80/120|1|IF 25 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/210/320|1|IF 25 A, di/dt 100 A/us, TJ 25 C'''),
'IRFZ44NPBF':dict(maker='Infineon',file='irfz44n',polarity='N',package=TO220,pkg_page=8,leads='GDS',revision='Rev. 2.1, 2026-08-11',raster=True,
 notes=['RDS(on), gate charge and body-diode voltage have maxima only in the table and the figures are bitmaps, so a loss computed from this record is a worst case, not a typical one.'],
 rows='''vds_max_V|2|//55|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
id_A|1|//49|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//35|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//160|1|pulsed
pd_W|1|//94|1|TC 25 C
vgs_max_V|1|//±20|1|TJ 25 C
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//1.5|1|junction to case
theta_cs_K_W|1|/0.50/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|55//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//17.5|1|VGS 10 V, ID 25 A, TJ 25 C
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
gfs_S|2|19//|1|VDS 25 V, ID 25 A
idss_uA|2|//25|1|VDS 55 V, VGS 0 V
idss_150C_uA|2|//250|1|VDS 44 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 20 V
qg_nC|2|//63|1|VDS 44 V, ID 25 A, VGS 10 V
qgs_nC|2|//14|1|VDS 44 V, ID 25 A, VGS 10 V
qgd_nC|2|//23|1|VDS 44 V, ID 25 A, VGS 10 V
td_on_ns|2|/12/|1|VDD 28 V, ID 25 A, RG 12 ohm, VGS 10 V
tr_ns|2|/60/|1|as td_on_ns
td_off_ns|2|/44/|1|as td_on_ns
tf_ns|2|/45/|1|as td_on_ns
ld_nH|2|/4.5/|1|internal drain inductance, between lead 6 mm from package and die
ls_nH|2|/7.5/|1|internal source inductance, between lead 6 mm from package and die
ciss_pF|2|/1470/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/360/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/88/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//49|1|continuous body diode current
ism_A|2|//160|1|pulsed body diode current
body_diode_vf_V|2|//1.3|1|VGS 0 V, IS 25 A, TJ 25 C
trr_ns|2|/63/95|1|IF 25 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/170/260|1|IF 25 A, di/dt 100 A/us, TJ 25 C
eas_J|2|//150|0.001|single pulse, IAS 25 A, L 0.47 mH, starting TJ 25 C; the sheet prints 530 mJ as the typical value of the die'''),
'IRF4905PBF':dict(maker='Infineon',file='irf4905',polarity='P',package=TO220,pkg_page=8,leads='GDS',revision='Rev. 2.2, 2026-07-23',notes=['RDS(on), gate charge and body-diode voltage have maxima only in the table and the figures could not be read, so a loss computed from this record is a worst case, not a typical one.'],raster='The axes of these figures could not be read from the text layer.',
 rows='''vds_max_V|2|//55|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
id_A|1|//74|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//52|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//260|1|pulsed
pd_W|1|//200|1|TC 25 C
vgs_max_V|1|//±20|1|TJ 25 C
eas_J|1|//930|.001|single pulse
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//0.75|1|junction to case
theta_cs_K_W|1|/0.50/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|55//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//0.02|1000|VGS 10 V, ID 38 A, TJ 25 C
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
gfs_S|2|21//|1|VDS 25 V, ID 38 A
idss_uA|2|//25|1|VDS 55 V, VGS 0 V
idss_150C_uA|2|//250|1|VDS 44 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 20 V
qg_nC|2|//180|1|VDS 44 V, ID 38 A, VGS 10 V
qgs_nC|2|//32|1|VDS 44 V, ID 38 A, VGS 10 V
qgd_nC|2|//86|1|VDS 44 V, ID 38 A, VGS 10 V
td_on_ns|2|/18/|1|VDD 28 V, ID 38 A, RG 2.5 ohm, RD 0.72 ohm
tr_ns|2|/99/|1|as td_on_ns
td_off_ns|2|/61/|1|as td_on_ns
tf_ns|2|/96/|1|as td_on_ns
ld_nH|2|/4.5/|1|internal drain inductance, between lead 6 mm from package and die
ls_nH|2|/7.5/|1|internal source inductance, between lead 6 mm from package and die
ciss_pF|2|/3400/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/1400/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/640/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//74|1|continuous body diode current
ism_A|2|//260|1|pulsed body diode current
body_diode_vf_V|2|//1.6|1|VGS 0 V, IS 38 A, TJ 25 C
trr_ns|2|/89/130|1|IF 38 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/230/350|1|IF 38 A, di/dt 100 A/us, TJ 25 C'''),
'IRF9540NPBF':dict(maker='Infineon',file='irf9540n',polarity='P',package=TO220,pkg_page=8,leads='GDS',revision='Rev. 2.1, 2026-07-17',raster=True,
 notes=['RDS(on), gate charge and body-diode voltage have maxima only in the table and the figures are bitmaps, so a loss computed from this record is a worst case, not a typical one.'],
 rows='''vds_max_V|2|//100|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
id_A|1|//23|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//16|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//76|1|pulsed
pd_W|1|//140|1|TC 25 C
vgs_max_V|1|//±20|1|TJ 25 C
eas_J|1|//430|.001|single pulse
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//1.1|1|junction to case
theta_cs_K_W|1|/0.50/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|100//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//0.117|1000|VGS 10 V, ID 11 A, TJ 25 C
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
gfs_S|2|5.3//|1|VDS 50 V, ID 11 A
idss_uA|2|//25|1|VDS 100 V, VGS 0 V
idss_150C_uA|2|//250|1|VDS 80 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 20 V
qg_nC|2|//97|1|VDS 80 V, ID 11 A, VGS 10 V
qgs_nC|2|//15|1|VDS 80 V, ID 11 A, VGS 10 V
qgd_nC|2|//51|1|VDS 80 V, ID 11 A, VGS 10 V
td_on_ns|2|/15/|1|VDD 50 V, ID 11 A, RG 5.1 ohm, RD 4.2 ohm
tr_ns|2|/67/|1|as td_on_ns
td_off_ns|2|/51/|1|as td_on_ns
tf_ns|2|/51/|1|as td_on_ns
ld_nH|2|/4.5/|1|internal drain inductance, between lead 6 mm from package and die
ls_nH|2|/7.5/|1|internal source inductance, between lead 6 mm from package and die
ciss_pF|2|/1300/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/400/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/240/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//23|1|continuous body diode current
ism_A|2|//76|1|pulsed body diode current
body_diode_vf_V|2|//1.6|1|VGS 0 V, IS 11 A, TJ 25 C
trr_ns|2|/150/220|1|IF 11 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/830/1200|1|IF 11 A, di/dt 100 A/us, TJ 25 C'''),
'IRF3205PBF':dict(maker='Infineon',file='irf3205',polarity='N',package=TO220,pkg_page=8,leads='GDS',revision='Rev. 2.1, 2026-07-21',raster=True,
 notes=['RDS(on), gate charge and body-diode voltage have maxima only in the table and the figures are bitmaps, so a loss computed from this record is a worst case, not a typical one.'],
 rows='''vds_max_V|2|//55|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
idm_A|1|//390|1|pulsed
pd_W|1|//200|1|TC 25 C
vgs_max_V|1|//±20|1|TJ 25 C
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//0.75|1|junction to case
theta_cs_K_W|1|/0.50/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|55//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//8.0|1|VGS 10 V, ID 62 A, TJ 25 C
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
gfs_S|2|44//|1|VDS 25 V, ID 62 A
idss_uA|2|//25|1|VDS 55 V, VGS 0 V
idss_150C_uA|2|//250|1|VDS 44 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 20 V
qg_nC|2|//146|1|VDS 44 V, ID 62 A, VGS 10 V
qgs_nC|2|//35|1|VDS 44 V, ID 62 A, VGS 10 V
qgd_nC|2|//54|1|VDS 44 V, ID 62 A, VGS 10 V
td_on_ns|2|/14/|1|VDD 28 V, ID 62 A, RG 4.5 ohm, VGS 10 V
tr_ns|2|/101/|1|as td_on_ns
td_off_ns|2|/50/|1|as td_on_ns
tf_ns|2|/65/|1|as td_on_ns
ld_nH|2|/4.5/|1|internal drain inductance, between lead 6 mm from package and die
ls_nH|2|/7.5/|1|internal source inductance, between lead 6 mm from package and die
ciss_pF|2|/3247/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/781/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/211/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//110|1|continuous body diode current
ism_A|2|//390|1|pulsed body diode current
body_diode_vf_V|2|//1.3|1|VGS 0 V, IS 62 A, TJ 25 C
trr_ns|2|/69/104|1|IF 62 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/143/215|1|IF 62 A, di/dt 100 A/us, TJ 25 C
id_A|1|//110|1|continuous, TC 25 C, VGS 10 V; calculated from TJ 175 C
id_100C_A|1|//80|1|continuous, TC 100 C, VGS 10 V
eas_J|2|//264|0.001|single pulse, IAS 62 A, L 138 uH, starting TJ 25 C; the sheet prints 1050 mJ as the typical value'''),
'IRLZ34NPBF':dict(maker='Infineon',file='irlz34n',polarity='N',package=TO220,pkg_page=8,leads='GDS',revision='Rev. 2.1, 2026-08-19',raster=True,
 notes=['RDS(on), gate charge and body-diode voltage have maxima only in the table and the figures are bitmaps, so a loss computed from this record is a worst case, not a typical one.'],
 rows='''vds_max_V|2|//55|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
id_A|1|//30|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//21|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//110|1|pulsed
pd_W|1|//68|1|TC 25 C
vgs_max_V|1|//±16|1|TJ 25 C
eas_J|1|//110|.001|single pulse
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//2.2|1|junction to case
theta_cs_K_W|1|/0.50/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|55//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//0.035|1000|VGS 10 V, ID 16 A, TJ 25 C
rds_on_5V_mohm|2|//0.046|1000|VGS 5 V, ID 16 A, TJ 25 C
rds_on_4V_mohm|2|//0.060|1000|VGS 4 V, ID 14 A, TJ 25 C
vgs_th_V|2|1.0//2.0|1|VDS = VGS, ID 250 uA
gfs_S|2|11//|1|VDS 25 V, ID 16 A
idss_uA|2|//25|1|VDS 55 V, VGS 0 V
idss_150C_uA|2|//250|1|VDS 44 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 16 V
qg_nC|2|//25|1|VDS 44 V, ID 16 A, VGS 5.0 V
qgs_nC|2|//5.2|1|VDS 44 V, ID 16 A, VGS 5.0 V
qgd_nC|2|//14|1|VDS 44 V, ID 16 A, VGS 5.0 V
td_on_ns|2|/8.9/|1|VDD 28 V, ID 16 A, RG 6.5 ohm, RD 1.8 ohm, VGS 5.0 V
tr_ns|2|/100/|1|as td_on_ns
td_off_ns|2|/21/|1|as td_on_ns
tf_ns|2|/29/|1|as td_on_ns
ld_nH|2|/4.5/|1|internal drain inductance, between lead 6 mm from package and die
ls_nH|2|/7.5/|1|internal source inductance, between lead 6 mm from package and die
ciss_pF|2|/880/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/220/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/94/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//30|1|continuous body diode current
ism_A|2|//110|1|pulsed body diode current
body_diode_vf_V|2|//1.3|1|VGS 0 V, IS 16 A, TJ 25 C
trr_ns|2|/76/110|1|IF 16 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/190/290|1|IF 16 A, di/dt 100 A/us, TJ 25 C'''),
'IRF5305PBF':dict(maker='Infineon',file='irf5305',polarity='P',package=TO220,pkg_page=8,leads='GDS',revision='Rev. 2.1, 2026-07-24',raster=True,
 notes=['RDS(on), gate charge and body-diode voltage have maxima only in the table and the figures are bitmaps, so a loss computed from this record is a worst case, not a typical one.'],
 rows='''vds_max_V|2|//55|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
id_A|1|//31|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//22|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//110|1|pulsed
pd_W|1|//110|1|TC 25 C
vgs_max_V|1|//±20|1|TJ 25 C
eas_J|1|//280|.001|single pulse
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//1.4|1|junction to case
theta_cs_K_W|1|/0.50/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|55//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//0.06|1000|VGS 10 V, ID 16 A, TJ 25 C
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
gfs_S|2|8.0//|1|VDS 25 V, ID 16 A
idss_uA|2|//25|1|VDS 55 V, VGS 0 V
idss_150C_uA|2|//250|1|VDS 44 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 20 V
qg_nC|2|//63|1|VDS 44 V, ID 16 A, VGS 10 V
qgs_nC|2|//13|1|VDS 44 V, ID 16 A, VGS 10 V
qgd_nC|2|//29|1|VDS 44 V, ID 16 A, VGS 10 V
td_on_ns|2|/14/|1|VDD 28 V, ID 16 A, RG 6.8 ohm, RD 1.6 ohm
tr_ns|2|/66/|1|as td_on_ns
td_off_ns|2|/39/|1|as td_on_ns
tf_ns|2|/63/|1|as td_on_ns
ld_nH|2|/4.5/|1|internal drain inductance, between lead 6 mm from package and die
ls_nH|2|/7.5/|1|internal source inductance, between lead 6 mm from package and die
ciss_pF|2|/1200/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/520/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/250/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//31|1|continuous body diode current
ism_A|2|//110|1|pulsed body diode current
body_diode_vf_V|2|//1.3|1|VGS 0 V, IS 16 A, TJ 25 C
trr_ns|2|/71/110|1|IF 16 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/170/250|1|IF 16 A, di/dt 100 A/us, TJ 25 C'''),
'IRLB8721PBF':dict(maker='Infineon',file='irlb8721',polarity='N',package=TO220,pkg_page=8,leads='GDS',revision='IRLB8721PbF, undated',
 temp_drive='VGS 10 V, ID 31 A',diode_t=(175,25),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),gate=(4,1,'Fig 6. Typical Gate Charge Vs. Gate-to-Source Voltage'),diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage')),skip=dict(rds_v='The RDS(on) against VGS figure was not read.'),
 rows='''vds_max_V|1|//30|1|TJ 25 C
vgs_max_V|1|//±20|1|TJ 25 C
id_A|1|//62|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//44|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//250|1|pulsed
pd_W|1|//65|1|TC 25 C
pd_100C_W|1|//33|1|TC 100 C
tj_max_C|1|-55//175|1|operating junction and storage temperature
theta_jc_K_W|1|//2.3|1|junction to case
theta_cs_K_W|1|/0.5/|1|case to sink, flat greased surface
theta_ja_K_W|1|//62|1|junction to ambient
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|/6.5/8.7|1|VGS 10 V, ID 31 A, TJ 25 C
rds_on_4V5_mohm|2|/13.1/16|1|VGS 4.5 V, ID 25 A, TJ 25 C
vgs_th_V|2|1.35/1.80/2.35|1|VDS = VGS, ID 25 uA
idss_uA|2|//1.0|1|VDS 24 V, VGS 0 V
idss_125C_uA|2|//150|1|VDS 24 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 20 V
gfs_S|2|35//|1|VDS 15 V, ID 25 A
qg_nC|2|/7.6/13|1|VDS 15 V, ID 25 A, VGS 4.5 V
qgd_nC|2|/3.4/|1|VDS 15 V, ID 25 A, VGS 4.5 V
qoss_table_nC|2|/7.9/|1|VDS 15 V, VGS 0 V
rg_ohm|2|/2.3/3.8|1|internal gate resistance
td_on_ns|2|/9.1/|1|VDD 15 V, ID 25 A, RG 1.8 ohm, VGS 4.5 V
tr_ns|2|/93/|1|as td_on_ns
td_off_ns|2|/9.0/|1|as td_on_ns
tf_ns|2|/17/|1|as td_on_ns
ciss_pF|2|/1077/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/360/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/110/|1|VDS 15 V, VGS 0 V, f 1 MHz
is_A|2|//62|1|continuous body diode current
ism_A|2|//250|1|pulsed body diode current
body_diode_vf_V|2|//1.0|1|VGS 0 V, IS 25 A, TJ 25 C
trr_ns|2|/16/24|1|IF 25 A, di/dt 200 A/us, TJ 25 C
qrr_nC|2|/14/21|1|IF 25 A, di/dt 200 A/us, TJ 25 C
qgs_nC|2|/1.9/|1|before the threshold (Qgs1); VDS 15 V, ID 25 A, VGS 4.5 V
qgs2_nC|2|/1.2/|1|threshold to plateau; VDS 15 V, ID 25 A, VGS 4.5 V
qsw_nC|2|/4.6/|1|Qgs2 + Qgd
eas_J|2|//98|0.001|single pulse'''),
'IRLML6346TRPBF':dict(maker='Infineon',file='irlml6346',polarity='N',package=MICRO3,pkg_page=8,revision='IRLML6346TRPbF, undated',
 temp_drive='VGS 4.5 V, ID 3.4 A',vgs_current='ID 3.4 A',diode_t=(150,25),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),gate=(4,1,'Fig 6. Typical Gate Charge Vs. Gate-to-Source Voltage'),diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage'),rds_v=(6,0,'Fig 12. Typical On-Resistance vs. Gate Voltage')),apart=dict(rds_v=dict(rules=True,crossing='vertices')),
 rows='''vds_max_V|1|//30|1|TJ 25 C
vgs_max_V|1|//±12|1|TJ 25 C
id_A|1|//3.4|1|continuous, TA 25 C, VGS 10 V
id_70C_A|1|//2.7|1|continuous, TA 70 C, VGS 10 V
idm_A|1|//17|1|pulsed
pd_W|1|//1.3|1|TA 25 C
pd_70C_W|1|//0.8|1|TA 70 C
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_K_W|1|//100|1|junction to ambient
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|/46/63|1|VGS 4.5 V, ID 3.4 A, TJ 25 C
vgs_th_V|2|0.5/0.8/1.1|1|VDS = VGS, ID 10 uA
idss_uA|2|//1.0|1|VDS 24 V, VGS 0 V
idss_125C_uA|2|//150|1|VDS 24 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 12 V
rg_ohm|2|/3.9/|1|internal gate resistance
gfs_S|2|9.5//|1|VDS 10 V, ID 3.4 A
qg_nC|2|/2.9/|1|VDS 15 V, ID 3.4 A, VGS 4.5 V
qgs_nC|2|/0.13/|1|VDS 15 V, ID 3.4 A, VGS 4.5 V
qgd_nC|2|/1.1/|1|VDS 15 V, ID 3.4 A, VGS 4.5 V
td_on_ns|2|/3.3/|1|VDD 15 V, ID 1.0 A, RG 6.8 ohm, VGS 4.5 V
tr_ns|2|/4.0/|1|as td_on_ns
td_off_ns|2|/12/|1|as td_on_ns
tf_ns|2|/4.9/|1|as td_on_ns
ciss_pF|2|/270/|1|VDS 24 V, VGS 0 V, f 1 MHz
coss_pF|2|/32/|1|VDS 24 V, VGS 0 V, f 1 MHz
crss_pF|2|/21/|1|VDS 24 V, VGS 0 V, f 1 MHz
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 3.4 A, TJ 25 C
trr_ns|2|/8.8/13|1|IF 1.3 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/2.7/4.1|1|IF 1.3 A, di/dt 100 A/us, TJ 25 C
rds_on_2V5_mohm|2|/59/80|1|VGS 2.5 V, ID 2.7 A, TJ 25 C
is_A|2|//1.3|1|continuous body diode current
ism_A|2|//17|1|pulsed body diode current'''),
'IRLML5203TRPBF':dict(maker='Infineon',file='irlml5203',polarity='P',package=MICRO3,pkg_page=8,revision='April 28, 2014',
 temp_drive='VGS 10 V, ID 3 A',vgs_current='ID 3 A',diode_t=(150,25),
 figures=dict(rds_t=(3,3,'Fig 4. Normalized On-Resistance Vs. Temperature'),cap=(4,0,'Fig 5. Typical Capacitance Vs. Drain-to-Source Voltage'),gate=(4,1,'Fig 6. Typical Gate Charge Vs. Gate-to-Source Voltage'),diode=(4,2,'Fig 7. Typical Source-Drain Diode Forward Voltage'),rds_v=(6,1,'Fig 12. Typical On-Resistance Vs. Gate Voltage')),
 rows='''vds_max_V|1|//30|1|TJ 25 C
id_A|1|//3.0|1|continuous, TA 25 C, VGS 10 V
id_70C_A|1|//2.4|1|continuous, TA 70 C, VGS 10 V
idm_A|1|//24|1|pulsed
pd_W|1|//1.25|1|TA 25 C
pd_70C_W|1|//0.80|1|TA 70 C
vgs_max_V|1|//±20|1|TJ 25 C
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_K_W|1|//100|1|junction to ambient
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
rds_on_mohm|2|//98|1|VGS 10 V, ID 3.0 A, TJ 25 C
rds_on_4V5_mohm|2|//165|1|VGS 4.5 V, ID 2.6 A, TJ 25 C
vgs_th_V|2|1.0//2.5|1|VDS = VGS, ID 250 uA
gfs_S|2|3.1//|1|VDS 10 V, ID 3.0 A
idss_uA|2|//1.0|1|VDS 24 V, VGS 0 V
idss_70C_uA|2|//5.0|1|VDS 24 V, VGS 0 V, TJ 70 C
igss_nA|2|//100|1|VGS 20 V
qg_nC|2|/9.5/14|1|VDS 24 V, ID 3.0 A, VGS 10 V
qgs_nC|2|/2.3/3.5|1|VDS 24 V, ID 3.0 A, VGS 10 V
qgd_nC|2|/1.6/2.4|1|VDS 24 V, ID 3.0 A, VGS 10 V
td_on_ns|2|/12/|1|VDD 15 V, ID 1.0 A, RG 6.0 ohm, VGS 10 V
tr_ns|2|/18/|1|as td_on_ns
td_off_ns|2|/88/|1|as td_on_ns
tf_ns|2|/52/|1|as td_on_ns
ciss_pF|2|/510/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/71/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/43/|1|VDS 25 V, VGS 0 V, f 1 MHz
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 1.3 A, TJ 25 C
trr_ns|2|/17/26|1|IF 1.3 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/12/18|1|IF 1.3 A, di/dt 100 A/us, TJ 25 C
is_A|2|//1.3|1|continuous body diode current'''),
'IRLML2803TRPBF':dict(maker='Infineon',file='irlml2803',polarity='N',package=MICRO3,pkg_page=7,revision='April 24, 2014',raster='The axes of these figures could not be read from the text layer.',
 rows='''vds_max_V|2|//30|1|drain-to-source breakdown voltage, TJ 25 C; the ratings table has no VDS row
vgs_max_V|1|//±20|1|TA 25 C
id_A|1|//1.2|1|continuous, TA 25 C, VGS 10 V
id_70C_A|1|//0.93|1|continuous, TA 70 C, VGS 10 V
idm_A|1|//7.3|1|pulsed
pd_W|1|//540|0.001|TA 25 C
eas_J|1|//3.9|0.001|single pulse
tj_max_C|1|-55//150|1|junction and storage temperature
theta_ja_K_W|1|//230|1|surface mounted on FR-4, t up to 5 s
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 24 V, VGS 0 V
idss_125C_uA|2|//25|1|VDS 24 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 20 V
vgs_th_V|2|1.0//|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|//0.25|1000|VGS 10 V, ID 0.91 A, TJ 25 C
rds_on_4V5_mohm|2|//0.40|1000|VGS 4.5 V, ID 0.46 A, TJ 25 C
gfs_S|2|0.87//|1|VDS 10 V, ID 0.46 A
qg_nC|2|/3.3/5.0|1|VDS 24 V, ID 0.91 A, VGS 10 V
qgs_nC|2|/0.48/0.72|1|VDS 24 V, ID 0.91 A, VGS 10 V
qgd_nC|2|/1.1/1.7|1|VDS 24 V, ID 0.91 A, VGS 10 V
td_on_ns|2|/3.9/|1|VDD 15 V, ID 0.91 A, RG 6.2 ohm, RD 16 ohm
tr_ns|2|/4.0/|1|as td_on_ns
td_off_ns|2|/9.0/|1|as td_on_ns
tf_ns|2|/1.7/|1|as td_on_ns
ciss_pF|2|/85/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/34/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/15/|1|VDS 25 V, VGS 0 V, f 1 MHz
is_A|2|//0.54|1|continuous body diode current
body_diode_vf_V|2|//1.2|1|VGS 0 V, IS 0.91 A, TJ 25 C
trr_ns|2|/26/40|1|IF 0.91 A, di/dt 100 A/us, TJ 25 C
qrr_nC|2|/22/32|1|IF 0.91 A, di/dt 100 A/us, TJ 25 C'''),
'FDN308P':dict(file='fdn308p',polarity='P',package=SOT23_527,pkg_page=5,revision='FDN308P/D, January 2023, Rev. 2',
 temp_drive='VGS 4.5 V, ID 1.5 A',vgs_current='ID 0.8 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 15 V, ID 1.5 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±12|1|TA 25 C
id_A|1|//1.5|1|continuous, TA 25 C (note 1a)
idm_A|1|//10|1|pulsed
pd_W|1|//0.5|1|TA 25 C (note 1a)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/250/|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|1|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
igss_nA|2|//100|1|VGS 12 V, VDS 0 V
vgs_th_V|2|0.6/1.0/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/86/125|1|VGS 4.5 V, ID 1.5 A, TJ 25 C
rds_on_2V5_mohm|2|/136/190|1|VGS 2.5 V, ID 1.3 A, TJ 25 C
rds_on_125C_mohm|2|/114/178|1|VGS 4.5 V, ID 1.5 A, TJ 125 C
gfs_S|2|/12/|1|VDS 5 V, ID 1.5 A
ciss_pF|2|/341/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/83/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/43/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/8/16|1|VDD 10 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/10/20|1|as td_on_ns
td_off_ns|2|/12/22|1|as td_on_ns
tf_ns|2|/8/16|1|as td_on_ns
qg_nC|2|/3.8/5.4|1|VDS 10 V, ID 1.5 A, VGS 4.5 V
qgs_nC|2|/0.8/|1|VDS 10 V, ID 1.5 A, VGS 4.5 V
qgd_nC|2|/1.0/|1|VDS 10 V, ID 1.5 A, VGS 4.5 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 0.42 A, TJ 25 C'''),
'FDN5630':dict(file='fdn5630',polarity='N',package=SOT23_527,pkg_page=6,revision='FDN5630/D, December 2022, Rev. 5',
 temp_drive='VGS 10 V, ID 1.7 A',vgs_current='ID 1.7 A',diode_t=(125,25,-55),vgs_scale=1000,skip=dict(cap='The printed Coss curve reads 102 pF at 15 V where the table says 65 pF; not used.'), gate_at='VDS 30 V, ID 1.7 A',
 rows='''vds_max_V|2|//60|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//1.7|1|continuous, TA 25 C (note 1a)
idm_A|2|//10|1|pulsed
pd_W|2|//0.5|1|TA 25 C (note 1a)
tj_max_C|2|-55//150|1|operating and storage junction temperature
theta_ja_K_W|2|/250/|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|2|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|60//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 48 V, VGS 0 V
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|1/2.4/3|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.073/0.100|1000|VGS 10 V, ID 1.7 A, TJ 25 C
rds_on_125C_mohm|2|/0.127/0.180|1000|VGS 10 V, ID 1.7 A, TJ 125 C
rds_on_6V_mohm|2|/0.083/0.120|1000|VGS 6 V, ID 1.6 A, TJ 25 C
gfs_S|2|/6/|1|VDS 10 V, ID 1.7 A
ciss_pF|2|/400/560|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/65/95|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/27/40|1|VDS 15 V, VGS 0 V, f 1 MHz
td_on_ns|3|/10/20|1|VDD 30 V, ID 1 A, VGS 10 V, RGEN 6 ohm
tr_ns|3|/6/15|1|as td_on_ns
td_off_ns|3|/15/28|1|as td_on_ns
tf_ns|3|/5/15|1|as td_on_ns
qg_nC|3|/7/10|1|VDS 20 V, ID 1.7 A, VGS 10 V
qgs_nC|3|/1.6/|1|VDS 20 V, ID 1.7 A, VGS 10 V
qgd_nC|3|/1.2/|1|VDS 20 V, ID 1.7 A, VGS 10 V
is_A|3|//0.42|1|continuous body diode current
body_diode_vf_V|3|/0.72/1.2|1|VGS 0 V, IS 0.42 A, TJ 25 C'''),
'FDN335N':dict(file='fdn335n',polarity='N',package=SOT23_527,pkg_page=6,revision='FDN335N/D, December 2022, Rev. 4',
 temp_drive='VGS 4.5 V, ID 1.7 A',vgs_current='ID 0.85 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 15 V, ID 1.7 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//1.7|1|continuous, TA 25 C (note 1a)
idm_A|1|//8|1|pulsed
pd_W|1|//0.5|1|TA 25 C (note 1a)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|//250|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|1|//75|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4/0.9/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.055/0.07|1000|VGS 4.5 V, ID 1.7 A, TJ 25 C
rds_on_125C_mohm|2|/0.079/0.12|1000|VGS 4.5 V, ID 1.7 A, TJ 125 C
rds_on_2V5_mohm|2|/0.078/0.10|1000|VGS 2.5 V, ID 1.5 A, TJ 25 C
gfs_S|2|/7/|1|VDS 5 V, ID 1.5 A
ciss_pF|2|/310/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/80/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/40/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/5/15|1|VDD 10 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/8.5/17|1|as td_on_ns
td_off_ns|2|/11/20|1|as td_on_ns
tf_ns|2|/3/10|1|as td_on_ns
qg_nC|2|/3.5/5|1|VDS 10 V, ID 1.7 A, VGS 4.5 V
qgs_nC|2|/0.55/|1|VDS 10 V, ID 1.7 A, VGS 4.5 V
qgd_nC|2|/0.95/|1|VDS 10 V, ID 1.7 A, VGS 4.5 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 0.42 A, TJ 25 C'''),
'FDN338P':dict(file='fdn338p',polarity='P',package=SOT23_527,pkg_page=5,revision='FDN338P/D, April 2023, Rev. 6',
 temp_drive='VGS 4.5 V, ID 1.6 A',vgs_current='ID 0.8 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 15 V, ID 1.6 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//1.6|1|continuous, TA 25 C (note 1a)
idm_A|1|//5|1|pulsed
pd_W|1|//0.5|1|TA 25 C (note 1a)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/250/|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|1|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4/0.8/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/88/115|1|VGS 4.5 V, ID 1.6 A, TJ 25 C
rds_on_2V5_mohm|2|/117/155|1|VGS 2.5 V, ID 1.3 A, TJ 25 C
rds_on_125C_mohm|2|/116/165|1|VGS 4.5 V, ID 1.6 A, TJ 125 C
gfs_S|2|/6/|1|VDS 5 V, ID 1.6 A
ciss_pF|2|/451/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/75/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/33/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/10/20|1|VDD 10 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/11/20|1|as td_on_ns
td_off_ns|2|/16/29|1|as td_on_ns
tf_ns|2|/6.5/13|1|as td_on_ns
qg_nC|2|/4.4/6.2|1|VDS 10 V, ID 1.6 A, VGS 4.5 V
qgs_nC|2|/1.1/|1|VDS 10 V, ID 1.6 A, VGS 4.5 V
qgd_nC|2|/0.7/|1|VDS 10 V, ID 1.6 A, VGS 4.5 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 0.42 A, TJ 25 C'''),
'FDN358P':dict(file='fdn358p',polarity='P',package=SOT23_527,pkg_page=6,revision='FDN358P/D, August 2022, Rev. 8',
 temp_drive='VGS 10 V, ID 1.5 A',vgs_current='ID 0.75 A',diode_t=(125,25,-55),vgs_scale=1000,
 rows='''vds_max_V|1|//30|1|TA 25 C
vgs_max_V|1|//±20|1|TA 25 C
id_A|1|//1.5|1|continuous, TA 25 C (note 1a)
idm_A|1|//5|1|pulsed
pd_W|1|//0.5|1|TA 25 C (note 1a)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|//250|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|1|//75|1|junction to the solder surface of the drain pin
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 24 V, VGS 0 V
idss_55C_uA|2|//10|1|VDS 24 V, VGS 0 V, TJ 55 C
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|1/1.9/3|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/105/125|1|VGS 10 V, ID 1.5 A, TJ 25 C
rds_on_125C_mohm|2|/148/210|1|VGS 10 V, ID 1.5 A, TJ 125 C
rds_on_4V5_mohm|2|/161/200|1|VGS 4.5 V, ID 1.2 A, TJ 25 C
gfs_S|2|/3.5/|1|VDS 5 V, ID 1.5 A
ciss_pF|2|/182/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/56/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/26/|1|VDS 15 V, VGS 0 V, f 1 MHz
td_on_ns|2|/5/10|1|VDD 15 V, ID 0.5 A, VGS 10 V, RGEN 6 ohm
tr_ns|2|/13/23|1|as td_on_ns
td_off_ns|2|/12/21|1|as td_on_ns
tf_ns|2|/2/4|1|as td_on_ns
qg_nC|2|/4/5.6|1|VDS 15 V, ID 1.5 A, VGS 10 V
qgs_nC|2|/0.8/|1|VDS 15 V, ID 1.5 A, VGS 10 V
qgd_nC|2|/0.8/|1|VDS 15 V, ID 1.5 A, VGS 10 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.76/1.2|1|VGS 0 V, IS 0.42 A, TJ 25 C'''),
'FDN302P':dict(file='fdn302p',polarity='P',package=SOT23_527,pkg_page=6,revision='FDN302P/D, March 2023, Rev. 4',
 temp_drive='VGS 4.5 V, ID 2.4 A',vgs_current='ID 1.2 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 15 V, ID 2.4 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±12|1|TA 25 C
id_A|1|//2.4|1|continuous, TA 25 C (note 1a)
idm_A|1|//10|1|pulsed
pd_W|1|//0.5|1|TA 25 C (note 1a)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/250/|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|1|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
igss_nA|2|//100|1|VGS 12 V, VDS 0 V
vgs_th_V|2|0.6/1.0/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/44/55|1|VGS 4.5 V, ID 2.4 A, TJ 25 C
rds_on_2V5_mohm|2|/64/80|1|VGS 2.5 V, ID 2 A, TJ 25 C
rds_on_125C_mohm|2|/58/84|1|VGS 4.5 V, ID 2.4 A, TJ 125 C
gfs_S|2|/10/|1|VDS 5 V, ID 2.4 A
ciss_pF|2|/882/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/211/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/112/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/13/23|1|VDD 10 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/11/20|1|as td_on_ns
td_off_ns|2|/25/40|1|as td_on_ns
tf_ns|2|/15/27|1|as td_on_ns
qg_nC|2|/9/14|1|VDS 10 V, ID 2.4 A, VGS 4.5 V
qgs_nC|2|/2/|1|VDS 10 V, ID 2.4 A, VGS 4.5 V
qgd_nC|2|/3/|1|VDS 10 V, ID 2.4 A, VGS 4.5 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.7/1.2|1|VGS 0 V, IS 0.42 A, TJ 25 C'''),
'FDN327N':dict(file='fdn327n',polarity='N',package=SOT23_527,pkg_page=6,revision='FDN327N/D, November 2025, Rev. 6',
 temp_drive='VGS 4.5 V, ID 2 A',vgs_current='ID 1 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 15 V, ID 2 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//2|1|continuous, TA 25 C (note 1a)
idm_A|1|//8|1|pulsed
pd_W|1|//0.5|1|TA 25 C (note 1a)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|2|/250/|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|2|/75/|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4/0.7/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/40/70|1|VGS 4.5 V, ID 2.0 A, TJ 25 C
rds_on_2V5_mohm|2|/49/80|1|VGS 2.5 V, ID 1.9 A, TJ 25 C
rds_on_1V8_mohm|2|/65/120|1|VGS 1.8 V, ID 1.6 A, TJ 25 C
rds_on_125C_mohm|2|/55/103|1|VGS 4.5 V, ID 2 A, TJ 125 C
gfs_S|2|/11/|1|VDS 5 V, ID 2 A
ciss_pF|2|/423/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/87/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/48/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/6/12|1|VDD 10 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/6.5/13|1|as td_on_ns
td_off_ns|2|/14/29|1|as td_on_ns
tf_ns|2|/2/4|1|as td_on_ns
qg_nC|2|/4.5/6.3|1|VDS 10 V, ID 2 A, VGS 4.5 V
qgs_nC|2|/0.89/|1|VDS 10 V, ID 2 A, VGS 4.5 V
qgd_nC|2|/0.95/|1|VDS 10 V, ID 2 A, VGS 4.5 V
is_A|2|//0.42|1|continuous body diode current
body_diode_vf_V|2|/0.6/1.2|1|VGS 0 V, IS 0.42 A, TJ 25 C'''),
'FDN86246':dict(file='fdn86246',polarity='N',package=SOT23_527,pkg_page=6,revision='FDN86246/D, January 2023, Rev. 3',
 temp_drive='VGS 10 V, ID 1.6 A',vgs_current='ID 1.6 A',diode_t=(150,25,-55),
 gate_at='VDS 75 V, ID 1.6 A; the middle of 3 printed drain voltages',
 rows='''vds_max_V|1|//150|1|TA 25 C
vgs_max_V|1|//±20|1|TA 25 C
id_A|1|//1.6|1|continuous, TA 25 C (note 1a)
idm_A|1|//6|1|pulsed
pd_W|1|//1.5|1|TA 25 C (note 1a)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/80/|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|1|/75/|1|junction to the solder surface of the drain pin
eas_J|1|//13|0.001|single pulse, L 3 mH, IAS 3 A
bvdss_V|2|150//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 120 V, VGS 0 V
igss_nA|2|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|2|2/3.4/4|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/195/261|1|VGS 10 V, ID 1.6 A, TJ 25 C
rds_on_6V_mohm|2|/242/359|1|VGS 6 V, ID 1.4 A, TJ 25 C
rds_on_125C_mohm|2|/359/481|1|VGS 10 V, ID 1.6 A, TJ 125 C
gfs_S|2|/4/|1|VDS 10 V, ID 1.6 A
ciss_pF|2|/168/225|1|VDS 75 V, VGS 0 V, f 1 MHz
coss_pF|2|/21/30|1|VDS 75 V, VGS 0 V, f 1 MHz
crss_pF|2|/1.6/5|1|VDS 75 V, VGS 0 V, f 1 MHz
rg_ohm|2|/0.9/|1|internal gate resistance
td_on_ns|2|/4.5/10|1|VDD 75 V, ID 1.6 A, VGS 10 V, RGEN 6 ohm
tr_ns|2|/1.1/10|1|as td_on_ns
td_off_ns|2|/8/16|1|as td_on_ns
tf_ns|2|/2.9/10|1|as td_on_ns
qg_nC|2|/2.9/5|1|VDS 75 V, ID 1.6 A, VGS 10 V
qgs_nC|2|/0.9/|1|VDS 75 V, ID 1.6 A, VGS 10 V
qgd_nC|2|/0.8/|1|VDS 75 V, ID 1.6 A, VGS 10 V
body_diode_vf_V|2|/0.83/1.3|1|VGS 0 V, IS 1.6 A, TJ 25 C
trr_ns|2|/44/70|1|IF 1.6 A, di/dt 100 A/us
qrr_nC|2|/29/47|1|IF 1.6 A, di/dt 100 A/us'''),
'FDC638P':dict(file='fdc638p',polarity='P',package=SSOT6_ON,pkg_page=6,revision='FDC638P/D, December 2023, Rev. 7',
 temp_drive='VGS 4.5 V, ID 4.5 A',vgs_current='ID 2.2 A',diode_t=(125,25,-55),vgs_scale=1000, gate_at='VDS 15 V, ID 4.5 A',
 rows='''vds_max_V|1|//20|1|TA 25 C
vgs_max_V|1|//±8|1|TA 25 C
id_A|1|//4.5|1|continuous, TA 25 C (note 1a)
idm_A|1|//20|1|pulsed
pd_W|1|//1.6|1|TA 25 C (note 1a)
tj_max_C|1|-55//150|1|operating and storage junction temperature
theta_ja_K_W|1|/78/|1|junction to ambient, 2 oz Cu pad of note 1a
theta_jc_K_W|1|/30/|1|junction to the solder surface of the drain pin
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 16 V, VGS 0 V
igss_nA|2|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|2|0.4/0.8/1.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/39/48|1|VGS 4.5 V, ID 4.5 A, TJ 25 C
rds_on_2V5_mohm|2|/52/65|1|VGS 2.5 V, ID 3.8 A, TJ 25 C
rds_on_125C_mohm|2|/54/72|1|VGS 4.5 V, ID 4.5 A, TJ 125 C
gfs_S|2|/15/|1|VDS 10 V, ID 4.5 A
ciss_pF|2|/1160/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/195/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/105/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|2|/12/22|1|VDD 5 V, ID 1 A, VGS 4.5 V, RGEN 6 ohm
tr_ns|2|/9/18|1|as td_on_ns
td_off_ns|2|/33/53|1|as td_on_ns
tf_ns|2|/12/22|1|as td_on_ns
qg_nC|2|/10/14|1|VDS 10 V, ID 4.5 A, VGS 4.5 V
qgs_nC|2|/2.2/|1|VDS 10 V, ID 4.5 A, VGS 4.5 V
qgd_nC|2|/1.5/|1|VDS 10 V, ID 4.5 A, VGS 4.5 V
is_A|2|//1.3|1|continuous body diode current
body_diode_vf_V|2|/0.73/1.2|1|VGS 0 V, IS 1.3 A, TJ 25 C'''),
'FQP30N06L':dict(file='fqp30n06l',polarity='N',package=TO220_FSC,pkg_page=8,leads='GDS',revision='FQP30N06L Rev. C1, November 2013',raster='The figures of this sheet are set as text runs under their own transforms; not taken over. The curves *_model are the maker\'s model.',
 model='fqp30n06l',pins='DGS',
 rows='''vds_max_V|2|//60|1|TC 25 C
vgs_max_V|2|//± 20|1|TC 25 C
id_A|2|//32|1|continuous, TC 25 C
id_100C_A|2|//22.6|1|continuous, TC 100 C
idm_A|2|//128|1|pulsed
pd_W|2|//79|1|TC 25 C
eas_J|2|//350|.001|single pulse
tj_max_C|2|-55//175|1|operating and storage temperature
theta_jc_K_W|2|//1.90|1|junction to case
theta_ja_K_W|2|//62.5|1|junction to ambient
bvdss_V|3|60//|1|VGS 0 V, ID 250 uA
idss_uA|3|//1|1|VDS 60 V, VGS 0 V
idss_150C_uA|3|//10|1|VDS 48 V, VGS 0 V, TC 150 C
igss_nA|3|//100|1|VGS 20 V, VDS 0 V
vgs_th_V|3|1.0//2.5|1|VDS = VGS, ID 250 uA
rds_on_mohm|3|/0.027/0.035|1000|VGS 10 V, ID 16 A, TJ 25 C
rds_on_5V_mohm|3|/0.035/0.045|1000|VGS 5 V, ID 16 A, TJ 25 C
gfs_S|3|/24/|1|VDS 25 V, ID 16 A
ciss_pF|3|/800/1040|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|3|/270/350|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|3|/50/65|1|VDS 25 V, VGS 0 V, f 1 MHz
td_on_ns|3|/15/40|1|VDD 30 V, ID 16 A, RG 25 ohm
tr_ns|3|/210/430|1|as td_on_ns
td_off_ns|3|/60/130|1|as td_on_ns
tf_ns|3|/110/230|1|as td_on_ns
qg_nC|3|/15/20|1|VDS 48 V, ID 32 A, VGS 5 V
qgs_nC|3|/3.5/|1|VDS 48 V, ID 32 A, VGS 5 V
qgd_nC|3|/8.5/|1|VDS 48 V, ID 32 A, VGS 5 V
is_A|3|//32|1|continuous body diode current
ism_A|3|//128|1|pulsed body diode current
body_diode_vf_V|3|//1.5|1|VGS 0 V, IS 32 A
trr_ns|3|/60/|1|IF 32 A, di/dt 100 A/us
qrr_nC|3|/90/|1|IF 32 A, di/dt 100 A/us'''),
'FQP27P06':dict(file='fqp27p06',polarity='P',package=TO220_ON,pkg_page=7,revision='FQP27P06/D, October 2024, Rev. 4',
 temp_drive='VGS 10 V, ID 13.5 A',diode_t=(175,25),leads='GDS',
 figures=dict(rds_t=(4,1,'Figure 8. On-Resistance Variation vs. Temperature'),gate=(3,5,'Figure 6. Gate Charge Characteristics')),skip=dict(cap='The axes of the capacitance figure could not be read.'),
 gate_at='VDS 48 V, ID 27 A; the higher of 2 printed drain voltages',
 rows='''vds_max_V|1|//60|1|TC 25 C
vgs_max_V|1|//±25|1|TC 25 C
id_A|1|//27|1|continuous, TC 25 C
idm_A|1|//108|1|pulsed
pd_W|1|//120|1|TC 25 C
tj_max_C|1|-55//175|1|operating and storage junction temperature
theta_ja_K_W|2|//62.5|1|junction to ambient
theta_jc_K_W|2|//1.25|1|junction to case
id_100C_A|1|//19.1|1|continuous, TC 100 C
eas_J|1|//560|0.001|single pulse, L 0.9 mH, IAS 27 A
bvdss_V|2|60//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1|1|VDS 60 V, VGS 0 V
igss_nA|2|//100|1|VGS 25 V, VDS 0 V
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/0.055/0.07|1000|VGS 10 V, ID 13.5 A, TJ 25 C
gfs_S|2|/12.4/|1|VDS 30 V, ID 13.5 A
ciss_pF|2|/1100/1400|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/510/660|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/120/155|1|VDS 25 V, VGS 0 V, f 1 MHz
td_on_ns|2|/18/45|1|VDD 30 V, ID 13.5 A, VGS 10 V, RGEN 25 ohm
tr_ns|2|/185/380|1|as td_on_ns
td_off_ns|2|/30/70|1|as td_on_ns
tf_ns|2|/90/190|1|as td_on_ns
qg_nC|2|/33/43|1|VDS 48 V, ID 27 A, VGS 10 V
qgs_nC|2|/6.8/|1|VDS 48 V, ID 27 A, VGS 10 V
qgd_nC|2|/18/|1|VDS 48 V, ID 27 A, VGS 10 V
is_A|2|//27|1|continuous body diode current
body_diode_vf_V|2|//4.0|1|VGS 0 V, IS 27 A, TJ 25 C
trr_ns|2|/105/|1|IF 27 A, di/dt 100 A/us
qrr_nC|2|/0.41/|1000|IF 27 A, di/dt 100 A/us
idss_150C_uA|2|//10|1|VDS 48 V, VGS 0 V, TC 150 C'''),
'NTR4171P':dict(file='ntr4171p',polarity='P',package=SOT23_ON,pkg_page=7,revision='NTR4171P/D, February 2026, Rev. 3',
 temp_drive='VGS 4.5 V, ID 2.2 A',vgs_current='ID 2.2 A',vgs_t=(25,),vgs_scale=1000,diode_t=(150,125,25,-55),
 figures=dict(rds_v=(3,2,'Figure 3. On-Resistance vs. Gate-to-Source Voltage'),rds_t=(3,4,'Figure 5. On-Resistance Variation with Temperature'),cap=(4,0,'Figure 7. Capacitance Variation'),diode=(4,3,'Figure 10. Diode Forward Voltage vs. Current')),
 notes=['The sheet of 2026 marks this part as discontinued.'],
 rows='''vds_max_V|1|//30|1|TJ 25 C
vgs_max_V|1|//±12|1|TJ 25 C
id_A|1|//2.2|1|continuous, TA 25 C, steady state, 1 in2 of 2 oz Cu
id_85C_A|1|//1.5|1|continuous, TA 85 C
id_5s_A|1|//3.5|1|TA 25 C, t up to 5 s
idm_A|1|//15.0|1|pulsed, 10 us
pd_W|1|//0.48|1|TA 25 C, steady state
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_K_W|1|//260|1|steady state, 1 in2 of 2 oz Cu
bvdss_V|2|30//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 24 V, VGS 0 V
idss_85C_uA|2|//5.0|1|VDS 24 V, VGS 0 V, TJ 85 C
igss_nA|2|//0.1|1000|VGS 12 V, VDS 0 V
vgs_th_V|2|0.7/1.15/1.4|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/50/75|1|VGS 10 V, ID 2.2 A, TJ 25 C
rds_on_4V5_mohm|2|/60/110|1|VGS 4.5 V, ID 1.8 A, TJ 25 C
rds_on_2V5_mohm|2|/90/150|1|VGS 2.5 V, ID 1.0 A, TJ 25 C
gfs_S|2|/7.0/|1|VDS 5 V, ID 2.2 A
ciss_pF|2|/720/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|2|/95/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|2|/65/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|2|/15.6/|1|VDS 15 V, ID 3.5 A, VGS 10 V
qg_4V5_nC|2|/7.4/|1|VDS 15 V, ID 3.5 A, VGS 4.5 V
qgs_nC|2|/1.6/|1|VDS 15 V, ID 3.5 A, VGS 10 V
qgd_nC|2|/2.6/|1|VDS 15 V, ID 3.5 A, VGS 10 V
rg_ohm|2|/6.1/|1|internal gate resistance
td_on_ns|2|/8.0/|1|VDD 15 V, ID 3.5 A, VGS 10 V, RG 6 ohm
tr_ns|2|/11/|1|as td_on_ns
td_off_ns|2|/32/|1|as td_on_ns
tf_ns|2|/14/|1|as td_on_ns
is_A|1|//1.0|1|continuous body diode current
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 1.0 A, TJ 25 C
trr_ns|2|/14/|1|IF 1.0 A, di/dt 100 A/us
qrr_nC|2|/8.0/|1|IF 1.0 A, di/dt 100 A/us'''),
'NTR4101P':dict(file='ntr4101p',polarity='P',package=SOT23_ON,pkg_page=6,revision='NTR4101P/D, January 2026, Rev. 13',
 diode_t=(25,),diode_from=.45,
 figures=dict(rds_t=(3,4,'Figure 5. On-Resistance Variation with Temperature'),cap=(4,0,'Figure 7. Capacitance Variation'),gate=(4,1,'Figure 8. Gate-to-Source and Drain-to-Source Voltage vs. Total Gate Charge'),diode=(4,3,'Figure 10. Diode Forward Voltage vs. Current')),
 notes=['The table prints a reverse-recovery charge of 1008 nC beside a recovery time of 12.8 ns at 1.6 A, which bounds the charge near 10 nC; the printed value is not stored.'], temp_drive='ID 1.6 A; the figure states no VGS', gap_why={'qrr_nC': 'The table prints 1008 nC beside a recovery time of 12.8 ns at 1.6 A, which bounds the charge near 10 nC; the printed value is not stored (see ambiguities).'},
 rows='''vds_max_V|1|//20|1|TJ 25 C
vgs_max_V|1|//±8.0|1|TJ 25 C
id_A|1|//2.4|1|continuous, TA 25 C, steady state, 1 in2 of 1 oz Cu
id_85C_A|1|//1.7|1|continuous, TA 85 C
id_10s_A|1|//3.2|1|TA 25 C, t up to 10 s
idm_A|1|//18|1|pulsed, 10 us
pd_W|1|//0.73|1|TA 25 C, steady state
eas_J|1|//16|0.001|single pulse, L 10 mH, IL 1.8 A
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_K_W|2|//170|1|steady state, 1 in2 of 1 oz Cu
bvdss_V|2|20//|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.0|1|VDS 16 V, VGS 0 V
vgs_th_V|2|0.4/0.72/1.2|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/70/85|1|VGS 4.5 V, ID 1.6 A, TJ 25 C
rds_on_2V5_mohm|2|/90/120|1|VGS 2.5 V, ID 1.3 A, TJ 25 C
rds_on_1V8_mohm|2|/112/210|1|VGS 1.8 V, ID 0.9 A, TJ 25 C
gfs_S|2|/7.5/|1|VDS 5 V, ID 2.3 A
ciss_pF|2|/675/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/100/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/75/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|2|/7.5/8.5|1|VDS 10 V, ID 1.6 A, VGS 4.5 V
qgs_nC|2|/1.2/|1|VDS 10 V, ID 1.6 A, VGS 4.5 V
qgd_nC|2|/2.2/|1|VDS 10 V, ID 1.6 A, VGS 4.5 V
rg_ohm|2|/6.5/|1|internal gate resistance
td_on_ns|2|/7.5/|1|VDD 10 V, ID 1.6 A, VGS 4.5 V, RG 6 ohm
tr_ns|2|/12.6/|1|as td_on_ns
td_off_ns|2|/30.2/|1|as td_on_ns
tf_ns|2|/21.0/|1|as td_on_ns
is_A|1|//2.4|1|continuous body diode current
body_diode_vf_V|2|/0.82/1.2|1|VGS 0 V, IS 2.4 A, TJ 25 C
trr_ns|2|/12.8/15|1|IF 1.6 A, di/dt 100 A/us'''),
'NTR4501N':dict(file='ntr4501n',polarity='N',package=SOT23_ON,pkg_page=6,revision='NTR4501N/D, February 2024, Rev. 16',
 temp_drive='VGS 4.5 V, ID 3.2 A',vgs_current='ID 3.2 A',vgs_t=(25,),vgs_scale=1000,diode_t=(25,),
 figures=dict(rds_v=(3,2,'Figure 3. On-Resistance vs. Gate-to-Source Voltage'),rds_t=(3,4,'Figure 5. On-Resistance Variation with Temperature'),cap=(4,0,'Figure 7. Capacitance Variation'),gate=(4,1,'Figure 8. Gate-to-Source and Drain-to-Source Voltage vs. Total Charge'),diode=(4,3,'Figure 10. Diode Forward Voltage vs. Current')),
 rows='''vds_max_V|1|//20|1|TJ 25 C
vgs_max_V|1|//±12|1|TJ 25 C
id_A|1|//3.2|1|continuous, TA 25 C, 1 in2 of 1 oz Cu
id_85C_A|1|//2.4|1|continuous, TA 85 C
idm_A|1|//10.0|1|pulsed, 10 us
pd_W|1|//1.25|1|TA 25 C, 1 in2 of 1 oz Cu
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_K_W|1|//100|1|1 in2 of 1 oz Cu
bvdss_V|2|20/24.5/|1|VGS 0 V, ID 250 uA
idss_uA|2|//1.5|1|VDS 16 V, VGS 0 V
idss_85C_uA|2|//10|1|VDS 16 V, VGS 0 V, TJ 85 C
igss_nA|2|//100|1|VGS 12 V, VDS 0 V
vgs_th_V|2|0.65//1.2|1|VDS = VGS, ID 250 uA
rds_on_mohm|2|/70/80|1|VGS 4.5 V, ID 3.6 A, TJ 25 C
rds_on_2V5_mohm|2|/88/105|1|VGS 2.5 V, ID 3.1 A, TJ 25 C
gfs_S|2|/9/|1|VDS 5 V, ID 3.6 A
ciss_pF|2|/200/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|2|/80/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|2|/50/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|2|/2.4/6.0|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
qgs_nC|2|/0.5/|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
qgd_nC|2|/0.6/|1|VDS 10 V, ID 3.6 A, VGS 4.5 V
td_on_ns|2|/6.5/13|1|VDD 10 V, ID 3.6 A, VGS 4.5 V, RG 6 ohm
tr_ns|2|/12/24|1|as td_on_ns
td_off_ns|2|/12/24|1|as td_on_ns
tf_ns|2|/3/6|1|as td_on_ns
is_A|1|//1.6|1|continuous body diode current
body_diode_vf_V|2|/0.8/1.2|1|VGS 0 V, IS 1.6 A, TJ 25 C
trr_ns|2|/7.1/|1|IF 1.6 A, di/dt 100 A/us
qrr_nC|2|/3.0/|1|IF 1.6 A, di/dt 100 A/us'''),
'FDV303N':dict(file='fdv303n',polarity='N',package=SOT23_ON,pkg_page=6,revision='FDV303N/D, September 2024, Rev. 6',
 temp_drive='VGS 4.5 V, ID 0.5 A',vgs_current='ID 0.5 A',vgs_scale=1000,
 figures=dict(rds_t=(4,2,'Figure 3. On-Resistance Variation with Temperature'),rds_v=(4,3,'Figure 4. On Resistance Variation with Gate-to-Source Voltage'),gate=(5,0,'Figure 7. Gate Charge Characteristics')),
 skip=dict(cap='The axes of the capacitance figure could not be read.'), gate_at='VDS 15 V, ID 0.5 A',
 rows='''vds_max_V|2|//25|1|TA 25 C
vgs_max_V|2|//8|1|TA 25 C; protected gate, the sheet gives one sign
id_A|2|//0.68|1|continuous, TA 25 C
idm_A|2|//2|1|pulsed
pd_W|2|//0.35|1|TA 25 C
tj_max_C|2|-55//150|1|operating and storage temperature
theta_ja_K_W|2|/357/|1|junction to ambient
bvdss_V|3|25//|1|VGS 0 V, ID 250 uA
idss_uA|3|//1|1|VDS 20 V, VGS 0 V
idss_55C_uA|3|//10|1|VDS 20 V, VGS 0 V, TJ 55 C
igss_nA|3|//100|1|VGS 8 V, VDS 0 V
vgs_th_V|3|0.65/0.8/1|1|VDS = VGS, ID 250 uA
rds_on_mohm|3|/0.33/0.45|1000|VGS 4.5 V, ID 0.5 A, TJ 25 C
rds_on_125C_mohm|3|/0.52/0.8|1000|VGS 4.5 V, ID 0.5 A, TJ 125 C
rds_on_2V7_mohm|3|/0.44/0.6|1000|VGS 2.7 V, ID 0.2 A, TJ 25 C
gfs_S|3|/1.45/|1|VDS 5 V, ID 0.5 A
ciss_pF|3|/50/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|3|/28/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|3|/9/|1|VDS 10 V, VGS 0 V, f 1 MHz
td_on_ns|3|/3/6|1|VDD 6 V, ID 0.5 A, VGS 4.5 V, RGEN 50 ohm
tr_ns|3|/8.5/18|1|as td_on_ns
td_off_ns|3|/17/30|1|as td_on_ns
tf_ns|3|/13/25|1|as td_on_ns
qg_nC|3|/1.64/2.3|1|VDS 5 V, ID 0.5 A, VGS 4.5 V
qgs_nC|3|/0.38/|1|VDS 5 V, ID 0.5 A, VGS 4.5 V
qgd_nC|3|/0.45/|1|VDS 5 V, ID 0.5 A, VGS 4.5 V
is_A|3|//0.3|1|continuous body diode current
body_diode_vf_V|3|/0.83/1.2|1|VGS 0 V, IS 0.5 A, TJ 25 C'''),
}
# AOS part: polarity, record whose AOS package drawing it shares
# Nexperia small-signal parts in SOT23 and SOT323, height the outline's maximum
SOT23_NX = {**SOT23_NXP,'body_mm':[2.9,1.3,1.1],'loc':SOT23_NXP['loc'].replace('Body D x E x A middles','Body D x E middles (2.8-3.0 x 1.2-1.4), height the maximum (0.9-1.1), from the package outline of the page before')}
SOT323_NX = dict(name='SOT323 (SC-70, Nexperia)',body_mm=[2.,1.25,1.1],pins={'1':'G','2':'S','3':'D'},lands_mm=[[1,-.65,.925,.6,.55],[2,.65,.925,.6,.55],[3,0,-.925,.6,.55]],
    loc='"Reflow soldering footprint": solder lands 0.6 x 0.55 mm, pins 1 and 2 1.3 apart, rows 1.85 apart. Body D x E middles (1.8-2.2 x 1.15-1.35), height the maximum (0.8-1.1), from the package outline of the page before. '
        'Origin at the pattern centre, y down, drain pad at -y')
def nx_boxes(rds_v,rds_t,cap,gate,diode):
    """The figures the 2N7002PW and BSS138PW sheets share, on pages 7 to 9, each by its frame."""
    lin,log = (lambda a,b:('linear',a,b)),(lambda a,b:('log',a,b))
    return dict(rds_v=(7,rds_v,(lin(0,10),lin(0,6)),2,'Fig 9. Drain-source on-state resistance as a function of gate-source voltage'),
        rds_t=(8,rds_t,(lin(-60,180),lin(0,2.4)),1,'Fig 11. Normalized drain-source on-state resistance as a function of ambient temperature'),
        cap=(8,cap,(log(.1,100),log(1,100)),3,'Fig 13. Input, output and reverse transfer capacitances as a function of drain-source voltage'),
        gate=(9,gate,(lin(0,.8),lin(0,5)),1,'Fig 14. Gate-source voltage as a function of gate charge'),
        diode=(9,diode,(lin(0,1.2),lin(0,1.2)),2,'Fig 16. Source current as a function of source-drain voltage'))
SHEETS.update({
'PMV50EPEAR':dict(maker='Nexperia',file='C478012',polarity='P',package=SOT23_NX,pkg_page=12,revision='30 June 2016, Product data sheet',
 vgs_current='ID 4 A',vgs_t=(25,150),diode_t=(150,25),ends={(8,420,480):(('log!',.1,100),('log!',10,1000))},temp_drive='the figure states no VGS or ID',
 figures=dict(rds_v=(7,4,'Fig. 9. Drain-source on-state resistance as a function of gate-source voltage'),rds_t=(8,2,'Fig. 11. Normalized drain-source on-state resistance as a function of junction temperature'),cap=(8,4,'Fig. 13. Input, output and reverse transfer capacitances as a function of drain-source voltage'),gate=(9,1,'Fig. 14. Gate-source voltage as a function of gate charge'),diode=(9,2,'Fig. 16. Source current as a function of source-drain voltage')),
 rows='''vds_max_V|3|//30|1|TJ 25 C
vgs_max_V|3|-20//20|1|gate-source voltage
id_A|3|//4.2|1|continuous, TA 25 C, VGS 10 V, 6 cm2 drain pad
id_100C_A|3|//2.7|1|continuous, TA 100 C, VGS 10 V, 6 cm2 drain pad
idm_A|3|//16.9|1|TA 25 C, single pulse, 10 us
eas_J|3|//19.5|0.001|TJ 25 C before, ID 1.3 A, unclamped
pd_W|3|//1.2|1|TA 25 C, 6 cm2 drain pad; 480 mW on the standard footprint
is_A|3|//4|1|body diode current, TA 25 C, 6 cm2 drain pad
tj_max_C|3|-55//150|1|junction temperature
theta_ja_K_W|4|/91/104|1|FR-4, single-sided, 6 cm2 drain pad
theta_ja_min_pad_K_W|4|/227/261|1|FR-4, single-sided, standard footprint
theta_jsp_K_W|5|/13/18|1|junction to solder point
bvdss_V|6|30//|1|VGS 0 V, ID 250 uA, TJ 25 C
idss_uA|6|//1|1|VDS 30 V, VGS 0 V, TJ 25 C
igss_nA|6|//10|1000|VGS 20 V, VDS 0 V, TJ 25 C, either sign
igss_10V_nA|6|//2|1000|VGS 10 V, VDS 0 V, TJ 25 C, either sign
vgs_th_V|6|1/2/3|1|VDS = VGS, ID 250 uA, TJ 25 C
gfs_S|6|/13.5/|1|VDS 10 V, ID 4.2 A
rds_on_mohm|6|/35/45|1|VGS 10 V, ID 4.2 A, TJ 25 C
rds_on_150C_mohm|6|/51/67|1|VGS 10 V, ID 4.2 A, TJ 150 C
rds_on_4V5_mohm|6|/49/72|1|VGS 4.5 V, ID 3.3 A, TJ 25 C
rg_ohm|6|/13/|1|f 1 MHz
body_diode_vf_V|6|/0.75/1.2|1|VGS 0 V, IS 4 A
ciss_pF|6|/793/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|6|/134/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|6|/84/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|6|/12.8/19.2|1|VDS 15 V, ID 4.2 A, VGS 10 V
qgs_nC|6|/2.2/|1|VDS 15 V, ID 4.2 A, VGS 10 V
qgd_nC|6|/2.2/|1|VDS 15 V, ID 4.2 A, VGS 10 V
td_on_ns|6|/6/|1|VDS 15 V, VGS 10 V, RG 6 ohm, ID 4.2 A
tr_ns|6|/19/|1|as td_on_ns
td_off_ns|6|/36/|1|as td_on_ns
tf_ns|6|/19/|1|as td_on_ns'''),
'PMV20ENR':dict(maker='Nexperia',file='C456088',polarity='N',package=SOT23_NX,pkg_page=11,revision='5 July 2018, Product data sheet',
 vgs_current='ID 8 A',vgs_scale=1000,vgs_t=(25,150),diode_t=(150,25),ends={(8,420,480):(('log!',.1,100),('log!',10,1000))},temp_drive='the figure states no VGS or ID',notes=['The sheet names the type PMV20EN; the last letter R is the reel suffix of the orderable part.'],
 figures=dict(rds_v=(7,4,'Fig. 9. Drain-source on-state resistance as a function of gate-source voltage'),rds_t=(8,2,'Fig. 11. Normalized drain-source on-state resistance as a function of junction temperature'),cap=(8,4,'Fig. 13. Input, output and reverse transfer capacitances as a function of drain-source voltage'),gate=(9,1,'Fig. 14. Gate-source voltage as a function of gate charge'),diode=(9,2,'Fig. 16. Source current as a function of source-drain voltage')),
 rows='''vds_max_V|3|//30|1|TJ 25 C
vgs_max_V|3|-20//20|1|gate-source voltage
id_A|3|//6|1|continuous, TA 25 C, VGS 10 V, 6 cm2 drain pad
id_5s_A|3|//7.6|1|up to 5 s, TA 25 C, VGS 10 V, 6 cm2 drain pad
id_100C_A|3|//3.8|1|continuous, TA 100 C, VGS 10 V, 6 cm2 drain pad
idm_A|3|//24|1|TA 25 C, single pulse, 10 us
pd_W|3|//1200|0.001|TA 25 C, 6 cm2 drain pad; 510 mW on the standard footprint
is_A|3|//1.1|1|body diode current, TA 25 C, 6 cm2 drain pad
tj_max_C|3|-55//150|1|junction temperature
theta_ja_K_W|5|/88/104|1|FR-4, single-sided, 6 cm2 drain pad
theta_ja_5s_K_W|5|/55/65|1|up to 5 s, FR-4, single-sided, 6 cm2 drain pad
theta_ja_min_pad_K_W|5|/208/245|1|FR-4, single-sided, standard footprint
theta_jsp_K_W|5|/13/18|1|junction to solder point
bvdss_V|6|30//|1|VGS 0 V, ID 250 uA, TJ 25 C
idss_uA|6|//1|1|VDS 30 V, VGS 0 V, TJ 25 C
igss_nA|6|//100|1|VGS 20 V, VDS 0 V, TJ 25 C, either sign
vgs_th_V|6|1/1.5/2|1|VDS = VGS, ID 250 uA, TJ 25 C
gfs_S|6|/13/|1|VDS 10 V, ID 2 A, TJ 25 C
rds_on_mohm|6|/17/21|1|VGS 10 V, ID 6 A, TJ 25 C
rds_on_150C_mohm|6|/27/34|1|VGS 10 V, ID 6 A, TJ 150 C
rds_on_4V5_mohm|6|/21/26|1|VGS 4.5 V, ID 5.4 A, TJ 25 C
rg_ohm|6|/1.7/|1|f 1 MHz
body_diode_vf_V|6|/0.75/1.2|1|VGS 0 V, IS 1.1 A, TJ 25 C
ciss_pF|6|/435/|1|VDS 15 V, VGS 0 V, f 1 MHz
coss_pF|6|/90/|1|VDS 15 V, VGS 0 V, f 1 MHz
crss_pF|6|/35/|1|VDS 15 V, VGS 0 V, f 1 MHz
qg_nC|6|/7.2/10.8|1|VDS 15 V, ID 5 A, VGS 10 V
qgs_nC|6|/1/|1|VDS 15 V, ID 5 A, VGS 10 V
qgd_nC|6|/0.7/|1|VDS 15 V, ID 5 A, VGS 10 V
td_on_ns|6|/9/|1|VDS 15 V, VGS 10 V, RG 6 ohm, ID 5 A
tr_ns|6|/17/|1|as td_on_ns
td_off_ns|6|/9/|1|as td_on_ns
tf_ns|6|/8/|1|as td_on_ns'''),
'BSH205G2R':dict(maker='Nexperia',file='C426799',polarity='P',package=SOT23_NX,pkg_page=12,revision='29 April 2015, Product data sheet',
 vgs_current='ID 2 A',vgs_scale=1000,vgs_t=(25,150),diode_t=(150,25),ends={(8,420,480):(('log!',.1,100),('log!',10,1000))},temp_drive='the figure states no VGS or ID',
 figures=dict(rds_v=(7,4,'Fig. 9. Drain-source on-state resistance as a function of gate-source voltage'),rds_t=(8,2,'Fig. 11. Normalized drain-source on-state resistance as a function of junction temperature'),cap=(8,4,'Fig. 13. Input, output and reverse transfer capacitances as a function of drain-source voltage'),gate=(9,1,'Fig. 14. Gate-source voltage as a function of gate charge'),diode=(9,2,'Fig. 16. Source current as a function of source-drain voltage')),
 rows='''vds_max_V|3|//20|1|TJ 25 C
vgs_max_V|3|-8//8|1|gate-source voltage
id_A|3|//2|1|continuous, TA 25 C, VGS 4.5 V, 6 cm2 drain pad
id_5s_A|3|//2.3|1|up to 5 s, TA 25 C, VGS 4.5 V, 6 cm2 drain pad
id_100C_A|3|//1.2|1|continuous, TA 100 C, VGS 4.5 V, 6 cm2 drain pad
idm_A|3|//8|1|TA 25 C, single pulse, 10 us
pd_W|3|//890|0.001|TA 25 C, 6 cm2 drain pad; 480 mW on the standard footprint
is_A|3|//0.8|1|body diode current, solder point at 25 C
tj_max_C|3|-55//150|1|junction temperature
theta_ja_K_W|4|/120/140|1|FR-4, single-sided, 6 cm2 drain pad
theta_ja_min_pad_K_W|4|/230/260|1|FR-4, single-sided, standard footprint
theta_jsp_K_W|4|/15/20|1|junction to solder point
bvdss_V|6|20//|1|VGS 0 V, ID 250 uA, TJ 25 C
idss_uA|6|//1|1|VDS 20 V, VGS 0 V, TJ 25 C
igss_nA|6|//100|1|VGS 8 V, VDS 0 V, TJ 25 C, either sign
vgs_th_V|6|0.45/0.7/0.95|1|VDS = VGS, ID 250 uA, TJ 25 C
gfs_S|6|/4.5/|1|VDS 10 V, ID 2 A
rds_on_mohm|6|/120/170|1|VGS 4.5 V, ID 2 A, TJ 25 C
rds_on_150C_mohm|6|/168/238|1|VGS 4.5 V, ID 2 A, TJ 150 C
rds_on_2V5_mohm|6|/150/230|1|VGS 2.5 V, ID 1.5 A, TJ 25 C
rds_on_1V8_mohm|6|/200/320|1|VGS 1.8 V, ID 0.6 A, TJ 25 C
rds_on_1V5_mohm|6|/260/600|1|VGS 1.5 V, ID 0.1 A, TJ 25 C
body_diode_vf_V|6|/0.8/1.2|1|VGS 0 V, IS 0.8 A
ciss_pF|6|/418/|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|6|/45/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|6|/34/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|6|/3.7/6.5|1|VDS 10 V, ID 2 A, VGS 4.5 V
qgs_nC|6|/0.6/|1|VDS 10 V, ID 2 A, VGS 4.5 V
qgd_nC|6|/0.8/|1|VDS 10 V, ID 2 A, VGS 4.5 V
td_on_ns|6|/5/|1|VDS 10 V, VGS 4.5 V, RG 6 ohm, ID 2 A
tr_ns|6|/14/|1|as td_on_ns
td_off_ns|6|/43/|1|as td_on_ns
tf_ns|6|/16/|1|as td_on_ns'''),
'BSS138PW,115':dict(maker='Nexperia',file='C193366',polarity='N',package=SOT323_NX,pkg_page=12,revision='Rev. 1 — 2 November 2010, Product data sheet',
 vgs_current='ID 0.3 A',vgs_scale=1000,vgs_t=(25,150),diode_t=(150,25),temp_drive='the figure states no VGS or ID',boxes=nx_boxes((340.9,443.5,500.7,603.3),(340.9,141.8,500.7,301.6),(340.9,430.5,500.7,590.3),(93.7,139.8,253.5,299.6),(217.3,391.5,377.1,551.3)),
 rows='''vds_max_V|2|//60|1|TA 25 C
vgs_max_V|2|//±20|1|TA 25 C
id_A|2|//320|0.001|continuous, TA 25 C, VGS 10 V, 1 cm2 drain pad
id_100C_A|2|//200|0.001|continuous, TA 100 C, VGS 10 V, 1 cm2 drain pad
idm_A|2|//1.2|1|TA 25 C, single pulse, 10 us
pd_W|3|//310|0.001|TA 25 C, 1 cm2 drain pad; 260 mW on the standard footprint
is_A|3|//280|0.001|body diode current, TA 25 C, 1 cm2 drain pad
tj_max_C|3|//150|1|junction temperature
theta_ja_K_W|4|/350/400|1|FR-4, single-sided, 1 cm2 drain pad
theta_ja_min_pad_K_W|4|/415/480|1|FR-4, single-sided, standard footprint
theta_jsp_K_W|4|//150|1|junction to solder point
bvdss_V|6|60//|1|VGS 0 V, ID 10 uA
idss_uA|6|//1|1|VDS 60 V, VGS 0 V, TJ 25 C
idss_150C_uA|6|//10|1|VDS 60 V, VGS 0 V, TJ 150 C
igss_nA|6|//100|1|VGS 20 V, VDS 0 V, either sign
vgs_th_V|6|0.9/1.2/1.5|1|VDS = VGS, ID 250 uA
gfs_S|6|/700/|0.001|VDS 10 V, ID 0.2 A
rds_on_mohm|6|/0.9/1.6|1000|VGS 10 V, ID 0.3 A, TJ 25 C
rds_on_5V_mohm|6|/1/2|1000|VGS 5 V, ID 0.05 A, TJ 25 C
body_diode_vf_V|6|0.47/0.75/1.1|1|VGS 0 V, IS 0.115 A
ciss_pF|6|/38/50|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|6|/7/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|6|/4/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|6|/0.72/0.8|1|VDS 30 V, ID 0.3 A, VGS 4.5 V
qgs_nC|6|/0.14/|1|VDS 30 V, ID 0.3 A, VGS 4.5 V
qgd_nC|6|/0.24/|1|VDS 30 V, ID 0.3 A, VGS 4.5 V
td_on_ns|6|/2/6|1|VDS 50 V, RL 250 ohm, VGS 10 V, RG 6 ohm
tr_ns|6|/3/|1|as td_on_ns
td_off_ns|6|/9/20|1|as td_on_ns
tf_ns|6|/4/|1|as td_on_ns'''),
'2N7002PW,115':dict(maker='Nexperia',file='C255579',polarity='N',package=SOT323_NX,pkg_page=12,revision='Rev. 02 — 29 July 2010, Product data sheet, behind a cover page of 2017',
 vgs_current='ID 0.5 A',vgs_scale=1000,vgs_t=(25,150),diode_t=(150,25),temp_drive='the figure states no VGS or ID',boxes=nx_boxes((341.3,403.,501.3,563.),(341.3,114.9,501.3,274.9),(341.3,400.,501.3,560.),(93.8,114.9,253.8,274.9),(217.5,361.,377.5,521.)),
 rows='''vds_max_V|3|//60|1|TA 25 C
vgs_max_V|3|-20//20|1|gate-source voltage
id_A|3|//310|0.001|continuous, TA 25 C, VGS 10 V, 1 cm2 drain pad
id_100C_A|3|//240|0.001|continuous, TA 100 C, VGS 10 V, 1 cm2 drain pad
idm_A|3|//1.2|1|TA 25 C, single pulse, 10 us
pd_W|3|//310|0.001|TA 25 C, 1 cm2 drain pad; 260 mW on the standard footprint
is_A|3|//310|0.001|body diode current, TA 25 C, 1 cm2 drain pad
tj_max_C|3|//150|1|junction temperature
theta_ja_K_W|5|/350/400|1|FR-4, single-sided, 1 cm2 drain pad
theta_ja_min_pad_K_W|5|/415/480|1|FR-4, single-sided, standard footprint
theta_jsp_K_W|5|//150|1|junction to solder point
bvdss_V|6|60//|1|VGS 0 V, ID 10 uA, TJ 25 C
idss_uA|6|//1|1|VDS 60 V, VGS 0 V, TJ 25 C
idss_150C_uA|6|//10|1|VDS 60 V, VGS 0 V, TJ 150 C
igss_nA|6|//100|1|VGS 20 V, VDS 0 V, TJ 25 C, either sign
vgs_th_V|6|1.1/1.75/2.4|1|VDS = VGS, ID 250 uA, TJ 25 C
gfs_S|6|/400/|0.001|VDS 10 V, ID 0.2 A
rds_on_mohm|6|/1/1.6|1000|VGS 10 V, ID 0.5 A, TJ 25 C
rds_on_5V_mohm|6|/1.3/2|1000|VGS 5 V, ID 0.05 A, TJ 25 C
body_diode_vf_V|6|0.47/0.75/1.1|1|VGS 0 V, IS 0.115 A
ciss_pF|6|/30/50|1|VDS 10 V, VGS 0 V, f 1 MHz
coss_pF|6|/7/|1|VDS 10 V, VGS 0 V, f 1 MHz
crss_pF|6|/4/|1|VDS 10 V, VGS 0 V, f 1 MHz
qg_nC|6|/0.6/0.8|1|VDS 30 V, ID 0.3 A, VGS 4.5 V
qgs_nC|6|/0.2/|1|VDS 30 V, ID 0.3 A, VGS 4.5 V
qgd_nC|6|/0.2/|1|VDS 30 V, ID 0.3 A, VGS 4.5 V
td_on_ns|6|/3/6|1|VDS 50 V, RL 250 ohm, VGS 10 V, RG 6 ohm
tr_ns|6|/4/|1|as td_on_ns
td_off_ns|6|/10/20|1|as td_on_ns
tf_ns|6|/5/|1|as td_on_ns'''),
'IRF510PBF':dict(maker='Vishay',file='C727603',polarity='N',pkg_page=7,leads='GDS',revision='S15-2693-Rev. C, 16-Nov-15, document 91015',
 package=dict(name='TO-220AB (Vishay TO-220-1)',body_mm=[10.24,4.445,15.85],loc='package information 66542, 14-Dec-15: E 9.96-10.52 and A 4.24-4.65 (middles), D 14.33-15.85 (maximum, tab included); leads in line, e 2.41-2.67, b 0.69-1.02 x c 0.36-0.61 mm',
    note='Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is the drain.'),
 diode_t=(175,25),temp='10/5.6',skip=dict(rds_v='The sheet has no figure of RDS(on) against gate voltage.',gate='Fig. 6 draws three curves, for VDS 20 V, 50 V and 80 V, that share most of their length; not digitized.'),
 boxes=dict(rds_t=(3,(378.82,119.52,534.86,251.85),(('linear',-60,180),('linear',0,3)),1,'Fig. 4 - Normalized On-Resistance vs. Temperature'),
    cap=(3,(381.26,323.96,537.28,456.3),(('log',1,50),('linear',0,400)),3,'Fig. 5 - Typical Capacitance vs. Drain-to-Source Voltage'),
    diode=(4,(112.75,102.66,268.79,234.87),(('linear',.5,1.2),('log',.0431,8)),2,'Fig. 7 - Typical Source-Drain Diode Forward Voltage')),
 rows='''vds_max_V|1|//100|1|TC 25 C
vgs_max_V|1|//± 20|1|TC 25 C
id_A|1|//5.6|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//4.0|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//20|1|pulse width limited by the junction temperature
eas_J|1|//75|0.001|VDD 25 V, TJ 25 C before, L 4.8 mH, RG 25 ohm, IAS 5.6 A
pd_W|1|//43|1|TC 25 C
is_A|2|//5.6|1|body diode current, continuous
tj_max_C|1|-55//175|1|operating junction and storage
theta_jc_K_W|2|//3.5|1|junction to case (drain tab)
theta_ja_K_W|2|//62|1|junction to ambient
theta_cs_K_W|2|/0.50/|1|case to sink, flat, greased
bvdss_V|2|100//|1|VGS 0 V, ID 250 uA
idss_uA|2|//25|1|VDS 100 V, VGS 0 V, TJ 25 C
idss_150C_uA|2|//250|1|VDS 80 V, VGS 0 V, TJ 150 C
igss_nA|2|//100|1|VGS 20 V, either sign
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
gfs_S|2|1.3//|1|VDS 50 V, ID 3.4 A
rds_on_mohm|2|//0.54|1000|VGS 10 V, ID 3.4 A, TJ 25 C
body_diode_vf_V|2|//2.5|1|VGS 0 V, IS 5.6 A, TJ 25 C
trr_ns|2|/100/200|1|IF 5.6 A, dI/dt 100 A/us, TJ 25 C
qrr_nC|2|/0.44/0.88|1000|IF 5.6 A, dI/dt 100 A/us, TJ 25 C
ciss_pF|2|/180/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/81/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/15/|1|VDS 25 V, VGS 0 V, f 1 MHz
qg_nC|2|//8.3|1|VDS 80 V, ID 5.6 A, VGS 10 V
qgs_nC|2|//2.3|1|VDS 80 V, ID 5.6 A, VGS 10 V
qgd_nC|2|//3.8|1|VDS 80 V, ID 5.6 A, VGS 10 V
td_on_ns|2|/6.9/|1|VDD 50 V, ID 5.6 A, RG 24 ohm, RD 8.4 ohm
tr_ns|2|/16/|1|as td_on_ns
td_off_ns|2|/15/|1|as td_on_ns
tf_ns|2|/9.4/|1|as td_on_ns'''),
'IRF740PBF':dict(maker='Vishay',file='C2570',polarity='N',pkg_page=8,leads='GDS',revision='S11-0507-Rev. C, 21-Mar-11, document 91054',
 package=dict(name='TO-220AB (Vishay outline 5471)',body_mm=[10.275,4.45,15.49],loc='package information T14-0413-Rev. P, 16-Jun-14: E 10.04-10.51 and A 4.25-4.65 (middles), D 14.85-15.49 (maximum, tab included); leads in line, e 2.41-2.67, b 0.69-1.01 x c 0.36-0.61 mm',
    note='Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is the drain.'),
 diode_t=(150,25),temp='10/10',skip=dict(rds_v='The sheet has no figure of RDS(on) against gate voltage.',gate='Fig. 6 draws three curves, for VDS 80 V, 200 V and 320 V, that share much of their length; not digitized.',cap='Fig. 5 contradicts the table: at 25 V it draws a reverse transfer capacitance of about 45 pF, the table gives 120 pF typical. The table is kept and the figure not taken over.'),
 boxes=dict(rds_t=(3,(378.11,389.66,533.72,522.86),(('linear',-60,160),('linear',0,3)),1,'Fig. 4 - Normalized On-Resistance vs. Temperature'),
    diode=(4,(375.24,120.91,531.09,254.37),(('linear',.5,1.5),('log',.1,42.4)),2,'Fig. 7 - Typical Source-Drain Diode Forward Voltage')),
 rows='''vds_max_V|1|//400|1|TC 25 C
vgs_max_V|1|//± 20|1|TC 25 C
id_A|1|//10|1|continuous, TC 25 C, VGS 10 V
id_100C_A|1|//6.3|1|continuous, TC 100 C, VGS 10 V
idm_A|1|//40|1|pulse width limited by the junction temperature
eas_J|1|//520|0.001|VDD 50 V, TJ 25 C before, L 9.1 mH, RG 25 ohm, IAS 10 A
pd_W|1|//125|1|TC 25 C
is_A|2|//10|1|body diode current, continuous
tj_max_C|1|-55//150|1|operating junction and storage
theta_jc_K_W|2|//1.0|1|junction to case (drain tab)
theta_ja_K_W|2|//62|1|junction to ambient
theta_cs_K_W|2|/0.50/|1|case to sink, flat, greased
bvdss_V|2|400//|1|VGS 0 V, ID 250 uA
idss_uA|2|//25|1|VDS 400 V, VGS 0 V, TJ 25 C
idss_125C_uA|2|//250|1|VDS 320 V, VGS 0 V, TJ 125 C
igss_nA|2|//100|1|VGS 20 V, either sign
vgs_th_V|2|2.0//4.0|1|VDS = VGS, ID 250 uA
gfs_S|2|5.8//|1|VDS 50 V, ID 6.0 A
rds_on_mohm|2|//0.55|1000|VGS 10 V, ID 6.0 A, TJ 25 C
body_diode_vf_V|2|//2.0|1|VGS 0 V, IS 10 A, TJ 25 C
trr_ns|2|/370/790|1|IF 10 A, dI/dt 100 A/us, TJ 25 C
qrr_nC|2|/3.8/8.2|1000|IF 10 A, dI/dt 100 A/us, TJ 25 C
ciss_pF|2|/1400/|1|VDS 25 V, VGS 0 V, f 1 MHz
coss_pF|2|/330/|1|VDS 25 V, VGS 0 V, f 1 MHz
crss_pF|2|/120/|1|VDS 25 V, VGS 0 V, f 1 MHz
qg_nC|2|//63|1|VDS 320 V, ID 10 A, VGS 10 V
qgs_nC|2|//9.0|1|VDS 320 V, ID 10 A, VGS 10 V
qgd_nC|2|//32|1|VDS 320 V, ID 10 A, VGS 10 V
td_on_ns|2|/14/|1|VDD 200 V, ID 10 A, RG 9.1 ohm, RD 20 ohm
tr_ns|2|/27/|1|as td_on_ns
td_off_ns|2|/50/|1|as td_on_ns
tf_ns|2|/24/|1|as td_on_ns'''),
})
AOS = {'AO3401A':('P','AO3400A'),'AO3407A':('P','AO3400A'),'AO3402':('N','AO3400A'),'AO3404A':('N','AO3400A'),'AO3406':('N','AO3400A'),
       'AO3413':('P','AO3400A'),'AO3415A':('P','AO3400A'),'AO3422':('N','AO3400A'),
       'AO3409':('P','AO3400A'),'AO3414':('N','AO3400A'),'AO3416':('N','AO3400A'),'AO3418':('N','AO3400A'),'AO3419':('P','AO3400A'),'AO3420':('N','AO3400A'),
       'AO3421E':('P','AO3400A'),'AO3423':('P','AO3400A'),'AO3434A':('N','AO3400A'),'AO4403':('P','SO8'),'AO4404B':('N','SO8'),'AO4407A':('P','SO8'),
       'AO4409':('P','SO8'),'AO4419':('P','SO8'),'AO4421':('P','SO8'),'AO4435':('P','SO8'),'AO4468':('N','SO8'),'AO4484':('N','SO8'),'AO6401A':('P','TSOP6'),
       'AOD2922':('N','TO252'),'AOD407':('P','TO252'),'AOD409':('P','TO252'),'AOD4184A':('N','TO252'),'AOD4186':('N','TO252'),'AOD442':('N','TO252'),
       'AOD444':('N','TO252'),'AOD482':('N','TO252'),'AON6236':('N','DFN5x6'),'AON6240':('N','DFN5x6'),'AON6260':('N','DFN5x6'),'AON6290':('N','DFN5x6'),
       'AON6403':('P','DFN5x6'),'AON6407':('P','DFN5x6'),'AON6411':('P','DFN5x6'),'AON6413':('P','DFN5x6'),'AON6508':('N','DFN5x6'),'AON6516':('N','DFN5x6'),
       'AON7232':('N','DFN3.3x3.3'),'AON7246':('N','DFN3x3'),'AON7254':('N','DFN3.3x3.3'),'AON7296':('N','DFN3x3'),'AON7401':('P','DFN3x3'),
       'AON7403':('P','DFN3x3'),'AON7405':('P','DFN3.3x3.3'),'AON7407':('P','DFN3x3'),'AON7408':('N','DFN3x3'),'AON7418':('N','DFN3.3x3.3'),
       'AON7421':('P','DFN3.3x3.3'),'AON7423':('P','DFN3.3x3.3'),'AON7430':('N','DFN3x3'),'AON7506':('N','DFN3x3'),'AON7528':('N','DFN3.3x3.3'),
       'AONR21307':('P','DFN3x3')}
# Added later: `family` starts with the maker and the technology in the sheet's own words (aos_family)
AOS_GROUPS = {('N','AO3400A'):'AO3442',('P','AO3400A'):'AO3407 AO3415',
 ('N','SO8'):'AO4264E AO4292 AO4294 AO4296 AO4406A AO4430 AO4466 AO4480 AO4486',('P','SO8'):'AO4447A AO4453 AO4485',
 ('N','TO252'):'AOD256 AOD294A AOD296A AOD4126 AOD4130 AOD4132 AOD478 AOD66923',('P','TO252'):' AOD413A AOD4185',
 ('N','DFN5x6'):'AON6226 AON6242 AON6246 AON6250 AON6264E AON6266E AON6276 AON6278 AON6280 AON6284 AON6292 AON6294 AON6298 AON6360 AON6362 AON6380 AON6382 AON6384 AON6500 AON6504 AON6510 AON6512 AON6520 AON6522 AON6532 AON6536 AON6552',
 ('N','DFN3x3'):'AON7240 AON7262E AON7380 AON7400B AON7404G AON7422E AON7502 AON7508 AON7516 AON7522E AON7548 AON7752',('P','DFN3x3'):'AON7409',
 ('N','DFN3.3x3.3'):' AON7244 AON7280 AON7290 AON7292 AON7318'}
AOS_LATER = {n:k for k,names in AOS_GROUPS.items() for n in names.split()}
AOS.update(AOS_LATER)
AOS_OPTIONS = {**{k:dict(raster=True) for k in ('AO4409','AON6413','AON6508','AON7232','AON7246','AON7405')},
               'AO3416':dict(ambiguities=[dict(kind='figure',keys=['vgs_plateau_V','gate_charge','rds_on_1V8_mohm'],
                    says='Figure 7 on p. 4 draws the flat part of the gate charge at about 2.9 V for ID 6.5 A, but the table specifies RDS(on) at VGS 1.8 V and 5 A, '
                         'and Figure 2 on p. 3 reaches 6.5 A at about 1.35 V (VDS 5 V, 25 C)',
                    used='vgs_plateau_V and gate_charge hold what Figure 7 draws. For a simulation or a switching time use a plateau of about 1.35 V, the gate voltage at which Figure 2 carries the test current: '
                         'the gate cannot stand at 2.9 V while the drain falls if the channel carries 6.5 A at 1.35 V.')]),
               'AO4485':dict(gate_at='VDS 15 V, ID 10 A'),
               'AO4407A':dict(skip=dict(rds_t='The curve starts at 50 C.')),
               **{k:dict(rules=True,ribbons=True) for k in 'AO3415 AO4292 AO4296 AO4406A AON6360 AON6504 AON6536 AON7422E AON6226 AON6246 AON6276 AON6362 AON6384 AON6510 AON6520 AON6532 AON7244 AON7262E AON7400B AON7409 AON7548 AON7752'.split()}}
PINS8 = {**{str(i):'S' for i in (1,2,3)},'4':'G',**{str(i):'D' for i in (5,6,7,8)}}
PAD8 = {**PINS8,'9':'D (exposed drain pad)'}
PKG_AOS = 'https://www.aosmd.com/sites/default/files/res/'



def dfn(pitch,w,finger,total,lead,top,body,wide):
    """Four leads `w` wide along the bottom; a drain land, its body `body` high and `wide` wide, with four fingers `top` long above it."""
    x,r = [(k-1.5)*pitch for k in range(4)],lambda v:round(v,4)
    return ([[k+1,r(x[k]),r(total/2-lead/2),w,lead] for k in range(4)]+[[5+k,r(x[3-k]),r(-total/2+top/2),finger,top] for k in range(4)]+[[9,0,r(-total/2+top+body/2),wide,body]])


def aos_page(cache,name):
    """(file, address, names of the package drawings it links) of the maker's product page of a part, or None where there is none."""
    page = cache/'aos/prod'/f'{name}.html'
    if not page.exists():
        return None
    said = page.read_text(errors='replace').replace('\\/','/')
    if re.search(r'(?i)href="[^"]*(?:spice|\.lib|\.zip)[^"]*"',said):
        raise ValueError(f'{page.name} lists a model')
    return page,re.search(r'rel="canonical" href="([^"]+)"',said)[1],set(re.findall(r'res/((?:package|packaging_information)/[^"/]+\.pdf)',said))


# AOS package drawings: file, address, words it must print, package
AOS_PACKAGE = {
 'SO8':('packaging_information/SO8.pdf','PO-00004, Version L','2.20 5.74 2.87 1.27 0.80 0.635',dict(name='SO-8 (SOP-8L, AOS PO-00004)',body_mm=[4.9,3.9,1.75],pins=PINS8,
    lands_mm=[[i+1,round(-1.905+1.27*i,3),2.87,.8,2.2] for i in range(4)]+[[5+i,round(1.905-1.27*i,3),-2.87,.8,2.2] for i in range(4)],
    loc='PO-00004 "Recommended land pattern": pads 0.80 x 2.20 mm, pitch 1.27, rows 5.74 apart. Body D x E nominal, height A maximum. Origin at the package centre, y down, pins 1-4 along the bottom from the left')),
 'TSOP6':('packaging_information/TSOP6.pdf','PO-00002, Version I','0.80 0.95 0.63 2.40',dict(name='TSOP-6 (AOS PO-00002)',body_mm=[2.9,1.6,1.25],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D'},
    lands_mm=[[i+1,round(-.95+.95*i,3),1.2,.63,.8] for i in range(3)]+[[4+i,round(.95-.95*i,3),-1.2,.63,.8] for i in range(3)],
    loc='PO-00002 "Recommended land pattern": pads 0.63 x 0.80 mm, pitch 0.95, rows 2.40 apart. Body D x E1 nominal, height A maximum. Origin at the package centre, y down, pins 1-3 along the bottom from the left')),
 'TO252':('package/TO252.pdf','PO-00009, Version X','6.25 6.80 6.60 1.50 3.00 2.286',dict(name='TO-252 (DPAK, AOS PO-00009)',body_mm=[6.604,6.096,2.4],pins={'1':'G','2':'D','3':'S','4':'D (tab)'},
    lands_mm=[[1,-2.286,4.25,1.5,3.],[3,2.286,4.25,1.5,3.],[4,0,-2.35,6.25,6.8]],
    loc='PO-00009 "Recommended land pattern": tab at least 6.25 x 6.80 mm, leads at least 1.50 x 3.00 mm at 4.572, 6.60 between tab and lead centres. Body E x D nominal, height A maximum. Lead 2 is cut short and has no land. '
        'Origin at the middle of the pattern, y down')),
 # three outlines of the 8-lead DFN sizes; the product page of each part names the one it has (aos_page)
 'DFN5x6':('package/DFN5x6_8L_EP1_P_0.pdf','PO-00044, Version I','4.60 0.77 4.12 6.15 1.60',dict(name='DFN 5 x 6 mm (DFN5x6_8L_EP1_P, AOS PO-00044), 8 leads with a drain pad',body_mm=[5.55,5.2,1.0],pins=PAD8,
    lands_mm=dfn(1.27,.5,.5,6.15,.65,.55,4.12,4.6),loc='PO-00044 "Recommended land pattern": leads 0.50 x 0.65 at 1.27, 6.15 over all; drain land 4.60 wide, 4.12 high and with four fingers 0.50 x 0.55. Body E x D nominal without the leads (E1 6.05 over them), '
        'height A maximum. Origin at the middle of the pattern, y down, pins 1-4 along the bottom from the left')),
 'DFN3x3':('packaging_information/DFN3x3A_8L_EP1_P.pdf','PO-00047, Version I','2.450 0.430 0.380 3.300 1.400',dict(name='DFN 3 x 3 mm (DFN3x3A_8L_EP1_P, AOS PO-00047), 8 leads with a drain pad',body_mm=[3.0,3.0,.9],pins=PAD8,
    lands_mm=[*dfn(.65,.35,.4,3.3,.5,.3,1.98,2.45),[9,0,0,3.21,.43]],loc='PO-00047 "Recommended land pattern": leads 0.35 x 0.50 at 0.65, 3.30 over all; drain land 2.45 wide and 2.28 high with its four fingers 0.40 x 0.30, and a bar 0.43 high that reaches 0.38 beyond it on both sides. '
        'Body D x E nominal without the leads (E1 3.20 over them), height A maximum. Origin at the middle of the pattern, y down, pins 1-4 along the bottom from the left')),
 'DFN3.3x3.3':('packaging_information/DFN3.3x3.3_8L_EP1_S.pdf','PO-00093, Version H','2.45 0.25 0.40 3.40 1.425',dict(name='DFN 3.3 x 3.3 mm (DFN3.3x3.3_8L_EP1_S, AOS PO-00093), 8 leads with a drain pad',body_mm=[3.3,3.3,.8],pins=PAD8,
    lands_mm=dfn(.65,.35,.4,3.4,.55,.35,1.93,2.45),loc='PO-00093 "Recommended land pattern": leads 0.35 x 0.55 at 0.65, 3.40 over all; drain land 2.45 wide and 2.28 high with its four fingers 0.40 x 0.35. Body D x E nominal, height A maximum. '
        'Origin at the middle of the pattern, y down, pins 1-4 along the bottom from the left')),
 'AO3400A':('package/SOT23.pdf','PO-00001, Version N','0.80 2.40 0.95 1.25',dict(name='SOT23 (SOT-23-3, AOS PO-00001)',body_mm=[2.9,1.6,1.25],pins={'1':'G','2':'S','3':'D'},lands_mm=[[1,-.95,1.2,.8,.8],[2,.95,1.2,.8,.8],[3,0.,-1.2,.8,.8]],
    loc='PO-00001 "Recommended land pattern": pads 0.80 x 0.80 mm, two at +/-0.95 and one on the centre line, rows 2.40 apart. Body D x E1 nominal, height A maximum. Origin at the package centre, y down, drain pad up as in the top view of the sheet',
    note='The sheet prints no pin numbers: its view puts G at the pin-1 corner, S beside it and D alone on the opposite side, the usual SOT-23 1 = G, 2 = S, 3 = D.')),
}
CAPTION = dict(rds_t=r'(On.Resistance|RDS).*(Temperature|Junction)',rds_v=r'On.?.Resistance.*Gate.?(-|to|−).*Source',cap=r'Capacitance',
               gate=r'(Gate.?Charge|Total Charge)',diode=r'(Body.Diode|Diode Forward)',transfer=r'Transfer Char')
AOS_CAPTION = dict(rds_t='Figure 4: On-Resistance vs. Junction Temperature',rds_v='Figure 5: On-Resistance vs. Gate-Source Voltage',
                   diode='Figure 6: Body-Diode Characteristics',gate='Figure 7: Gate-Charge Characteristics',cap='Figure 8: Capacitance Characteristics')
EXACT = 'vector path vertices read from the PDF figure (tools/parts/figvec.py), axes fitted to the grid lines; '
sig = lambda x,n=4:float(f'{x:.{n}g}')


# Figure 4 of the AOS sheets, on-resistance against temperature: the printed gate voltage and drain current of each line, the
# highest line at the hot end first. Every one of these figures was looked at; `?` where the figure gives no current, `&` where it
# names more curves than it has lines.
AOS_TEMP = dict((a.strip(),b.strip()) for a,b in (x.split(':') for x in '''
 AO3401A: 10/4 4.5/3.5&2.5/2.5, AO3402: 4.5/3 10/4 2.5/2, AO3406: 10/3.6 4.5/2.8, AO3407: 10/4.1 4.5/3, AO3407A: 10/4.3 4.5/3, AO3409: 10/2.6 4.5/2, AO3413: 2.5/2.6 4.5/3 1.8/1, AO3414:
 1.8/2.5 2.5/2.8 4.5/3, AO3415: 4.5/4 2.5/4 1.8/2, AO3415A: 4.5/4 2.5/4 1.8/2, AO3416: 2.5/5.5 1.8/5 4.5/6.5, AO3418: 4.5/3.5 10/3.8 2.5/1, AO3419: 10/3.5 4.5/3 2.5/1, AO3420: 4.5/5 2.5/4
 1.8/2 10/6, AO3421E: 10/3 4.5/2, AO3422: 4.5/? 2.5/?, AO3423: 4.5/2 10/2 2.5/1, AO3434A: 4.5/3 10/4 2.5/2, AO3442: 10/1 4.5/0.8, AO4264E: 10/13.5 4.5/11.5, AO4292: 10/8 4.5/6, AO4294:
 10/11.5 4.5/9.5, AO4296: 10/13.5 4.5/10.5, AO4403: 4.5/4 10/6 2.5/2, AO4404B: 4.5/8.5 10/8.5, AO4406A: 10/12 4.5/10, AO4419: 10/9.7 4.5/7, AO4421: 10/6.2 4.5/5, AO4430: 4.5/18&10/18, AO4435:
 10/10 20/11 5/5, AO4447A: 10/18.5 4.5/16, AO4453: 2.5/6 3.3/7 4.5/9 1.8/4 1.5/1, AO4466: 10/? 4.5/?, AO4468: 4.5/9 10/10.5, AO4480: 10/14 4.5/5, AO4484: 10/10 4.5/8, AO4485: 10/10 4.5/7.5,
 AO4486: 10/3 4.5/3, AO6401A: 10/5 4.5/4 2.5/1, AOD256: 10/10 4.5/8, AOD2922: 10/5 4.5/3, AOD294A: 10/20 4.5/20, AOD296A: 10/20 4.5/20, AOD407: 10/12 4.5/8, AOD409: 10/20 4.5/20, AOD4126:
 10/20 7/15, AOD4130: 10/20 4.5/20, AOD4132: 10/20 4.5/20, AOD413A: 10/12 4.5/8, AOD4184A: 10/20 4.5/15, AOD4185: 10/20 4.5/15, AOD4186: 10/20 4.5/15, AOD442: 10/20 4.5/20, AOD444: 10/12
 4.5/6, AOD478: 10/4.5 4.5/3, AOD482: 10/10 4.5/10, AOD66923: 10/20 4.5/20, AON6226: 10/20 4.5/20, AON6236: 10/20 4.5/20, AON6240: 10/20 4.5/20, AON6242: 10/20 4.5/16, AON6246: 10/20 4.5/20,
 AON6250: 10/20 6/20, AON6260: 10/20 4.5/20, AON6264E: 10/20 4.5/20, AON6266E: 10/20 4.5/18, AON6276: 10/20 6/20, AON6278: 10/20 6/?, AON6280: 10/20 6/20, AON6284: 10/20 6/20, AON6290: 10/20
 6/20, AON6292: 10/20 6/20, AON6294: 10/20 6/20, AON6298: 10/20 6/20, AON6360: 10/20 4.5/20, AON6362: 10/20 4.5/20, AON6380: 10/20 4.5/20, AON6382: 10/20 4.5/20, AON6384: 10/20 4.5/20,
 AON6403: 10/20 4.5/20, AON6407: 10/20 6/20, AON6411: 10/20 4.5/20 2.5/20, AON6500: 10/20 4.5/20, AON6504: 10/20 4.5/20, AON6510: 10/20 4.5/20, AON6512: 10/20 4.5/20, AON6516: 10/20 4.5/20,
 AON6520: 10/20 4.5/20, AON6522: 10/20 4.5/20, AON6532: 10/20 4.5/20, AON6536: 10/20 4.5/20, AON6552: 10/20 4.5/20, AON7240: 10/20 4.5/15, AON7244: 10/20 4.5/16, AON7254: 10/5 4.5/2,
 AON7262E: 10/20 4.5/18, AON7280: 10/20 6/16, AON7290: 10/15 6/12, AON7292: 10/9 4.5/7, AON7296: 10/5 4.5/3, AON7318: 10/20 4.5/20, AON7380: 10/20 4.5/20, AON7400B: 10/18 4.5/18, AON7401:
 10/9 6/7, AON7403: 10/8 5/5, AON7404G: 4.5/20 2.5/18, AON7407: 4.5/14 2.5/13 1.8/11, AON7408: 10/? 4.5/?, AON7409: 10/16 4.5/10, AON7418: 10/20 4.5/20, AON7421: 10/20 4.5/20&2.5/20,
 AON7422E: 10/20 4.5/16, AON7423: 4.5/20 2.5/20 1.8/20 1.5/20, AON7430: 10/20 4.5/20, AON7502: 10/20 6/20, AON7506: 10/12 4.5/10, AON7508: 10/20 4.5/20, AON7516: 10/20 4.5/20, AON7522E: 10/20
 4.5/16, AON7528: 10/20 4.5/20, AON7548: 10/20 4.5/15, AON7752: 10/16 4.5/10, AONR21307: 10/17 4.5/13'''.replace('\n',' ').split(',')))


@functools.lru_cache(None)
def text(pdf,page):
    out = subprocess.run(['pdftotext','-layout','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    return re.sub('[−–‐‑－]','-',out).replace('．','.')


def page_count(pdf):
    return int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],capture_output=True,text=True).stdout)[1])


def digits(v):
    """Pattern of a number as sheets print it: 1.23 also as 1,23 and 1234 also as 1,234. Three digits after a comma are thousands, except behind a
    leading 0: 1.234 is not found in 1,234."""
    v = v.lstrip('-')
    if ',' in v:
        return re.escape(v)
    whole,_,part = v.partition('.')
    if part:
        return whole+('[.,]' if len(part)!=3 or whole in ('','0') else r'\.')+part
    return re.sub(r'(?<=\d)(?=(?:\d{3})+$)',',?',whole)


def declared(pdf,rows):
    """The params of a declared table; each number must be printed on its page."""
    out,pages = {},{}
    for line in rows.splitlines():
        key,page,values,scale,cond = line.split('|')
        page,scale = int(page),float(scale)
        body = pages.setdefault(page,text(pdf,page))
        value,both = {},'±' in values
        for name,v in zip(('min','typ','max'),values.replace('±','').split('/')):
            if v:
                if not re.search(rf'(?<!\d)(?<!\d\.){digits(v)}(?![\d]|\.\d)',body):
                    raise ValueError(f'{key}: {v} is not printed on p. {page}')
                value[name] = sig(float(v.replace(',','').replace(' ',''))*scale,6)      # 1,100 and 1. 1 as sheets print them
        if both:
            value['min'] = -value['max']
        out[key] = {**value,'cond':cond,'src':'ds','loc':f'p. {page} '+('ratings' if key in ('vds_max_V','vgs_max_V','id_A','idm_A','pd_W','tj_max_C','eas_J') else 'thermal characteristics' if key.startswith('theta') else 'electrical characteristics')}
    return out


def aos_rows(pdf):
    """The params of an AOS sheet: absolute maximum and thermal tables (p. 1), electrical table (p. 2)."""
    one,two = text(pdf,1),text(pdf,2)
    P,extra = {},[]
    n = r'-?(\d+(?:\.\d+)?)'
    def put(key,cond,loc,**v):
        P[key] = {**{k:x for k,x in v.items() if x is not None},'cond':cond,'src':'ds','loc':loc}
    def one_of(pattern,s=one):
        m = re.search(pattern,s)
        if not m:
            raise ValueError('not found: '+pattern)
        return [None if g is None else float(g) for g in m.groups()]
    r = 'p. 1 Absolute Maximum Ratings'
    put('vds_max_V','TA 25 C',r,max=one_of(rf'Drain-Source Voltage\s+VDS\s+{n}')[0])
    v = one_of(rf'Gate-Source Voltage\s+VGS\s+±\s*{n}')[0]
    put('vgs_max_V','TA 25 C',r,min=-v,max=v)
    # the footnotes say which junction-to-ambient value the board ratings use; some name none
    note = re.search(r'(?i)power dissipation PD(?:SM)? is based on(?! TJ\(MAX\)=1[57]\d°C, using junction-to-case).{0,90}',' '.join((one+two).split()))
    brief = ', RthJA for t <= 10 s' if note and re.search(r'≤ ?10 ?s',note[0]) else ', steady state RthJA' if note and 'steady' in note[0] else ''
    if 'TC=25' in one:                               # rated on a held case; the figures with TA are the board values
        at = lambda t:[float(x) for x in re.findall(rf'{t}°C\s*[A-Z,]*(?:\s+(?:IDSM|ID|PDSM|PD))?\s+{n}(?=\s|$)',one,re.M)]
        hot = 'TC=100' if 'TC=100' in one else 'TC=70'
        c25,c100,a25,a70 = at('TC=25'),at(hot),at('TA=25'),at('TA=70')
        if not len(c25)==len(c100)==2 or a25 and not len(a25)==len(a70)<=2:
            raise ValueError(f'current and power rows: {c25} {c100} {a25} {a70}')
        put('id_A','continuous, TC 25 C',r,max=c25[0])
        put(f'id_{hot.lower().replace("=","")}_A',f'continuous, TC {hot[3:]} C',r,max=c100[0])
        put('idm_A','pulsed, limited by TJ(MAX)',r,max=one_of(rf'Pulsed Drain Current[ A-Z,]*\s+IDM\s+{n}')[0])
        if len(a25)==2:
            put('idsm_A','continuous, TA 25 C'+brief,r,max=a25[0])
            put('idsm_70C_A','continuous, TA 70 C',r,max=a70[0])
        put('pd_tc25_W','TC 25 C',r,max=c25[1])
        put(f'pd_{hot.lower().replace("=","")}_W',f'TC {hot[3:]} C',r,max=c100[1])
        if a25:
            put('pdsm_W','TA 25 C'+brief,r,max=a25[-1])
            put('pdsm_70C_W','TA 70 C',r,max=a70[-1])
    else:
        i = [float(x) for x in re.findall(rf'TA=(?:25|70)°C(?:\s+(?:IDSM|ID|PD))?\s+{n}',one)]
        if len(i)!=4:
            raise ValueError(f'current and power rows: {i}')
        two_columns = [float(x) for x in re.findall(rf'TA=(?:25|70)°C(?:\s+(?:ID|PD))?\s+-?[\d.]+\s+{n}',one)] if re.search(r'10 Sec\s+Steady State',one) else None
        if two_columns:                              # one column for t <= 10 s, one for the steady state
            for key,cond,now in (('id_10s_A','TA 25 C, t <= 10 s',i[0]),('id_70C_10s_A','TA 70 C, t <= 10 s',i[1]),('pd_10s_W','TA 25 C, t <= 10 s',i[2]),('pd_70C_10s_W','TA 70 C, t <= 10 s',i[3])):
                put(key,cond,r,max=now)
            i,brief = two_columns,', steady state'
        put('id_A','continuous, TA 25 C'+brief,r,max=i[0])
        put('id_70C_A','continuous, TA 70 C'+(brief if two_columns else ''),r,max=i[1])
        put('idm_A','pulsed, limited by TJ(MAX)',r,max=one_of(rf'Pulsed Drain Current[ A-Z]*\s+IDM\s+{n}')[0])
        put('pd_W','TA 25 C'+brief,r,max=i[2])
        put('pd_70C_W','TA 70 C'+(brief if two_columns else ''),r,max=i[3])
    m = re.search(rf'Avalanche energy[^\n]*?(?:L=)?([\d.]+) ?mH[ A-Z,]*\s+E[A-Z, ]+\s+{n}\s+mJ',one,re.I)
    if m:
        again = 'EAS' not in m[0].upper()             # EAR alone is a repetitive rating
        when = f'{"repetitive, " if again else ""}L {m[1]} mH, TJ 25 C before the pulse'
        i = re.search(rf'Avalanche Current[ A-Z,]*\s+I[A-Z, ]+\s+{n}\s',one,re.I)
        if i:
            put('iar_A' if again else 'ias_A',when,r,max=float(i[1]))
        put('ear_J' if again else 'eas_J',when,r,max=round(float(m[2])*1e-3,6))
    m = re.search(rf'VDS Spike(?: [A-Z])?\s+(\d+) ?(ns|us|µs|μs)\s+VSPIKE\s+{n}',one)
    if m:
        put('vds_spike_V',f'{m[1]} {m[2].replace("µ","u").replace("μ","u")} spike',r,max=float(m[3]))
    m = re.search(r'TJ, ?TSTG\s+-55 to (150|175)',one)
    if not m:
        raise ValueError('temperature range')
    put('tj_max_C','junction and storage temperature range',r,min=-55,max=int(m[1]))
    r = 'p. 1 Thermal Characteristics'
    for key,pat,cond in (('theta_ja_10s_K_W',r't ≤ ?10 ?s','t <= 10 s, 1 in2 FR-4 with 2 oz Cu'),('theta_ja_K_W',r'Junction-to-Ambient[ A-Z,]*\s+Steady[- ]State','steady state, 1 in2 FR-4 with 2 oz Cu'),
                         ('theta_jl_K_W',r'Junction-to-(?:Lead|Case)[^\n]*?Steady[- ]State(?:\s+R\S+)?','junction to lead, steady state')):
        t = one_of(pat+rf'(?:\s+R\S+)?\s+{n}\s+{n}')
        case = key=='theta_jl_K_W' and ('Junction-to-Case' in one or re.search(r'R\S*JC',one))
        put('theta_jc_K_W' if case else key,cond.replace('lead','case') if case else cond,r,typ=t[0],max=t[1])
    r = 'p. 2 Electrical Characteristics'
    lines = [re.sub(r'(?<=\d)(?=[VA]\b)',' ',re.sub(r'\s*=\s*','=',l)) for l in two.splitlines()]
    tail = lambda l:[float(x) for x in re.findall(r'\d+(?:\.\d+)?',re.search(r'((?:\s{2,}[-±]?\d+(?:\.\d+)?)+)(?:\s+\D{1,3})?\s*$',l)[1])]
    def row(label):
        got = [l for l in lines if re.match(r'\s*'+label,l)]
        plain = lambda l:re.sub(r'\s+',' ',l).strip()
        if len(got)==2 and plain(got[0])!=plain(got[1]) and label in ('trr','Qrr','VSD','IGSS'):      # two test conditions: the first is the record's, the second a note
            extra.append('The table has a second '+label+' row, not used here: '+re.sub(r'(?<=\d) ?A/ms',' A/us',plain(got[1]))+'.')
        elif len(got)!=1 and len({plain(l) for l in got})!=1:
            raise ValueError(f'{label}: {len(got)} rows')
        return got[0]
    def three(vals,loose='typ'):
        return dict(min=vals[0],typ=vals[1],max=vals[2]) if len(vals)==3 else dict(typ=vals[0],max=vals[1]) if len(vals)==2 else {loose:vals[0]}
    bv = re.search(r'ID=-?(\d+)',row('BVDSS'))[1]
    # the text layer writes mu as m; 250 is always uA (looked at), 10 is a real 10 mA on AO3422
    put('bvdss_V',f"ID {bv} {dict([('250','uA'),('10','mA')])[bv]}, VGS 0 V",r,min=tail(row('BVDSS'))[0])
    k = next(j for j,l in enumerate(lines) if re.match(r'\s*IDSS',l) or 'Zero Gate Voltage Drain Current' in l)
    leak = '\n'.join(lines[k-1:k+2])
    bias = float(re.search(r'VDS=-?([\d.]+) ?V?,? ?VGS=0',leak)[1])
    hot = float(re.search(r'TJ=55°C\s+-?([\d.]+)',leak)[1])
    cold = [float(v) for v in re.findall(r'[\d.]+',re.search(r'VGS=0 ?V((?:\s+-?\d[\d.]*)+)',leak)[1])]
    if len(cold)>2:
        raise ValueError(f'IDSS row: {cold}')
    put('idss_uA',f'VDS {bias:g} V, VGS 0 V',r,**dict(zip(('typ','max') if len(cold)==2 else ('max',),cold)))
    put('idss_55C_uA',f'VDS {bias:g} V, VGS 0 V, TJ 55 C',r,max=hot)
    l = row('IGSS')
    unit = l.split()[-1]
    put('igss_nA' if unit=='nA' else 'igss_uA',f'VDS 0 V, VGS {float(re.search(r"VGS=±? ?([0-9.]+)",l)[1]):g} V',r,max=float(re.findall(r'±?(\d+(?:\.\d+)?)\s+\S+\s*$',l)[0]))
    put('vgs_th_V','VDS = VGS, ID 250 uA, TJ 25 C',r,**three(tail(row(r'VGS\(th\)'))))
    rds = []
    a = next(j for j,l in enumerate(lines) if re.match(r'\s*VGS\(th\)',l))
    b = next(j for j,l in enumerate(lines) if re.match(r'\s*gFS',l))
    for l in lines[a+1:b]:
        m = re.search(r'VGS=-?([\d.]+) ?V, ?ID=-?([\d.]+) ?A',l)
        hotrow = re.search(r'TJ=125°C',l)
        if m:
            rds.append([float(m[1]),float(m[2]),tail(l),None])
        elif hotrow and rds:
            rds[-1][3] = tail(l)
    qg = [(float((re.search(r'Qg\s*\(-?(\d+(?:\.\d+)?) ?V\)',l) or [0,0])[1]),tail(l)) for l in lines if re.match(r'\s*Qg(?![sd])',l)]
    q0 = next(j for j,l in enumerate(lines) if re.match(r'\s*Qg(?![sd])',l))
    m = re.search(r'VGS=-?([\d.]+) ?V, ?VDS=-?([\d.]+) ?V,(?:[^=]*\n[^=]*)? ?ID=-?([\d.]+) ?A','\n'.join(lines[q0:q0+5]))
    qv,qd,qi = (float(x) for x in m.groups())
    qg = [(v or qv,t) for v,t in qg]
    primary = 4.5 if any(q[0]==4.5 for q in qg) and any(x[0]==4.5 and len(x[2])>1 for x in rds) else qg[0][0]
    volts = lambda v:(f'{v:g}V' if v%1==0 else f'{v:g}'.replace('.','V'))
    for v,i,t,h in sorted(rds,key=lambda x:x[0]!=primary):
        tag = '' if v==primary else volts(v)+'_'
        t = [x*1. for x in t]
        put(f'rds_on_{tag}mohm',f'VGS {v:g} V, ID {i:g} A, TJ 25 C',r,**three(t))
        if h:
            put(f'rds_on_{tag}125C_mohm',f'VGS {v:g} V, ID {i:g} A, TJ 125 C',r,**three(h))
    l = row('gFS')
    m = re.search(r'VDS=-?([\d.]+) ?V, ?ID=-?([\d.]+)',l)
    put('gfs_S',f'VDS {float(m[1]):g} V, ID {float(m[2]):g} A',r,**(dict(min=tail(l)[0],typ=tail(l)[1]) if len(tail(l))==2 else dict(typ=tail(l)[0])))
    l = row('VSD')
    put('body_diode_vf_V',f'IS {float(re.search(r"IS=-?([0-9.]+)",l)[1]):g} A, VGS 0 V, TJ 25 C',r,**three(tail(l)))
    put('is_A','maximum continuous body diode current',r,max=tail(row(r'IS\s'))[0])
    bias = float(re.search(r'VGS=0 ?V, ?VDS=-?([\d.]+) ?V, ?f=1 ?MHz',two.replace(' =','=').replace('= ','='))[1])
    for k,lab in (('ciss_pF','Ciss'),('coss_pF','Coss'),('crss_pF','Crss')):
        put(k,f'VGS 0 V, VDS {bias:g} V, f 1 MHz',r,**three(tail(row(lab))))
    put('rg_ohm','VGS 0 V, VDS 0 V, f 1 MHz',r,**three(tail(row('Rg'))))
    for v,t in qg:
        put('qg_nC' if v==primary else f'qg_{volts(v)}_nC',f'VDS {qd:g} V, ID {qi:g} A, VGS {v:g} V',r,**three(t))
    for k,lab in (('qgs_nC','Qgs'),('qgd_nC','Qgd')):
        put(k,f'VDS {qd:g} V, ID {qi:g} A, VGS {qv:g} V',r,**three(tail(row(lab))))
    sw = '\n'.join(lines[next(j for j,l in enumerate(lines) if re.match(r'\s*tD\(on\)',l)):])
    m = re.search(r'VGS=-?([\d.]+) ?V, ?VDS=-?([\d.]+) ?V,(?:[^=]*\n[^=]*)? ?RL=([\d.]+)',sw)
    g = float(re.search(r'RGEN=([\d.]+)',sw)[1])
    cond = f'VGS {float(m[1]):g} V, VDS {float(m[2]):g} V, RL {float(m[3]):g} ohm, RGEN {g:g} ohm'
    for k,lab in (('td_on_ns',r'tD\(on\)'),('tr_ns',r'tr\s'),('td_off_ns',r'tD\(off\)'),('tf_ns',r'tf\s')):
        put(k,cond,r,**three(tail(row(lab))))
    for k,lab in (('trr_ns','trr'),('qrr_nC','Qrr')):
        l = row(lab)
        m = re.search(r'IF=-?([\d.]+) ?A, ?d[Ii]/dt=([\d.]+)',l)
        put(k,f'IF {float(m[1]):g} A, di/dt {float(m[2]):g} A/us',r,**three(tail(l)))
    m = re.search(rf'Qoss\s+Output Charge\s+VGS=0 ?V, ?VDS=-?([\d.]+) ?V\s+{n}\s+nC','\n'.join(lines))
    if m:
        put('qoss_nC',f'VDS {float(m[1]):g} V, VGS 0 V',r,typ=float(m[2]))
    # a number no parameter holds: a row that was not taken, printed so that it is not lost silently
    held = {round(abs(x)*s,9) for q in P.values() for k,x in q.items() if k in ('min','typ','max') for s in (1,1e3)}
    for l in one[one.index('Symbol'):].splitlines()+two[two.index('Symbol'):].splitlines():
        if re.match(r'\s*[A-H]\. ',l) or '=' in l.split('  ')[-1]:
            continue
        m = re.search(r'((?:\s{2,}[-±]?\d+(?:\.\d+)?)+)(?:\s+[A-Za-z°Ωμµ/]{1,5})?\s*$',l)
        lost = [x for x in re.findall(r'\d+(?:\.\d+)?',m[1]) if round(float(x),9) not in held] if m else []
        if lost:
            print('  row not taken:',' '.join(l.split()))
    return P,primary,extra


def aos_family(pdf,P):
    one = ' '.join(text(pdf,1).split())
    kind = next((w for w in ('AlphaSGT','AlphaMOS','SRFET','Trench') if re.search(w,one,re.I)),None)
    return f"AOS {'trench' if kind in (None,'Trench') else kind} {P['vds_max_V']['max']:g} V (trench power MOSFETs{'' if kind else '; the sheet does not name the technology'})"


def cond_value(p,name):
    m = re.search(name+r' ([\d.]+) ',p['cond']+' ')
    return float(m[1]) if m else None


def joined(cs,g):
    """Curves printed in two pieces as one: the end of the first and the start of the second lie within 1.5 % of the frame."""
    x0,x1,y0,y1 = g['limits']
    if g['x']=='log' or g['y']=='log':
        return cs
    cs = [list(c) for c in cs]
    for a in cs:
        for b in cs:
            if a and b and a is not b and 0<=b[0][0]-a[-1][0]<.015*(x1-x0) and abs(b[0][1]-a[-1][1])<.015*(y1-y0):
                a += b
                b.clear()
    return [c for c in cs if c]


def two_point(pdf,page,g):
    """Curves drawn as one straight stroke of two points, which figvec.figures takes for part of the frame: those with the width of a curve of the figure."""
    x0,y0,x1,y1 = g['frame']
    a,b,c,d = g['limits']
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    wide = {t['width'] for t in g['traces']}
    return [sorted((a+(b-a)*(x-x0)/(x1-x0),c+(d-c)*(y1-y)/(y1-y0)) for x,y in l) for _,_,w,lines in figvec._paths(svg) for l in lines
            if round(w,2) in wide and len(l)==2 and all(x0-1<x<x1+1 and y0-1<y<y1+1 for x,y in l) and abs(l[0][0]-l[1][0])>.2*(x1-x0) and abs(l[0][1]-l[1][1])>.05*(y1-y0)]


def add_curves(rec,pdf,f):
    """Curves and what follows from them; every one compared with the table.

    f['strict'] (every new entry) refuses a figure whose axis titles are those of another role, a current axis printed in mA without
    `diode_scale` or declared `ends`, a temperature that is not printed at the curve (`labels` says where it stands otherwise), and a curve that
    figcheck.doubts finds impossible (`accept` gives the reason for one that is as printed). The entries of SHEETS and AOS are older."""
    strict,accept = f.get('strict'),f.get('accept',{})
    P,C,notes = rec['params'],rec['curves'],rec['notes']
    pages = page_count(pdf)
    def pieces(page,k,g):
        """Pieces joined to curves; those of a body-diode figure from the high current down, because all the curves meet at the foot."""
        if not strict or f.get('figures',{}).get('diode',())[:2]!=(page,k):
            return figcurves.chains(g,lap=.03)
        a,b,c,d = g['limits']
        ends = lambda t:[(q[0]-p[0])*(q[1]-p[1])/(b-a)/(d-c) for p,q in [(t['points'][0],t['points'][-1])]][0]
        turned = {**g,'limits':(-b,-a,c,d),'traces':[{**t,'points':[(-x,y) for x,y in t['points']]} for t in g['traces'] if ends(t)>-1e-4]}     # a piece that falls is a leader line of a label
        return [[(-x,y) for x,y in c[::-1]] for c in figcurves.chains(turned,lap=.03)]
    figs,first = dict(f.get('figs',{})),None          # figs: figures another generator has read, {role: (page, figure, title)}
    for role,(page,box,ends,n,title) in f.get('boxes',{}).items():       # frames declared in page points where no reader parts the plots; curves are strokes of 1 pt
        g,cs = figauto.boxed(pdf,page,box,ends,n,.9)
        figs[role] = (page,{**g,'traces':[dict(colour='',width=0.,points=c) for c in cs]},title)
    for page in range(2,min(pages,9 if 'figures' in f else 6)+1):
        if f.get('raster') or 'figs' in f or 'boxes' in f:
            break
        found = figvec.figures(str(pdf),page,tol=f.get('tol',.006),crossing=f.get('crossing',True),rules=f.get('rules',False),ends=f.get('ends'))
        if f.get('strokes'):                       # curves drawn as separate dashes of this width
            for k,g in enumerate(figvec.figures(str(pdf),page,tol=f.get('tol',.006),crossing=f.get('crossing',True),strokes=f['strokes'],ends=f.get('ends'))):
                cs = pieces(page,k,g) if 'limits' in g else []
                if cs:
                    found[k] = {**g,'traces':[dict(colour='',width=0.,points=c) for c in cs]}
        if f.get('ribbons'):                       # curves drawn as filled outlines; a figure without any keeps its strokes
            for k,g in enumerate(figvec.figures(str(pdf),page,tol=f.get('tol',.006),crossing=f.get('crossing',True),rules=f.get('rules',False),ribbons=f['ribbons'],ends=f.get('ends'))):
                if strict and 'frame' in g:         # the outlines may form frames the strokes have not
                    k = next((j for j,h in enumerate(found) if max(abs(a-b) for a,b in zip(g['frame'],h['frame']))<2),None)
                cs = pieces(page,k,g) if 'limits' in g and k is not None else []
                if cs:
                    x0,x1 = g['limits'][:2]
                    found[k] = {**g,'traces':[dict(colour='',width=0.,points=[p for p in c if x0<=p[0]<=x1]) for c in cs]}
        if f.get('aos') and first is None and len(found)==6:
            first = page
        for k,g in enumerate(found):
            title = re.sub(r'\s+',' ',g['title'])
            title = re.sub(r'^[\d.]+ (?=Fig|On-Res|Source Drain)|( Document Number.*| Single Pulse)$','',title)     # an axis number or the footer beside the caption
            if f.get('aos'):                       # AOS sheets keep one figure order
                role = {(first,3):'rds_t',(first,4):'rds_v',(first,5):'diode',(first and first+1,0):'gate',(first and first+1,1):'cap'}.get((page,k))
                title = AOS_CAPTION.get(role)
            elif 'figures' in f:                   # captions of two lines, or none in the text layer
                role = next((r for r,(p,n,_) in f['figures'].items() if (p,n)==(page,k)),None)
                title = f['figures'][role][2] if role else title
            else:
                role = next((r for r,pattern in CAPTION.items() if r not in figs and re.search(pattern,title,re.I)
                             and not (r=='rds_t' and re.search('Gate.*Source|Drain Current',title,re.I))),None)
            if role and 'limits' in g and f.get('polarity')=='P':      # axes printed with the sign of a P-channel part
                (x0,x1,y0,y1),kx,ky = g['limits'],1,1
                kx,ky = -1 if x1<0 and x0<=abs(x1)*.01 else 1,-1 if y1<0 and y0<=abs(y1)*.01 else 1
                if kx<0 or ky<0:
                    g = {**g,'limits':(kx*x0,kx*x1,ky*y0,ky*y1),'traces':[{**t,'points':[(kx*x,ky*y) for x,y in t['points']]} for t in g['traces']]}
            if role=='cap' and 'cap_scale' in f and 'limits' in g:      # an axis in nF
                g = {**g,'limits':(*g['limits'][:2],*(v*f['cap_scale'] for v in g['limits'][2:])),'traces':[{**t,'points':[(x,y*f['cap_scale']) for x,y in t['points']]} for t in g['traces']]}
            if role and 'limits' in g and role not in f.get('skip',()):
                figs[role] = (page,g,title)
    for role,how in f.get('apart',{}).items():       # a figure drawn unlike the others of its sheet: read with its own options, without the frame's outline
        page,k,title = f['figures'][role]
        g = figvec.figures(str(pdf),page,tol=f.get('tol',.006),**how)[k]
        x0,x1,y0,y1 = g['limits']
        edge = lambda x,y:min(abs(x-x0),abs(x-x1))<.02*(x1-x0) or min(abs(y-y0),abs(y-y1))<.02*(y1-y0)
        figs[role] = (page,{**g,'traces':[t for t in g['traces'] if not all(edge(*p) for p in t['points'])]},title)
    for role,width in f.get('pieces',{}).items():    # a figure whose curves are drawn in pieces, some too short to be taken for a curve: every stroke at least this wide, joined end to end
        page,g,title = figs[role]
        again = next(h for h in figvec.figures(str(pdf),page,tol=f.get('tol',.006),crossing=f.get('crossing',True),strokes=width) if h['frame']==g['frame'])
        figs[role] = (page,{**again,'traces':[dict(colour='',width=width,points=c) for c in figcurves.chains(again,lap=.03)]},title)
    for role,(page,g,title) in figs.items() if strict else ():
        titles = figcheck.axes(str(pdf),page,g['frame'])
        why = figcheck.misfit(role,titles)
        if not why and figcheck.milliamperes(role,titles) and not f.get('ends') and 'diode_scale' not in f:
            why = f'the current axis says "{titles[1]}"'
        if why and role not in accept:
            raise ValueError(f'p. {page}, "{title}": {why}')
    if 'diode' in figs and 'diode_scale' in f:       # an axis in mV or mA
        (page,g,title),(kx,ky) = figs['diode'],f['diode_scale']
        figs['diode'] = page,{**g,'limits':tuple(v*k for v,k in zip(g['limits'],(kx,kx,ky,ky))),'traces':[{**t,'points':[(x*kx,y*ky) for x,y in t['points']]} for t in g['traces']]},title
    def temperatures(role,key,usual):
        if not strict:
            return f.get(key,usual)
        page,g,title = figs[role]
        if key not in f:
            raise ValueError(f'p. {page}, "{title}": no {key}')
        if (lack:=figcheck.unlabelled(str(pdf),page,g['frame'],f[key] or ())) and role not in f.get('labels',{}):
            raise ValueError(f'p. {page}, "{title}": {lack} C is not printed at the curves')
        return f[key]
    def store(key,x,y,points,cond,role,scale=1.,note=None):
        page,g,title = figs[role]
        pts,e = figread.fewer(points,g)
        fit = lambda a:a.replace('log','logarithmic')
        rough = figread.scatter(points,g) if strict and f.get('ribbons')=='centre' else 0
        said = figread.said(e) if rough<=e else f'read to {rough:.1%} of the frame: the line is drawn as short outlined pieces, whose middles scatter that much about a smooth line'
        c = dict(x=x,y=y,points=[[sig(a),sig(max(b,0)*scale)] for a,b in pts],cond=cond,method='digitized',src='ds',loc=f'p. {page}, "{title[:110]}"',
                 uncertainty=EXACT+f'{fit(g["x"])} x, {fit(g["y"])} y; '+said)
        xs = [p[0] for p in c['points']]
        c['points'] = [p for j,p in enumerate(c['points']) if j==0 or p[0]>c['points'][j-1][0]]
        if note:
            c['note'] = note
        if key.startswith('rds_on_vs_vgs'):
            axis = figvec.x_title(str(pdf),page,g['frame'])
            if figvec.quantity(axis)=='drain current' or c['points'][-1][1]>=c['points'][0][1]:
                raise ValueError(f'{title}: the axis says "{axis}" and the resistance goes from {c["points"][0][1]:g} to {c["points"][-1][1]:g}: not a figure against the gate voltage')
            if c['points'][-1][0]>1.02*P['vgs_max_V']['max']:      # some sheets draw it past the rating
                print(f'{rec["mpn"]}: LOOK: {title}: x runs to {xs[-1]:g}, VGS max is {P["vgs_max_V"]["max"]:g}; the axis says "{axis}"')
            elif not figvec.quantity(axis):
                print(f'{rec["mpn"]}: LOOK: {title}: the axis title does not say gate voltage or drain current, only "{axis}"; see the figure')
        C[key] = c
    def against(what,got,want,limit=.4):
        off = got/want-1
        if abs(off)>limit:
            raise ValueError(f'{what}: figure {got:.4g}, table {want:g}')
        return f'reads {got:.3g} against {want:g} typ in the table'+(f' ({off:+.0%}: the figure and the table disagree)' if abs(off)>.1 else '')
    def from_figure(p,got,role):
        page,_,title = figs[role]
        p.update(typ=sig(got,3),note=f'The table gives the maximum only; typ is read from the curve on p. {page}, "{title}".')
        if p['typ']>p['max']:
            raise ValueError(f'{title}: {got:.3g} is above the table maximum')
    gaps = rec['gaps']
    missing = lambda key,why:gaps.append(dict(key=key,reason=f.get('gap_why',{}).get(key,why)))
    if f.get('raster'):
        for key in ('rds_on_vs_temperature','capacitance_vs_vds','gate_charge','rds_on_vs_vgs','body_diode_25C'):
            missing(key,f['raster'] if isinstance(f['raster'],str) else 'The figures of this sheet are bitmaps; not digitized.')
        missing('qoss_nC','No Coss curve to integrate.')
        return
    # on-resistance against temperature
    if 'rds_t' in figs:
        cs = figcurves.curves(figs['rds_t'][1])
        if f.get('typical'):                   # Infineon small-signal sheets draw the 98 % curve above the typical one
            cs = [min((c for c in cs if len(c)>5),key=lambda c:c[-1][1])]
        lines = [line.split('&') for line in f['temp'].split()] if 'temp' in f else None        # the printed labels, top line first at the hot end, looked at by eye
        if 'two_point' in f:
            cs = [*cs,*([*c,c[-1]] for c in two_point(pdf,*figs['rds_t'][:2]))]
        long = [c for c in ([p for p in t['points'] if p[0]>=figs['rds_t'][1]['limits'][0]] for t in figs['rds_t'][1]['traces']) if len(c)>2]
        long = [c if c[0][0]<c[-1][0] else c[::-1] for c in long]
        long = [c for c in long if c[0][0]<30 and c[-1][0]>120]
        if lines and len(lines)>1 and len(long)==len(lines):       # lines drawn almost on each other: every stroke is a curve of its own
            cs = long
        cs = [c for c in cs if len(c)>2 and c[0][0]<30 and c[-1][0]>120]
        cs.sort(key=lambda c:-c[-1][1])            # as printed, before any division
        if strict and len(cs)>1:                   # curves cut off at the top of the frame all end at one height: compare them where the shortest ends
            last = min(c[-1][0] for c in cs)
            cs.sort(key=lambda c:-figcurves.value(c,last))
        if f.get('rds_t_mohm'):                # drawn as a resistance
            page,g,title = figs['rds_t']
            top = max(figcurves.value(c,25) for c in cs)        # the frame in the same unit, for thinning
            figs['rds_t'] = (page,{**g,'limits':(*g['limits'][:2],*(v/top for v in g['limits'][2:]))},title)
            cs = [[(a,b/figcurves.value(c,25)) for a,b in c] for c in cs]
            notes.append('The RDS(on) against temperature figure is a resistance; each curve here is divided by its value at 25 C.')
        if 'rds_t_at_25' in f:                 # drawn against another reference: rescaled to 1 at 25 C, and said so
            printed = f['rds_t_at_25']
            cs = [[(a,b/figcurves.value(c,25)) for a,b in c] for c in cs if abs(figcurves.value(c,25)-printed)<.01]
            notes.append(f'The printed RDS(on) against temperature curve is labelled normalized but reads {printed:g} at 25 C; the curve here is divided by that.')
        cs = [c for c in cs if abs(figcurves.value(c,max(25,c[0][0]))-1)<.04]
        if not cs:
            raise ValueError('no normalized RDS(on) curve')
        if lines and len(lines)!=len(cs):
            raise ValueError(f'RDS(on) against temperature: {len(cs)} curves, {len(lines)} labels')
        if not lines:
            if len(cs)>1 or not f.get('temp_drive'):
                raise ValueError(f'RDS(on) against temperature: {len(cs)} curves without the gate voltages printed beside them')
            store('rds_on_vs_temperature','temperature_C','rds_on_normalized_ratio',cs[0],f['temp_drive']+'; normalized to 25 C','rds_t')
        else:
            volts = [[float(x.split('/')[0]) for x in line] for line in lines]
            main = cond_value(P['rds_on_mohm'],'VGS')
            main = next((k for k,v in enumerate(volts) if main in v),0)
            for k in [main,*(k for k in range(len(cs)) if k!=main)]:
                said = ' and '.join(f'VGS {v} V, '+('ID not stated in the figure' if i=='?' else f'ID {i} A') for v,i in (x.split('/') for x in lines[k]))
                store('rds_on_vs_temperature'+('' if k==main else '_'+f'{volts[k][0]:g}V'.replace('.','V').rstrip('V')+('V' if volts[k][0]%1==0 else '')),
                      'temperature_C','rds_on_normalized_ratio',cs[k],said+(' (no separate lines in the drawing)' if len(lines[k])>1 else '')+'; normalized to 25 C','rds_t')
    else:
        missing('rds_on_vs_temperature',f.get('skip',{}).get('rds_t') or 'No normalized RDS(on) figure could be read.')
    # capacitance
    if 'cap' not in figs:
        for key in ('capacitance_vs_vds','qoss_nC'):
            missing(key,f.get('skip',{}).get('cap') or 'No capacitance figure could be read.')
    else:
        x0,x1 = figs['cap'][1]['limits'][:2]
        cs = [c for c in joined(figcurves.curves(figs['cap'][1]),figs['cap'][1]) if len(c)>5 and (c[-1][0]>x0+.6*(x1-x0) or figs['cap'][1]['x']=='log' and np.log(c[-1][0]/x0)>.5*np.log(x1/x0))]
        v = cond_value(P['coss_pF'],'VDS') if 'coss_pF' in P else P['vds_max_V']['max']/2
        if len(cs)!=3:
            raise ValueError(f'capacitance figure: {len(cs)} curves')
        cs = [figcurves.dense(c,figs['cap'][1]) for c in cs]       # straight lines of a logarithmic figure are not straight in the values
        end = min(c[-1][0] for c in cs)
        at = min(v,end)
        v = v if end>.995*v else end                 # a drawn line may stop a hair before the grid line
        cs.sort(key=lambda c:-figcurves.value(c,at))
        coss = cs[1]
        for cap,c in zip(('ciss_pF','coss_pF','crss_pF'),cs):
            if cap not in P:
                P[cap] = dict(typ=sig(figcurves.value(c,at),3),cond=f'VDS {v:g} V, VGS 0 V, f 1 MHz; not tabulated',method='digitized',src='ds',loc=f"p. {figs['cap'][0]}, \"{figs['cap'][2]}\"")
        for key,cap,c in zip(('ciss_vs_vds','capacitance_vs_vds','crss_vs_vds'),('ciss_pF','coss_pF','crss_pF'),cs):
            if 'typ' not in P[cap]:               # the table gives a maximum only
                from_figure(P[cap],figcurves.value(c,at),'cap')
            store(key,'vds_V',cap,c,f'{cap[0].upper()+cap[1:4]}, VGS 0 V, f 1 MHz','cap',note=None if P[cap].get('method') else f'at {v:g} V '+against(cap,figcurves.value(c,at),P[cap]['typ'],f.get('cap_limit',.4)))
        page = figs['cap'][0]
        p = np.array(coss)
        if p[0,0]>0:
            lead = p[0,0]
            p = np.vstack([[0,p[0,1]],p])
        else:
            lead = 0
        x = np.linspace(0,v,4001)
        y = np.interp(x,p[:,0],p[:,1])
        held = f'; the curve starts at {lead:.2g} V and is held constant below' if lead>.005 else ''
        P['qoss_from_coss_nC' if 'qoss_nC' in P else 'qoss_nC'] = dict(typ=sig(float(np.sum((y[1:]+y[:-1])*np.diff(x))/2)/1e3,3),cond=f'VDS {v:g} V, VGS 0 V'+('' if 'qoss_nC' in P else '; not tabulated'),method='computed',src='ds',loc=f'integral of the Coss curve (p. {page}) from 0 to {v:g} V'+held)
        P['eoss_nJ'] = dict(typ=sig(float(np.sum((y[1:]*x[1:]+y[:-1]*x[:-1])*np.diff(x))/2)/1e3,3),cond=f'VDS {v:g} V, VGS 0 V',method='computed',src='ds',loc=f'integral of Coss*V over the same curve'+held)
    # gate charge
    if 'gate' in figs and 'qg_nC' in P:
        cs = figcurves.curves(figs['gate'][1],span=.5)
        cs = [c for c in cs if c[0][1]<.1*figs['gate'][1]['limits'][3] and c[-1][1]>.6*figs['gate'][1]['limits'][3]]
        if cs:
            c = sorted(cs,key=lambda c:c[-1][0])[len(cs)//2]
            drive = cond_value(P['qg_nC'],'VGS')
            q = figcurves.crossing(c,min(drive,c[-1][1]) if drive<1.01*c[-1][1] else drive)
            table = re.sub(r', VGS.*','',P['qg_nC']['cond'])
            drawn = f.get('gate_at') or table         # the figure's own drain voltage and current, where they are not the table's
            if len(cs)>1 and 'gate_at' not in f:
                raise ValueError(f'gate charge: {len(cs)} curves, and no gate_at says which drain voltage the one taken has')
            store('gate_charge','gate_charge_nC','vgs_V',c,drawn,'gate',
                  note=f'at {drive:g} V '+against('gate charge',q,P['qg_nC']['typ'])+('' if drawn.split(';')[0]==table else f' at {table}') if q else f'the curve ends at {c[-1][1]:.3g} V')
            for k,p in [(k,p) for k,p in P.items() if re.fullmatch(r'qg_\d+V\d*_nC',k) and 'typ' in p and cond_value(p,'VGS')]:
                got = figcurves.crossing(c,cond_value(p,'VGS')) or (c[-1][0] if c[-1][1]>.99*cond_value(p,'VGS') else None)
                if got and abs(got/p['typ']-1)>.1:
                    notes.append(f"{k}: at {cond_value(p,'VGS'):g} V the gate_charge curve reads {got:.3g} nC, the table gives {p['typ']:g} typ ({got/p['typ']-1:+.0%}): the figure and the table disagree.")
            mid = P['qgs_nC']['typ']+P['qgd_nC']['typ']/2
            read = f'VGS at Qgs + Qgd/2 = {mid:.3g} nC'
            flat = figread.flat_part(c) if strict else None
            if flat and not flat[0]<=mid<=flat[1]:          # the charges of the table are not those of the curve, e.g. Qgs printed as Qg - Qgd
                notes.append(f"qgs_nC qgd_nC: the table gives Qgs {P['qgs_nC']['typ']:g} nC and Qgd {P['qgd_nC']['typ']:g} nC, but the flat part of the gate_charge curve runs from {flat[0]:.2g} to {flat[1]:.3g} nC"
                             +(' (the Qgs of the table is Qg - Qgd)' if abs(P['qg_nC']['typ']-P['qgd_nC']['typ']-P['qgs_nC']['typ'])<.02*P['qg_nC']['typ'] else '')+': the figure and the table disagree.')
                mid = sum(flat)/2
                read = f'VGS at {mid:.3g} nC, the middle of the flat part of the curve'
            P['vgs_plateau_V'] = dict(typ=sig(figcurves.value(c,mid),3),cond=drawn.split(';')[0]+'; '+read,method='digitized',src='ds',loc=C['gate_charge']['loc'])
    if 'gate_read' in f:                       # no gate charge in the table: the corners of the printed curve
        c = next(c for c in figcurves.curves(figs['gate'][1],span=.5) if len(c)==4)
        store('gate_charge','gate_charge_nC','vgs_V',c,f['gate_read'],'gate',note='the lowest of three printed currents')
        where = dict(cond=f['gate_read'],method='digitized',src='ds',loc=C['gate_charge']['loc']+'; corners of the curve, the table has no gate charge')
        P['qg_nC'] = dict(where,typ=sig(c[3][0],3),cond=f['gate_read']+f', VGS {c[3][1]:.0f} V')
        P['qgs_nC'],P['qgd_nC'] = dict(where,typ=sig(c[1][0],3)),dict(where,typ=sig(c[2][0]-c[1][0],3))
        P['vgs_plateau_V'] = dict(where,typ=sig(c[1][1],3))
    if 'gate_charge' not in C:
        missing('gate_charge',f['skip']['gate'] if 'gate' in f.get('skip',()) else 'The gate-charge figure could not be read as one curve.' if 'qg_nC' in P else 'No gate-charge table; see qg_nC.')
    # on-resistance against gate voltage
    if 'rds_v' in figs:
        g = figs['rds_v'][1]
        cs = [c for c in figcurves.curves(g) if len(c)>5]
        big = max((b for c in cs for _,b in c),default=0)
        unit = f.get('vgs_scale') or (1000 if big<20 and P['rds_on_mohm'].get('typ',P['rds_on_mohm']['max'])>=20*big/3 else 1)
        if f.get('rds_v_high'):                # two drain currents, each at two temperatures: the pair of the higher current starts at the higher gate voltage
            cs = sorted(cs,key=lambda c:-c[0][0])[:2]
        if 'rds_v_top' in f:                   # one curve per drain current, all at 25 C: the highest is the one named
            cs = [max(cs,key=lambda c:c[0][1])]
            f = {**f,'vgs_current':f['rds_v_top']}
        if 'rds_v_currents' in f:              # one curve per drain current, all at 25 C, the lowest first
            if len(cs)!=len(f['rds_v_currents']):
                raise ValueError(f'RDS(on) against VGS: {len(cs)} curves')
            for i,c in zip(f['rds_v_currents'],sorted(cs,key=lambda c:c[-1][1])):
                near = [(cond_value(q,'VGS'),q) for k,q in P.items() if re.fullmatch(r'rds_on_(\d+V\d*_)?mohm',k) and cond_value(q,'ID')==float(i.split()[1]) and 'typ' in q]
                store('rds_on_vs_vgs_25C'+('' if i==f['rds_v_currents'][0] else '_'+i.split()[1].replace('.','A')),'vgs_V','rds_on_mohm',c,f'{i}, 25 C','rds_v',unit,
                      '; '.join(f'at {d:g} V '+against('RDS(on)',figcurves.value(c,min(d,c[-1][0]))*unit,q['typ'],.6) for d,q in near) or None)
        elif len(cs)==2 or len(cs)==1 and 'figures' in f or cs and len(cs)==len(f.get('vgs_t',())):
            cs.sort(key=lambda c:c[-1][1])
            i = f.get('vgs_current') or 'drain current as stated in the figure'
            if strict and len(cs)!=len(f.get('vgs_t',())):
                raise ValueError(f"RDS(on) against VGS: {len(cs)} curves, temperatures {f.get('vgs_t')}")
            for t,c in zip(temperatures('rds_v','vgs_t',(25,125)),cs):
                note = None
                if t==25:
                    d = [(k,cond_value(q,'VGS'),q) for k,q in P.items() if re.fullmatch(r'rds_on_(\d+V\d*_)?mohm',k)]
                    k,d,q = max(d,key=lambda z:z[1])
                    if 'typ' not in q and c[0][0]<=d<=c[-1][0]:
                        from_figure(q,figcurves.value(c,d)*unit,'rds_v')
                    elif c[0][0]<=d<=c[-1][0]+.05:
                        note = f'at {d:g} V '+against(k,figcurves.value(c,min(d,c[-1][0]))*unit,q['typ'],.6)+f' (table at ID {cond_value(q,"ID"):g} A)'
                    elif strict:
                        note = f'No comparison with the table at {d:g} V: the curve covers {c[0][0]:.3g} to {c[-1][0]:.3g} V.'
                    for kk,v,p in ((kk,cond_value(p,'VGS'),p) for kk,p in P.items() if re.fullmatch(r'rds_on_(\d+V\d*_)?mohm',kk) and kk!=k and 'typ' in p):
                        got = figcurves.value(c,v)
                        if got and abs(got*unit/p['typ']-1)>.1:
                            notes.append(f'{kk}: at {v:g} V the curve rds_on_vs_vgs_25C ({i}) reads {got*unit:.3g} mohm, the table gives {p["typ"]:g} typ ({p["cond"]}; {got*unit/p["typ"]-1:+.0%}): the figure and the table disagree.')
                store(f'rds_on_vs_vgs_{t}C'.replace('-','m'),'vgs_V','rds_on_mohm',c,f'{i}, {t} C','rds_v',unit,note)
        else:
            missing('rds_on_vs_vgs',f'The RDS(on) against VGS figure gave {len(cs)} curves instead of two.')
    elif f.get('aos') and 'rds_v' not in f.get('skip',()):
        missing('rds_on_vs_vgs','The RDS(on) against VGS figure gave 0 curves instead of two.')
    elif 'rds_v' in f.get('skip',()):
        missing('rds_on_vs_vgs',f['skip']['rds_v'])
    # body diode
    temps = f.get('diode_t',(125,25)) if not strict or 'diode' not in figs else temperatures('diode','diode_t',None)
    if 'diode' in figs and temps:
        cs = [c for c in figcurves.curves(figs['diode'][1]) if len(c)>5]
        foot = None
        if strict and len(temps)>1 and (f.get('ribbons') or f.get('strokes')) and figs['diode'][1]['y']=='linear':
            foot = float(sig(.03*figs['diode'][1]['limits'][3],2))       # below this the pieces of one line touch those of the next
            cs = [[p for p in c if p[1]>=foot] for c in cs]
        if len(cs)==len(temps):
            cs = [figcurves.dense(c,figs['diode'][1]) for c in cs]
            level = np.sqrt(max(1e-9,*(c[0][1] for c in cs))*min(c[-1][1] for c in cs))
            cs = sorted(cs,key=lambda c:figcurves.crossing(c,level)) if None in temps else figread.by_heat(cs,figs['diode'][1])
            if 'diode_from' in f:                        # below this voltage the line lies on the axis
                cs = [[q for q in c if q[0]>=f['diode_from']] for c in cs]
            cs,temps = [c for t,c in zip(temps,cs) if t is not None],[t for t in temps if t is not None]      # None: a 98 % curve
            if 'body_diode_vf_V' not in P:
                i = P['id_A']['max']
                P['body_diode_vf_V'] = dict(typ=sig(figcurves.crossing(cs[temps.index(25)],i),3),cond=f'IS {i:g} A, VGS 0 V, TJ 25 C; not tabulated for this part',method='digitized',src='ds',loc=f"p. {figs['diode'][0]}, \"{figs['diode'][2][:90]}\"")
            i = cond_value(P['body_diode_vf_V'],'IS')
            for t,c in zip(temps,cs):
                if strict and figs['diode'][1]['y']=='linear':
                    c = figread.lifted(c,figs['diode'][1],t)
                note = None
                if t==25 and 'typ' not in P['body_diode_vf_V'] and c[0][1]<=i<=c[-1][1]:
                    from_figure(P['body_diode_vf_V'],figcurves.crossing(c,i),'diode')
                elif t==25 and 'method' not in P['body_diode_vf_V'] and c[0][1]<=i<=c[-1][1]:
                    note = f'at {i:g} A '+against('body diode',figcurves.crossing(c,i),P['body_diode_vf_V']['typ'],.25)
                elif strict and t==25 and 'method' not in P['body_diode_vf_V'] and not c[0][1]<=i<=c[-1][1]:
                    note = f'No comparison with the table at {i:g} A: the curve covers {c[0][1]:.3g} to {c[-1][1]:.3g} A.'
                if foot:
                    note = '; '.join(x for x in (note,f'read from {foot:g} A up: the lines of the drawing run into each other below') if x)
                store(f'body_diode_{t}C'.replace('-','m'),'vsd_V','source_current_A',c,f'TJ {t} C, typical','diode',note=note)
    if 'body_diode_25C' not in C:
        missing('body_diode_25C',strict and f.get('skip',{}).get('diode') or 'The body-diode figure could not be read curve by curve.')
    if f.get('clean'):                               # another generator's correction of the curves read, before they are judged
        f['clean'](rec)
    if figread.misplaced(C):
        raise ValueError(figread.misplaced(C))
    wrong = [f'{k}: {why}' for k,why in figcheck.doubts(rec) if not why.startswith('UNANCHORED') and k not in accept] if strict else []
    if wrong:
        raise ValueError('; '.join(wrong))
    for k,why in accept.items():
        for held in (C,P):
            if k in held:
                held[k]['note'] = '; '.join(x for x in (held[k].get('note'),why) if x)


def record(name,cache):
    if name in AOS:
        polarity,shared = AOS[name]
        f = dict(diode_t=(125,25),aos=True,crossing='vertices' if name in AOS_LATER else True,**({'temp':AOS_TEMP[name]} if name in AOS_TEMP else {}),**AOS_OPTIONS.get(name,{}))
        pdf = cache/'aos'/f'{name}.pdf'
        P,primary,extra = aos_rows(pdf)
        f['notes'] = [*f.get('notes',[]),*extra]
        two = text(pdf,2)+text(pdf,1)
        sources = [dict(id='ds',kind='datasheet',url=f'https://www.aosmd.com/pdfs/datasheet/{name}.pdf',revision=(re.search(r'Rev[ .]*[\d.]+[ :]*[A-Z]\w+\.? *\d{4}',two) or re.search(r'Rev[ .]*[\d.]+',two) or ['undated'])[0])]
        address,revision,words,package = AOS_PACKAGE[shared]
        package = {**package,'src':'pkg'}
        product = aos_page(cache,name)
        if product:
            if address not in product[2]:
                raise ValueError(f'{product[0].name} names {product[2]}, not {address}')
            sources.append(dict(id='prod',kind='web',url=product[1],revision='product page, read for the package drawing and the list of models',retrieved=datetime.date.fromtimestamp(product[0].stat().st_mtime).isoformat(),
                                sha256=hashlib.sha256(product[0].read_bytes()).hexdigest()))
        if not product and shared.startswith('DFN'):
            package = dict(name=f"{shared.replace('DFN','DFN ')} mm, 8 leads with a drain pad",pins=PINS8,src='ds',loc='p. 1 package name and top view')
            f['gap_why'] = {**{k:f'AOS has several outlines of the {shared} mm size; the sheet does not say which this part has, and its product page was not found.' for k in ('package.body_mm','package.lands_mm')},**f.get('gap_why',{})}
        else:
            drawing = cache/'aos/pkg'/address.split('/')[1]
            body = text(drawing,1)
            for w in [*words.split(),*(x.split()[-1] for x in revision.split(','))]:
                if w not in body:
                    raise ValueError(f'{drawing.name}: {w} is not printed')
            sources.append(dict(id='pkg',kind='datasheet',url=PKG_AOS+address,revision=revision,retrieved=datetime.date.fromtimestamp(drawing.stat().st_mtime).isoformat(),
                                sha256=hashlib.sha256(drawing.read_bytes()).hexdigest()))
        maker,mpn,lib = 'Alpha & Omega Semiconductor',name,None
        family = f'{name} (AOS trench MOSFETs)' if name not in AOS_LATER else aos_family(pdf,P)
        why_model = 'The product page of the part lists no SPICE model.' if product else 'The product page of the part was not found, so it is not known whether AOS has a model.'
    else:
        f = SHEETS[name]
        polarity = f['polarity']
        maker = f.get('maker','onsemi')
        m = MAKERS[maker]
        copy = re.fullmatch(r'C\d+',f['file'])      # a copy of the maker's sheet kept by LCSC, named by its part code
        pdf = cache/('lcsc' if copy else m['folder'])/f"{f['file']}.pdf"
        P = declared(pdf,f['rows'])
        page,drawing = f['pkg_page'],pdf
        if page is None:                         # the sheet names the case but does not draw it
            page,drawing = 6,cache/'onsemi/bss138.pdf'
        case = re.search(r'CASE (\w+)\)',f['package']['name'])
        if not case:
            if 'lands_mm' in f['package'] and not re.search(r'(?i)recommended\s+(minimum pads|f\s*oot\s*print)|suggested pad layout|foot ?print|reflow soldering footprint',text(pdf,page)):
                raise ValueError(f'p. {page} has no land pattern')
        elif not re.search(rf'CASE {case[1]}\b',text(drawing,page)) or not re.search(rf'CASE {case[1]}\b',text(pdf,1)+text(drawing if drawing==pdf else pdf,page if drawing==pdf else 1)):
            raise ValueError(f'p. {page} is not case outline {case[1]}')
        package = {**f['package'],'src':'ds'}
        if 'leads' in f:
            package['pins'] = dict(zip('123',f['leads']))
        package['loc'] = f'p. {page} '+package['loc']
        sources = [dict(id='ds',kind='datasheet',url=m['url'].format(f.get('address',f['file'])) if not copy else pdf.with_suffix('.url').read_text().strip(),revision=f['revision'])]
        if drawing!=pdf:
            package['src'] = 'pkg'
            sources.append(dict(id='pkg',kind='datasheet',url='https://www.onsemi.com/pdf/datasheet/bss138-d.pdf',revision=SHEETS['BSS138']['revision']+'; used only for the case outline 318 drawing',
                                retrieved=datetime.date.fromtimestamp(drawing.stat().st_mtime).isoformat(),sha256=hashlib.sha256(drawing.read_bytes()).hexdigest()))
        if not re.search(re.escape(f['revision'].split(',')[0]),text(pdf,1)+text(pdf,2)):
            raise ValueError('revision line')
        mpn = f.get('mpn',name)
        lib = cache/m['folder']/f"{f.get('model',f['file'])}.lib"
        family = name
        why_model = m['why']
        if lib.exists():
            sources.append(dict(id='model',kind='model',url=f'https://www.onsemi.com/download/models/lib/{lib.name}',revision='onsemi/Fairchild PSpice library, as served'))
        else:
            lib = None
    for s in sources:
        if 'sha256' not in s:
            file = pdf if s['id']=='ds' else lib
            s.update(retrieved=datetime.date.fromtimestamp(file.stat().st_mtime).isoformat(),sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    rec = dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer=maker,**{'class':'mosfet'},polarity=polarity,status='research record',summary='',family=family,
               sources=sources,package=package,params=P,curves={},models=[],gaps=[],notes=list(f.get('notes',[])))
    if 'ambiguities' in f:
        rec['ambiguities'] = f['ambiguities']
    add_curves(rec,pdf,f)
    for key,why in (('qg_nC','No gate charge in the table.'),('qgs_nC','No gate charge in the table.'),('qgd_nC','No gate charge in the table.'),('rg_ohm','The sheet gives no gate resistance.'),
                    ('body_diode_vf_V','No body-diode voltage in the table.'),('qrr_nC','The sheet gives no reverse-recovery charge.'),('theta_jc_K_W','No junction-to-case value'+next((f' (junction to {part} is {k}).' for k,part in (('theta_jl_K_W','lead'),('theta_jf_K_W','foot'),('theta_js_K_W','solder point'),('theta_jsp_K_W','solder point')) if k in P),'; only junction to ambient.')),
                    ('stock','No distributor listing looked up.')):
        if key not in P and key not in {g['key'] for g in rec['gaps']}:
            rec['gaps'].append(dict(key=key,reason=f.get('gap_why',{}).get(key,why)))
    for key in ('package.body_mm','package.lands_mm','theta_ja_K_W'):
        if key in f.get('gap_why',{}) and key not in {g['key'] for g in rec['gaps']}:
            rec['gaps'].append(dict(key=key,reason=f['gap_why'][key]))
    if lib:
        rec['models'] = [dict(kind='spice',url=sources[-1]['url'],note=f'onsemi PSpice library {lib.name}. Not committed.')]
    else:
        rec['gaps'].append(dict(key='spice_model',reason=why_model))
    if polarity=='P':
        rec['notes'].append('P-channel: every VDS, VGS, ID, threshold and charge here is a magnitude (the sheet prints them negative); polarity carries the sign.')
    r = P['rds_on_mohm']
    drive = cond_value(r,'VGS')
    ohm = f"{r['max']:g} mohm max" if 'typ' not in r else f"{r['typ']/1e3:g} / {r['max']/1e3:g} ohm typ/max" if r['typ']>=500 else f"{r['typ']:g} / {r['max']:g} mohm typ/max"
    rec['summary'] = (f"{P['vds_max_V']['max']:g} V {polarity}-channel MOSFET in {package['name'].split(' (')[0]}; {ohm} at VGS {drive:g} V, "
                      +(f"Qg {P['qg_nC'].get('typ',P['qg_nC'].get('max')):g} nC{'' if 'typ' in P['qg_nC'] else ' max'} at {cond_value(P['qg_nC'],'VGS'):g} V, " if 'qg_nC' in P else '')+f"VGS max {P['vgs_max_V']['max']:g} V, {P['id_A']['max']:g} A continuous.")
    return rec,lib,f


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*AOS,*SHEETS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'mosfet')
    a.add_argument('--spice',action='store_true')
    a = a.parse_args(argv)
    bad = 0
    for name in [*AOS,*SHEETS] if 'all' in a.part else a.part:
        try:
            rec,lib,f = record(name,a.cache)
            junction.absolute(rec)
            path = a.out/partlib.filename(rec['mpn'])
            problems = partlib.check(modelcheck.state(rec),path)+partlib.missing(rec)
            if problems:
                raise ValueError(problems)
        except (ValueError,StopIteration,KeyError,TypeError,IndexError) as e:
            bad += 1
            print(f'{name}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(path,rec)
        print(rec['mpn'],rec['summary'],'| gaps',[g['key'] for g in rec['gaps']])
        for k,c in rec['curves'].items():
            print('   ',k,len(c['points']),c.get('note',''))
        if a.spice and lib:
            subckt = f.get('subckt') or re.search(r'^\.SUBCKT\s+(\S+)',lib.read_text(errors='replace'),re.M|re.I)[1]
            spicefet.store(path,lib,subckt,f.get('pins','DGS'))
            if 'hot_model' in f:                   # the maker's model fails above 25 C: keep nothing it gives there
                rec = json.loads(path.read_text())
                rec['curves'] = {k:c for k,c in rec['curves'].items() if not (k.endswith('model_125C') or k=='rds_on_vs_temperature_model')}
                rec.setdefault('notes',[]).append(f['hot_model'])
                partlib.write(path,rec)
    return 1 if bad else 0


if __name__=='__main__':
    sys.exit(main())
