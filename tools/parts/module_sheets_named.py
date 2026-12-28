# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Declared sheets of module series of which boards name one or two parts, for partgen_module.py (see module_sheets.py)."""
from module_sheets import (BASIC,CUI_COND,CUI_ENV,CUI_OUT,END,LGA,NO_IQ_AC,NO_IQ_CUI,NON_ISOLATED,OLD_CUI,PINS3,RANGES,SHEETS,TMR_P,UNREG,ambient,case,cload,clock,codes,iq,iso,model,noise,
                           ripple,row,temps,typ,withstand)
from module_sheets_more import GEN,IN,MECH,OUT,acdc,irm,irm_rows

SIDE = 'Dimension and Physical Characteristics'

# --- RECOM -------------------------------------------------------------------------------------------------------------------------
SHEETS['rpm33-2'] = dict(maker='RECOM',docs=[('rpm33-2','REV.: 8/2021')],series='RECOM RPM-2.0',summary='non-isolated step-down module, 2 A, surface mount',code='(.*)',match='(?i){0}'+END,
    table=[(1,'Selection Guide','{mpn} {vl} - {vh} {vo} {any} - 6.0 {a} {effmin} - {effmx} {cout}')],
    rows=row('quiescent_uA',1,'/30/',1,BASIC,'no load, 12 V input','Quiescent Current 30uA')+row('clock_kHz',2,'/1.25/',1e3,BASIC,'internal operating frequency','Internal Operating Frequency 1.25MHz')+
         row('ripple_mV',2,'/60/',1,BASIC,'peak to peak, 20 MHz bandwidth, ferrite bead of 80 ohm at 100 MHz','20MHz BW, 80Ohm @ 100MHz 60mVp-p')+
         ambient(6,105,'(refer to derating graph) -40°C to +105°C','Environmental')+case(6,110,'(see dimension drawing) +110°C','Environmental'),
    parts={f'RPM{v}-2.0':row('input_full_load_A',1,typ(i),1,BASIC,'full load, 12 V input',f'{v.replace(".0","")}Vout {i}A') for v,i in (('3.3','0.6'),('5.0','0.9'))},
    package=(*LGA,7,SIDE,'Dimension (LxWxH) 12.19 x 12.19 x 3.75mm'),gaps={'isolation_kV':NON_ISOLATED},
    notes=['Below about the output voltage plus the drop the module passes the input through at 100 % duty cycle.'])


def rpmh(v,iin,iq_,mx,itext,f,ftext,r,rtext):
    return (row('input_full_load_A',2,typ(iin),1e-3,BASIC,'full load, 48 V input',f'{v} {iin}mA')+row('quiescent_uA',2,f'/{iq_}/{mx}',1,BASIC,'no load, 48 V input',f'{itext} {iq_}uA {mx}uA')+
            clock(2,typ(f),'48 V input',f'{ftext} {f}kHz')+row('ripple_mV',2,f'/{r}!/100!',1,BASIC,'peak to peak, 20 MHz bandwidth, 22 uF at the output; the maximum is one for the series',f'{rtext} {r}mVp-p && 100mVp-p'))


SHEETS['rpmh05'] = dict(maker='RECOM',docs=[('rpmh05','REV.: 1/2020')],series='RECOM RPMH-0.5',summary='non-isolated step-down module, 0.5 A, 65 V input, surface mount',code='(.*)',match='(?i){0}'+END,
    table=[(1,'Selection Guide','{mpn} {vl} - {vh} {vo} {any} - {x} {a} {eff.typ} {cout}',{'eff':'full load, 48 V input'})],
    rows=ambient(7,105,'(refer to “Derating Graph“) -40°C to +105°C','Environmental','operating ambient range from -40 C, with derating above 95 C')+case(7,105,'(refer to “Dimension Drawing“) +105°C','Environmental'),
    parts={'RPMH3.3-0.5':rpmh('3.3Vout','48','16','50','3.3Vout, 5.0Vout','300','3.3Vout','20','3.3Vout'),'RPMH5.0-0.5':rpmh('5.0Vout','68','16','50','3.3Vout, 5.0Vout','400','Internal Operating Frequency 5.0Vout','35','5.0Vout'),
           'RPMH12-0.5':rpmh('12Vout','152','50','100','12Vout, 15Vout','600','12Vout, 15Vout, 24Vout','40','12Vout'),'RPMH24-0.5':rpmh('24Vout','281','100','150','24Vout','600','12Vout, 15Vout, 24Vout','30','15Vout, 24Vout')},
    package=(*LGA,9,SIDE,'Dimension (LxWxH) 12.19 x 12.19 x 3.75mm'),gaps={'isolation_kV':NON_ISOLATED})
RS6_IQ = {'05':('105','5VDC 105mA'),'12':('55','2VDC 55mA'),'24':('28','24VDC 28mA'),'48':('14','48VDC 14mA')}
RS6_P = {'1':'VIN-','2':'VIN+','3':'CTRL','5':'TRIM','6':'VOUT+','7':'VOUT-','8':'NC'}
SHEETS['rs6'] = dict(maker='RECOM',docs=[('rs6','REV.: 10/2024')],series='RECOM RS6',summary='isolated regulated DC-DC module, 6 W, SIP8',
    table=lambda p:[(1,'Selection Guide','{mpn} {vl} - {vh} ±{vo} ±{ma} {eff.typ} ±{cout}' if p[-1]=='D' else '{mpn} {vl} - {vh} {vo} {ma} {eff.typ} {cout}',{'eff':'full load, nominal input','cout':'largest capacitive load, lowest input'})],
    rows=row('clock_kHz',2,'200//',1,BASIC,'0 to 100 % load, least value; the sheet states no upper end','Internal Operating Frequency 0-100% load 200kHz')+ripple(2,'50','75','1 uF at the output','20MHz BW 50mVp-p 75mVp-p')+
         row('isolation_kV',5,'2//',1,'Regulations and Protections','DC, input to output, tested 1 s','tested for 1 second 2kVDC')+row('isolation_capacitance_pF',5,'//110',1,'Regulations and Protections','input to output','Isolation Capacitance 110pF max.')+
         ambient(5,75,'full load (see graph) -40°C to +75°C','Environmental','operating ambient range from -40 C, full load')+case(5,105,'Maximum Case Temperature +105°C','Environmental'),
    parts={f'RS6-{i}{o}':row('quiescent_uA',2,f'//{RS6_IQ[i][0]}',1e3,BASIC,'no load, nominal input',RS6_IQ[i][1])
           for i,o in (('05','05S'),('12','05S'),('12','12S'),('12','15S'),('12','12D'),('24','05S'),('24','12S'),('24','15D'),('48','05S'))},
    package=lambda p:('SIP8 21.8x9.2x11.1mm',[21.8,9.2,11.1],{**RS6_P,'5':'NC','7':'COM','8':'VOUT-'} if p[-1]=='D' else RS6_P,7,SIDE,'Dimension (LxWxH) 21.8 x 9.2 x 11.1mm'),
    notes=['The sheet labels the line of the 12 V input in its table of quiescent currents 2VDC.'])

# --- CUI ---------------------------------------------------------------------------------------------------------------------------
SHEETS['P78E-1000'] = dict(maker='CUI Inc',docs=[('P78E-1000','03/22/2023')],series='CUI P78E-1000',summary='non-isolated step-down module, 1 A, 36 V input, pins of a 78xx',
    rows=row('quiescent_uA',2,'/0.3/1',1e3,'Input','no load, positive output','positive outputs 0.3 1 mA')+row('cout_max_uF',2,'//680',1,'Output','positive output','for positive output applications 680 uF')+
         row('clock_kHz',2,'/520/',1,'Output','nominal input, full load','switching frequency at nominal input voltage, full load 520 kHz')+ambient(3,85,'see derating curves -40 85 °C',CUI_ENV)+
         row('cin_uF',1,'/22/',1,'Model, note 1','input capacitor, 50 V, required for an input above 30 V','For input voltages higher than 30 Vdc, a 22 uF / 50 V input capacitor is required'),
    parts={f'P78E{k}-1000':model(f'24 {lo}~36 {v} 1000 {v} 75 {e}',lo,'36',v,'1000',e,rip='75',note=CUI_OUT+', 20 to 100 % load') for k,lo,v,e in (('03','6','3.3','90'),('05','8','5','93'),('12','16','12','95'),('15','20','15','96'))},
    package=('SIP3 11.6x8x10.4mm',[11.6,8.0,10.4],PINS3,3,'Mechanical','dimensions 11.6 x 8.0 x 10.40'),gaps={'isolation_kV':NON_ISOLATED},
    notes=['The module can also be wired for a negative output, with less current: page 1 of the sheet.'])
SHEETS['PDS1-D'] = dict(maker='CUI Inc',docs=[('PDS1-D','01/11/2024')],series='CUI PDS1-D',summary='isolated unregulated DC-DC module, 1 W, DIP',table=[(1,'Model','{mpn}{note}{vn} {vl}~{vh} {vo} {mamin} {ma} {x} {rip.typ!} {eff.typ}',CUI_COND)],
    rows=row('clock_kHz',2,'/100/',1,'Output','full load, nominal input','switching frequency 100% load, nominal input voltage 100 kHz')+
         row('isolation_kV',2,'1500//',1e-3,'Safety and Compliance','DC, input to output, 1 minute','input to output, for 1 minute at 1 mA max. 1,500 Vdc')+ambient(3,105,'see derating curve -40 105 °C',CUI_ENV),
    parts=dict.fromkeys(('PDS1-S5-S5-D','PDS1-S5-S9-D','PDS1-S5-S15-D','PDS1-S15-S15-D','PDS1-S24-S15-D'),''),
    package=('DIP4 12.7x10.16x8.2mm',[12.7,10.16,8.2],{'1':'VIN-','4':'VIN+','5':'VOUT+','7':'VOUT-'},3,'Mechanical','dimensions 12.70 x 10.16 x 8.20'),
    gaps={'quiescent_uA':NO_IQ_CUI,'cout_max_uF':'The sheet names largest output capacitors only in its application circuit.'},notes=[UNREG,OLD_CUI])
PDQ_C = {'S3':('4000','3.3 Vdc output models 4,000 uF'),'S5':('3000','5 Vdc output models 3,000 uF'),'S12':('1250','12 Vdc output models 1,250 uF'),'S15':('1000','15 Vdc output models 1,000 uF'),'D12':('625','±12 Vdc output models 625 uF')}
PDQ_P = {'1':'VIN+','2':'VIN-','3':'VOUT+','4':'TRIM','5':'VOUT-','6':'CTRL'}
SHEETS['PDQ15-D'] = dict(maker='CUI Inc',docs=[('PDQ15-D','07/25/2025')],series='CUI PDQ15-D',summary='isolated regulated DC-DC module, 15 W, 4:1 input, 1 x 1 inch',
    table=lambda p:[(1,'Model','{mpn} {vn} {vl}~{vh} ±{vo} 0 ±{a} {x} {rip.max} {eff.typ}' if '-D12' in p else '{mpn} {vn} {vl}~{vh} {vo} 0 {a} {x} {rip.max} {eff.typ}',
                     {'rip':'full load, peak to peak, 20 MHz bandwidth, 10 uF tantalum and 1 uF ceramic capacitor at the output'})],
    rows=row('clock_kHz',2,'/400/',1,'Output','switching frequency','switching frequency 400 kHz')+row('isolation_kV',3,'1500//',1e-3,'Safety and Compliance','DC, input to output, 1 minute','input to output for 1 minute 1,500 Vdc')+
         row('isolation_capacitance_pF',3,'/1000/',1,'Safety and Compliance','input to output','isolation capacitance input to output 1,000 pF')+ambient(3,105,'see derating curves -40 105 °C',CUI_ENV),
    parts={f'PDQ15-{q}-{o}-D':row('cout_max_uF',2,f'//{PDQ_C[o][0]}',1,'Output','largest capacitive load',PDQ_C[o][1]) for q,o in (('Q24','S3'),('Q24','S5'),('Q24','S12'),('Q24','S15'),('Q24','D12'),('Q48','S5'),('Q48','S12'))},
    package=lambda p:('DIP6 (1 x 1 inch) 25.4x25.4x10.2mm',[25.4,25.4,10.2],{**PDQ_P,'4':'COM'} if '-D12' in p else PDQ_P,4,'Mechanical','[25.4 x 25.4 x 10.2 mm]'),gaps={'quiescent_uA':NO_IQ_CUI})

# --- Traco Power -------------------------------------------------------------------------------------------------------------------
iso('tec2','TEC 2','isolated regulated DC-DC module, 2 W, SIP8',codes('TEC 2-',('09',),('11','12','13','22'))|codes('TEC 2-',('12','24'),('11','12'))|codes('TEC 2-',('24','48'),('22',))|codes('TEC 2-',('48',),('11',)),{**RANGES,'09':('4.5','13.2')},
    noise(2,'75','','20 MHz Bandwidth 75 mVp-p typ.')+row('clock_kHz',3,'100//',1,GEN,'pulse frequency modulation, least value; the sheet states no upper end','Switching Frequency 100 kHz min. (PFM)')+
    withstand(3,"1'600",'50','max')+temps(3,95,105),
    lambda i,v,d:iq(2,i,{'9':'45','12':'25','24':'10','48':'8'}[i])+cload(2,v,d,{'3.3':"3'300",'5':"1'680",'12':'820','15':'680','±12':'470'}),
    {**TMR_P,'5':'NC','8':'NC'},{**TMR_P,'5':'NC','7':'COM','8':'VOUT-'},([21.8,9.1,11.2],4,'21.8 && 9.1 && 11.2'),case_name='SIP8')

# --- AC-DC -------------------------------------------------------------------------------------------------------------------------
SHEETS['LS10-13BxxR3'] = dict(maker='Mornsun',docs=[('mornsun-LS10-13BxxR3','2025.01.16-A/7')],series='Mornsun LS10-13BxxR3',summary='isolated AC-DC module, 10 W, open frame',
    rows=row('vin_ac_min_V',1,'85//',1,IN,'input voltage range, RMS','AC input 85 -- 305 VAC')+row('vin_ac_max_V',1,'//305',1,IN,'input voltage range, RMS','AC input 85 -- 305 VAC')+row('inrush_A',1,'/30/',1,IN,'277 V AC','277VAC -- 30 --')+
         row('input_full_load_A',1,'//0.18',1,IN,'full load, 230 V AC','230VAC -- -- 0.18')+row('ripple_mV',1,'/80/150',1,OUT,'peak to peak, 20 MHz bandwidth, with the external parts of the sheet','-- 80 150 mV')+
         row('isolation_kV',2,'3600//',1e-3,GEN,'AC, input to output, 1 minute','3600 -- -- VAC')+ambient(2,85,'Operating Temperature -40 -- +85',GEN),
    parts={f'LS10-13B{k}R3':acdc(f'LS10-13B{k}R3',*x)+row('no_load_W',2,typ(w),1,OUT,'no load, 230 V AC',t) for k,x,w,t in (
        ('03',('3.3','2000','73','1500'),'/0.05!/0.10!','3.3V/5V -- 0.05 0.10'),('05',('5','2000','77','1500'),'/0.05!/0.10!','3.3V/5V -- 0.05 0.10'),('12',('12','830','82','680'),'/0.09!/0.12!','9V/12V/15V -- 0.09 0.12'),
        ('24',('24','420','83','330'),'/0.13!/0.15!','24V -- 0.13 0.15'))},
    package=('SIP6 32x17.2x15.05mm',[32.0,17.2,15.05],{'1':'N','2':'L','3':'BULK+','4':'BULK-','5':'VOUT-','6':'VOUT+'},2,MECH+' (pins: p. 6)','Dimension 32.00 x 17.20 x 15.05 mm'),match='(?i){0}'+END,
    gaps={'quiescent_uA':NO_IQ_AC,'clock_kHz':'The sheet states no switching frequency.'},notes=['Needs external parts: a high-voltage bulk capacitor between pins 3 and 4 and an output filter.','Pins 1 and 2 are N and L, the other way round than on LS05-13BxxR3.'])
irm('01','IRM-01-SPEC 2026-07-01',('3.3','5','9','12','15','24'),'DC VOLTAGE 3.3V 5V 9V 12V 15V 24V',('300','200','111','83','67','42'),'RATED CURRENT 300mA 200mA 111mA 83mA 67mA 42mA',1e-3,
    ('150','150','150','150','200','200'),'Note.2 150mVp-p 150mVp-p 150mVp-p 150mVp-p 200mVp-p 200mVp-p',('66','70','72','74','75','77'),'EFFICIENCY (Typ.) 66% 70% 72% 74% 75% 77%',
    irm_rows('10','INRUSH CURRENT (Typ.) 5A/115Vac 10A/230Vac','18','18mA/230Vac','4.2','I/P-O/P:4.2KVac',85,'WORKING TEMP. -30 ~ +85℃'),'130',[33.7,22.2,15.0],'DIMENSION 33.7*22.2*15mm (L*W*H)')

# --- Murata ------------------------------------------------------------------------------------------------------------------------
OKL = 'Functional Specifications'
OKL_LINE = '0.591-5.5 3 15 37 ±0.25% ±0.25% 12 4.5-14 20 1.34 91.0 93.0'
SHEETS['OKL-T/3-W12'] = dict(maker='Murata',docs=[('murata-OKL-T3-W12','C05 (OCT-2025)')],series='Murata OKL-T/3-W12',summary='non-isolated step-down module, 3 A, adjustable output, surface mount',match='(?i)OKL2?-T.?3-W12(?!\\d)',parts={'OKL-T/3-W12P-C':''},
    rows=row('vin_min_V',3,'4.5//',1,OKL,'input voltage range; the output has to stay below the input','4.5 12 14 Vdc')+row('vin_max_V',3,'//14',1,OKL,'input voltage range','4.5 12 14 Vdc')+
         row('vout_V',2,'0.591//5.5',1,'Ordering Guide','set by a resistor on the trim pin',OKL_LINE)+row('iout_max_A',2,'//3',1,'Ordering Guide','rated output current',OKL_LINE)+
         row('efficiency_full_load_pct',3,'91/93/',1,OKL,'full load, 12 V input, 5 V output','5Vout 91 93 %')+row('quiescent_uA',3,'/20/',1e3,OKL,'no load, 12 V input, 1 V output','Vin=12V, 1Vout, No load 20 mA')+
         row('input_full_load_A',3,'/1.34/',1,OKL,'full load, 12 V input, 5 V output','Vin=12V, 5Vout, Iout=3A 1.34 A')+row('clock_kHz',3,'/600/',1,OKL,'fixed switching frequency','Fixed Switching Frequency 600 KHz')+
         row('ripple_mV',4,'/60/',1,OKL,'peak to peak, 20 MHz bandwidth, 12 V input, 5 V output, 10 uF ceramic capacitor','Vin=12V, 5Vout, BW=20MHz 60 mV pk-pk')+
         row('cout_max_uF',4,'//200',1,OKL,'largest capacitive load of low resistance (1 to 10 mOhm)','Low ESR=0.001 to 0.01 ohms 0 200 uF')+ambient(4,85,'-40 85 deg C',OKL),
    package=('LGA12 12.2x12.2x6.2mm',[12.2,12.2,6.2],{'1':'CTRL','2':'VIN','3':'GND','4':'VOUT','5':'SENSE','6':'TRIM','7':'GND','8':'NC','9':'SEQ','10':'PG','11':'NC','12':'NC'},2,'Ordering Guide (pins: p. 12)','(12.2 x 12.2 x 6.2)'),
    gaps={'isolation_kV':NON_ISOLATED},notes=['P and N in the name are the logic of the on/off pin; OKL2 adds the tracking input on pin 9, which is not connected in OKL.'])

# --- over the sheets ---------------------------------------------------------------------------------------------------------------
# case to ambient: sheet: (page, K/W as in row(), condition, proof). No evaluator reads it
AIR = 'case to ambient, air at 0.1 m/s, module '
THETA = {'r7805':(4,'/70?/',AIR+'vertical','Thermal Impedance 0.1m/s, vertical 70K/W'),'r78b10':(3,'/60?/',AIR+'vertical','Thermal Impedance 0.1m/s, vertical 60K/W'),
         'r78c10':(2,'//70','case to ambient','Case Thermal Impedance 70°C/W max.'),'r78hb05':(4,'/60?/',AIR+'vertical','Thermal Impedance 0.1m/s, vertical 60K/W'),
         'rb':(5,'/56/','the sheet does not name the two points; case to ambient by its size','Thermal Impedance 56K/W typ.'),
         'ro':(4,'/67?/','the sheet does not name the two points; case to ambient by its size','Thermal Impedance 67K/W'),
         'rfm':(3,'/60?/',AIR+'horizontal','Thermal Impedance 0.1m/s, horizontal direction 60°C/W'),
         'rpmb':(4,'/12?/',AIR+'horizontal, on the board of the sheet','Thermal Impedance (7) 0.1m/s, horizontal (Tcase to TAMB) 12K/W'),
         'rpmh05':(7,'/8/',AIR+'horizontal, on the board of the sheet','natural convection 0.1m/s, horizontal (Tcase to TAMB) 8K/W typ.'),
         **dict.fromkeys(('rpm33-1','rpm33-2','rpm33-3'),(6,'/8?/',AIR+'horizontal, on the board of the sheet','Thermal Impedance (9) 0.1m/s, horizontal (Tcase to Tamb) 8K/W')),
         **{n:(p,f'/{v}/','case to ambient',f'Thermal Impedance - Case to Ambient {v} K/W typ.') for n,p,v in
            (('ten20win',4,'12.0'),('tep160wir',5,'6.1'),('thm10',5,'18.0'),('tme',3,'78.0'),('tsr2n',3,'40.0'),('tsr3n',3,'41.0'))}}
for _n,(_p,_v,_c,_t) in THETA.items():
    SHEETS[_n]['rows'] += row('theta_ca_K_W',_p,_v,1,GEN if _n[0]=='t' else 'Environmental',_c,_t)
SHEETS['tmr2']['notes'] = [*SHEETS['tmr2'].get('notes',[]),'The sheet prints one full-load input current for each input voltage, the largest of its models; that of a single part follows from its output power and efficiency.']
# suffixes that change neither a value nor the pins: packing (-CT, -TR) and continuous short-circuit protection (/P); /P of ro and rb is below
for _n,_x in (*((n,'(-CT)?') for n in ('rpm33-1','rpm33-2','rpm33-3','rpmb','rpmh05')),*((n,'(/P)?') for n in ('ri',)),*((n,'(-TR)?') for n in ('K78_MT-500R4','K78_T-500R3-TR','PDS1-M','PDS2-M'))):
    SHEETS[_n]['match'] = '(?i){0}'+_x+END
for _n in ('V78-1000','V78-2000'):       # R: the same part with its pins bent by 90 degrees
    SHEETS[_n]['match'] = '(?i){0}R?'+END
for _n in ('ro','rb'):                  # /H, /HP: tested with 2 kV instead of 1 kV, which the condition of isolation_kV says
    SHEETS[_n]['match'] = '(?i){0}(/H?P|/H)?'+END
# one printed end of the switching frequency: the evaluator takes a single number as the clock itself
ONE_END = {'min':('only as a minimum','lies at or above'),'max':('only as a maximum','lies at or below')}
for _n,_e in (('RS6','min'),('TEC 2','min'),('TDN 5WI','min'),('TMR 3','min'),('TMR 6','min'),('RAC10-K/277','max')):
    _found = [s for s in SHEETS.values() if s['series'].split(' ',1)[1]==_n]
    assert len(_found)==1,_n
    _found[0]['ambiguities'] = [*_found[0].get('ambiguities',[]),dict(kind='document',keys=['clock_kHz'],used='The printed limit as if it were the clock.',
        says=f'The sheet prints the switching frequency {ONE_END[_e][0]}; the clock of the part {ONE_END[_e][1]} it and is not known.')]
SHEETS['A_S-2WR3']['ambiguities'] = [dict(kind='document',keys=['input_full_load_A'],parts=['B0503S-2WR3'],used='The line as printed.',
    says='The table gives one full-load input current, 534 mA, for all models with 3.3 V output. It fits the 2 W of A0503S-2WR3; 3.3 V, 400 mA at 78 % from 5 V is 338 mA.')]
