# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md, class `charger`) for linear single-cell lithium battery chargers from data sheets.

    python partgen_charger.py CACHE_DIR PART [PART ...] | all

CACHE_DIR/lcsc holds the sheets under their LCSC part code, each with its address in `<code>.url`, CACHE_DIR/ti those of
TI. Nothing is downloaded and nothing from the cache is committed. Table rows are declared per sheet
(partgen_fet.declared: every number must be printed on its page).
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

import figcurves
import figvec
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import declared,page_count,sig,text
from partgen_ti_switcher import quad,DS,PACKAGE,STOCK,column

F = {}
RT = 'the package drawing gives no land pattern'
SOT5 = lambda page:dict(name='SOT-23-5',loc=f'p. {page}')

MCP = '''vin_V|3|3.75//6|1|recommended supply
vin_abs_max_V|3|//7.0|1|VDD
uvlo_rising_V|3|3.3/3.45/3.6|1|VDD rising; hysteresis 70 mV
iprecharge_ratio|4|{pre}|.01|of the fast charge current, RPROG 2 to 10 k
iterm_ratio|4|{term}|.01|of the fast charge current, RPROG 2 to 10 k
prog_gain_V|15|/1000/|1|charge current times RPROG
icharge_10k_A|3|90/100/110|.001|RPROG 10 k
icharge_2k_A|3|450/505/550|.001|RPROG 2 k
icharge_max_A|3|450/505/550|.001|RPROG 2 k, the lowest allowed value
rprog_kohm|4|2//67|1|allowed range; at least 70 k or open shuts the part down
rds_on_mohm|4|/350/|1|VDD 3.75 V, 105 C
quiescent_uA|3|/510/1500|1|charging, without the charge current
standby_uA|3|/53/200|1|charge complete, no battery
battery_leakage_uA|4|/0.15/2|1|out of the battery, VDD below the stop threshold
tj_max_C|5|-40//125|1|operating range
tsd_C|5|/150/|1|hysteresis 10 K'''
OPT = dict(AC=('7.5/10/12.5','64/66.5/69','5.6/7.5/9.4',(94,96.5,99)),AD=('7.5/10/12.5','64/66.5/69','5.6/7.5/9.4',(91.5,94,96.5)),
           AT=('7.5/10/12.5','69/71.5/74','15/20/25',(91.5,94,96.5)),DC=('/100/',None,'5.6/7.5/9.4',(94,96.5,99)))
VREG = {'2':(4.2,'4.168/4.20/4.232'),'3':(4.35,'4.317/4.35/4.383'),'4':(4.4,'4.367/4.40/4.433'),'5':(4.5,'4.466/4.50/4.534')}


def mcp(chip,code,pack):
    v,line = VREG[code[0]]
    pre,vth,term,again = OPT[code[1:3]]
    rows = MCP.format(pre=pre,term=term)+f'\nvreg_V|3|{line}|1|10 mA, -5 to 55 C'
    rows += f'\nvprecharge_V|4|{vth}|{v/100}|battery rising, from its ratio to the regulated voltage; hysteresis 110 mV' if vth else ''
    rows += '\ntheta_ja_K_W|5|/230/|1|SOT-23-5, 4-layer JC51-7 board' if pack=='OT' else '\ntheta_ja_K_W|5|/76/|1|DFN, 4-layer JC51-7 board'
    lo,mid,hi = again
    return dict(rows=rows,calc={'recharge_drop_V':(dict(min=v*(1-hi/100),typ=v*(1-mid/100),max=v*(1-lo/100)),f'regulated voltage less the recharge threshold; the sheet gives the threshold as {lo:g}/{mid:g}/{hi:g} % of it','p. 4')},
        pins={'OT':'STAT VSS VBAT VDD PROG','MC':'VDD VDD VBAT VBAT STAT VSS NC PROG EP'}[pack],
        package=SOT5(11) if pack=='OT' else dict(name='DFN-8 (MC), 2 x 3 mm',body_mm=[3,2,.9],loc='p. 21 recommended land pattern C04-2123B',
            lands_mm=[[str(i+1),-.75+.5*i,1.45,.3,.75] for i in range(4)]+[[str(i+5),.75-.5*i,-1.45,.3,.75] for i in range(4)]+[['9',0,0,1.45,1.75]]),
        gaps={} if vth else dict(vprecharge_V='this option has no preconditioning: the fast charge current flows from 0 V'),
        what=f"{v:g} V, {'no preconditioning' if not vth else '10 % preconditioning'}, {'push-pull' if chip=='MCP73831' else 'open-drain'} status output")


F['C424093'] = dict(maker='Microchip',family='MCP73831, MCP73832',revision='DS20001984G',summary='500 mA linear charger for one lithium cell, {what}',
 parts={f'{chip}T-{code}I/{pack}':mcp(chip,code,pack) for chip in ('MCP73831','MCP73832') for code in ('2AC','2AT','2DC','3AC','4AD','5AC') for pack in ('OT','MC')},
 current=('I_CHARGE = 1000 V/R_PROG','p. 15 equation 5-1','R_PROG 2 kohm: 500 mA; the table gives 505 mA typical'),
 figure=(8,1,(50.05,505.7),2.0,'Fig. 2-10'),gaps=dict(tj_reg_C='no single temperature: the current falls gradually, see icharge_vs_tj'))

TOP = dict(maker='Top Power ASIC',gaps=dict(icharge_vs_tj='the sheet gives the regulated junction temperature only'))
TOPROWS = '''vreg_V|{p}|4.158/4.2/4.242|1|40 mA, 0 to 85 C
vprecharge_V|{p}|2.8/2.9/3.0|1|battery rising; hysteresis 80 mV
recharge_drop_V|{q}|100/150/200|.001|regulated voltage less the recharge threshold
rds_on_mohm|{q}|/650/|1|between VCC and BAT
battery_leakage_uA|{p}|/1/2|1|out of the battery, VCC 0 V
quiescent_uA|{p}|/150/500|1|charging, without the charge current
tj_max_C|2|//145|1|absolute maximum junction temperature'''
F['C16581'] = dict(TOP,family='TP4056',revision='REV_2.4',summary='1 A linear charger for one lithium cell, {what}',
 parts={'TP4056-42-ESOP8':dict(what='4.2 V, thermal regulation, battery temperature input, two status outputs',pins='TEMP PROG GND VCC BAT STDBY CHRG CE',pad='GND (exposed pad)',package=dict(name='ESOP-8 with thermal pad',loc='p. 7 pin functions; pad to ground: thermal considerations'),
  rows=TOPROWS.format(p=5,q=5)+'''
vin_V|5|4.0/5/8.0|1|input supply
vin_abs_max_V|2|//8|1|VCC
uvlo_rising_V|5|3.5/3.7/3.9|1|VCC rising; hysteresis 200 mV
prog_gain_V|7|/1100/|1|charge current times RPROG
icharge_max_A|5|850/1000/1150|.001|RPROG 1.1 k
icharge_2k2_A|5|425/500/575|.001|RPROG 2.2 k
iprecharge_ratio|5|120/130/140|.001|RPROG 1.1 k: 130 mA over the 1000 mA fast charge current
iterm_ratio|5|120/130/140|.001|RPROG 1.1 k: 130 mA over the 1000 mA fast charge current
standby_uA|5|/55/100|1|charge complete
tj_reg_C|5|/145/|1|the charge current falls to hold this junction temperature
theta_ja_K_W|12|/125/|1|value the sheet assumes in its worked example''')},
 current=('I_BAT = V_PROG/R_PROG*1100, V_PROG = 1 V','p. 7','R_PROG 1.1 kohm: 1000 mA'),notes=['Page 2 lists 145 C both as the absolute maximum and, on page 5, as the regulated temperature. Many other makers sell a chip under this number with other constants.'])
F['C725790'] = dict(maker='UMW',family='TP4056',revision='May.2025',summary='1 A linear charger for one lithium cell, {what}',
 parts={'TP4056':dict(what='4.2 V, thermal regulation, reverse battery protection, battery temperature input, two status outputs',pins='TEMP PROG GND VCC BAT STDBY CHRG CE',pad='thermal pad (the data sheet does not say to which net)',package=dict(name='ESOP-8 with thermal pad',loc='p. 2 pin description'),
  rows='''vreg_V|6|4.17/4.2/4.263|1|0 to 85 C
vin_V|6|4//6.5|1|input supply
vin_abs_max_V|4|-0.3//6.5|1|VCC
uvlo_rising_V|6|3.7/3.8/3.93|1|VCC rising; hysteresis 200 mV
prog_gain_V|12|/1200/|1|charge current times RPROG, within 10 %
icharge_max_A|6|930/1000/1070|.001|RPROG 1.2 k
icharge_2k4_A|6|465/500/535|.001|RPROG 2.4 k
iprecharge_ratio|6|80/100/120|.001|RPROG 1.2 k: 100 mA over the 1000 mA fast charge current
vprecharge_V|6|2.8/2.9/3|1|battery rising; hysteresis 80 mV
iterm_ratio|6|0.085/0.1/0.115|1|RPROG 1.2 k: 0.1 A over the 1 A fast charge current
recharge_drop_V|7|/50/100|.001|regulated voltage less the recharge threshold
quiescent_uA|6|/240/500|1|charging, without the charge current
standby_uA|6|/50/100|1|charge complete
battery_leakage_uA|6|0//1|1|out of the battery, VCC 0 V
tj_reg_C|11|/135/|1|the charge current falls above this junction temperature
pd_W|4|//1500|.001|maximum power dissipation''',where=dict(tj_reg_C='p. 11 thermal limiting, also p. 13'))},
 current=('I_BAT = 1200 V/R_PROG','p. 12','R_PROG 1.2 kohm: 1000 mA'),gaps=dict({k:'not in the data sheet' for k in ('rds_on_mohm','tj_max_C','theta_ja_K_W')},icharge_vs_tj='the sheet gives the regulated junction temperature only'))
SMALL = '''
vin_V|3|4.0/5/9.0|1|input supply
uvlo_rising_V|3|3.4/3.6/3.8|1|VCC rising; hysteresis 200 mV
prog_gain_V|4|/1000/|1|charge current times RPROG, from the soft-start row
icharge_10k_A|3|90/100/110|.001|RPROG 10 k
iterm_ratio|3|8/10/12|.01|RPROG 10 k: 10 mA over 100 mA
tj_reg_C|4|/120/|1|the charge current falls to hold this junction temperature
theta_ja_K_W|{t}|/150/|1|value the sheet uses in its worked example'''
F['C12044'] = dict(TOP,family='TP4057',revision='TP4057 data sheet, undated',nocheck=True,summary='500 mA linear charger for one lithium cell, {what}',
 parts={'TP4057-42-SOT26-R':dict(what='4.2 V, thermal regulation, reverse battery protection, two status outputs',pins='CHRG GND BAT VCC STDBY PROG',package=dict(name='SOT-23-6',loc='p. 5 pin functions'),
  rows=TOPROWS.format(p=3,q=4)+SMALL.format(t=10)+'''
vin_abs_max_V|2|//9|1|VCC
icharge_max_A|3|480/500/520|.001|RPROG 1.6 k
icharge_2k_A|3|380/400/420|.001|RPROG 2 k
iprecharge_ratio|3|10/15/20|.01|RPROG 10 k: 15 mA over 100 mA
standby_uA|3|/40/100|1|charge complete''')},
 current=('I_BAT = 1000 V/R_PROG up to about 0.3 A; above it the sheet needs a lower resistor: 2 kohm for 400 mA, 1.6 kohm for 500 mA','p. 3 and p. 4','R_PROG 10 kohm: 100 mA'),
 notes=['At high current the charge current is below 1000 V/R_PROG: 400 mA at 2 kohm (500 by the formula), 500 mA at 1.6 kohm (625).'],fixed_table=[[1.6,.5],[2.,.4],[10.,.1]])
F['C32574'] = dict(TOP,family='TP4054',revision='TP4054 data sheet, undated',nocheck=True,summary='800 mA linear charger for one lithium cell, {what}',
 parts={'TP4054-42-SOT25-R':dict(what='4.2 V, thermal regulation, one status output',pins='CHRG GND BAT VCC PROG',package=SOT5('5 and 6 pin functions'),
  rows=TOPROWS.format(p=3,q=4)+SMALL.format(t=9)+'''
vin_abs_max_V|2|//10|1|VCC
icharge_max_A|2|//800|.001|programmable range
icharge_1k66_A|3|250/400/450|.001|RPROG 1.66 k
iprecharge_ratio|3|15/25/35|.01|RPROG 10 k: 25 mA over 100 mA
standby_uA|3|/45/100|1|charge complete''')},
 current=('I_BAT = 1000 V/R_PROG at low current; the table gives 400 mA at 1.66 kohm','p. 3 and p. 4','R_PROG 10 kohm: 100 mA'),
 notes=['At high current the charge current is below 1000 V/R_PROG: 400 mA typical at 1.66 kohm (602 by the formula).'],fixed_table=[[1.66,.4],[10.,.1]])
BL4054 = '''vin_V|1|4.5//6.5|1|input supply of the application circuit
vin_abs_max_V|2|-0.3//10|1|VCC
vin_ovp_V|5|6.8/7/7.2|1|input overvoltage protection; hysteresis 200 mV
uvlo_rising_V|5|3.7/3.9/4.1|1|VCC rising; hysteresis 200 mV
vreg_V|5|4.158/4.2/4.242|1|VCC 5 V, 25 C
prog_gain_V|9|/1000/|1|charge current times RPROG
icharge_max_A|2|//800|.001|absolute maximum current of the BAT pin
icharge_2k_A|5|465/500/535|.001|RPROG 2 k
icharge_10k_A|5|93/100/107|.001|RPROG 10 k
iprecharge_ratio|5|20/50/70|.002|RPROG 2 k: 50 mA over the 500 mA fast charge current
vprecharge_V|5|2.8/2.9/3|1|battery rising; hysteresis 100 mV
iterm_ratio|6|85/100/115|.001|PROG pin threshold of 100 mV over its 1 V while charging
rds_on_mohm|6|/600/|1|between VCC and BAT
quiescent_uA|5|/300/2000|1|charging, without the charge current, with the PROG pin current
standby_uA|5|/100/500|1|charge complete
shutdown_uA|5|/25/50|1|VCC below the battery voltage or the lockout
battery_leakage_uA|5|//2|1|out of the battery, automatic shutdown (no input)
tj_reg_C|6|/120/|1|the charge current falls to hold this junction temperature
tj_max_C|2|//125|1|absolute maximum junction temperature
'''
F['C194062'] = dict(maker='Shanghai Belling',family='BL4054/BL4054B',revision='BL4054/BL4054B Rev 1.4',summary='800 mA linear charger for one lithium cell, {what}',
 parts={m:dict(what='4.2 V, trickle charge, thermal regulation, 7 V overvoltage cutoff, one status output',pins='CHRG GND BAT VCC PROG',printed='BL4054B-4.2',package=dict(name=k,loc=f'p. 2 top view, p. {q} outline'),
  calc=dict(recharge_drop_V=(dict(min=.1,typ=.15,max=.2),'4.2 V less the recharge threshold of 4, 4.05 and 4.1 V','p. 6 electrical characteristics')),
  rows=BL4054+f'theta_ja_K_W|2|/{ja}/|1|about one square of 1 oz copper\ntheta_jc_K_W|2|/{jc}/|1|junction to case')
  for m,k,q,ja,jc in (('BL4054B-42TPRN','SOT-23-5',16,250,130),('BL4054B-42TPTRN','TSOT-23-5',15,220,110))},
 current=('I_CHG = 1000 V/R_PROG','p. 9','R_PROG 2 kohm: 500 mA, a row of the table'),gaps=dict(icharge_vs_tj='the sheet draws the charge current against ambient temperature only; it falls to hold the junction at 120 C'),
 notes=['The order code is composed from the table on p. 1: BL4054B, 42 for 4.2 V, T trickle charge, P standard, RN for SOT23-5 or TRN for TSOT23-5. BL4054B starts charging at power-on whatever the battery voltage; BL4054 first waits for it to be below the recharge threshold.'])
F['bq21040'] = dict(maker='Texas Instruments',family='bq21040',revision='SLUSCE2D – APRIL 2016 – REVISED JANUARY 2019',summary='800 mA linear charger for one lithium cell, {what}',
 parts={'BQ21040DBVR':dict(what='4.2 V, thermal regulation, input voltage regulation, 30 V input rating with 6.65 V overvoltage cutoff',pins='TS OUT CHG ISET GND VIN',ti='DBV6',rows='''vreg_V|5|4.16/4.2/4.23|1|25 mA, VIN 5.5 V
vin_V|4|4.45//6.45|1|recommended operating conditions; cut off above 6.65 V
vin_abs_max_V|3|-0.3//30|1|IN
vin_ovp_V|4|6.5/6.65/6.8|1|input overvoltage protection
vin_dpm_V|4|4.24/4.3/4.46|1|the charge current falls to hold the input here
uvlo_rising_V|4|3.15/3.3/3.45|1|VIN rising; hysteresis 227 mV
icharge_max_A|4|//0.8|1|recommended operating conditions
prog_gain_V|5|490/540/590|1|charge current times RISET, 60 mA to 1 A
prog_gain_low_V|5|470/527/605|1|charge current times RISET, 25 to 60 mA
rprog_kohm|4|0.675//10.8|1|RISET
iprecharge_ratio|5|18/20/22|.01|of the fast charge current
vprecharge_V|5|2.4/2.5/2.6|1|battery rising
iterm_ratio|5|9/10/11|.01|of the fast charge current, RISET 1 k
recharge_drop_V|5|70/95/120|.001|regulated voltage less the recharge threshold
rds_on_mohm|5|/325/550|2|0.5 A: dropout of 325 mV typ, 550 max
quiescent_uA|5|//1000|1|VIN 6 V, no load
standby_uA|5|//125|1|TS low
battery_leakage_uA|5|//1|1|VIN 0 V
tj_reg_C|6|/125/|1|the charge current falls to hold this junction temperature
tj_max_C|4|0//125|1|recommended operating conditions
theta_ja_K_W|4|/130.8/|1|JEDEC board''')},
 current=('I_OUT = K_ISET/R_ISET, K_ISET = 540 A*ohm','p. 5 fast charge','R_ISET 1.08 kohm: 500 mA, the condition of the dropout row'),gaps=dict(icharge_vs_tj='the sheet gives the regulated junction temperature only'))


BQ2404 = '''vin_V|6|4.45//6.45|1|recommended operating conditions, restricted by the input regulation and the overvoltage cutoff
vin_abs_max_V|6|-0.3//30|1|IN
vin_ovp_V|7|6.5/6.65/6.8|1|input overvoltage protection
vin_dpm_V|7|4.24/4.3/4.46|1|adaptor mode: the charge current falls to hold the input here
uvlo_rising_V|7|3.15/3.3/3.45|1|VIN rising; hysteresis 227 mV
icharge_max_A|6|//1|1|recommended operating conditions
iin_max_usb500_A|7|430/462/500|.001|ISET2 high
iin_max_usb100_A|7|85/92/100|.001|ISET2 open
rprog_kohm|6|0.540//10.8|1|RISET
iprecharge_ratio|8|18/20/22|.01|of the fast charge current, PRE-TERM open
vprecharge_V|8|2.4/2.5/2.6|1|battery rising
iterm_ratio|8|9/10/11|.01|of the fast charge current, PRE-TERM open, RISET 1 k
recharge_drop_V|8|0.070/0.095/0.120|1|regulated voltage less the recharge threshold
rds_on_mohm|8|/325/500|2|0.5 A: dropout of 325 mV typ, 500 max
quiescent_uA|7|/0.8/1|1000|VIN 6 V, no load
standby_uA|7|//125|1|TS low
battery_leakage_uA|7|//1|1|VIN 0 V
tj_reg_C|9|/125/|1|the charge current falls to hold this junction temperature
tj_max_C|6|0//125|1|recommended operating conditions
tsd_C|9|/155/|1|thermal shutdown
theta_ja_K_W|7|/63.5/|1|JEDEC board
theta_jb_K_W|7|/33.9/|1|JEDEC board
'''
TJREG = 'the sheet gives the regulated junction temperature only'
F['bq24040'] = dict(maker='Texas Instruments',family='bq24040, bq24045',revision='SLUS941H – SEPTEMBER 2009 – REVISED FEBRUARY 2021',summary='1 A linear charger for one lithium cell, {what}',
 parts={m:dict(what=f'{v} V, thermal regulation, input voltage regulation, 30 V input rating with 6.65 V overvoltage cutoff, USB 100 and 500 mA limits',pins='IN ISET VSS PRE-TERM PG NC ISET2 CHG TS OUT PAD',ti='DSQ',
  rows=BQ2404+rows) for m,v,rows in (('BQ24040DSQR','4.2','''vreg_V|8|4.16/4.2/4.23|1|25 mA, VIN 5.5 V
prog_gain_V|8|510/540/570|1|charge current times RISET, 50 mA to 1 A
prog_gain_low_V|8|480/527/600|1|charge current times RISET, 25 to 50 mA'''),('BQ24045DSQR','4.35','''vreg_V|8|4.30/4.35/4.40|1|25 mA, VIN 5.5 V
prog_gain_V|8|510/560/585|1|charge current times RISET, 50 mA to 1 A
prog_gain_low_V|8|480/557/596|1|charge current times RISET, 25 to 50 mA'''))},
 current=('I_OUT = K_ISET/R_ISET','p. 8 fast charge','BQ24040, R_ISET 0.54 kohm: 1 A, the condition of the dropout row'),gaps=dict(icharge_vs_tj=TJREG))
PATH = 'The system output has its own switch: a load there takes input current first, and the charge current falls when the input limit or the output voltage is reached. '
def bq2407(pins,ovp,vin,sys,**k):
    return dict(k,pins=pins,what=f'4.2 V, power path with a {sys} system output, thermal regulation, 26 V input rating',calc=dict(rds_on_mohm=(dict(typ=350,max=575),'IN to OUT 300 mV typ, 475 max at 1 A plus the battery switch 50 mV typ, 100 max at 1 A','p. 12 power path')),
      rows=f'''vin_V|8|{vin}|1|input operating range
vin_abs_max_V|10|-0.3//28|1|IN
vin_ovp_V|12|{ovp}|1|input overvoltage protection
vin_dpm_V|12|4.35/4.5/4.63|1|USB modes: the input current falls to hold the input here
uvlo_rising_V|12|3.2/3.3/3.4|1|VIN rising
vreg_V|13|4.16/4.20/4.23|1|battery charge voltage
icharge_max_A|13|//1500|.001|fast charge current range
iin_max_usb500_A|12|450/475/500|.001|EN1 high, EN2 low
iin_max_usb100_A|12|90/95/100|.001|EN1 and EN2 low
ilim_gain_V|12|1500/1610/1720|1|input current limit times RILIM, 0.5 to 1.5 A
vsys_V|12|{'5.4/5.5/5.6' if sys=='5.5 V' else '4.3/4.4/4.5'}|1|system output regulation
rds_on_in_mohm|12|/300/475|1|IN to OUT, dropout at 1 A
rds_on_bat_mohm|12|/50/100|1|BAT to OUT, dropout at 1 A
prog_gain_V|13|797/890/975|1|charge current times RISET
prog_gain_pre_V|13|70/88/106|1|precharge current times RISET
vprecharge_V|13|2.9/3/3.1|1|battery rising
iterm_ratio|13|0.09/0.1/0.11|1|of the fast charge current, internally set, input not in USB100 mode
recharge_drop_V|13|60/100/140|.001|regulated voltage less the recharge threshold
quiescent_uA|12|/1.1/1.5|1000|VIN 6 V, no load
battery_leakage_uA|12|/4.3/6.5|1|no input, no load, TJ 85 C
tj_reg_C|13|/125/|1|the charge current falls to hold this junction temperature
tj_max_C|10|//125|1|operating range of the table heading
tsd_C|13|/155/|1|thermal shutdown
theta_ja_K_W|11|/44.5/|1|JEDEC board
theta_jb_K_W|11|/17.2/|1|JEDEC board''')
RGTB = dict(package=dict(name='VQFN-16 (RGT0016B)',loc='p. 7 pin configuration'),gaps={'package.lands_mm':'the sheet draws the land pattern of the C outline only (RGT0016C, p. 53); this part has the B outline'})
F['bq24075'] = dict(maker='Texas Instruments',family='bq24072 to bq24079',revision='SLUS810N – SEPTEMBER 2008 – REVISED OCTOBER 2021',summary='1.5 A linear charger for one lithium cell, {what}',
 parts={'BQ24073RGTR':bq2407('TS BAT BAT CE EN2 EN1 PGOOD VSS CHG OUT OUT ILIM IN TMR TD ISET PAD','6.4/6.6/6.8','4.35//6.6','4.4 V',**RGTB),
  'BQ24074RGTR':bq2407('TS BAT BAT CE EN2 EN1 PGOOD VSS CHG OUT OUT ILIM IN TMR ITERM ISET PAD','10.2/10.5/10.8','4.35//10.5','4.4 V',**RGTB),
  'BQ24075RGTR':bq2407('TS BAT BAT CE EN2 EN1 PGOOD VSS CHG OUT OUT ILIM IN TMR SYSOFF ISET PAD','6.4/6.6/6.8','4.35//6.6','5.5 V',ti='RGT')},
 current=('I_CHG = K_ISET/R_ISET, K_ISET = 890 A*ohm','p. 13 battery charger','R_ISET 0.89 kohm: 1 A'),gaps=dict(icharge_vs_tj=TJREG),notes=[PATH+'The charge current is programmed with 0.59 to 8.9 kohm.'],
 ratio=dict(typ=88/890,cond='precharge factor 88 over the fast charge factor 890; prog_gain_pre_V has the limits',loc='p. 13 battery charger'))
F['bq25185'] = dict(maker='Texas Instruments',family='bq25185',revision='SLUSF65B – OCTOBER 2023 – REVISED AUGUST 2026',summary='1 A linear charger for one lithium cell, {what}',
 parts={'BQ25185DLHR':dict(what='3.6 to 4.4 V set by resistor, power path with a 4.5 V system output, thermal regulation, 25 V input rating',pins='SYS BAT STAT2 CE GND TS/MR ILIM/VSET ISET STAT1 IN PAD',ti='DLH',
  calc=dict(vreg_V=(dict(min=4.2*.995,typ=4.2,max=4.2*1.005),'4.2 V setting, 0.5 % accuracy; other settings 3.6 to 4.4 V','p. 7 VREG_ACC'),
   rds_on_mohm=(dict(typ=445,max=610),'input switch 330 mohm typ, 470 max plus battery switch 115 typ, 140 max','p. 7 battery charger')),
  rows='''vin_V|6|3.6//18|1|input voltage operating range
vin_abs_max_V|5|-0.3//25|1|IN
vin_ovp_V|6|18/18.5/19|1|input overvoltage protection
uvlo_rising_V|6|/3/3.15|1|VIN rising, threshold to start charging
icharge_max_A|7|//1000|.001|charge current range
icharge_375R_A|7|720/800/880|.001|RISET 375 ohm
icharge_600R_A|7|450/500/550|.001|RISET 600 ohm
iin_limit_1050mA_A|6|995/1050/1100|.001|highest input current limit setting
iin_limit_500mA_A|6|450/475/498|.001|500 mA setting
iin_limit_100mA_A|6|80/90/98|.001|100 mA setting
vsys_V|7|/4.5/|1|system output regulation, charge voltage up to 4.3 V
rds_on_in_mohm|7|/330/470|1|input switch, 1 A
rds_on_bat_mohm|7|/115/140|1|battery switch, 400 mA
prog_gain_V|7|285/300/315|1|charge current times RISET
iprecharge_ratio|7|/20/|.01|of the fast charge current
vprecharge_V|7|2.9/3/3.1|1|battery rising
iterm_ratio|7|/10/|.01|of the fast charge current
recharge_drop_V|7|/100/|.001|regulated voltage less the recharge threshold
quiescent_uA|6|/0.75/1|1000|charge enabled, without the charge current
battery_leakage_uA|6|/4/5|1|no input, TJ 0 to 85 C
tj_reg_C|8|/100/|1|the charge current falls to hold this junction temperature
tj_max_C|6|-40//125|1|recommended operating conditions
tsd_C|8|/150/|1|thermal shutdown
theta_ja_K_W|5|/68.3/|1|JEDEC board
theta_jb_K_W|5|/34.7/|1|JEDEC board''')},
 current=('I_CHG = K_ISET/R_ISET, K_ISET = 300 A*ohm','p. 7 battery charger','R_ISET 0.6 kohm: 500 mA, a row of the table'),gaps=dict(icharge_vs_tj=TJREG),notes=[PATH+'Below 1.8 V the battery gets 7 mA.'])


F['C462648'] = dict(maker='Analog Devices (Linear Technology)',family='LTC4054-4.2',revision='405442xf',summary='800 mA linear charger for one lithium cell, {what}',
 parts={'LTC4054ES5-4.2#TRPBF':dict(what='4.2 V, trickle charge, thermal regulation, one status output',pins='CHRG GND BAT VCC PROG',printed='LTC4054ES5-4.2',package=dict(name='TSOT-23-5 (S5)',body_mm=[2.9,1.625,1.],
  lands_mm=[[str(i+1),-1.31,(i-1)*.95,1.22,.62] for i in range(3)]+[['4',1.31,.95,1.22,.62],['5',1.31,-.95,1.22,.62]],
  loc='p. 15 "Recommended solder pad layout": pads 1.22 x 0.62 mm (the largest width), 0.95 pitch, rows 2.62 apart centre to centre; body at mid tolerance, highest height. Pins from p. 2'),rows='''vin_V|2|4.25//6.5|1|input supply
vin_abs_max_V|2|-0.3//10|1|VCC
uvlo_rising_V|2|3.7/3.8/3.92|1|VCC rising; hysteresis 200 mV
vreg_V|2|4.158/4.2/4.242|1|40 mA, 0 to 85 C
prog_gain_V|3|/1000/|1|charge current times RPROG
icharge_max_A|2|//800|.001|absolute maximum current of the BAT pin
icharge_2k_A|2|465/500/535|.001|RPROG 2 k
icharge_10k_A|2|93/100/107|.001|RPROG 10 k
iprecharge_ratio|2|20/45/70|.002|RPROG 2 k: 45 mA over the 500 mA fast charge current
vprecharge_V|2|2.8/2.9/3.0|1|battery rising; hysteresis 80 mV
iterm_ratio|2|0.085/0.10/0.115|1|of the fast charge current
recharge_drop_V|2|100/150/200|.001|float voltage less the recharge threshold
rds_on_mohm|3|/600/|1|between VCC and BAT
quiescent_uA|2|/300/2000|1|charging, RPROG 10 k, without the charge current, with the PROG pin current
standby_uA|2|/200/500|1|charge complete
shutdown_uA|2|/25/50|1|PROG open, or VCC below the battery voltage or the lockout
battery_leakage_uA|2|/1/2|1|magnitude, VCC 0 V; 2.5 typ, 6 max into the pin in standby
tj_reg_C|3|/120/|1|the charge current falls to hold this junction temperature
tj_max_C|2|//125|1|absolute maximum junction temperature
theta_ja_K_W|2|80//150|1|depending on the board''')},
 current=('I_BAT = 1000 V/R_PROG','p. 2 and 3','R_PROG 2 kohm: 500 mA, a row of the table'),gaps=dict(icharge_vs_tj='the sheet draws the charge current against ambient temperature only; it falls to hold the junction at 120 C'))
def mcp71(what,uv=(.05,.15,.25)):
    v = 4.2
    return dict(what=f'{v} V, {what}, power path (system output OUT before the battery), thermal regulation, resistor-set termination, voltage proportional current control',
     pins='OUT VPCC SEL PROG2 THERM PG STAT2 STAT1/LBO TE VSS VSS PROG3 PROG1 VBAT VBAT VBAT_SENSE CE IN IN OUT EP',
     package=dict(name='QFN-20 (ML)',body_mm=[4,4,.9],lands_mm=quad(20,4,.5,.8,.3,2.8),loc='p. 2 top view and recommended land pattern: pitch 0.5, C 4.0, X1 0.30, Y1 0.80, pad 2.8 mm'),
     calc=dict(vin_V=(dict(min=v+.3,max=6.),'VREG + 0.3 V to 6 V','p. 4 supply voltage'),uvlo_rising_V=(dict(zip(('min','typ','max'),(v+x for x in uv))),'VREG plus 0.05, 0.15 and 0.25 V; hysteresis 90 mV','p. 4 UVLO start threshold'),
       vprecharge_V=(dict(min=.69*v,typ=.72*v,max=.75*v),'69, 72 and 75 % of VREG, battery rising; hysteresis 105 mV','p. 5 precondition current threshold ratio'),
       iterm_ratio=(dict(min=.075,typ=.1,max=.125),'PROG3 10 k (75, 100, 125 mA) over the 1 A of PROG1 1 k; in general R_PROG1/R_PROG3','p. 5 charge termination and fast charge current')),
     rows='''vreg_V|4|4.179/4.20/4.221|1|10 mA, -5 to 55 C
icharge_max_A|1|//1|1|programmable range, 50 mA up
prog_gain_V|19|/1000/|1|charge current times RPROG1, SEL high
icharge_1k_A|5|900/1000/1100|.001|PROG1 1 k, SEL high
icharge_10k_A|5|90/100/110|.001|PROG1 10 k, SEL high
iin_limit_ac_A|5|1500/1650/1800|.001|input, SEL high: system load and charge together
iin_limit_500mA_A|5|400/450/500|.001|input, SEL low, PROG2 high
iin_limit_100mA_A|5|80/90/100|.001|input, SEL low, PROG2 low
vpcc_threshold_V|5|/1.23/|1|the charge current falls to hold VPCC here
iprecharge_ratio|5|7.5/10/12.5|.01|of the fast charge current
iterm_10k_A|5|75/100/125|.001|PROG3 10 k
iterm_100k_A|5|7.5/10/12.5|.001|PROG3 100 k
recharge_drop_V|5|0.09/0.15/0.21|1|VREG less the recharge threshold
rds_on_mohm|6|/200/|1|charge transistor, OUT to VBAT, TJ 105 C
rds_on_in_mohm|5|/200/|1|IN to OUT, TJ 105 C
rds_on_bat_mohm|6|/200/|1|VBAT to OUT, TJ 105 C
quiescent_uA|4|/2500/3750|1|charging, without the charge current
standby_uA|4|/260/350|1|charge complete
shutdown_uA|4|/28/50|1|input below the battery or the lockout
battery_leakage_uA|6|/30/40|1|shutdown, or battery feeding OUT without load
tsd_C|7|/150/|1|thermal shutdown, 10 C hysteresis
tj_max_C|8|-40//125|1|operating junction temperature
vin_abs_max_V|4|//7.0|1|IN
theta_ja_K_W|8|/50/|1|4-layer JEDEC board''')
F['C5121473'] = dict(maker='Microchip',family='MCP73871',revision='DS20002090F',summary='1 A linear charger for one lithium cell, {what}',
 parts={f'MCP73871{t}-{c}I/ML':dict(mcp71(w),printed=c) for t in ('','T') for c,w in (('2CC','6 h timer, 3.1 V low-battery output'),('2CA','6 h timer, no low-battery output'),('2AA','no timer, no low-battery output'))},
 current=('I_REG = 1000 V/R_PROG1 with SEL high; the termination current is 1000 V/R_PROG3','p. 19 section 4.5 and p. 21','R_PROG1 1 kohm: 1000 mA, a row of the table'),
 gaps=dict(tj_reg_C='no single temperature: the current falls gradually',icharge_vs_tj='the figure of the charge current against temperature was not read'),
 notes=['T in the order code is tape and reel. The charge current is also bounded by the input current limit less the system load.'])


def record(mpn,cache):
    file,f = next((k,v) for k,v in F.items() if mpn in v['parts'])
    q,ti = f['parts'][mpn],f['maker']=='Texas Instruments'
    pdf = cache/('ti' if ti else 'lcsc')/(file+'.pdf')
    pages = [text(pdf,i) for i in range(1,page_count(pdf)+1)]
    if not f.get('nocheck') and not any(re.sub('[−–‐‑－]','-',f['revision']) in re.sub(r'\s+',' ',p) for p in pages):
        raise ValueError(f'{mpn}: {f["revision"]} is not printed')
    if not any(q.get('printed',mpn) in p for p in pages):
        raise ValueError(f'{mpn} is not in the data sheet')
    P = declared(pdf,q['rows'])
    for k,(v,cond,loc) in q.get('calc',{}).items():
        P[k] = dict(**{a:sig(b,3) for a,b in v.items()},cond=cond,src='ds',loc=loc,method='computed')
    for k,loc in q.get('where',{}).items():          # a number of the running text
        P[k].update(loc=loc,method='text')
    if 'ratio' in f:
        P['iprecharge_ratio'] = dict(typ=sig(f['ratio']['typ'],3),cond=f['ratio']['cond'],src='ds',loc=f['ratio']['loc'],method='computed')
    P = {k:P[k] for k in sorted(P,key=lambda k:partlib.REQUIRED['charger'].index(k) if k in partlib.REQUIRED['charger'] else 99)}
    C = {}
    if 'figure' in f:
        page,index,start,r,title = f['figure']
        g = figvec.figures(pdf,page,tol=.03)[index]
        c, = [c for c in figcurves.curves(g) if all(abs(a/b-1)<.01 for a,b in zip(c[0],start))]
        C['icharge_vs_tj'] = dict(x='tj_C',y='icharge_A',points=[[sig(x,4),sig(y*1e-3,4)] for x,y in figcurves.thin(c,g)[0]],cond=f'R_PROG {r:g} kohm, typical',src='ds',
            loc=f'p. {page} {title}',method='digitized',uncertainty='2 % of the axis')
    if 'fixed_table' in f:
        C['icharge_vs_rprog'] = dict(x='rprog_kohm',y='icharge_A',points=f['fixed_table'],cond='typical values of the table',src='ds',loc='p. 3 electrical characteristics',method='table')
    expr,loc,check = f['current']
    pins = {str(i+1):x for i,x in enumerate(q['pins'].split())}
    if 'pad' in q:
        pins['EP'] = q['pad']
    why = {**f.get('gaps',{}),**q.get('gaps',{})}
    if q.get('ti'):
        drawing,name,body,lands,numbers = PACKAGE[q['ti']]
        page = next(i for i in range(len(pages),0,-1) if drawing in pages[i-1] and 'BOARD LAYOUT' in pages[i-1])
        for n in numbers.split():
            if n not in pages[page-1]:
                raise ValueError(f'{mpn}: {n} is not on the land drawing')
        package = dict(name=name,body_mm=body,pins=pins,lands_mm=lands,src='ds',loc=f'p. {page} {drawing} land pattern')
    else:
        package = dict(q['package'],pins=pins,src='ds')
        if 'lands_mm' not in package:
            why.setdefault('package.lands_mm',RT)
    url = DS.format(file) if ti else pdf.with_suffix('.url').read_text().strip()
    src = dict(id='ds',kind='datasheet',url=url,revision=f['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
    if not ti:
        src['note'] = f"copy of the maker's sheet kept by LCSC under {file}"
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'charger'},status='research record',summary=f"{mpn}: {f['summary'].format(what=q['what'])}, {package['name']}.",
        family=f['family'],variants=[dict(mpn=m,note='this record' if m==mpn else 'own record') for m in f['parts']],sources=[src],params=P,curves=C,
        equations=dict(charge_current=dict(expr=expr,src='ds',loc=loc,method='text',check=check)),notes=f.get('notes',[]),package=package)
    rec = json.loads(json.dumps({k:v for k,v in rec.items() if v}))
    for k in partlib.missing(rec):
        if k not in why:
            raise ValueError(f'{mpn}: {k} is missing and no reason is given')
    rec['gaps'] = [dict(key=k,reason=why[k]) for k in [*partlib.missing(rec),*(['package.lands_mm'] if 'package.lands_mm' in why else [])]]+[STOCK]
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_args(argv)
    folder = partlib.ROOT/'charger'
    folder.mkdir(exist_ok=True)
    for mpn in [m for f in F.values() for m in f['parts']] if a.mpn==['all'] else a.mpn:
        partlib.write(folder/partlib.filename(mpn),record(mpn,a.cache))


if __name__=='__main__':
    sys.exit(main())
