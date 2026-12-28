# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of switches between a supply and its load (class load_switch): load switches, USB power switches, eFuses, ideal diodes, power multiplexers.

    partgen_loadswitch.py CACHE MPN... | all [--show]          rowgen.py describes the entries

rds_on_mohm is the resistance at 25 C, vin_at_V and the current its condition names; rds_on_hot_mohm the maximum at the hot end.
rds_on_vs_vin comes from a figure or from the rows of the table (method table). reverse_leakage_uA is the current into the output
with the switch off and the output above the input; a part whose body diode conducts then has a gap. switch_leakage_uA is the input
current with the switch off of a part whose supply is another pin.
"""
import sys

import rowgen

F = {}
TI = 'Texas Instruments'
NOLIM = 'The data sheet describes no current limit; the pulsed current rating is all it gives.'
BODY = 'No reverse blocking: the body diode of the switch conducts from the output to the input.'
NORCB = 'The data sheet does not mention reverse current.'
NODIS = 'This version has no output discharge.'
RT = ('rds_on_vs_temperature','temperature_C','rds_on_mohm')
RV = ('rds_on_vs_vin','vin_V','rds_on_mohm')


def fig(kind,page,index,x,y,cond,title,*opt,sy=1):
    return (page,index,(x,y),*kind,1,sy,cond,title,*opt)


def tab(page,points,cond,name='rds_on_vs_vin',x='vin_V',y='rds_on_mohm'):
    """A curve from table rows: '1.8:105 3.6:90 5:89'."""
    return {name:dict(x=x,y=y,points=[[float(v) for v in p.split(':')] for p in points.split()],cond=cond,method='table',loc=f'p. {page} electrical characteristics')}


def ti(theta,page,pkg,jt=None,jb=None,jc=None):
    return f'theta_ja_K_W|{page}|/{theta}/|1|{pkg}, JEDEC board'+''.join(f'\n{k}|{page}|/{v}/|1|{pkg}' for k,v in (('theta_jc_top_K_W',jt),('theta_jb_K_W',jb),('theta_jc_bot_K_W',jc)) if v)


# --- Texas Instruments, one channel
rowgen.PADS['YFP4'] = ('YFP0004','DSBGA-4 (YFP0004)',[.78,.78,.5],[['A1',-.2,-.2,.23,.23],['A2',.2,-.2,.23,.23],['B1',-.2,.2,.23,.23],['B2',.2,.2,.23,.23]],'0.4 0.23')

F['ti/tps22919'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1.6 to 5.5 V, 1.5 A load switch with controlled rise, short-circuit limit and discharge pin',
 rows='''channels_count|1|/1/|1|one switch
vin_V|4|1.6//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON, QOD
iout_max_A|4|//1.5|1|absolute maximum continuous current
iout_pulse_A|4|//2.5|1|2 ms, 2 % duty cycle
en_high_V|4|1//|1|
en_low_V|4|//0.35|1|
rds_on_mohm|5|/89/125|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//200|1|VIN 5 V, 200 mA, -40 to 125 C
rds_on_1V8_mohm|5|/105/300|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/8/15|1|enabled, output open, 25 C; 20 max to 125 C
shutdown_uA|5|/2/20|0.001|25 C; 800 nA max to 125 C
current_limit_A|5|/3/|1|output less than 1.5 V below the input
current_short_A|5|30/500/900|0.001|output below the short detection threshold
short_threshold_V|5|0.3/0.36/0.46|1|VIN - VOUT
tsd_C|5|/180/|1|rising
tsd_falling_C|5|/145/|1|falling
discharge_ohm|5|/24/|1|QOD pin, -40 to 125 C
rise_time_us|5|/1280/|1|VIN 5 V, 0.1 uF, 100 ohm
rise_time_1V8_us|5|/750/|1|VIN 1.8 V, 0.1 uF, 100 ohm
turn_on_us|5|/1950/|1|VIN 5 V, 0.1 uF, 100 ohm
turn_off_us|5|/6/|1|0.1 uF, 100 ohm
slew_rate_V_us|5|/3.2/|0.001|VIN 5 V, 0.1 uF, 100 ohm
'''+ti('210.7',4,'DCK','142.0','69.0'),
 gaps=dict(tj_max_C='"Internally limited": the tables run to 125 C, the shutdown is at 180 C.',reverse_leakage_uA=NORCB),
 curves=tab(5,'1.8:105 3.6:90 5:89','typical, 200 mA, 25 C'),
 figures=[fig(RT,7,2,-39.589,68.429,'typical, VIN 5 V, 200 mA; x = junction temperature','Figure 3') ],
 parts={'TPS22919DCKR':dict(pkg='DCK6',pins='IN GND ON NC QOD VOUT')})

F['ti/tps22917'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1 to 5.5 V, 2 A, 80 mOhm P-channel load switch with reverse blocking, adjustable rise and discharge pin{what}',
 rows='''channels_count|1|/1/|1|one switch
vin_V|5|1//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|VIN, VOUT, VON, QOD
iout_max_A|5|//2|1|absolute maximum continuous current
iout_pulse_A|5|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|5|1//|1|
en_low_V|5|//0.35|1|
rds_on_mohm|6|/80/100|1|VIN 5 V, 200 mA, 25 C
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//140|1|VIN 5 V, 200 mA, -40 to 125 C
rds_on_1V8_mohm|6|/120/150|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|6|/0.5/1.0|1|enabled, output open, -40 to 85 C; 1.2 max to 125 C
reverse_threshold_A|6|/0.5/1|1|current from output to input that turns the switch off, enabled
reverse_leakage_uA|6|//1|1|input current, output above the input, -40 to 105 C
discharge_ohm|6|/150/|1|QOD pin
rise_time_us|7|/55/|1|VIN 5 V, CT open, 1 uF, 10 ohm
rise_time_1V8_us|7|/100/|1|VIN 1.8 V, CT open, 1 uF, 10 ohm
turn_on_us|7|/100/|1|VIN 5 V, CT open, 1 uF, 10 ohm
tj_max_C|5|//125|1|absolute maximum
'''+ti('183',5,'DBV','152','34'),
 gaps=dict(current_limit_A=NOLIM),
 equations={'rise_time_setting':('tr = CT*1.8 us/pF at VIN 5 V, 1.6 at 3.6 V, 1.2 at 1.8 V, 0.95 at 1.2 V, 0.6 at 1 V, for CT of 100 pF or more (200 pF at 1.2 V, 400 pF at 1 V); CT goes from the pin to VIN','p. 7 switching characteristics','CT 1000 pF at 5 V: 1800 us; the slew rate row gives 2300/1000 = 2.3 mV/us, 1740 us for 10 to 90 %')},
 curves=tab(6,'1:220 1.2:170 1.8:120 3.6:90 5:80','typical, 200 mA, 25 C'),
 figures=[fig(RT,8,3,85,81.94,'typical, VIN 5 V; x = junction temperature','Figure 7-3')],
 parts={'TPS22917DBVR':dict(pkg='DBV6',pins='VIN GND ON CT QOD VOUT',rows='shutdown_uA|6|/10/100|0.001|output at ground, -40 to 85 C; 250 nA max to 105 C'),
        'TPS22917LDBVR':dict(pkg='DBV6',pins='VIN GND ON CT QOD VOUT',what=', enabled by a low level',rows='shutdown_uA|6|/175/300|0.001|output at ground, -40 to 85 C; 400 nA max to 105 C',printed='TPS22917L',
          notes=['The L version is on while ON is low: en_low_V enables it and en_high_V disables it.'])})

F['ti/tps22918'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1 to 5.5 V, 2 A, 52 mOhm load switch with adjustable rise and discharge pin',
 rows='''channels_count|1|/1/|1|one switch
vin_V|1|1//5.5|1|features
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON
iout_max_A|4|//2|1|absolute maximum continuous current at 70 C ambient
iout_pulse_A|4|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|4|1//|1|
en_low_V|4|//0.5|1|
rds_on_mohm|5|/52/59|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//79|1|VIN 5 V, 200 mA, -40 to 105 C
rds_on_1V8_mohm|5|/55/65|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/8.7/16|1|VIN 5 V, -40 to 105 C
shutdown_uA|5|/0.5/4.5|1|VIN 5 V, -40 to 105 C
discharge_ohm|5|/24/|1|VIN 5 V, 25 C; 30 max to 105 C, 45 typ at 1.8 V
rise_time_us|6|/2540/|1|VIN 5 V, CT 1000 pF, 0.1 uF, 10 ohm, 10 to 90 %
rise_time_1V8_us|6|/960/|1|VIN 1.8 V, CT 1000 pF, 0.1 uF, 10 ohm, 10 to 90 %
turn_on_us|6|/1950/|1|VIN 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_off_us|6|/2/|1|VIN 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_max_C|4|//125|1|absolute maximum
'''+ti('183.2',4,'DBV','151.6','34.1'),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.55*CT + 30, us/V with CT in pF; rise time 10 to 90 % = SR*VIN; not for CT = 0','p. 14 adjustable rise time, equation 3','CT 1000 pF at 5 V: 580*5 = 2900 us; the switching table measures 2540 us')},
 figures=[fig(RT,7,2,85,64.19,'typical, VIN 5 V, 200 mA','Figure 3'),fig(RV,7,3,3.3,52.39,'typical, 200 mA, 25 C','Figure 4')],
 parts={'TPS22918DBVR':dict(pkg='DBV6',pins='VIN GND ON CT QOD VOUT')})

F['ti/tps22810'] = dict(maker=TI,family='Texas Instruments TPS22810, load switch',summary='2.7 to 18 V, {what} A, 79 mOhm load switch with adjustable rise, lockout and discharge pin',
 rows='''channels_count|1|/1/|1|one switch
vin_V|4|2.7//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN, EN/UVLO
rds_on_mohm|6|/79/86|1|VIN 12 V, 200 mA, 25 C
vin_at_V|6|/12/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//115|1|VIN 12 V, 200 mA, -40 to 105 C
quiescent_uA|5|/62/80|1|VIN 12 V, -40 to 85 C; 85 max to 105 C
shutdown_uA|5|/0.5/2.3|1|VIN 12 V, -40 to 85 C; 3.8 max to 105 C
uvlo_rising_V|5|2/2.54/2.62|1|VIN
en_rising_V|5|1.13/1.23/1.3|1|EN/UVLO
en_falling_V|5|1.08/1.13/1.18|1|EN/UVLO
discharge_ohm|6|/265/350|1|QOD pin, VIN 12 V, -40 to 105 C
tsd_C|6|/160/|1|VIN 18 V
tsd_hysteresis_C|6|/30/|1|VIN 18 V|~
rise_time_us|7|/460/|1|VIN 12 V, CT 2200 pF, 0.1 uF, 10 ohm, 10 to 90 %
turn_on_us|7|/380/|1|VIN 12 V, CT 2200 pF, 0.1 uF, 10 ohm
turn_off_us|7|/3.3/|1|VIN 12 V, CT 2200 pF, 0.1 uF, 10 ohm
tj_max_C|4|//150|1|absolute maximum''',
 gaps=dict(current_limit_A='The data sheet describes no current limit.',reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 46.62/CT, V/us with CT in pF; rise time 10 to 90 % = 0.8*VIN/SR; for CT of 1 nF or more','p. 16 adjustable rise time, equation 3','CT 2200 pF: 0.0212 V/us, 453 us at 12 V; the switching table measures 460 us')},
 figures=[fig(RT,8,2,-39.63,66.79,'typical, VIN 3.3 V, 200 mA; the curves from 5 V up lie 1.6 mOhm lower','Figure 3'),fig(RV,8,3,9.001,83.02,'typical, 200 mA, 25 C','Figure 4')],
 parts={'TPS22810DBVR':dict(pkg='DBV6',pins='VIN GND EN/UVLO CT QOD VOUT',what='2',rows='iout_max_A|4|//2|1|recommended, 65 C ambient\n'+ti('182',4,'DBV','127.2','16.9')),
        'TPS22810DRVR':dict(pkg='DRV',pins='VOUT QOD CT GND EN/UVLO VIN',what='3',rows='iout_max_A|4|//3|1|recommended, 65 C ambient\n'+ti('74.6',4,'DRV','80.3','44.3'))})


def nmos_bias(page_r,ec,sw,vin,ron,hot,iq,isd,leak,dis,rise,on,theta,vih,roc,abs_page):
    """TPS22965 and TPS22975: 6 A N-channel switches with a bias pin, values at VBIAS 5 V."""
    return f'''channels_count|1|/1/|1|one switch
vin_V|{roc}|{vin}//5.7|1|recommended operating conditions: at most VBIAS, 5.7 V at its highest|~
vbias_V|{roc}|2.5//5.7|1|supply of the control circuit
vin_abs_max_V|{abs_page}|-0.3//6|1|VIN, VOUT, VBIAS, VON
iout_max_A|{abs_page}|//6|1|absolute maximum continuous current
iout_pulse_A|{abs_page}|//8|1|below 300 us, 2 % duty cycle
en_high_V|{roc}|{vih}//|1|
en_low_V|{roc}|//0.5|1|
rds_on_mohm|{ec}|{ron}|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C
vin_at_V|{ec}|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|{ec}|//{hot}|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
quiescent_uA|{ec}|{iq}|1|into VBIAS at 5 V, -40 to 105 C
shutdown_uA|{ec}|//{isd}|1|into VBIAS at 5 V, -40 to 105 C
switch_leakage_uA|{ec}|{leak}
rise_time_us|{sw}|/{rise}/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm, 10 to 90 %
turn_on_us|{sw}|/{on}/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_max_C|{abs_page}|//125|1|absolute maximum
'''+ti(*theta)


DSG = 'VIN VIN ON VBIAS GND CT VOUT VOUT'
F['ti/tps22975'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='0.6 to 5.5 V, 6 A, 16 mOhm N-channel load switch with bias pin and adjustable rise, {what}',
 rows=nmos_bias(5,5,7,'0.6','/16/19','25','/37/45','2.3','/0.005/5|1|into VIN at 5 V, switch off, -40 to 85 C; 10 max to 105 C',None,'1750','1450',('74.8',5,'DSG','81','44.7','16.4'),'1.05',4,4)+'\ntsd_C|5|/160/|1|rising\ntsd_hysteresis_C|5|/20/|1|',
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.43*CT + 26, us/V with CT in pF at VBIAS 5 V; rise time 10 to 90 % = SR*VIN; for CT of 100 pF or more','p. 15 adjustable rise time, equation 1','CT 1000 pF at 5 V: 456*5 = 2280 us; the switching table measures 1750 us')},
 figures=[fig(RT,8,4,84.99,18.66,'typical, VIN 5 V, VBIAS 5 V, 200 mA; x = ambient temperature','Figure 5'),fig(RV,9,0,2.5,15.49,'typical, VBIAS 5 V, 200 mA, 25 C','Figure 7')],
 parts={'TPS22975DSGR':dict(pkg='DSG',pins=DSG,what='with output discharge',rows='discharge_ohm|5|/230/300|1|VIN 5 V, -40 to 105 C'),
        'TPS22975NDSGR':dict(pkg='DSG',pins=DSG,what='without output discharge',gaps=dict(discharge_ohm=NODIS))})
F['ti/tps22965'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='0.8 to 5.5 V, 6 A, 16 mOhm N-channel load switch with bias pin and adjustable rise, {what}',
 rows=nmos_bias(6,6,8,'0.8','/16/21','25','/50/75','2','/0.005/5|1|into VIN at 5 V, switch off, -40 to 105 C',None,'1985','1600',('72.3',6,'DSG','96.1','42.1','13.2'),'1.1',5,5),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.38*CT + 34, us/V with CT in pF at VBIAS 5 V; rise time 10 to 90 % = SR*VIN; not for CT = 0','p. 17 adjustable rise time, equation 1','CT 1000 pF at 5 V: 414*5 = 2070 us; the switching table measures 1985 us')},
 curves=tab(6,'0.8:16 1.2:16 1.5:16 1.8:16 3.3:16 5:16','typical, VBIAS 5 V, 200 mA, 25 C'),
 figures=[fig(RT,9,5,28.48,16.26,'typical, VIN 5 V, VBIAS 5 V, 200 mA','Figure 6; the curves of 0.8 to 5 V coincide')],
 parts={'TPS22965DSGR':dict(pkg='DSG',pins=DSG,what='with output discharge',rows='discharge_ohm|6|/225/300|1|VIN 5 V, 15 mA, -40 to 105 C'),
        'TPS22965NDSGR':dict(pkg='DSG',pins=DSG,what='without output discharge',gaps=dict(discharge_ohm=NODIS))})

F['ti/tps22948'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='2.5 to 5.5 V load switch with 240 mA current limit, reverse blocking and fault output',
 rows='''channels_count|1|/1/|1|one switch
vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON, VFLT
iout_max_A|4|//130|0.001|recommended output current
en_high_V|4|1//|1|
en_low_V|4|//0.35|1|
rds_on_mohm|5|/300/350|1|50 mA, 25 C; no input voltage named, the table holds at 5 V
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//500|1|50 mA, -40 to 125 C
quiescent_uA|5|/50/85|1|enabled, output open, -40 to 125 C
shutdown_uA|5|/0.3/5|1|output at ground, -40 to 125 C
current_limit_A|5|130/240/350|0.001|-40 to 125 C
limit_response_us|5|/2/|1|hard short
reverse_threshold_mV|5|/60/|1|VOUT - VIN that turns the switch off; 44 mV release
reverse_response_us|5|/3/|1|VOUT 1 V above VIN
tsd_C|5|130/150/170|1|rising
tsd_falling_C|5|100/120/140|1|falling
rise_time_us|5|/600/|1|5 V, 18 nF, 100 ohm
turn_on_us|5|/820/|1|5 V, 18 nF, 100 ohm
turn_off_us|5|/15/|1|5 V, 18 nF, 100 ohm
slew_rate_V_us|5|/6.6/|0.001|5 V, 18 nF, 100 ohm
'''+ti('213.5',4,'DCK','148.8','66.9'),
 gaps=dict(tj_max_C='"Internally limited": the tables run to 125 C, the shutdown is at 150 C.',discharge_ohm='The data sheet describes no output discharge.',
           reverse_leakage_uA='The table gives the input current with the output 1 V above it, 15 uA typical, not what the output takes.',
           rds_on_vs_vin='The table and the figures give no resistance against the input voltage.',rds_on_vs_temperature='No figure; the table has 350 mOhm max at 25 C, 450 to 85 C and 500 to 125 C.'),
 parts={'TPS22948DCKR':dict(pkg='DCK6',pins='IN GND ON NC FLT OUT')})

F['ti/tps22916'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1 to 5.5 V, 2 A, 60 mOhm P-channel load switch with reverse blocking, {what}',
 rows='''channels_count|1|/1/|1|one switch
vin_V|4|1//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON
iout_max_A|4|//2|1|absolute maximum continuous current
iout_pulse_A|4|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|4|1//|1|
en_low_V|4|//0.35|1|
rds_on_mohm|5|/60/80|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//120|1|VIN 5 V, 200 mA, -40 to 105 C
rds_on_1V8_mohm|5|/100/125|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/0.5/1.0|1|enabled, output open, -40 to 85 C
reverse_threshold_A|5|/500/|0.001|current from output to input that turns the switch off, enabled
reverse_leakage_uA|5|//300|0.001|input current, output above the input, -40 to 85 C
tj_max_C|4|//125|1|absolute maximum
'''+ti('193',4,'YFP','2.3','36'),
 gaps=dict(current_limit_A=NOLIM),
 figures=[fig(RT,8,1,85.01,65.53,'typical, VIN 5 V; x = junction temperature','Figure 6-1'),fig(RV,8,2,3,70.43,'typical, 25 C','Figure 6-2')],
 parts={f'TPS22916{v}YFPR':dict(pkg='YFP4',pins='A1=VOUT A2=VIN B1=GND B2=ON',
          what=('fast' if 'B' in v else 'slow')+' rise, '+('no discharge' if 'N' in v else 'output discharge')+(', enabled by a low level' if 'L' in v else ''),
          rows=('shutdown_uA|5|/100/300|0.001|output at ground, -40 to 85 C' if 'L' in v else 'shutdown_uA|5|/10/100|0.001|output at ground, -40 to 85 C')
             +('' if 'N' in v else '\ndischarge_ohm|5|/150/|1|disabled')
             +('\nrise_time_us|6|/70/|1|VIN 5 V, 0.1 uF, 10 ohm\nrise_time_1V8_us|6|/130/|1|VIN 1.8 V, 0.1 uF, 10 ohm\nturn_on_us|6|/115/|1|VIN 5 V, 0.1 uF, 10 ohm' if 'B' in v else
               '\nrise_time_us|7|/800/|1|VIN 5 V, 0.1 uF, 10 ohm\nrise_time_1V8_us|7|/1400/|1|VIN 1.8 V, 0.1 uF, 10 ohm\nturn_on_us|7|/1400/|1|VIN 5 V, 0.1 uF, 10 ohm'),
          gaps=dict(discharge_ohm=NODIS) if 'N' in v else {},
          notes=['The L version is on while ON is low: en_low_V enables it and en_high_V disables it.'] if 'L' in v else [])
        for v in ('B','C','CN','BL','CL','CNL')})

rowgen.PADS.update({
 'DQC':('DQC0010A','WSON-10 (DQC0010A)',[3,2,.8],rowgen.dual(10,1.9,.5,.5,.25,pad=(.84,2.4)),'0.5 0.25 1.9 0.84 2.4'),
 'DRL8':('DRL0008A','SOT-563-8 (DRL0008A)',[2.1,1.2,.6],rowgen.dual(8,1.48,.5,.67,.3),'0.67 0.3 0.5 1.48'),
 'DRB':('DRB0008B','VSON-8 (DRB0008B)',[3,3,1],rowgen.dual(8,2.8,.65,.6,.3,pad=(1.65,2.4)),'0.6 0.3 0.65 2.8 1.65 2.4'),
 'PW8':('PW0008A','TSSOP-8 (PW0008A)',[4.4,3,1.2],rowgen.dual(8,5.8,.65,1.5,.45),'1.5 0.45 0.65 5.8'),
 'RUX':('RUX0012A','VQFN-HR-12 (RUX0012A)',[2.5,2,1],[['1',-.675,-.35,1.05,.4],['2',-.675,.35,1.05,.4],['3',-.75,1.15,.2,.6],['4',-.25,1.15,.2,.6],['5',.25,1.15,.2,.6],
        ['6',.75,1.15,.2,.6],['7',.675,.35,1.05,.4],['8',.675,-.35,1.05,.4],['9',.75,-1.15,.2,.6],['10',.25,-1.15,.2,.6],['11',-.25,-1.15,.2,.6],['12',-.75,-1.15,.2,.6]],'1.05 0.4 1.35 0.7 2.3 0.5 0.2 0.6')})
YZV4 = dict(name='DSBGA-4 (YZV)',body_mm=[.888,.888,.5],nolands='the drawing gives the ball pitch, 0.5 mm, and no lands',loc='p. 36 YZV outline (drawing)')
DPU = lambda p:dict(name='WSON-14 (DPU)',body_mm=[3,2,.8],lands_mm=rowgen.dual(14,2.05,.4,.75,.2,pad=(.9,2.5)),loc=f'p. {p} DPU land pattern (drawing)')

F['ti/tps22913'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1.4 to 5.5 V, 2 A, 60 mOhm load switch with reverse protection and lockout, {what}',
 rows="""channels_count|1|/1/|1|one switch
vin_V|4|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON
iout_max_A|4|//2|1|absolute maximum continuous current
iout_pulse_A|4|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|4|1.1//|1|
en_low_V|4|//0.4|1|VIN 1.4 to 3.6 V; 0.6 max above
rds_on_mohm|5|/60/80|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//110|1|VIN 5 V, 200 mA, -40 to 85 C
rds_on_1V8_mohm|5|/74.2/100|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/2/10|1|VIN 5.25 V, -40 to 85 C
shutdown_uA|5|/1.2/10|1|VIN 5.25 V, output at ground, -40 to 85 C
uvlo_rising_V|5|//1.2|1|
uvlo_falling_V|5|0.50//|1|
reverse_response_us|5|/10/|1|VIN 5 V
reverse_leakage_uA|5|/0.3/|1|after a reverse current event, 25 C
tj_max_C|4|//125|1|absolute maximum
"""+ti('189.1',4,'YZV','1.9','36.8'),
 gaps=dict(current_limit_A=NOLIM),
 curves=tab(5,'1.5:83.9 1.8:74.2 2.5:63.4 3.3:60.7 4.2:60 5:60 5.25:60','typical, 200 mA, 25 C'),
 figures=[fig(RT,7,5,-39.9,45.87,'typical, VIN 3.3 V; the curves from 4.2 V up lie within 1 mOhm','Figure 6')],
 parts={m:dict(pkg=YZV4,pins='A1=VOUT A2=VIN B1=GND B2=ON',what=w,rows=f'reverse_threshold_mV|5|/{v}/|1|VOUT - VIN that turns the switch off\nrise_time_us|6|/{r}/|1|VIN 5 V, 0.1 uF, 10 ohm\nturn_on_us|6|/{n}/|1|VIN 5 V, 0.1 uF, 10 ohm'+('\ndischarge_ohm|5|/153/200|1|VIN 3.3 V, 30 mA, 25 C' if '3' in m[7:] else ''),
              gaps={} if '3' in m[7:] else dict(discharge_ohm=NODIS),notes=['The switch is on while ON is low: en_low_V enables it and en_high_V disables it.'] if 'low level' in w else [])
        for m,w,v,r,n in (('TPS22910AYZVR','1 us rise, enabled by a low level','44','1','2'),('TPS22912CYZVR','slow rise','54','912','840'),
                          ('TPS22913BYZVR','fast rise, output discharge','44','82','76'),('TPS22913CYZVR','slow rise, output discharge','44','838','770'))})
F['ti/tps22929d'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1.4 to 5.5 V, 2 A, 115 mOhm load switch with reverse protection, lockout, slow rise and output discharge',
 rows="""channels_count|1|/1/|1|one switch
vin_V|4|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, VON
iout_max_A|3|//2|1|absolute maximum continuous current
pd_W|3|//463|0.001|25 C ambient; 185 mW at 85 C
en_high_V|4|1.1//|1|
en_low_V|4|//0.4|1|VIN 1.4 to 3.6 V; 0.6 max above
rds_on_mohm|5|/115/150|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//175|1|VIN 5 V, 200 mA, -40 to 85 C
quiescent_uA|5|/2.2/10|1|VIN 5.25 V, -40 to 85 C
shutdown_uA|5|/0.8/10|1|VIN 5.25 V, output at ground, -40 to 85 C
uvlo_rising_V|5|//1.4|1|
uvlo_falling_V|5|0.50//|1|
reverse_threshold_mV|5|/77/|1|VOUT - VIN that turns the switch off
reverse_response_us|5|/10/|1|VIN 5 V
discharge_ohm|5|/150/200|1|VIN 3.3 V, 30 mA, 25 C
rise_time_us|6|/3660/|1|VIN 5 V, 0.1 uF, 10 ohm
turn_on_us|6|/3315/|1|VIN 5 V, 0.1 uF, 10 ohm
tj_max_C|3|//125|1|absolute maximum
"""+ti('216',4,'DBV','209','131'),
 gaps=dict(current_limit_A='The data sheet describes no current limit.',reverse_leakage_uA='The table gives the threshold and the delay of the reverse protection and no leakage current.',
           rds_on_vs_temperature='Figure 5 has it; the figure reader found no grid to calibrate it by.'),
 figures=[fig(RV,7,0,3.3,113.8,'typical, 25 C','Figure 1')],
 parts={'TPS22929DDBVR':dict(pkg='DBV6',pins='VOUT GND ON VIN GND VIN')})

F['ti/tps22953'] = dict(maker=TI,family='Texas Instruments TPS2295x, load switch',summary='0.7 to 5.7 V, 5 A, 14 mOhm N-channel load switch with bias pin, accurate enable, sense input and power good, {what}',
 rows="""channels_count|1|/1/|1|one switch
vin_V|4|0.7//5.7|1|recommended operating conditions: at most VBIAS, 5.7 V at its highest|~
vbias_V|4|2.5//5.7|1|supply of the control circuit
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VBIAS, EN, SNS, PG
iout_max_A|4|//5|1|absolute maximum continuous current at 70 C ambient
iout_pulse_A|4|//7|1|below 300 us, 2 % duty cycle
en_rising_V|5|650/700/750|0.001|
en_falling_V|5|560/600/640|0.001|
rds_on_mohm|6|/14/20|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//24|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
quiescent_uA|6|/34/45|1|into BIAS at 5 V, -40 to 85 C; 50 max to 105 C
shutdown_uA|6|/5/7|1|into BIAS at 5 V, -40 to 85 C; 8 max to 105 C
switch_leakage_uA|6|/0.02/4|1|into IN at 5 V, switch off, -40 to 85 C; 13 max to 105 C
tsd_C|5|130/150/170|1|rising
tsd_hysteresis_C|5|/20/|1|
rise_time_us|9|/1492/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_on_us|9|/1265/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_max_C|4|-40//125|1|recommended operating junction temperature""",
 gaps=dict(current_limit_A=NOLIM),
 equations={'rise_time_setting':('SR = 0.35*CT + 20, us/V with CT in pF; rise time 10 to 90 % = 0.8*SR*VIN','p. 27 adjustable rise time, equation 4','CT 1000 pF at 5 V: 370*5*0.8 = 1480 us; the switching table measures 1492 us')},
 figures=[fig(RV,12,4,3,13.44,'typical, VBIAS 5 V, 25 C','Figure 11'),fig(RT,12,1,24.99,14.28,'typical, VIN 3.3 V, VBIAS 3.3 V','Figure 8')],
 parts={f'TPS2295{v}{k}R':dict(pkg=k,pins='IN IN BIAS EN GND CT PG SNS OUT OUT',what='output discharge' if v=='4' else 'reverse blocking when off',
          rows=(ti('65.2',5,'DQC','73.9','25.5','8.5') if k=='DQC' else ti('63.5',5,'DSQ','81.6','34.1','7.9'))+
               ('\ndischarge_ohm|6|/15/28|1|VIN 5 V, 25 C; 30 max to 105 C' if v=='4' else '\nreverse_leakage_uA|5|/0.01/2|1|input current, VOUT 5 V, VIN and EN 0 V, 25 C; 11 max to 105 C'),
          gaps=dict(reverse_leakage_uA='The comparison table lists no reverse blocking for the TPS22954.') if v=='4' else dict(discharge_ohm='The TPS22953 has no output discharge.'))
        for v in '34' for k in ('DQC','DSQ')})


def dual_bias(ec,vin,vih,vbias,ron,hot,isd,leak,theta,roc=4):
    """TPS22966 and TPS22976: two 6 A N-channel switches, values at VBIAS 5 V."""
    return f"""channels_count|1|/2/|1|two switches
vin_V|{roc}|{vin}//{vbias}|1|recommended operating conditions: at most VBIAS, {vbias} V at its highest|~
vbias_V|{roc}|2.5//{vbias}|1|supply of the control circuit
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VBIAS, VON
iout_max_A|4|//6|1|absolute maximum continuous current of one switch
iout_pulse_A|4|//8|1|one switch, below 300 us
en_high_V|{roc}|{vih}//|1|
en_low_V|{roc}|//0.5|1|
rds_on_mohm|{ec}|{ron}|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C, one switch
vin_at_V|{ec}|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|{ec}|//{hot}|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
shutdown_uA|5|{isd}|1|into VBIAS at 5 V, -40 to 105 C
switch_leakage_uA|5|{leak}
tj_max_C|4|//125|1|absolute maximum
theta_ja_K_W|4|/{theta[0]}/|1|DPU, JEDEC board
theta_jc_top_K_W|4|/{theta[1]}/|1|DPU
theta_jb_K_W|4|/{theta[2]}/|1|DPU
theta_jc_bot_K_W|5|/{theta[3]}/|1|DPU"""


DPUPINS = 'VIN1 VIN1 ON1 VBIAS ON2 VIN2 VIN2 VOUT2 VOUT2 CT2 GND CT1 VOUT1 VOUT1'
F['ti/tps22966'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='two 0.8 to 5.5 V, 6 A, 16 mOhm N-channel load switches with bias pin, adjustable rise and output discharge',
 rows=dual_bias(5,'0.8','1.2','5.5','/16/19','23','//2','/0.5/8|1|into one VIN at 5 V, switch off, -40 to 105 C',('52.3','45.9','11.5','6.9'))+"""
quiescent_uA|5|/80/120|1|into VBIAS at 5 V, both switches on, -40 to 105 C
discharge_ohm|5|/220/300|1|VIN 5 V, 15 mA, -40 to 85 C; 330 max to 105 C
rise_time_us|7|/1720/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_on_us|7|/1310/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm""",
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.32*CT + 13.7, us/V with CT in pF; rise time = SR*VIN','p. 19 adjustable rise time, equation 4','CT 1000 pF at 5 V: 333.7*5 = 1670 us; the switching table measures 1720 us')},
 curves=tab(5,'0.8:16 1.2:16 1.5:16 1.8:16 3.3:16 5:16','typical, VBIAS 5 V, 200 mA, 25 C'),
 figures=[fig(RT,8,4,29.75,20.95,'typical, VIN 2.5 V, VBIAS 2.5 V; the figure at VBIAS 5 V shows one line','Figure 5')],
 parts={'TPS22966DPUR':dict(pkg=DPU(29),pins=DPUPINS)})
FIG76 = [fig(RT,13,6,85.02,16.45,'typical, VIN 5 V, VBIAS 5 V, 200 mA','Figure 6-12'),fig(RV,14,2,3.3,13.7,'typical, VBIAS 5 V, 200 mA, 25 C','Figure 6-14')]
F['ti/tps22976'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='two 0.6 to 5.7 V, 6 A, {what}',
 rows=dual_bias(6,'0.6','1.2','5.7','/14/18','23','/1.37/2.3','/0.005/5.5|1|into one VIN at 5 V, switch off, -40 to 85 C; 11.3 max to 105 C',('50.8','52.3','18.4','6.5'))+'\ntsd_C|6|/160/|1|rising\ntsd_hysteresis_C|6|/20/|1|',
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 parts={'TPS22976DPUR':dict(pkg=DPU(38),pins=DPUPINS,what='16 mOhm N-channel load switches with bias pin, adjustable rise and output discharge',
          rows='rds_on_mohm|6|/16/18|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C, one switch\nquiescent_uA|5|/37/49|1|into VBIAS at 5 V, both switches on, -40 to 85 C\ndischarge_ohm|6|/230/280|1|VIN 5 V, -40 to 105 C\nrise_time_us|8|/1770/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm\nturn_on_us|8|/2390/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm',
          curves=tab(6,'1.05:16 1.2:16 1.8:16 3.3:16 5:16','typical, VBIAS 5 V, 200 mA, 25 C; the row at 0.6 V prints 14 mOhm'),gaps=dict(rds_on_vs_temperature='Figure 6-9 has it; the figure reader found no curve in the drawing.'),equations={'rise_time_setting':('SR = 0.42*CT + 66, us/V with CT in pF; rise time = SR*VIN','p. 28 adjustable rise time, equation 4','CT 1000 pF at 5 V: 486*5 = 2430 us; the switching table measures 1770 us')}),
        'TPS22976ADPUR':dict(pkg=DPU(38),figures=FIG76,pins=DPUPINS,what='14 mOhm N-channel load switches with bias pin, fast adjustable rise and output discharge',
          rows='quiescent_uA|5|/85/106|1|into VBIAS at 5 V, both switches on, -40 to 85 C\ndischarge_ohm|6|/230/280|1|VIN 5 V, -40 to 105 C\nrise_time_us|10|/263/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm\nturn_on_us|10|/350/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm',
          equations={'rise_time_setting':('SR = 0.0606*CT + 22, us/V with CT in pF; rise time = SR*VIN','p. 28 adjustable rise time, equation 5','CT 1000 pF at 5 V: 82.6*5 = 413 us; the switching table measures 263 us')}),
        'TPS22976NDPUR':dict(pkg=DPU(38),figures=FIG76,pins=DPUPINS,what='14 mOhm N-channel load switches with bias pin and adjustable rise, no output discharge',gaps=dict(discharge_ohm=NODIS),
          rows='quiescent_uA|5|/37/48|1|into VBIAS at 5 V, both switches on, -40 to 85 C\nrise_time_us|10|/1770/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm\nturn_on_us|10|/2390/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm',
          equations={'rise_time_setting':('SR = 0.42*CT + 66, us/V with CT in pF; rise time = SR*VIN','p. 28 adjustable rise time, equation 4','CT 1000 pF at 5 V: 486*5 = 2430 us; the switching table measures 1770 us')})})

# --- Texas Instruments, power multiplexers and ideal diodes
NOTEMP = 'No figure against temperature: the figures against the input voltage have curves at -40, 25, 85 and 105 C, of which rds_on_vs_vin and rds_on_vs_vin_105C are two.'


def drl8(prot,tsd_page):
    """TPS2116 and LM66200, one die with two ways to select the input."""
    return f"""channels_count|1|/2/|1|two inputs, one output|~
vin_V|4|1.6//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN1, VIN2, VOUT
iout_max_A|4|//2.5|1|absolute maximum current
iout_pulse_A|4|//4|1|1 ms, 2 % duty cycle
rds_on_mohm|{prot}|/37/46|1|VIN 5 V, 200 mA, 25 C, one path
vin_at_V|{prot}|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|{prot}|//60|1|VIN 5 V, 200 mA, -40 to 105 C
rds_on_1V8_mohm|{prot}|/41/51|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/1.32/|1|into VIN1 while it feeds the output, 25 C; 4.4 max to 105 C
shutdown_uA|5|/0.1/|1|into VIN1, both paths off, output at ground, 25 C; 2.9 max to 105 C
reverse_threshold_A|6|/1.4/4|1|current from output to input that turns the path off
reverse_threshold_mV|6|/42/70|1|VOUT - VIN, rising
reverse_response_us|6|/2/|1|VOUT 1 V above the selected input
tsd_C|6|/170/|1|
tsd_hysteresis_C|{tsd_page}|/20/|1|
switchover_us|{tsd_page if tsd_page>6 else 6}|/8/|1|VIN 5 V, 10 ohm, 10 uF
rise_time_us|{tsd_page if tsd_page>6 else 6}|/1.7/|1000|soft start, VIN 5 V, 100 ohm, 10 uF
"""+ti('111.5',4,'DRL','19.4','35.8')


RV105 = ('rds_on_vs_vin_105C',*RV[1:])
RL = ('reverse_leakage_vs_vout','vout_V','reverse_leakage_uA')
RL105 = ('reverse_leakage_vs_vout_105C',*RL[1:])
F['ti/tps2116'] = dict(maker=TI,family='Texas Instruments TPS211x, power multiplexer',summary='1.6 to 5.5 V, 2.5 A, 37 mOhm two-input power multiplexer with priority and manual selection',
 rows=drl8(6,7)+"""
reverse_leakage_uA|6|/0.01/|1|into the output, VOUT 5.5 V, one input at ground, 25 C; 0.25 max at 105 C
pr1_reference_V|6|0.92/1/1.08|1|comparator of PR1""",
 gaps=dict(tj_max_C='"Internally limited": recommended up to 105 C ambient, the shutdown is at 170 C.',current_limit_A='The data sheet describes no current limit.',discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature=NOTEMP),
 figures=[fig(RV,9,1,3.3,40.06,'typical, channel 1, 25 C','Figure 6-8'),fig(RV105,9,1,3.3,45.95,'typical, channel 1, 105 C','Figure 6-8')],
 parts={'TPS2116DRLR':dict(pkg='DRL8',pins='GND VOUT VIN1 PR1 MODE VIN2 VOUT ST')})
F['ti/lm66200'] = dict(maker=TI,family='Texas Instruments LM66xxx, ideal diode',summary='1.6 to 5.5 V, 2.5 A, 37 mOhm dual ideal diode, the higher input feeds the output',
 rows=drl8(5,6)+'\nen_threshold_V|5|0.8/1/1.2|1|ON pin, low enables',
 gaps=dict(tj_max_C='"Internally limited": recommended up to 125 C ambient, the shutdown is at 170 C.',current_limit_A='The data sheet describes no current limit.',discharge_ohm='The data sheet describes no output discharge.',
           rds_on_vs_temperature=NOTEMP),
 calc={'reverse_leakage_uA':(dict(typ=.009,method='digitized',uncertainty='about 0.0015 uA, 0.5 % of the full scale of the figure'),'into the output, VOUT 5.5 V, VINx at ground, 25 C; 0.24 typ at 105 C','p. 8 Figure 6-7')},
 figures=[(8,1,[(5.489,9.002)],*RL,1,.001,'typical, into the output, VINx at ground, 25 C','Figure 6-7'),fig(RL105,8,1,3.3,150,'typical, into the output, VINx at ground, 105 C','Figure 6-7',sy=.001),
  fig(RV,7,5,3.3,40.06,'typical, channel 1, 25 C','Figure 6-5'),fig(RV105,7,5,3.3,45.95,'typical, channel 1, 105 C','Figure 6-5')],
 parts={'LM66200DRLR':dict(pkg='DRL8',pins='GND VOUT VIN1 ON GND VIN2 VOUT ST')})
F['ti/lm66100'] = dict(maker=TI,family='Texas Instruments LM66xxx, ideal diode',summary='1.5 to 5.5 V, 1.5 A, 79 mOhm ideal diode with reverse polarity protection; the input is compared with the CE pin',
 rows="""channels_count|1|/1/|1|one switch
vin_V|4|1.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-6//6|1|VIN; the other pins -0.3 to 6 V
iout_max_A|4|//1.5|1|absolute maximum continuous current
iout_pulse_A|4|//2.5|1|up to 120 ms, 2 % duty cycle
rds_on_mohm|5|/79/95|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//120|1|VIN 5 V, 200 mA, -40 to 125 C
rds_on_1V8_mohm|5|/141/180|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/0.15/0.3|1|VIN 3.6 V, on, 25 C
shutdown_uA|5|/0.12/0.3|1|VIN 3.6 V, CE above VIN, 25 C
reverse_leakage_uA|5|/0.2/0.5|1|output to input, VOUT up to 5.5 V above VIN, 25 C; 8 max to 105 C
reverse_threshold_A|5|/0.5/1|1|CE tied to VOUT
ce_on_mV|5|-250/-150/-80|1|CE - VIN
ce_off_mV|5|0/35/80|1|CE - VIN
body_diode_vf_V|5|0.1/0.5/1.1|1|10 mA, switch off
turn_on_us|5|/27/|1|VIN 5 V, 100 nF, 1 kohm
tj_max_C|4|-40//125|1|absolute maximum
"""+ti('192',4,'DCK','124','52'),
 gaps=dict(current_limit_A='The data sheet describes no current limit.',discharge_ohm='The data sheet describes no output discharge.',rise_time_us='The switching table has the turn-on time and no rise time.'),
 curves=tab(5,'1.8:141 3.6:91 5:79','typical, 200 mA, 25 C'),
 figures=[fig(RT,6,3,85.01,93.49,'typical, VIN 5 V, 200 mA; x = junction temperature','Figure 4')],
 parts={'LM66100DCKR':dict(pkg='DCK6',pins='VIN GND CE NC ST VOUT')})
F['ti/tps2121'] = dict(maker=TI,family='Texas Instruments TPS212x, power multiplexer',summary='2.8 to 22 V, 4.5 A, 56 mOhm two-input power multiplexer with adjustable current limit and soft start',
 rows="""channels_count|1|/2/|1|two inputs, one output|~
vin_V|6|2.8//22|1|recommended operating conditions
vin_abs_max_V|6|-0.3//24|1|IN1, IN2, OUT
iout_max_A|6|//4.5|1|recommended continuous input current
rds_on_mohm|7|/56/70|1|input of 5 V or more, 200 mA, 25 C, one path
vin_at_V|7|/5.0/|1|lowest input of rds_on_mohm
rds_on_hot_mohm|7|//100|1|input of 5 V or more, 200 mA, -40 to 125 C
quiescent_uA|7|/300/400|1|into the input that feeds the output, -40 to 125 C
standby_uA|7|0/15/25|1|into the other input, 25 C
uvlo_rising_V|7|2.5/2.65/2.8|1|
uvlo_falling_V|7|2.4/2.55/2.7|1|
reverse_leakage_uA|7|-1//1|1|input to output, 5 V or less between them, 25 C; -80 to 80 to 125 C|~
switchover_us|7|/100/|1|
switchover_fast_us|7|/5/|1|CP2 at or above its reference
current_limit_A|8|4/4.5/5|1|RILM 22.1 kohm, -40 to 125 C
current_limit_set_A|8|1.5//5.2|1|typical limits of the table, RILM 80 to 18.7 kohm|~
limit_response_us|8|/250/|1|steady state
reverse_threshold_A|8|0.2/1/2|1|current from output to input that turns the path off
reverse_response_us|8|/10/|1|
tsd_C|8|/160/|1|rising
tj_max_C|6|-40//125|1|recommended operating junction temperature
theta_ja_K_W|6|/72.2/|1|RUX, JEDEC board
theta_jc_top_K_W|7|/38.5/|1|RUX
theta_jb_K_W|7|/15.4/|1|RUX""",
 gaps=dict(shutdown_uA='The table has the quiescent and the standby current and no current with both paths off.',discharge_ohm='The data sheet describes no output discharge.',
           rise_time_us='Set by the soft-start capacitor: equations.rise_time_setting.',rds_on_vs_temperature='No figure against temperature: Figure 7-5 against the input voltage has curves at -40, 25, 85 and 125 C, of which rds_on_vs_vin and rds_on_vs_vin_125C are two.'),
 equations={'current_limit_setting':('ILM = 65.2/RILM^0.861, A with RILM in kohm, 18 to 100 kohm','p. 13 current limit, equation 2','RILM 22.1 kohm gives 4.54 A; the table has 4.5 A'),
            'rise_time_setting':('slew rate 780 V/s at VIN 5 V, 800 at 12 V and 880 at 20 V with CSS 100 nF; 88, 92 and 92 with 1 uF; 8.8, 9.6 and 10.4 with 10 uF','p. 13 table 9-1','CSS 100 nF at 12 V: 12/800 = 15 ms')},
 figures=[fig(RV,9,5,12,56.13,'typical, 200 mA, 25 C','Figure 7-5'),fig(('rds_on_vs_vin_125C',*RV[1:]),9,5,12,77.05,'typical, 200 mA, 125 C','Figure 7-5')],
 parts={'TPS2121RUXR':dict(pkg='RUX',pins='OUT IN2 CP2 OV2 OV1 PR1 IN1 OUT ST ILIM SS GND')})
DER = lambda k,mw:dict(theta_ja_K_W=(dict(typ=rowgen.sig(1000/mw,3)),f'{k}, 1 over the printed derating factor of {mw} mW/C','p. 3 dissipation ratings'))
F['ti/tps2115a'] = dict(maker=TI,family='Texas Instruments TPS211x, power multiplexer',summary='2.8 to 5.5 V, {what} two-input power multiplexer with adjustable current limit and automatic or manual selection',revision='MARCH 2004',
 rows="""channels_count|1|/2/|1|two inputs, one output|~
vin_V|3|2.8//5.5|1|recommended; one input may be as low as 1.5 V while the other is at 2.8 V or more
vin_abs_max_V|2|-0.3//6|1|IN1, IN2, D0, D1, ILIM
vin_at_V|3|/5.0/|1|input of rds_on_mohm
en_high_V|4|2//|1|D0, D1
en_low_V|4|//0.7|1|D0, D1
quiescent_uA|4|/55/90|1|into IN1 at 5.5 V, IN2 at 3.3 V, IN1 on
shutdown_uA|4|/0.5/2|1|into IN1 at 5.5 V, IN2 at 3.3 V, both off
switch_leakage_uA|4|/0.1/5|1|IN1 to the shorted output, both off, 25 C
reverse_leakage_uA|4|/0.3/5|1|output at 5.5 V to an input at ground, both off, 25 C
uvlo_rising_V|4|/2.58/2.8|1|internal supply, the higher input
uvlo_falling_V|4|2.4/2.53/|1|internal supply, the higher input
reverse_threshold_mV|5|80/100/120|1|VOUT - VIN below which the switch closes
tsd_C|5|135//|1|in current limit
tsd_hysteresis_C|5|/10/|1|
switchover_us|5|/40/60|1|10 uF, 500 mA, 125 C
tj_max_C|2|-40//125|1|absolute maximum""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.'),
 parts={'TPS2114APWR':dict(pkg='PW8',pins='STAT D0 D1 ILIM GND IN2 OUT IN1',what='0.75 A, 120 mOhm',calc=DER('PW',3.9),
          rows='iout_max_A|2|//0.9|1|absolute maximum continuous current\nrds_on_mohm|3|/120/140|1|both inputs 5 V, 500 mA, 25 C, one path\nrds_on_hot_mohm|3|//220|1|both inputs 5 V, 500 mA, 125 C\ncurrent_limit_A|4|0.51/0.63/0.80|1|RILIM 400 ohm\ncurrent_limit_set_A|2|0.31//0.75|1|adjustment range\nrise_time_us|5|0.5/1.0/1.5|1000|5 V, 1 uF, 500 mA, 25 C, from enable',
          figures=[fig(RT,14,0,24.5,118.8,'typical; x = junction temperature','Figure 8'),fig(RV,14,1,4.631,117.9,'typical','Figure 9')],equations={'current_limit_setting':('IL = 250/RILIM, A with RILIM in ohm','p. 17 current limiting','RILIM 400 ohm gives 0.625 A; the table has 0.63 A')}),
        **{f'TPS2115A{k}R':dict(pkg=a,pins='STAT D0 D1 ILIM GND IN2 OUT IN1',what=w,calc=DER(k,mw),
          rows=f'iout_max_A|2|//{i}|1|absolute maximum continuous current\nrds_on_mohm|3|/84/110|1|both inputs 5 V, 500 mA, 25 C, one path\nrds_on_hot_mohm|3|//150|1|both inputs 5 V, 500 mA, 125 C\ncurrent_limit_A|4|0.95/1.25/1.56|1|RILIM 400 ohm\ncurrent_limit_set_A|3|0.63//{l}|1|recommended adjustment range\nrise_time_us|5|1/1.8/3|1000|5 V, 1 uF, 500 mA, 25 C, from enable',
          figures=[fig(RT,14,0,35.1,87.62,'typical; x = junction temperature','Figure 8'),fig(RV,14,1,4.389,83.86,'typical','Figure 9')],equations={'current_limit_setting':('IL = 500/RILIM, A with RILIM in ohm','p. 17 current limiting','RILIM 400 ohm gives 1.25 A, as in the table')})
          for k,a,w,mw,i,l in (('PW','PW8','1.25 A, 84 mOhm',3.9,'1.5','1.25'),('DRB','DRB','2 A, 84 mOhm',25.0,'2.5','2'))}})

F['ti/tps2553'] = dict(maker=TI,family='Texas Instruments TPS255x, USB power switch',summary='2.5 to 6.5 V, 1.5 A power distribution switch with adjustable current limit, reverse protection and output discharge, {what}',
 rows="""channels_count|7|/1/|1|one switch|~
vin_V|5|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|IN, OUT, EN, ILIM, FAULT; -7 to 7 V from IN to OUT
iout_max_A|5|//1.5|1|recommended, TJ up to 105 C; 1.2 A up to 125 C
en_high_V|5|1.1//|1|
en_low_V|5|//0.66|1|
quiescent_uA|7|/120/150|1|VIN 6.5 V, RILIM 20 kohm, no load
shutdown_uA|7|/0.1/1|1|VIN 6.5 V, no load
current_limit_A|7|1215/1295/1375|0.001|RILIM 20 kohm, 25 C
current_limit_set_A|7|75//1700|0.001|typical limits of the table, ILIM tied to IN to RILIM 15 kohm|~
limit_response_us|7|/2/|1|VIN 5 V, short circuit
reverse_threshold_mV|7|95/135/190|1|VOUT - VIN
reverse_response_us|7|3/5/7|1000|VIN 5 V
reverse_leakage_uA|7|/0.01/1|1|VOUT 6.5 V, VIN 0 V, 25 C
uvlo_rising_V|7|/2.35/2.45|1|
uvlo_hysteresis_mV|7|/25/|1|25 C
fault_delay_ms|7|3/7.5/11|1|overcurrent
tsd_C|7|155//|1|
tsd_limit_C|7|135//|1|while limiting the current
tsd_hysteresis_C|7|/10/|1|
discharge_ohm|7|/33/|1|VIN 3.3 V, 1 mA, 25 C
rise_time_us|6|/1.1/1.5|1000|VIN 6.5 V, 1 uF, 100 ohm
turn_on_us|6|//3|1000|1 uF, 100 ohm
tj_max_C|6|-40//125|1|recommended, up to 1.2 A""",
 gaps=dict(vin_at_V='The table names no input voltage: rds_on_mohm holds over the recommended 2.5 to 6.5 V.',rds_on_vs_vin='The table and the figures give no resistance against the input voltage.',
           rds_on_vs_temperature='Figure 6-16 has curves of both packages; its axis labels are drawn, not printed, and could not be read.'),
 equations={'current_limit_setting':('IOS(nom) = 23950/RILIM^0.977, min 25230/RILIM^1.016, max 22980/RILIM^0.94, mA with RILIM in kohm','p. 17 equation 2, p. 20 equation 7','RILIM 20 kohm gives 1283 mA nominal; the table has 1295')},
 parts={m:dict(pkg=k,printed=m,what=w,pins='IN GND EN FAULT ILIM OUT' if k=='DBV6' else 'OUT ILIM FAULT EN GND IN',
          rows=('rds_on_mohm|6|/85/95|1|25 C\nrds_on_hot_mohm|6|//135|1|-40 to 125 C\n'+ti('182.6',6,'DBV','122.2','29.4')) if k=='DBV6' else
               ('rds_on_mohm|6|/100/115|1|25 C\nrds_on_hot_mohm|6|//150|1|-40 to 125 C\n'+ti('72',6,'DRV','85.3','41.3','11.1')),
          notes=['The switch is on while EN is low: en_low_V enables it and en_high_V disables it.'] if 'low' in w else [])
        for m,k,w in (('TPS2553DBVR','DBV6','enabled by a high level'),('TPS2552DBVR','DBV6','enabled by a low level'),('TPS2553DRVR','DRV','enabled by a high level'),('TPS2552DRVR','DRV','enabled by a low level'),
                      ('TPS2553DBVR-1','DBV6','enabled by a high level, latches off after an overload'),('TPS2553DRVR-1','DRV','enabled by a high level, latches off after an overload'))})

# --- Texas Instruments, USB power switches with a fixed limit
rowgen.PADS['DGNK'] = ('DGN0008K',"HVSSOP-8 with pad (DGN0008K)",[3,3,1.1],rowgen.dual(8,4.4,.65,1.4,.45,pad=(2,3)),'1.4 0.45 0.65 4.4 2 3')
rowgen.PADS['DGK'] = ('DGK0008A','VSSOP-8 (DGK0008A)',[3,3,1.1],rowgen.dual(8,4.4,.65,1.4,.45),'1.4 0.45 0.65 4.4')
LOW = 'The switch is on while EN is low: en_low_V enables it and en_high_V disables it.'
C20 = {'0.5':dict(DBV='/97/110',hotDBV='154',ilim='0.67/0.85/1.01',tr='0.4/0.55/0.7',ton='1/1.4/1.8',th=('224.9','95.2','51.4')),
       '1':dict(DBV='/96/110',hotDBV='154',DGN='/86/100',hotDGN='140',ilim='1.3/1.55/1.8',ilim2='1.18/1.53/1.88',tr='0.4/0.55/0.7',ton='1/1.4/1.8',th=('224.9','95.2','51.4'),thn=('72.1','87.3','42.2','39.2')),
       '1.5':dict(DBV='/76/91',hotDBV='121',DGN='/69/84',hotDGN='112',ilim='1.7/2.15/2.5',ilim2='1.71/2.23/2.75',tr='0.5/0.7/1',ton='1.2/1.7/2.2',th=('220.4','89.7','46.9'),thn=('67.1','80.8','37.2','32.1')),
       '2':dict(DGN='/72/84',hotDGN='112',DGK='/72/84',hotDGK='112',ilim='2.35/2.9/3.4',tr='0.5/0.7/1',ton='1.2/1.7/2.2',thn=('67.1','80.8','37.2','32.1'),thk=('205.5','94.3','126.9'))}


def tps20xxc(amp,low,quiet,pkg):
    """One device of the comparison table on p. 3: rated current, enable level, no output discharge (-2), package."""
    c = C20[amp]
    th = {'DBV':c.get('th'),'DGN':c.get('thn'),'DGK':c.get('thk')}[pkg]
    slow = 'the 1.5 A and 2 A' if amp in ('1.5','2') else 'the 0.5 A and 1 A'
    return dict(pkg={'DBV':'DBV5'}.get(pkg,pkg),pins='OUT GND FLT EN IN' if pkg=='DBV' else 'GND IN IN EN FLT OUT OUT OUT',what=f'{amp} A power switch with fixed current limit, enabled by a {"low" if low else "high"} level, {"no " if quiet else ""}output discharge',
      rows=f"""iout_max_A|5|//{amp}|1|recommended continuous current
rds_on_mohm|7|{c[pkg]}|1|VIN 5 V, 25 C
rds_on_hot_mohm|8|//{c['hot'+pkg]}|1|VIN 4.5 to 5.5 V, -40 to 125 C
current_limit_A|7|{c['ilim2' if quiet else 'ilim']}|1|VIN 5 V, 25 C
rise_time_us|9|{c['tr']}|1000|VIN 5 V, 1 uF, 100 ohm
turn_on_us|9|{c['ton']}|1000|VIN 5 V, 1 uF, 100 ohm
"""+('' if quiet else 'discharge_ohm|7|400/470/600|1|VIN and VOUT 5 V, disabled, 25 C\n')+ti(th[0],6,pkg,th[1],th[2],th[3] if len(th)>3 else None),
      gaps=dict(discharge_ohm=NODIS) if quiet else {},notes=[LOW] if low else [],
      figures=[fig(RT,12,6,-39.99,75.88 if amp in ('0.5','1') else 53.61,f'typical, VIN 5 V, {slow} devices; x = junction temperature','Figure 6-18',dict(crossing=True))])


F['ti/tps2051c'] = dict(maker=TI,family='Texas Instruments TPS20xxC, USB power switch',summary='4.5 to 5.5 V, {what}',
 rows="""channels_count|3|/1/|1|one switch|~
vin_V|5|4.5//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|IN, OUT, EN, FLT; -6 to 6 V from IN to OUT
en_high_V|5|2//|1|
en_low_V|5|//0.7|1|
vin_at_V|7|/5/|1|input of rds_on_mohm
quiescent_uA|7|/60/70|1|VIN 5 V, no load, 25 C; 90 max to 125 C
shutdown_uA|7|/0.01/1|1|VIN 5 V, no load, 25 C; 10 max to 125 C
reverse_leakage_uA|7|/0.1/1|1|into the output, VOUT 5 V, VIN 0 V, 25 C; 20 max to 125 C
limit_response_us|8|/2/|1|VIN 5 V, 50 mOhm short; reference only
uvlo_rising_V|8|3.5/3.75/4|1|
uvlo_hysteresis_V|8|/0.14/|1|
fault_delay_ms|8|6/9/12|1|
tsd_C|8|155//|1|not in current limit
tsd_limit_C|8|135//|1|in current limit
tsd_hysteresis_C|8|/20/|1|
tj_max_C|5|-40//125|1|recommended operating junction temperature""",
 gaps=dict(rds_on_vs_vin='The table and the figures give no resistance against the input voltage; the range is 4.5 to 5.5 V.'),
 parts={f'TPS{n}C{k}R{s}':tps20xxc(a,low,bool(s),k) for n,a,low,s,ks in (('2041','0.5',1,'',('DBV',)),('2051','0.5',0,'',('DBV',)),('2061','1',1,'',('DBV','DGN')),('2065','1',0,'',('DBV','DGN')),
        ('2065','1',0,'-2',('DBV','DGN')),('2068','1.5',1,'',('DGN',)),('2069','1.5',0,'',('DBV','DGN')),('2069','1.5',0,'-2',('DGN',)),('2000','2',1,'',('DGN','DGK')),('2001','2',0,'',('DGN','DGK'))) for k in ks})

F['ti/tps2066'] = dict(maker=TI,family='Texas Instruments TPS206x, USB power switch',summary='2.7 to 5.5 V, {what}',
 rows="""vin_V|6|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|6|-0.3//6|1|IN, OUT, EN
iout_max_A|6|//1|1|recommended continuous current of one switch
vin_at_V|6|/5/|1|input of rds_on_mohm
en_high_V|7|2//|1|
en_low_V|7|//0.8|1|
shutdown_uA|7|/0.5/1|1|VIN 5.5 V, no load, 25 C; 5 max to 125 C
current_limit_A|7|1.1/1.5/1.9|1|VIN 5 V, enabled into a short, 25 C
rise_time_us|7|/0.6/1.5|1000|VIN 5.5 V, 1 uF, 5 ohm, 25 C
turn_on_us|7|//3|1000|100 uF, 5 ohm
uvlo_rising_V|7|2//2.6|1|
uvlo_hysteresis_mV|7|/75/|1|25 C
fault_delay_ms|7|4/8/15|1|
tsd_C|8|135//|1|
tsd_hysteresis_C|8|/10/|1|
tj_max_C|6|-40//125|1|recommended operating junction temperature""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.'),
 parts={f'TPS{n}{k}':dict(pkg=pkg,pins=('OUT GND OC EN IN' if k=='DBVR' else 'GND IN IN EN OC OUT OUT OUT' if ch==1 else 'GND IN EN1 EN2 OC2 OUT2 OUT1 OC1'),
          what=f'1 A {"" if ch==1 else "dual "}power switch with fixed current limit, enabled by a {"low" if low else "high"} level',notes=[LOW] if low else [],
          rows=f'channels_count|1|/{ch}/|1|{"one switch" if ch==1 else "two switches, one input"}|~\n'
               +('quiescent_uA|7|/75/95|1|VIN 5.5 V, no load, -40 to 125 C\nreverse_leakage_uA|7|/0/|1|into the output, VOUT 5.5 V, input at ground, 25 C\n' if ch==1 else 'quiescent_uA|7|/95/120|1|VIN 5.5 V, no load, both on, -40 to 125 C\nreverse_leakage_uA|7|/0.2/|1|into the output, VOUT 5.5 V, input at ground, 25 C\n')
               +('rds_on_mohm|6|/95/140|1|VIN 5 V or 3.3 V, 1 A, -40 to 125 C\nrds_on_hot_mohm|6|//140|1|VIN 5 V or 3.3 V, 1 A, -40 to 125 C\n' if k=='DBVR' else 'rds_on_mohm|6|/70/135|1|VIN 5 V or 3.3 V, 1 A, -40 to 125 C\nrds_on_hot_mohm|6|//135|1|VIN 5 V or 3.3 V, 1 A, -40 to 125 C\n')
               +ti(*{'DR':('119.3',6,'D','67.6','59.6'),'DBVR':('208.6',6,'DBV','122.9','37.8'),'DGNR':('53.6',6,'DGN','58.7','35.5','6.7')}[k]),
          **(dict(figures=[fig(RT,9,4,85,107.6,'typical, DBV package, VIN 2.7 V, 1 A; x = junction temperature','Figure 6-7',dict(crossing=True))],gaps=dict(rds_on_vs_vin='The table gives one row for 3.3 and 5 V.')) if k=='DBVR' else
             dict(curves=tab(6,'2.7:75 3.3:70 5:70','typical, 1 A; the 3.3 and 5 V values are one row'),gaps=dict(rds_on_vs_temperature='Figure 6-7 is of the DBV package.'))))
        for n,ch,low in (('2061',1,1),('2065',1,0),('2062',2,1),('2066',2,0)) for k,pkg in (('DR','D8'),('DGNR','DGNK'),('DBVR','DBV5')) if ch==1 or k!='DBVR'})

F['ti/tps2561'] = dict(maker=TI,family='Texas Instruments TPS256x, USB power switch',summary='2.5 to 6.5 V, 2.5 A dual power distribution switch with adjustable current limit, enabled by a {what} level',
 rows="""channels_count|1|/2/|1|two switches, one input|~
vin_V|4|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|IN, EN, ILIM, FAULT; -7 to 7 V from IN to OUT
iout_max_A|4|0//2.5|1|recommended continuous current of one switch
en_high_V|4|1.1//|1|
en_low_V|4|//0.66|1|
rds_on_mohm|5|/44/50|1|one switch, 25 C
rds_on_hot_mohm|5|//70|1|one switch, -40 to 125 C
rise_time_us|5|2/3/4|1000|VIN 6.5 V, 1 uF, 100 ohm
turn_on_us|5|//9|1000|1 uF, 100 ohm
current_limit_A|5|2590/2800/3005|0.001|RILIM 20 kohm, one switch
current_limit_set_A|5|560//2800|0.001|typical limits of the table, RILIM 100 to 20 kohm|~
limit_response_us|5|/3.5/|1|VIN 5 V; reference only
quiescent_uA|6|/100/125|1|VIN 6.5 V, RILIM 20 kohm, no load
shutdown_uA|6|/0.1/2.0|1|VIN 6.5 V, no load
reverse_leakage_uA|6|/0.01/1.0|1|into the output, VOUT 6.5 V, VIN 0 V, 25 C
uvlo_rising_V|6|/2.35/2.45|1|
uvlo_hysteresis_mV|6|/35/|1|25 C
fault_delay_ms|6|6/9/13|1|overcurrent
tsd_C|6|155//|1|
tsd_limit_C|6|135//|1|in current limit
tsd_hysteresis_C|6|/20/|1|
tj_max_C|4|-40//125|1|recommended operating junction temperature
"""+ti('47.8',5,'DRC','66.2','22.4','4.9'),
 gaps=dict(vin_at_V='The table names no input voltage: rds_on_mohm holds over the recommended 2.5 to 6.5 V.',rds_on_vs_vin='The table and the figures give no resistance against the input voltage.',
           rds_on_vs_temperature='Figure 7-9 has it; its curve is drawn in separate pieces the figure reader does not join.',discharge_ohm='The data sheet describes no output discharge.'),
 equations={'current_limit_setting':('IOS(nom) = 56000/RILIM, min 61200/RILIM^1.056, max 52850/RILIM^0.957, mA with RILIM in kohm','p. 14 equation 1','RILIM 20 kohm gives 2800 mA, as in the table')},
 parts={'TPS2560DRCR':dict(pkg='DRC',pins='GND IN IN EN1 EN2 FAULT2 ILIM OUT2 OUT1 FAULT1',what='low',notes=[LOW]),'TPS2561DRCR':dict(pkg='DRC',pins='GND IN IN EN1 EN2 FAULT2 ILIM OUT2 OUT1 FAULT1',what='high')})

# --- Texas Instruments, eFuses
F['ti/tps25200'] = dict(maker=TI,family='Texas Instruments TPS25200, eFuse',summary='2.5 to 6.5 V eFuse, 2.6 A, 60 mOhm, adjustable current limit, output clamp at 5.4 V and input lockout at 7.6 V, stands 20 V',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//20|1|IN; the other pins -0.3 to 7 V
iout_max_A|4|//2.6|1|recommended continuous current
rds_on_mohm|4|/60/70|1|VIN 2.5 to 5 V, 2.5 A, 25 C
rds_on_hot_mohm|4|/60/99|1|VIN 2.5 to 5 V, 2.5 A, -40 to 125 C
vin_at_V|4|/5/|1|highest input of rds_on_mohm
en_high_V|4|//1.9|1|largest turn-on threshold
en_low_V|4|0.6//|1|smallest turn-off threshold
discharge_ohm|4|/480/625|1|VOUT 5 V, disabled
current_limit_A|4|2773/2952/3127|0.001|RILIM 33 kohm
quiescent_uA|5|/143/200|1|VIN 5 V, RILIM 33 kohm, no load
shutdown_uA|5|/0.8/5|1|VIN 5 V
reverse_leakage_uA|5|/3/5|1|into the output, VOUT 6.5 V, VIN and EN 0 V, 25 C
vin_ovp_V|5|6.8/7.6/8.45|1|input lockout, rising
clamp_V|5|5.25/5.4/5.55|1|output at VIN 6.5 V, 1 uF, 100 ohm
uvlo_rising_V|5|/2.35/2.45|1|
uvlo_hysteresis_mV|5|/30/|1|reference only
tsd_C|5|155//|1|
tsd_limit_C|5|135//|1|in current limit
tsd_hysteresis_C|5|/20/|1|
rise_time_us|6|/2.05/3.2|1000|1 uF, 100 ohm
turn_on_us|6|/5.12/7.3|1000|VIN 2.5 to 5 V, 1 uF, 100 ohm
limit_response_us|6|/3.5/|1|VIN 5 V; reference only
fault_delay_ms|6|5/8/12|1|overcurrent
tj_max_C|4|-40//125|1|recommended operating junction temperature
"""+ti('66.5',4,'DRV','83.4','36.1','7.6'),
 gaps=dict(rds_on_vs_vin='The table gives one value for inputs of 2.5 to 5 V.'),
 equations={'current_limit_setting':('IOS(nom) = 98322/RILIM^1.003, max 96754/RILIM^0.985 + 30, min 97399/RILIM^1.015 - 30, mA with RILIM in kohm, 33 to 1100 kohm','p. 16 equation 1','RILIM 33 kohm gives 2948 mA, max 3120, min 2771; the table has 2952, 3127 and 2773')},
 figures=[fig(RT,7,4,24.97,59.93,'typical, VIN 5 V; x = junction temperature','Figure 5-4',dict(crossing=True))],
 parts={'TPS25200DRVR':dict(pkg='DRV',pins='OUT ILIM FAULT EN GND IN')})

rowgen.PADS['RPW'] = ('RPW0010A','VQFN-HR-10 (RPW0010A)',[2,2,1],[x for n,a,b in (('1',-1,-1),('4',-1,1),('7',1,1),('10',1,-1)) for x in ([n,.9*a,.7*b,.6,.3],[n,.725*a,.875*b,.25,.65])]
    +[['2',-.9,-.225,.6,.25],['3',-.9,.225,.6,.25],['5',-.25,0,.3,2.4],['6',.25,0,.3,2.4],['8',.9,.225,.6,.25],['9',.9,-.225,.6,.25]],'1.8 1.45 0.475 0.25 0.225 2.4 0.3 0.65 0.6')
rowgen.PADS['DDF'] = ('DDF0008A','SOT-23-8 thin (DDF0008A)',[2.9,1.6,1.1],rowgen.dual(8,2.6,.65,1.05,.45),'1.05 0.45 0.65 2.6')


def tps25947(overvoltage,limit,latch,iq,fault):
    return dict(pkg='RPW',pins='EN/UVLO '+('OVCSEL' if overvoltage=='clamp' else 'OVLO')+' '+('AUXOFF FLT' if fault else 'PG PGTH')+' IN OUT DVDT GND ILM ITIMER',
      what=f'{"output clamp selected by a pin" if overvoltage=="clamp" else "adjustable overvoltage lockout"}, {limit}, {"latches off" if latch else "retries"} after a fault',
      rows=f'quiescent_uA|9|/{iq}/610|1|VIN 12 V, output open, -40 to 125 C\n'+('clamp_V|9|13.0/13.79/14.6|1|output while clamping, OVCSEL 390 kohm to ground, 10 mA; 3.82 typical with the pin at ground, 5.68 open|~' if overvoltage=='clamp' else 'ovlo_rising_V|9|1.183/1.20/1.223|1|at the OVLO pin'))


F['ti/tps25947'] = dict(maker=TI,family='Texas Instruments TPS25947, eFuse',summary='2.7 to 23 V eFuse, 5.5 A, 28 mOhm, reverse current and reverse polarity blocking, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|8|2.7//23|1|recommended operating conditions
vin_abs_max_V|7|//28|1|IN, -40 to 125 C
iout_max_A|8|//5.5|1|recommended continuous current, junction to 125 C
rds_on_mohm|9|/28.2/|1|VIN 12 V, 3 A, 25 C
vin_at_V|9|/12/|1|input of rds_on_mohm
rds_on_hot_mohm|9|//45|1|VIN 2.7 to 23 V, 3 A, -40 to 125 C
shutdown_uA|9|/4.4/28.7|1|EN below its shutdown threshold, -40 to 125 C
uvlo_rising_V|8|2.44/2.53/2.64|1|
uvlo_falling_V|8|2.35/2.42/2.55|1|
en_rising_V|9|1.183/1.20/1.223|1|
en_falling_V|9|1.076/1.09/1.116|1|
current_limit_A|9|5.400/6.068/6.600|1|RILM 549 ohm, -40 to 125 C
current_limit_set_A|9|0.500//6.068|1|typical thresholds of the table, RILM 6.65 kohm to 549 ohm|~
reverse_leakage_uA|10|/4.86/|1|into the output, VOUT 12 V, VIN 0 V|~
reverse_threshold_mV|10|22.3/29.3/36.45|1|output above the input that turns the switch off|~
reverse_response_us|11|/1/|1|output above the input by 1.3 times the threshold|~
rise_time_us|11|/0.35/|1000|VIN 12 V, DVDT open, 1 uF, 100 ohm, 25 C|~
turn_on_us|12|/0.45/|1000|VIN 12 V, DVDT open, 1 uF, 100 ohm, 25 C|~
slew_rate_V_us|11|/28.1/|0.001|VIN 12 V, DVDT open, 25 C|~
tsd_C|10|/154/|1|rising
tsd_hysteresis_C|10|/10/|1|
tj_max_C|8|-40//125|1|recommended operating junction temperature
theta_ja_K_W|8|/41.7/|1|RPW, four-layer board with 8 vias below the device; 74.5 on the JEDEC board""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature='The sheet draws the resistance against the supply voltage only; the table has the maximum to 125 C.'),
 equations={'current_limit_setting':('RILM (ohm) = 3334/ILIM (A)','p. 30 equation 5','549 ohm gives 6.07 A; the table has 6.068'),
            'rise_time_setting':('CdVdt (pF) = 2000/SR (V/ms)','p. 30 equation 4','1800 pF gives 1.11 V/ms; the table has 1.09 at 12 V')},
 figures=[fig(RV,13,0,5,28.46,'typical, 3 A','Figure 6-2',dict(crossing=True))],
 parts={f'TPS25947{v}{"L" if latch else "A"}RPWR':tps25947(o,l,latch,iq,v=='0') for v,o,l,iq in (('0','lockout','active current limit','428'),('2','clamp','active current limit','426'),('4','lockout','circuit breaker','428')) for latch in (0,1)})


def tps2595(clamp,latch,low=0,qod=0):
    """One row of the device comparison table on p. 3."""
    kind = {'2':'output clamp at 3.6 V','3':'output clamp at 5.45 V','4':'output clamp at 13.55 V','7':'overvoltage lockout at the enable pin' if low else 'no overvoltage clamp'}[clamp]
    return dict(pkg='DSG',pins=f'DVDT {"EN/OVLO" if low else "EN/UVLO"} IN IN OUT {"QOD" if qod else "FLT"} ILM GND',what=f'{kind}, {"latches off" if latch else "retries"} after a thermal shutdown'+(', enabled by a low level' if low else '')+(', output discharge pin' if qod else ''),
      rows=f'vin_V|5|{"3.0" if qod else "2.7"}//18|1|recommended operating conditions; with a clamp the nominal input stays below it\n'
           +('shutdown_uA|7|/45/65|1|EN above 2 V, -40 to 125 C\n' if low else 'shutdown_uA|7|/0.45/2|1|EN below 0.5 V, VIN 5 to 18 V, -40 to 125 C|~\n')
           +('uvlo_rising_V|7|2.7/2.8/2.9|1|\nuvlo_falling_V|7|2.58/2.68/2.78|1|\ndischarge_ohm|8|/19/|1|the QOD pin, tied to the output\n' if qod else 'uvlo_rising_V|7|2.44/2.54/2.64|1|\nuvlo_falling_V|7|2.33/2.43/2.53|1|\n')
           +{'2':'clamp_V|7|3.4/3.6/3.8|1|output while clamping, 10 mA','3':'clamp_V|7|5.2/5.45/5.7|1|output while clamping, 10 mA','4':'clamp_V|7|13/13.55/14.1|1|output while clamping, 10 mA','7':''}[clamp],
      gaps={} if qod else dict(discharge_ohm=NODIS),notes=['The switch is on while EN/OVLO is below en_falling_V.'] if low else [])


F['ti/tps2595'] = dict(maker=TI,family='Texas Instruments TPS2595, eFuse',summary='2.7 to 18 V eFuse, 4 A, 34 mOhm, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_abs_max_V|5|-0.3//20|1|IN
iout_max_A|5|//4|1|recommended continuous current, junction to 125 C; 5 A to 105 C
rds_on_mohm|7|/34/37|1|VIN 4 to 18 V, 25 C
vin_at_V|7|/4/|1|lowest input of rds_on_mohm
rds_on_hot_mohm|7|//53|1|VIN 4 to 18 V, -40 to 125 C
quiescent_uA|7|/175/250|1|enabled, -40 to 125 C
en_rising_V|8|1.13/1.2/1.27|1|
en_falling_V|8|1.03/1.1/1.17|1|
current_limit_A|7|3.87/4.17/4.42|1|RILM 487 ohm, -40 to 125 C
current_limit_set_A|7|0.49//4.17|1|typical limits of the table, RILM 4420 to 487 ohm|~
limit_response_us|7|/250/|1|20 % above the limit; 5 us into a short
rise_time_us|8|/248/|1|VIN 12 V, DVDT open, 1 uF, 100 ohm, 25 C|~
slew_rate_V_us|8|/38.2/|0.001|VIN 12 V, DVDT open, 25 C|~
tsd_C|8|/157/|1|rising
tsd_hysteresis_C|8|/5/|1|
tj_max_C|5|-40//125|1|recommended operating junction temperature
"""+ti('65.6',6,'DSG','73.3','28.3','9.8'),
 curves=tab(7,'2.7:36 4:34 18:34','typical, 25 C; the table has one value to 4 V and one from 4 to 18 V'),
 gaps=dict(reverse_leakage_uA='The data sheet gives no current with the output above the input; the output rating ends 0.3 V above it.'),
 equations={'current_limit_setting':('RILM (ohm) = 2000/(ILIMIT (A) - 0.04)','p. 21 equation 4','487 ohm gives 4.15 A; the table has 4.17'),
            'rise_time_setting':('CdVdt (pF) = 42000/SR (V/ms)','p. 21 equation 3','3300 pF gives 12.7 V/ms; the table has 12.4 at 12 V')},
 figures=[fig(RT,10,0,84.99,42.51,'typical, VIN 12 V, 0.5 A','Figure 3')],
 parts={f'TPS2595{n}DSGR':tps2595(n[0],n[1]=='0',n[1]=='3',n[1]=='5') for n in '20 21 25 30 31 33 35 40 41 70 71 73'.split()})

# --- Texas Instruments, ideal diode controllers
FET = 'The switch is an external N-channel transistor: its data sheet has this.'
CONTROLLER = dict(iout_max_A=FET,rds_on_mohm=FET,rds_on_vs_vin=FET,rds_on_vs_temperature=FET,current_limit_A='The controller limits no current.',rise_time_us='The controller sets no rise time; the body diode of the transistor conducts first.',discharge_ohm='The data sheet describes no output discharge.')
CONTROLLER_P = dict.fromkeys(('iout_max_A','rds_on_mohm','rds_on_vs_vin','rds_on_vs_temperature'),FET.replace('N-channel','P-channel'))
F['ti/lm74700-q1'] = dict(maker=TI,family='Texas Instruments LM74700-Q1, ideal diode controller',summary='4 to 60 V ideal diode controller for an external N-channel transistor, input down to -65 V, automotive',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|6|4//60|1|operating input voltage
vin_abs_max_V|5|-65//65|1|ANODE
quiescent_uA|6|/80/130|1|-40 to 125 C
shutdown_uA|6|/0.9/1.5|1|EN at ground, -40 to 125 C
en_rising_V|6|1.06/2/2.6|1|
en_falling_V|6|0.5/0.9/1.22|1|
uvlo_rising_V|6|//3.9|1|
uvlo_falling_V|6|2.2/2.8/3.1|1|
forward_regulation_mV|6|13/20/29|1|anode to cathode voltage the gate is regulated to
reverse_threshold_mV|6|2/11/17|1|cathode above the anode that turns the gate off|~
reverse_response_us|7|/0.45/0.75|1|step from 100 to -100 mV|~
reverse_leakage_uA|7|/1.7/2|1|into CATHODE, cathode 100 mV above the anode at 12 V|~
gate_source_mA|6|3/11/|1|anode 100 mV above the cathode, gate at 5 V|~
gate_sink_mA|6|/2370/|1|cathode 20 mV above the anode, gate at 5 V|~
tj_max_C|5|-40//150|1|recommended operating junction temperature""",gaps=CONTROLLER,
 parts={'LM74700QDBVRQ1':dict(pkg='DBV6',pins='VCAP GND EN CATHODE GATE ANODE',rows=ti('189.8',6,'DBV','103.8','45.8')),'LM74700QDDFRQ1':dict(pkg='DDF',pins='EN GND NC VCAP ANODE GATE NC CATHODE',rows=ti('133.8',6,'DDF','72.6','54.5'))})

# --- Diodes Incorporated
DIO = 'Diodes Incorporated'
def dpk(name,page,body,lands,numbers):
    return dict(name=name,body_mm=body,lands_mm=lands,numbers=numbers,loc=f'p. {page} suggested pad layout')
def dsot25(page,high=1.15):
    return dpk('SOT-23-5 (SOT25)',page,[3,1.6,high],rowgen.dual(5,2.4,.95,.8,.55,left=3),'0.55 0.80 2.40 0.95 3.20 1.60')
SOTM = 'The body height of 1.40 mm is the largest: 1.30 mm of the body and 0.10 mm of standoff.'
SOTH = 'The body height of 1.15 mm is the typical 1.10 mm of the body and 0.05 mm of standoff.'
F['diodes/AP22811'] = dict(maker=DIO,family='Diodes AP22811, USB power switch',revision='DS39135 Rev. 6 - 2',summary='2.7 to 5.5 V, 2 A, 50 mOhm power switch with fixed current limit and output discharge, enabled by a {what} level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//6.0|1|IN
iout_max_A|3|0//2|1|recommended output current
en_high_V|4|1.5//|1|
en_low_V|4|//0.5|1|
rds_on_mohm|4|/50/65|1|VIN 5 V, 1 A, 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
quiescent_uA|4|/80/|1|VIN 5 V, output open, 25 C
shutdown_uA|4|/0.1/1|1|VIN 5 V, output open, 25 C
current_limit_A|4|2.2/2.7/3.2|1|VIN 5 V, VOUT 4.5 V, 25 C
current_short_A|4|/0.3/|1|output shorted to ground
rise_time_us|4|1.0/2.1/3.5|1000|VIN 3.3 V, 4.7 uF, 10 ohm
turn_on_us|4|/1.7/|1000|delay, VIN 3.3 V, 4.7 uF, 10 ohm
discharge_ohm|4|/90/130|1|VIN 5 V, disabled, 1 mA
reverse_leakage_uA|4|/0.01/1|1|at IN, VOUT 5 V, VIN 0 V, disabled
reverse_threshold_mV|4|25/50/75|1|output above the input that turns the switch off|~
fault_delay_ms|4|2/6/13|1|
uvlo_rising_V|4|1.6/2.0/2.4|1|
uvlo_hysteresis_mV|4|/180/|1|
tsd_C|4|/140/|1|
tsd_hysteresis_C|4|/35/|1|
tj_max_C|3|//150|1|absolute maximum""",curves=tab(4,'3.3:60 5:50','typical, 1 A, 25 C'),notes=[],
 gaps=dict(rds_on_vs_temperature='Page 10 draws it as one picture with a second figure; the reader takes both for one frame and the numbers are not usable.'),
 parts={f'AP22811{e}{p}':dict(what='low' if e=='B' else 'high',pins=pins,notes=([LOW] if e=='B' else [])+([SOTH] if p[0]=='W' else []),rows=rows,
          pkg=dsot25(16) if p[0]=='W' else dpk('MSOP-8',16,[3,3,1.1],rowgen.dual(8,3.95,.65,1.35,.45),'0.650 0.450 1.350 5.300'))
        for e in 'AB' for p,pins,rows in (('W5-7','OUT GND FLG EN IN','theta_ja_K_W|3|/123/|1|SOT25, four-layer JEDEC board\ntheta_jc_K_W|3|/33/|1|SOT25'),
                                          ('M8-13','GND IN IN EN FLG OUT OUT OUT','theta_ja_K_W|3|/165/|1|MSOP-8, FR-4 board with 2 oz copper\ntheta_jc_K_W|3|/33/|1|MSOP-8'))})

F['diodes/AP22913'] = dict(maker=DIO,family='Diodes AP22913, load switch',revision='DS41203 Rev. 6 - 2',summary='1.4 to 5.5 V, 2 A, {what} mOhm P-channel load switch with reverse blocking and output discharge',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, ON
iout_max_A|3|//2|1|absolute maximum continuous current
iout_pulse_A|3|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|3|1.1//|1|
en_low_V|3|//0.6|1|VIN 3.6 to 5.5 V; 0.4 below 3.6 V
vin_at_V|4|/5.0/|1|input of rds_on_mohm
quiescent_uA|4|/1.4/7|1|VIN 5.25 V, no load, -40 to 85 C
shutdown_uA|4|/0.1/1|1|VIN 5.25 V, -40 to 85 C
discharge_ohm|4|/150/200|1|VIN 3.3 V, 30 mA, 25 C
reverse_leakage_uA|4|/0.3/|1|from VIN, VOUT 5.5 V, VIN 0 V|~
reverse_threshold_mV|4|/44/|1|output above the input that turns the switch off
reverse_response_us|4|/10/|1|VIN 5 V
uvlo_rising_V|4|//1.2|1|
uvlo_falling_V|4|0.5//|1|
rise_time_us|5|/660/|1|VIN 5 V, 0.1 uF, 10 ohm|~
turn_on_us|5|/720/|1|VIN 5 V, 0.1 uF, 10 ohm|~
tj_max_C|3|//125|1|absolute maximum""",
 gaps=dict(current_limit_A=NOLIM,rds_on_vs_temperature='Page 6 draws it without naming the package; the picture is an image.'),
 parts={'AP22913CN4-7':dict(what='54',pkg=dpk('DSBGA-4 (X1-WLB0909-4)',16,[.87,.87,.455],[['A1',-.25,-.25,.235,.235],['A2',.25,-.25,.235,.235],['B1',-.25,.25,.235,.235],['B2',.25,.25,.235,.235]],'0.500 0.235 0.250'),pins='A1=VOUT A2=VIN B1=GND B2=ON',
            rows='rds_on_mohm|4|/54/70|1|VIN 5 V, 200 mA, 25 C|~\nrds_on_hot_mohm|4|//95|1|VIN 5 V, 200 mA, -40 to 85 C|~\nrds_on_1V8_mohm|4|/76/100|1|VIN 1.8 V, 200 mA, 25 C|~\ntheta_ja_K_W|3|/136/|1|WLB0909-4, four-layer JEDEC board\ntheta_jc_K_W|3|/31/|1|WLB0909-4',
            curves=tab(4,'1.5:92 1.8:76 2.5:60 3.3:56 4.2:55 5:54','typical, 200 mA, 25 C')),
        'AP22913W6-7':dict(what='84',pkg=dpk('SOT-23-6 (SOT26)',16,[3,1.6,1.15],rowgen.dual(6,2.4,.95,.8,.55),'2.40 0.95 0.55 0.80 3.20 1.60'),pins='VOUT GND ON VIN GND VIN',notes=[SOTH],
            rows='rds_on_mohm|4|/84/100|1|VIN 5 V, 200 mA, 25 C|~\nrds_on_hot_mohm|4|//125|1|VIN 5 V, 200 mA, -40 to 85 C|~\nrds_on_1V8_mohm|4|/106/130|1|VIN 1.8 V, 200 mA, 25 C|~\ntheta_ja_K_W|3|/165/|1|SOT-26, four-layer JEDEC board\ntheta_jc_K_W|3|/30/|1|SOT-26',
            curves=tab(4,'1.5:122 1.8:106 2.5:90 3.3:86 4.2:85 5:84','typical, 200 mA, 25 C'))})

F['diodes/AP22966'] = dict(maker=DIO,family='Diodes AP22966, load switch',revision='DS36217 Rev. 3 - 2',summary='two 0.8 to 5.5 V, 6 A, 17 mOhm N-channel load switches with bias pin, adjustable rise and output discharge',
 rows="""channels_count|1|/2/|1|two switches|~
vin_V|3|0.8//5.5|1|recommended operating conditions: at most VBIAS, 5.5 V at its highest|~
vbias_V|3|2.5//5.5|1|supply of the control circuit
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, VBIAS, EN
iout_max_A|3|//6|1|absolute maximum continuous current of one switch
iout_pulse_A|3|//8|1|one switch, below 300 us, 2 % duty cycle
en_high_V|3|1.2//|1|
en_low_V|3|//0.5|1|
rds_on_mohm|4|/17/24|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C, one switch
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//26|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 85 C|~
quiescent_uA|4|/60/110|1|into VBIAS at 5 V, both switches on, no load, -40 to 85 C
shutdown_uA|4|//2|1|into VBIAS at 5 V, both switches off, -40 to 85 C
switch_leakage_uA|4|/0.5/17|1|into VIN at 5 V, one switch off, -40 to 85 C
discharge_ohm|4|/220/300|1|10 mA, 25 C
rise_time_us|5|/1720/|1|VIN 5 V, VBIAS 5 V, 1 nF, 0.1 uF, 10 ohm
turn_on_us|5|/1270/|1|VIN 5 V, VBIAS 5 V, 1 nF, 0.1 uF, 10 ohm
tj_max_C|3|//125|1|absolute maximum
theta_ja_K_W|3|/47/|1|DFN3020, FR-4 board with 2 oz copper
theta_jc_K_W|3|/8/|1|DFN3020""",curves=tab(4,'0.8:17 1.2:17 1.5:17 1.8:17 3.3:17 5:17','typical, VBIAS 5 V, 200 mA, 25 C'),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=NORCB,rds_on_vs_temperature='Page 6 draws it as an image.'),
 equations={'rise_time_setting':('table of rise time against CSS: at VIN 5 V 452 us for 220 pF, 898 for 470, 1609 for 1000, 3453 for 2200, 7202 for 4700, 13673 for 10000; the sheet gives no formula','p. 11 soft-start time','1000 pF gives 1609 us there and 1720 us in the switching table')},
 parts={'AP22966DC8-7':dict(pkg=dpk('DFN-14 (V-DFN3020-14)',13,[3,2,.8],
     [[str(1+i),-.85,y,.5,h] for i,(y,h) in enumerate(((-1.1625,.325),(-.8375,.325),(-.4,.25),(0,.25),(.4,.25),(.8375,.325),(1.1625,.325)))]+[[str(8+i),.85,y,.5,h] for i,(y,h) in enumerate(((1.1625,.325),(.8375,.325),(.4,.25),(0,.25),(-.4,.25),(-.8375,.325),(-1.1625,.325)))]+[['15',0,0,.95,2.55]],
     '0.400 0.600 0.250 0.650 2.550 2.650 0.500 0.950 2.200'),pins='VIN1 VIN1 EN1 VBIAS EN2 VIN2 VIN2 VOUT2 VOUT2 SS2 GND SS1 VOUT1 VOUT1',
     notes=['The land pattern has one land of 0.65 x 0.50 mm for each of the pin pairs 1-2, 6-7, 8-9 and 13-14; it is entered as two lands that touch.'])})

F['diodes/AP22980'] = dict(maker=DIO,family='Diodes AP22980, load switch',revision='DS45227 Rev. 3 - 2',summary='0.285 to 5.5 V, 6 A, 5.1 mOhm N-channel load switch with bias pin, three slew rates and output discharge',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|0.285//5.5|1|recommended operating conditions: at most VBIAS, 5.5 V at its highest|~
vbias_V|3|2.2//5.5|1|supply of the control circuit
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, VBIAS, EN, SS
iout_max_A|3|//6|1|absolute maximum load current
en_rising_V|4|0.8/0.9/1.0|1|
en_falling_V|4|0.6/0.7/0.8|1|
rds_on_mohm|4|/5.1/|1|VIN 5 V, VBIAS 5.5 V, 200 mA, 25 C|~
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//7.5|1|VIN 5 V, VBIAS 5.5 V, 200 mA, -40 to 105 C|~
quiescent_uA|4|/60/|1|into VBIAS at 5 V, no load
shutdown_uA|4|//3.5|1|into VBIAS, switch off, -40 to 105 C
switch_leakage_uA|4|/0.03/2.0|1|into VIN at 5 V, switch off, -40 to 85 C; 6 max to 105 C
discharge_ohm|4|40/50/60|1|10 mA
tsd_C|4|/150/|1|rising
tsd_hysteresis_C|4|/25/|1|
rise_time_us|5|/350/|1|VIN 5 V, VBIAS 5 V, SS open, 0.1 uF, 100 ohm; 2550 with SS high, 5000 with SS low
turn_on_us|5|/370/|1|VIN 5 V, VBIAS 5 V, SS open, 0.1 uF, 100 ohm
tj_max_C|3|//150|1|absolute maximum
theta_ja_K_W|3|/55/|1|QFN1520, four-layer JEDEC board
theta_jc_top_K_W|3|/7.7/|1|QFN1520""",curves={**tab(4,'0.285:5.2 1.125:5.2 1.8:5.2 3.3:5.2 5:5.1','typical, VBIAS 5.5 V, 200 mA, 25 C'),
  'rds_on_vs_temperature':dict(x='temperature_C',y='rds_on_mohm',points=[[-40,3.96],[-15,4.4],[10,4.84],[25,5.13],[35,5.27],[60,5.7],[85,6.14],[105,6.59]],cond='typical, VIN 5 V, VBIAS 5.5 V; the curves from 0.285 to 5.5 V lie within 0.1 mOhm, the figure names no load current',
   method='digitized',loc='p. 9 Switch On-Resistance vs. Temperature, VBIAS 5.5 V',uncertainty='middle of the line in the image of the figure, scaled on its grid; about 0.05 mOhm')},
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=NORCB),
 equations={'rise_time_setting':('SS is a three-state input: high 2 mV/us, low 1 mV/us, open 16.7 mV/us; no capacitor is allowed at the pin','p. 11 tri-state soft-start time','the switching table on p. 5 has 15 mV/us for the open pin at 3.3 V')},
 parts={'AP22980FCF10-7':dict(pkg=dpk('QFN-10 (W-QFN1520-10)',13,[2,1.5,.75],[['1',-.5625,-.75,.475,.35],['2',-.4375,-.25,.725,.35],['3',-.4375,.25,.725,.35],['4',-.5625,.75,.475,.35],['5',0,.8125,.35,.475],['6',.5625,.75,.475,.35],['7',.4375,.25,.725,.35],['8',.4375,-.25,.725,.35],['9',.5625,-.75,.475,.35],['10',0,-.8125,.35,.475]],
     '0.500 0.350 1.850 2.100 0.475 0.725 1.600'),pins='VBIAS VIN VIN VIN GND VOUT VOUT VOUT SS EN')})

F['diodes/AP2161'] = dict(maker=DIO,family='Diodes AP21x1, USB power switch',revision='DS31564 Rev. 8 - 2',summary='2.7 to 5.5 V, 1 A, 95 mOhm power switch with fixed current limit, enabled by a {what} level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|3|//6.5|1|IN
iout_max_A|3|0//1.0|1|recommended output current
en_high_V|3|2.0//|1|
en_low_V|3|//0.8|1|
rds_on_mohm|4|/95/115|1|VIN 5 V, 1 A, 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//140|1|VIN 5 V, 1 A, -40 to 85 C|~
quiescent_uA|4|/45/70|1|VIN 5 V, no load, 25 C
shutdown_uA|4|/0.5/1|1|VIN 5 V, no load, 25 C
current_limit_A|4|1.1/1.5/1.9|1|VIN 5 V, VOUT 4.6 V, -40 to 85 C
current_short_A|4|/1.2/|1|enabled into a short
current_trigger_A|4|/2.0/|1|slowly rising load
rise_time_us|4|/0.6/1.5|1000|VIN 5 V, 1 uF, 10 ohm
turn_on_us|4|/0.05/|1000|delay, VIN 5 V, 1 uF, 10 ohm
reverse_leakage_uA|4|/1/|1|at IN, VOUT 5 V, VIN 0 V, disabled
fault_delay_ms|4|4/7/15|1|
uvlo_rising_V|4|1.6/1.9/2.5|1|
tsd_C|4|/140/|1|
tsd_hysteresis_C|4|/25/|1|
tj_max_C|3|//150|1|absolute maximum""",curves=tab(4,'3.3:120 5:95','typical, 1 A, 25 C'),
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature='Page 8 draws it, but the scale of its temperature axis is not read reliably.'),
 parts={f'{m}{p}':dict(printed='AP21X1'+p[:-1],what='low' if m=='AP2161' else 'high',notes=([LOW] if m=='AP2161' else [])+([SOTH] if p[0]=='W' else [])+['The sheet prints the order codes as AP21X1.'],pins=pins,pkg=k,rows=f'theta_ja_K_W|4|/{th}/|1|{cond}')
        for m in ('AP2161','AP2171') for p,pins,k,th,cond in (('WG-7','OUT GND FLG EN IN',dsot25(14),'157','SOT25, FR-4 board with 2 oz copper'),
          ('SG-13','GND IN IN EN FLG OUT OUT NC',dpk('SOIC-8 (SO-8)',14,[4.9,3.9,1.75],rowgen.dual(8,5.4,1.27,1.55,.6),'0.60 1.55 5.4 1.27'),'110','SO-8, FR-4 board with 2 oz copper'),
          ('MPG-13','GND IN IN EN FLG OUT OUT NC',dpk('MSOP-8 with pad (MSOP-8EP)',14,[3,3,1.1],rowgen.dual(8,3.95,.65,1.35,.45,pad=(1.7,2)),'0.650 0.450 2.000 1.350 1.700 5.300'),'60','MSOP-8EP, 2 x 2 inch FR-4 board with 2 oz copper'))})



# --- figures drawn as pictures or without a readable axis: points read by eye on the enlarged page
def seen(place,points,cond,name='rds_on_vs_temperature',x='temperature_C',y='rds_on_mohm',full=''):
    return {name:dict(x=x,y=y,points=[[float(v) for v in p.split(':')] for p in points.split()],cond=cond,method='digitized',loc=place,
                      uncertainty=f'read by eye against the grid of the enlarged page; within about 1 % of full scale{full}')}


tsot = lambda n,page,y1:dpk(f'TSOT-23-{n} (TSOT2{n})',page,[2.9,1.6,1],rowgen.dual(n,2.2,.95,1,.7,**(dict(left=3) if n==5 else {})),f'0.950 0.700 1.000 {y1}')
F['lcsc/C2680357'] = dict(maker=DIO,family='Diodes AP22x15, USB power switch',revision='DS41022 Rev. 6 - 2',summary='3 to 5.5 V, 3 A, 40 mOhm power switch with {what} level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|3.0//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.0|1|IN; the output stands 28 V
iout_max_A|4|0//3|1|recommended output current at 4.0 V input and more; 1.5 A below
en_high_V|5|1.2//|1|
en_low_V|5|//0.4|1|
vin_at_V|5|/5/|1|input of rds_on_mohm|~
quiescent_uA|5|/300/|1|VIN 5 V, output open, 25 C
shutdown_uA|5|/0.1/10|1|VIN 5 V, output open, 25 C, with the current of the discharge
current_short_A|5|/1/|1|output shorted to ground
limit_response_us|5|/5/|1|short circuit, VIN 5 V
rise_time_us|5|1.0/1.9/3.5|1000|VIN 5 V, 10 uF, 10 ohm
turn_on_us|5|/2.2/|1000|delay, VIN 5 V, 10 uF, 10 ohm
fall_time_us|5|/0.2/|1000|VIN 5 V, 10 uF, 10 ohm
discharge_ohm|5|/100/|1|VIN 5 V, disabled, output at 1 V
reverse_leakage_uA|5|/0.5/15|1|at OUT, VOUT 5 V, VIN 0 V, disabled; 30 max at 20 V
reverse_threshold_mV|5|/65/|1|VOUT - VIN that turns the switch off
output_ovp_V|5|5.5/5.7/5.9|1|at the output
uvlo_rising_V|5|2.1/2.5/2.9|1|
uvlo_hysteresis_mV|5|/180/|1|
fault_delay_ms|5|2/7/20|1|
tsd_C|5|/140/|1|
tsd_hysteresis_C|5|/35/|1|
tj_abs_max_C|4|//150|1|absolute maximum""",
 curves=seen('p. 8 figure RDS(ON) vs. temperature','-40:31.5 -15:35 10:38.5 35:42 60:46 85:50','typical, VIN 5 V, 1 A'),
 gaps=dict(rds_on_vs_vin='The sheet gives one input voltage.'),
 parts={**{f'AP22815{a}WT-7':dict(pkg=tsot(5,16,'3.199'),pins='OUT GND FLG EN IN',what=f'a fixed current limit and output overvoltage protection, enabled by a {w}',notes=[LOW] if a=='B' else [],
           rows='rds_on_mohm|5|/40/50|1|VIN 5 V, 1 A, 25 C\ncurrent_limit_A|5|3.1/3.6/4.2|1|VIN 5 V, VOUT 4 V, 25 C\ntheta_ja_K_W|4|/85/|1|TSOT25, JEDEC 51-7 four-layer board\ntheta_jc_K_W|4|/32/|1|TSOT25') for a,w in (('A','high'),('B','low'))},
        **{f'AP22615{a}WU-7':dict(pkg=tsot(6,16,'3.200'),pins='OUT GND FLG EN ISET IN',what=f'adjustable current limit and output overvoltage protection, enabled by a {w}',
           notes=([LOW] if a=='B' else [])+['The resistance row of the table names the AP22815 only; features and figure on p. 8 hold for both parts.'],
           equations={'current_limit_setting':('ILIM (A) = 6800/RLIM (ohm), RLIM 1.94 to 6.8 kohm','p. 3 pin description','6.8 kohm gives 1 A, as in the table; 1.94 kohm gives 3.5 A, the table has 3.6 A')},
           rows='rds_on_mohm|1|/40/|1|features; VIN 5 V by the figure on p. 8\ncurrent_limit_A|5|3.1/3.6/4.2|1|VIN 5 V, VOUT 4 V, RLIM 1.94 kohm, 25 C\ncurrent_limit_set_A|1|0.4//4.0|1|range of the setting; the recommended resistors give 1 to 3.6 A\ntheta_ja_K_W|4|/80/|1|TSOT26, JEDEC 51-7 four-layer board\ntheta_jc_K_W|4|/30/|1|TSOT26') for a,w in (('A','high'),('B','low'))}})

F['lcsc/C1511768'] = dict(maker=DIO,family='Diodes AP2265x, USB power switch',revision='DS41186 Rev. 4 - 2',summary='3 to 5.5 V, 2.1 A, 65 mOhm power switch with adjustable current limit, {what}',
 rows="""channels_count|2|/1/|1|one switch|~
vin_V|4|3//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.0|1|IN, OUT, FAULT, ILIM, EN
iout_max_A|4|0//2.1|1|recommended, -40 to 85 C ambient
en_high_V|4|1.5//|1|
en_low_V|4|//0.4|1|
rds_on_mohm|5|/65/90|1|VIN 5 V, 25 C
vin_at_V|5|/5.0/|1|input of rds_on_mohm|~
rds_on_hot_mohm|5|//135|1|-40 to 85 C ambient
quiescent_uA|5|/140/160|1|VIN 5.5 V, output open, RLIM 20 kohm, 25 C
shutdown_uA|5|/0.1/1|1|VIN 5.5 V, output open, 25 C
current_limit_A|5|1196/1286/1376|0.001|RLIM 20 kohm, VIN 5 V, VOUT 4.5 V, 25 C
current_limit_10k_A|5|2478/2665/2852|0.001|RLIM 10 kohm, VIN 5 V, VOUT 4.5 V, 25 C
current_limit_210k_A|5|95/125/155|0.001|RLIM 210 kohm, VIN 5 V, VOUT 4.5 V, 25 C
current_short_A|5|/350/|0.001|output at ground, RLIM 20 kohm, 25 C
limit_response_us|1|/5/|1|short circuit
rise_time_us|5|/0.5/1.5|1000|VIN 5.5 V, 1 uF, 100 ohm
rise_time_3V_us|5|/0.3/1|1000|VIN 3.0 V, 1 uF, 100 ohm
turn_on_us|5|//4|1000|1 uF, 100 ohm
turn_off_us|5|//1|1000|1 uF, 100 ohm
discharge_ohm|5|/600/|1|VIN 5 V, disabled, 1 mA
reverse_leakage_uA|5|/0.01/1|1|at IN, VOUT 5.5 V, VIN 0 V, disabled
reverse_threshold_mV|6|/65/|1|VOUT - VIN of the reverse voltage comparator
reverse_limit_A|6|/0.32/|1|VOUT - VIN 150 mV
uvlo_rising_V|5|/2.65/2.95|1|
uvlo_hysteresis_mV|5|/65/|1|
fault_delay_ms|6|2/6/20|1|
tsd_C|6|/145/|1|
tj_max_C|4|-40//125|1|recommended operating junction temperature
tj_abs_max_C|4|-40//150|1|absolute maximum""",
 curves={**seen('p. 8 Figure 12','-40:39 -25:41 0:45 25:48 50:51.5 85:56','typical, VIN 5 V'),**seen('p. 8 Figure 12, the four curves at 25 C','3:62.5 3.3:59 5:48 5.5:47','typical, 25 C','rds_on_vs_vin','vin_V')},
 equations={'current_limit_setting':('ILIM (mA) = 30321/RLIM^1.055 typ, 28955/RLIM^1.075 min, 31033/RLIM^1.031 max, RLIM 10 to 210 in kohm','p. 10 current-limit threshold programming','20 kohm gives 1286 mA typ, as in the table')},
 ambiguities=[('figure','rds_on_mohm rds_on_vs_temperature rds_on_vs_vin','The table gives 65 mOhm typ and 90 max at 5 V and 25 C, Figure 12 about 48 mOhm at that point.','the table in rds_on_mohm, the figure in the curves')],
 parts={f'AP2265{n}{l}{p}':dict(pins=pins,pkg=k,what=('latching off' if l else 'constant current')+f' at overload, enabled by a {"low" if n=="2" else "high"} level',notes=[LOW] if n=='2' else [],rows=f'theta_ja_K_W|4|/{ja}/|1|{b}, JEDEC high-K board\ntheta_jc_K_W|4|/{jc}/|1|{b}'+('' if l else '\ntsd_hysteresis_C|6|/40/|1|'))
        for n in '23' for l in ('','A') for p,pins,k,ja,jc,b in (
         ('W6-7','IN GND EN FAULT ILIM OUT',dpk('SOT-23-6 (SOT26)',15,[2.9,1.6,1.45],rowgen.dual(6,2.5,.95,.9,.7),'0.950 1.600 0.700 0.900 3.400'),'120','35','SOT26'),
         ('FDZ-7','OUT ILIM FAULT EN GND IN',dpk('W-DFN2020-6 (Type A1)',15,[2,2,.8],rowgen.dual(6,1.65,.65,.45,.38,pad=(.7,1.5)),'0.65 0.38 1.50 0.45 0.70 2.10'),'95','25','W-DFN2020-6'))})

F['lcsc/C211404'] = dict(maker=DIO,family='Diodes AP22802, USB power switch',revision='DS36218 Rev. 4 - 3',summary='2.7 to 5.5 V, 2 A, 50 mOhm power switch with fixed current limit and output discharge, enabled by a {what} level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|2|-0.3//5.7|1|IN
iout_max_A|3|0//2|1|recommended output current
en_high_V|3|1.5//|1|
en_low_V|3|//0.5|1|
rds_on_mohm|3|/50/|1|VIN 5 V, 2 A, 25 C
rds_on_3V3_mohm|3|/60/|1|VIN 3.3 V, 2 A, 25 C
vin_at_V|3|/5/|1|input of rds_on_mohm
quiescent_uA|3|/50/|1|VIN 5 V, output open, 25 C
shutdown_uA|3|/0.1/1|1|VIN 5 V, output open, 25 C
current_limit_A|3|2.2/2.7/3.2|1|VIN 5 V, VOUT 4.5 V, 25 C
current_short_A|3|/1.1/|1|enabled into a short
limit_response_us|3|/0.7/|1|short circuit, VIN 5 V, no load
rise_time_us|3|1.0/2.1/3.5|1000|VIN 3.3 V, 4.7 uF, 10 ohm
turn_on_us|3|/1.7/|1000|delay, VIN 3.3 V, 4.7 uF, 10 ohm
discharge_ohm|3|/90/|1|VIN 5 V, disabled, 1 mA
reverse_leakage_uA|3|/0.01/1|1|at IN, VOUT 5 V, VIN 0 V, disabled
fault_delay_ms|3|2/6/13|1|
uvlo_rising_V|3|1.6/2.0/2.4|1|
uvlo_hysteresis_mV|3|/75/|1|
tsd_C|3|/140/|1|
tsd_hysteresis_C|3|/60/|1|
tj_abs_max_C|2|//150|1|absolute maximum
theta_ja_K_W|2|/180/|1|SOT25 on 1 x 1 inch FR-4 board with 2 oz copper
theta_jc_K_W|2|/50/|1|SOT25""",
 curves={**tab(3,'3.3:60 5:50','typical, 2 A, 25 C'),**seen('p. 9 figure RDS(ON) vs. temperature','-40:40 0:47 25:52 50:56 85:62','typical, VIN 5 V')},
 parts={f'AP22802{a}W5-7':dict(printed='AP22802',pkg=dsot25(13,1.4),pins='OUT GND FLG EN IN',what=w,notes=([LOW] if a=='B' else [])+[SOTM,'The sheet is marked not recommended for new design, use AP22811.']) for a,w in (('A','high'),('B','low'))})

# --- STMicroelectronics
F['lcsc/C135998'] = dict(maker='STMicroelectronics',family='ST STMPS21x1, USB power switch',revision='Doc ID 13793 Rev 6',summary='2.7 to 5.5 V, {what} level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|12|2.7/5.0/5.5|1|recommended operating conditions
vin_abs_max_V|12|//6.0|1|IN
en_high_V|15|2.0//|1|
en_low_V|15|//0.8|1|VIN 4.5 to 5.5 V; 0.4 V below 4.5 V
vin_at_V|13|/5.0/|1|input of rds_on_mohm|~
quiescent_uA|14|/40/60|1|VIN 5.5 V, no load, 25 C; 70 max to 125 C
shutdown_uA|14|/6.0/12|1|VIN 5.5 V, no load, 25 C; 15 max to 125 C
rise_time_us|13|0.05//2|1000|VIN 5 V, 1 uF, 10 ohm
turn_on_us|15|//5|1000|100 uF, 10 ohm
turn_off_us|15|//10|1000|100 uF, 10 ohm
reverse_leakage_uA|14|/0.5/2|1|output at 5.5 V, off, 25 C; 3 max at 125 C
fault_delay_ms|15|4/8/15|1|
uvlo_rising_V|15|2.0//2.5|1|
uvlo_hysteresis_mV|15|40/75/110|1|
tsd_C|15|//145|1|
tsd_hysteresis_C|15|/14/|1|
tj_max_C|12|-40//125|1|junction operating temperature""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.'),
 parts={f'STMPS21{n}1{p}TR':dict(pins=pins,pkg=k,what=('0.5' if n in '45' else '1')+f' A, {ron.split("/")[1]} mOhm power switch with fixed current limit, enabled by a '+('low' if n in '46' else 'high'),notes=[LOW] if n in '46' else [],
   rows=(f'iout_max_A|12|0//{500 if n in "45" else 1000}|0.001|recommended output current\n'
     f'current_limit_A|14|{"0.60/0.80/1.00" if n in "45" else "1.10/1.50/1.90"}|1|VIN 5.5 V, VOUT 5 V, 25 C\ncurrent_short_A|14|//{"0.9" if n in "45" else "1.8"}|1|VIN 5.5 V, enabled into a short\n'
     f'rds_on_mohm|13|{ron}|1|VIN 5 V, {"0.5" if n in "45" else "1"} A, 25 C\nrds_on_hot_mohm|13|//{hot}|1|VIN 5 V, -40 to 125 C|~\nrds_on_2V7_mohm|13|{low}|1|VIN 2.7 V, 25 C\ntheta_ja_K_W|12|/{ja}/|1|{name}, board not described'),
   curves={**seen(f'p. {20 if n in "45" else 26} Figure {21 if n in "45" else 46}, 25 C curve','2.7:145 3:137 3.3:130 4:121 4.5:114.5 5:111 5.5:108','typical, 25 C; package not named','rds_on_vs_vin','vin_V'),
           **seen(f'p. {20 if n in "45" else 26} Figure {22 if n in "45" else 47}, 5.0 V curve','-40:94 0:102.5 25:111 50:118 85:128 125:138','typical, VIN 5 V; package not named')},
   ambiguities=[('figure','rds_on_vs_vin rds_on_vs_temperature','The vertical axis of both resistance figures is labelled ICC (uA); their titles say RON.','read as mOhm, which agrees with the table of the SO-8 and MSOP8 types')]
     +([('figure','rds_on_mohm rds_on_vs_temperature rds_on_vs_vin','The table gives 90 mOhm typ and 110 max for SOT23-5L at 5 V and 25 C, the figures 111 mOhm, the typical value of the SO-8 and MSOP8 types.','the table in rds_on_mohm, the figures in the curves')] if p=='S' else []))
   for n in '4567' for p,name,pins,k,ron,hot,low,ja in (
     ('S','SOT23-5L','OUT GND FAULT EN IN',dict(name='SOT-23-5 (SOT23-5L)',body_mm=[2.9,1.625,1.45],lands_mm=rowgen.dual(5,2.3,.95,1.2,.6,left=3),numbers='3.50 1.10 0.60 0.95 1.20 2.30',loc='p. 29 footprint recommendations'),'/90/110','135','/120/160','191'),
     ('M','SO-8','GND IN IN EN FAULT OUT OUT OUT',dict(name='SOIC-8 (SO-8)',body_mm=[4.9,3.9,1.75],loc='p. 30 mechanical data'),'/110/125','140','/130/170','160'),
     ('T','MSOP8','GND IN IN EN FAULT OUT OUT OUT',dict(name='MSOP-8 (MSOP8)',body_mm=[3,3,1.1],loc='p. 32 mechanical data'),'/110/125','140','/130/170','220'))})

# --- Vishay
VISHAY = """channels_count|1|/1/|1|one switch|~
vin_abs_max_V|2|-0.3//6|1|IN, EN, OUT
iout_pulse_A|2|//6|1|1 ms, 10 % duty cycle, 25 C
vin_at_V|{s}|/5/|1|input of rds_on_mohm
quiescent_uA|{s}|/105/180|1|VIN 5 V, enabled
quiescent_1V2_uA|{s}|/10.5/17|1|VIN 1.2 V, enabled
shutdown_uA|{s}|//1|1|VIN 5 V, output open, -40 to 85 C
switch_leakage_uA|{s}|//1|1|VIN 5 V, output at ground, -40 to 85 C
reverse_leakage_uA|{s}|//10|1|VOUT 5 V, VIN 0 V, disabled, -40 to 85 C
en_high_V|{e}|1.8//|1|VIN 5 V; 0.9 V at 1.2 V
en_low_V|{e}|//0.8|1|VIN 5 V; 0.3 V at 1.2 V
turn_off_us|{e}|//0.001|1000|delay, 25 C
tj_max_C|2|-40//125|1|recommended operating junction temperature
tj_abs_max_C|2|-40//150|1|absolute maximum"""
DISV = 'discharge_ohm|{}|/217/280|1|disabled, 25 C'
TDFN4 = lambda page:dict(name='TDFN-4 (1.2 x 1.6 mm)',body_mm=[1.6,1.2,.6],lands_mm=[['1',-.25,.725,.3,.55],['2',.25,.725,.3,.55],['3',.25,-.725,.3,.55],['4',-.25,-.725,.3,.55],['5',0,0,.86,.5]],
                         numbers='0.86 0.50 0.30 0.55 0.20 2.0',loc=f'p. {page} recommended minimum pads')
TSOT6V = lambda page:dict(name='TSOT-23-6 (TSOT23-6)',body_mm=[2.95,1.65,1.1],loc=f'p. {page} package outline')
F['lcsc/C145277'] = dict(maker='Vishay',family='Vishay SiP32xxx, slew-rate controlled load switch',revision='S13-0971-Rev. F, 06-May-13',summary='1.1 to 5.5 V, 3.5 A, 44 mOhm N-channel load switch with slow rise and reverse blocking when off, {what}',
 rows=VISHAY.format(s=3,e=3)+"""
vin_V|2|1.1//5.5|1|recommended operating range
iout_max_A|2|//3.5|1|absolute maximum continuous current, 25 C
rds_on_mohm|3|/44/50|1|VIN 5 V, 0.1 A, 25 C
rds_on_1V2_mohm|3|/45/52|1|VIN 1.2 V, 0.1 A, 25 C
rds_on_tempco_ppm_C|3|/3300/|1|
rise_time_us|3|1.2/2.5/3.8|1000|VIN 3.6 V, 10 ohm, 25 C
turn_on_us|3|/1.8/|1000|delay, VIN 3.6 V, 10 ohm, 25 C
theta_ja_K_W|2|/170/|1|board with the recommended pads""",
 curves=tab(3,'1.2:45 1.8:42 2.5:42 3.6:42 4.3:42 5:44','typical, 0.1 A, 25 C'),figures=[fig(RT,6,1,25.026,42.519,'typical, VIN 5 V, 0.1 A','Figure 14')],
 gaps=dict(current_limit_A=NOLIM),
 parts={'SiP32408DNP-T1-GE4':dict(pkg=TDFN4(13),pad='GND',pins='IN GND EN OUT',what='without output discharge',gaps=dict(discharge_ohm=NODIS)),
        'SiP32409DNP-T1-GE4':dict(pkg=TDFN4(13),pad='GND',pins='IN GND EN OUT',what='with output discharge',rows=DISV.format(3))})
F['lcsc/C335619'] = dict(maker='Vishay',family='Vishay SiP32xxx, slew-rate controlled load switch',revision='S16-0319-Rev. B, 29-Feb-16',summary='1.1 to 5.5 V, 3 A, 46 mOhm N-channel load switch with slow rise and reverse blocking when off, {what}',
 rows=VISHAY.format(s=2,e=3)+"""
vin_V|2|1.1//5.5|1|recommended operating range
iout_max_A|2|//3|1|absolute maximum continuous current, 25 C
rds_on_mohm|2|/46/52|1|VIN 5 V, 0.1 A, 25 C
rds_on_1V2_mohm|2|/47/54|1|VIN 1.2 V, 0.1 A, 25 C
rds_on_tempco_ppm_C|2|/3570/|1|
rise_time_us|3|1.2/2.5/3.8|1000|VIN 3.6 V, 10 ohm, 25 C
turn_on_us|3|/1.8/|1000|delay, VIN 3.6 V, 10 ohm, 25 C
theta_ja_K_W|2|/150/|1|all leads soldered to the board""",
 curves=tab(2,'1.2:47 1.8:44 2.5:44 3.6:44 4.3:44 5:46','typical, 0.1 A, 25 C'),figures=[fig(RT,5,3,26.39,45.829,'typical, VIN 5 V, 0.1 A','Fig. 12')],
 gaps=dict(current_limit_A=NOLIM),
 ambiguities=[('document','reverse_leakage_uA','The features on p. 1 promise less than 2 uA of reverse leakage, the table on p. 2 has 10 uA max.','the table')],
 parts={'SiP32508DT-T1-GE3':dict(pkg=TSOT6V(10),pins='OUT OUT EN GND IN IN',what='without output discharge',gaps=dict(discharge_ohm=NODIS)),
        'SiP32509DT-T1-GE3':dict(pkg=TSOT6V(10),pins='OUT OUT EN GND IN IN',what='with output discharge',rows=DISV.format(3))})
F['lcsc/C145264'] = dict(maker='Vishay',family='Vishay SiP32xxx, slew-rate controlled load switch',revision='S17-0073-Rev. D, 23-Jan-17',summary='1.2 to 5.5 V, 3 A, 46 mOhm N-channel load switch with slow rise, output discharge and reverse blocking when off',
 rows=VISHAY.format(s=3,e=3)+"""
vin_V|2|1.2//5.5|1|recommended operating range
iout_max_A|2|//3|1|absolute maximum continuous current, 25 C
rds_on_mohm|3|/46/52|1|VIN 5 V, 0.1 A, 25 C
rds_on_1V8_mohm|3|/45/53|1|VIN 1.8 V, 0.1 A, 25 C
rds_on_tempco_ppm_C|3|/3570/|1|
rise_time_us|3|1.3/1.6/2.2|1000|VIN 3.3 V, 0.1 uF, 10 ohm, 10 to 90 %, 25 C|~
turn_on_us|3|/0.4/|1000|delay, VIN 3.3 V, 0.1 uF, 10 ohm, 25 C
discharge_ohm|3|/217/280|1|disabled, 25 C
theta_ja_K_W|2|/150/|1|all leads soldered to the board""",
 curves=tab(3,'1.8:45 2.5:44 3.6:44 4.3:44 5:46','typical, 0.1 A, 25 C'),figures=[fig(RT,7,1,28.082,48.231,'typical, VIN 5 V, 0.1 A','Fig. 13')],
 gaps=dict(current_limit_A=NOLIM),parts={'SiP32510DT-T1-GE3':dict(pkg=dict(name='TSOT-23-6 (TSOT23-6)',loc='p. 4 pin configuration; the sheet has no package outline'),pins='OUT OUT EN GND IN IN')})
F['lcsc/C141606'] = dict(maker='Vishay',family='Vishay SiP32xxx, slew-rate controlled load switch',revision='S17-1318-Rev. E, 21-Aug-17',summary='1.5 to 5.5 V, {what} P-channel load switch with nanoampere supply current and reverse blocking when off',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|2|1.5//5.5|1|recommended operating range
vin_abs_max_V|2|-0.3//6|1|IN, ON/OFF
iout_pulse_A|2|//3|1|1 ms, 10 % duty cycle, VIN 2.5 V and more
vin_at_V|3|/5/|1|input of rds_on_mohm
rds_on_tempco_ppm_C|3|/2800/|1|
quiescent_uA|3|/0.05/1000|0.001|VIN 5 V, on
quiescent_3V3_uA|3|/0.01/100|0.001|VIN 3.3 V, on
shutdown_uA|3|//1000|0.001|VIN 5 V, output open; 0.01 nA typ at 3.3 V
switch_leakage_uA|3|//1000|0.001|VIN 5 V, output at ground
reverse_leakage_uA|3|/130/1000|0.001|VOUT 5.5 V, VIN 0 V, off
en_high_V|3|1.8//|1|VIN 4.2 to 5.5 V; 1.5 V from 2.7 V, 1.3 V below
en_low_V|3|//0.6|1|VIN 2.7 V and more; 0.4 V from 1.8 V, 0.3 V below
rise_time_us|3|/140/180|1|VIN 5 V, 10 ohm, 25 C
turn_on_us|3|/20/40|1|delay, VIN 5 V, 10 ohm, 25 C
turn_off_us|3|/4/10|1|delay, VIN 5 V, 10 ohm, 25 C
tj_abs_max_C|2|-40//125|1|absolute maximum""",
 gaps=dict(current_limit_A=NOLIM,discharge_ohm='The data sheet describes no output discharge.'),
 parts={'SiP32431DR3-T1GE3':dict(pkg=dict(name='SC-70-6 (SC70-6)',body_mm=[2.1,1.25,1.1],loc='p. 11 package dimensions'),pins='OUT GND ON/OFF IN GND NC',what='1.2 A, 147 mOhm',
          rows='iout_max_A|2|//1.2|1|absolute maximum continuous current\nrds_on_mohm|3|/147/230|1|VIN 5 V, 0.5 A, 25 C\nrds_on_1V8_mohm|3|/275/480|1|VIN 1.8 V, 0.5 A, 25 C\ntheta_ja_K_W|2|/220/|1|all leads soldered to the board',
          curves=tab(3,'1.5:395 1.8:275 3:178 4.2:155 5:147','typical, 0.5 A, 25 C'),figures=[fig(RT,5,2,24.993,147.25,'typical, VIN 5 V, 0.5 A','Fig. 11')]),
        'SiP32431DNP3-T1GE4':dict(pkg=TDFN4(12),pad='GND',pins='OUT GND IN ON/OFF',what='1.4 A, 105 mOhm',
          rows='iout_max_A|2|//1.4|1|absolute maximum continuous current\nrds_on_mohm|3|/105/230|1|VIN 5 V, 0.5 A, 25 C\nrds_on_1V8_mohm|3|/230/480|1|VIN 1.8 V, 0.5 A, 25 C\ntheta_ja_K_W|2|/170/|1|board with the recommended pads',
          curves=tab(3,'1.5:350 1.8:230 3:135 4.2:110 5:105','typical, 0.5 A, 25 C'),figures=[fig(RT,5,4,99.797,117.67,'typical, VIN 5 V, 0.5 A','Fig. 12')])})

# --- Microchip (Micrel)
def mic2026(rds,rds3,limit,short,rise,uvlo,off,abs_out):
    return f"""channels_count|2|/2/|1|two switches|~
vin_V|3|2.7//5.5|1|operating ratings
vin_abs_max_V|3|-0.3//6|1|supply voltage
iout_max_A|1|500//|0.001|minimum continuous current of each switch
en_high_V|3|//2.4|1|threshold, low to high
en_low_V|3|0.8//|1|threshold, high to low
rds_on_mohm|3|{rds}|1|VIN 5 V, 0.5 A, 25 C, one switch
rds_on_3V3_mohm|3|{rds3}|1|VIN 3.3 V, 0.5 A, 25 C, one switch
vin_at_V|3|/5/|1|input of rds_on_mohm|~
quiescent_uA|3|/100/160|1|VIN 5 V, both switches on, output open
{off}
current_limit_A|3|{limit}|1|load ramped up, one switch
current_short_A|3|{short}|1|enabled into a short, one switch
limit_response_us|3|/20/|1|short applied to an enabled switch
rise_time_us|3|{rise}|1000|10 ohm, 1 uF
turn_on_us|3|/1.3/5|1000|delay, 10 ohm, 1 uF
turn_off_us|3|/35/100|1|delay, 10 ohm, 1 uF
fault_delay_ms|4|{uvlo[0]}|1|from the short circuit to the flag
uvlo_rising_V|{uvlo[2]}|{uvlo[1]}|1|
tsd_C|4|/140/|1|each switch, junction temperature rising
tsd_falling_C|4|/120/|1|each switch
theta_ja_K_W|3|/160/|1|SOIC"""
SO8M = lambda page:dict(name='SOIC-8 (M)',body_mm=[4.93,3.94,1.73],loc=f'p. {page} package drawing, nominal length and width')
MICP = 'ENA FLGA FLGB ENB OUTB GND IN OUTA'
MICGAP = dict(tj_max_C='The sheet says "internally limited"; each switch is shut down at 140 C.',discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA='The features say that no reverse current flows; the table has no value.')
F['lcsc/C148072'] = dict(maker='Microchip Technology (Micrel)',family='Micrel MIC20xx, USB power switch',revision='M9999-060410-B',summary='two 2.7 to 5.5 V, 0.5 A, 90 mOhm power switches with fixed current limit, {what}',
 rows=mic2026('/90/140','/100/170','0.65/1.0/1.25','0.5/0.9/1.25','0.5/1.15/4.9',('1.5/3/7','2.2/2.4/2.7',4),'','')+'\nuvlo_falling_V|4|2.0/2.15/2.5|1|\nambient_max_C|3|//85|1|ambient temperature, from -40 C|~',
 curves={**seen('p. 6 figure On-Resistance vs. Temperature','-40:80 0:92.5 25:101 85:122','typical, VIN 5 V, 0.5 A'),**seen('p. 6 figure On-Resistance vs. Input Voltage, +25 C curve','2.7:126 3:120 3.5:109 4:102 4.5:100 5.5:99','typical, 0.5 A, 25 C','rds_on_vs_vin','vin_V')},
 gaps=MICGAP,ambiguities=[('figure','rds_on_mohm rds_on_vs_vin rds_on_vs_temperature','The table gives 90 mOhm typ at 5 V and 100 mOhm at 3.3 V, 25 C; the figures 100 and 113 mOhm.','the table in rds_on_mohm, the figures in the curves')],
 parts={f'MIC20{m}-{e}YM':dict(printed=f'MIC20{m}-{e}YM',pkg=SO8M(15),pins=MICP,notes=[LOW] if e=='2' else [],what=('restarting' if m=='26' else 'latching off')+f' after thermal shutdown, enabled by a {"high" if e=="1" else "low"} level',
        rows='shutdown_uA|3|/0.75/5|1|both switches off, output open' if e=='1' else 'shutdown_uA|3|/9.5/20|1|both switches off, output open') for m in ('26','76') for e in '12'})
F['lcsc/C627741'] = dict(maker='Microchip Technology (Micrel)',family='Micrel MIC20xx, USB power switch',revision='M9999-072309-B',summary='two 2.7 to 5.5 V, 0.5 A, 100 mOhm power switches with fixed current limit, {what}',
 rows=mic2026('/100/140','/90/170','/1.0/1.25','0.5/0.7/1.25','0.5/1.5/4.9',('1.5/3.5/7','2.2/2.45/2.7',3),'','').replace('turn_off_us|3|/35/100','turn_off_us|3|/32/100')+'\nuvlo_falling_V|3|2.0/2.25/2.5|1|\nambient_max_C|3|//85|1|ambient temperature, from -40 C|~',
 curves={**seen('p. 6 figure RDS_ON vs. Temperature, 5 V curve','-40:89 -20:90 0:94 25:101 40:107.5 60:114.5 85:118.5','typical, VIN 5 V'),**seen('p. 6 figure RDS_ON vs. VIN, 25 C curve','2.7:94 3:92 4:95.5 4.5:99 5:102.5 5.5:102','typical, 25 C','rds_on_vs_vin','vin_V')},
 gaps=MICGAP,
 parts={f'MIC20{m}A-{e}YM':dict(printed=f'MIC20{m}A-{e}YM',pkg=SO8M(16),pins=MICP,notes=[LOW] if e=='2' else [],what=('restarting' if m=='26' else 'latching off')+f' after thermal shutdown, enabled by a {"high" if e=="1" else "low"} level',
        rows=f'shutdown_uA|3|/0.75/{"5" if e=="1" else "20"}|1|both switches off, output open') for m in ('26','76') for e in '12'})

# --- Analog Devices, the copy kept by LCSC
F['lcsc/C514442'] = dict(maker='Analog Devices (Linear Technology)',family='Linear LTC4412, ideal diode controller',revision='4412fb',summary='2.5 to 28 V ideal diode controller for an external P-channel transistor{what}',
 rows="""channels_count|2|/1/|1|one switch|~
vin_V|3|2.5//28|1|VIN and/or SENSE
vin_abs_max_V|2|-14//36|1|VIN, SENSE
quiescent_uA|3|/11/19|1|VIN and SENSE together, VIN 3.6 V, forward regulation, over temperature
quiescent_28V_uA|3|/15/26|1|VIN and SENSE together, VIN 28 V, forward regulation, over temperature
shutdown_uA|3|/7/13|1|VIN 3.6 V, SENSE at ground, CTL at 1 V
reverse_leakage_uA|3|-3/0/1|1|VIN and SENSE pins, 28 V at one and 0 V at the other|~
forward_regulation_mV|3|10/20/32|1|VIN - SENSE the gate is regulated to
reverse_threshold_mV|3|10/20/32|1|SENSE - VIN that turns the gate off
gate_clamp_V|3|6.3/7/7.7|1|VIN - GATE, VIN 12 V, 1 uA
gate_sink_mA|3|25/50/85|0.001|forward regulation, pulls the gate low
gate_source_mA|3|1/2.5/5|0.001|forward regulation, magnitude|~
turn_on_us|3|/110/175|1|gate past -3 V, 1 nF
turn_off_us|3|/13/22|1|gate past -1.5 V, 1 nF
en_high_V|3|0.9//|1|CTL; a high level turns the switch off|~
en_low_V|3|//0.35|1|CTL|~
tj_abs_max_C|2|//150|1|
theta_ja_K_W|2|/230/|1|TSOT-23|~""",gaps={**CONTROLLER,**CONTROLLER_P},
 notes=['CTL works inverted to an enable: a high level turns the external switch off.'],
 parts={f'LTC4412{g}S6#TRPBF':dict(pkg=dict(name='TSOT-23-6 (S6)',body_mm=[2.9,1.625,1],lands_mm=rowgen.dual(6,2.62,.95,1.22,.62),numbers='0.62 0.95 3.85 2.62 1.22',loc='p. 14 recommended solder pad layout'),
        pins='VIN GND CTL STAT GATE SENSE',what=w,rows=f'tj_max_C|2|{lo}//{hi}|1|operating temperature range of the grade') for g,w,lo,hi in (('E','','-40','85'),('I','','-40','85'),('H',', to 150 C','-40','150'),('MP',', -55 to 150 C','-55','150'))})

RTS = {'TSOT-23-5':dict(name='SOT-23-5 (TSOT-23-5)',body_mm=[2.9,1.6,1],loc='p. 17 outline, middle of the limits, height the upper one'),'FC':dict(name='SOT-23-5 (TSOT-23-5 FC)',body_mm=[2.9,1.6,1],loc='p. 18 outline, middle of the limits, height the upper one'),
       'SOT-23-3':dict(name='SOT-23 (SOT-23-3)',body_mm=[2.9,1.6,1.295],loc='p. 19 outline, middle of the limits, height the upper one')}
F['lcsc/C3235509'] = dict(maker='Richtek Technology',family='Richtek RT9742, USB power switch',revision='DS9742-10',summary='2.7 to 6 V, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|5|2.7//6|1|recommended operating conditions
vin_abs_max_V|5|//7|1|supply input voltage
vin_at_V|5|/5/|1|input of rds_on_mohm|~
quiescent_uA|5|/30/40|1|VIN 5 V, output open, 25 C
shutdown_uA|5|/0.1/1|1|VIN 5 V, no load, disabled, 25 C
reverse_leakage_uA|6|//1|1|VOUT 5 V, VIN 0 V, 25 C
reverse_threshold_mV|6|/200/|1|VOUT - VIN of the reverse voltage protection
rise_time_us|6|/1.5/|1000|10 to 90 %, VIN 5 V, 0.1 uF, 25 C
turn_on_us|6|/2.1/|1000|from the enable to 90 %, VIN 5 V, 25 C
uvlo_rising_V|6|//2.4|1|
uvlo_hysteresis_mV|6|/0.1/|1000|
tsd_C|6|/140/|1|
tsd_hysteresis_C|6|/20/|1|
tj_max_C|5|-40//125|1|recommended operating junction temperature""",
 parts={m:dict(pkg=RTS[k],pins='VIN VOUT GND' if k=='SOT-23-3' else 'VOUT GND FLG EN VIN',
   what=f'{a} A, {r} mOhm N-channel power switch with fixed current limit and reverse blocking'+(', always on, without output discharge' if k=='SOT-23-3' else f', fault output and output discharge, enabled by a {en} level'),
   rows=f'iout_max_A|2|//{a}|1|current in the ordering table\nrds_on_mohm|5|/{r}/|1|VIN 5 V, 25 C\ncurrent_limit_A|6|{lim}|1|VIN 5 V, VOUT 1 V, 25 C\ntrip_current_A|5|{trip}|1|VIN 5 V, slow current ramp, 25 C\ntheta_ja_K_W|5|/{th}/|1|JEDEC 51-7 four-layer board'
        +('' if k=='SOT-23-3' else '\nen_high_V|6|1.5//|1|VIN 2.7 to 6 V\nen_low_V|6|//0.75|1|VIN 2.7 to 6 V\nfault_delay_ms|6|/10/|1|from the fault to FLG\ndischarge_ohm|6|/100/|1|disabled'),
   notes=[LOW] if en=='low' else [],
   curves={} if k=='SOT-23-3' else {**seen('p. 8 On Resistance vs. Temperature',t,f'typical, VIN 5 V, {k if k!="FC" else "TSOT-23-5 (FC)"}'),**seen('p. 8 On Resistance vs. Input Voltage',v,'typical, 25 C','rds_on_vs_vin','vin_V')},
   ambiguities=[] if k!='TSOT-23-5' else [('figure','rds_on_mohm rds_on_vs_temperature rds_on_vs_vin','The table gives 70 mOhm typ at 5 V and 25 C, the two figures on p. 8 about 64 mOhm.','the table in rds_on_mohm, the figures in the curves')],
   gaps=dict(rds_on_vs_vin='the figures are of the TSOT-23-5 packages',rds_on_vs_temperature='the figures are of the TSOT-23-5 packages',discharge_ohm='This version has no output discharge (p. 2).') if k=='SOT-23-3' else {})
  for m,k,a,r,lim,trip,th,en in (('RT9742GGJ5','TSOT-23-5','1',70,'1/1.1/1.2','1.05/1.4/1.5',203,'high'),('RT9742HGJ5','TSOT-23-5','1',70,'1/1.1/1.2','1.05/1.4/1.5',203,'low'),
   ('RT9742EGJ5','TSOT-23-5','1.5',70,'1.5/1.65/1.8','1.55/2.1/2.25',203,'high'),('RT9742CGJ5','TSOT-23-5','2',70,'2/2.2/2.4','2.05/2.8/3',203,'high'),
   ('RT9742CGJ5F','FC','2',55,'2/2.2/2.4','2.05/2.8/3',126.5,'high'),('RT9742AGJ5F','FC','3',55,'3/3.3/3.6','3.05/4.2/4.5',126.5,'high'),
   ('RT9742SNGV','SOT-23-3','0.5',70,'0.6/0.7/0.8','0.65/0.89/1',243.3,''),('RT9742LNGV','SOT-23-3','1',70,'1/1.1/1.2','1.05/1.4/1.5',243.3,''))
  for t,v in (('-40:45.5 0:52 25:56.5 50:61.5 75:66.5 100:72.5 125:78','2.7:100 3:85.5 3.5:71.5 4:64.5 4.5:60 5:57 5.5:54.5') if k=='FC' else ('-40:48 0:58 25:65 50:72 75:80 100:88.5 125:96.5','2.7:108 3:92.5 3.5:79.5 4:72 4.5:67 5:64 5.5:61.5'),)})

F['lcsc/C212302'] = dict(maker=DIO,family='Diodes AP255x, USB power switch',revision='DS35404 Rev. 10 - 2',summary='2.7 to 5.5 V, 2.1 A, {what} level',
 rows="""channels_count|2|/1/|1|one switch|~
vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|IN, OUT, FAULT, ILIM, EN
iout_max_A|4|0//2.1|1|recommended, -40 to 85 C ambient
en_high_V|4|2.0//|1|
en_low_V|4|//0.8|1|
vin_at_V|5|/5.0/|1|input of rds_on_mohm|~
quiescent_uA|5|/100/140|1|VIN 5.5 V, output open, RLIM 20 kohm, 25 C
shutdown_uA|5|/0.1/1|1|VIN 5.5 V, output open, 25 C
current_limit_A|5|1180/1251/1326|0.001|RLIM 20 kohm, output 0.5 V low, 25 C
current_limit_10k_A|5|2200/2365/2542|0.001|RLIM 10 kohm, output 0.5 V low, -40 to 85 C ambient
current_limit_210k_A|5|121/142/162|0.001|RLIM 210 kohm, output 0.5 V low
current_short_A|5|/1380/|0.001|output at ground, RLIM 20 kohm
limit_response_us|5|/2/|1|short circuit
rise_time_us|5|/1.1/1.5|1000|VIN 5.5 V, 1 uF, 100 ohm
rise_time_2V7_us|5|/0.7/1|1000|VIN 2.7 V, 1 uF, 100 ohm
turn_on_us|5|//3|1000|1 uF, 100 ohm
turn_off_us|5|//1|1000|1 uF, 100 ohm
discharge_ohm|5|/600/|1|VIN 5 V, disabled, 1 mA
reverse_leakage_uA|5|/0.01/1|1|at IN, VOUT 5.5 V, VIN 0 V, disabled
reverse_threshold_mV|6|95/135/190|1|VOUT - VIN of the reverse voltage comparator
reverse_limit_A|6|/0.72/|1|VOUT - VIN 200 mV
uvlo_rising_V|5|/2.4/2.65|1|
uvlo_hysteresis_mV|5|/25/|1|
fault_delay_ms|6|5/7.5/10|1|overcurrent
tsd_C|6|/160/|1|140 C under current limit
tsd_hysteresis_C|6|/20/|1|
tj_max_C|4|-40//125|1|recommended operating junction temperature
tj_abs_max_C|4|-40//150|1|absolute maximum""",
 gaps=dict(rds_on_vs_vin='The sheet gives the resistance at 5 V only.'),
 equations={'current_limit_setting':('ILIM (A) = 19.94/RLIM^0.925 typ, 20.26/RLIM^0.956 min, 20.08/RLIM^0.904 max, RLIM 10 to 210 in kohm','p. 10 current-limit threshold programming','20 kohm gives 1.248 A typ, the table has 1.251 A; the sheet prints the unit mA, which the constants do not give')},
 parts={f'AP255{n}{l}{k}-7':dict(pkg=pk,pins=pn,notes=[LOW] if n==2 else [],
   what=f'{ro} mOhm power switch with adjustable current limit, {"latched off" if l else "constant current"} at overcurrent, enabled by a {"low" if n==2 else "high"}',
   rows=f'rds_on_mohm|5|/{ro}/{mx}|1|VIN 5 V, 25 C\nrds_on_hot_mohm|5|//{ho}|1|VIN 5 V, -40 to 85 C ambient\ntheta_ja_K_W|4|/{ja}/|1|JEDEC 2s2p board\ntheta_jc_K_W|4|/{jc}/|1|JEDEC 2s2p board',curves=seen('p. 8 Figure 13',cv,'typical'))
  for n,l,k in ((2,'','W6'),(3,'','W6'),(2,'A','W6'),(3,'A','W6'),(3,'','FDC'))
  for pk,pn,ro,mx,ho,ja,jc,cv in ((dpk('SOT-23-6 (SOT26)',15,[3,1.6,1.4],rowgen.dual(6,2.4,.95,.8,.55),'0.55 0.80 2.40 0.95 3.20 1.60'),'IN GND EN FAULT ILIM OUT',70,95,135,160,55,'-40:55 0:64 25:71 85:85') if k=='W6' else
    (dpk('DFN-6 (U-DFN2020-6)',15,[2,2,.63],rowgen.dual(6,1.875,.65,.525,.35,pad=(1.01,1.7)),'0.650 0.350 1.650 1.700 0.525 1.010 2.400'),'OUT ILIM FAULT EN GND IN EP',80,105,150,120,34,'-40:64 25:74 85:84'),)})

MAXID = dict(discharge_ohm='The data sheet describes no output discharge.',rise_time_us='The table gives the enable time and no rise time.')
MAXPKG = lambda page:dict(name='SOT-23-5 (5 SOT23, U5)',loc=f'p. {page} package information',nolands='the sheet refers to land pattern 90-0174')
F['lcsc/C2649430'] = dict(maker='Analog Devices (Maxim Integrated)',family='Maxim MAX40200, ideal diode',revision='19-8728; Rev 2',summary='1.5 to 5.5 V, 1 A ideal diode with enable and reverse blocking',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|2|1.5//5.5|1|supply voltage range
vin_abs_max_V|2|-0.3//6|1|any pin
iout_max_A|2|//1.0|1|absolute maximum continuous current of the SOT-23 package|~
rds_on_mohm|2|/97/175|2|forward voltage of the SOT part over 500 mA, VDD 3.3 V, typ at 25 C, max -40 to 125 C
vin_at_V|2|/3.3/|1|input of rds_on_mohm|~
drop_200mA_mV|2|/46/90|1|VDD 3.3 V, 200 mA
drop_500mA_mV|2|/97/175|1|VDD 3.3 V, 500 mA
drop_1A_mV|2|/197/350|1|VDD 3.3 V, 1 A pulse
quiescent_uA|2|/7/18|1|enabled, no load
shutdown_uA|2|/0.7/2.5|1|disabled, no load
reverse_leakage_uA|2|-2.5/0.55/5.5|1|out of VDD at 0 V, VOUT 5.5 V; the sheet counts the current into VDD, -5.5 to 2.5
turn_on_threshold_mV|2|/18/40|1|VDD - VOUT, 1 mA
en_high_V|3|1.2//|1|
en_low_V|3|//0.6|1|
turn_on_us|3|/65/|1|enable time, 33 ohm, 4.7 uF
turn_off_us|3|/1.6/|1000|disable time from 100 mA, 33 ohm, 4.7 uF
tsd_C|3|/154/|1|
tsd_hysteresis_C|3|/10/|1|
tj_abs_max_C|2|//150|1|absolute maximum
theta_ja_K_W|2|/255.90/|1|SOT-23, multi-layer board|~
theta_jc_K_W|2|/81/|1|SOT-23|~""",
 gaps=dict(current_limit_A='The data sheet describes no current limit; the part protects itself by temperature.',**MAXID),
 curves={**seen('p. 5 toc03d, forward voltage at 500 mA over 500 mA','-40:154 25:194 85:234 125:258','typical, VDD 3.3 V, 500 mA'),**seen('p. 4 toc03b, p. 5 toc03d and toc03f, forward voltage at 500 mA over 500 mA','1.5:374 3.3:194 5.5:178','typical, 500 mA, 25 C','rds_on_vs_vin','vin_V'),
         **seen('p. 5 toc03d','0:17 0.25:53 0.5:97 0.75:152 1:208','typical, VDD 3.3 V, 25 C, SOT-23','drop_vs_current','iout_A','drop_mV')},
 notes=['The part regulates about 17 mV at small currents, so the drop is not proportional to the current: use drop_vs_current.'],
 parts={'MAX40200AUK+':dict(pkg=MAXPKG(13),pins='VDD GND EN NC OUT')})
F['lcsc/C2653639'] = dict(maker='Analog Devices (Maxim Integrated)',family='Maxim MAX40203, ideal diode',revision='19-100354; Rev 3',summary='1.2 to 5.5 V, 1 A ideal diode with 300 nA supply current, enable and reverse blocking',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|1.2//5.5|1|supply voltage
vin_abs_max_V|2|-0.3//6|1|any pin
iout_max_A|2|//1|1|absolute maximum continuous current of the SOT-23 package|~
rds_on_mohm|5|/100/200|2|forward voltage of the SOT23 part over 500 mA, VDD 3.6 V, typ at 25 C, max -40 to 125 C
vin_at_V|5|/3.6/|1|input of rds_on_mohm|~
drop_200mA_mV|5|/41/90|1|VDD 3.6 V, 200 mA
drop_500mA_mV|5|/100/200|1|VDD 3.6 V, 500 mA
drop_1A_mV|5|/230/500|1|VDD 3.6 V, 1 A pulse
quiescent_uA|5|/300/500|0.001|enabled, no load, 25 C
shutdown_uA|5|/130/600|0.001|VEN 0 V, VOUT 0 V, -40 to 85 C
reverse_leakage_uA|5|/15/100|0.001|at VDD, VOUT 5 V, 25 C
en_high_V|6|1.25//|1|
en_low_V|6|//0.4|1|
turn_on_us|6|/320/|1|enable time to 90 % of the current
turn_off_us|6|/80/|1|disable time from 100 mA to 1 mA
tsd_C|5|/163/|1|
tsd_hysteresis_C|5|/14/|1|
tj_abs_max_C|2|//150|1|absolute maximum
current_short_A|1|/2/|1|limit at a short circuit or a fast power-up
theta_ja_K_W|3|/255.90/|1|SOT23, four-layer board
theta_jc_K_W|3|/81/|1|SOT23""",
 gaps=MAXID,
 curves={**seen('p. 8 toc08a, forward voltage at 500 mA over 500 mA','-40:162 25:200 85:244 125:266','typical, VDD 3.6 V, 500 mA'),**seen('p. 5 table, forward voltage at 200 mA over 200 mA','1.5:345 3.6:205','typical, 200 mA, 25 C','rds_on_vs_vin','vin_V'),
         **seen('p. 8 toc08a','0:14 0.2:42 0.4:80 0.6:121 0.8:167 1:215','typical, VDD 3.6 V, 25 C, SOT23','drop_vs_current','iout_A','drop_mV')},
 notes=['The part regulates about 14 mV at small currents, so the drop is not proportional to the current: use drop_vs_current.'],
 parts={'MAX40203AUK+':dict(pkg=MAXPKG(3),pins='VDD GND EN NC OUT',printed='MAX40203AUK+T')})


F['onsemi/ncp380'] = dict(maker='onsemi',family='onsemi NCP380, USB power switch',revision='August, 2021 - Rev. 19',summary='2.5 to 5.5 V, {what} level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.5//5.5|1|operating conditions
vin_abs_max_V|3|-0.3//+7.0|1|IN, OUT, EN, ILIM, FLAG; -7 to 7 V from IN to OUT|~
en_high_V|4|1.2//|1|
en_low_V|4|//0.4|1|
vin_at_V|4|/5/|1|input of rds_on_mohm|~
shutdown_uA|4|/1.0/2.1|1|VIN 5 V, no load, off
reverse_leakage_uA|4|//1.0|1|VOUT 5 V, VIN 0 V, 25 C
reverse_threshold_mV|4|/100/|1|VOUT - VIN of the reverse voltage comparator
limit_response_us|4|/2.0/|1|short circuit, VIN 5 V
rise_time_us|4|0.3/1.0/1.5|1000|VIN 5 V, 1 uF, 100 ohm
rise_time_2V5_us|4|0.2/0.65/1.0|1000|VIN 2.5 V, 1 uF, 100 ohm
turn_on_us|4|2.0/3.0/4.0|1000|1 uF, 100 ohm
turn_off_us|4|1.0//3.0|1000|1 uF, 100 ohm
uvlo_rising_V|4|2.0/2.3/2.4|1|
fault_delay_ms|5|6.0/8.0/12|1|from the overcurrent to FLAG
tsd_C|5|/140/|1|regulation from 125 C in overcurrent
tj_max_C|3|-40/25/+125|1|operating junction temperature|~""",
 gaps=dict(rds_on_vs_vin='The table has the typical value at 5 V and only a maximum for 2.5 to 5.5 V.',discharge_ohm='The data sheet describes no output discharge.'),
 parts={m:dict(pkg=dict(S5=dpk('SOT-23-5 (TSOP-5, case 483)',23,[3,1.5,1.1],rowgen.dual(5,2.4,.95,1,.7,left=3),''),S6=dpk('SOT-23-6 (TSOP-6, case 318G)',21,[3,1.5,1.1],rowgen.dual(6,2.25,.95,.95,.6),''),
     U6=dpk('DFN-6 (UDFN6 2 x 2 mm, case 517AB)',24,[2,2,.55],rowgen.dual(6,1.83,.65,.47,.4,pad=(.95,1.7)),'1.70 0.95 2.30 0.47 0.65 0.40'))[k],
   pins=dict(S5='OUT GND FLAG EN IN',S6='IN GND EN FLAG ILIM OUT',U6='OUT ILIM FLAG EN GND IN EP')[k] if a else ('OUT GND FLAG EN IN' if k=='S5' else 'OUT NC FLAG EN GND IN EP'),
   what=f'{io} A, {ro} mOhm P-channel power switch with '+('adjustable current limit' if a else f'fixed {lim[1]} A current limit')+f' and reverse voltage protection, enabled by a {en}',notes=[LOW] if en=='low' else [],
   rows=f'iout_max_A|3|//{io}|1|maximum DC current of the package\nrds_on_mohm|4|/{ro}/{mx}|1|VIN 5 V, typ at 25 C, max -40 to 125 C\nrds_on_2V5_mohm|4|//{m2}|1|2.5 to 5.5 V, -40 to 125 C\nquiescent_uA|4|//{iq}|1|VIN 5 V, enabled; maximum, the sheet gives no typical value\ncurrent_limit_A|4|{lim[0]}|1|VIN 5 V, {"RILIM 20 kohm" if a else "fixed version"}\ntheta_ja_K_W|3|/{th}/|1|two-layer 2 x 2 inch board, 2 oz copper'+('\ncurrent_limit_40k_A|4|0.595/0.700/0.805|1|VIN 5 V, RILIM 40 kohm' if a else ''),
   curves=seen('p. 14 Figure 21' if k=='U6' else 'p. 14 Figure 20','-40:43.5 0:52.5 25:57.5 50:64 85:72 125:81.5' if k=='U6' else '-40:56.5 0:66 25:71 50:77.5 85:85 125:94.5','typical'),
   ambiguities=[('figure','rds_on_mohm rds_on_vs_temperature','The typical curve of p. 14 Figure 21 reaches 81.5 mohm at 125 C, above the 75 mohm that the table (p. 4) prints as the maximum from -40 to 125 C.','Both as printed.')] if k=='U6' else [],
   equations={'current_limit_setting':('RLIM (kohm) = -5.2959*ILIM^5 + 45.256*ILIM^4 - 155.25*ILIM^3 + 274.39*ILIM^2 - 267.6*ILIM + 134.21, ILIM typical in A, 0.5 to 2.1 A','p. 17 eq. 5; range p. 1','1.2 A gives 20.6 kohm, the table has 1.20 A at 20 kohm')} if a else {})
  for m,k,a,en,lim in (('NCP380LSNAJAAT1G','S6',1,'low',('1.02/1.20/1.38','')),('NCP380HSNAJAAT1G','S6',1,'high',('1.02/1.20/1.38','')),('NCP380HMUAJAATBG','U6',1,'high',('1.02/1.20/1.38','')),
    ('NCP380LSN05AAT1G','S5',0,'low',('0.5/0.58/0.65','0.5')),('NCP380LSN10AAT1G','S5',0,'low',('1.0/1.15/1.3','1')),('NCP380HSN10AAT1G','S5',0,'high',('1.0/1.15/1.3','1')),('NCP380HMU20AATBG','U6',0,'high',('2.0/2.25/2.5','2')))
  for ro,mx,m2,th,io in ((55,75,110,120,'2.1') if k=='U6' else (70,95,135,305 if k=='S5' else 280,'1.0'),)
  for iq in ({'0.5':70,'1':80,'2':90}.get(lim[1],90),)})


F['onsemi/ncp334'] = dict(maker='onsemi',family='onsemi NCP334/NCP335, load switch',revision='November, 2021 - Rev. 3',summary='1.2 to 5.5 V, 2 A, 47 mOhm P-channel load switch {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|1.2//5.5|1|operating conditions
vin_abs_max_V|3|//7.0|1|IN, OUT, EN; the lower limit is printed as 0.3 V|~
iout_max_A|3|//2|1|maximum DC current|~
rds_on_mohm|4|/47/52|1|VIN 3.3 V, 200 mA, 25 C
vin_at_V|4|/3.3/|1|input of rds_on_mohm|~
rds_on_5V5_mohm|4|/38/40|1|VIN 5.5 V, 200 mA, 25 C
rds_on_1V8_mohm|4|/76/87|1|VIN 1.8 V, 200 mA, 25 C; 100 max over temperature
rds_on_1V2_mohm|4|/211/420|1|VIN 1.2 V, 200 mA, 25 C
quiescent_uA|4|//1|1|VIN 3.3 V, enabled, no load|~
shutdown_uA|4|//1|1|VIN 3.3 V, disabled, no load|~
en_high_V|4|0.9//|1|
en_low_V|4|//0.5|1|
rise_time_us|4|/71/|1|VIN 3.6 V, 1 uF, 25 ohm
turn_on_us|4|/116/|1|enable and rise time, VIN 3.6 V, 1 uF, 25 ohm
tj_abs_max_C|3|-40//125|1|maximum junction temperature|~
theta_ja_K_W|3|/100/|1|WLCSP; depends on the board""",
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=NORCB),
 curves={**tab(4,'1.2:211 1.8:76 3.3:47 4.2:42 5.5:38','typical, 200 mA, 25 C'),**seen('p. 5 Figure 6','-40:36.3 0:43.5 25:47.5 50:50.5 75:54 100:57 125:60','typical, VIN 3.3 V, 100 mA')},
 parts={f'NCP33{n}FCT2G':dict(pkg=dict(name='WLCSP-4 (0.96 x 0.96 mm, case 567FG)',body_mm=[.96,.96,.664],lands_mm=[['A1',-.25,-.25,.25,.25],['A2',.25,-.25,.25,.25],['B1',-.25,.25,.25,.25],['B2',.25,.25,.25,.25]],loc='p. 10 mounting footprint, round lands of 0.25 mm'),
   pins='A1=OUT A2=IN B1=GND B2=EN',what=w,**x) for n,w,x in ((4,'without output discharge',dict(gaps=dict(discharge_ohm=NODIS))),(5,'with output discharge',dict(rows='discharge_ohm|4|/65/110|1|VIN 3.3 V, disabled')))})
F['onsemi/ncp339'] = dict(maker='onsemi',family='onsemi NCP339, load switch',revision='June, 2024 - Rev. 3',summary='1.2 to 5.5 V, 3 A, 19 mOhm P-channel load switch with reverse blocking and output discharge',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|1.2//5.5|1|operating conditions
vin_abs_max_V|3|-0.3//+7.0|1|IN, OUT, EN; -7 to 7 V from IN to OUT|~
iout_max_A|3|//3|1|maximum DC current|~
rds_on_mohm|4|/19/|1|VIN 4.5 V, 200 mA, 25 C
vin_at_V|4|/4.5/|1|input of rds_on_mohm|~
rds_on_hot_mohm|4|//30|1|VIN 4.5 V, 200 mA, TJ 125 C
rds_on_1V8_mohm|4|/37/|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|4|/1.0/1.5|1|VIN 4.2 V, enabled, no load
shutdown_uA|4|/0.35/0.6|1|VIN 4.2 V, disabled, no load
reverse_leakage_uA|4|/16/200|0.001|VOUT 4.2 V, VIN at ground
reverse_threshold_mV|4|/40/|1|VOUT - VIN of the reverse comparator
en_high_V|4|1.2//|1|
en_low_V|4|//0.8|1|
rise_time_us|4|0.4/1.5/2.3|1000|VIN 4.2 V, 1 uF, 25 ohm
turn_on_us|4|0.9/2.5/4.8|1000|enable and rise time, VIN 4.2 V, 1 uF, 25 ohm
discharge_ohm|4|/70/90|1|disabled
tj_max_C|3|-40/25/+125|1|operating junction temperature|~
theta_ja_K_W|3|/100/|1|WLCSP, two-layer board, 1 oz (p. 9)""",
 gaps=dict(current_limit_A=NOLIM,rds_on_vs_temperature='The table gives 25 C and 125 C only.'),
 curves=tab(4,'1.5:48 1.8:37 2.5:27 3.3:22 4.5:19 5.5:18','typical, 200 mA, 25 C'),
 parts={'NCP339BFCT2G':dict(pkg=dict(name='WLCSP-6 (1.0 x 1.5 mm, case 567FH)',body_mm=[1,1.5,.664],lands_mm=[[f'{r}{c+1}',.5*c-.25,.5*i-.5,.25,.25] for i,r in enumerate('ABC') for c in (0,1)],loc='p. 10 mounting footprint, round lands of 0.25 mm'),
   pins='A1=OUT A2=IN B1=OUT B2=IN C1=GND C2=EN')})
F['onsemi/nis5420'] = dict(maker='onsemi',family='onsemi NIS5420, eFuse',revision='June, 2025 - Rev. 3',summary='12 V, 4.6 A, 39 mOhm eFuse with adjustable current limit and ramp, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_abs_max_V|3|-0.6//18|1|steady state; 25 V for 100 ms|~
iout_max_A|4|//4.6|1|25 C, 100 mm2 of copper; 3.5 A at 80 C with minimum copper
rds_on_mohm|4|30/39/50|1|VCC 12 V, 25 C
vin_at_V|4|/12/|1|input of rds_on_mohm|~
rds_on_hot_mohm|4|/60/|1|TJ 140 C
quiescent_uA|4|//450|1|bias current, operational
shutdown_uA|4|//150|1|bias current, shut down
current_limit_A|4|/4.2/|1|overload limit, RLIMIT 20 ohm, Kelvin sensing
current_short_A|4|1.76/2.1/2.64|1|short circuit limit, RLIMIT 20 ohm, Kelvin sensing
rise_time_us|4|/2.0/|1000|1.2 to 10.8 V, no capacitor at dv/dt, 12 ohm
turn_on_us|4|/220/|1|enable to 100 mA, 1 A resistive load
en_high_V|4|1.96/2.6/3.0|1|output enabled; do not drive the pin, use an open drain
en_low_V|4|0.35/0.58/0.81|1|output disabled
tsd_C|4|150/175/200|1|
tj_max_C|3|-40//150|1|operating junction temperature
theta_ja_K_W|3|/90/|1|junction to air""",
 gaps=dict(**{'equations.current_limit_setting':'the sheet has no equation; current_limit_vs_resistor and short_limit_vs_resistor hold its Figure 14'},discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA=NORCB),
 curves={**seen('p. 7 Figure 12','-40:32.8 0:37.3 25:41 50:44.8 75:48.8 100:53','typical'),**seen('p. 7 Figure 11','9.2:40.7 12:40.7 13.8:40.7','typical, 1 A','rds_on_vs_vin','vin_V'),
         **seen('p. 8 Figure 14, curve IOL','8:11.8 10:9 15:5.9 20:4.8 25:4.2 30:3.8 40:3.3 50:3.05 60:2.95','typical','current_limit_vs_resistor','rlimit_ohm','current_limit_A'),
         **seen('p. 8 Figure 14, curve ISC','8:8.2 10:5.6 15:3 20:2.1 25:1.6 30:1.3 40:0.95 50:0.8 60:0.7','typical','short_limit_vs_resistor','rlimit_ohm','current_short_A')},
 equations={'rise_time_setting':('t (s) = 6E7*(20 pF + CEXT) + 0.0008, 1.2 to 10.8 V, CEXT in F','p. 9 output slew rate','CEXT 0 gives 2.0 ms, as in the table')},
 parts={f'NIS5420MT{n}TXG':dict(pkg=dpk('DFN-10 (WDFN10 3 x 3 mm, case 522AA)',13,[3,3,.8],rowgen.dual(10,2.7397,.5,.5651,.3008,pad=(1.8508,2.6016)),'2.6016 1.8508 3.3048 0.5651 0.3008 0.5000'),
   pins=f'GND dV/dt EN/FLT ILIM {"ISENSE" if s else "NC"} SRC SRC SRC SRC SRC VCC',what=f'{"automatic retry" if r else "latched off"} after overheating'+(f', output clamped at {c}' if c else ', no output clamp')+(', current monitor' if s else ''),
   rows=(f'vin_V|1|8//18|1|input voltage range\nuvlo_rising_V|4|7.8/8.5/9.2|1|undervoltage lockout')+(f'\nclamp_V|4|{cl}|1|output clamping voltage' if cl else ''),notes=['The high level of the current limit figure (IOL) is the overload limit, the low one (ISC) that of a short circuit.'],
   ) for n,r,s,c,cl in ((1,0,1,'15 V','13.6//16'),(3,0,0,'',''),(5,1,0,'15 V','13.6//16'),(6,1,1,'15 V','13.6//16'))})


F['lcsc/C112148'] = dict(maker='Richtek Technology',family='Richtek RT9701, USB power switch',revision='DS9701-15',summary='2.2 to 6 V, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.2//6|1|
vin_abs_max_V|3|//7|1|supply voltage
vin_at_V|3|/5/|1|input of rds_on_mohm|~
iout_max_A|1|/1.1/|1|guaranteed continuous current
quiescent_uA|3|/23/45|1|VIN 5 V, 25 C
rise_time_us|3|/400/|1|to 90 %, VIN 5 V, 10 ohm, 25 C
current_limit_A|3|1.1/1.5/2|1|VIN 5 V, 2 ohm load, 25 C
current_short_A|3|/1.0/|1|output at ground, before thermal shutdown
uvlo_rising_V|3|1.3/1.8/|1|
uvlo_hysteresis_mV|3|/100/|1|
tsd_C|3|/130/|1|
tsd_hysteresis_C|3|/20/|1|
tj_max_C|3|-20//100|1|operating junction temperature range
theta_ja_K_W|3|/250/|1|SOT-23-5""",
 parts={m:dict(printed='RT9701',pkg=dict(name='SOT-23-5',body_mm=[2.9,1.6,1.295],loc='p. 10 outline, middle of the limits, height the upper one'),pins=pn,
   what='1.1 A, 87 mOhm N-channel power switch with charge pump, fixed current limit and no body diode'+(', enabled by a high level' if en else ', always on'),
   rows=f'rds_on_mohm|3|/{r}/100|1|VIN 5 V, 1 A, 25 C'+('\nen_high_V|3|2.0//|1|\nen_low_V|3|//0.8|1|\nshutdown_uA|3|/0.1/1|1|disabled\nleakage_uA|3|/0.5/10|1|disabled, VOUT 0 V' if en else ''),
   curves={**seen('p. 4 On-Resistance vs. Temperature','-40:71 0:83 20:90 40:96 60:102 80:108 100:115 120:124','typical, VIN 5 V'),**seen('p. 4 On-Resistance vs. Input Voltage',v,'typical, 25 C','rds_on_vs_vin','vin_V')},
   notes=['The two pins of the same name must be joined on the board (p. 9).'],
   gaps=dict(discharge_ohm='the sheet names no discharge of the output',reverse_leakage_uA='the switch has no body diode (p. 1); the sheet gives no reverse current',**({} if en else dict(shutdown_uA='this version is always on'))))
  for m,pn,en,r,v in (('RT9701GB','VOUT GND VIN EN VOUT',1,87,'2:91.5 2.5:88.5 3:87.3 3.5:86.5 4:86 4.5:86 5:85.6 6:85.4'),('RT9701GBL','VOUT GND VIN VIN VOUT',0,85,'2:90.4 2.5:87.3 3:86.4 3.5:85.6 4:85.2 5:84.9 6:84.8'))})

# --- second pass: TPS2117, TPS2112A, TPS2113A
F['ti/tps2117'] = dict(maker=TI,family='Texas Instruments TPS211x, power multiplexer',summary='1.6 to 5.5 V, 4 A, 18.5 mOhm two-input power multiplexer with priority and manual selection',
 rows="""ambient_max_C|4|//105|1|operating ambient temperature, from -40 C|~
channels_count|1|/2/|1|two inputs, one output|~
vin_V|4|1.6//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN1, VIN2, VOUT
iout_max_A|4|//4|1|absolute maximum current
iout_pulse_A|4|//6.4|1|1 ms, 2 % duty cycle
rds_on_mohm|6|/18.5/25|1|VIN 5 V, 200 mA, 25 C, one path
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//33|1|VIN 5 V, 200 mA, -40 to 105 C
rds_on_1V8_mohm|6|/20.5/27|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/1.32/|1|into VIN1 while it feeds the output, 25 C; 4.4 max to 105 C
shutdown_uA|5|/0.1/|1|into VIN1, both paths off, output at ground, 25 C; 5.3 max to 105 C
reverse_leakage_uA|6|/0.1/|1|into the output, VOUT 5.5 V, one input at ground, 25 C; 1 max at 105 C
pr1_reference_V|6|0.92/1/1.08|1|comparator of PR1
reverse_threshold_A|6|/1.4/4|1|current from output to input that turns the path off
reverse_threshold_mV|6|/42/70|1|VOUT - VIN, rising
reverse_response_us|6|/2/|1|VOUT 1 V above the selected input
tsd_C|7|/170/|1|
tsd_hysteresis_C|7|/20/|1|
switchover_us|7|/16/|1|VIN 5 V, 10 ohm, 10 uF
"""+ti('111.7',4,'DRL','36.4','18.1'),
 gaps=dict(tj_max_C='"Internally limited": recommended up to 105 C ambient, the shutdown is at 170 C.',current_limit_A='The data sheet describes no current limit.',discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature=NOTEMP,rise_time_us='The switching table has the switchover time and no rise time.'),
 curves={**seen('p. 9 Figure 6-8, 25 C','1.6:23.1 1.8:22.6 2.4:22.3 3.3:21.8 4:21.2 5:20.5','typical, channel 1, 200 mA, 25 C','rds_on_vs_vin','vin_V'),**seen('p. 9 Figure 6-8, 105 C','1.6:30.5 1.8:29.7 2.4:29.1 3.3:28.4 4:27.7 5:26.6','typical, channel 1, 200 mA, 105 C','rds_on_vs_vin_105C','vin_V')},
 ambiguities=[('figure','rds_on_mohm rds_on_1V8_mohm rds_on_vs_vin','The table gives 18.5 mOhm typ at 5 V and 20.5 at 1.8 V, 25 C; Figure 6-8 draws 20.5 and 22.6 mOhm.','the table in rds_on_mohm, the figure in the curves')],
 parts={'TPS2117DRLR':dict(pkg='DRL8',pins='GND VOUT VIN1 PR1 MODE VIN2 VOUT ST')})
MUXPINS = 'STAT EN VSNS ILIM GND IN2 OUT IN1'
F['ti/tps2113a'] = dict(maker=TI,family='Texas Instruments TPS211x, power multiplexer',summary='2.8 to 5.5 V, {what} two-input power multiplexer with adjustable current limit, the first input has priority through a sense comparator',revision='MARCH 2004',
 rows="""channels_count|1|/2/|1|two inputs, one output|~
vin_V|3|2.8//5.5|1|recommended; one input may be as low as 1.5 V while the other is at 2.8 V or more
vin_abs_max_V|2|-0.3//6|1|IN1, IN2, EN, VSNS, ILIM
vin_at_V|3|/5.0/|1|input of rds_on_mohm
en_high_V|3|2//|1|EN, active low: this level turns both paths off
en_low_V|3|//0.7|1|EN, active low
quiescent_uA|3|/55/90|1|into IN1 at 5.5 V, IN2 at 3.3 V, IN1 on
shutdown_uA|4|/0.5/2|1|into IN1 at 5.5 V, IN2 at 3.3 V, both off
switch_leakage_uA|4|/0.1/5|1|IN1 to the shorted output, both off, 25 C
reverse_leakage_uA|4|/0.3/5|1|output at 5.5 V to an input at ground, both off, 25 C
sense_rising_V|4|0.78/0.80/0.82|1|VSNS above this level selects IN1
sense_falling_V|4|0.735/0.755/0.775|1|VSNS
uvlo_rising_V|4|/2.58/2.8|1|internal supply, the higher input
uvlo_falling_V|4|2.4/2.53/|1|internal supply, the higher input
reverse_threshold_mV|5|80/100/120|1|VOUT - VIN below which the switch closes
tsd_C|5|135//|1|in current limit
tsd_hysteresis_C|5|/10/|1|
switchover_us|5|/40/60|1|10 uF, 500 mA, 125 C
tj_max_C|3|-40//125|1|recommended operating virtual junction temperature""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.'),
 parts={'TPS2112APWR':dict(pkg='PW8',pins=MUXPINS,what='0.75 A, 120 mOhm',calc=DER('PW',3.9),
          rows='iout_max_A|2|//0.9|1|absolute maximum continuous current\nrds_on_mohm|3|/120/140|1|both inputs 5 V, 500 mA, 25 C, one path\nrds_on_hot_mohm|3|//220|1|both inputs 5 V, 500 mA, 125 C\ncurrent_limit_A|4|0.51/0.63/0.80|1|RILIM 400 ohm\ncurrent_limit_set_A|3|0.31//0.75|1|recommended adjustment range\nrise_time_us|5|0.5/1.0/1.5|1000|5 V, 1 uF, 500 mA, 25 C, from enable',
          figures=[fig(RT,14,0,125,160.34,'typical; x = junction temperature','Figure 8'),fig(RV,14,1,5.305,118.6,'typical','Figure 9')],equations={'current_limit_setting':('IL = 250/RILIM, A with RILIM in ohm','p. 17 current limiting','RILIM 400 ohm gives 0.625 A; the table has 0.63 A')}),
        **{f'TPS2113A{k}R':dict(pkg=a,pins=MUXPINS,what=w,calc=DER(k,mw),
          rows=f'iout_max_A|2|//{i}|1|absolute maximum continuous current\nrds_on_mohm|3|/84/110|1|both inputs 5 V, 500 mA, 25 C, one path\nrds_on_hot_mohm|3|//150|1|both inputs 5 V, 500 mA, 125 C\ncurrent_limit_A|4|0.95/1.25/1.56|1|RILIM 400 ohm\ncurrent_limit_set_A|3|0.63//{l}|1|recommended adjustment range\nrise_time_us|5|1/1.8/3|1000|5 V, 1 uF, 500 mA, 25 C, from enable',
          figures=[fig(RT,14,0,125,114.13,'typical; x = junction temperature','Figure 8'),fig(RV,14,1,5.305,84.36,'typical','Figure 9')],equations={'current_limit_setting':('IL = 500/RILIM, A with RILIM in ohm','p. 17 current limiting','RILIM 400 ohm gives 1.25 A, as in the table')})
          for k,a,w,mw,i,l in (('PW','PW8','1.25 A, 84 mOhm',3.9,'1.5','1.25'),('DRB','DRB','2 A, 84 mOhm',25.0,'2.5','2'))}})
# --- AP2181 and AP2191, copy kept by LCSC
F['lcsc/C141321'] = dict(maker=DIO,family='Diodes AP21x1, USB power switch',revision='DS31563 Rev. 8 - 2',summary='2.7 to 5.5 V, 1.5 A, 95 mOhm power switch with fixed current limit, enabled by a {what} level',
 rows="""channels_count|2|/1/|1|one switch|~
vin_V|3|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|3|//6.5|1|IN
iout_max_A|3|0//1.5|1|recommended output current
en_high_V|3|2.0//|1|
en_low_V|3|//0.8|1|
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//140|1|VIN 5 V, 1.5 A, -40 to 85 C|~
quiescent_uA|4|/45/70|1|VIN 5 V, no load, 25 C
shutdown_uA|4|/0.5/1|1|VIN 5 V, no load, 25 C
current_limit_A|4|1.6/2.1/2.6|1|VIN 5 V, VOUT 4.5 V, -40 to 85 C
current_short_A|4|/2.0/|1|enabled into a short
current_trigger_A|4|/2.6/|1|slowly rising load
rise_time_us|4|/0.6/1.5|1000|VIN 5 V, 1 uF, 10 ohm
turn_on_us|4|/0.05/|1000|delay, VIN 5 V, 1 uF, 10 ohm
reverse_leakage_uA|4|/1/|1|at IN, VOUT 5 V, VIN 0 V, disabled
fault_delay_ms|4|4/7/15|1|
uvlo_rising_V|4|1.6/1.9/2.5|1|
tsd_C|4|/140/|1|
tsd_hysteresis_C|4|/25/|1|
tj_abs_max_C|3|//150|1|absolute maximum""",
 curves={**tab(4,'3.3:120 5:95','typical, 1.5 A, 25 C; the row at 5 V is that of the leaded packages, 90 mOhm in U-DFN2018-6'),**seen('p. 8 Static Drain-Source On-State Resistance vs Ambient Temperature, 5 V line','-45:85 0:100 25:108 50:116 90:129.5','typical, VIN 5 V, package not named; x = ambient temperature')},
 ambiguities=[('figure','rds_on_mohm rds_on_vs_temperature','The table gives 90 to 95 mOhm typ at 5 V and 25 C, the figure on p. 8 about 108 mOhm.','the table in rds_on_mohm, the figure in the curve')],
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.'),
 parts={f'{m}{p}':dict(printed='AP21X1'+p[:-1],what='low' if m=='AP2181' else 'high',notes=([LOW] if m=='AP2181' else [])+([SOTM] if p[0]=='W' else [])+['The sheet prints the order codes as AP21X1.'],pins=pins,pkg=k,
          rows=f'rds_on_mohm|4|{ron}|1|VIN 5 V, 1.5 A, 25 C\ntheta_ja_K_W|4|/{th}/|1|{cond}')
        for m in ('AP2181','AP2191') for p,pins,k,th,cond,ron in (('WG-7','OUT GND FLG EN IN',dsot25(15,1.4),'157','SOT25, FR-4 board with 2 oz copper','/95/115'),
          ('SG-13','GND IN IN EN FLG OUT OUT NC',dpk('SOIC-8 (SO-8)',15,[4.9,3.9,1.75],rowgen.dual(8,5.4,1.27,1.55,.6),'0.60 1.55 5.4 1.27'),'110','SO-8, FR-4 board with 2 oz copper','/95/115'),
          ('MPG-13','GND IN IN EN FLG OUT OUT NC',dpk('MSOP-8 with pad (MSOP-8EP)',15,[3,3,1.1],rowgen.dual(8,3.95,.65,1.35,.45,pad=(1.7,2)),'0.650 0.450 2.000 1.350 1.700 5.300'),'60','MSOP-8EP, 2 x 2 inch FR-4 board with 2 oz copper','/95/115'),
          ('FMG-7','GND IN EN FLG OUT OUT',dpk('DFN-6 (U-DFN2018-6)',16,[2,1.8,.605],rowgen.dual(6,1.95,.5,.35,.25,pad=(1.2,1.6)),'0.50 0.20 0.25 1.60 0.35 1.20'),'70','U-DFN2018-6, two-layer FR-4 board with 2 oz copper and 3 vias','/90/110'))})
# --- onsemi, second pass
F['onsemi/fpf2286ucx'] = dict(maker='onsemi',family='onsemi FPF2286, overvoltage protection switch',revision='April, 2025 - Rev. 1',summary='2.8 to 23 V, 4 A, 25 mOhm overvoltage protection switch, trips at 6.8 V or at a level set by a divider',
 rows="""channels_count|1|/1/|1|single channel switch|~
vin_V|3|2.8//23|1|recommended operating range
vin_abs_max_V|3|-0.3//28|1|IN; the output stands -0.3 V to VIN + 0.3 V
iout_max_A|3|0//4|1|absolute maximum continuous current; 3.5 A recommended
rds_on_mohm|4|/25/35|1|VIN 5 V, 500 mA, 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
quiescent_uA|4|/85/|1|VIN 5 V, OVLO at 0.6 V; 200 at 20 V
vin_ovp_V|4|6.6/6.8/7.0|1|VIN rising, OVLO at ground
overvoltage_set_V|4|4//23|1|range of the level set by the divider at OVLO
ovlo_rising_V|4|1.16/1.19/1.22|1|OVLO pin
en_high_V|4|0.3//|1|OVLO pin: above this level the divider sets the trip point; above ovlo_rising_V the switch is off
en_low_V|4|//0.15|1|OVLO pin: the internal trip point applies
uvlo_rising_V|4|2.3/2.5/2.7|1|
uvlo_falling_V|4|/2.4/|1|
turn_on_us|4|/15/|1000|debounce from a valid input to 10 % of the output
rise_time_us|4|/1/|1000|VIN 5 V, 100 ohm, 22 uF, 10 to 90 %
overvoltage_response_us|4|/40/|0.001|internal trip point; 100 ns with a divider
tsd_C|4|/130/|1|
tsd_hysteresis_C|4|/20/|1|
tj_abs_max_C|3|//150|1|absolute maximum
theta_ja_K_W|3|/121.7/|1|WLCSP-6, 2S2P JEDEC board""",
 gaps=dict(current_limit_A='Page 1 names a short circuit protection with restart; the sheet gives no current for it.',discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA=NORCB,shutdown_uA='The table has 215 uA at 23 V in overvoltage and no current for the switch turned off by OVLO.',rds_on_vs_temperature='The sheet has no figures of characteristics.',rds_on_vs_vin='The sheet has no figures of characteristics.'),
 equations={'overvoltage_setting':('VIN_OVLO = VOVLO_TH*(1 + R1/R2), VOVLO_TH 1.19 V','p. 5 overvoltage lockout, equation 1','R1 = 9*R2 gives 11.9 V')},
 parts={'FPF2286UCX':dict(pkg=dict(name='WLCSP-6 (1.3 x 0.9 mm, case 567UV)',body_mm=[1.3,.9,.612],lands_mm=[[f'{r}{c+1}',.4*c-.2,.4*i-.4,.215,.215] for i,r in enumerate('ABC') for c in (0,1)],loc='p. 6 mounting footprint, round lands of 0.215 mm'),
   pins='A1=OUT A2=IN B1=OUT B2=IN C1=GND C2=OVLO')})
NOTREC = 'onsemi marks the sheet active, not recommended for new designs.'
N485 = lambda page:dict(name='DFN-10 (3 x 3 mm, case 485C)',body_mm=[3,3,1],lands_mm=rowgen.dual(10,2.75,.5,.55,.3,pad=(1.9,2.64)),loc=f'p. {page} mounting footprint: 3.30 over the rows, lands 0.55 x 0.30, pitch 0.50, pad 1.90 x 2.64 mm')
def nis(delay,rds,hot,amp,cold,clamp,uvlo,hyst,rlim,short,over,ramp,bias,ptheta):
    return f"""channels_count|1|/1/|1|one switch|~
vin_abs_max_V|2|-0.6//18|1|VCC to GND, steady state; 25 V for 100 ms
iout_max_A|3|//{amp}|1|25 C, 0.5 in2 of copper; {cold} A at 80 C with minimum copper
rds_on_mohm|3|{rds}|1|{{vcc}}, 25 C
rds_on_hot_mohm|3|/{hot}/|1|TJ 140 C
quiescent_uA|3|/{bias}|1000|bias current, operational|~
shutdown_uA|3|/1.0/|1000|bias current, shut down
uvlo_rising_V|3|{uvlo}|1|
uvlo_hysteresis_mV|3|/{hyst}/|1000|
current_limit_A|3|/{over}/|1|overload limit, RLIMIT {rlim} ohm, Kelvin sensing
current_short_A|3|{short}|1|short circuit limit, RLIMIT {rlim} ohm, Kelvin sensing
rise_time_us|3|{ramp}|1000|enable to {{full}}, nothing at dv/dt
turn_on_us|3|/{delay}/|1|enable to 100 mA, 1 A resistive load
en_high_V|3|1.96/2.64/3.30|1|output enabled; do not drive the pin, use an open drain
en_low_V|3|0.35/0.58/0.81|1|output disabled
tsd_C|3|150/175/200|1|
tj_max_C|2|-40//150|1|operating temperature range
theta_ja_K_W|2|/{ptheta}/|1|0.5 in2 of 1 oz copper"""
NISGAP = dict(**{'equations.current_limit_setting':'the sheet has no equation; current_limit_vs_resistor and short_limit_vs_resistor hold its Figure 15'},discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA=NORCB,rds_on_vs_temperature='The sheet draws it against the input voltage only; the table has 140 C.')
def niscur(over,short,ron):
    return {**seen('p. 7 Figure 15, curve OL',over,'typical, Kelvin sensing','current_limit_vs_resistor','rlimit_ohm','current_limit_A'),**seen('p. 7 Figure 15, curve SC',short,'typical, Kelvin sensing','short_limit_vs_resistor','rlimit_ohm','current_short_A')}
NIS12 = niscur('9:6.3 10:5.75 20:3.95 40:2.95 60:2.72 90:2.53','9:5.4 10:4.9 20:2.69 40:1.42 60:0.99 90:0.7','')
RAMP12 = {'rise_time_setting':('t = 24E6*(50 pF + CEXT), s with CEXT in F, 0 to 12 V','p. 9 dv/dt circuit','CEXT 0 gives 1.2 ms; the table has 0.9 ms typ to 11.7 V')}
NISPIN = 'GND dV/dt EN/FAULT ILIM NC SRC SRC SRC SRC SRC VCC'
for sheet,rev,amp,cold,mpns in (('nis5232','October, 2022 - Rev. 3','4.2','2.5',{'NIS5232MN1TXG':(0,1)}),('nis5132','September, 2022 - Rev. 11','3.6','1.7',{'NIS5132MN1TXG':(0,1),'NIS5132MN2TXG':(1,1),'NIS5132MN3TXG':(0,0)})):
    F['onsemi/'+sheet] = dict(maker='onsemi',family=f'onsemi {sheet.upper()}, eFuse',revision=rev,summary=f'12 V, {amp} A, 44 mOhm eFuse with adjustable current limit and ramp, {{what}}',
     rows=nis('220','35/44/55','62',amp,cold,'','7.7/8.5/9.3','0.80','15.4','2.75/3.44/4.25','4.6','0.5/0.9/1.8','1. 8/2.5','95').replace('{vcc}','VCC 12 V').replace('{full}','11.7 V').replace('1. 8/2.5','1.8/2.5')+'\nvin_V|1|9//18|1|input range\nvin_at_V|3|/12/|1|input of rds_on_mohm',
     gaps=NISGAP,curves=NIS12,figures=[fig(RV,8,0,15.003,40.893,'typical, 25 C','Figure 18')],equations=RAMP12,
     parts={m:dict(pkg=N485(11),pins=NISPIN,notes=[NOTREC],what=('automatic retry' if r else 'latched off')+' after overheating'+(', output clamped at 15 V' if c else ', no output clamp'),rows='clamp_V|3|14/15/16.2|1|output clamping voltage, VCC 18 V' if c else '') for m,(r,c) in mpns.items()})
F['onsemi/nis5135'] = dict(maker='onsemi',family='onsemi NIS5135, eFuse',revision='October, 2022 - Rev. 11',summary='5 V, 3.6 A, 68 mOhm eFuse with adjustable current limit and ramp, output clamped at 6.65 V, {what} after overheating',
 rows=nis('500','54/68/82','95','3.6','1.7','','3.2/3.6/4.0','0.40','11','2.3/3.1/3.9','3.5','0.70/1.4/2.4','1.5/2.0','95').replace('{vcc}','VCC 5 V').replace('{full}','4.7 V')+'\nvin_V|2|//18|1|steady state operating input of the maximum ratings; starts at uvlo_rising_V, the output is clamped at clamp_V\nvin_at_V|3|/5.0/|1|input of rds_on_mohm\nclamp_V|3|5.95/6.65/7.35|1|highest output, VCC 10 V',
 gaps=NISGAP,
 curves=niscur('9:4.3 10:4 20:2.65 40:1.94 60:1.7 90:1.54','9:4.15 10:3.7 20:1.99 40:1.02 60:0.705 90:0.49',''),figures=[fig(RV,8,0,5.385,68.18,'typical, 25 C','Figure 18')],
 equations={'rise_time_setting':('t = 30E6*(50 pF + CEXT), s with CEXT in F, 0 to 5 V','p. 9 dv/dt circuit','CEXT 0 gives 1.5 ms; the table has 1.4 ms typ to 4.7 V')},
 parts={m:dict(pkg=N485(11),notes=[NOTREC],pins='SRC SRC SRC SRC SRC NC ILIM EN/FAULT dV/dt GND VCC',what=w) for m,w in (('NIS5135MN1TXG','latched off'),('NIS5135MN2TXG','automatic retry'))})
def eco(ron,at1,hot,big,small,theta,sr,on,trans,hyst):
    return f"""channels_count|1|/1/|1|one switch|~
vin_V|3|0.5//13.5|1|operating ranges
vbias_V|3|3//5.5|1|VCC, supply of the control circuit
vin_abs_max_V|2|-0.3//18|1|VIN, VOUT; VCC -0.3 to 6 V
iout_max_A|2|//{small}|1|25 C, minimum pad with 1 oz copper; {big} A with 1 in2 of pad|~
iout_pulse_A|2|//{trans}|1|up to 500 ms
en_high_V|4|{'2.0' if theta=='49.7' else '2'}//|1|
en_low_V|4|//0.8|1|
rds_on_mohm|4|{ron}|1|VCC 3.3 V, VIN 5 V, 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_1V8_mohm|4|{at1}|1|VCC 3.3 V, VIN 1.8 V, 25 C
rds_on_12V_mohm|4|{hot}|1|VCC 3.3 V, VIN 12 V, 25 C
quiescent_uA|4|/280/400|1|into VCC at 3 V, VIN 12 V, on; 530 typ at VCC 5.5 V and VIN 1.8 V
shutdown_uA|4|/0.65/{'2.0' if theta=='49.7' else '2'}|1|into VCC at 3 V, off
switch_leakage_uA|4|/0.1/{'1.0' if theta=='49.7' else '1'}|1|VIN 13.5 V to the output, off
discharge_ohm|4|86/115/144|1|BLEED pin tied to the output, VCC 3 V, off
bleed_leakage_uA|4|/60/70|1|into BLEED, VCC 3 V, VIN 12 V, on
short_threshold_V|4|100/285/500|0.001|VIN - VOUT that turns the switch off, VCC 3 V, VIN 13.5 V
slew_rate_V_us|5|/{sr}/|0.001|VCC 3.3 V, VIN 12 V, 10 ohm, 0.1 uF
turn_on_us|5|/{on}/|1|delay, VCC 3.3 V, VIN 12 V, 10 ohm, 0.1 uF
uvlo_rising_V|4|0.25/0.35/0.45|1|VIN, VCC 3 V
tsd_C|4|/145/|1|
tsd_hysteresis_C|4|/20/|1|
tj_max_C|3|-40//125|1|operating range
theta_ja_K_W|2|/{theta}/|1|minimum pad, 1 oz copper"""
ECOGAP = dict(current_limit_A='The switch turns off when VIN - VOUT exceeds short_threshold_V; the sheet gives no current.',reverse_leakage_uA=NORCB,rise_time_us='The switching table has the slew rate instead: slew_rate_V_us.')
KSR = 'The slew rate constant has two values, one before and one after the process change FPCN26053XD.'
F['onsemi/ncp45560-d'] = dict(maker='onsemi',family='onsemi NCP455xx ecoSWITCH, load switch',revision='May, 2026 - Rev. 10',summary='0.5 to 13.5 V, 17 A, 4.3 mOhm N-channel load switch with supply pin, power good, adjustable slew rate and output bleed, enabled by a {what} level',
 rows=eco('/4.3/5.3','/4.1/5.0','/4.9/6.8','18.3','17','49.7','13.7','280','40','')+'\nslew_constant_uA|4|26/35/42|1|KSR, VCC 3 V, parts shipped after the process change|~\ntheta_jc_bot_K_W|2|/1.7/|1|VIN pad',gaps=ECOGAP,
 equations={'rise_time_setting':('slew rate = KSR/CSR, V/s with KSR in A and CSR in F from SR to ground; never faster than slew_rate_V_us','p. 11 slew rate control, equation 1','CSR 10 nF: 35 uA/10 nF = 3.5 kV/s, 12 V in 3.4 ms')},
 figures=[fig(RV,6,0,13.498,5.3347,'typical, VCC 3 V and 5.5 V, 25 C','Figure 3'),fig(RT,6,1,113.8,5.421,'typical, VCC 3.3 V, VIN 5 V','Figure 4')],
 parts={f'NCP45560IMNTWG-{e}':dict(pkg=dict(name='DFN-12 (3 x 3 mm, case 506CD)',body_mm=[3,3,1],loc='p. 16 soldering footprint: 3.30 over the rows, lands 0.48 x 0.32, land 1 0.45 wide, pitch 0.50, pad 2.10 x 2.86 mm',
     lands_mm=[['1',-1.41,-1.315,.48,.45]]+rowgen.dual(12,2.82,.5,.48,.32,pad=(2.1,2.86))[1:]),pins='VIN EN VCC GND SR PG BLEED VOUT VOUT VOUT VOUT VOUT VIN',what='high' if e=='H' else 'low',notes=['Pin 1 must be joined to the pad (VIN).',KSR]+([LOW] if e=='L' else [])) for e in 'HL'})
F['onsemi/ncp45520'] = dict(maker='onsemi',family='onsemi NCP455xx ecoSWITCH, load switch',revision='May, 2026 - Rev. 7',summary='0.5 to 13.5 V, 7.8 A, 10 mOhm N-channel load switch with supply pin, {what} level',
 rows=eco('/10.1/13.9','/9.5/12.7','/12.8/22.5','10.5','7.8','72.7','13.5','270','24','')+'\ntheta_jc_bot_K_W|2|/5.3/|1|VIN pad',gaps=ECOGAP,
 figures=[fig(RV,6,0,12.74,13.79,'typical, VCC 3 V and 5.5 V, 25 C','Figure 3'),fig(RT,6,1,124,14.51,'typical, VCC 3.3 V, VIN 5 V','Figure 4')],
 parts={f'NCP4552{n}IMNTWG-{e}':dict(pkg=dict(name='DFN-8 (2 x 2 mm, case 506CC)',body_mm=[2,2,1],lands_mm=rowgen.dual(8,1.8,.5,.5,.3,pad=(1,1.7)),loc='p. 17 soldering footprint: 2.30 over the rows, lands 0.50 x 0.30, pitch 0.50, pad 1.00 x 1.70 mm; lands 7 and 8 are drawn joined'),
     pins=f'VIN EN VCC GND BLEED {"SR" if n else "PG"} VOUT VOUT VIN',what=('adjustable slew rate' if n else 'power good')+' and output bleed, enabled by a '+('high' if e=='H' else 'low'),
     rows='slew_constant_uA|4|24/33/40|1|KSR, VCC 3 V, parts shipped after the process change|~' if n else '',notes=['Pin 1 must be joined to the pad (VIN).']+([KSR] if n else [])+([LOW] if e=='L' else []),
     equations={'rise_time_setting':('slew rate = KSR/CSR, V/s with KSR in A and CSR in F from SR to ground; never faster than slew_rate_V_us','p. 11 slew rate control, equation 1','CSR 10 nF: 33 uA/10 nF = 3.3 kV/s, 12 V in 3.6 ms')} if n else {}) for n in (0,1) for e in 'HL'})
F['onsemi/ncp451-d'] = dict(maker='onsemi',family='onsemi NCP451, load switch',revision='March, 2024 - Rev. 13',summary='0.75 to 5.5 V, 3 A, 12 mOhm N-channel load switch {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|0.75//5.5|1|operating conditions
vin_abs_max_V|3|-0.3//7.0|1|IN, OUT, EN|~
iout_max_A|3|//3|1|maximum DC current|~
rds_on_mohm|4|/12/20|1|VIN 5 V, 200 mA, 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//25|1|VIN 5 V, 200 mA, TJ 125 C
rds_on_1V8_mohm|4|/13/24|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|4|/8/15|1|enabled, no load, VIN 3.6 V
shutdown_uA|4|/0.9/2|1|VIN 4.2 V, disabled, no load
en_high_V|4|0.8//|1|
en_low_V|4|//0.4|1|
rise_time_us|4|/800/|1|VIN 3.6 V, 1 uF, 25 ohm
turn_on_us|4|/1400/|1|enable and rise time, VIN 3.6 V, 1 uF, 25 ohm
tj_max_C|3|-40/25/+125|1|operating junction temperature|~
theta_ja_K_W|3|/100/|1|WLCSP; depends on the board""",
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=NORCB),
 figures=[fig(RV,6,0,5.5104,12.539,'typical, 25 C, low load','Figure 4')],
 curves=seen('p. 6 Figure 6, curves of 3.3 to 5.5 V','-40:9.7 0:11.6 25:12.7 50:13.7 75:14.8 100:15.9 125:17','typical, VIN 3.3 to 5.5 V, low load; x = junction temperature'),
 parts={'NCP451FCT2G':dict(what='without output discharge',gaps=dict(discharge_ohm=NODIS),pkg=dict(name='WLCSP-6 (1.4 x 0.9 mm, case 499BR)',body_mm=[1.4,.9,.566],lands_mm=[[f'{r}{c+1}',.5*c-.25,.5*i-.5,.25,.25] for i,r in enumerate('ABC') for c in (0,1)],loc='p. 11 mounting footprint, round lands of 0.25 mm'),pins='A1=OUT A2=IN B1=OUT B2=IN C1=GND C2=EN'),
        'NCP451AFCT2G':dict(what='with output discharge',rows='discharge_ohm|4|/1.0/1.7|1000|disabled',pkg=dict(name='WLCSP-6 (1.4 x 0.9 mm, case 567KB)',body_mm=[1.4,.9,.554],lands_mm=[[f'{r}{c+1}',.5*c-.25,.5*i-.5,.25,.25] for i,r in enumerate('ABC') for c in (0,1)],loc='p. 12 mounting footprint, round lands of 0.25 mm'),pins='A1=OUT A2=IN B1=OUT B2=IN C1=GND C2=EN')})
F['onsemi/ncp330'] = dict(maker='onsemi',family='onsemi NCP330, load switch',revision='September, 2026 - Rev. 4',summary='1.8 to 5.5 V, 3 A, 26 mOhm N-channel load switch with 2 ms soft start and reverse blocking, on by itself when the input is powered',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|1.8//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//7.0|1|IN, OUT, EN; -7 to 7 V from IN to OUT|~
iout_max_A|3|//3|1|maximum DC current|~
iout_pulse_A|3|//5|1|1 ms at 217 Hz|~
rds_on_mohm|4|/26/|1|VIN 3 V and 5 V, TJ 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//50|1|VIN 5 V, TJ -40 to 125 C
quiescent_uA|4|/100/200|1|no load
reverse_leakage_uA|4|/0.15/1|1|VOUT 4.2 V, VIN 0 V, disabled, 25 C
en_high_V|4|1.15//|1|
en_low_V|4|//0.85|1|
rise_time_us|4|0.5/2/4|1000|VIN 5 V, 1 uF, 125 ohm
turn_on_us|4|0.5/2/4|1000|VIN 5 V, input applied to 10 % of the output
tj_max_C|3|-40/25/+125|1|operating junction temperature|~
theta_ja_K_W|3|/170/|1|UDFN-4; depends on the board""",
 gaps=dict(current_limit_A=NOLIM,discharge_ohm='The data sheet describes no output discharge.',shutdown_uA='The table has the current with no load only.',rds_on_vs_temperature='The figures are against the input voltage at -40, 25 and 85 C: rds_on_vs_vin and rds_on_vs_vin_85C are two of them.'),
 ambiguities=[('figure','rds_on_mohm rds_on_vs_vin','The table gives 26 mOhm typ at 3 and 5 V, TJ 25 C; Figure 5 draws 30.5 mOhm at 1 A and 25 C.','the table in rds_on_mohm, the figure in the curves')],
 curves={**seen('p. 5 Figure 5, 1 A','1.8:33.9 2.4:31.6 3:30.7 3.7:30.5 5.5:30.5','typical, 1 A, 25 C','rds_on_vs_vin','vin_V'),**seen('p. 5 Figure 6, 1 A','1.8:42.3 2.4:39.3 3:38.3 3.2:38.2 5.5:38.1','typical, 1 A, 85 C','rds_on_vs_vin_85C','vin_V')},
 parts={'NCP330MUTBG':dict(pkg=dict(name='UDFN-4 (1.2 x 1.6 mm, case 517CE)',body_mm=[1.6,1.2,.55],lands_mm=rowgen.dual(4,1.45,.5,.45,.25,pad=(.5,.86)),loc='p. 10 mounting footprint: 1.90 over the rows, lands 0.45 x 0.25, pitch 0.50, pad 0.50 x 0.86 mm'),pins='IN GND EN OUT EP')})
F['onsemi/ncp333'] = dict(maker='onsemi',family='onsemi NCP333, load switch',revision='March, 2022 - Rev. 3',summary='1.2 to 5.5 V, 1.5 A, 55 mOhm P-channel load switch with output discharge',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|1.2//5.5|1|operating conditions
vin_abs_max_V|3|-0.3//7.0|1|IN, OUT, EN; 0 to 7 V from IN to OUT|~
iout_max_A|3|//1.5|1|maximum DC current|~
iout_pulse_A|3|//2|1|1 ms|~
rds_on_mohm|4|/55/74|1|VIN 3.3 V, 200 mA, 25 C
vin_at_V|4|/3.3/|1|input of rds_on_mohm
rds_on_5V5_mohm|4|/45/55|1|VIN 5.5 V, 200 mA, 25 C
rds_on_1V8_mohm|4|/90/125|1|VIN 1.8 V, 200 mA, 25 C; 135 max at 85 C
rds_on_1V2_mohm|4|/300/400|1|VIN 1.2 V, 200 mA, 25 C
quiescent_uA|4|//1|1|VIN 4.2 V, enabled, no load|~
shutdown_uA|4|//1|1|VIN 4.2 V, disabled, no load|~
en_high_V|4|0.9//|1|
en_low_V|4|//0.5|1|
rise_time_us|4|/95/|1|VIN 3.6 V, 1 uF, 25 ohm
turn_on_us|4|/195/|1|enable and rise time, VIN 3.6 V, 1 uF, 25 ohm
discharge_ohm|4|/70/110|1|VIN 3.3 V, disabled
tj_abs_max_C|3|-40//+125|1|maximum junction temperature|~
theta_ja_K_W|3|/150/|1|WLCSP; depends on the board""",
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=NORCB),
 figures=[fig(RV,5,1,5.5103,43.872,'typical, 100 mA, 25 C','Figure 4'),fig(RT,6,1,38.103,60.401,'typical, VIN 3.3 V, 100 mA','Figure 6')],
 parts={'NCP333FCT2G':dict(pkg=dict(name='WLCSP-4 (0.76 x 0.76 mm, case 567FJ)',body_mm=[.76,.76,.655],lands_mm=[[f'{r}{c+1}',.4*c-.2,.4*i-.2,.2,.2] for i,r in enumerate('AB') for c in (0,1)],loc='p. 10 mounting footprint, round lands of 0.2 mm'),pins='A1=OUT A2=IN B1=GND B2=EN')})


ONSO8 = lambda page:dict(name='SOIC-8 (case 751)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.5,1.27,1.52,.6),loc=f'p. {page} soldering footprint: 7.0 over the rows, 4.0 between them, lands 1.52 x 0.6, pitch 1.270 mm; body middle of the limits, height the upper one')
F['onsemi/ncp361'] = dict(maker='onsemi',family='onsemi NCP361, overvoltage and overcurrent protection switch',revision='April, 2025 - Rev. 6',summary='USB input protection switch, turns off above 5.675 V and withstands 20 V, P-channel with 750 mA overcurrent limit',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|1.2//20|1|input voltage range; the switch conducts between the two lockouts
vin_abs_max_V|3|-0.3//21|1|IN; the other pins 7 V|~
iout_max_A|3|//600|0.001|maximum DC current with the minimum PCB area
dropout_mV|4|/150/200|1|VIN 5 V, 500 mA
vin_at_V|4|/5/|1|input of rds_on_mohm
current_limit_A|4|550/750/950|0.001|VIN 5 V; the switch turns off and retries
quiescent_uA|4|/20/35|1|no load, VIN 5.25 V
standby_uA|4|/26/37|1|VIN 5 V, EN at 1.2 V
switch_leakage_uA|4|/0.08/|1|VDS 20 V
uvlo_falling_V|4|2.85/3.0/3.15|1|
uvlo_hysteresis_mV|4|50/70/90|1|
vin_ovp_V|4|5.43/5.675/5.9|1|VIN rising
vin_ovp_hysteresis_V|4|50/100/125|0.001|
en_high_V|4|1.2//|1|EN, active low: this level turns the switch off
en_low_V|4|//0.55|1|EN, active low
turn_on_us|4|4.0//15|1000|input above the undervoltage lockout to 80 % of the output
overvoltage_response_us|4|/0.7/1.5|1|VIN 5 to 8 V at 3 V/us to an output below 0.3 V
tsd_C|4|/150/|1|
tsd_hysteresis_C|4|/30/|1|
tj_max_C|3|//150|1|operating junction temperature""",
 calc=dict(rds_on_mohm=(dict(typ=300,max=400),'the dropout at 5 V and 500 mA, 150 mV typ and 200 mV max, over the current','p. 4 electrical characteristics')),
 gaps=dict(shutdown_uA='The current with the switch turned off by EN is standby_uA: the sheet prints it above the quiescent current.',discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA=NORCB,rise_time_us='The table has the start-up delay to 80 % of the output and no rise time.',rds_on_vs_vin='The figure is against temperature with curves at 3.6 and 5 V: rds_on_vs_temperature is the one at 5 V.'),
 curves=seen('p. 7 Figure 15, 5 V curve','-40:177 0:215 47:258 100:310 131:341','typical, VIN 5 V, 500 mA'),
 ambiguities=[('figure','rds_on_mohm rds_on_vs_temperature','The dropout of 150 mV typ at 500 mA is 300 mOhm, Figure 15 gives about 238 mOhm at 25 C.','the table in rds_on_mohm, the figure in the curve')],
 parts={'NCP361SNT1G':dict(pkg=dict(name='SOT-23-5 (TSOP-5, case 483)',body_mm=[3,1.5,1.1],lands_mm=rowgen.dual(5,2.4,.95,1,.7,left=3),loc='p. 11 mounting footprint: 2.400 between the rows, lands 1.000 x 0.700, pitch 0.950 mm'),pins='IN GND EN FLAG OUT',rows='theta_ja_K_W|3|/305/|1|TSOP-5'),
        'NCP361MUTBG':dict(pkg=dict(name='UDFN-6 (2 x 2 mm, case 517AB)',body_mm=[2,2,.55],lands_mm=rowgen.dual(6,1.83,.65,.47,.4,pad=(.95,1.7)),loc='p. 12 soldering footprint: 2.30 over the rows, lands 0.47 x 0.40, pitch 0.65, pad 0.95 x 1.70 mm'),pins='EN GND IN OUT OUT FLAG GND',rows='theta_ja_K_W|3|/240/|1|UDFN',notes=['Pins 4 and 5 must be joined on the board.','The exposed pad goes to the ground plane and to no other potential (p. 9).'])})
F['onsemi/ncp382'] = dict(maker='onsemi',family='onsemi NCP382, USB power switch',revision='February, 2025 - Rev. 11',summary='2.5 to 5.5 V, two 80 mOhm P-channel power switches with fixed current limit of {what} each, enabled by a high level',
 rows="""channels_count|1|/2/|1|single input, dual outputs|~
vin_V|3|2.5//5.5|1|operating conditions
vin_abs_max_V|3|-0.3//+7.0|1|IN, OUT, EN, FLAG; -7 to 7 V from IN to OUT|~
rds_on_mohm|4|/80/110|1|VIN 3.6 to 5 V, TJ 25 C, one switch
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//140|1|VIN 5 V, TJ -40 to 125 C
shutdown_uA|4|/2.0/3.0|1|VIN 5 V, off, no load
reverse_leakage_uA|4|/1.0/2.0|1|VOUT 5 V, VIN 0 V, 25 C
en_high_V|4|1.2//|1|
en_low_V|4|//0.4|1|
rise_time_us|4|0.3/1.0/1.5|1000|VIN 5 V, 1 uF, 100 ohm
turn_on_us|4|1.0//3.0|1000|1 uF, 100 ohm
fault_delay_ms|4|6/8/12|1|FLAG, overcurrent
uvlo_rising_V|4|2.0/2.35/2.5|1|
uvlo_hysteresis_mV|4|25/40/60|1|
tsd_C|4|/140/|1|
tj_max_C|3|-40/25/+125|1|operating junction temperature|~
theta_ja_K_W|3|/210/|1|depends on the board""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature='The sheet has no figures of characteristics.',rds_on_vs_vin='The sheet has no figures of characteristics.'),
 parts={f'NCP382HD{n}AAR2G':dict(pkg=ONSO8(11),pins='GND IN EN1 EN2 FLAG2 OUT2 OUT1 FLAG1',what=w+' A',rows=f'iout_max_A|{"3" if n=="15" else "4"}|{"//1.5" if n=="15" else i}|1|{"recommended maximum DC current" if n=="15" else "lowest current limit, which the sheet calls the maximum DC output current"}|~\ncurrent_limit_A|4|{l}|1|VIN 5 V, each switch\nquiescent_uA|4|//{q}|1|both on, no load, 25 C') for n,w,i,l,q in (('05','0.5','//0.5','0.5/0.6/0.7','95'),('10','1','//1.0','1.0/1.2/1.4','115'),('15','1.5','','1.5/1.75/2.0','115'))})
F['onsemi/ncp383'] = dict(maker='onsemi',family='onsemi NCP383, USB power switch',revision='April, 2025 - Rev. 3',summary='2.7 to 5.5 V, two 2.5 A, 45 mOhm N-channel power switches with adjustable current limit and reverse blocking, enabled by a low level',
 rows="""channels_count|1|/2/|1|single input, dual outputs|~
vin_V|4|2.7//5.5|1|operating conditions
vin_abs_max_V|4|-0.3//+7.0|1|IN, OUT, EN, FLAG, ILIM; -7 to 7 V from IN to OUT|~
iout_max_A|4|//2.5|1|recommended maximum DC current per channel
rds_on_mohm|5|/45/70|1|TJ 25 C, one switch
vin_at_V|5|/5/|1|the table is for VIN 5 V
rds_on_hot_mohm|5|//95|1|TJ -40 to 125 C
quiescent_uA|5|//99|1|VIN 5 V, on, no load, RILIM 56 kohm
shutdown_uA|5|//1|1|VIN 5 V, off, no load, 25 C
reverse_leakage_uA|5|//1|1|VOUT 5 V, VIN 0 V, 25 C
reverse_threshold_mV|5|/150/|1|VOUT - VIN
current_limit_A|5|0.9/1/1.1|1|RILIM 56 kohm, each switch
current_limit_set_A|5|0.6//2.8|1|typical limits of the table, RILIM 90 to 20 kohm|~
en_high_V|5|1.2//|1|EN, active low: this level turns the switch off
en_low_V|5|//0.4|1|EN, active low
rise_time_us|5|1.5/2.5/4|1000|VIN 5 V, 1 uF, 100 ohm
turn_on_us|5|1//9|1000|1 uF, 100 ohm|~
fault_delay_ms|5|5/7/12|1|FLAG, overcurrent
uvlo_rising_V|5|/2.45/2.5|1|
tsd_C|5|/140/|1|
tj_max_C|4|-40/25/+125|1|operating junction temperature|~
theta_ja_K_W|4|/85/|1|DFN-10; depends on the board""",
 gaps=dict(**{'equations.current_limit_setting':'the sheet has no equation; current_limit_vs_resistor holds its Figure 7'},discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature='The sheet has no figure of it.',rds_on_vs_vin='The sheet has no figure of it.'),
 curves=seen('p. 7 Figure 7','20:2.8 21.5:2.6 23.5:2.4 25.5:2.2 28:2 31:1.8 35:1.6 40:1.4 46.5:1.2 56:1 70:0.8 93:0.6','typical','current_limit_vs_resistor','rlimit_kohm','current_limit_A'),
 parts={'NCP383LMUAJAATXG':dict(pkg=dict(name='UDFN-10 (3 x 3 mm, case 517CC)',body_mm=[3,3,.55],lands_mm=rowgen.dual(10,2.68,.5,.62,.3,pad=(1.81,2.63)),loc='p. 10 soldering footprint: 3.30 over the rows, lands 0.62 x 0.30, pitch 0.50, pad 1.81 x 2.63 mm; lands 2 and 3 are drawn as one of 0.80'),
   pins='GND IN IN EN1 EN2 FLAG2 ILIM OUT2 OUT1 FLAG1 GND',notes=[LOW,'Leads 2 and 3 are tied in the package.'])})
F['onsemi/fpf1048'] = dict(maker='onsemi',family='onsemi FPF104x IntelliMAX, load switch',revision='November, 2021 - Rev. 2',summary='1.5 to 5.5 V, 3 A, 23 mOhm load switch with 2.7 ms rise and reverse blocking on and off',
 rows="""ambient_max_C|4|//85|1|operating ambient temperature, from -40 C|~
channels_count|1|/1/|1|one switch|~
vin_V|4|1.5//5.5|1|recommended operating range|~
vin_abs_max_V|4|-0.3//6.0|1|VIN, VOUT, ON
iout_max_A|4|//3.0|1|absolute maximum continuous current|~
rds_on_mohm|5|/23.0/30.0|1|VIN 4.5 V, 1 A, 25 C
vin_at_V|5|/4.5/|1|input of rds_on_mohm
rds_on_5V5_mohm|5|/21.0/28.0|1|VIN 5.5 V, 1 A, 25 C
rds_on_1V8_mohm|5|/41.0/|1|VIN 1.8 V, 250 mA, 25 C|~
rds_on_1V5_mohm|5|/90.0/110.0|1|VIN 1.5 V, 250 mA, 25 C
quiescent_uA|5|//11|1|on, no load|~
shutdown_uA|5|//1|1|off, output open|~
switch_leakage_uA|5|/0.2/4.0|1|off, output at ground
reverse_leakage_uA|5|//2|1|into the output at 4.5 V, input at ground, off|~
reverse_threshold_mV|5|/45/|1|VOUT - VIN|~
reverse_response_us|5|/4/|1|VOUT - VIN 100 mV, on|~
en_high_V|5|1.15//|1||~
en_low_V|5|//0.65|1|VIN 1.8 V or more; 0.60 V below|~
rise_time_us|5|/2.7/|1000|VIN 4.5 V, 5 ohm, 100 uF|~
turn_on_us|5|/4.4/|1000|VIN 4.5 V, 5 ohm, 100 uF|~
theta_ja_K_W|4|//110|1|WLCSP-6, note 6; 85 on the board of note 5|~""",
 gaps=dict(current_limit_A=NOLIM,discharge_ohm='The data sheet describes no output discharge.',tj_max_C='The sheet gives the ambient range (-40 to 85 C) and the storage junction temperature of 150 C only.'),
 curves={**tab(5,'1.5:90 1.8:41 2.5:30 3.3:26 4.5:23 5.5:21','typical, 25 C, 250 mA to 1.8 V, 500 mA to 3.3 V, 1 A above'),**seen('p. 6 Figure 9, 5.5 V curve','-40:16.1 0:17.8 37:19.5 60:20.8 90:22.4','typical, VIN 5.5 V, 1 A')},
 ambiguities=[('figure','rds_on_1V5_mohm rds_on_5V5_mohm rds_on_vs_vin rds_on_vs_temperature','The table gives 90 mOhm typ at 1.5 V and 21 at 5.5 V, 25 C; Figures 9 and 10 draw 68 and 19.','the table in the rows and in rds_on_vs_vin, the figure in rds_on_vs_temperature')],
 parts={'FPF1048BUCX':dict(pkg=dict(name='WLCSP-6 (1.46 x 0.96 mm, case 567RM)',body_mm=[1.46,.96,.625],lands_mm=[[f'{r}{c+1}',.5*c-.25,.5*i-.5,.25,.25] for i,r in enumerate('ABC') for c in (0,1)],loc='p. 12 land pattern, round lands of 0.250 mm'),pins='A1=OUT A2=IN B1=OUT B2=IN C1=GND C2=ON')})
F['onsemi/fpf2595-d'] = dict(maker='onsemi',family='onsemi FPF25xx IntelliMAX, protected load switch',revision='April, 2022 - Rev. 2',summary='2.5 to 5.5 V, 3.5 A, 35 mOhm load switch with adjustable current limit, 28 V tolerant output, output overvoltage lockout and reverse blocking',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.0|1|VIN, ON, FLAGB, ISET; the output stands 28 V
iout_max_A|4|//3.9|1|absolute maximum continuous current, TJ 85 C|~
rds_on_mohm|5|/35/50|1|VIN 5 V, 1 A, 25 C
vin_at_V|5|/5.0/|1|input of rds_on_mohm
rds_on_3V7_mohm|5|/40/55|1|VIN 3.7 V, 1 A, 25 C
quiescent_uA|5|/65/100|1|on, no load
shutdown_uA|5|/1/2|1|off, output open
switch_leakage_uA|5|/0.1/4.0|1|VIN 5.5 V, output at ground, off
reverse_leakage_uA|5|/7/|1|VOUT 5.5 V, off|~
reverse_threshold_mV|5|/50/|1|VOUT - VIN|~
reverse_response_us|5|/2/|1|VIN 5 V|~
current_limit_A|5|900/1000/1100|0.001|VIN 5 V, RSET 1070 ohm
current_limit_set_A|7|100//3500|0.001|typical limits of the table, RSET 11900 to 290 ohm|~
limit_response_us|5|/7/|1||~
en_high_V|5|1.15//|1||~
en_low_V|5|//0.65|1||~
output_ovp_V|5|5.50/5.80/6.00|1|VOUT rising
rise_time_us|6|/0.77/|1000|VIN 5 V, 1 uF, 100 ohm|~
turn_on_us|6|/1.46/|1000|VIN 5 V, 1 uF, 100 ohm|~
uvlo_rising_V|5|/2.4/|1||~
uvlo_falling_V|5|/2.2/|1||~
tsd_C|5|/150/|1||~
tsd_hysteresis_C|5|/20/|1||~
tj_max_C|4|-40//+150|1|operating junction temperature|~
theta_ja_K_W|4|/84.1/|1|2S2P JEDEC board, 1 in2 of 2 oz copper|~""",
 gaps=dict(discharge_ohm='Page 1: no output discharge during the off state.',rds_on_vs_temperature='The sheet has no figures of characteristics.'),
 curves={**tab(5,'3.7:40 5:35','typical, 1 A, 25 C'),**tab(7,'290:3500 340:3000 415:2500 520:2000 700:1500 850:1250 1070:1000 1350:800 1850:600 2300:500 2800:400 3800:300 5900:200 11900:100','typical','current_limit_vs_resistor','rset_ohm','current_limit_mA')},
 equations={'current_limit_setting':('RSET = (798439/ILIM)^1.044, ohm with ILIM in mA','p. 7 current limit threshold equation, equation 1','1000 mA gives 1071 ohm; the table has 1070 ohm')},
 parts={'FPF2595UCX':dict(pkg=dict(name='WLCSP-12 (1.8 x 1.3 mm, case 567RA)',body_mm=[1.8,1.3,.533],lands_mm=[[f'{r}{c+1}',.4*c-.4,.4*i-.6,.215,.215] for i,r in enumerate('ABCD') for c in (0,1,2)],loc='p. 9 land pattern, round lands of 0.215 mm'),pins='A1=IN A2=GND A3=OUT B1=IN B2=GND B3=OUT C1=IN C2=GND C3=OUT D1=OCFLAGB D2=ISET D3=ON')})
F['onsemi/fpf2895'] = dict(maker='onsemi',family='onsemi FPF28xx IntelliMAX, protected load switch',revision='March, 2024 - Rev. 2',summary='4 to 22 V, 5 A, 27 mOhm load switch with adjustable current limit, selectable overvoltage lockout, reverse blocking and selectable polarity of the enable pin',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|4.0//22.0|1|recommended operating conditions
vin_abs_max_V|4|-0.3//28.0|1|VIN, VOUT; the other pins 6 V
iout_max_A|1|//5|1|rated current; 5.5 A absolute maximum|~
rds_on_mohm|4|/27/39|1|VIN 5, 12 and 20 V, 1 A, 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
quiescent_uA|4|/270/330|1|VIN 5 V, on, no load; 300 typ at 12 V, 350 at 20 V
shutdown_uA|4|/75/100|1|VIN 5.5 V, off, output at ground
reverse_leakage_uA|5|//2|1|into the output at 5 V, input at ground, off|~
reverse_threshold_mV|5|/25/40|1|VOUT - VIN
reverse_response_us|5|/5/|1|VIN 5 V|~
current_limit_A|4|2.7/3.0/3.3|1|VIN 5 V, VOUT 4 V, RSET 1.48 kohm, -40 to 85 C
current_limit_set_A|6|500//4000|0.001|typical limits of the table, RSET 8.89 to 1.11 kohm; page 1 says 500 mA to 5 A|~
limit_response_us|5|/20/|1|moderate overcurrent; 5 us into a hard short|~
en_high_V|4|1.2//|1|ON; active high while POL is low, active low while POL is high or open|~
en_low_V|4|//0.4|1|ON|~
vin_ovp_V|5|22.54/23.00/23.46|1|VIN rising, OV1 and OV2 low; 10 V with OV2 high, 14 V with OV1 high, 5.95 V with both high
overvoltage_response_us|5|//150|0.001|100 ohm, no capacitor|~
rise_time_us|5|/1/|1000|100 ohm, 1 uF|~
turn_on_us|5|/2/|1000|100 ohm, 1 uF|~
uvlo_rising_V|5|/2.70/2.95|1|
uvlo_falling_V|5|/2.5/|1||~
tsd_C|5|/150/|1||~
tsd_hysteresis_C|5|/20/|1||~
tj_max_C|4|//+150|1|operating junction temperature|~
theta_ja_K_W|4|//60|1|1 in2 of 2 oz copper|~""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature='The sheet has no figures of characteristics.'),
 curves={**tab(4,'5:27 12:27 20:27','typical, 1 A, 25 C'),**tab(6,'1.11:4000 1.27:3500 1.48:3000 1.78:2500 2.22:2000 2.96:1500 4.45:1000 5.56:800 8.89:500','typical','current_limit_vs_resistor','rset_kohm','current_limit_mA')},
 equations={'current_limit_setting':('RSET = 4448.6/ILIM, kohm with ILIM in mA','p. 6 setting current limit, equation 1','3000 mA gives 1.48 kohm, as in the table')},
 parts={'FPF2895UCX':dict(pkg=dict(name='WLCSP-24 (2.6 x 1.67 mm, case 567TQ)',body_mm=[2.6,1.67,.612],lands_mm=[[f'{r}{c+1}',.4*c-.6,.4*i-1,.23,.23] for i,r in enumerate('ABCDEF') for c in range(4)],loc='p. 10 land pattern, round lands of 0.230 mm; body length and width from the title'),
   pins='A1=NC A2=ON A3=FLAGB A4=POL B1=GND B2=OC_MODE B3=OV1 B4=GND C1=ISET C2=OUT C3=IN C4=OV2 D1=OUT D2=OUT D3=IN D4=IN E1=OUT E2=OUT E3=IN E4=IN F1=OUT F2=OUT F3=IN F4=IN',notes=[NOTREC])})


# --- Texas Instruments: more USB power switches, eFuses and load switches
rowgen.PADS['RXP'] = ('RXP0008A','WQFN-HR-8 (RXP0008A)',[1.25,1.5,.8],[['1',-.6,-.5,.45,.25],['2',-.475,0,.7,.25],['3',-.6,.5,.45,.25],['4',0,.6625,.25,.575],['5',.6,.5,.45,.25],['6',.475,0,.7,.25],['7',.6,-.5,.45,.25],['8',0,-.6625,.25,.575]],'1.2 0.95 0.45 0.25 0.5 0.7 1.325 0.575')
rowgen.PADS['RXN'] = ('RXN0008A','WQFN-HR-8 (RXN0008A)',[1.25,1.25,.8],[['1',-.4,-.6,.2,.45],['2',-.475,0,.7,.25],['3',-.4,.6,.2,.45],['4',0,.6,.2,.45],['5',.4,.6,.2,.45],['6',.475,0,.7,.25],['7',.4,-.6,.2,.45],['8',0,-.6,.2,.45]],'0.4 0.2 0.45 0.7 0.25 1.2 0.95')
rowgen.PADS['RGEM'] = ('RGE0024M','VQFN-24 with two pads (RGE0024M)',[4,4,1],[[str(i+1),-1.9125,.5*i-1.25,.575,.24] for i in range(6)]+[[str(i+7),.5*i-1.25,1.9125,.24,.575] for i in range(6)]+[[str(i+13),1.9125,1.25-.5*i,.575,.24] for i in range(6)]+[[str(i+19),1.25-.5*i,-1.9125,.24,.575] for i in range(6)]+[['25',0,-.625,2.7,1.45],['26',0,.925,2.7,.85]],'3.825 0.575 0.24 0.5 2.7 1.45 0.85 0.625 0.925')
DDAPAD = lambda page:dict(name='HSOIC-8 with pad (DDA, R-PDSO-G8)',body_mm=[4.9,3.9,1.7],lands_mm=rowgen.dual(8,5.75,1.27,2.2,.5,pad=(2.95,4.9)),loc=f'p. {page} land pattern data of DDA (R-PDSO-G8), a drawing without text: rows 5.75 apart, lands 2.2 x 0.5, pad copper 4.90 x 2.95 of which 3.10 x 2.40 is open')
SO16D = dict(name='SOIC-16 (D)',body_mm=[9.9,3.91,1.75],loc='p. 1 package size 9.90 x 3.91 mm',nolands='the sheet has the land pattern of the 8-lead D package and none of the 16-lead one')


def tps20xxb(ch,low,pkg):
    """TPS2041B to TPS2054B: number of switches, enable level, package. Supply currents and lockout differ with both."""
    dbv = pkg=='DBV5'
    fine = ch>2 or pkg=='DRB'                 # the older chip of the sheet: lockout 2.5 V max and an overcurrent trip row
    iq = {1:'/75/95',2:'/50/70' if fine else '/95/120',3:'/65/90',4:'/75/110'}[ch]
    page = 8 if ch<3 else 9
    pins = ('OUT GND OC EN IN' if dbv else 'GND IN IN EN OC OUT OUT OUT') if ch==1 else 'GND IN EN1 EN2 OC2 OUT2 OUT1 OC1' if ch==2 else \
        'GND IN1 EN1 EN2 GND IN2 EN3 NC NC NC OUT3 OC3 OC2 OUT2 OUT1 OC1' if ch==3 else 'GND IN1 EN1 EN2 GND IN2 EN3 EN4 OC4 OUT4 OUT3 OC3 OC2 OUT2 OUT1 OC1'
    th = {'DBV5':('208.6','122.9','37.8'),'D8':('119.3','67.6','59.6'),'D16':('81.6','42.7','39.1'),'DGNK':('53.6','58.7','35.5','6.7'),'DRB':('47.5','53','14.2','7.3')}[pkg]
    out = dict(pkg=SO16D if pkg=='D16' else pkg,pins=pins,notes=[LOW] if low else [],
      what=f'0.5 A {("","dual ","triple ","quad ")[ch-1]}power switch with fixed current limit, enabled by a {"low" if low else "high"} level',
      rows=f"""channels_count|1|/{ch}/|1|{"one switch" if ch==1 else "two switches, one input" if ch==2 else f"{ch} switches, two inputs"}|~
quiescent_uA|{page}|{iq}|1|VIN 5.5 V, no load, {"on" if ch==1 else "all on"}, 25 C
shutdown_uA|{page}|/0.5/{1 if ch<3 else 2}|1|VIN 5.5 V, no load, 25 C; {5 if ch<3 else 10} max to 125 C
reverse_leakage_uA|{page}|/{0 if ch==1 else 0.2}/|1|into the output, VOUT 5.5 V, input at ground, 25 C
uvlo_rising_V|9|2//{2.5 if fine else 2.6}|1|the sheet prints it as the low-level input voltage of the lockout
"""+('rds_on_mohm|8|/95/140|1|VIN 5 V or 3.3 V, 0.5 A, -40 to 125 C\nrds_on_hot_mohm|8|//140|1|VIN 5 V or 3.3 V, 0.5 A, -40 to 125 C\n' if dbv else
     'rds_on_mohm|8|/70/135|1|VIN 5 V or 3.3 V, 0.5 A, -40 to 125 C\nrds_on_hot_mohm|8|//135|1|VIN 5 V or 3.3 V, 0.5 A, -40 to 125 C\n')+ti(th[0],7,pkg,*th[1:])
      +('\ncurrent_limit_A|8|/1.55/2|1|overcurrent trip threshold, load rising at 100 A/s as printed|~' if pkg=='DRB' else ''),gaps={})
    if pkg=='D16':
        out['pad'] = ''                        # the pad of the family is that of the DGN and DRB packages
    if dbv:
        out['gaps']['rds_on_vs_vin'] = 'The table gives this package one row for 3.3 and 5 V.'
    else:
        out['curves'] = tab(8,'2.7:75 3.3:70 5:70','typical, 0.5 A; the 3.3 and 5 V values are one row')
    if dbv and not low:
        out['curves'] = seen('p. 15 Figure 6-33, 5 V curve','-40:70.5 27:89 84:106 124:119','typical, DBV package, 0.5 A; x = junction temperature')
    elif dbv:
        out['gaps']['rds_on_vs_temperature'] = 'Figure 6-33, of the DBV package, is headed for the TPS2051B and TPS2052B; Figure 6-11 names no package and starts from 70 mOhm.'
    else:
        out['figures'] = []
        out['curves'].update(seen('p. 15 Figure 6-34, 5 V curve','-40:60 28:77 84:90.5 124:101','typical, 0.5 A; x = junction temperature') if ch==2 and not low and pkg=='D8' else
                             seen('p. 11 Figure 6-11, 5 V curve','-40:59 0:67.5 25:73 60:82.5 90:91.5 125:103','typical, 0.5 A; x = junction temperature'))
    return out


F['ti/tps2051b'] = dict(maker=TI,family='Texas Instruments TPS20xxB, USB power switch',summary='2.7 to 5.5 V, {what}',
 rows="""vin_V|7|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|7|-0.3//6|1|IN, OUT, EN, OC
iout_max_A|7|0//500|0.001|recommended continuous current of one switch
vin_at_V|8|/5/|1|input of rds_on_mohm
en_high_V|8|2//|1|
en_low_V|8|//0.8|1|
current_short_A|8|0.75/1/1.25|1|VIN 5 V, enabled into a short, 25 C
rise_time_us|8|/0.6/1.5|1000|VIN 5.5 V, 1 uF, 10 ohm, 25 C
turn_on_us|8|//3|1000|100 uF, 10 ohm
uvlo_hysteresis_mV|9|/75/|1|25 C
fault_delay_ms|9|4/8/15|1|
tsd_C|9|135//|1|acts under overcurrent only
tsd_hysteresis_C|9|/10/|1|
tj_max_C|7|-40//125|1|recommended operating junction temperature""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.'),
 parts={f'TPS20{l}{ch}B{k}R':tps20xxb(ch,l=='4',pkg) for ch in (1,2,3,4) for l in '45' for k,pkg in ({1:(('DBV','DBV5'),('DGN','DGNK'),('D','D8')),2:(('DGN','DGNK'),('D','D8'),('DRB','DRB'))}.get(ch,(('D','D16'),)))})

DGKE = dict(name='VSSOP-8 (DGK, S-PDSO-G8)',body_mm=[3,3,1.1],lands_mm=rowgen.dual(8,4.4,.65,1.45,.45),loc='p. 26 land pattern data of DGK (S-PDSO-G8), a drawing without text: rows 4.4 apart, lands 1.45 x 0.45, pitch 0.65 mm')
rowgen.PADS['DGNC'] = ('DGN0008C','HVSSOP-8 with pad (DGN0008C)',[3,3,1.1],rowgen.dual(8,4.4,.65,1.4,.45,pad=(2,3)),'1.4 0.45 0.65 4.4 2 3')
F['ti/tps2068e'] = dict(maker=TI,family='Texas Instruments TPS20xxE, USB power switch',summary='2.7 to 5.5 V, {what} level, with output discharge',
 rows="""channels_count|3|/1/|1|one switch|~
vin_V|5|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|IN, OUT, EN, FLT
vin_at_V|6|/5/|1|the row of rds_on_mohm is for 5 V or 3.3 V
rds_on_mohm|6|/70/105|1|VIN 5 V or 3.3 V, rated current, -40 to 125 C
rds_on_hot_mohm|6|//105|1|VIN 5 V or 3.3 V, rated current, -40 to 125 C
rise_time_us|6|/0.6/1.5|1000|VIN 5.5 V, 1 uF, 10 ohm, 25 C
turn_on_us|7|//3|1000|100 uF, 10 ohm|~
discharge_ohm|7|400/500/810|1|VIN and VOUT 5 V, disabled
limit_response_us|7|/1.5/|1|VIN 5 V, 50 mOhm short
quiescent_uA|7|/93/118|1|VIN 5.5 V, no load
shutdown_uA|7|/0.5/1|1|VIN 5.5 V, no load, 25 C; 5 max to 125 C
switch_leakage_uA|7|//1|1|output at ground, disabled
reverse_leakage_uA|7|/0/|1|into the output, VOUT 5.5 V, input at ground, 25 C
uvlo_rising_V|7|2//2.6|1|
uvlo_hysteresis_mV|7|/75/|1|25 C
fault_delay_ms|7|6/8/12|1|
tsd_C|7|155/175/195|1|not in current limit
tsd_limit_C|7|135/155/175|1|in current limit
tsd_hysteresis_C|7|/10/|1|
tj_max_C|5|-40//125|1|recommended operating junction temperature""",
 curves={**tab(6,'2.7:70 3.3:70 5:70','typical, rated current; the 3.3 and 5 V values are one row'),**seen('p. 11 Figure 6-16, 5 V curve','-40:57 27:69.5 85:82 125:91.5','typical; x = junction temperature')},
 parts={f'TPS{n}E{k}R':dict(pkg=pkg,pins='OUT GND FLT EN IN' if k=='DBV' else 'GND IN IN EN FLT OUT OUT OUT',notes=[LOW] if low else [],what=f'{a} A power switch with fixed current limit, enabled by a {"low" if low else "high"}',
          rows=f'iout_max_A|5|//{a}|1|recommended continuous current\ncurrent_short_A|7|{lim}|1|VIN 5 V, enabled into a short, 25 C\n'
               +('en_high_V|6|1.75//|1|VIN 2.7 to 5.5 V; 1.6 up to 5.0 V, 1.5 up to 3.5 V\nen_low_V|6|//0.8|1|\n' if n=='2001' else 'en_high_V|6|1.8//|1|\nen_low_V|6|//0.8|1|\n')
               +ti(*{'DBV':('184.6',6,'DBV','92.6','59.9'),'DGN':('51.7',6,'DGN','82.7','25.2','6.4'),'DGK':('169.6',6,'DGK','65.5','90.5')}[k]))
        for n,low,a,lim in (('2068',1,'1.5','1.71/2.13/2.55'),('2069',0,'1.5','1.71/2.13/2.55'),('2000',1,'2','2.24/2.8/3.36'),('2001',0,'2','2.24/2.8/3.36'))
        for k,pkg in (('DBV','DBV5'),('DGN','DGNC'),('DGK',DGKE)) if k!='DGK' or a=='2'})

F['ti/tps22942'] = dict(maker=TI,family='Texas Instruments TPS2294x, current-limited load switch',summary='1.62 to 5.5 V, 0.4 ohm P-channel load switch with a fixed current limit of {what}',
 rows="""ambient_max_C|4|//85|1|operating ambient temperature, from -40 C|~
channels_count|3|/1/|1|one switch|~
vin_V|4|1.62//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, ON
rds_on_mohm|4|/0.4/0.5|1000|VIN 5.5 V, 20 mA, 25 C
vin_at_V|4|/5.5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//0.6|1000|VIN 5.5 V, 20 mA, -40 to 85 C|~
rds_on_3V3_mohm|4|/0.5/0.6|1000|VIN 3.3 V, 20 mA, 25 C
rds_on_1V8_mohm|4|/0.8/0.9|1000|VIN 1.8 V, 20 mA, 25 C
quiescent_uA|4|/40/80|1|no load
shutdown_uA|4|//1|1|VIN 3.6 V, output open|~
switch_leakage_uA|4|//1|1|VIN 3.6 V, output at ground|~
en_high_V|5|1.4//|1|VIN 3.3 V; 1.1 at 1.8 V, 1.7 at 5.5 V
en_low_V|5|//0.8|1|VIN 3.3 V; 0.5 at 1.8 V, 0.9 at 5.5 V
uvlo_rising_V|5|1.32/1.42/1.52|1|
uvlo_hysteresis_mV|5|/45/|1|
rise_time_us|5|/10/|1|VIN 3.3 V, 500 ohm, 0.1 uF
turn_on_us|5|/60/|1|VIN 3.3 V, 500 ohm, 0.1 uF
turn_off_us|5|/30/|1|VIN 3.3 V, 500 ohm, 0.1 uF
limit_response_us|5|/9/|1|VIN 3.3 V, moderate overcurrent; 4 us into a hard short
tsd_C|4|/140/|1|
tsd_hysteresis_C|4|/10/|1|
"""+ti('294',4,'DCK','59.2','95.4'),
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',tj_max_C='"Internally limited": the tables run to 85 C ambient, the shutdown is at 140 C.',reverse_leakage_uA=NORCB),
 curves={**seen('p. 6 Figure 1','1.62:870 2:695 2.5:580 3:515 3.5:470 4:440 4.5:415 5:402 5.5:388','typical','rds_on_vs_vin','vin_V'),**seen('p. 6 Figure 2, 3.3 V curve','-40:390 -10:440 25:493 50:523 85:568','typical, VIN 3.3 V')},
 parts={f'TPS2294{n}DCKR':dict(pkg='DCK',pins='VOUT GND OC ON VIN',what=f'{i} mA minimum, enabled by a {"low" if low else "high"} level, {"off 10 ms after an overload and on again 80 ms later" if re else "which it holds until the overload ends"}',
          notes=['The switch is on while ON is low: en_low_V enables it and en_high_V disables it.'] if low else [],
          rows=f'iout_max_A|4|//{i}|0.001|lowest current limit; the sheet rates no other load current|~\ncurrent_limit_A|4|{lim}|0.001|VIN 3.3 V, VOUT 3 V'+('\nfault_delay_ms|5|5/10/20|1|blanking time before the switch turns off\nretry_ms|5|40/80/160|1|automatic restart' if re else ''))
        for n,i,low,re,lim in ((1,40,1,1,'40/65/80'),(2,100,1,1,'100/150/200'),(3,40,0,0,'40/65/80'),(4,100,0,0,'100/150/200'),(5,100,0,1,'100/150/200'))})

F['ti/tps27081a'] = dict(maker=TI,family='Texas Instruments TPS27081A, load switch',summary='1 to 8 V, 3 A, 32 mOhm P-channel load switch with its N-channel driver, both ends of the gate on pins',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|1//8|1|recommended operating conditions
vin_abs_max_V|3|-0.1//8|1|VIN and VOUT to pin R2
iout_max_A|3|//3|1|maximum continuous drain current at TJ 105 C
iout_pulse_A|3|//9.5|1|below 300 us, 2 % duty cycle, TJ 105 C
rds_on_mohm|5|/32/55|1|gate drive 4.5 V, 3 A, typ at 25 C, max to 105 C
rds_on_hot_mohm|5|//55|1|gate drive 4.5 V, 3 A, -40 to 105 C
vin_at_V|5|/4.5/|1|gate to source voltage of rds_on_mohm, which is the input voltage with R2 at ground
rds_on_1V8_mohm|5|/82/147|1|gate drive 1.8 V, 2 A
shutdown_uA|5|/0.15/0.75|1|VIN 8 V, off, 10 kohm from VIN to R1/C1, 25 C
en_high_V|5|1//|1|ON/OFF, VIN 5 V
en_low_V|5|//0.3|1|ON/OFF, VIN 5 V, 25 C; 0.2 at 85 C
rise_time_us|11|/1.44/|1|VIN 5 V, R1 10 kohm, R2 1 kohm, C1 1000 pF, 10 uF load|~
tj_max_C|4|-40//105|1|recommended operating junction temperature; 150 absolute maximum
theta_ja_K_W|4|/105/|1|DDC, JEDEC board
theta_jc_top_K_W|4|/43/|1|DDC
theta_jb_K_W|4|/17.8/|1|DDC""",
 gaps=dict(quiescent_uA='The current while on is VIN over the external resistor R1 (plus R2): the part has no supply of its own.',current_limit_A=NOLIM,discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA=BODY,turn_on_us='Set by the external parts; see the rise time.',rds_on_vs_temperature='Figures 1 to 7 draw the voltage drop against the current at 25 and 85 C, with steps too coarse to divide by the current.'),
 curves=tab(5,'1.2:155 1.5:93 1.8:82 2.5:50 3:44 4.5:32','typical, 25 C, 0.5 to 3 A; x = gate drive, the input voltage with R2 at ground'),
 equations={'rise_time_setting':('tRISE = 3.9*R2*C1/VIN^(2/3), s with ohm, F and V, 10 to 90 %; within 20 %, R1 above 10 times R2','p. 11 equation 3','R2 1 kohm, C1 1000 pF at 5 V gives 1.33 us; the table has 1.44')},
 parts={'TPS27081ADDCR':dict(pkg='DDC',pins='R2 VOUT VOUT VIN ON/OFF R1/C1')})

F['ti/tps25983'] = dict(maker=TI,family='Texas Instruments TPS25983, eFuse',summary='2.7 to 26 V, 18 A, 2.7 mOhm eFuse with adjustable current limit, blanking time, slew rate, voltage lockouts and retry, and a current monitor; {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|8|2.7//26|1|recommended operating conditions
vin_abs_max_V|7|-0.3//30|1|IN
iout_max_A|8|//18|1|recommended continuous switch current; the title of the sheet says 20 A
rds_on_mohm|9|/2.7/3.2|1|2 A, 25 C
vin_at_V|8|/12/|1|the table is for VIN 12 V
rds_on_hot_mohm|9|//4.5|1|2 A, -40 to 125 C
quiescent_uA|8|/800/1000|1|enabled
standby_uA|8|/204/300|1|EN/UVLO between its two thresholds
shutdown_uA|8|/3.7/15|1|EN/UVLO below its lower threshold
current_limit_A|9|7.1/8.13/8.96|1|RILIM 182 ohm
current_limit_set_A|9|2.03//17.526|1|typical limits of the table, RILIM 773 to 84 ohm|~
trip_current_A|9|/86.4/|1|fixed fast trip with PG high
limit_response_us|10|/588/|1|current limiter version; 0.4 us into a short|~
monitor_gain_uA_A|8|235.29/243/249.63|1|IMON, 3 A to 18 A
en_rising_V|9|1.18/1.2/1.23|1|EN/UVLO
en_falling_V|9|1.08/1.1/1.13|1|EN/UVLO
ovlo_rising_V|9|1.1/1.21/1.25|1|OVLO pin
ovlo_falling_V|9|1.08/1.1/1.125|1|OVLO pin
overvoltage_response_us|10|/2.6/|1|
uvlo_rising_V|8|/2.53/|1|IN
uvlo_falling_V|8|/2.42/|1|IN
rise_time_us|11|/2.097/|1000|VIN 12 V, dVdt open, 3.6 ohm, 1 mF
turn_on_us|11|/4.44/|1000|VIN 12 V, dVdt open, 3.6 ohm, 1 mF
turn_off_us|11|/6.955/|1|VIN 12 V, dVdt open, 3.6 ohm, 1 mF
slew_rate_V_us|10|/4.58/|0.001|VIN 12 V, dVdt open|~
tsd_C|10|/150/|1|
tsd_hysteresis_C|10|/10/|1|
tj_max_C|8|-15//125|1|recommended
"""+ti('34.6',8,'RGE','36.7','11.2','1.6'),
 gaps=dict(en_high_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',en_low_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',discharge_ohm='The data sheet describes no output discharge.',
           reverse_leakage_uA='No reverse blocking in the part; the BGATE pin can drive a second transistor for it.',rds_on_vs_vin='Figure 6-1 draws the curves from 3.3 to 24 V on top of each other.'),
 curves={**seen('p. 12 Figure 6-1, 12 V curve','-40:2.0 25:2.68 85:3.44 125:3.87','typical, VIN 12 V; x = junction temperature'),**tab(9,'84:17.526 100:14.729 182:8.13 300:4.98 773:2.03','typical','current_limit_vs_resistor','rilim_ohm','current_limit_A')},
 equations={'current_limit_setting':('RILIM = 1460/(ILIM - 0.11), ohm with ILIM in A','p. 23 equation 5','182 ohm gives 8.13 A, as in the table'),'rise_time_setting':('CdVdt = 4600/SR, pF with SR in V/ms','p. 22 equation 4','3300 pF gives 1.39 V/ms; the table has 1.15 at 12 V')},
 parts={f'TPS259830{k}NRGER':dict(pkg='RGEM',what=w,pins='IN IN IN GND GND EN/UVLO ITIMER ILIM IMON RETRY_DLY NRETRY OVLO PG GND dVdt/BGATE IN OUT OUT OUT OUT OUT OUT OUT OUT IN GND',
          notes=['Pad 25 is an input and pad 26 is ground: they are not one thermal pad.']) for k,w in (('O','a circuit breaker turns the switch off after the blanking time'),('L','an overload is held at the limit after the blanking time'))})

F['ti/tps2596'] = dict(maker=TI,family='Texas Instruments TPS2596, eFuse',summary='2.7 to 19 V, 2 A, 89 mOhm eFuse with adjustable current limit, slew rate and undervoltage lockout, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|5|2.7//19|1|recommended operating conditions
vin_abs_max_V|5|-0.3//21|1|IN; 22 V at 25 C
iout_max_A|5|//2|1|recommended continuous switch current
rds_on_mohm|7|/89/92.6|1|VIN above 4 V, 0.2 A, 25 C
vin_at_V|6|/12/|1|the table is for VIN 12 V
rds_on_hot_mohm|7|//131|1|VIN above 4 V, 0.2 A, -40 to 125 C
rds_on_low_vin_mohm|7|/97/99.8|1|VIN below 4 V, 0.2 A, 25 C
shutdown_uA|6|/0.4/1.132|1|VIN 4 V or more
current_limit_A|6|1.83/2.004/2.147|1|RILM 453 ohm
current_limit_set_A|6|0.125//2.004|1|typical limits of the table, RILM 7.87 kohm to 453 ohm|~
limit_response_us|8|/87/|1|from 20 % above the limit; 5 us into a short
monitor_gain_uA_A|6|635.77/657.15/684.05|1|ILM, 2 A
en_rising_V|7|1.18/1.2/1.22|1|EN/UVLO
en_falling_V|7|1.08/1.1/1.13|1|EN/UVLO
uvlo_rising_V|6|2.46/2.53/2.58|1|IN
uvlo_falling_V|6|2.36/2.42/2.46|1|IN
rise_time_us|8|/128.4/|1|VIN 12 V, dVdt open, 100 ohm, 1 uF
turn_on_us|8|/211.3/|1|VIN 12 V, dVdt open, 100 ohm, 1 uF
turn_off_us|8|/10.3/|1|VIN 12 V, dVdt open, 100 ohm, 1 uF
slew_rate_V_us|8|/75.1/|0.001|VIN 12 V, dVdt open
tsd_C|7|/157/|1|
tsd_hysteresis_C|7|/11.5/|1|
tj_max_C|5|-40//125|1|recommended
theta_ja_K_W|6|/52.7/|1|DDA, pad soldered; 119.8 without""",
 gaps=dict(en_high_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',en_low_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA=NORCB,rds_on_vs_vin='The table has two rows, below and above 4 V.'),
 curves={**seen('p. 10 Figure 7, 12 V curve','-40:67 25:88 85:108 125:123.5','typical, 200 mA; x = junction temperature'),**tab(6,'453:2.004 909:1.005','typical; 0.247 A at 3.83 kohm, 0.125 A at 7.87 kohm','current_limit_vs_resistor','rilm_ohm','current_limit_A')},
 equations={'current_limit_setting':('RILM = 903/(ILIM - 0.0112), ohm with ILIM in A','p. 22 equation 5','453 ohm gives 2.005 A; the table has 2.004'),'rise_time_setting':('CdVdt = 42000/SR, pF with SR in mV/us','p. 22 equation 4','3300 pF gives 12.7 mV/us; the table has 13.6 at 12 V')},
 parts={f'TPS2596{a}{b}DDAR':dict(pkg=DDAPAD(46),pins='GND dVdt EN/UVLO IN OUT FLT ILM '+('OVCSEL' if a=='2' else 'OVLO')+' GND',
          what=('output clamp of 3.8, 5.7 or 13.8 V' if a=='2' else 'adjustable overvoltage lockout')+(', stays off after overheating' if b=='0' else ', tries again after overheating'),
          rows='quiescent_uA|6|/206/266|1|enabled, 12 V\nclamp_V|6|12.97/13.77/14.52|1|clamp threshold, OVCSEL open; 5.69 typ with 400 kohm, 3.83 with ground\noverload_clamp_response_us|8|/5/|1|2 A' if a=='2' else
               'quiescent_uA|6|/193/259|1|enabled, 12 V\novlo_rising_V|7|1.17/1.2/1.22|1|OVLO pin\novlo_falling_V|7|1.08/1.1/1.13|1|OVLO pin\novervoltage_response_us|8|/1.3/|1|',
          notes=['With a clamp the input should stay below the selected clamp voltage in normal operation (p. 5 note 1).'] if a=='2' else []) for a in '23' for b in '01'})

F['ti/tps22992'] = dict(maker=TI,family='Texas Instruments TPS2299x, load switch',summary='{what} to 5.5 V, 6 A, 8.7 mOhm load switch with bias supply, adjustable rise, power good, short-circuit limit and discharge pin',
 rows="""ambient_max_C|5|//125|1|operating ambient temperature, from -40 C|~
channels_count|1|/1/|1|one switch|~
vin_abs_max_V|5|-0.3//6|1|VIN, VBIAS, ON, PG, QOD
vbias_V|5|1.5//5.5|1|VBIAS; the input stays at or below it
iout_max_A|5|//6|1|absolute maximum current
rds_on_mohm|6|/8.7/|1|VIN 5 V, VBIAS 5 V, 25 C
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//14|1|VIN 5 V, VBIAS 5 V, -40 to 125 C|~
shutdown_uA|6|/0.1/|1|VBIAS 5 V, 25 C; 0.36 max to 125 C|~
switch_leakage_uA|6|//0.1|1|VIN, off, -40 to 125 C|~
en_high_V|5|0.8//5.5|1|
en_low_V|5|0//0.35|1|
current_short_A|6|/1.5/|1|output below the short detection threshold|~
current_limit_A|6|/11/|1|output less than 1.5 V below the input, VBIAS 5 V|~
short_threshold_V|6|/0.45/|1|VOUT rising; 0.35 falling|~
limit_response_us|6|/5/|1|short circuit|~
discharge_ohm|6|/25/|1|QOD pin, 25 C; 100 max to 125 C|~
rise_time_us|8|/1430/|1|VIN and VBIAS 5 V, CT 1000 pF, 10 ohm, 10 uF
turn_on_us|8|/1980/|1|VIN and VBIAS 5 V, CT 1000 pF, 10 ohm, 10 uF
turn_off_us|8|/15.3/|1|VIN and VBIAS 5 V, CT 1000 pF, 10 ohm, 10 uF
tsd_C|6|/170/|1|
tsd_hysteresis_C|6|/20/|1|""",
 gaps=dict(tj_max_C='"Internally limited": the tables run to 125 C ambient, the shutdown is at 170 C.',reverse_leakage_uA=NORCB,rds_on_vs_temperature='Figure 7-3 against the bias voltage has curves at -40, 25, 85 and 125 C: rds_on_vs_bias is the one at 25 C.'),
 curves={**tab(6,'0.8:8.7 1.2:8.7 1.8:8.7 3.3:8.7 5:8.7','typical, VBIAS 5 V, 25 C'),**seen('p. 11 Figure 7-3, 25 C curve','1.5:12.7 2.5:8.8 3.3:8.3 5.5:8','typical, VIN = VBIAS, 200 mA, 25 C','rds_on_vs_bias','vbias_V')},
 equations={'rise_time_setting':('tR = VIN*(0.27*CT + 25.5) + 24.9, us with V and pF','p. 15 equation 1','CT 1000 pF at 5 V gives 1502 us; the table has 1430')},
 parts={'TPS22992RXPR':dict(pkg='RXP',what='0.1',pins='VBIAS VIN PG GND QOD VOUT CT ON',rows='vin_V|5|0.1//VBIAS|1|recommended\nquiescent_uA|6|/10/|1|VBIAS 5 V, 25 C; 20 max to 125 C|~\ntheta_ja_K_W|5|/110.0/|1|RXP, JEDEC board'.replace('0.1//VBIAS|1|recommended','0.1//5.5|1|recommended, up to VBIAS|~')),
        'TPS22992SRXNR':dict(pkg='RXN',what='1',pins='VBIAS VIN PG GND QOD VOUT CT ON',rows='vin_V|5|1//5.5|1|recommended, up to VBIAS|~\nquiescent_uA|6|/30/|1|VBIAS 5 V, 25 C; 50 max to 125 C; the comparison table on p. 3 says 40|~\ntheta_ja_K_W|5|/119.4/|1|RXN, JEDEC board')})

F['ti/tps25221'] = dict(maker=TI,family='Texas Instruments TPS25221, USB power switch',summary='2.5 to 5.5 V, 2 A, 70 mOhm power distribution switch with adjustable current limit, enabled by a high level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|IN, OUT, EN, FAULT, ILIM; -6 to 6 V from IN to OUT
iout_max_A|4|0//2|1|recommended continuous output current
en_high_V|4|1.7//|1|
en_low_V|4|//0.66|1|
quiescent_uA|5|/75/90|1|VIN 5.5 V, RILIM 20 kohm, no load
shutdown_uA|5|/0.02/0.5|1|VIN 5.5 V, RILIM 20 kohm, no load
current_limit_A|5|2585/2720/2850|0.001|RILIM 20 kohm, 25 C
current_limit_set_A|5|275//2720|0.001|typical limits of the table, RILIM 210 to 20 kohm|~
limit_response_us|5|/1.5/|1|VIN 5 V, short circuit
uvlo_rising_V|5|/2.37/2.47|1|
uvlo_hysteresis_mV|5|/45/|1|25 C
fault_delay_ms|5|6/8/12|1|overcurrent
tsd_C|5|/165/|1|
tsd_limit_C|5|/145/|1|in current limit
tsd_hysteresis_C|5|/20/|1|
rise_time_us|5|/0.55/0.95|1000|VIN 5.5 V, 1 uF, 100 ohm
turn_on_us|5|//3|1000|1 uF, 100 ohm|~
turn_off_us|5|//0.7|1000|1 uF, 100 ohm|~
tj_max_C|4|-40//125|1|recommended""",
 gaps=dict(vin_at_V='The table names no input voltage: rds_on_mohm holds over the recommended 2.5 to 5.5 V.',rds_on_vs_vin='The table and the figures give no resistance against the input voltage.',discharge_ohm='Page 3: no output discharge.',reverse_leakage_uA=NORCB),
 curves=tab(5,'20:2720 30:1820 80:690 210:275','typical, 25 C','current_limit_vs_resistor','rilim_kohm','current_limit_mA'),
 equations={'current_limit_setting':('IOS(nom) = 55960/RILIM^1.004, min 56850/RILIM^1.033, max 52640/RILIM^0.97, mA with RILIM in kohm','p. 13 equation 1','RILIM 20 kohm gives 2765 mA nominal; the table has 2720')},
 parts={'TPS25221DBVR':dict(pkg='DBV6',pins='IN GND EN FAULT ILIM OUT',rows='rds_on_mohm|5|/70/80|1|25 C\nrds_on_hot_mohm|5|//110|1|-40 to 125 C\n'+ti('193.2',4,'DBV','127.1','65.6'),curves=seen('p. 9 Figure 18, DBV curve','-40:57 50:78 125:95','typical; x = junction temperature')),
        'TPS25221DRVR':dict(pkg='DRV',pins='OUT ILIM FAULT EN GND IN',pad='GND',rows='rds_on_mohm|5|/70/92|1|25 C\nrds_on_hot_mohm|5|//122|1|-40 to 125 C\n'+ti('83',4,'DRV','100.5','46.5','24.4'),curves=seen('p. 9 Figure 18, DRV curve','-40:56 50:76 125:92','typical; x = junction temperature'))})

F['ti/lm3526'] = dict(maker=TI,family='Texas Instruments LM3526, USB power switch',summary='2.7 to 5.5 V, dual 0.5 A, 100 mOhm power switch with fixed current limit, enabled by a {what} level',
 rows="""channels_count|1|/2/|1|two switches, one input|~
vin_V|3|2.7//5.5|1|operating ratings
vin_abs_max_V|3|-0.3//6|1|supply and outputs; the other pins 5.5 V
iout_max_A|3|0.5//|1|continuous current of each output, printed as a minimum
rds_on_mohm|3|/100/140|1|VIN 5 V, 500 mA, each switch
vin_at_V|3|/5/|1|input of rds_on_mohm
rds_on_2V7_mohm|3|/110/180|1|VIN 2.7 V, 500 mA, each switch
quiescent_uA|3|/115/200|1|on
shutdown_uA|3|/0.2/1|1|off, 25 C; 2 max to 85 C
switch_leakage_uA|3|/0.01/10|1|outputs, off
current_short_A|3|/1/1.5|1|enabled into a load, VOUT 0.1 V
current_limit_A|3|0.5/1.2/1.9|1|enabled into a load, VOUT 4.0 V
trip_current_A|3|/2.2/3.2|1|overcurrent threshold
en_high_V|3|2.4//|1|1.9 typ|~
en_low_V|3|//0.8|1|1.7 typ|~
uvlo_rising_V|3|/1.8/|1|
tsd_C|3|/150/|1|no output shorted; 145 with a short
tsd_falling_C|3|/135/|1|
fault_delay_ms|4|/1/|1|
rise_time_us|4|/100/|1|10 ohm
turn_on_us|4|/150/|1|10 ohm
turn_off_us|4|/5/|1|10 ohm
tj_max_C|3|-40//125|1|operating junction temperature
theta_ja_K_W|3|/150/|1|note 3 of the absolute maximum ratings""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA=NORCB,rds_on_hot_mohm='The sheet prints limits over temperature in bold type; the text of the table does not keep which of its two rows are bold.',),
 curves={**tab(3,'2.7:110 5:100','typical, 500 mA, 25 C'),**seen('p. 5 Figure 4, switch A','-40:83 0:93 25:100 40:105 60:113 80:121 100:129','typical, VIN 5 V, 500 mA')},
 parts={f'LM3526MX-{k}/NOPB':dict(pkg='D8',what=w,pins='ENA FLAGA FLAGB ENB OUTB GND IN OUTA',notes=[LOW] if k=='L' else []) for k,w in (('H','high'),('L','low'))})


rowgen.PADS['RZF'] = ('RZF0006A','WQFN-6 (RZF0006A)',[.85,1.25,.8],[['1',-.2,-.6,.2,.45],['2',-.375,0,.5,.25],['3',-.2,.6,.2,.45],['4',.2,.6,.2,.45],['5',.375,0,.5,.25],['6',.2,-.6,.2,.45]],'0.4 0.2 0.45 0.5 0.25 1.2 0.75')
rowgen.PADS['RZG'] = ('RZG0006A','WQFN-HR-6 (RZG0006A)',[.75,1.5,.8],rowgen.dual(6,.7,.5,.45,.25),'0.45 0.25 0.5 0.7')
rowgen.PADS['YZP6'] = ('YZP0006','DSBGA-6 (YZP0006)',[.94,1.44,.5],[[f'{r}{c+1}',.5*c-.25,.5*i-.5,.225,.225] for i,r in enumerate('ABC') for c in (0,1)],'0.5 0.225')
rowgen.PADS['RHF'] = ('RHF0024A','VQFN-24 (RHF0024A)',[4,5,1],[[str(i+1),-1.9,.5*i-1.5,.6,.24] for i in range(7)]+[[str(i+8),.5*i-1,2.4,.24,.6] for i in range(5)]+[[str(i+13),1.9,1.5-.5*i,.6,.24] for i in range(7)]+[[str(i+20),1-.5*i,-2.4,.24,.6] for i in range(5)]+[['25',0,0,2.65,3.65]],'3.8 4.8 0.6 0.24 0.5 2.65 3.65')
rowgen.PADS['PWP16'] = ('PWP0016A','HTSSOP-16 with pad (PWP0016A)',[5,4.4,1.2],rowgen.dual(16,5.8,.65,1.5,.45,pad=(3.4,5)),'1.5 0.45 0.65 5.8 3.4 5')
F['ti/tps22995'] = dict(maker=TI,family='Texas Instruments TPS22995, load switch',summary='0.4 to 5.5 V, 3.8 A, 18 mOhm load switch with bias supply, adjustable rise and output discharge',
 rows="""ambient_max_C|4|//125|1|operating ambient temperature, from -40 C|~
channels_count|1|/1/|1|one switch|~
vin_V|4|0.4//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VBIAS, ON
vbias_V|4|1.5//5.5|1|VBIAS
iout_max_A|4|//3.8|1|absolute maximum current
rds_on_mohm|5|/18/|1|VIN and VBIAS 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//27|1|VIN and VBIAS 5 V, 200 mA, -40 to 125 C|~
rds_on_1V8_mohm|5|/17/|1|VIN 1.8 V, VBIAS 5 V, 200 mA, 25 C
quiescent_uA|5|/10/|1|VBIAS 5 V, 25 C; 20 max to 125 C
shutdown_uA|5|/0.1/|1|VBIAS 5 V, 25 C; 1 max to 125 C|~
switch_leakage_uA|5|/0.1/|1|VIN, off, 25 C; 2 max to 125 C|~
en_high_V|4|0.8//5.5|1|
en_low_V|4|0//0.35|1|
discharge_ohm|5|/100/|1|25 C; 150 max to 125 C
rise_time_us|7|/2020/|1|VIN and VBIAS 5 V, CT 1000 pF, 100 ohm, 10 uF
turn_on_us|7|/2810/|1|VIN and VBIAS 5 V, CT 1000 pF, 100 ohm, 10 uF
turn_off_us|7|/62.7/|1|VIN and VBIAS 5 V, CT 1000 pF, 100 ohm, 10 uF
tsd_C|5|150/170/190|1|
tsd_hysteresis_C|5|/20/|1|""",
 gaps=dict(current_limit_A=NOLIM.replace('the pulsed current rating','the absolute maximum current'),tj_max_C='"Internally limited": the tables run to 125 C ambient, the shutdown is at 170 C.',reverse_leakage_uA=NORCB,rds_on_vs_temperature='Figure 6-1 against the bias voltage has curves at -40, 25, 85 and 125 C: rds_on_vs_bias is the one at 25 C.'),
 curves={**tab(5,'0.8:17 1.2:17 1.8:17 3.3:17 5:18','typical, VBIAS 5 V, 200 mA, 25 C'),**seen('p. 10 Figure 6-1, 25 C curve','1.5:20.7 2.5:18.2 5.5:18.1','typical, VIN = VBIAS, 25 C','rds_on_vs_bias','vbias_V')},
 equations={'rise_time_setting':('tR = (0.3418*VIN + 0.1036)*CT + 14.064*VIN + 12.255, us with V and pF','p. 14 equation 1','CT 1000 pF at 5 V gives 1895 us; the table has 2020')},
 parts={f'TPS22995{k}R':dict(pkg=k,pins='VBIAS VIN ON GND VOUT CT',rows=ti(*{'RZF':('143.5',4,'RZF','132.1','47.8'),'RZG':('141.6',4,'RZG','133.7','41.2')}[k])) for k in ('RZF','RZG')})

F['ti/tps22860'] = dict(maker=TI,family='Texas Instruments TPS22860, load switch',summary='0 to 5.5 V, 0.2 A, 0.92 ohm load switch with bias supply and nanoampere leakage',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|0//5.5|1|recommended, up to VBIAS|~
vin_abs_max_V|3|-0.5//6.5|1|VBIAS and ON; VIN and VOUT from -0.5 V to VBIAS + 0.5 V
vbias_V|4|1.65//5.5|1|VBIAS
iout_max_A|3|//200|0.001|absolute maximum continuous current
iout_pulse_A|3|//400|0.001|below 300 us, 2 % duty cycle
rds_on_mohm|4|/0.92/1.15|1000|VIN and VBIAS 3.3 V, 100 mA, 25 C
vin_at_V|4|/3.3/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//1.31|1000|VIN and VBIAS 3.3 V, 100 mA, -40 to 85 C
rds_on_2V_mohm|4|/1.2/1.5|1000|VIN 2 V, VBIAS 3.3 V, 100 mA, 25 C|~
rds_on_1V8_mohm|4|/0.95/1.2|1000|VIN 1.8 V, VBIAS 3.3 V, 100 mA, 25 C
quiescent_uA|4|/10/100|0.001|VIN, ON and VBIAS 3.3 V, no load
shutdown_uA|4|/10/100|0.001|VBIAS, off
switch_leakage_uA|4|/2/50|0.001|VIN 3.0 V, VOUT 1 V, off
en_high_V|4|2.4//5.5|1|VBIAS 5 V
en_low_V|4|0//0.8|1|VBIAS 5 V
turn_on_us|4|2/4.5/13|0.001|VBIAS 3.3 V, 50 ohm, 35 pF, 25 C
turn_off_us|4|3/9/15|0.001|VBIAS 3.3 V, 50 ohm, 35 pF, 25 C
tj_abs_max_C|3|//125|1|absolute maximum
"""+ti('235.2',4,'DBV','164.8'),
 gaps=dict(current_limit_A=NOLIM,discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA='The switch passes current either way between VIN and VOUT; Figures 4 and 5 draw the leakage at both pins.',rise_time_us='The rise is not controlled: the table has the turn-on time of 4.5 ns only.',theta_jb_K_W='The table prints "82,.5" for the DBV package.',rds_on_vs_temperature='The figures are against the output voltage with curves at -40, 25 and 85 C.'),
 curves=seen('p. 5 Figure 2, 25 C curve','0:940 0.6:1070 1.0:985 1.5:930 2.0:940 2.6:1060 3.0:960 3.3:915','typical, VBIAS 3.3 V, 25 C; x = voltage of the switch, printed as VOUT','rds_on_vs_vin','vin_V'),
 parts={'TPS22860DBVR':dict(pkg='DBV6',pins='VOUT GND NC VIN VBIAS ON')})

F['ti/tps22963c'] = dict(maker=TI,family='Texas Instruments TPS2296x, load switch',summary='1 to 5.5 V, 3 A, 13.3 mOhm load switch with 0.9 ms rise and reverse blocking while off{what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|1//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, ON
iout_max_A|4|//3|1|absolute maximum continuous current
iout_pulse_A|4|//4|1|100 us, 2 % duty cycle, -40 to 85 C
rds_on_mohm|5|/13.3/21|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//26|1|VIN 5 V, 200 mA, -40 to 85 C
rds_on_3V3_mohm|5|/13.8/22|1|VIN 3.3 V, 200 mA, 25 C
rds_on_1V8_mohm|5|/18.2/28|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/66.5/96|1|VIN 5 V, no load; 38 typ at 3.3 V
shutdown_uA|5|/0.76/2|1|VIN 5 V, output at ground
reverse_leakage_uA|5|/-0.02/|1|current into VIN with 5 V on the output, off, 25 C; -2.1 at 85 C|~
en_high_V|4|1.3//5.5|1|VIN 2.5 to 5.5 V; 1.1 below
en_low_V|4|0//0.6|1|VIN 2.5 to 5.5 V; 0.4 below
rise_time_us|6|/890/|1|VIN 5 V, 10 ohm, 0.1 uF
rise_time_1V8_us|6|/651/|1|VIN 1.8 V, 10 ohm, 0.1 uF
turn_on_us|6|/928/|1|VIN 5 V, 10 ohm, 0.1 uF
turn_off_us|6|/2.5/|1|VIN 5 V, 10 ohm, 0.1 uF
tj_abs_max_C|4|//125|1|absolute maximum
"""+ti('132.0',4,'YZP','1.4','22.8'),
 gaps=dict(current_limit_A=NOLIM),
 curves={**tab(5,'1:33.8 1.1:28.7 1.2:25.6 1.8:18.2 2.5:15.4 3.3:13.8 4.5:13.3 5:13.3','typical, 200 mA, 25 C'),**seen('p. 7 Figure 2, 5 V curve','-40:10.4 -15:11.7 10:12.9 35:13.9 60:15.1 85:16.2','typical, VIN 5 V, 200 mA')},
 parts={'TPS22963CYZPR':dict(pkg='YZP6',what='',pins='A1=VOUT A2=VIN B1=VOUT B2=VIN C1=GND C2=ON',gaps=dict(discharge_ohm=NODIS)),
        'TPS22964CYZPR':dict(pkg='YZP6',what=', with output discharge',pins='A1=VOUT A2=VIN B1=VOUT B2=VIN C1=GND C2=ON',rows='discharge_ohm|5|/273/325|1|off, 2 mA')})

F['ti/tps22990'] = dict(maker=TI,family='Texas Instruments TPS22990, load switch',summary='0.6 to 5.5 V, 10 A, 3.9 mOhm load switch with bias supply, adjustable rise and power good{what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|0.6//5.5|1|recommended, up to VBIAS|~
vin_abs_max_V|4|-0.3//6|1|VIN, VBIAS, VOUT, ON, PG
vbias_V|4|2.5//5.5|1|VBIAS
iout_max_A|4|//10|1|absolute maximum continuous current at TJ 125 C
iout_pulse_A|4|//12|1|below 300 us, 2 % duty cycle
rds_on_mohm|6|/3.9/4.8|1|VIN and VBIAS 5 V, 200 mA, 25 C
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//6|1|VIN and VBIAS 5 V, 200 mA, -40 to 105 C
quiescent_uA|5|/63/76|1|VIN and VBIAS 5 V, no load, -40 to 85 C
shutdown_uA|5|/5.5/7|1|VBIAS 5 V, off, -40 to 85 C
switch_leakage_uA|5|/0.004/4|1|VIN 5 V, off, output at ground, -40 to 85 C; 10 max to 105 C
en_high_V|4|1.2//5.5|1|up to 105 C; 1.05 up to 85 C with VBIAS up to 5 V
en_low_V|4|0//0.5|1|
rise_time_us|7|/31/|1|VIN and VBIAS 5 V, CT open, 10 ohm, 0.1 uF
turn_on_us|7|/34/|1|VIN and VBIAS 5 V, CT open, 10 ohm, 0.1 uF
turn_off_us|7|/5.4/|1|VIN and VBIAS 5 V, CT open, 10 ohm, 0.1 uF
tj_abs_max_C|4|//125|1|absolute maximum
"""+ti('51.4',5,'DML','65','17','3.7'),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('tR = (0.011*VIN + 0.002)*CT + 4.7*VIN + 7.8, us with V and pF, VBIAS 5 V','p. 17 equation 1','CT open at 5 V gives 31.3 us; the table has 31')},
 curves={**tab(6,'0.6:3.9 1.05:3.9 1.8:3.9 2.5:3.9 3.3:3.9 5:3.9','typical, VBIAS 5 V, 200 mA, 25 C'),**seen('p. 9 Figure 6, 5 V curve','-40:3.28 0:3.69 25:3.86 60:4.17 85:4.40 105:4.58','typical, VIN and VBIAS 5 V, 200 mA')},
 parts={f'TPS22990{n}DMLR':dict(pkg=dict(name='WSON-10 (DML0010A)',body_mm=[2,3,.8],loc='p. 31 DML0010A outline drawing',nolands='the land pattern on p. 32 joins lands 8 to 10 in one notched shape, which rectangles do not describe'),
        pins='CT NC VIN VBIAS ON GND PG VOUT VOUT VOUT',what=w,notes=['The exposed pad in the middle is VIN, not ground (p. 3).'],**(dict(gaps=dict(discharge_ohm=NODIS)) if n else dict(rows='discharge_ohm|6|/218/253|1|VIN, VOUT and VBIAS 5 V, off'))) for n,w in (('',', with output discharge'),('N',''))})

F['ti/tps2660'] = dict(maker=TI,family='Texas Instruments TPS2660, eFuse',summary='4.2 to 60 V, 2.23 A, 150 mOhm eFuse with adjustable current limit, slew rate and voltage thresholds, reverse polarity protection to -60 V and reverse current blocking; {what}',
 rows="""channels_count|1|/1/|1|two transistors back to back, one path|~
vin_V|7|4.2//60|1|operating input voltage
vin_abs_max_V|6|-60//62|1|IN and IN to OUT; -70 to 70 V for 10 ms at 25 C
iout_max_A|7|/2.23/|1|highest current limit of the table, RILIM 5.36 kohm|~
rds_on_mohm|8|140/150/160|1|0.1 to 2 A, 25 C, both transistors
vin_at_V|7|/24/|1|the table is for 24 V|~
rds_on_hot_mohm|8|//250|1|0.1 to 2 A, -40 to 125 C|~
quiescent_uA|7|190/300/390|1|enabled
shutdown_uA|7|11/20/33|1|SHDN at 0 V
current_limit_A|7|1.425/1.5/1.575|1|RILIM 8 kohm
current_limit_set_A|7|0.1//2.23|1|typical limits of the table, RILIM 120 to 5.36 kohm|~
limit_response_us|9|/250/|0.001|fast trip
monitor_gain_uA_A|8|72/78.28/85|1|IMON, 0.1 to 2 A
reverse_threshold_mV|8|5/10/15|1|VOUT - VIN; the sheet prints VIN - VOUT|~
reverse_response_us|9|/1.5/|1|100 mV beyond the threshold
reverse_leakage_uA|8|/11/|1|into the output at 24 V, input at 0 V, off|~
reverse_input_uA|7|/66/|1|input at -60 V, output at 0 V|~
en_rising_V|7|1.175/1.19/1.225|1|UVLO pin
en_falling_V|7|1.08/1.1/1.125|1|UVLO pin
uvlo_rising_V|7|14.25/14.9/15.75|1|input, UVLO pin at RTN
uvlo_falling_V|7|13.25/13.8/14.75|1|input, UVLO pin at RTN
por_rising_V|7|3.9/4/4.1|1|input
shutdown_threshold_V|7|0.55/0.76/0.94|1|SHDN falling
rise_time_us|9|/1.6/|1000|24 V, dVdT open
tsd_C|8|/157/|1|
tsd_hysteresis_C|8|/10/|1|
tj_max_C|6|-40/25/125|1|recommended""",
 gaps=dict(en_high_V='UVLO is a comparator input and SHDN has its own threshold: en_rising_V, en_falling_V and shutdown_threshold_V.',en_low_V='UVLO is a comparator input and SHDN has its own threshold: en_rising_V, en_falling_V and shutdown_threshold_V.',turn_on_us='The timing table has the delays of the single pins and the ramp time.',discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_vin='The table gives one resistance for the whole input range.'),
 curves={**seen('p. 10 Figure 1','-40:110 0:135 25:151 50:173 85:204 125:240','typical, 0.1 to 2 A'),**tab(7,'5.36:2.23 8:1.5 12:1 120:0.1','typical','current_limit_vs_resistor','rilim_kohm','current_limit_A')},
 equations={'current_limit_setting':('IOL = 12/RILIM, A with RILIM in kohm','p. 22 equation 3','8 kohm gives 1.5 A, as in the table')},
 parts={f'TPS2660{n}{k}R':dict(pkg=pkg,pins=pins,pad='RTN',what=w,rows=ti(*th)+('\nvin_ovp_V|7|31/32.6/34|1|OVP pin at RTN, input rising\novlo_rising_V|7|1.17/1.19/1.225|1|OVP pin\novlo_falling_V|7|1.085/1.1/1.125|1|OVP pin' if n!='2' else '\nclamp_V|7|36/37.5/40|1|output clamp, input above 42 V'),
          notes=['The exposed pad is RTN, the reference of the control circuits, and not GND.'])
        for k,pkg,pins,th in (('PWP','PWP16','IN IN UVLO NC OVP MODE SHDN RTN GND IMON ILIM dVdT NC FLT OUT OUT',('38.6',6,'PWP','22.7','18.2','1.5')),
                              ('RHF','RHF','NC NC NC NC NC NC NC IN IN UVLO NC OVP MODE SHDN RTN NC GND IMON ILIM dVdT NC FLT OUT OUT',('30.2',6,'RHF','20.8','7.6','1.7')))
        for n,w in (('0','adjustable overvoltage cut-off, tries again after an overload'),('1','adjustable overvoltage cut-off, stays off after an overload'),('2','output clamp of 37.5 V, tries again after an overload')) if k+n!='PWP1'})


rowgen.PADS['DRBA'] = ('DRB0008A','VSON-8 (DRB0008A)',[3,3,1],rowgen.dual(8,2.8,.65,.6,.31,pad=(1.5,1.75)),'0.6 0.31 0.65 2.8 1.5 1.75')


def tps20xxc2(amps,low,keep,k):
    """One dual switch of the TPS2052C to TPS2003C sheet: rated current, enable level, no discharge (-2 versions), package."""
    ron,hot,th = {'DGN':('/70/84',112,('57.2','110.5','60.7','14.3')),'D':('/90/108',135,('129.9','83.5','70.4')),'DRB':('/73/87',115,('50.8','60.3','26.3','9.8')),'DRC':('/70/84',112,('45.4','58','21.1','9.1'))}[k]
    out = dict(pkg={'DGN':'DGN','D':'D8','DRB':'DRBA','DRC':'DRC'}[k],pins='GND IN IN EN1 EN2 FLT2 NC OUT2 OUT1 FLT1 GND' if k=='DRC' else 'GND IN EN1 EN2 FLT2 OUT2 OUT1 FLT1',notes=[LOW] if low else [],gaps={},
      what=f'{amps} A dual power switch with fixed current limit, enabled by a {"low" if low else "high"} level{", without output discharge" if keep else ""}',
      rows=f"""iout_max_A|6|//{amps}|1|recommended continuous current of one switch
rds_on_mohm|7|{ron}|1|VIN 5 V, 25 C
rds_on_hot_mohm|8|//{hot}|1|-40 to 125 C
current_limit_A|7|{ {'0.5':'0.75/1/1.25','1':'1.28/1.61/1.94','1.5':'1.83/2.29/2.75','2':'2.55/3.15/3.77'}[amps] }|1|VIN 5 V, 25 C
"""+('' if keep else 'discharge_ohm|8|400/470/600|1|VIN and VOUT 5 V, disabled, 25 C; reference only\n')
    +('' if amps=='0.5' else 'rise_time_us|8|0.58/0.82/1.15|1000|VIN 5 V, 1 uF, 100 ohm; reference only\nturn_on_us|8|1.4/1.9/2.4|1000|VIN 5 V, 1 uF, 100 ohm; reference only\nturn_off_us|8|1.95/2.60/3.25|1000|VIN 5 V, 1 uF, 100 ohm; reference only\n')
    +ti(th[0],7,k,*th[1:]))
    if keep:
        out['gaps']['discharge_ohm'] = NODIS
    if amps=='0.5':
        out['gaps'].update(rise_time_us='The table gives the times of the 1, 1.5 and 2 A versions only.',turn_on_us='The table gives the times of the 1, 1.5 and 2 A versions only.',rds_on_vs_temperature='Figure 19 has curves for the 1, 1.5 and 2 A versions only.')
    elif k in ('D','DRB'):
        out['gaps']['rds_on_vs_temperature'] = 'Figure 19 names no package and passes through 70 mOhm at 25 C, the value of the DGN package.'
    else:
        out['curves'] = seen(f'p. 13 Figure 19, {amps} A curve',{'1':'-40:55 0:64 25:70.3 60:79.3 100:90 125:97.3','1.5':'-40:52.5 0:61 25:69 60:79 100:91 125:98.5','2':'-40:49 0:57.5 25:62 60:70 100:80.3 125:87.3'}[amps],'typical, VIN 5 V; x = junction temperature')
    if amps=='2':
        out['ambiguities'] = [('figure','rds_on_mohm rds_on_vs_temperature','The table has 70 mOhm typ at 25 C, Figure 19 gives about 62 mOhm for the 2 A versions.','the table in rds_on_mohm, the figure in the curve')]
    return out


F['ti/tps2066c'] = dict(maker=TI,family='Texas Instruments TPS20xxC, dual USB power switch',summary='4.5 to 5.5 V, {what}',
 rows="""channels_count|1|/2/|1|two switches, one input|~
vin_V|6|4.5//5.5|1|recommended operating conditions
vin_abs_max_V|6|-0.3//6|1|IN, OUT, EN, FLT; -6 to 6 V from IN to OUT
en_high_V|8|2//|1|
en_low_V|8|//0.8|1|
vin_at_V|7|/5/|1|input of rds_on_mohm
quiescent_uA|7|/100/120|1|both on, no load, 25 C; one on 60 typ, 75 max
shutdown_uA|7|/0.01/1|1|VIN 5 V, no load, 25 C; 10 max to 125 C
reverse_leakage_uA|7|/0.15/1|1|into the output, VOUT 5.5 V, VIN 0 V, 25 C
limit_response_us|8|/2/|1|VIN 5 V, 50 mOhm short|~
uvlo_rising_V|8|/3.4/4.0|1|
uvlo_hysteresis_mV|8|/0.14/|1000|
fault_delay_ms|9|7/10/13|1|reference only
tsd_C|9|/155/|1|not in current limit
tsd_limit_C|9|/135/|1|in current limit
tsd_hysteresis_C|9|/20/|1|
tj_max_C|6|-40//125|1|recommended operating junction temperature""",
 gaps=dict(rds_on_vs_vin='The table and the figures give no resistance against the input voltage; the range is 4.5 to 5.5 V.'),
 parts={f'TPS{n}C{k}R{s}':tps20xxc2(a,low,bool(s),k) for n,a,low,s,ks in (('2052','0.5',0,'',('DGN',)),('2062','1',1,'',('DGN','D')),('2062','1',1,'-2',('DRB',)),('2066','1',0,'',('DGN','D')),('2066','1',0,'-2',('DGN',)),
        ('2060','1.5',1,'',('DGN',)),('2064','1.5',0,'',('DGN',)),('2064','1.5',0,'-2',('DGN',)),('2002','2',1,'',('DRC',)),('2003','2',0,'',('DRC',))) for k in ks})

F['ti/tps2030'] = dict(maker=TI,family='Texas Instruments TPS203x, power switch',summary='2.7 to 5.5 V, {what} A, 33 mOhm N-channel power switch with fixed current limit and slow rise, enabled by a high level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|IN, EN|~
rds_on_mohm|5|/33/36|1|VIN 5 V, 1.8 A, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|/44/50|1|VIN 5 V, 1.8 A, 125 C
rds_on_3V3_mohm|5|/37/41|1|VIN 3.3 V, 1.8 A, 25 C
quiescent_uA|6|/58/75|1|no load, 25 C; 100 max to 125 C
shutdown_uA|6|/0.3/1|1|no load, 25 C; 10 max to 125 C
switch_leakage_uA|6|//10|1|output at ground, off, -40 to 125 C|~
en_high_V|5|2//|1|
en_low_V|5|//0.8|1|VIN 4.5 to 5.5 V; 0.5 below 4.5 V
rise_time_us|5|/6.1/|1000|VIN 5.5 V, 1 uF, 10 ohm, 25 C|~
turn_on_us|5|//20|1000|100 uF, 10 ohm
turn_off_us|5|//40|1000|100 uF, 10 ohm
uvlo_rising_V|6|2//2.5|1|the sheet prints it as the low-level input voltage of the lockout
uvlo_hysteresis_mV|6|/100/|1|25 C
tsd_C|3|/140/|1|approximately|~
tsd_hysteresis_C|3|/20/|1|approximately|~
tj_max_C|4|-40//125|1|recommended operating virtual junction temperature
theta_ja_K_W|19|/172/|1|SOIC; no board is named|~""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA='The tables give no current into the output with the switch off.'),
 curves={**tab(5,'3.3:37 5:33','typical, 1.8 A, 25 C'),**tab(5,'25:33 85:38 125:44','typical, VIN 5 V, 1.8 A; x = junction temperature','rds_on_vs_temperature','temperature_C')},
 parts={f'TPS203{n}DR':dict(pkg='D8',pins='GND IN IN EN OC OUT OUT OUT',what=i,rows=f'iout_max_A|4|0//{i}|1|recommended continuous output current\ncurrent_short_A|5|{l}|1|VIN 5.5 V, enabled into a short, 25 C') for n,i,l in
        ((0,'0.2','0.22/0.3/0.4'),(1,'0.6','0.66/0.9/1.1'),(2,'1','1.1/1.5/1.8'),(3,'1.5','1.65/2.2/2.7'),(4,'2','2.2/3/3.8'))})

F['ti/tps25981'] = dict(maker=TI,family='Texas Instruments TPS25981, eFuse',summary='2.7 to 16 V, 10 A, 6 mOhm eFuse with circuit breaker, adjustable limit, blanking time, slew rate and voltage lockouts, and a current monitor; {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|6|2.7//16|1|recommended operating conditions
vin_abs_max_V|6|-0.3//20|1|IN
iout_max_A|6|//10|1|recommended continuous switch current
rds_on_mohm|8|/5.81/|1|VIN above 4 V, 3 A, 25 C
vin_at_V|8|/12/|1|the table is for VIN 12 V|~
rds_on_hot_mohm|8|//8.4|1|2.7 to 16 V, 3 A, -40 to 125 C
rds_on_low_vin_mohm|8|/6.07/|1|VIN 2.7 to 4 V, 3 A, 25 C
quiescent_uA|7|/417/610|1|enabled
standby_uA|7|/68/90|1|EN/UVLO between its two thresholds
shutdown_uA|7|/3/25|1|EN/UVLO below its lower threshold
current_limit_A|8|9.8/10.76/11.73|1|RILM 611 ohm
current_limit_set_A|8|1.99//10.76|1|typical limits of the table, RILM 3320 to 611 ohm|~
trip_current_A|8|/39.5/|1|fixed fast trip
limit_response_us|9|/1.8/|1|overload to breaker action, ITIMER open; 0.64 us into a short
monitor_gain_uA_A|7|87.8/95.3/102.4|1|ILM, 10 A
en_rising_V|8|1.176/1.20/1.224|1|EN/UVLO
en_falling_V|8|1.073/1.09/1.116|1|EN/UVLO
ovlo_rising_V|8|1.176/1.20/1.224|1|EN/OVLO pin
ovlo_falling_V|8|1.074/1.09/1.116|1|EN/OVLO pin
overvoltage_response_us|9|/1.2/|1|
uvlo_rising_V|7|2.44/2.53/2.64|1|IN
uvlo_falling_V|7|2.35/2.42/2.55|1|IN
discharge_ohm|9|455/488/530|1|EN/UVLO below its falling threshold
rise_time_us|9|/0.49/|1000|VIN 12 V, dVdt open, 100 ohm, 1 uF
turn_on_us|9|/0.63/|1000|VIN 12 V, dVdt open, 100 ohm, 1 uF
turn_off_us|9|/18.80/|1|delay, VIN 12 V, 100 ohm, 1 uF
slew_rate_V_us|9|/19.71/|0.001|VIN 12 V, dVdt open
tsd_C|8|/154/|1|
tsd_hysteresis_C|8|/10/|1|
tj_max_C|7|-40//125|1|recommended
theta_ja_K_W|7|/49.7/|1|4-layer board with 8 vias under the part; 71.8 on the JEDEC board without vias
theta_jb_K_W|7|/15.7/|1|RPW""",
 gaps=dict(en_high_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',en_low_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.'),
 curves={**seen('p. 11 Figure 6-2, 3 A curve','2.7:6.06 3.3:5.8 4:5.77 5:5.75 12:5.735 16:5.72','typical, 3 A, 25 C','rds_on_vs_vin','vin_V'),**seen('p. 11 Figure 6-3, 12 V curve','-40:4.8 25:5.8 85:6.65 125:7.4','typical, VIN 12 V, 3 A; x = ambient temperature'),
         **tab(8,'611:10.76 750:8.73 1102:5.98 2212:2.98 3320:1.99','typical; the sheet prints 1102 kohm for the third row, the equation needs 1102 ohm','current_limit_vs_resistor','rilim_ohm','current_limit_A')},
 equations={'current_limit_setting':('RILM = 6585/ILIM, ohm with ILIM in A','p. 22 equation 5','611 ohm gives 10.78 A, the table has 10.76'),'rise_time_setting':('CdVdt = 3300/SR, pF with SR in V/ms','p. 21 equation 4','3300 pF gives 1 V/ms; the table has 0.98 at 12 V')},
 parts={f'TPS25981{n}{k}RPWR':dict(pkg='RPW',what=w+('; dVdt can drive a second transistor for reverse blocking' if n=='3' else ''),pins='EN/UVLO EN/OVLO PG FLT IN OUT DVDT GND ILM ITIMER',
        gaps=dict(reverse_leakage_uA='No reverse blocking in the part; the DVDT pin can drive a second transistor for it.' if n=='3' else 'No reverse blocking, and no driver for a second transistor.')) for n in '43' for k,w in (('A','tries again after a fault'),('L','stays off after a fault'))})

F['onsemi/ncp360-d'] = dict(maker='onsemi',family='onsemi NCP360, overvoltage protection switch',revision='April, 2025 - Rev. 11',summary='USB input protection switch, turns off above {what} V and withstands 20 V, P-channel, 500 mA, without current limit',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|5|1.2//20|1|input voltage range; the switch conducts between the two lockouts
vin_abs_max_V|4|-0.3//21|1|IN; the other pins 7 V|~
iout_max_A|4|//600|0.001|maximum current with the minimum PCB area
dropout_mV|5|/105/200|1|VIN 5 V, 500 mA
vin_at_V|5|/5/|1|input of rds_on_mohm
quiescent_uA|5|/24/35|1|no load, VIN 5.25 V
standby_uA|5|/26/37|1|VIN 5.25 V, EN at 1.2 V
uvlo_falling_V|5|2.85/3.0/3.15|1|
uvlo_hysteresis_mV|5|50/70/90|1|
vin_ovp_hysteresis_V|5|50/100/125|0.001|
en_high_V|5|1.2//|1|EN, active low: this level turns the switch off
en_low_V|5|//0.4|1|EN, active low
turn_on_us|5|4.0//15|1000|input above the undervoltage lockout to 80 % of the output
overvoltage_response_us|5|/0.8/1.5|1|input rising at 1 V/us to an output below 0.3 V
tsd_C|5|/150/|1|
tsd_hysteresis_C|5|/30/|1|
tj_max_C|4|//150|1|operating junction temperature""",
 calc=dict(rds_on_mohm=(dict(typ=210,max=400),'the dropout at 5 V and 500 mA, 105 mV typ and 200 mV max, over the current','p. 5 electrical characteristics')),
 gaps=dict(current_limit_A='The part has no current limit.',shutdown_uA='The current with the switch turned off by EN is standby_uA: the sheet prints it above the quiescent current.',discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA=NORCB,rise_time_us='The table has the start-up delay to 80 % of the output and no rise time.',rds_on_vs_vin='The figure is against temperature with curves at 3.6 and 5 V: rds_on_vs_temperature is the one at 5 V.'),
 curves=seen('p. 8 Figure 16, 5 V curve','-42:190 0:217 25:233 50:250 100:285 145:319','typical, VIN 5 V, 500 mA'),
 ambiguities=[('figure','rds_on_mohm rds_on_vs_temperature','The dropout of 105 mV typ at 500 mA is 210 mOhm, Figure 16 gives about 233 mOhm at 25 C.','the table in rds_on_mohm, the figure in the curve')],
 parts={m:dict(pkg=dict(name='SOT-23-5 (TSOP-5, case 483)',body_mm=[3,1.5,1.1],lands_mm=rowgen.dual(5,2.4,.95,1,.7,left=3),loc='p. 12 mounting footprint: 2.400 between the rows, lands 1.000 x 0.700, pitch 0.950 mm') if t else dict(name='UDFN-6 (2 x 2 mm, case 517AB)',body_mm=[2,2,.55],lands_mm=rowgen.dual(6,1.83,.65,.47,.4,pad=(.95,1.7)),loc='p. 13 soldering footprint: 2.30 over the rows, lands 0.47 x 0.40, pitch 0.65, pad 0.95 x 1.70 mm'),
          pins='IN GND EN FLAG OUT' if t else 'EN GND IN OUT OUT FLAG GND',what=w,rows=f'vin_ovp_V|5|{o}|1|VIN rising\ntheta_ja_K_W|4|/{305 if t else 260}/|1|{"TSOP-5" if t else "UDFN"}',notes=[] if t else ['Pins 4 and 5 must be joined on the board.'])
        for m,t,w,o in (('NCP360SNT1G',1,'5.675','5.43/5.675/5.9'),('NCP360SNAET1G',1,'6.25','6.0/6.25/6.5'),('NCP360MUTBG',0,'5.675','5.43/5.675/5.9'))})


rowgen.PADS['RGEH'] = ('RGE0024H','VQFN-24 (RGE0024H)',[4,4,1],rowgen.quad(24,3.825,.5,.58,.24,2.7),'0.58 0.24 3.825 0.5 2.7')
rowgen.PADS['PWP20T'] = ('PWP0020T','HTSSOP-20 with pad (PWP0020T)',[6.5,4.4,1.2],rowgen.dual(20,5.8,.65,1.5,.45,pad=(3.4,6.5)),'1.5 0.45 5.8 0.65 3.4 6.5')


def tps2663(mpn,sheet):
    """TPS26630 to TPS26637 and TPS16630 to TPS16637: one 60 V, 6 A switch with an overvoltage pin or a power limit pin. Pages of the two sheets."""
    big = sheet=='ti/tps2663'
    n,rge = mpn[-5],mpn.endswith('RGER')
    ovp = n in ('01' if big else '0')
    p = 'OVP' if ovp else 'PLIM'
    sup,oc = ('B_GATE DRV IN_SYS','PGTH PGOOD') if big else ('NC NC P_IN','NC PGOOD' if rge else 'PGOOD NC')
    pins = ('IN IN ' if rge else 'IN IN IN ')+f'{sup} UVLO {p} GND dVdT ILIM MODE SHDN IMON FLT {oc} OUT OUT'+(' NC'*6 if rge else ' OUT')
    e = 6 if big else 8                       # first page of the electrical table
    clamp = {'2':'32/32.8/35','3':'32/32.8/35','5':'35.7/36.6/39','6':'35.7/36.6/39'} if big else {'2':'35.7/36.6/39'}
    pulse = big and n in '1357'
    rows = ti('31.4' if rge else '32.2',6 if big else 7,'RGE' if rge else 'PWP')+'\n'+'\n'.join(f'{k}|{6 if big else 8}|/{v}/|1|{"RGE" if rge else "PWP"}' for k,v in (('theta_jc_top_K_W','23.2' if rge else '23.4'),('theta_jb_K_W','10.2' if rge else '10'),('theta_jc_bot_K_W','2.8' if rge else '3.6')))
    if ovp:
        rows += f'\novlo_rising_V|{e}|1.176/1.2/1.224|1|OVP pin\novlo_falling_V|{e}|1.09/1.122/1.15|1|OVP pin\novervoltage_response_us|{8 if big else 9}|8.5/11/14|1|OVP pin 20 mV above its threshold to FLT'
        if big:
            rows += '\nvin_ovp_V|6|33.2/34.33/35.4|1|OVP pin at ground, input rising'
    if n in clamp:
        rows += f'\nclamp_V|{e}|{clamp[n]}|1|output clamp, 1 mA'
    what = ('adjustable overvoltage cut-off' if ovp else ('output clamp of '+clamp[n].split('/')[1]+' V' if n in clamp else 'no overvoltage protection')+', adjustable output power limit')+(', twice the limit for 25 ms' if pulse else '')
    out = dict(pkg='RGEH' if rge else 'PWP20T',pins=pins,what=what,rows=rows)
    if big and n=='6':
        out['notes'] = ['The device comparison (p. 2) gives this version active limiting at the set current only; the timing table (p. 9) names it also in the rows of the pulse current support.']
    return out


for _s,_f,_r,_x in (('ti/tps2663','TPS2663','; driver for an external transistor against reverse polarity and reverse current',dict(vin='IN and IN_SYS; IN_SYS alone down to -60 V',p=dict(abs=5,e=6,l=7,m=7,t=8,j=6,g=7,s=7,fast=9,rt=9,off=8,mon=8,fig=10,eq5='p. 22 equation 5',eq2='p. 18 equation 2'))),
                    ('ti/tps1663','TPS1663','',dict(vin='IN, P_IN',p=dict(abs=7,e=8,l=8,m=9,t=9,j=7,g=9,s=8,fast=10,rt=10,off=10,mon=9,fig=11,eq5='p. 20 equation 6',eq2='p. 17 equation 2')))):
    _p = _x['p']
    F[_s] = dict(maker=TI,family=f'Texas Instruments {_f}, eFuse',summary='4.5 to 60 V, 6 A, 31 mOhm eFuse with adjustable current limit, slew rate and voltage thresholds and a current monitor'+_r+'; {what}',
     rows=f"""channels_count|1|/1/|1|one switch|~
vin_V|{_p['e']}|4.5//60|1|operating input voltage
vin_abs_max_V|{_p['abs']}|-0.3//67|1|{_x['vin']}; 75 V for 10 ms at 25 C
iout_max_A|{_p['l']}|/6/|1|highest current limit of the table, RILIM 3 kohm|~
rds_on_mohm|{_p['s']}|26/30.44/34.5|1|0.6 to 6 A, 25 C
vin_at_V|{_p['fig']}|/24/|1|input of the figures; the table gives one value for 4.5 to 60 V|~
rds_on_hot_mohm|{_p['m']}|//53|1|0.6 to 6 A, -40 to 125 C|~
quiescent_uA|{_p['e']}|/1.38/1.7|1000|enabled
shutdown_uA|{_p['e']}|/21/60|1|SHDN at 0 V
current_limit_A|{_p['l']}|5.58/6/6.42|1|RILIM 3 kohm
current_limit_set_A|{_p['l']}|0.6//6|1|typical limits of the table, RILIM 30 to 3 kohm|~
trip_current_A|{_p['l']}|/45/|1|short circuit protection
limit_response_us|{_p['fast']}|/1/|1|short above the trip current|~
monitor_gain_uA_A|{_p['mon']}|26.22/27.9/29.58|1|IMON, 2 to 6 A
en_rising_V|{_p['e']}|1.176/1.2/1.224|1|UVLO pin
en_falling_V|{_p['e']}|1.09/1.122/1.15|1|UVLO pin
shutdown_threshold_V|{7 if _s=='ti/tps2663' else 9}|0.8//|1|SHDN falling|~
rise_time_us|{_p['rt']}|350/495/700|1|24 V, dVdT open, 1 uF
turn_off_us|{_p['t']}|9/11/16|1|UVLO pin 20 mV below its threshold to FLT|~
tsd_C|{8 if _s=='ti/tps2663' else 9}|/165/|1|rising
tsd_hysteresis_C|{8 if _s=='ti/tps2663' else 9}|/11/|1|
tj_max_C|{_p['j']}|-40/25/125|1|recommended"""+('\nreverse_threshold_mV|7|9/15/20|1|VOUT - IN_SYS; the sheet prints IN_SYS - VOUT|~\nuvlo_rising_V|6|15.1/15.46/15.9|1|input, UVLO pin at ground\nuvlo_falling_V|6|14/14.47/15.1|1|input, UVLO pin at ground' if _s=='ti/tps2663' else ''),
     gaps=dict(en_high_V='UVLO is a comparator input and SHDN has its own threshold: en_rising_V, en_falling_V and shutdown_threshold_V.',en_low_V='UVLO is a comparator input and SHDN has its own threshold: en_rising_V, en_falling_V and shutdown_threshold_V.',
               turn_on_us='The timing table gives delays that depend on the dVdT capacitor.',discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_vin='The table gives one resistance for the whole input range and the sheet has no figure against the input voltage.',
               reverse_leakage_uA='The switch alone does not block reverse current; the part drives an external transistor for it.' if _s=='ti/tps2663' else BODY,
               **({} if _s=='ti/tps2663' else dict(uvlo_rising_V='The table gives the threshold of the UVLO pin only: en_rising_V.'))),
     curves={**seen(f"p. {_p['fig']} Figure 6-1",'-40:22.5 0:27 25:30 85:39.5 125:44.4','typical, VIN 24 V, 0.6 and 6 A'),**tab(_p['l'],'3:6 4.02:4.5 9:2 30:0.6','typical','current_limit_vs_resistor','rilim_kohm','current_limit_A')},
     equations={'current_limit_setting':('IOL = 18/RILIM, A with RILIM in kohm',_p['eq5'],'3 kohm gives 6 A, as in the table'),'rise_time_setting':('tdVdT = 20.8e3 * VIN * CdVdT, s, V and F',_p['eq2'],'22 nF at 24 V gives 11 ms for the whole ramp; the table has 8.35 ms from 10 to 90 %')},
     parts={m:tps2663(m,_s) for m in ([f'TPS2663{n}RGER' for n in '012357']+[f'TPS2663{n}PWPR' for n in '1367'] if _s=='ti/tps2663' else ['TPS16630RGER','TPS16632RGER','TPS16637RGER','TPS16630PWPR','TPS16637PWPR'])})


F['ti/tps22968'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='two 0.8 to 5.5 V, 4 A, 27 mOhm N-channel load switches with bias pin and adjustable rise, {what}',
 rows="""channels_count|1|/2/|1|two switches|~
vin_V|4|0.8//5.5|1|recommended operating conditions: at most VBIAS, 5.5 V at its highest|~
vbias_V|4|2.5//5.5|1|supply of the control circuit
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VBIAS, VON
iout_max_A|4|//4|1|absolute maximum continuous current of one switch, 30 C
iout_pulse_A|4|//6|1|below 300 us, 2 % duty cycle
en_high_V|4|1.2//|1|~
en_low_V|4|//0.5|1|~
rds_on_mohm|5|/27/36|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C, one switch
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//42|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
quiescent_uA|5|/55/70|1|into VBIAS at 5 V, both switches on, -40 to 105 C
shutdown_uA|5|/1/2|1|into VBIAS at 5 V, -40 to 105 C
switch_leakage_uA|5|/0.5/8|1|into one VIN at 5 V, switch off, -40 to 85 C; 10 max to 105 C
rise_time_us|7|/1387/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_on_us|7|/1128/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_off_us|7|/5/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_abs_max_C|4|//125|1|absolute maximum
theta_ja_K_W|4|/62.5/|1|DPU, JEDEC board
theta_jc_top_K_W|4|/70.2/|1|DPU
theta_jb_K_W|4|/23.2/|1|DPU
theta_jc_bot_K_W|5|/9/|1|DPU""",
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.32*CT + 13.7, us/V with CT in pF; rise time = SR*VIN','p. 16 adjustable rise time','CT 1000 pF at 5 V: 333.7*5 = 1670 us; the switching table measures 1387 us')},
 curves={**tab(5,'0.8:25 1.2:25 1.5:25 1.8:25 3.3:25 5:27','typical, VBIAS 5 V, 200 mA, 25 C'),**seen('p. 8 Figure 6, 5 V curve','-40:23 25:26 85:27.7 105:28.6','typical, VIN 5 V, VBIAS 5 V, 200 mA')},
 parts={'TPS22968DPUR':dict(pkg=DPU(32),pins=DPUPINS,what='with output discharge',rows='discharge_ohm|5|/270/320|1|VIN 5 V, 10 mA, -40 to 105 C'),
        'TPS22968NDPUR':dict(pkg=DPU(32),pins=DPUPINS,what='without output discharge',gaps=dict(discharge_ohm=NODIS))})

F['ti/tps22958'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='0.6 to 5.5 V, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|0.6//5.5|1|recommended operating conditions: at most VBIAS, 5.5 V at its highest|~
vbias_V|4|2.5//5.5|1|supply of the control circuit
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VBIAS, VON
en_high_V|4|1.2//|1|~
en_low_V|4|//0.5|1|~
rds_on_mohm|6|/14/18|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//24|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
quiescent_uA|6|/54/60|1|into VBIAS at 5 V, -40 to 85 C; 60 max to 105 C
shutdown_uA|6|/0.5/1|1|into VBIAS at 5 V, -40 to 85 C; 1 max to 105 C
switch_leakage_uA|6|/0.5/8|1|into VIN at 5 V, switch off, -40 to 85 C; 10 max to 105 C
rise_time_us|9|/769/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_on_us|9|/646/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_off_us|9|/5/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_abs_max_C|4|//125|1|absolute maximum""",
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.146*CT + 14.78, us/V with CT in pF; rise time = SR*VIN','p. 19 equation 1','CT 1000 pF at 5 V: 160.8*5 = 804 us; the switching table measures 769 us')},
 curves={**seen('p. 11 Figure 10, VBIAS 5 V curve','0.6:12.4 1.5:12.4 3:12.4 3.7:12.45 4.2:12.6 5:13.1','typical, VBIAS 5 V, 200 mA, 25 C','rds_on_vs_vin','vin_V'),**seen('p. 10 Figure 6, 5 V curve','-40:10.8 0:12.4 25:13.1 45:13.5 105:15.9','typical, VIN 5 V, VBIAS 5 V, 200 mA; x = ambient temperature')},
 parts={f'TPS22958{n}{k}R':dict(pkg=pkg,pins='VIN ON VBIAS VIN VOUT GND CT VOUT',what=f'{a} A, 14 mOhm N-channel load switch with bias pin and adjustable rise, {"without" if n else "with"} output discharge',
          rows=f'iout_max_A|4|//{a}|1|absolute maximum continuous current, {t} C|~\niout_pulse_A|4|//{b}|1|below 300 us, 2 % duty cycle|~\n'+('' if n else 'discharge_ohm|6|/135/160|1|VIN 5 V, 10 mA, -40 to 105 C\n')+ti(*th),gaps=dict(discharge_ohm=NODIS) if n else {})
        for n in ('','N') for k,pkg,a,b,t,th in (('DGK','DGK',4,6,65,('185.7',5,'DGK','77.3','107.0')),('DGN','DGN',6,8,75,('67.0',5,'DGN','66.5','46.8','14.9')))})

rowgen.PADS['YZP8'] = ('YZP0008','DSBGA-8 (YZP0008)',[1.86,.86,.5],[[f'{r}{c}',.5*c-.75,.5*i-.75,.23,.23] for i,r in enumerate('ABCD') for c in (1,2)],'0.23 0.5')
F['ti/tps22971'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='0.65 to 3.6 V, 3 A, 6.7 mOhm N-channel load switch with adjustable rise, power good output and output discharge',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|0.65//3.6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//4|1|VIN, VOUT, VON, VPG
iout_max_A|4|//3|1|absolute maximum continuous current
iout_pulse_A|4|//4|1|below 300 us, 2 % duty cycle
en_high_V|4|0.9//|1|~
en_low_V|4|//0.45|1|~
rds_on_mohm|5|/6.7/10|1|VIN 1.8 V or more, 200 mA, 25 C
vin_at_V|5|/3.6/|1|the row is for 1.8 to 3.6 V|~
rds_on_hot_mohm|5|//12|1|VIN 1.8 V or more, 200 mA, -40 to 105 C
quiescent_uA|5|/30/65|1|VIN above 1.2 V, output open, -40 to 85 C; 75 max to 105 C
shutdown_uA|5|/1/7.5|1|VIN above 1.8 V, output at ground, -40 to 85 C; 18 max to 105 C
discharge_ohm|5|/150/|1|VIN 3.6 V, 3 mA; 710 ohm at 0.65 V
rise_time_us|6|/150/|1|VIN 3.6 V, CT 1000 pF; 35 us without capacitor
turn_on_us|6|/198/|1|VIN 3.6 V, CT 1000 pF; 54 us without capacitor
turn_off_us|6|/3.5/|1|VIN 3.6 V
tsd_C|5|/170/|1|rising
tsd_hysteresis_C|5|/30/|1|
tj_max_C|4|-40//125|1|recommended
"""+ti('130',4,'YZP','54','51'),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('CT = (VIN/SR - 3.1*VIN - 14.2)*800/(32.5*VIN + 12.5), pF with SR in V/us','p. 12 equation 1','1000 pF at 3.6 V gives VIN/SR = 187 us; 80 % of it is the 150 us of the switching table')},
 curves={**tab(5,'0.65:8.9 1.05:7.2 1.2:6.9 1.8:6.7 3.6:6.7','typical, 200 mA, 25 C; one row for 1.8 to 3.6 V'),**seen('p. 7 Figure 3, 3.6 V curve','-40:4.95 25:6.7 85:7.8 105:8.2','typical, VIN 3.6 V, 200 mA')},
 parts={'TPS22971YZPR':dict(pkg='YZP8',pins='A1=VOUT A2=VIN B1=VOUT B2=VIN C1=PG C2=CT D1=GND D2=ON')})


F['ti/tps25982'] = dict(maker=TI,family='Texas Instruments TPS25982, eFuse',summary='2.7 to 24 V, 15 A, 2.7 mOhm eFuse with adjustable current limit, blanking time, slew rate and retry, a current monitor and a load detection timer; {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|7|2.7//24|1|recommended operating conditions
vin_abs_max_V|7|-0.3//30|1|IN
iout_max_A|7|//15|1|recommended continuous switch current
rds_on_mohm|9|/2.7/3.2|1|2 A, 25 C
rds_on_hot_mohm|9|//4.5|1|2 A, -40 to 125 C
quiescent_uA|8|/800/1200|1|enabled
standby_uA|8|/204/300|1|EN/UVLO between its two thresholds
shutdown_uA|8|/3.67/20|1|EN/UVLO below its lower threshold
current_limit_A|9|13.56/14.71/15.66|1|RILIM 100 ohm, 25 C
current_limit_set_A|9|2//14.71|1|typical limits of the table, RILIM 773 to 100 ohm|~
limit_response_us|10|/270/|1|overload after the blanking time to regulation; 0.4 us into a short|~
monitor_gain_uA_A|8|238.6/246/253.4|1|IMON, 3 to 15 A
en_rising_V|9|1.18/1.2/1.23|1|EN/UVLO
en_falling_V|9|1.08/1.1/1.13|1|EN/UVLO
uvlo_rising_V|8|2.46/2.53/2.6|1|IN
uvlo_falling_V|8|2.35/2.42/2.49|1|IN
rise_time_us|11|/1.35/|1000|VIN 12 V, dVdt open, 3.6 ohm, 1 mF
turn_on_us|11|/2.59/|1000|VIN 12 V, dVdt open, 3.6 ohm, 1 mF
turn_off_us|11|/212/|1|delay, VIN 12 V, 3.6 ohm, 1 mF
slew_rate_V_us|10|/7.35/|0.001|VIN 12 V, dVdt open
tsd_C|10|/150/|1|
tsd_hysteresis_C|10|/10/|1|
tj_max_C|8|-15//125|1|recommended
"""+ti('34.6',8,'RGE','36.7','11.2','1.6'),
 gaps=dict(en_high_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',en_low_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',discharge_ohm='The data sheet describes no output discharge.',
           reverse_leakage_uA=BODY,rds_on_vs_vin='The table gives one resistance for all input voltages; Figure 6-2 draws the curves from 3.3 to 24 V on top of each other.'),
 curves={**seen('p. 12 Figure 6-2, 12 V curve','-40:2.05 25:2.68 85:3.4 125:3.87','typical, VIN 12 V; x = junction temperature'),**tab(9,'100:14.71 182:8.13 300:4.98 773:2','typical','current_limit_vs_resistor','rilim_ohm','current_limit_A')},
 equations={'current_limit_setting':('RILIM = 1460/(ILIM - 0.11), ohm with ILIM in A','p. 23 equation 4','100 ohm gives 14.71 A, as in the table'),'rise_time_setting':('CdVdt = 4600/SR, pF with SR in V/ms','p. 22 equation 3','3300 pF gives 1.39 V/ms, the table has 1.4')},
 parts={f'TPS25982{n}{k}NRGER':dict(pkg='RGEM',what=w+(f', turns off above {o.split("/")[1]} V' if o else ', no overvoltage lockout'),pins='IN IN IN GND GND EN/UVLO ITIMER ILIM IMON RETRY_DLY NRETRY LDSTRT PG GND dVdt IN OUT OUT OUT OUT OUT OUT OUT OUT IN GND',
          rows=f'vin_at_V|8|/{v}/|1|the table is for this input voltage'+(f'\nvin_ovp_V|8|{o}|1|IN rising\nvin_ovp_falling_V|8|{f}|1|IN\novervoltage_response_us|10|/{t}/|1|~'.replace('|1|~','|1|') if o else ''),
          notes=['Pad 25 is the input and pad 26 is ground: they are not one thermal pad.'])
        for k,w in (('L','an overload is held at the limit after the blanking time'),('O','a circuit breaker turns the switch off after the blanking time'))
        for n,v,o,f,t in (('2','3.3','3.62/3.7/3.76','3.52/3.6/3.66','1.5'),('3','5','7.39/7.6/7.76','7.22/7.4/7.55','5'),('4','12','16.32/16.9/17.31','15.80/16.4/16.81','5'),('7','12','','',''))})

RVC = dict(name='WQFN-20 (3 x 4 mm, RVC0020A)',body_mm=[3,4,.8],loc='p. 41 land pattern example (drawing): rows 2.8 and 3.8, lands 0.6 x 0.2, pitch 0.5, pad 1.6 x 2.6 mm',
    lands_mm=[[str(i+1),-1.4,.5*i-1.25,.6,.2] for i in range(6)]+[[str(i+7),.5*i-.75,1.9,.2,.6] for i in range(4)]+[[str(i+11),1.4,1.25-.5*i,.6,.2] for i in range(6)]+[[str(i+17),.75-.5*i,-1.9,.2,.6] for i in range(4)]+[['21',0,0,1.6,2.6]])
F['ti/tps25940'] = dict(maker=TI,family='Texas Instruments TPS25940, eFuse',summary='2.7 to 18 V, 5 A, 42 mOhm eFuse with reverse blocking, adjustable current limit, slew rate and voltage thresholds, a current monitor and a low power mode; {what}',
 rows="""channels_count|1|/1/|1|two transistors back to back, one path|~
vin_V|4|2.7//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|IN, OUT, EN/UVLO and others; IN 22 V for 10 ms
iout_max_A|5|/5.2/|1|highest current limit of the table, RILIM 16.9 kohm|~
rds_on_mohm|6|34/42/49|1|1 to 5 A, 25 C
vin_at_V|8|/12/|1|input of the figures; the table gives one value for 2.7 to 18 V|~
rds_on_hot_mohm|6|//64|1|1 to 5 A, -40 to 125 C|~
quiescent_uA|5|140/199/260|1|enabled, VIN 12 V
standby_uA|5|70/95/130|1|low power mode, DEVSLP pin
shutdown_uA|5|6/15/20|1|EN/UVLO at 0 V, VIN 12 V
current_limit_A|5|4.78/5.2/5.62|1|RILIM 16.9 kohm
current_limit_set_A|5|0.58//5.2|1|typical limits of the table, RILIM 150 to 16.9 kohm|~
limit_response_us|7|/200/|0.001|fast trip
monitor_gain_uA_A|6|47.78/52.3/57.23|1|IMON, 1 to 5 A
en_rising_V|5|0.97/0.99/1.01|1|EN/UVLO
en_falling_V|5|0.9/0.92/0.94|1|EN/UVLO
shutdown_threshold_V|5|0.3/0.47/0.63|1|EN/UVLO falling
ovlo_rising_V|5|0.97/0.99/1.01|1|OVP pin
ovlo_falling_V|5|0.9/0.92/0.94|1|OVP pin
overvoltage_response_us|7|/2/|1|OVP pin 100 mV above its threshold to FLT
uvlo_rising_V|5|2.2/2.3/2.4|1|IN
uvlo_hysteresis_mV|5|105/116/125|1|IN
reverse_threshold_mV|6|3/9.3/15|1|VOUT - VIN; the sheet prints VIN - VOUT|~
reverse_response_us|7|/1/|1|10 mV beyond the threshold
reverse_leakage_uA|6|6/13/20|1|into the output at 18 V, input at 2.7 V, off
rise_time_us|7|0.25/0.37/0.5|1000|enable to 11 V at the output, dVdT open
turn_on_us|7|/220/|1|enable to 100 mV at the output, dVdT open
turn_off_us|7|/2/|1|EN/UVLO 100 mV below its threshold to FLT
tsd_C|6|/160/|1|
tsd_hysteresis_C|6|/12/|1|
tj_max_C|4|-40/25/125|1|recommended
theta_ja_K_W|4|/38.1/|1|RVC, JEDEC board
theta_jc_top_K_W|4|/40.5/|1|RVC
theta_jb_K_W|4|/13.6/|1|RVC
theta_jc_bot_K_W|4|/3.4/|1|RVC""",
 gaps=dict(en_high_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',en_low_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',discharge_ohm='The data sheet describes no output discharge.',
           rds_on_vs_vin='The table gives one resistance for the whole input range and the sheet has no figure against the input voltage.'),
 curves={**seen('p. 12 Figure 27','-40:34.6 0:39.4 25:42.4 50:45.6 125:57.7','typical, VIN 12 V, 1 to 5 A'),**tab(5,'16.9:5.2 20:4.45 24.9:3.53 42.2:2.08 88.7:0.99 150:0.58','typical','current_limit_vs_resistor','rilim_kohm','current_limit_A')},
 equations={'current_limit_setting':('ILIM = 89/RILIM, A with RILIM in kohm','p. 19 equation 4','16.9 kohm gives 5.27 A, the table has 5.2'),'rise_time_setting':('tdVdT = 8.3e4 * VIN * CdVdT, s, V and F','p. 19 equation 2','1 nF at 12 V gives 1 ms for the whole ramp; the table has 0.97 ms to 11 V')},
 parts={f'TPS25940{k}RVCR':dict(pkg=RVC,what=w,pins='DEVSLP PGOOD PGTH OUT OUT OUT OUT OUT IN IN IN IN IN EN/UVLO OVP GND ILIM dVdT IMON FLT GND') for k,w in (('A','tries again after a thermal shutdown'),('L','stays off after a thermal shutdown'))})

F['ti/tps25946'] = dict(maker=TI,family='Texas Instruments TPS25946, eFuse',summary='2.7 to 23 V, 5.5 A, 28 mOhm eFuse that carries current in both directions when on, with adjustable current limit, blanking time, slew rate and voltage lockouts and a current monitor; {what}',
 rows="""channels_count|1|/1/|1|two transistors back to back, one path|~
vin_V|6|2.7//23|1|recommended operating conditions
vin_abs_max_V|5|-0.3//28|1|IN
iout_max_A|6|//5.5|1|recommended continuous switch current
rds_on_mohm|7|/28.3/|1|VIN 12 V, 3 A, 25 C
vin_at_V|7|/12/|1|input of rds_on_mohm
rds_on_hot_mohm|7|//45|1|2.7 to 23 V, 3 A, -40 to 125 C
quiescent_uA|7|/428/610|1|enabled
standby_uA|7|/73/130|1|EN/UVLO between its two thresholds
shutdown_uA|7|/4.4/28.7|1|EN/UVLO below its lower threshold
current_limit_A|7|5.400/6.068/6.600|1|RILM 549 ohm
current_limit_set_A|7|0.500//6.068|1|typical limits of the table, RILM 6650 to 549 ohm|~
trip_current_A|7|/22.2/|1|fixed fast trip
limit_response_us|8|/340/|1|overload after the blanking time to regulation; 0.5 us into a short|~
monitor_gain_uA_A|7|165/182/200|1|ILM, 1 to 5.5 A
en_rising_V|7|1.183/1.20/1.223|1|EN/UVLO
en_falling_V|7|1.076/1.09/1.116|1|EN/UVLO
ovlo_rising_V|7|1.183/1.20/1.223|1|OVLO pin
ovlo_falling_V|7|1.076/1.09/1.116|1|OVLO pin
overvoltage_response_us|8|/1.2/|1|
uvlo_rising_V|7|2.44/2.53/2.64|1|IN
uvlo_falling_V|7|2.35/2.42/2.55|1|IN
rise_time_us|9|/0.35/|1000|VIN 12 V, dVdt open, 100 ohm, 1 uF
turn_on_us|9|/0.45/|1000|VIN 12 V, dVdt open, 100 ohm, 1 uF
turn_off_us|9|/25.32/|1|delay, VIN 12 V, 100 ohm, 1 uF
slew_rate_V_us|9|/28.1/|0.001|VIN 12 V, dVdt open
tsd_C|8|/154/|1|
tsd_hysteresis_C|8|/10/|1|
tj_max_C|6|-40//125|1|recommended
theta_ja_K_W|6|/41.7/|1|4-layer board with 8 vias under the part; 74.5 on the JEDEC board without vias""",
 gaps=dict(en_high_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',en_low_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',discharge_ohm='The data sheet describes no output discharge.',
           reverse_leakage_uA='The two transistors block both directions when off (p. 24); the table gives no leakage.',rds_on_vs_temperature='The sheet has no figure of the resistance against temperature.'),
 curves={**seen('p. 10 Figure 7-2, 3 A curve','4:28.45 12:28.25 23:27.95','typical, 3 A','rds_on_vs_vin','vin_V'),**tab(7,'1.65:2.028 3.32:1.007 6.65:0.500','typical; the table goes on with 750 ohm: 4.452 A and 549 ohm: 6.068 A','current_limit_vs_resistor','rilim_kohm','current_limit_A')},
 equations={'current_limit_setting':('RILM = 3334/ILIM, ohm with ILIM in A','p. 21 equation 5','549 ohm gives 6.07 A, as in the table'),'rise_time_setting':('CdVdt = 2000/SR, pF with SR in V/ms','p. 21 equation 4','1800 pF gives 1.11 V/ms; the table has 1.09 at 12 V')},
 parts={f'TPS25946{n}{k}RPWR':dict(pkg='RPW',what=w+x,pins=f'EN/UVLO OVLO {p} IN OUT DVDT GND ILM ITIMER') for n,p,x in (('0','PG PGTH',', power good output with adjustable threshold'),('1','SPLYGD FLT',', input good and fault outputs')) for k,w in (('A','tries again after a fault'),('L','stays off after a fault'))})


rowgen.PADS['YBH6'] = ('YBH0006-C02','DSBGA-6 (YBH0006-C02)',[.706,1.106,.4],[[f'{r}{c}',.4*c-.6,.4*i-.4,.2,.2] for i,r in enumerate('ABC') for c in (1,2)],'0.2 0.4')
F['ti/tps22950'] = dict(maker=TI,family='Texas Instruments TPS22950, load switch',summary='1.8 to 5.5 V, 34 mOhm load switch with adjustable current limit, output discharge and fault output; {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|5|1.8//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|VIN, VOUT, VON, VFLT
iout_pulse_A|5|//4.1|1|TJ 85 C, 2 % duty cycle
en_high_V|5|1//|1|~
en_low_V|5|//0.35|1|~
rds_on_mohm|6|/34/41|1|VIN 5 V, 200 mA, 25 C
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//54|1|VIN 5 V, 200 mA, -40 to 125 C
quiescent_uA|6|/44/60|1|on, output open, -40 to 125 C
shutdown_uA|6|/0.2/0.4|1|off, output at ground, 25 C; 46 max to 125 C
current_limit_A|6|1.54/2/2.46|1|RILIM 610 ohm, 0.5 V over the switch|~
limit_response_us|6|/5/|1|hard short
discharge_ohm|7|/100/160|1|VIN 5 V, off
rise_time_us|7|/600/|1|VIN 5 V, 1 uF, 100 ohm
turn_on_us|7|/800/|1|VIN 5 V, 1 uF, 100 ohm
turn_off_us|7|/20/|1|VIN 5 V, 1 uF, 100 ohm
tsd_C|7|/170/|1|rising
tsd_falling_C|7|/150/|1|falling
tj_max_C|5|-40//150|1|recommended""",
 gaps=dict(rds_on_vs_temperature='Figure 7-3 is against the input voltage, with curves at -40, 25, 85 and 125 C; the table has 41 mOhm max at 25 C, 49 to 85 C and 54 to 125 C.'),
 curves={**tab(6,'1.8:67 3.3:41 5:34','typical, 200 mA, 25 C'),**tab(6,'1.15:1 2.21:0.5','typical; the table goes on with 610 ohm: 2 A and 19.2 kohm: 0.05 A','current_limit_vs_resistor','rilim_kohm','current_limit_A')},
 equations={'current_limit_setting':('ILIM = 1.18*RILIM^-1.072, A with RILIM in kohm','p. 14 equation 1','0.61 kohm gives 2.0 A, as in the table')},
 parts={m:dict(pkg=pkg,what=w,pins='ON VIN GND ILIM VOUT FLT' if pkg=='DDC' else 'A1=ON A2=FLT B1=VIN B2=VOUT C1=GND C2=ILIM',
        rows=f'iout_max_A|5|//{a}|1|absolute maximum continuous current\n'+ti(*th)+('\nreverse_leakage_uA|7|/38/|1|into the output at 5 V, input at 0 V, off\nreverse_threshold_mV|7|/44/|1|VOUT - VIN that turns the switch off; 16 mV release\nreverse_response_us|7|/3/|1|VOUT 1 V above VIN' if 'L' not in m else ''),
        gaps=dict(reverse_leakage_uA='This version has no reverse current blocking (p. 3).') if 'L' in m else {})
        for m,pkg,a,th,w in (('TPS22950CDDCR','DDC','3.2',('104.8',5,'DDC','57.6','36.3'),'3.2 A, reverse blocking, an overload is held at the limit'),('TPS22950YBHR','YBH6','2.7',('135.8',5,'YBH','1.4','39.5'),'2.7 A, reverse blocking, an overload is held at the limit'),
          ('TPS22950LYBHR','YBH6','2.7',('135.8',5,'YBH','1.4','39.5'),'2.7 A, stays off after an overload of 0.12 ms'))})

rowgen.PADS['YPH6'] = ('YPH0006','DSBGA-6 (YPH0006)',[.862,1.3625,.4],[[f'{r}{c}',.5*c-.75,.5*i-.5,.23,.23] for i,r in enumerate('ABC') for c in (1,2)],'0.23 0.5')
F['ti/tps22925'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='0.65 to 3.6 V, 3 A, 9.2 mOhm N-channel load switch with controlled rise and reverse blocking when off, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|0.65//3.6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//4|1|VIN, ON, VOUT
iout_max_A|4|//3|1|absolute maximum continuous current, 60 C
iout_pulse_A|4|//4|1|100 us, 2 % duty cycle
en_high_V|4|0.9//|1|~
en_low_V|4|//0.45|1|~
rds_on_mohm|5|/9.2/13|1|VIN 3.6 V, 200 mA, 25 C
vin_at_V|5|/3.6/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//16|1|VIN 3.6 V, 200 mA, -40 to 105 C
quiescent_uA|5|/29/71|1|VIN 3.6 V, no load, -40 to 85 C; 84 max to 105 C
shutdown_uA|5|/0.5/5|1|VIN 3.6 V, output at ground, -40 to 85 C; 9 max to 105 C
reverse_leakage_uA|5|/0.2/2.5|1|out of the input at 0 V, output at 3.6 V, off, -40 to 85 C; the sheet prints it negative|~
turn_off_us|6|/3/|1|VIN 3.6 V, 0.1 uF, 10 ohm
tj_abs_max_C|4|//125|1|absolute maximum
"""+ti('110.9',4,'YPH','1.2','30.4'),
 gaps=dict(current_limit_A=NOLIM),
 curves={**tab(5,'0.65:13.1 1:10.2 1.2:9.5 1.8:9.2 2.5:9.2 3.6:9.2','typical, 200 mA, 25 C'),**seen('p. 8 Figure 5, 3.6 V curve','-40:7.5 25:9.3 85:10.9 150:12.5','typical, VIN 3.6 V, 200 mA; x = junction temperature')},
 parts={f'TPS22925{r}{n}YPHR':dict(pkg='YPH6',pins='A1=VOUT A2=VIN B1=VOUT B2=VIN C1=GND C2=ON',what=f'{t} us rise time at 3.6 V, with{"out" if n else ""} output discharge',
        rows=f'rise_time_us|6|/{t}/|1|VIN 3.6 V, 0.1 uF, 10 ohm\nturn_on_us|6|/{o}/|1|VIN 3.6 V, 0.1 uF, 10 ohm'+('' if n else '\ndischarge_ohm|6|/150/205|1|VIN 3.6 V, off, -40 to 85 C; 215 max to 105 C'),gaps=dict(discharge_ohm=NODIS) if n else {}) for r,t,o in (('B',97,110),('C',810,900)) for n in ('','N')})


rowgen.PADS['PWP14'] = ('PWP0014K','HTSSOP-14 with pad (PWP0014K)',[5,4.4,1.2],rowgen.dual(14,5.8,.65,1.5,.45,pad=(3.4,5)),'1.5 0.45 0.65 5.8 3.4 5')
F['ti/tps1h100-q1'] = dict(maker=TI,family='Texas Instruments TPS1H100-Q1, high-side switch',summary='3.5 to 40 V, 4 A, 80 mOhm automotive high-side switch with adjustable current limit, output clamp and {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|6|5//40|1|nominal operating voltage; 3.5 to 5 V with a higher on-resistance|~
vin_abs_max_V|4|//48|1|supply, shorter than 400 ms
iout_max_A|4|0//4|1|recommended nominal DC load current
en_high_V|6|2//|1|~
en_low_V|6|//0.8|1|~
uvlo_rising_V|6|3.5/3.7/4|1|supply rising
uvlo_falling_V|6|3/3.2/3.5|1|supply falling
rds_on_mohm|6|/80/100|1|supply above 5 V, 25 C
vin_at_V|7|/13.5/|1|supply of the typical curves; the table row holds above 5 V|~
rds_on_hot_mohm|6|//166|1|supply above 5 V, 150 C
quiescent_uA|6|//5|1000|on, no load, diagnosis off
shutdown_uA|6|//0.5|1|13.5 V, output at ground, 25 C; 5 max at 125 C
current_limit_A|6|7//13|1|internal limit
clamp_V|6|50//70|1|supply to output, inductive load switched off
turn_on_us|9|20//50|1|delay to 10 % of the output, 13.5 V, 10 ohm
turn_off_us|9|20//50|1|delay to 90 % of the output, 13.5 V, 10 ohm
slew_rate_V_us|9|0.1//0.5|1|10 to 90 %, 13.5 V, 10 ohm
tsd_C|7|/175/|1|rising
tj_abs_max_C|4|-40//150|1|absolute maximum
"""+ti('41',5,'PWP','29.7','25.1','2.7'),
 gaps=dict(discharge_ohm=NODIS,reverse_leakage_uA='The switch does not block reverse current: the body diode conducts up to 2 A when the output is above the supply (p. 6).',rise_time_us='The sheet gives the slew rate, 0.1 to 0.5 V/us (p. 9).',
   rds_on_vs_vin='Figure 15 on p. 12 has curves at 3.5, 5, 13.5 and 40 V that lie on each other; the table on p. 6 has 120 mOhm at 3.5 V.'),
 curves={**seen('p. 12 Figure 15','-40:59 25:82 75:97 125:127','typical, supply 3.5 to 40 V')},
 equations={'current_limit_setting':('RCL = VCL,th*KCL/ILIM = 1.233 V*2000/ILIM','p. 19 equation 2 with the constants of p. 7','493.2 ohm gives 5 A, as on p. 33; +-20 % from 0.5 A, +-14 % from 1.6 A')},
 parts={f'TPS1H100{k}QPWPRQ1':dict(pkg='PWP14',what=w,pins=f'NC GND IN NC OUT OUT OUT VS VS VS NC DIAG_EN CL {p} PAD') for k,w,p in (('A','a status output','ST'),('B','a load current monitor','CS'))})


F['lcsc/C3210761'] = dict(maker=TI,revision='REVISED DECEMBER 2020',family='Texas Instruments LM73100, ideal diode switch',summary='2.7 to 23 V, 5.5 A, 28 mOhm integrated ideal diode with reverse polarity and reverse current blocking, adjustable slew rate and voltage lockouts, and a load current monitor; {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|5|2.7//23|1|recommended operating conditions
vin_abs_max_V|4|-15//28|1|IN; the lower end is also bounded by VOUT - 21 V|~
iout_max_A|5|//5.5|1|recommended continuous switch current
rds_on_mohm|6|/28.4/|1|VIN 12 V, 3 A, 25 C
vin_at_V|6|/12/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//44.85|1|VIN 2.7 to 23 V, -40 to 125 C
quiescent_uA|6|/426/509|1|VIN 12 V, enabled
standby_uA|6|/74.5/97.6|1|EN/UVLO between its two thresholds
shutdown_uA|6|/4.6/8.2|1|EN/UVLO below its lower threshold
trip_current_A|6|/21.9/|1|fixed fast trip
limit_response_us|7|/500/|0.001|fast trip
monitor_gain_uA_A|6|153/181/207|1|IMON, 1 to 5.5 A
en_rising_V|6|1.183/1.2/1.223|1|EN/UVLO
en_falling_V|6|1.076/1.09/1.116|1|EN/UVLO
ovlo_rising_V|6|1.183/1.2/1.223|1|OVLO pin
ovlo_falling_V|6|1.076/1.09/1.116|1|OVLO pin
overvoltage_response_us|7|/1.1/|1|
uvlo_rising_V|6|2.44/2.53/2.64|1|IN
uvlo_falling_V|6|2.35/2.42/2.55|1|IN
reverse_leakage_uA|6|/4.8/|1|VOUT 12 V, VIN 0 V, unpowered
reverse_threshold_mV|6|22.7/29.3/36.5|1|VOUT - VIN that turns the switch off
reverse_response_us|7|/1/|1|VOUT - VIN 1.3 times the threshold
rise_time_us|8|/0.35/|1000|VIN 12 V, dVdt open, 100 ohm, 1 uF
turn_off_us|8|/25.32/|1|delay, VIN 12 V, 100 ohm, 1 uF
slew_rate_V_us|8|/28.1/|0.001|VIN 12 V, dVdt open
slew_constant_uA|7|1.15/2.34/3.66|1|charging current of the dVdt pin
tsd_C|7|/154/|1|rising
tsd_hysteresis_C|7|/10/|1|
tj_max_C|5|-40//125|1|recommended
theta_ja_K_W|5|/41.7/|1|4-layer board with 8 vias under the part; 74.5 on the JEDEC board without vias""",
 gaps=dict(en_high_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',en_low_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',discharge_ohm=NODIS,
   current_limit_A='The part has no adjustable limit, only the fixed fast trip of trip_current_A.',rds_on_vs_temperature='The sheet has no such figure; the forward drop against current is given at -40, 25 and 125 C (Figure 6-3).'),
 curves=seen('p. 9 Figure 6-2, 3 A curve','2.7:30.5 3.3:28.9 5:28.7 12:29.2 23:28.2','typical, 3 A','rds_on_vs_vin','vin_V'),
 equations={'rise_time_setting':('SR = 2000/CdVdt, V/ms with CdVdt in pF','p. 19 equation 4','3300 pF gives 0.61 V/ms; the switching table has 0.61 at 12 V')},
 parts={'LM73100RPWR':dict(pkg='RPW',pins='EN/UVLO OVLO PG PGTH IN OUT DVDT GND IMON DNC',what='stays off after a fast trip')})

F['ti/tps2021'] = dict(maker=TI,family='Texas Instruments TPS202x, power switch',summary='2.7 to 5.5 V, {what} A, 33 mOhm N-channel power switch with fixed current limit and slow rise, enabled by a low level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|IN, EN|~
rds_on_mohm|5|/33/36|1|VIN 5 V, 1.8 A, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|/44/50|1|VIN 5 V, 1.8 A, 125 C
rds_on_3V3_mohm|5|/37/41|1|VIN 3.3 V, 1.8 A, 25 C
quiescent_uA|5|/58/75|1|no load, 25 C; 100 max to 125 C
shutdown_uA|5|/0.3/1|1|no load, 25 C; 10 max to 125 C
switch_leakage_uA|5|//10|1|output at ground, off, -40 to 125 C|~
en_high_V|5|2//|1|turns the switch off
en_low_V|5|//0.8|1|turns the switch on; VIN 4.5 to 5.5 V, 0.5 below 4.5 V
rise_time_us|5|/6.1/|1000|VIN 5.5 V, 1 uF, 10 ohm, 25 C|~
turn_on_us|5|//20|1000|100 uF, 10 ohm|~
turn_off_us|5|//40|1000|100 uF, 10 ohm
uvlo_rising_V|5|2//2.5|1|the sheet prints it as the low-level input voltage of the lockout
uvlo_hysteresis_mV|5|/100/|1|25 C
tsd_C|3|/140/|1|approximately|~
tsd_hysteresis_C|3|/20/|1|approximately|~
tj_max_C|4|-40//125|1|recommended operating virtual junction temperature
theta_ja_K_W|19|/172/|1|SOIC; no board is named|~""",
 notes=['The switch is on while EN is low: en_low_V enables it and en_high_V disables it.'],
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA='The tables give no current into the output with the switch off.'),
 curves={**tab(5,'3.3:37 5:33','typical, 1.8 A, 25 C'),**tab(5,'25:33 85:38 125:44','typical, VIN 5 V, 1.8 A; x = junction temperature','rds_on_vs_temperature','temperature_C')},
 parts={f'TPS202{n}DR':dict(pkg='D8',pins='GND IN IN EN OC OUT OUT OUT',what=i,rows=f'iout_max_A|4|0//{i}|1|recommended continuous output current\ncurrent_short_A|5|{l}|1|VIN 5.5 V, enabled into a short, 25 C') for n,i,l in
        ((0,'0.2','0.22/0.3/0.4'),(1,'0.6','0.66/0.9/1.1'),(2,'1','1.1/1.5/1.8'),(3,'1.5','1.65/2.2/2.7'),(4,'2','2.2/3/3.8'))})

F['ti/tps25961'] = dict(maker=TI,family='Texas Instruments TPS25961, eFuse',summary='2.7 to 19 V, 2 A, 106 mOhm eFuse with adjustable current limit and voltage lockouts; {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|2.7//19|1|recommended operating conditions
vin_abs_max_V|4|-0.3//21|1|IN
iout_max_A|4|//2|1|recommended continuous switch current
rds_on_mohm|6|/106/177|1|VIN 4.5 to 19 V, 1 A, RILIM 34.48 kohm; the resistance rises when a lower limit is set
vin_at_V|6|/12/|1|input of the electrical table|~
rds_on_low_vin_mohm|6|/132/240|1|VIN 2.7 to 4.5 V, 1 A, RILIM 34.48 kohm
quiescent_uA|6|/130/165|1|enabled
standby_uA|6|/144/230|1|EN/UVLO between its two thresholds
shutdown_uA|6|/0.6/1.5|1|EN/UVLO below its lower threshold
current_limit_A|6|1.189/1.45/1.711|1|RILIM 34.48 kohm, 25 C
current_limit_set_A|6|0.116//2.36|1|typical limits of the table, ILIM open to RILIM 25 kohm|~
trip_current_A|6|/8.25/|1|fast trip
limit_response_us|7|/30/|1|1.5 times the limit, until within 5 %; 5 us into a short
en_rising_V|6|1.2/1.24/1.27|1|EN/UVLO
en_falling_V|6|1.1/1.132/1.16|1|EN/UVLO
ovlo_rising_V|6|1.2/1.24/1.27|1|OVLO pin
ovlo_falling_V|6|1.1/1.13/1.161|1|OVLO pin
vin_ovp_V|6|5.55/5.98/6.5|1|fixed threshold on IN with OVLO grounded, 25 C
overvoltage_response_us|7|/1.3/|1|
uvlo_rising_V|6|2.46/2.54/2.61|1|IN
uvlo_falling_V|6|2.31/2.42/2.54|1|IN
rise_time_us|7|/1.83/|1000|VIN 12 V, 100 ohm, 1 uF
turn_on_us|7|/4.2/|1000|VIN 12 V, 100 ohm, 1 uF
turn_off_us|7|/14.22/|1|delay, VIN 12 V, 100 ohm, 1 uF
slew_rate_V_us|7|/5.17/|0.001|VIN 12 V
retry_ms|7|/110/|1|after a thermal shutdown
tsd_C|6|/170/|1|rising
tsd_hysteresis_C|6|/30/|1|
tj_max_C|4|-40//125|1|recommended
"""+ti('74.1',5,'DRV','80.4','39.0','16.8'),
 gaps=dict(en_high_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',en_low_V='EN/UVLO is a comparator input: en_rising_V and en_falling_V.',discharge_ohm=NODIS,reverse_leakage_uA='The sheet names no reverse blocking; the output may be at most 0.3 V above the input (p. 4).',
   rds_on_vs_vin='The table has two ranges: 132 mOhm typ from 2.7 to 4.5 V and 106 from 4.5 to 19 V.'),
 curves=seen('p. 12 Figure 6-27, 12 V curve','-40:82 25:106 85:136 125:160','typical, VIN 12 V, RILIM below 58.8 kohm; x = ambient temperature'),
 equations={'current_limit_setting':('RILIM = 50000/ILIM, ohm with ILIM in A, from 0.2 A','p. 17 equation 5','34.48 kohm gives 1.45 A, as in the table')},
 parts={'TPS25961DRVR':dict(pkg='DRV',pins='OUT OVLO ILIM GND EN/UVLO IN PAD',what='three retries after a thermal shutdown, then off')})

rowgen.PADS['DSS'] = ('DSS0012B','WSON-12 (DSS0012B)',[3,2,.8],rowgen.dual(12,1.9,.5,.5,.25,pad=(1,2.65)),'0.5 0.25 1.9 1 2.65')
F['ti/tps25820'] = dict(maker=TI,family='Texas Instruments TPS2582x, USB Type-C source switch',summary='4.5 to 5.5 V, 1.5 A, 64 mOhm USB Type-C source controller and power switch with fixed current limit and output discharge; {what}',
 rows="""channels_count|1|/1/|1|the switch from IN to OUT|~
vin_V|4|4.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|all pins
iout_max_A|4|//1.5|1|recommended, OUT
en_high_V|4|2//|1|EN, CHG
en_low_V|4|//0.8|1|EN, CHG
rds_on_mohm|5|/64/70|1|1.5 A, 25 C; the table holds from 4.5 to 5.5 V
rds_on_hot_mohm|5|/64/98|1|1.5 A, -40 to 125 C
quiescent_uA|7|/310/355|1|enabled with a sink attached, 1.5 A advertised; 210 typ at the default current|~
standby_uA|7|/1/4|1|enabled, CC lines open, -40 to 85 C
shutdown_uA|7|//1|1|EN low, -40 to 85 C
reverse_leakage_uA|5|/0/3|1|VOUT 5.5 V, EN low, -40 to 85 C
current_limit_A|5|1.6/1.72/1.84|1|REF at 100 kohm
limit_response_us|7|/1.5/4|1|short circuit
discharge_ohm|5|400/500/600|1|VOUT 4 V
uvlo_rising_V|6|3.9/4.1/4.3|1|IN
uvlo_hysteresis_mV|6|/100/|1|
rise_time_us|7|0.5/0.8/1.2|1000|5 V, 1 uF, 100 ohm
turn_on_us|7|2.1/3.2/4.5|1000|5 V, 1 uF, 100 ohm
turn_off_us|7|0.8/1.3/1.9|1000|5 V, 1 uF, 100 ohm
fault_delay_ms|7|5.6/8.2/10.6|1|overcurrent
tsd_C|6|155//|1|whole device
tsd_limit_C|6|135//|1|while limiting the current
tsd_hysteresis_C|6|/20/|1|
tj_max_C|4|-40//125|1|recommended
"""+ti('57.7',5,'DSS','53.7','24.1','7.4'),
 gaps=dict(vin_at_V='The table names no input voltage: rds_on_mohm holds over the recommended 4.5 to 5.5 V.',rds_on_vs_vin='The table and the figures give no resistance against the input voltage.'),
 curves=seen('p. 9 Figure 6','-40:50 25:63.5 85:78 125:88','typical; x = junction temperature'),
 parts={'TPS25820DSSR':dict(pkg='DSS',what='with a VCONN switch to the CC pins',pins='IN IN CHG EN FAULT SINK POL REF CC1 GND CC2 OUT PAD'),
        'TPS25821DSSR':dict(pkg='DSS',what='without a VCONN switch',pins='IN IN CHG EN FAULT SINK POL REF CC1 GND CC2 OUT PAD')})

F['ti/tps2557'] = dict(maker=TI,family='Texas Instruments TPS255x, USB power switch',summary='2.5 to 6.5 V, 5 A, 22 mOhm power distribution switch with adjustable current limit, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|IN, OUT, EN, ILIM, FAULT; -7 to 7 V from IN to OUT
iout_max_A|4|0//5|1|recommended continuous output current
en_high_V|4|1.1//|1|~
en_low_V|4|//0.66|1|~
rds_on_mohm|5|/22/25|1|25 C
rds_on_hot_mohm|5|//35|1|-40 to 125 C
quiescent_uA|5|/95/120|1|VIN 6.5 V, RILIM 24.9 kohm, no load
shutdown_uA|5|/0.1/2|1|VIN 6.5 V, no load
current_limit_A|5|4130/4450/4695|0.001|RILIM 24.9 kohm
current_limit_set_A|5|1100//4450|0.001|typical limits of the table, RILIM 100 to 24.9 kohm|~
limit_response_us|6|/3.5/|1|VIN 5 V, short circuit
reverse_leakage_uA|5|/0.01/1|1|VOUT 6.5 V, VIN 0 V, 25 C
uvlo_rising_V|5|/2.35/2.45|1|
uvlo_hysteresis_mV|5|/35/|1|
fault_delay_ms|5|6/9/13|1|overcurrent
tsd_C|5|155//|1|
tsd_limit_C|5|135//|1|while limiting the current
tsd_hysteresis_C|5|/20/|1|
rise_time_us|6|2/3/4|1000|VIN 6.5 V, 1 uF, 100 ohm
turn_on_us|6|//9|1000|1 uF, 100 ohm
turn_off_us|6|//6|1000|1 uF, 100 ohm
tj_max_C|4|-40//125|1|recommended
"""+ti('41.5',5,'DRB','54.5','16.4','3.6'),
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',vin_at_V='The table names no input voltage: rds_on_mohm holds over the recommended 2.5 to 6.5 V.',rds_on_vs_vin='The table and the figures give no resistance against the input voltage.'),
 curves=seen('p. 8 Figure 10','-40:17 0:20 25:21.8 75:25.7 125:30','typical; x = junction temperature'),
 equations={'current_limit_setting':('IOS(nom) = 111704/RILIM^1.0028, mA with RILIM in kohm from 20 to 187','p. 14 equation 1','RILIM 24.9 kohm gives 4446 mA; the table has 4450')},
 parts={m:dict(pkg='DRB',what=w,pins='GND IN IN EN ILIM OUT OUT FAULT PAD',notes=['The switch is on while EN is low: en_low_V enables it and en_high_V disables it.'] if 'low' in w else [])
        for m,w in (('TPS2556DRBR','enabled by a low level'),('TPS2557DRBR','enabled by a high level'))})

rowgen.PADS['DRVD'] = ('DRV0006D','WSON-6 (DRV0006D)',[2,2,.8],rowgen.dual(6,1.95,.65,.45,.3,pad=(1,1.6)),'0.45 0.3 0.65 1.95 1 1.6')
F['ti/tps2550'] = dict(maker=TI,family='Texas Instruments TPS255x, USB power switch',summary='2.5 to 6.5 V, 1.1 A power distribution switch with adjustable folding current limit and reverse protection, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|6|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|IN, OUT, EN, ILIM, FAULT; -7 to 7 V from IN to OUT
iout_max_A|6|0//1.1|1|recommended continuous output current
en_high_V|6|1.1//|1|~
en_low_V|6|//0.66|1|~
quiescent_uA|7|//150|1|VIN 6.5 V, RILIM 15 kohm, no load
shutdown_uA|7|/0.1/1|1|VIN 6.5 V, no load
current_limit_A|6|1600/1700/1800|0.001|largest load current before the limit folds back, RILIM 15 kohm
current_short_A|6|1100/1450/1700|0.001|output at ground, RILIM 15 kohm
current_limit_set_A|6|365//1700|0.001|typical thresholds of the table, RILIM 80.6 to 15 kohm|~
limit_response_us|7|/2/|1|VIN 5 V, short circuit
reverse_threshold_mV|7|95/135/190|1|VOUT - VIN
reverse_response_us|7|3/5/7|1000|VIN 5 V
reverse_leakage_uA|7|/0.01/1|1|VOUT 6.5 V, VIN 0 V, 25 C
uvlo_rising_V|7|/2.35/2.45|1|
uvlo_hysteresis_mV|7|/25/|1|25 C
fault_delay_ms|7|5/7.5/10|1|overcurrent
tsd_C|7|155//|1|
tsd_limit_C|7|135//|1|while limiting the current
tsd_hysteresis_C|7|/15/|1|
rise_time_us|6|/1.0/1.5|1000|VIN 6.5 V, 1 uF, 100 ohm
turn_on_us|6|//3|1000|1 uF, 100 ohm
turn_off_us|6|//3|1000|1 uF, 100 ohm
tj_max_C|6|-40//125|1|recommended""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',vin_at_V='The table names no input voltage: rds_on_mohm holds over the recommended 2.5 to 6.5 V.',rds_on_vs_vin='The table and the figures give no resistance against the input voltage.',
   rds_on_vs_temperature='The table has the limits at 25 and 125 C only.'),
 equations={'current_limit_setting':('IOS(typ) = 28700/RILIM^1.114 + 50, max 25500/RILIM^1.013 + 50, min 39700/RILIM^1.342 + 50, mA with RILIM in kohm from 14.3 to 80.6; this is the folded-back short-circuit current','p. 14 short-circuit current equations','RILIM 15 kohm gives 1455 mA; the table has 1450')},
 parts={f'TPS255{n}{k}R':dict(pkg='DBV6' if k=='DBV' else 'DRVD',what=w,pins='IN GND EN FAULT ILIM OUT' if k=='DBV' else 'OUT ILIM FAULT EN GND IN PAD',
          rows='rds_on_mohm|6|/94/100|1|25 C\nrds_on_hot_mohm|6|//140|1|-40 to 125 C\ntheta_ja_K_W|6|/160/|1|DBV, JEDEC high-K board; 350 on the low-K board' if k=='DBV' else
               'rds_on_mohm|6|/100/115|1|25 C\nrds_on_hot_mohm|6|//150|1|-40 to 125 C\ntheta_ja_K_W|6|/75/|1|DRV, JEDEC high-K board; 140 on the low-K board',
          notes=['The switch is on while EN is low: en_low_V enables it and en_high_V disables it.'] if n==0 else [])
        for n,w in ((0,'enabled by a low level'),(1,'enabled by a high level')) for k in ('DBV','DRV')})

F['ti/tps22965-q1'] = dict(maker=TI,family='Texas Instruments TPS229xx-Q1, load switch',summary='0.8 to 5.5 V, 4 A, 16 mOhm automotive N-channel load switch with bias pin and adjustable rise, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|0.8//5.5|1|recommended operating conditions: at most VBIAS, 5.5 V at its highest|~
vbias_V|4|2//5.5|1|supply of the control circuit
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VBIAS, VON
iout_max_A|4|//4|1|absolute maximum continuous current
iout_pulse_A|4|//6|1|below 300 us, 2 % duty cycle
en_high_V|4|1.2//|1|VBIAS 2.5 to 5.5 V
en_low_V|4|//0.5|1|VBIAS 2.5 to 5.5 V
rds_on_mohm|6|/16/23|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C|~
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//25|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
quiescent_uA|5|/50/75|1|into VBIAS at 5 V, -40 to 105 C
shutdown_uA|5|//2|1|into VBIAS at 5 V, -40 to 105 C
switch_leakage_uA|5|/0.2/8|1|into VIN at 5 V, switch off, -40 to 105 C
rise_time_us|9|/1985/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm, 10 to 90 %
turn_on_us|9|/1600/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_off_us|9|/9/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_abs_max_C|4|//150|1|absolute maximum
"""+ti('72.3',5,'DSG','96.1','42.1','13.2'),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.38*CT + 34, us/V with CT in pF at VBIAS 5 V; rise time 10 to 90 % = SR*VIN','p. 17 equation 1','CT 1000 pF at 5 V: 414*5 = 2070 us; the switching table measures 1985 us')},
 curves={**tab(6,'0.8:16 1.2:16 1.5:16 1.8:16 3.3:16 5:16','typical, VBIAS 5 V, 200 mA, 25 C'),**seen('p. 10 Figure 7-6','-40:13 0:15 105:20 125:25','typical, VIN 0.8 to 5 V, VBIAS 5 V, 200 mA; x = ambient temperature; 125 C belongs to the W versions')},
 parts={'TPS22965TDSGRQ1':dict(pkg='DSG',pins=DSG+' PAD',what='with output discharge',rows='discharge_ohm|6|/225/300|1|VIN 5 V, 1 mA, -40 to 105 C'),
        'TPS22965NTDSGRQ1':dict(pkg='DSG',pins=DSG+' PAD',what='without output discharge',gaps=dict(discharge_ohm=NODIS))})


F['lcsc/C603742'] = dict(maker='onsemi',family='onsemi NCP456R, load switch',revision='April, 2019',summary='0.75 to 5.5 V, 2 A, 24 mOhm load switch with bias supply, reverse blocking and a slope set by a capacitor',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|0.75//5.5|1|operating input
vin_abs_max_V|4|-0.3//6.5|1|IN|~
vbias_V|4|1.2//5.5|1|bias supply, at least the higher of input and output
iout_max_A|4|//2|1|maximum DC current
rds_on_mohm|5|/24/33|1|VIN and VBIAS 3.3 V, 25 C
vin_at_V|5|/3.3/|1|input of rds_on_mohm|~
rds_on_hot_mohm|5|//39|1|VIN and VBIAS 3.3 V, TJ 125 C
quiescent_uA|6|/1.5/6|1|bias current, enabled, VBIAS 3.3 V
shutdown_uA|6|/0.01/0.3|1|input current, disabled, VIN 3.3 V
rise_time_us|5|/0.1/0.3|1000|VIN 3.3 V, no capacitor at GATE, 1 uF, 25 ohm
turn_on_us|5|/50/120|1|to 10 % of the output, VIN 3.3 V, no capacitor at GATE
reverse_threshold_mV|6|/32/|1|output above input that turns the switch off, enabled or not
en_high_V|6|0.9//|1|enabled
en_low_V|6|//0.4|1|disabled
theta_ja_K_W|4|/100/|1|CSP6, depends on the board
tj_abs_max_C|4|//125|1|maximum junction temperature|~""",
 gaps=dict(current_limit_A=NOLIM,discharge_ohm=NODIS,reverse_leakage_uA='The sheet gives the threshold of the reverse blocking but no leakage.',rds_on_vs_temperature='The table gives 25 C and 125 C only.'),
 curves=tab(5,'1.2:28 1.5:26 1.8:25 3.3:24 5.5:24','typical, VBIAS = VIN, 25 C'),
 notes=['A capacitor at GATE slows the slope at 3.3 V input to 1 ms with 1 nF and 11 ms with 10 nF (p. 5).'],
 parts={'NCP456RFCCT2G':dict(pkg=dict(name='WLCSP-6 (1.25 x 0.85 mm, case 567GZ)',body_mm=[1.25,.85,.62],lands_mm=[[f'{r}{c+1}',.4*c-.2,.4*i-.4,.25,.25] for i,r in enumerate('ABC') for c in (0,1)],loc='p. 12 mounting footprint, round lands of 0.25 mm'),
   pins='A1=EN A2=GATE B1=IN B2=OUT C1=VBIAS C2=GND')})

# unencrypted models of Texas Instruments: literature number, title, parts, what ngspice made of them
MODELS = """
SLVMD40|LM66100 Unencrypted PSpice Transient Model Package (Rev. B)|LM66100|not simulated
SLVMDM2|LM66200 Unencrypted PSpice Transient Model Package|LM66200|not simulated
SLVM323|TPS2051C Unencrypted PSpice Transient Model Package (Rev. A)|TPS2051C|not simulated
SLVM320|TPS2065C Unencrypted PSpice Transient Model Package (Rev. A)|TPS2065C[^2]*$|not simulated
SLVMDI4|TPS2116 PSpice Unencrypted Transient Model (Rev. A)|TPS2116|not simulated
SLVMCO8|TPS2121 Unencrypted PSpice Transient Model Package (Rev. A)|TPS2121|not simulated
SLVMBV7|TPS22810 and TPS22810-Q1 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22810|not simulated
SLVM940|TPS22913C Unencrypted PSpice Transient Model Package (Rev. A)|TPS22913C|not simulated
SLVMAH4|TPS22913B Unencrypted PSpice Transient Model Package (Rev. A)|TPS22913B|not simulated
SLVMC59|TPS22916B Unencrypted PSpice Transient Model Package (Rev. B)|TPS22916BY|not simulated
SLVMC60|TPS22916C Unencrypted PSpice Transient Model Package (Rev. B)|TPS22916CY|not simulated
SLVMC64|TPS22916CN Unencrypted PSpice Transient Model Package (Rev. B)|TPS22916CNY|not simulated
SLVMC65|TPS22916CL Unencrypted PSpice Transient Model Package (Rev. C)|TPS22916CLY|not simulated
SLVMCE9|TPS22917 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22917D|not simulated
SLVMBI6|TPS22918 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22918|not simulated
SLVMCW8|TPS22919 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22919|not simulated
SLVM939|TPS22929D Unencrypted PSpice Transient Model Package (Rev. A)|TPS22929D|not simulated
SLVMD59|TPS22948 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22948|not simulated
SLVMAS6|TPS22953 Unencrypted PSpice Transient Model Package (Rev. B)|TPS22953|not simulated
SLVM831|TPS22965 and TPS22965(W)-Q1 Unencrypted PSpice Transient Model Package (Rev. B)|TPS22965D|not simulated
SLVMAU8|TPS22965N, TPS22965N(W)-Q1 Unencrypted PSpice Transient Model Package (Rev. B)|TPS22965N|not simulated
SLVM680|TPS22966 Unencrypted PSpice Transient Model Package (Rev. B)|TPS22966|not simulated
SLVMBP1|TPS22975N Unencrypted PSpice Transient Model Package (Rev. A)|TPS22975N|not simulated
SLVMBV5|TPS22976N Unencrypted PSpice Transient Model Package (Rev. A)|TPS22976N|not simulated
SLVMBV6|TPS22976 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22976D|not simulated
SLVMA73|TPS25200 Unencrypted PSpice Transient Model Package (Rev. A)|TPS25200|not simulated
SLVM425|TPS2553 Unencrypted PSpice Transient Model Package (Rev. B)|TPS2553D.*R$|not simulated
SLVMCB1|TPS259525 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259525|not simulated
SLVMCB2|TPS259573 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259573|not simulated
SLVMCB3|TPS259533 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259533|not simulated
SLVMCB4|TPS259570 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259570|not simulated
SLVMCB5|TPS259521 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259521|not simulated
SLVMCB6|TPS259530 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259530|not simulated
SLVMCB7|TPS259531 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259531|not simulated
SLVMCB8|TPS259535 Unencrypted PSpice Transient Model Package (Rev. B)|TPS259535|not simulated
SLVMCB9|TPS259541 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259541|not simulated
SLVMCC0|TPS259571 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259571|not simulated
SLVMCC1|TPS259540 Unencrypted PSpice Transient Model Package (Rev. B)|TPS259540|not simulated
SLVMCC2|TPS259520 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259520|not simulated"""
# The drawings of these have the shorter side first.
for _k in 'onsemi/ncp339 ti/tps22950 ti/tps22925 ti/tps22963c ti/tps22990 ti/tps22992 ti/tps22995 ti/tps2113a ti/tps25940 ti/tps2660'.split():
    F[_k]['turn'] = True
# The sheets of these connect the exposed pad to ground.
for _k in '''lcsc/C141321 lcsc/C1511768 lcsc/C212302 onsemi/ncp330 onsemi/ncp380 ti/tps1663 ti/tps1h100-q1 ti/tps2051b ti/tps2066c ti/tps2068e ti/tps2113a
ti/tps22958 ti/tps22965-q1 ti/tps22968 ti/tps2550 ti/tps2557 ti/tps25820 ti/tps25961 ti/tps2663'''.split():
    F[_k]['pad'] = 'GND'
# These say junction to case and not to which face. With an exposed pad the value is taken to its solder side.
for _k in 'lcsc/C211404','lcsc/C2680357','lcsc/C2649430','lcsc/C2653639','lcsc/C1511768','lcsc/C212302':
    for _q in F[_k]['parts'].values():
        _r = next(l for l in (_q.get('rows','')+'\n'+F[_k]['rows']).splitlines() if l.startswith('theta_jc_K_W|')).split('|')
        _r[4] += '; junction to case'+('' if 'DFN' in _q['pkg']['name'] else ', face not stated')
        _q['rows'] = _q.get('rows','')+'\n'+'|'.join(_r)
F['ti/tps2068e'].setdefault('notes',[]).append('The sheet connects the exposed pad of the DGN package to ground and allows it open (p. 4).')
F['ti/tps1h100-q1'].setdefault('notes',[]).append('The sheet connects the thermal pad to device GND or leaves it open (p. 3).')
rowgen.link(F,MODELS)


if __name__=='__main__':
    sys.exit(rowgen.main('load_switch',F,__doc__))
