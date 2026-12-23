# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Research records (partlib.py) for small AOS and onsemi MOSFETs from the maker's sheet and model.

    python partgen_fet.py CACHE_DIR PART [PART ...|all] [--spice] [--out parts/mosfet]

CACHE_DIR holds `aos/<part>.pdf`, `onsemi/<file>.pdf` and `onsemi/<file>.lib`. Nothing is downloaded and
nothing from the cache is committed.

AOS sheets share one table layout, which `aos_rows` parses. onsemi's differ, so their rows are declared
in ONSEMI and every declared number must be printed on the page it is declared for. Curves come from the
vector figures (figvec.py, figcurves.py). A figure is found by its caption, its curves are told apart by
their order, and each is compared with the table: the difference is written on the curve, and a
capacitance or gate-charge curve more than 40 % off the table stops the part. --spice runs the maker's
model (spicefet.py, needs ngspice) and stores what it measures.
"""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

import figcurves
import figvec
import partlib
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

# part: file, polarity, package and its page, figure numbers' caption order is found by itself.
# rows: key | page | min/typ/max as printed | factor to the key's unit | condition
ONSEMI = {
'BSS138':dict(file='bss138',polarity='N',package=SOT23_ON,pkg_page=6,revision='BSS138/D, April 2024, Rev. 7',subckt='BSS138',pins='DGST',
 temp_drive='VGS 10 V, ID 0.22 A',vgs_current='ID 0.22 A',diode_t=(125,25,-55),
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
 temp_drive='VGS 5 V, ID 0.1 A',vgs_current='ID 0.1 A',diode_t=(125,25,-55),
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
 temp_drive='VGS 10 V, ID 0.17 A',vgs_current='ID 0.17 A',diode_t=(125,25,-55),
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
 temp_drive='VGS 4.5 and 10 V (one curve printed for both), ID 0.2 A',vgs_current=None,diode_t=(85,25),
 rows='''vds_max_V|1|//60|1|TJ 25 C
vgs_max_V|1|//±20|1|TJ 25 C
id_A|1|//320|0.001|continuous, TA 25 C, minimum pad (380 mA on 1 in2)
idm_A|1|//5.0|1|pulsed, tp 10 us
pd_W|1|//300|0.001|steady state, minimum pad (420 mW on 1 in2)
tj_max_C|1|-55//150|1|operating junction and storage temperature
theta_ja_K_W|2|/417/|1|steady state, 0.08 in2 of 1 oz Cu (note 4)
theta_ja_1in2_K_W|2|/300/|1|steady state, 1 in2 of 1 oz Cu (note 3)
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
 temp_drive='VGS 4.5 V, ID 2 A',vgs_current='ID 1 A',diode_t=(125,25,-55),vgs_scale=1000,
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
 temp_drive='VGS 4.5 V, ID 2.4 A',vgs_current='ID 1.2 A',diode_t=(125,25,-55),vgs_scale=1000,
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
 temp_drive='VGS 4.5 V, ID 2.2 A',vgs_current='ID 1.1 A',diode_t=None,vgs_scale=1000,tol=.03,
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
 temp_drive='VGS 2.7 V, ID 0.2 A',vgs_current='ID 0.2 A',diode_t=(125,25,-55),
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
'FDS8449':dict(file='fds8449',polarity='N',package=SOIC8,pkg_page=6,revision='FDS8449/D, June 2024, Rev. 4',model='fds8449',
 temp_drive='VGS 10 V, ID 7.6 A',vgs_current='ID 3.8 A',diode_t=(125,25,-55),vgs_scale=1000,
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
}
# AOS part: polarity, record whose AOS package drawing it shares
AOS = {'AO3401A':('P','AO3400A'),'AO3407A':('P','AO3400A'),'AO3402':('N','AO3400A'),'AO3404A':('N','AO3400A'),'AO3406':('N','AO3400A'),
       'AO3413':('P','AO3400A'),'AO3415A':('P','AO3400A'),'AO3422':('N','AO3400A')}
CAPTION = dict(rds_t=r'(On.Resistance|RDS).*(Temperature|Junction)',rds_v=r'On.?.Resistance.*Gate.?(-|to|−).*Source',cap=r'Capacitance',
               gate=r'(Gate.?Charge|Total Charge)',diode=r'(Body.Diode|Diode Forward)',transfer=r'Transfer Char')
AOS_CAPTION = dict(rds_t='Figure 4: On-Resistance vs. Junction Temperature',rds_v='Figure 5: On-Resistance vs. Gate-Source Voltage',
                   diode='Figure 6: Body-Diode Characteristics',gate='Figure 7: Gate-Charge Characteristics',cap='Figure 8: Capacitance Characteristics')
EXACT = 'vector path vertices read from the PDF figure (tools/research/converter/figvec.py), axes fitted to the grid lines; '
sig = lambda x,n=4:float(f'{x:.{n}g}')


def text(pdf,page):
    out = subprocess.run(['pdftotext','-layout','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    return re.sub('[−–‐‑]','-',out)


def page_count(pdf):
    return int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],capture_output=True,text=True).stdout)[1])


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
                if not re.search(rf'(?<![\d.]){re.escape(v.lstrip("-"))}(?![\d]|\.\d)',body):
                    raise ValueError(f'{key}: {v} is not printed on p. {page}')
                value[name] = sig(float(v.replace(',',''))*scale,6)
        if both:
            value['min'] = -value['max']
        out[key] = {**value,'cond':cond,'src':'ds','loc':f'p. {page} '+('ratings' if key in ('vds_max_V','vgs_max_V','id_A','idm_A','pd_W','tj_max_C','eas_J') else 'thermal characteristics' if key.startswith('theta') else 'electrical characteristics')}
    return out


def aos_rows(pdf):
    """The params of an AOS sheet: absolute maximum and thermal tables (p. 1), electrical table (p. 2)."""
    one,two = text(pdf,1),text(pdf,2)
    P = {}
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
    i = [float(x) for x in re.findall(rf'T[AC]=(?:25|70|100)°C(?:\s+(?:ID|PD))?\s+{n}',one)]
    small = 'TC=25' not in one
    if not small:
        raise ValueError('case-rated part: declare it')
    put('id_A','continuous, TA 25 C, RthJA for t <= 10 s',r,max=i[0])
    put('id_70C_A','continuous, TA 70 C',r,max=i[1])
    put('idm_A','pulsed, limited by TJ(MAX)',r,max=one_of(rf'Pulsed Drain Current[ A-Z]*\s+IDM\s+{n}')[0])
    put('pd_W','TA 25 C, RthJA for t <= 10 s',r,max=i[2])
    put('pd_70C_W','TA 70 C',r,max=i[3])
    if not re.search(r'TJ, ?TSTG\s+-55 to 150',one):
        raise ValueError('temperature range')
    put('tj_max_C','junction and storage temperature range',r,min=-55,max=150)
    r = 'p. 1 Thermal Characteristics'
    for key,pat,cond in (('theta_ja_10s_K_W',r't ≤ 10s','t <= 10 s, 1 in2 FR-4 with 2 oz Cu'),('theta_ja_K_W',r'Junction-to-Ambient\s*A(?: ?D)?\s+Steady-State','steady state, 1 in2 FR-4 with 2 oz Cu'),
                         ('theta_jl_K_W',r'Junction-to-(?:Lead|Case)[^\n]*?Steady-State\s+R\S+','junction to lead, steady state')):
        t = one_of(pat+rf'(?:\s+R\S+)?\s+{n}\s+{n}')
        put('theta_jc_K_W' if key=='theta_jl_K_W' and 'Junction-to-Case' in one else key,cond.replace('lead','case') if 'Junction-to-Case' in one else cond,r,typ=t[0],max=t[1])
    r = 'p. 2 Electrical Characteristics'
    lines = [re.sub(r'(?<=\d)(?=[VA]\b)',' ',re.sub(r'\s*=\s*','=',l)) for l in two.splitlines()]
    tail = lambda l:[float(x) for x in re.findall(r'\d+(?:\.\d+)?',re.search(r'((?:\s{2,}[-±]?\d+(?:\.\d+)?)+)(?:\s+\D{1,3})?\s*$',l)[1])]
    def row(label):
        got = [l for l in lines if re.match(r'\s*'+label,l)]
        if len(got)!=1:
            raise ValueError(f'{label}: {len(got)} rows')
        return got[0]
    def three(vals,loose='typ'):
        return dict(min=vals[0],typ=vals[1],max=vals[2]) if len(vals)==3 else dict(typ=vals[0],max=vals[1]) if len(vals)==2 else {loose:vals[0]}
    bv = re.search(r'ID=-?(\d+)',row('BVDSS'))[1]
    # the text layer writes mu as m; 250 is always uA (looked at), 10 is a real 10 mA on AO3422
    put('bvdss_V',f"ID {bv} {dict([('250','uA'),('10','mA')])[bv]}, VGS 0 V",r,min=tail(row('BVDSS'))[0])
    k = next(j for j,l in enumerate(lines) if re.match(r'\s*IDSS',l) or 'Zero Gate Voltage Drain Current' in l)
    leak = '\n'.join(lines[k-1:k+2])
    bias = float(re.search(r'VDS=-?([\d.]+) ?V, ?VGS=0',leak)[1])
    hot = float(re.search(r'TJ=55°C\s+-?([\d.]+)',leak)[1])
    cold = float(re.search(r'VGS=0 ?V\s+-?([\d.]+)',leak)[1])
    put('idss_uA',f'VDS {bias:g} V, VGS 0 V',r,max=cold)
    put('idss_55C_uA',f'VDS {bias:g} V, VGS 0 V, TJ 55 C',r,max=hot)
    l = row('IGSS')
    unit = l.split()[-1]
    put('igss_nA' if unit=='nA' else 'igss_uA',f'VDS 0 V, VGS {float(re.search(r"VGS=±? ?([0-9.]+)",l)[1]):g} V',r,max=float(re.findall(r'±?(\d+(?:\.\d+)?)\s+\S+\s*$',l)[0]))
    put('vgs_th_V','VDS = VGS, ID 250 uA, TJ 25 C',r,**three(tail(row(r'VGS\(th\)'))))
    rds = []
    a = next(j for j,l in enumerate(lines) if re.match(r'\s*(?:ID\(ON\)|IDON)',l))
    b = next(j for j,l in enumerate(lines) if re.match(r'\s*gFS',l))
    for l in lines[a+1:b]:
        m = re.search(r'VGS=-?([\d.]+) ?V, ?ID=-?([\d.]+) ?A',l)
        hotrow = re.search(r'TJ=125°C',l)
        if m:
            rds.append([float(m[1]),float(m[2]),tail(l),None])
        elif hotrow and rds:
            rds[-1][3] = tail(l)
    qg = [(float((re.search(r'Qg\s*\((\d+(?:\.\d+)?) ?V\)',l) or [0,0])[1]),tail(l)) for l in lines if re.match(r'\s*Qg(?![sd])',l)]
    q0 = next(j for j,l in enumerate(lines) if re.match(r'\s*Qg(?![sd])',l))
    m = re.search(r'VGS=-?([\d.]+) ?V, ?VDS=-?([\d.]+) ?V, ?ID=-?([\d.]+) ?A','\n'.join(lines[q0:q0+5]))
    qv,qd,qi = (float(x) for x in m.groups())
    qg = [(v or qv,t) for v,t in qg]
    primary = 4.5 if any(q[0]==4.5 for q in qg) and any(x[0]==4.5 for x in rds) else qg[0][0]
    volts = lambda v:(f'{v:g}V' if v%1==0 else f'{v:g}'.replace('.','V'))
    for v,i,t,h in sorted(rds,key=lambda x:x[0]!=primary):
        tag = '' if v==primary else volts(v)+'_'
        t = [x*1. for x in t]
        put(f'rds_on_{tag}mohm',f'VGS {v:g} V, ID {i:g} A, TJ 25 C',r,**three(t))
        if h:
            put(f'rds_on_{tag}125C_mohm',f'VGS {v:g} V, ID {i:g} A, TJ 125 C',r,**three(h))
    l = row('gFS')
    m = re.search(r'VDS=-?([\d.]+) ?V, ?ID=-?([\d.]+)',l)
    put('gfs_S',f'VDS {float(m[1]):g} V, ID {float(m[2]):g} A',r,typ=tail(l)[0])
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
    m = re.search(r'VGS=-?([\d.]+) ?V, ?VDS=-?([\d.]+) ?V, ?RL=([\d.]+)',sw)
    g = float(re.search(r'RGEN=([\d.]+)',sw)[1])
    cond = f'VGS {float(m[1]):g} V, VDS {float(m[2]):g} V, RL {float(m[3]):g} ohm, RGEN {g:g} ohm'
    for k,lab in (('td_on_ns',r'tD\(on\)'),('tr_ns',r'tr\s'),('td_off_ns',r'tD\(off\)'),('tf_ns',r'tf\s')):
        put(k,cond,r,typ=tail(row(lab))[0])
    for k,lab in (('trr_ns','trr'),('qrr_nC','Qrr')):
        l = row(lab)
        m = re.search(r'IF=-?([\d.]+) ?A, ?d[Ii]/dt=([\d.]+)',l)
        put(k,f'IF {float(m[1]):g} A, di/dt {float(m[2]):g} A/us',r,**three(tail(l)))
    return P,primary


def cond_value(p,name):
    m = re.search(name+r' ([\d.]+) ',p['cond']+' ')
    return float(m[1]) if m else None


def add_curves(rec,pdf,f):
    """Curves and what follows from them; every one compared with the table."""
    P,C,notes = rec['params'],rec['curves'],rec['notes']
    pages = page_count(pdf)
    figs,first = {},None
    for page in range(2,min(pages,6)+1):
        found = figvec.figures(str(pdf),page,tol=f.get('tol',.006),crossing=True)
        if f.get('aos') and first is None and len(found)==6:
            first = page
        for k,g in enumerate(found):
            title = re.sub(r'\s+',' ',g['title'])
            if f.get('aos'):                       # AOS sheets keep one figure order
                role = {(first,3):'rds_t',(first,4):'rds_v',(first,5):'diode',(first and first+1,0):'gate',(first and first+1,1):'cap'}.get((page,k))
                title = AOS_CAPTION.get(role)
            else:
                role = next((r for r,pattern in CAPTION.items() if r not in figs and re.search(pattern,title,re.I)
                             and not (r=='rds_t' and re.search('Gate.*Source|Drain Current',title,re.I))),None)
            if role and 'limits' in g:
                figs[role] = (page,g,title)
    def store(key,x,y,points,cond,role,scale=1.,note=None):
        page,g,title = figs[role]
        pts,tol = figcurves.thin(points,g)
        fit = lambda a:a.replace('log','logarithmic')
        c = dict(x=x,y=y,points=[[sig(a),sig(max(b,0)*scale)] for a,b in pts],cond=cond,method='digitized',src='ds',loc=f'p. {page}, "{title[:110]}"',
                 uncertainty=EXACT+f'{fit(g["x"])} x, {fit(g["y"])} y; thinned to within {tol:.1%} of the frame height; reading error about 0.3 % of full scale')
        xs = [p[0] for p in c['points']]
        c['points'] = [p for j,p in enumerate(c['points']) if j==0 or p[0]>c['points'][j-1][0]]
        if note:
            c['note'] = note
        C[key] = c
    def against(what,got,want,limit=.4):
        off = got/want-1
        if abs(off)>limit:
            raise ValueError(f'{what}: figure {got:.4g}, table {want:g}')
        return f'reads {got:.3g} against {want:g} typ in the table'+(f' ({off:+.0%}: the figure and the table disagree)' if abs(off)>.1 else '')
    gaps = rec['gaps']
    missing = lambda key,why:gaps.append(dict(key=key,reason=why))
    # on-resistance against temperature
    if 'rds_t' in figs:
        cs = figcurves.curves(figs['rds_t'][1])
        cs = [c for c in cs if len(c)>2 and c[0][0]<30 and c[-1][0]>120 and abs(figcurves.value(c,max(25,c[0][0]))-1)<.04]
        if not cs:
            raise ValueError('no normalized RDS(on) curve')
        cs.sort(key=lambda c:-c[-1][1])
        for k,c in enumerate(cs):
            many = '' if len(cs)==1 else f', curve {k+1} of {len(cs)} from the top (the sheet labels them by gate voltage)'
            hot = P.get('rds_on_125C_mohm') or P.get('rds_on_10V_125C_mohm')
            store('rds_on_vs_temperature'+('' if k==0 else f'_{k+1}'),'temperature_C','rds_on_normalized_ratio',c,(f.get('temp_drive') or 'drives as labelled in the figure')+'; normalized to 25 C'+many,'rds_t')
    else:
        missing('rds_on_vs_temperature','No normalized RDS(on) figure could be read.')
    # capacitance
    x0,x1 = figs['cap'][1]['limits'][:2]
    cs = [c for c in figcurves.curves(figs['cap'][1]) if len(c)>5 and c[-1][0]>x0+.6*(x1-x0)]
    v = cond_value(P['coss_pF'],'VDS')
    if len(cs)!=3:
        raise ValueError(f'capacitance figure: {len(cs)} curves')
    end = min(c[-1][0] for c in cs)
    v = min(v,end)
    cs.sort(key=lambda c:-figcurves.value(c,v))
    coss = cs[1]
    for key,name,c in zip(('ciss_vs_vds','capacitance_vs_vds','crss_vs_vds'),('ciss_pF','coss_pF','crss_pF'),cs):
        store(key,'vds_V',name,c,f'{name[0].upper()+name[1:4]}, VGS 0 V, f 1 MHz','cap',note=f'at {v:g} V '+against(name,figcurves.value(c,v),P[name]['typ']))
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
    P['qoss_nC'] = dict(typ=sig(float(np.sum((y[1:]+y[:-1])*np.diff(x))/2)/1e3,3),cond=f'VDS {v:g} V, VGS 0 V; not tabulated',method='computed',src='ds',loc=f'integral of the Coss curve (p. {page}) from 0 to {v:g} V'+held)
    P['eoss_nJ'] = dict(typ=sig(float(np.sum((y[1:]*x[1:]+y[:-1]*x[:-1])*np.diff(x))/2)/1e3,3),cond=f'VDS {v:g} V, VGS 0 V',method='computed',src='ds',loc=f'integral of Coss*V over the same curve'+held)
    # gate charge
    if 'gate' in figs and 'qg_nC' in P:
        cs = figcurves.curves(figs['gate'][1],span=.5)
        cs = [c for c in cs if c[0][1]<.1*figs['gate'][1]['limits'][3] and c[-1][1]>.6*figs['gate'][1]['limits'][3]]
        if cs:
            c = sorted(cs,key=lambda c:c[-1][0])[len(cs)//2]
            drive = cond_value(P['qg_nC'],'VGS')
            q = figcurves.crossing(c,min(drive,c[-1][1]) if drive<1.01*c[-1][1] else drive)
            store('gate_charge','gate_charge_nC','vgs_V',c,re.sub(r', VGS.*','',P['qg_nC']['cond'])+(f'; the middle of {len(cs)} printed drain voltages' if len(cs)>1 else ''),'gate',
                  note=f'at {drive:g} V '+against('gate charge',q,P['qg_nC']['typ']) if q else f'the curve ends at {c[-1][1]:.3g} V')
            mid = P['qgs_nC']['typ']+P['qgd_nC']['typ']/2
            P['vgs_plateau_V'] = dict(typ=sig(figcurves.value(c,mid),3),cond=re.sub(r', VGS.*','',P['qg_nC']['cond'])+f'; VGS at Qgs + Qgd/2 = {mid:.3g} nC',method='digitized',src='ds',loc=C['gate_charge']['loc'])
    if 'gate_read' in f:                       # no gate charge in the table: the corners of the printed curve
        c = next(c for c in figcurves.curves(figs['gate'][1],span=.5) if len(c)==4)
        store('gate_charge','gate_charge_nC','vgs_V',c,f['gate_read'],'gate',note='the lowest of three printed currents')
        where = dict(cond=f['gate_read'],method='digitized',src='ds',loc=C['gate_charge']['loc']+'; corners of the curve, the table has no gate charge')
        P['qg_nC'] = dict(where,typ=sig(c[3][0],3),cond=f['gate_read']+f', VGS {c[3][1]:.0f} V')
        P['qgs_nC'],P['qgd_nC'] = dict(where,typ=sig(c[1][0],3)),dict(where,typ=sig(c[2][0]-c[1][0],3))
        P['vgs_plateau_V'] = dict(where,typ=sig(c[1][1],3))
    if 'gate_charge' not in C:
        missing('gate_charge','The gate-charge figure could not be read as one curve.' if 'qg_nC' in P else 'No gate-charge table; see qg_nC.')
    # on-resistance against gate voltage
    if 'rds_v' in figs:
        g = figs['rds_v'][1]
        cs = [c for c in figcurves.curves(g) if len(c)>5]
        big = max((b for c in cs for _,b in c),default=0)
        unit = f.get('vgs_scale') or (1000 if big<20 and P['rds_on_mohm']['typ']>=20*big/3 else 1)
        if len(cs)==2:
            cs.sort(key=lambda c:c[-1][1])
            i = f.get('vgs_current') or 'drain current as stated in the figure'
            for t,c in zip((25,125),cs):
                note = None
                if t==25:
                    d = [(k,cond_value(q,'VGS'),q) for k,q in P.items() if re.fullmatch(r'rds_on_(\d+V\d*_)?mohm',k)]
                    k,d,q = max(d,key=lambda z:z[1])
                    if c[0][0]<=d<=c[-1][0]+.05:
                        note = f'at {d:g} V '+against(k,figcurves.value(c,min(d,c[-1][0]))*unit,q['typ'],.6)+f' (table at ID {cond_value(q,"ID"):g} A)'
                store(f'rds_on_vs_vgs_{t}C','vgs_V','rds_on_mohm',c,f'{i}, {t} C','rds_v',unit,note)
        else:
            missing('rds_on_vs_vgs',f'The RDS(on) against VGS figure gave {len(cs)} curves instead of two.')
    # body diode
    temps = f.get('diode_t',(125,25))
    if 'diode' in figs and temps:
        cs = [c for c in figcurves.curves(figs['diode'][1]) if len(c)>5]
        if len(cs)==len(temps):
            level = np.sqrt(max(c[0][1] for c in cs)*min(c[-1][1] for c in cs))
            cs.sort(key=lambda c:figcurves.crossing(c,level))
            i = cond_value(P['body_diode_vf_V'],'IS')
            for t,c in zip(temps,cs):
                note = None
                if t==25 and c[0][1]<=i<=c[-1][1]:
                    note = f'at {i:g} A '+against('body diode',figcurves.crossing(c,i),P['body_diode_vf_V']['typ'],.25)
                store(f'body_diode_{t}C'.replace('-','m'),'vsd_V','source_current_A',c,f'TJ {t} C, typical','diode',note=note)
    if 'body_diode_25C' not in C:
        missing('body_diode_25C','The body-diode figure could not be read curve by curve.')


def record(name,cache):
    if name in AOS:
        polarity,shared = AOS[name]
        f = dict(diode_t=(125,25),aos=True)
        pdf = cache/'aos'/f'{name}.pdf'
        P,primary = aos_rows(pdf)
        other = json.loads((partlib.ROOT/'mosfet'/f'{shared}.json').read_text())
        package = {k:v for k,v in other['package'].items()}
        two = text(pdf,2)+text(pdf,1)
        sources = [dict(id='ds',kind='datasheet',url=f'https://www.aosmd.com/pdfs/datasheet/{name}.pdf',revision=re.search(r'Rev[ .]*[\d.]+[ :]*[A-Z]\w+\.? *\d{4}',two)[0]),
                   next(s for s in other['sources'] if s['id']=='pkg')]
        maker,mpn,lib = 'Alpha & Omega Semiconductor',name,None
        family = f'{name} (AOS trench MOSFETs)'
        why_model = 'AOS product pages offer no SPICE model for these parts (checked for AO3401A).'
    else:
        f = ONSEMI[name]
        polarity = f['polarity']
        pdf = cache/'onsemi'/f"{f['file']}.pdf"
        P = declared(pdf,f['rows'])
        page,drawing = f['pkg_page'],pdf
        if page is None:                         # the sheet names the case but does not draw it
            page,drawing = 6,cache/'onsemi/bss138.pdf'
        case = re.search(r'CASE (\w+)\)',f['package']['name'])[1]
        if not re.search(rf'CASE {case}\b',text(drawing,page)) or not re.search(rf'CASE {case}\b',text(pdf,1)+text(drawing if drawing==pdf else pdf,page if drawing==pdf else 1)):
            raise ValueError(f'p. {page} is not case outline {case}')
        package = {**f['package'],'src':'ds'}
        package['loc'] = f'p. {page} '+package['loc']
        sources = [dict(id='ds',kind='datasheet',url=f"https://www.onsemi.com/pdf/datasheet/{f['file']}-d.pdf",revision=f['revision'])]
        if drawing!=pdf:
            package['src'] = 'pkg'
            sources.append(dict(id='pkg',kind='datasheet',url='https://www.onsemi.com/pdf/datasheet/bss138-d.pdf',revision=ONSEMI['BSS138']['revision']+'; used only for the case outline 318 drawing',
                                retrieved=datetime.date.fromtimestamp(drawing.stat().st_mtime).isoformat(),sha256=hashlib.sha256(drawing.read_bytes()).hexdigest()))
        if not re.search(re.escape(f['revision'].split(',')[0]),text(pdf,1)):
            raise ValueError('revision line')
        maker,mpn = 'onsemi',f.get('mpn',name)
        lib = cache/'onsemi'/f"{f.get('model',f['file'])}.lib"
        family = name
        why_model = 'onsemi serves no SPICE library under this part name (its /download/models/lib/ address returns the documentation page).'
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
    add_curves(rec,pdf,f)
    for key,why in (('qg_nC','No gate charge in the table.'),('qgs_nC','No gate charge in the table.'),('qgd_nC','No gate charge in the table.'),('rg_ohm','The sheet gives no gate resistance.'),
                    ('qrr_nC','The sheet gives no reverse-recovery charge.'),('theta_jc_K_W','No junction-to-case value'+(' (junction to lead is theta_jl_K_W).' if 'theta_jl_K_W' in P else '; only junction to ambient.')),
                    ('stock','No distributor listing looked up.')):
        if key not in P:
            rec['gaps'].append(dict(key=key,reason=why))
    if lib:
        rec['models'] = [dict(kind='spice',url=sources[-1]['url'],note=f'onsemi PSpice library {lib.name}. Not committed.')]
    else:
        rec['gaps'].append(dict(key='spice_model',reason=why_model))
    if polarity=='P':
        rec['notes'].append('P-channel: every VDS, VGS, ID, threshold and charge here is a magnitude (the sheet prints them negative); polarity carries the sign.')
    r = P['rds_on_mohm']
    drive = cond_value(r,'VGS')
    ohm = f"{r['typ']/1e3:g} / {r['max']/1e3:g} ohm" if r['typ']>=500 else f"{r['typ']:g} / {r['max']:g} mohm"
    rec['summary'] = (f"{P['vds_max_V']['max']:g} V {polarity}-channel MOSFET in {package['name'].split(' (')[0]}; {ohm} typ/max at VGS {drive:g} V, "
                      +(f"Qg {P['qg_nC']['typ']:g} nC at {cond_value(P['qg_nC'],'VGS'):g} V, " if 'qg_nC' in P else '')+f"VGS max {P['vgs_max_V']['max']:g} V, {P['id_A']['max']:g} A continuous.")
    return rec,lib,f


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*AOS,*ONSEMI,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'mosfet')
    a.add_argument('--spice',action='store_true')
    a = a.parse_args(argv)
    bad = 0
    for name in [*AOS,*ONSEMI] if 'all' in a.part else a.part:
        try:
            rec,lib,f = record(name,a.cache)
            path = a.out/partlib.filename(rec['mpn'])
            problems = partlib.check(rec,path)+partlib.missing(rec)
            if problems:
                raise ValueError(problems)
        except (ValueError,StopIteration,KeyError,TypeError,IndexError) as e:
            bad += 1
            print(f'{name}: FAILED {type(e).__name__} {e}')
            continue
        path.write_text(json.dumps(rec,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
        print(rec['mpn'],rec['summary'],'| gaps',[g['key'] for g in rec['gaps']])
        for k,c in rec['curves'].items():
            print('   ',k,len(c['points']),c.get('note',''))
        if a.spice and lib:
            subckt = f.get('subckt') or re.search(r'^\.SUBCKT\s+(\S+)',lib.read_text(errors='replace'),re.M|re.I)[1]
            spicefet.store(path,lib,subckt,f.get('pins','DGS'))
            if 'hot_model' in f:                   # the maker's model fails above 25 C: keep nothing it gives there
                rec = json.loads(path.read_text())
                rec['curves'] = {k:c for k,c in rec['curves'].items() if not (k.endswith('model_125C') or k=='rds_on_vs_temperature_model')}
                rec['notes'].append(f['hot_model'])
                path.write_text(json.dumps(rec,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
    return 1 if bad else 0


if __name__=='__main__':
    sys.exit(main())
