# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Declared sheets of power modules of Mornsun, MEAN WELL, Hi-Link, Murata, XP Power and Aimtec; adds to SHEETS of module_sheets.py."""
from module_sheets import END,NO_CLOAD,NO_IQ_AC,NON_ISOLATED,PINS3,SHEETS,UNREG,ambient,case,row,tolerance,typ

SEL,IN,OUT,GEN,MECH = 'Selection Guide','Input Specifications','Output Specifications','General Specifications','Mechanical Specifications'
PP = 'peak to peak, 20 MHz bandwidth, nominal input'
CIN30 = 'An input above 30 V needs an input capacitor of 22 uF, 50 V.'

# --- Mornsun, non-isolated: MPN: (lowest input, output V, output mA, efficiencies as printed, uF, line of the table) -----------------


def k78(name,rev,series,lines,rows,size,body,match='(?i){0}'+END,pins=PINS3,case='SIP3',summary='pins of a 78xx',notes=()):
    def own(m,lo,v,ma,eff,c,proof):
        e = eff.split('/')
        return (row('vin_min_V',1,f'{lo}//',1,SEL,'input voltage range, positive output',proof)+row('vin_max_V',1,'//36',1,SEL,'input voltage range, positive output',proof)+
                row('vout_V',1,typ(v),1,SEL,'nominal output',proof)+row('iout_max_A',1,f'//{ma}',1e-3,SEL,'rated output current',proof)+row('cout_max_uF',1,f'//{c}',1,SEL,'largest capacitive load',proof)+
                row('efficiency_vin_min_pct',1,typ(e[0]),1,SEL,'full load, lowest input voltage',proof)+(row('efficiency_full_load_pct',1,typ(e[1]),1,SEL,'full load, nominal input 24 V',proof) if len(e)==3 else '')+
                row('efficiency_vin_max_pct',1,typ(e[-1]),1,SEL,'full load, highest input voltage',proof))
    amps = float(next(iter(lines.values()))[2])/1000
    SHEETS[name] = dict(maker='Mornsun',docs=[('mornsun-'+name,rev)],series=f'Mornsun {series}',summary=f'non-isolated step-down module, {amps:g} A, {summary}',rows=rows,parts={m:own(m,*x) for m,x in lines.items()},
        match=match,package=(f'{case} {"x".join(f"{x:g}" for x in size)}mm',size,pins,*body),gaps={'isolation_kV':NON_ISOLATED},notes=[CIN30,*notes])


NEG = 'The module can also be wired for a negative output, with less current: page 1 of the sheet.'
k78('K78xx-500R3','2024.09.11-A/8','K78xx-500R3',{
    'K7803-500R3':('4.75','3.3','500','86/80','680','K7803-500R3 3.3 500 86/80 680 (4.75-36)'),'K7805-500R3':('6.5','5.0','500','90/84','680','24 680 5.0 500 90/84 (6.5-36) K7805-500R3'),
    'K7809-500R3':('12','9','500','93/90','680','24 680 K7809-500R3 9 500 93/90 (12-36)'),'K7812-500R3':('15','12','500','94/91','680','24 680 12 500 94/91 (15-36) K7812-500R3'),
    'K7815-500R3':('19','15','500','95/93','680','24 680 15 500 95/93 (19-36) K7815-500R3')},
    row('quiescent_uA',1,'/0.2/1.5',1e3,IN,'no load, positive output','No-load Input Current Positive output -- 0.2 1.5 mA')+row('ripple_mV',1,'/20/75',1,OUT,PP+', 10 to 100 % load','Ripple & Noise* -- 20 75 mVp-p')+
    row('clock_kHz',2,'550//850',1,GEN,'full load, nominal input','Full load, nominal input voltage 550 -- 850 kHz')+ambient(2,85,'Operating Temperature See Fig. 1 -40 -- +85',GEN),
    [11.6,7.55,10.16],(2,MECH+' (pins: p. 4)','Dimensions 11.60 x 7.55 x 10.16 mm'),'(?i){0}(?!\\d|-LB)',notes=[NEG])
k78('K78xx-500R3-LB','2026.05.23A/5','K78xx-500R3-LB',{
    'K7803-500R3-LB':('4.75','3.3','500','85/76','680','3.3 500 85/76 680 (4.75-36) K7803-500R3-LB'),'K7805-500R3-LB':('6.5','5','500','90/81','680','5 500 90/81 680 (6.5-36) K7805-500R3-LB'),
    'K7812-500R3-LB':('15','12','500','94/88','680','12 500 94/88 680 (15-36) K7812-500R3-LB')},
    row('quiescent_uA',1,'/0.2/1.5',1e3,IN,'no load, nominal input, positive output','-- 0.2 1.5 空载输入电流 标称输入电压 mA')+row('ripple_mV',2,'/50/100',1,OUT,PP+', 20 to 100 % load','20% -100%负载 -- 50 100 mVp-p')+
    row('clock_kHz',2,'/700/',1,GEN,'full load, nominal input','-- 700 -- kHz')+ambient(2,85,'-40 -- +85',GEN),
    [10.27,6.0,8.61],(2,MECH+' (pins: p. 4)','10.27 x 6.00 x 8.61 mm'),notes=[NEG])
k78('K78xx-2000R3','2025.09.29-A/9','K78xx-2000R3',{
    'K7803-2000R3':('6','3.3','2000','89/85','1800','3.3 2000 89/85 1800 EN/BS EN K7803-2000R3(L) (6-36)'),'K7805-2000R3':('8','5','2000','92/89','1000','5 2000 92/89 1000 K7805-2000R3(L) (8-36)'),
    'K7809-2000R3':('13','9','2000','95/92','680','9 2000 95/92 680 (13-36) K7809-2000R3(L)'),'K7812-2000R3':('16','12','2000','96/94','470','12 2000 96/94 470 EN/BS EN K7812-2000R3(L) (16-36)'),
    'K7815-2000R3':('18','15','2000','96/94','470','15 2000 96/94 470 K7815-2000R3 (18-36)')},
    row('quiescent_uA',2,'/0.1/1',1e3,IN,'no load, nominal input, positive output','input voltage Others -- 0.1 1')+row('ripple_mV',2,'/30/75',1,OUT,PP+', full load, positive output','-- 30 75 100% load')+
    row('clock_kHz',2,'/400/',1,GEN,'full load, nominal input','Switching Frequency Full load, nominal input -- 400 -- kHz')+ambient(2,85,'Operating Temperature See Fig. 1 -40 -- 85',GEN),
    [11.5,9.0,17.5],(2,MECH+' (pins: p. 5)','K78xx-2000R3 11.50 × 9.00 × 17.50 mm'),'(?i){0}(?!\\d|L)',notes=[NEG,'The variant with the suffix L has bent pins and lies flat: 19.0 x 11.5 x 9.0 mm.'])
k78('K78xxM-1000R3','2025.10.28-A/7','K78xxM-1000R3',{
    'K7803M-1000R3':('6','3.3','1000','90/80','680','K7803M-1000R3 3.3 1000 90/80 680 (6-36)'),'K7809M-1000R3':('13','9','1000','94/89','680','K7809M-1000R3 9 1000 94/89 680 (13-36)'),
    'K7812M-1000R3':('16','12','1000','95/92','680','12 1000 95/92 680 (16-36) K7812M-1000R3'),'K7815M-1000R3':('20','15','1000','96/93','680','15 1000 96/93 680 (20-36) K7815M-1000R3')},
    row('quiescent_uA',1,'/0.3/1',1e3,IN,'no load, positive output','Positive output -- 0.3 1')+row('ripple_mV',2,'/25!/75!',1,OUT,PP+', 20 to 100 % load','Ripple & Noise* -- 25 75 mVp-p')+
    row('clock_kHz',2,'/520/',1,GEN,'full load, nominal input','Switching Frequency Full load, nominal input -- 520 -- kHz')+ambient(2,85,'Operating Temperature* See Fig.1 -40 -- 85',GEN),
    [11.6,8.0,10.4],(2,MECH+' (pins: p. 5)','Dimensions 11.60 × 8.00 × 10.40 mm'),notes=[NEG])
k78('K78_MT-500R4','2025.12.02-A/6','K78_MT-500R4',{
    'K7803MT-500R4':('4.5','3.3','500','89/79/71','680','3.3 500 89/79/71 680 (4.5-36) K7803MT-500R4'),'K7805MT-500R4':('6.5','5','500','91/83/78','680','5 500 91/83/78 680 (6.5-36) K7805MT-500R4'),
    'K7809MT-500R4':('12','9','500','92/90/86','680','9 500 92/90/86 680 (12-36) K7809MT-500R4'),'K7812MT-500R4':('15','12','500','92/91/86','680','12 500 92/91/86 680 (15-36) K7812MT-500R4'),
    'K7815MT-500R4':('18','15','500','91/91/87','680','15 500 91/91/87 680 (18-36) K7815MT-500R4')},
    row('quiescent_uA',1,'/0.1/',1e3,IN,'no load, nominal input','No-load Input Current Nominal input voltage -- 0.1 -- mA')+row('ripple_mV',2,'/20/45',1,OUT,PP+', full load','full load -- 20 45 mVp-p')+
    row('clock_kHz',2,'/2.0/',1e3,GEN,'full load, nominal input','Switching Frequency Full load, nominal input voltage -- 2.0 -- MHz')+ambient(2,105,'Operating Temperature See Fig. 1 -40 -- +105',GEN),
    [9.0,7.0,3.1],(2,MECH+' (pins: p. 5)','Dimensions 9.00 × 7.00 × 3.10mm'),pins={'1':'VIN','2':'GND','3':'VOUT','4':'TRIM','5':'GND','6':'CTRL'},case='DFN-6',summary='surface mount',notes=[NEG])
k78('K78_T-500R3-TR','2026.09.07-A/3','K78_T-500R3-TR',{
    'K7805T-500R3':('6.5','5','500','90/84','680','K7805T-500R3-TR 5 500 90/84 680 (6.5-36)'),'K7809T-500R3':('12','9','500','93/90','680','K7809T-500R3-TR 9 500 93/90 680 (12-36)')},
    row('quiescent_uA',1,'/0.2/1.5',1e3,IN,'no load','No-load Input Current -- 0.2 1.5 mA')+row('ripple_mV',1,'/20/50',1,OUT,PP+', 10 to 100 % load','Ripple & Noise* -- 20 50 mVp-p')+
    row('clock_kHz',2,'/700/',1,GEN,'full load, nominal input','Switching Frequency Full load, nominal input -- 700 -- kHz')+ambient(2,85,'-40 -- +85',GEN),
    [15.24,11.4,8.25],(2,MECH+' (pins: p. 4)','Dimensions 15.24 x11.40 x 8.25mm'),pins={'1':'VIN','2':'VIN','3':'GND','4':'VOUT','5':'VOUT','6':'VADJ','7':'GND','10':'ON/OFF'},case='SMD-8',summary='surface mount',
    notes=['The size of 11.4 mm includes the pins; the case is 8.5 mm wide.'])
k78('K78_JT-500R3','2026.08.28-A/8','K78_JT-500R3',{
    'K7803JT-500R3':('4.75','3.3','500','86/80','680','K7803JT-500R3 3.3 500 86/80 680 (4.75-36)'),'K7805JT-500R3':('6.5','5','500','90/84','680','K7805JT-500R3 5 500 90/84 680 (6.5-36)'),
    'K7812JT-500R3':('15','12','500','94/91','680','K7812JT-500R3 12 500 94/91 680 (15-36)')},
    row('quiescent_uA',1,'/0.2/1.5',1e3,IN,'no load','No-load Input Current -- 0.2 1.5 mA')+row('ripple_mV',1,'/20/50',1,OUT,PP+', from 10 % load (3.3 V: 20 %)','Others, 10% -100% load -- 20 50')+
    row('clock_kHz',2,'/700/',1,GEN,'full load, nominal input','Switching Frequency Full load, nominal input -- 700 -- kHz')+ambient(2,85,'Operating Temperature See Fig. 1 -40 -- +85',GEN),
    [13.5,12.5,3.5],(2,MECH+' (pins: p. 4)','Dimensions 12.50 x 13.50 x 3.50mm'),pins={'1':'VIN','2':'GND','3':'VOUT','4':'ON/OFF'},case='LGA-4',summary='surface mount')

# --- Mornsun, isolated -------------------------------------------------------------------------------------------------------------
ISO_ROW = '{mpn} {any}{vo} {ma}/{mamin} {effmin}/{eff.typ} {cout}'
ISO_DUAL = '{mpn} {any}±{vo} ±{ma}/±{mamin} {effmin}/{eff.typ} {cout}'
ISO_COND = {'effmin':'full load, nominal input','eff':'full load, nominal input'}
DUAL_COND = ISO_COND|{'ma':'rated output current of each output','mamin':'least load of each output for the stated performance','cout':'largest capacitive load of each output'}
VOUTS = {'03':'3.3','05':'5','07':'7.2','09':'9','12':'12','15':'15','24':'24'}
TOL10 = {'03':('2.97','3.63'),'05':('4.5','5.5'),'12':('10.8','13.2'),'15':('13.5','16.5'),'24':('21.6','26.4')}


def noload(page,group,full,none,mx,none_max=''):
    """`group` is the text that leads to the line `full/none max` of the input currents."""
    proof = f'{group} -- {full}/{none} {mx}/{none_max or "--"}'
    return row('quiescent_uA',page,f'/{none}/{none_max}',1e3,IN,'no load, nominal input',proof)+row('input_full_load_A',page,f'/{full}/{mx}',1e-3,IN,'full load, nominal input',proof)


def iso(name,rev,series,summary,parts,currents,ranges,sel,rows,pins,dual,size,body,case,suffix=4,**more):
    """parts: MPN with input and output in digits 2-5; currents(input, output) and ranges by input; sel(MPN) the page of its line."""
    SHEETS[name] = dict(maker='Mornsun',docs=[('mornsun-'+name,rev)],series=f'Mornsun {series}',summary=summary,rows=rows,
        table=lambda m:[(sel(m),SEL,ISO_DUAL if m.lstrip('UVR')[0]=='A' else ISO_ROW,DUAL_COND if m.lstrip('UVR')[0]=='A' else ISO_COND)],
        parts={m:currents(m.lstrip('UVRAB')[:2],VOUTS[m.lstrip('UVRAB')[2:4]])+row('vin_min_V',sel(m),f'{ranges[m.lstrip("UVRAB")[:2]][0]}//',1,SEL,'input voltage range','({}-{})'.format(*ranges[m.lstrip('UVRAB')[:2]]))+
                 row('vin_max_V',sel(m),f'//{ranges[m.lstrip("UVRAB")[:2]][1]}',1,SEL,'input voltage range','({}-{})'.format(*ranges[m.lstrip('UVRAB')[:2]])) for m in parts},
        package=lambda m:(f'{case} {"x".join(f"{x:g}" for x in size)}mm',size,dual if m.lstrip('UVR')[0]=='A' else pins,*body),**more)


def withstand(page,v,cap,proof='-- -- VDC'):
    return row('isolation_kV',page,f'{v}//',1e-3,GEN,'DC, input to output, 1 minute',f'{v} {proof}')+row('isolation_capacitance_pF',page,typ(cap),1,GEN,'input to output, 100 kHz, 0.1 V',f'100kHz/0.1V -- {cap} -- pF')


def b1w(i,o):
    c = {'03':{'3.3':('3.3VDC output','384','10','405')}.get(o,('3.3V input mA (full load / no-load) Other output','370','18','389')),
         '05':{'3.3':('3.3VDC output','271','8','286'),'5':('5VDC output','244','8','257'),'24':('24VDC output','241','18','254')}.get(o,('9VDC/12VDC/15VDC output','241','12','254')),
         '12':{'3.3':('3.3VDC output','112','8','118'),'15':('15VDC/24VDC output','103','8','109 '),'24':('15VDC/24VDC output','103','8','109 ')}.get(o,('5VDC/9VDC/12VDC output','105','8','110')),
         '24':{'3.3':('3.3VDC output','56','8','61'),'5':('5VDC output','53','8','58'),'9':('9VDC output','53','8','57')}.get(o,('12VDC/15VDC/24VDC output','52','8','56'))}[i]
    g,full,none,mx = c
    proof = f'{g} -- {full}/{none} {mx}/--'
    f,p = {'03':('220','3.3V input, full load, nominal input voltage -- 220'),'05':('270','5V input, full load, nominal input voltage -- 270')}.get(i,('260','12V/15V/24V input, full load, nominal input voltage -- 260'))
    return (row('quiescent_uA',2,typ(none),1e3,IN,'no load, nominal input',proof)+row('input_full_load_A',2,f'/{full}/{mx.strip()}',1e-3,IN,'full load, nominal input',proof)+row('clock_kHz',3,typ(f),1,GEN,'full load, nominal input',p)+
            (row('ripple_mV',2,'/50/100',1,OUT,'peak to peak, 20 MHz bandwidth','24VDC output -- 50 100') if o=='24' else row('ripple_mV',2,'/30/75',1,OUT,'peak to peak, 20 MHz bandwidth','Other output -- 30 75')))


P4 = {'1':'VIN-','2':'VIN+','3':'VOUT-','4':'VOUT+'}
P5,P5D = {'1':'VIN+','2':'VIN-','4':'VOUT-','6':'VOUT+'},{'1':'VIN+','2':'VIN-','4':'VOUT-','5':'COM','6':'VOUT+'}
iso('B_S-1WR3','2026.09.07-A/7','B_S-1WR3','isolated unregulated DC-DC module, 1 W, SIP4',
    [f'B{x}S-1WR3' for x in ('0303','0305','0312','0503','0505','0509','0512','0515','0524','1203','1205','1212','1215','2403','2405','2412','2415')],b1w,TOL10,lambda m:1,
    withstand(3,1500,20,'-- --')+ambient(3,105,'Operating Temperature -40 -- 105',GEN),P4,None,[11.6,6.0,10.16],(3,MECH+' (pins: p. 6)','Dimensions 11.60 x 6.00 x 10.16 mm'),'SIP4',notes=[UNREG])


def a1w(i,o):
    g,full,none,mx = {'03':('Other output','370','18','389') if o!='3.3' else ('3.3VDC output','384','10','405'),
                      '05':('3.3VDC/5VDC output','270','8','286') if o in ('3.3','5') else ('15VDC/24VDC output','241','18','254') if o in ('15','24') else ('9VDC/12VDC output','241','12','254'),
                      '12':('12VDC input','105','8','110'),'15':('15VDC input','84','8','88'),'24':('24VDC input','56','8','61')}[i]
    proof = f'{g} -- {full}/{none} {mx}/--' if i!='05' or o not in ('9','12') else f'{g} -- {full}/{none} {mx}/--'
    f,p = {'03':('220','3.3VDC input -- 220'),'05':('270','5VDC input -- 270')}.get(i,('260','12/15/24VDC input -- 260'))
    return (row('quiescent_uA',2,typ(none),1e3,IN,'no load, nominal input',proof)+row('input_full_load_A',2,f'/{full}/{mx}',1e-3,IN,'full load, nominal input',proof)+row('clock_kHz',3,typ(f),1,GEN,'full load, nominal input',p)+
            (row('ripple_mV',3,'/50/100',1,OUT,'peak to peak, 20 MHz bandwidth','24VDC output -- 50 100') if o=='24' else row('ripple_mV',3,'/30/75',1,OUT,'peak to peak, 20 MHz bandwidth','Other output -- 30 75')))


iso('A_S-1WR3','2026.09.07-A/5','A_S-1WR3 and B_LS-1WR3','isolated unregulated DC-DC module, 1 W, SIP7',
    [f'A{x}S-1WR3' for x in ('0505','0509','0512','0515','1205','1212','1215','2405','2412','2415')]+['B0505LS-1WR3','B1205LS-1WR3','B2405LS-1WR3'],a1w,TOL10,
    lambda m:2 if '24' in m[:3] or m=='B1205LS-1WR3' else 1,withstand(3,1500,20,'-- -- VDC')+ambient(3,105,'Operating Temperature -40 -- 105',GEN),P5,P5D,[19.65,6.0,10.16],
    (4,MECH+' (pins: p. 7)','Dimensions 19.65 x 6.00 x 10.16mm'),'SIP7',notes=[UNREG])


def a2w(i,o):
    g,full,none,mx = {'05':{'3.3':('3.3VDC output','534','8','564'),'5':('5VDC/7.2VDC output','477','8','500'),'9':('9VDC/12VDC output','471','8','494'),'12':('9VDC/12VDC output','471','8','494')}.get(o,('15VDC/24VDC output','466','8','488')),
                      '12':{'3.3':('3.3VDC output','223','8','235'),'5':('5VDC/7.2VDC output','208','8','219'),'9':('9VDC output','203','8','214')}.get(o,('12VDC/15VDC/24VDC output','201','8','211')),
                      '24':{'3.3':('3.3VDC output','110','8','120'),'5':('5VDC output','104','8','112'),'9':('9VDC output','103','8','111')}.get(o,('12VDC/15VDC/24VDC output','101','8','108'))}[i]
    proof = f'{g} -- {full}/{none} {mx}/--'
    return (row('quiescent_uA',2,typ(none),1e3,IN,'no load, nominal input',proof)+row('input_full_load_A',2,f'/{full}/{mx}',1e-3,IN,'full load, nominal input',proof)+
            (row('clock_kHz',3,'/220/',1,GEN,'full load, nominal input','5VDC input -- 220')+row('ripple_mV',3,'/75/200',1,OUT,'peak to peak, 20 MHz bandwidth','5VDC input -- 75 200') if i=='05' else
             row('clock_kHz',3,'/260/',1,GEN,'full load, nominal input','12/15/24VDC input -- 260')+row('ripple_mV',3,'/75/180',1,OUT,'peak to peak, 20 MHz bandwidth','12/15/24VDC input -- 75 180')))


iso('A_S-2WR3','2026.09.01-A/8','A_S-2WR3 and B_S-2WR3','isolated unregulated DC-DC module, 2 W, SIP7',
    [f'A{x}S-2WR3' for x in ('0505','0509','0512','0515','1205','1209','1212','1215','2405','2412','2415')]+[f'B{x}S-2WR3' for x in ('0503','0505','0512','1205','1212','2405','2412')],a2w,TOL10,
    lambda m:2 if '24' in m[:3] else 1,withstand(3,1500,20,'-- -- VDC')+ambient(3,105,'-40 -- 105',GEN),P5,P5D,[19.65,7.05,10.16],(3,MECH+' (pins: p. 5)','Dimensions 19.65 x 7.05 x 10.16mm'),'SIP7',notes=[UNREG])


def ymd6(i,o):
    g,full,none,mx,nm = {'24':('3.3V output','268','5','275','12') if o=='3.3' else ('nominal input voltage Others','301','5','312','12'),'48':('3.3V output','130','4','134','8') if o=='3.3' else ('nominal input voltage Others','150','4','155','8')}[i]
    return noload(2,g,full,none,mx,nm)


YMD,YMDD = {'1':'VIN-','2':'VIN+','3':'VOUT+','5':'VOUT-'},{'1':'VIN-','2':'VIN+','3':'VOUT+','4':'COM','5':'VOUT-'}
URB_ROW = '{mpn} {any}{vo} {ma}/0 {effmin}/{eff.typ} {cout}'
LIGHT = 'Below half load the switching frequency falls.'
iso('URB_YMD-6WR3','2026.09.18--B/7','URA_YMD-6WR3 and URB_YMD-6WR3','isolated regulated DC-DC module, 6 W, 4:1 input, 1 x 1 inch',
    ['URA2405YMD-6WR3','URA2412YMD-6WR3','URA2415YMD-6WR3','URB2403YMD-6WR3','URB2405YMD-6WR3','URB2412YMD-6WR3','URB2415YMD-6WR3','URB2424YMD-6WR3','URB4803YMD-6WR3','URB4805YMD-6WR3','URB4812YMD-6WR3','URB4824YMD-6WR3'],
    ymd6,{'24':('9','36'),'48':('18','75')},lambda m:2 if '48' in m[:5] or m in ('URB2415YMD-6WR3','URB2424YMD-6WR3') else 1,
    row('ripple_mV',3,'/60!/85!',1,OUT,'peak to peak, 20 MHz bandwidth, 5 to 100 % load','20MHz bandwidth, 5% - 100% load -- 60 85 mV p-p')+withstand(3,1500,1000)+row('clock_kHz',3,'/300/',1,GEN,'pulse width modulation, full load','Switching Frequency * PWM mode -- 300 -- kHz')+
    ambient(3,85,'Operating Temperature See Fig. 1 -40 -- +85',GEN),YMD,YMDD,[25.4,25.4,11.7],(3,MECH+' (pins: p. 6)','Horizontal package 25.40 × 25.40 × 11.70 mm'),'DIP5 (1 x 1 inch)',notes=[LIGHT])


def urb30(m,v,ma,c,rip):
    proof = f'{m} {"48 " if v=="12" else ""}{"(18-75) " if v=="15" else ""}{v} {ma}/0 86/88 {c}'
    return (row('vout_V',1,typ(v),1,SEL,'nominal output',proof)+row('iout_max_A',1,f'//{ma}',1e-3,SEL,'rated output current',proof)+row('efficiency_full_load_pct',1,'86/88/',1,SEL,'full load, nominal input',proof)+
            row('cout_max_uF',1,f'//{c}',1,SEL,'largest capacitive load',proof)+
            row('ripple_mV',2,f'/60!/{rip}!',1,OUT,PP+', 5 to 100 % load','24V output -- 60 150' if v=='24' else '5V/12V/15V output -- 60 120'))


SHEETS['URB_YMD-30WR3'] = dict(maker='Mornsun',docs=[('mornsun-URB_YMD-30WR3','2020.11.02-A/2')],series='Mornsun URB_YMD-30WR3',summary='isolated regulated DC-DC module, 30 W, 4:1 input, 1 x 1 inch',
    rows=row('vin_min_V',1,'18//',1,SEL,'input voltage range','(18-75)')+row('vin_max_V',1,'//75',1,SEL,'input voltage range','(18-75)')+noload(1,'no-load)','710','8','735','15')+withstand(2,1500,2000).replace('100kHz/0.1V','100KHz/0.1V')+
         row('clock_kHz',2,'/270/',1,GEN,'pulse width modulation, full load','Switching Frequency * PWM mode -- 270 -- KHz')+ambient(2,85,'Operating Temperature See Fig. 1 -40 -- +85',GEN),
    parts={f'URB48{k}YMD-30WR3':urb30(f'URB48{k}YMD-30WR3',v,ma,c,r) for k,v,ma,c,r in (('05','5','6000','7200','120'),('12','12','2500','2000','120'),('15','15','2000','1500','120'),('24','24','1250','470','150'))},
    package=('DIP6 (1 x 1 inch) 25.4x25.4x11.7mm',[25.4,25.4,11.7],{'1':'CTRL','2':'VIN-','3':'VIN+','4':'VOUT+','5':'TRIM','6':'VOUT-'},2,MECH+' (pins: p. 5)','Dimensions 25.40 × 25.40 × 11.70 mm'),notes=[LIGHT])


def sip6(i,o):
    g,full,none,mx,nm = {'12':('3.3V output','489','12','502','18') if o=='3.3' else ('nominal input voltage Others','625','12','641','18'),
                         '24':('3.3V output','238','5','245','12') if o=='3.3' else ('5V output','305','5','313','12') if o=='5' else ('Others','298','10','305','16')}[i]
    return noload(1,g,full,none,mx,nm)


def usip6(i,o):
    g,full,none,mx,nm = {'24':('3.3V Ouput','238','5','245','12') if o=='3.3' else ('5V Ouput','305','5','313','12') if o=='5' else ('Others','298','10','305','16'),
                         '48':('3.3V, 5V Ouput','158','5','165','12') if o in ('3.3','5') else ('Others','143','10','156','16')}[i]
    return noload(1,g,full,none,mx,nm)


SIP8 = {'1':'VIN-','2':'VIN+','3':'CTRL','5':'NC','6':'VOUT+','7':'VOUT-','8':'NC'}
SIP6_ROWS = (row('ripple_mV',2,'/50/100',1,OUT,'peak to peak, 20 MHz bandwidth, 5 to 100 % load','5%-100% load -- 50 100 mV p-p')+withstand(2,1600,1000)+row('clock_kHz',2,'/500/',1,GEN,'pulse width modulation, full load','Switching Frequency PWM mode -- 500 -- kHz')+
             ambient(2,105,'-40 -- +105',GEN))
iso('VRB_S-6WR3','2025.12.05-A/8','VRB_S-6WR3','isolated regulated DC-DC module, 6 W, 2:1 input, SIP8',['VRB1203S-6WR3','VRB1205S-6WR3','VRB1212S-6WR3','VRB1224S-6WR3','VRB2403S-6WR3','VRB2405S-6WR3','VRB2412S-6WR3','VRB2415S-6WR3'],
    sip6,{'12':('9','18'),'24':('18','36')},lambda m:1,SIP6_ROWS,SIP8,None,[22.0,9.5,12.0],(2,MECH+' (pins: p. 4)','Dimensions 22.00 × 9.50 × 12.00 mm'),'SIP8',notes=[LIGHT])
iso('URB_S-6WR3','2025.12.05-B/0','URB_S-6WR3','isolated regulated DC-DC module, 6 W, 4:1 input, SIP8',['URB2403S-6WR3','URB2405S-6WR3','URB2412S-6WR3','URB2415S-6WR3','URB4803S-6WR3','URB4805S-6WR3','URB4812S-6WR3','URB4815S-6WR3'],
    usip6,{'24':('9','36'),'48':('18','75')},lambda m:1,SIP6_ROWS,SIP8,None,[22.0,9.5,12.0],(2,MECH+' (pins: p. 5)','Dimensions 22 × 9.50 × 12.00 mm'),'SIP8',notes=[LIGHT])
for _n in ('URB_YMD-6WR3','VRB_S-6WR3','URB_S-6WR3'):
    SHEETS[_n]['table'] = lambda m,sel=SHEETS[_n]['table']:[(p,s,t.replace('±{mamin}','0').replace('{mamin}','0'),{k:v for k,v in c.items() if k!='mamin'}) for p,s,t,c in sel(m)]


def bxt(i,o):
    g,full,none,mx = {'12':('3.3V/5VDC output','102','8','107') if o=='5' else ('24VDC output','99','8','103') if o=='24' else ('9VDC/12VDC/15VDC output','101','8','106'),
                      '24':('3.3V/5VDC output','53','8','57') if o=='5' else ('9VDC/12VDC/15VDC output','51','8','55')}[i]
    proof = f'{g} -- {full}/{none} {mx}/--'
    return row('quiescent_uA',1,typ(none),1e3,IN,'no load, nominal input',proof)+row('input_full_load_A',1,f'/{full}/{mx}',1e-3,IN,'full load, nominal input',proof)


iso('B_XT-1WR3','2023.09.08-A/4','B_XT-1WR3','isolated unregulated DC-DC module, 1 W, surface mount',[f'B{x}XT-1WR3' for x in ('1205','1209','1212','1215','2405','2415')],bxt,TOL10,lambda m:1,
    row('ripple_mV',2,'/30/75',1,OUT,'peak to peak, 20 MHz bandwidth','--- 30 75')+withstand(2,1500,20,'-- -- VDC')+row('clock_kHz',2,'/260/',1,GEN,'full load, nominal input','Switching Frequency Full load, nominal input voltage -- 260 -- kHz')+
    ambient(2,105,'Operating Temperature -40 -- 105',GEN),{'1':'VIN-','2':'VIN+','4':'VOUT-','5':'VOUT+','8':'NC'},None,[13.2,11.4,7.25],(2,MECH+' (pins: p. 4)','Dimensions 13.20 x 11.40 x 7.25 mm'),'SMD-5',
    notes=[UNREG,'The size of 11.4 mm includes the pins; the case is 8.5 mm wide.'])

# --- Mornsun, AC-DC ----------------------------------------------------------------------------------------------------------------


def acdc(m,v,ma,eff,c):
    proof = f'{m} ... {v}V/{ma}mA {eff} {c}'
    return (row('vout_V',1,typ(v),1,SEL,'nominal output',proof)+row('iout_max_A',1,f'//{ma}',1e-3,SEL,'rated output current',proof)+row('efficiency_full_load_pct',1,typ(eff),1,SEL,'full load, 230 V AC',proof)+
            row('cout_max_uF',1,f'//{c}',1,SEL,'largest capacitive load',proof))


for _w,_i,_l in (('03','45',{'03':('3.3','700','66','6000'),'05':('5','600','74','6000'),'09':('9','330','75','1500'),'12':('12','250','77','1500'),'15':('15','200','77','1000'),'24':('24','125','78','330')}),
                 ('05','70',{'03':('3.3','1000','68','5000'),'05':('5','1000','75','5000'),'09':('9','560','77','1200'),'12':('12','420','79','1200'),'15':('15','330','79','1000'),'24':('24','210','81','330')})):
    SHEETS[f'LDE{_w}-20Bxx'] = dict(maker='Mornsun',docs=[('mornsun-LDE03-20Bxx','2025.08.06-A/5')],series=f'Mornsun LDE{_w}-20Bxx',summary=f'isolated AC-DC module, {int(_w)} W',
        rows=row('vin_ac_min_V',1,'85//',1,IN,'input voltage range, RMS','AC input 85 -- 264 VAC')+row('vin_ac_max_V',1,'//264',1,IN,'input voltage range, RMS','AC input 85 -- 264 VAC')+row('inrush_A',1,'/20/',1,IN,'230 V AC','230VAC -- 20 --')+
             row('input_full_load_A',1,f'//{_i}',1e-3,IN,'full load, 230 V AC',f'LDE{_w} 230VAC -- -- {_i}' if _w=='03' else '230VAC -- -- 70')+row('ripple_mV',2,'/50/100',1,OUT,'peak to peak, 20 MHz bandwidth','20MHz bandwidth (peak-to-peak value) -- 50 100 mV')+
             row('clock_kHz',2,'/100/',1,GEN,'switching frequency','Switching Frequency -- 100 -- kHz')+row('isolation_kV',2,'4000//',1e-3,GEN,'AC, input to output, 1 minute','Input-output 4000 -- -- VAC')+ambient(2,70,'Operating Temperature -40 -- +70',GEN),
        parts={f'LDE{_w}-20B{k}':acdc(f'LDE{_w}-20B{k}',*x) for k,x in _l.items()},
        package=('DIP5 37x24.5x18mm',[37.0,24.5,18.0],{'1':'L','3':'N','13':'NC','14':'VOUT-','16':'VOUT+'},2,MECH+' (pins: p. 5)','DIP 37.00 x 24.50 x 18.00 mm'),
        match='(?i){0}'+END,gaps={'quiescent_uA':'The sheet states no input current without load.'},notes=['The suffixes A2S and A4S are chassis and rail versions with other bodies.'])
SHEETS['LS05-13BxxR3'] = dict(maker='Mornsun',docs=[('mornsun-LS05-13BxxR3','2021.02.22-A/7')],series='Mornsun LS05-13BxxR3',summary='isolated AC-DC module, 5 W, open frame',
    rows=row('vin_ac_min_V',1,'85//',1,IN,'input voltage range, RMS','AC input 85 -- 305 VAC')+row('vin_ac_max_V',1,'//305',1,IN,'input voltage range, RMS','AC input 85 -- 305 VAC')+row('inrush_A',1,'/40/',1,IN,'230 V AC','230VAC -- 40 --')+
         row('ripple_mV',2,'/80/150',1,OUT,'peak to peak, 20 MHz bandwidth, 10 to 100 % load, with the external parts of the sheet','-- 80 150 mV')+row('no_load_W',2,'/0.10/0.15',1,OUT,'no load, 230 V AC','Stand-by Power Consumption 230VAC -- 0.10 0.15 W')+
         row('isolation_kV',2,'3600//',1e-3,GEN,'AC, input to output, 1 minute','3600 -- -- VAC')+ambient(2,85,'Operating Temperature -40 -- +85',GEN),
    parts={f'LS05-13B{k}R3':acdc(f'LS05-13B{k}R3',*x) for k,x in {'03':('3.3','1000','69','2200'),'05':('5','1000','76','1500'),'09':('9','560','77','680'),'12':('12','420','79','470'),'15':('15','340','79','330'),'24':('24','210','81','100')}.items()},
    package=('SIP6 26.4x14.73x11mm',[26.4,14.73,11.0],{'1':'L','2':'N','3':'BULK+','4':'BULK-','5':'VOUT-','6':'VOUT+'},2,MECH+' (pins: p. 6)','LS05-13BxxR3 26.40 x 14.73 x 11.00 mm'),match='(?i){0}'+END,
    gaps={'quiescent_uA':NO_IQ_AC,'clock_kHz':'The sheet states no switching frequency.'},notes=['Needs external parts: a high-voltage bulk capacitor between pins 3 and 4 and an output filter.','The variant with the suffix -F lies flat and has another body.'])

# --- MEAN WELL IRM -----------------------------------------------------------------------------------------------------------------
SPEC = 'Specification'


def irm(w,rev,volts,vline,amps,aline,factor,ripples,rline,effs,eline,rows,osc,size,body,body_page=2,notes=()):
    """Columns of the table by output voltage; every line is quoted whole."""
    n = f'IRM-{w}'
    SHEETS[n] = dict(maker='MEAN WELL',docs=[('meanwell-'+n,rev)],series=f'MEAN WELL {n}',summary=f'isolated AC-DC module, {int(w)} W',
        rows=row('vin_ac_min_V',2,'85//',1,SPEC,'input voltage range, RMS','85 ~ 305')+row('vin_ac_max_V',2,'//305',1,SPEC,'input voltage range, RMS','85 ~ 305')+row('clock_kHz',3,f'/{osc}?/',1,'Block Diagram','oscillator',f'fosc : {osc}KHz')+rows,
        parts={f'{n}-{v}':row('vout_V',2,typ(v),1,SPEC,'nominal output',vline)+row('iout_max_A',2,f'//{a}',factor,SPEC,'rated output current',aline)+
                          row('ripple_mV',2,f'//{r}',1,SPEC,'peak to peak, 20 MHz bandwidth, 0.1 uF and 47 uF capacitors at the output',rline)+row('efficiency_full_load_pct',2,typ(e),1,SPEC,'full load, 230 V AC',eline)
               for v,a,r,e in zip(volts,amps,ripples,effs,strict=True)},
        code=r'IRM-(\d\d-.*)',match='(?i)IRM-?{0}(?![A-Z\\d]|\\.\\d|-[A-Z])',package=(f'Module {"x".join(f"{x:g}" for x in size)}mm',size,{'AC/L':'L','AC/N':'N','-V':'VOUT-','+V':'VOUT+'},body_page,'Mechanical Specification',body),
        gaps={'cout_max_uF':NO_CLOAD,'quiescent_uA':NO_IQ_AC if 'no_load_W' in rows else 'The sheet states no input current without load.'},notes=['The drawing names the pins and gives them no numbers.',*notes])


def irm_rows(inrush,itext,amp,atext,iso_,itx,amb,atx,noload_=None):
    return (row('inrush_A',2,f'/{inrush}!/',1,SPEC,'cold start, 230 V AC',itext)+row('input_full_load_A',2,f'/{amp}!/',1 if '.' in atext.split('230')[0][-6:] else 1e-3,SPEC,'full load, 230 V AC',atext)+row('isolation_kV',2,f'{iso_}//',1,SPEC,'AC, input to output',itx)+
            ambient(2,amb,atx,SPEC,'working temperature from -30 C, with derating')+(row('no_load_W',1,f'//{noload_}',1,'Features','no load',f'No load power consumption<{noload_}W') if noload_ else ''))


irm('02','IRM-02-SPEC 2023-02-20',('3.3','5','9','12','15','24'),'DC VOLTAGE 3.3V 5V 9V 12V 15V 24V',('600','400','222','167','133','83'),'RATED CURRENT 600mA 400mA 222mA 167mA 133mA 83mA',1e-3,
    ('150','150','150','150','200','200'),'Note.2 150mVp-p 150mVp-p 150mVp-p 150mVp-p 200mVp-p 200mVp-p',('66','70','72','74','75','77'),'EFFICIENCY (Typ.) 66% 70% 72% 74% 75% 77%',
    irm_rows('10','INRUSH CURRENT (Typ.) 5A/115VAC 10A/230VAC','30','30mA/230VAC','3','I/P-O/P:3KVAC',85,'WORKING TEMP. -30 ~ +85℃','0.075'),'130',[33.7,22.2,15.0],'PCB mounting style : 33.7*22.2*15mm (L*W*H)')
irm('03','IRM-03-SPEC 2023-02-20',('3.3','5','9','12','15','24'),'DC VOLTAGE 3.3V 5V 9V 12V 15V 24V',('900','600','333','250','200','125'),'RATED CURRENT 900mA 600mA 333mA 250mA 200mA 125mA',1e-3,
    ('100','100','100','150','200','240'),'Note.2 100mVp-p 100mVp-p 100mVp-p 150mVp-p 200mVp-p 240mVp-p',('68','72','77','78','78','80'),'EFFICIENCY (Typ.) 68% 72% 77% 78% 78% 80%',
    irm_rows('20','INRUSH CURRENT (Typ.) 10A/115VAC 20A/230VAC','40','40mA/230VAC','3','I/P-O/P:3KVAC',85,'WORKING TEMP. -30 ~ +85℃','0.075'),'130',[37.0,24.0,15.0],'PCB mounting style : 37*24*15mm (L*W*H)')
irm('10','IRM-10-SPEC 2021-06-01',('3.3','5','12','15','24'),'DC VOLTAGE 3.3V 5V 12V 15V 24V',('2.5','2','0.85','0.67','0.42'),'RATED CURRENT 2.5A 2A 0.85A 0.67A 0.42A',1,('200',)*5,'Note.2 200mVp-p 200mVp-p 200mVp-p 200mVp-p 200mVp-p',
    ('74','77','82','82','82'),'EFFICIENCY (Typ.) 74% 77% 82% 82% 82%',irm_rows('40','COLD START 20A/115VAC 40A/230VAC','0.15','0.15A/230VAC','3','I/P-O/P:3KVAC',70,'WORKING TEMP. -30 ~ +70℃'),'65',[45.7,25.4,21.5],'DIMENSION 45.7*25.4*21.5 mm (L*W*H)')
irm('20','IRM-20-SPEC 2022-04-25',('3.3','5','12','15','24'),'直流电压 3.3V 5V 12V 15V 24V',('4.5','4','1.8','1.4','0.9'),'额定电流 4.5A 4A 1.8A 1.4A 0.9A',1,('200',)*5,'200mVp-p 200mVp-p 200mVp-p 200mVp-p 200mVp-p',
    ('76','79','84','84','85'),'效率(Typ.) 76% 79% 84% 84% 85%',irm_rows('40','20A/115VAC 40A/230VAC','0.4','0.4A/230VAC','3','I/P-O/P:3KVAC',70,'-30～+70℃'),'65',[52.4,27.2,24.0],'52.4 && 27.2 && 45 24',3)
irm('60','IRM-90-SPEC 2025-07-15',('5','12','15','24','48'),'DC VOLTAGE 5V 12V 15V 24V 48V',('10','5','4','2.5','1.25'),'RATED CURRENT 10A 5A 4A 2.5A 1.25A',1,('80','120','120','150','240'),'Note.2 80mVp-p 120mVp-p 120mVp-p 150mVp-p 240mVp-p',
    ('84','87.5','89','90','91'),'EFFICIENCY (Typ.) 84% 87.5% 89% 90% 91%',irm_rows('60','COLD START 30A/115Vac 60A/230Vac','1.0','1.0A/230Vac','4','I/P-O/P:4KVac',85,'WORKING TEMP. -30 ~ +85℃','0.15'),'65',[87.0,52.0,29.5],'miniature (87*52*29.5mm)',1,
    ['The footer of the IRM-60 sheet prints the file name IRM-90-SPEC.'])

# --- Hi-Link -----------------------------------------------------------------------------------------------------------------------


def hlk(m,v,ma,page,eff,rip):
    p = f'{m} {v} {ma}' if m!='HLK-PM09' and m!='HLK-PM12' else f'{m} 9 330' if m=='HLK-PM09' else f'{m} 12 250'
    return (row('vout_V',3,typ(v),1,'Product Model','nominal output',p)+row('iout_max_A',3,f'//{ma}',1e-3,'Product Model','rated output current',p)+
            row('efficiency_full_load_pct',page,f'{eff}//',1,'Output features','full load, 230 V AC',f'Vin=230Vac, Output full load ≥{eff}')+
            row('ripple_mV',page,f'//{rip}',1,'Output features','peak to peak, 20 MHz bandwidth, full load, 10 uF and 0.1 uF capacitors at the output',f'≤{rip} ... mV'))


SHEETS['HLK-PM'] = dict(maker='Hi-Link',docs=[('hilink-PMxx','V2.5')],series='Hi-Link HLK-PM',summary='isolated AC-DC module, 3 W',
    rows=row('vin_ac_min_V',4,'85//',1,'Input features','input voltage range, RMS','Input voltage range 85-265 Vac')+row('vin_ac_max_V',4,'//265',1,'Input features','input voltage range, RMS','Input voltage range 85-265 Vac')+
         row('inrush_A',4,'//10',1,'Input features','room temperature','Input inrush current ≤10 A')+row('input_full_load_A',4,'//0.2',1,'Input features','largest input current','≤0.2 A')+
         row('no_load_W',3,'//0.1',1,'Product features','no load','no-load loss<0.1W')+row('isolation_kV',13,'2500//',1e-3,'Safety characteristic','AC, input to output','Insulation voltage I/P-O/P:2500Vac')+
         ambient(4,60,'Working temperature -25—+60 ℃','Environmental conditions','working temperature from -25 C'),
    parts={'HLK-PM03':hlk('HLK-PM03','3.3','1000',5,'72','100'),'HLK-PM01':hlk('HLK-PM01','5','600',6,'73','100'),'HLK-PM09':hlk('HLK-PM09','9','330',7,'73','120'),'HLK-PM12':hlk('HLK-PM12','12','250',8,'73','120'),
           'HLK-PM15':hlk('HLK-PM15','15','200',9,'73','150'),'HLK-PM24':hlk('HLK-PM24','24','125',10,'73','150')},
    package=('Module 34x20x15mm',[34.0,20.0,15.0],{'1':'AC','2':'AC','3':'VOUT-','4':'VOUT+'},3,'Product Model (pins: p. 15)','34*20*15'),
    gaps={'quiescent_uA':NO_IQ_AC,'clock_kHz':'The sheet states no switching frequency.','cout_max_uF':NO_CLOAD+' It recommends 100 to 220 uF.'},
    ambiguities=[dict(kind='document',keys=['isolation_kV'],says='The feature list on page 3 says 3000 V AC between input and output, the safety table on page 13 2500 V AC.',used='The safety table, the lower one.'),
                 dict(kind='document',keys=['vin_ac_min_V'],says='The feature list on page 3 starts the input range at 90 V AC, the input table on page 4 at 85 V AC.',used='The input table.')])


def hlk_m(w,rev,size,vac,parts,rows,iso_page,pin_page,more=()):
    """The M series: parts MPN: (output, mA, line of the product table, page, ripple, efficiency line or '')."""
    lo,hi,intext = vac
    n = f'HLK-{w}M'
    SHEETS[n] = dict(maker='Hi-Link',docs=[(f'hilink-{w}Mxx',rev)],series=f'Hi-Link {n}',summary=f'isolated AC-DC module, {w} W',
        rows=row('vin_ac_min_V',4,f'{lo}//',1,'Input features','input voltage range, RMS',intext)+row('vin_ac_max_V',4,f'//{hi}',1,'Input features','input voltage range, RMS',intext)+
             row('no_load_W',3,'//0.1',1,'Product features','no load','<0.1W')+row('isolation_kV',iso_page,'2500//',1e-3,'Safety','AC, input to output','I/P-O/P:2500Vac')+
             ambient(4,60,'-25—+60 ℃','Environmental conditions','working temperature from -25 C')+rows,
        parts={m:row('vout_V',3,typ(v),1,'Product Model','nominal output',line)+row('iout_max_A',3,f'//{ma}',1e-3,'Product Model','rated output current',line)+
                 row('ripple_mV',p,f'//{rip}',1,'Output features','peak to peak, 20 MHz bandwidth, full load, 10 uF and 0.1 uF capacitors at the output',f'≤{rip}')+
                 (row('efficiency_full_load_pct',p,f'{e}//',1,'Output features','full load, 230 V AC',f'Vin=230Vac ... ≥{e}') if e else '') for m,(v,ma,line,p,rip,e) in parts.items()},
        match='(?i){0}'+END,package=(f'Module {"x".join(f"{x:g}" for x in size)}mm',size,{'1':'AC','2':'AC','3':'VOUT-','4':'VOUT+'},3,f'Product Model (pins: p. {pin_page})','*'.join(f'{x:g}' for x in size)),
        gaps={'quiescent_uA':NO_IQ_AC,'clock_kHz':'The sheet states no switching frequency.','cout_max_uF':NO_CLOAD},
        ambiguities=[dict(kind='document',keys=['isolation_kV'],says='The feature list on page 3 says 3000 V AC between input and output, the safety section 2500 V AC.',used='The safety section, the lower one.'),*more])


INRUSH = row('inrush_A',4,'//10',1,'Input features','room temperature','Input inrush current ≤10 A')+row('input_full_load_A',4,'//0.2',1,'Input features','largest input current','≤0.2 A')
hlk_m('2','V2.2',[30.0,16.0,19.0],('90','245','Input voltage range 90-245 Vac'),
    {'HLK-2M03':('3.3','600','HLK-2M03 2 3.3 600',5,'50',''),'HLK-2M05':('5','400','HLK-2M05 2 5 400',6,'50',''),'HLK-2M09':('9','230','HLK-2M09 2 9 230',7,'70',''),
     'HLK-2M12':('12','170','HLK-2M12 2 12 170',8,'70',''),'HLK-2M15':('15','130','HLK-2M15 2 15 130',9,'70',''),'HLK-2M24':('24','83','HLK-2M24 2 24 83',10,'70','')},
    INRUSH+row('efficiency_full_load_pct',4,'70//',1,'Input features','full load, 220 V AC','Vin=220Vac, Output full load ≥70'),13,15)
hlk_m('5','V2.3',[38.0,23.0,18.0],('85','264','Input voltage range 85-264 Vac'),
    {'HLK-5M03':('3.3','1500','HLK-5M03 3.3 1500',5,'50','70'),'HLK-5M05':('5','1000','HLK-5M05 5 1000',6,'50','70'),'HLK-5M09':('9','560','HLK-5M09 38*23*18 5 9 560',7,'70','70'),
     'HLK-5M12':('12','450','HLK-5M12 12 450',8,'70','70'),'HLK-5M24':('24','208','HLK-5M24 24 208',9,'70','70')},INRUSH,12,14,
    more=[dict(kind='document',keys=['vin_ac_min_V','vin_ac_max_V'],says='The feature list on page 3 names an input of 90 to 265 V AC, the input table 85 to 264 V AC.',used='The input table.')])
hlk_m('10','V2.0',[47.5,28.5,22.0],('85','265','输入电压范围 85-265 Vac'),
    {'HLK-10M03':('3.3','3000','HLK-10M03 10 3.3 3000',5,'100','75'),'HLK-10M05':('5','2000','HLK-10M05 10 5 2000',5,'100','80'),'HLK-10M09':('9','1100','HLK-10M09 10 9 1100',6,'120','80'),
     'HLK-10M12':('12','830','HLK-10M12 10 12 830',7,'120','80'),'HLK-10M15':('15','660','HLK-10M15 10 15 660',7,'150','80'),'HLK-10M24':('24','420','HLK-10M24 10 24 420',8,'150','80')},
    row('inrush_A',4,'//34',1,'Input features','room temperature','输入浪涌电流 ≤34 A')+row('input_full_load_A',4,'//0.3',1,'Input features','largest input current','≤0.3 A'),11,12)

# --- Murata OKI-78SR ---------------------------------------------------------------------------------------------------------------


def oki(m,page,vo,lo,vn,ma,full,mx,effs,effs_min,rips):
    lo_,ty = effs.split('/')
    a,b = effs_min.split('/')
    t,x = rips.split('/')
    line = f'{m} {vo} {ma}'
    return (row('vout_V',2,typ(vo),1,'Ordering Guide','nominal output',line)+row('iout_max_A',2,f'//{ma}',1,'Ordering Guide','rated output current',line)+row('vin_min_V',page,f'{lo}//',1,'Input','operating voltage range',f'Operating voltage range {lo} {vn} 36')+
            row('vin_max_V',page,'//36',1,'Input','operating voltage range',f'Operating voltage range {lo} {vn} 36')+row('input_full_load_A',page,f'/{full}/{mx}',1,'Input','full load, nominal input',f'Vin = nominal {full} {mx} A')+
            row('quiescent_uA',page,'/5/10',1e3,'Input','no load, nominal input','No Load Input Current Vin = nominal 5 10 mA')+row('efficiency_full_load_pct',page,f'{lo_}/{ty}/',1,'General and Safety',f'full load, {vn} V input',f'{lo_} {ty} %')+
            row('efficiency_vin_min_pct',page,f'{a}/{b}/',1,'General and Safety','full load, lowest input voltage',f'{a} {b} %')+row('clock_kHz',page,'/500/',1,'Dynamic Characteristics','fixed','Fixed Switching Frequency 500 kHz')+
            row('ripple_mV',page+1,f'/{t}/{x}',1,'Regulation',f'peak to peak, 20 MHz bandwidth, {vn} V input',f'{vo}Vo, {vn}Vin {t} {x} mV pk-pk')+
            row('cout_max_uF',page+1,'//300',1,'Output','largest capacitive load of low resistance (1 to 10 mOhm); 3300 uF at 10 mOhm','low ESR; >0.001, <0.01 ohm 300')+
            ambient(page+1,85,'Operating Ambient Temperature Range ③ see derating curves -40 85',' Environmental'.strip()))


SHEETS['OKI-78SR'] = dict(maker='Murata',docs=[('murata-OKI-78SR','MDC_OKI-78SR-W36.C07')],series='Murata OKI-78SR',summary='non-isolated step-down module, pins of a 78xx',
    parts={'OKI-78SR-3.3/1.5-W36-C':oki('OKI-78SR-3.3/1.5-W36-C',3,'3.3','7','12','1.5','0.48','0.51','83.7/85.5','87.0/88.4','30/40'),'OKI-78SR-5/1.5-W36-C':oki('OKI-78SR-5/1.5-W36-C',7,'5','7','12','1.5','0.69','0.73','89.0/90.5','91.4/92.5','50/75'),
           'OKI-78SR-12/1.0-W36-C':oki('OKI-78SR-12/1.0-W36-C',11,'12','15','24','1.0','0.53','0.56','93.5/95.3','95.5/97.0','50/75')},
    code=r'(OKI-78SR-[\d.]+)/(\d)\.(\d)-W36-C',match='(?i){0}(\\.0)?(?![\\d.]|.{1}\\.{2}-W36H)',package=('SIP3 10.4x8.64x16.5mm',[10.4,8.64,16.5],PINS3,2,'Ordering Guide (pins: p. 15)','(10.4 x 8.64 x 16.5)'),
    gaps={'isolation_kV':NON_ISOLATED},notes=['The variant with W36H lies flat.'])

# --- XP Power ----------------------------------------------------------------------------------------------------------------------
MR,GE,EN,INP,OUP = 'Models & ratings','General','Environmental','Input','Output'
P20 = 'peak to peak, 20 MHz bandwidth'


def xp(name,rev,summary,table,rows,parts,package,**more):
    SHEETS['XP '+name] = dict(maker='XP Power',docs=[('xp-'+name,rev)],series=f'XP Power {name}',summary=summary,table=table,rows=rows,parts=parts if isinstance(parts,dict) else dict.fromkeys(parts,''),package=package,**more)


for _n,_a,_iq,_v,_t in (('SR05','0.5','10',('SR05S1V8','SR05S3V3','SR05S05','SR05S09','SR05S12','SR05S15'),85),('SR10','1','15',('SR10S1V8','SR10S3V3','SR10S05'),60)):
    xp(_n,'04 February 2026',f'non-isolated step-down module, {_a} A, pins of a 78xx',[(1,MR,'{mpn} {vl}-{vh}VDC {vo}VDC {ma}mA {effh}-{effl}% {q.open}mA')],
        row('ripple_mV',2,'/60/',1,OUP,P20+', from 10 % load','Ripple & noise 60 mV pk-pk With 10% minimum load')+row('cout_max_uF',2,'//220',1,OUP,'largest capacitive load','Maximum capacitive load 220 uF')+
        row('clock_kHz',2,'/330/',1,GE,'switching frequency','Switching frequency 330 kHz')+ambient(2,_t,f'Operating temperature -40 +{_t} °C',EN)+case(2,100,'Case temperature +100 °C',EN),
        _v,('SIP3 11.68x7.5x10.16mm',[11.68,7.5,10.16],PINS3,3,'Mechanical details','11.68 7.50 && 9.65 4.10 10.16'),gaps={'isolation_kV':NON_ISOLATED})
xp('IT','17 December 2025','isolated regulated DC-DC module, 3 W, 4:1 input, SIP9',
    lambda m:[(1 if m[2:4]=='24' else 2,MR,'{mpn} {any}{vo}VDC {ma}mA {q.open}mA {cout}uF {eff.open}%' if m.endswith('SA') else '{mpn} {any}±{vo} VDC ±{ma}mA {q.open}mA ±{cout}uF {eff.open}%' if m[4:6]!='05' else '{mpn} {any}±{vo}VDC ±{ma}mA {q.open}mA ±{cout}uF {eff.open}%',
               {} if m.endswith('SA') else {'ma':'rated output current of each output','cout':'largest capacitive load of each output'})],
    row('ripple_mV',2,'/50/',1,OUP,P20,'Ripple & noise 50 mV pk-pk 20MHz bandwidth')+row('clock_kHz',3,'/250/',1,GE,'switching frequency','Switching frequency 250 kHz')+row('isolation_kV',3,'1500//',1e-3,GE,'DC, input to output','Isolation voltage 1500 VDC')+
    row('isolation_capacitance_pF',3,'/500/',1,GE,'input to output','Isolation capacitance 500 pF')+ambient(3,100,'Operating temperature -40 +100 °C',EN)+case(3,100,'Case temperature +100 °C',EN),
    {m:row('vin_min_V',p,f'{lo}//',1,MR,'input voltage range',f'{lo}-{hi}VDC')+row('vin_max_V',p,f'//{hi}',1,MR,'input voltage range',f'{lo}-{hi}VDC') for p,lo,hi,ms in
     ((1,'9.0','36.0',('IT2403SA','IT2405SA','IT2412SA','IT2415SA','IT2405S','IT2412S','IT2415S')),(2,'18.0','75.0',('IT4803SA','IT4805SA','IT4812SA','IT4805S','IT4812S'))) for m in ms},
    lambda m:('SIP9 26x9.2x12.5mm',[26.0,9.2,12.5],{'1':'VIN-','2':'VIN+','3':'ON/OFF','6':'VOUT+','7':'NC','8':'NC','9':'VOUT-'} if m.endswith('SA') else {'1':'VIN-','2':'VIN+','3':'ON/OFF','6':'VOUT+','7':'COM','8':'NC','9':'VOUT-'},
              3,'Mechanical details','26.0 (1.02) 9.20 (0.36) && 12.5'),match='(?i){0}'+END)
ITX_IN = {'05':(1,'4.5','9','84% 105mA 1428mA','105'),'12':(2,'9','18','85% 55mA 588mA','55'),'24':(2,'18','36','86% 30mA 290mA','30'),'48':(2,'36','75','86% 15mA 145mA','15')}
xp('ITX','05 May 2026','isolated regulated DC-DC module, 6 W, 2:1 input, SIP8',
    lambda m:[(ITX_IN[m[3:5]][0],MR,'{mpn} {any}{vo}VDC {ma}mA {eff.open}% {any}{iin.open}mA {cout}uF' if m.endswith('SA') else '{mpn} {any}±{vo}VDC ±{ma}mA {eff.open}% {iin.open}mA ±{cout}uF',
               {} if m.endswith('SA') else {'ma':'rated output current of each output','cout':'largest capacitive load of each output'})],
    row('ripple_mV',3,'//75',1,OUP,P20+', 0.1 uF ceramic capacitor','Ripple & noise 75 mV pk-pk 20MHz bandwidth')+row('clock_kHz',3,'0.1//1.5',1e3,GE,'variable','Switching frequency 0.1 1.5 MHz Variable')+
    row('isolation_kV',3,'1500//',1e-3,GE,'DC, input to output','1500 VDC')+row('isolation_capacitance_pF',3,'//50',1,GE,'input to output','Isolation capacitance 50 pF')+
    ambient(3,90,'Operating temperature -40 +90 °C',EN)+case(3,105,'Case temperature +105 °C',EN),
    {m:row('vin_min_V',p,f'{lo}//',1,MR,'input voltage range',f'{lo}-{hi}VDC')+row('vin_max_V',p,f'//{hi}',1,MR,'input voltage range',f'{lo}-{hi}VDC')+row('quiescent_uA',p,f'/{iq}?/',1e3,MR,'no load, nominal input',proof)
     for m in [f'ITX{i}{o}SA' for i in ('05','12','24','48') for o in ('03','05','12')]+['ITX1212S','ITX2405S','ITX2412S','ITX2415S'] for p,lo,hi,proof,iq in (ITX_IN[m[3:5]],)},
    lambda m:('SIP8 21.85x9.2x11.1mm',[21.85,9.2,11.1],{'1':'VIN-','2':'VIN+','6':'VOUT+','7':'VOUT-','8':'NC'} if m.endswith('SA') else {'1':'VIN-','2':'VIN+','3':'NC','5':'NC','6':'VOUT+','7':'COM','8':'VOUT-'},
              5,'Mechanical details','21.85 (0.86) 9.2 (0.36) && 11.1'),match='(?i){0}'+END,notes=['With the suffix -R pin 3 is a remote on/off input, with -H the isolation is 3000 V DC.'])
SIP4_NAMES = {'-Vin':'VIN-','+Vin':'VIN+','-Vout':'VOUT-','+Vout':'VOUT+'}


def xp_in(name,m,at):
    i = m[2:4]
    p,v,proof = at[i]
    return tolerance(2,v,'10','Input voltage range ±10 % Nominal',INP,p,proof)


xp('IE','03 June 2025','isolated unregulated DC-DC module, 1 W, SIP4',lambda m:[(1 if m[2:4]=='03' else 2,MR,'{mpn} {q.open}mA {vo}VDC {ma}mA {eff.open}%')],
    row('ripple_mV',2,'//100',1,OUP,P20,'Ripple & noise 100 mV pk-pk 20MHz bandwidth')+row('cout_max_uF',2,'//220',1,OUP,'largest capacitive load','Maximum capacitive load 220 uF')+row('clock_kHz',3,'40//150',1,GE,'variable','Switching frequency 40 150 kHz Variable')+
    row('isolation_kV',3,'1000//',1e-3,GE,'DC, input to output','Isolation voltage 1000 VDC')+row('isolation_capacitance_pF',3,'/60/',1,GE,'input to output','Isolation capacitance 60 pF')+ambient(3,85,'Operating temperature -40 +85 °C',EN)+
    case(3,100,'Case temperature +100 °C',EN),
    {m:xp_in('IE',m,{'03':(1,'3.3','3.3VDC IE0312S 45mA'),'05':(2,'5.0','5.0VDC IE0512S 25mA'),'12':(2,'12.0','12.0VDC IE1212S 16mA'),'24':(2,'24.0','24.0VDC IE2412S 10mA')}) for m in ('IE0305S','IE0503S','IE0505S','IE0512S','IE1205S','IE1212S','IE2405S','IE2412S')},
    ('SIP4 11.68x6x9.65mm',[11.68,6.0,9.65],SIP4_NAMES,3,'Mechanical details','11.68 && 6.00 -Vin +Vin -Vout +Vout && 9.65'),match='(?i){0}'+END,notes=[UNREG,'The body height is without the 0.5 mm feet; the drawing names the pins and gives them no numbers.'])
xp('IL','09 December 2026','isolated unregulated DC-DC module, 2 W, SIP4',lambda m:[(1 if m[2:4]=='05' else 2,MR,'{mpn} {q.open}mA {vo}VDC {ma}mA {eff.open}%')],
    row('ripple_mV',2,'//150',1,OUP,P20,'Ripple & noise 150 mV pk-pk 20MHz bandwidth')+row('cout_max_uF',2,'//470',1,OUP,'largest capacitive load','Maximum capacitive load 470 uF')+row('clock_kHz',3,'/70/650',1,GE,'variable','Switching frequency 70 650 kHz Variable')+
    row('isolation_kV',3,'1000//',1e-3,GE,'DC, input to output','Isolation voltage 1000 VDC')+row('isolation_capacitance_pF',3,'/60/',1,GE,'input to output','Isolation capacitance 60 pF')+ambient(3,85,'Operating temperature -40 +85 °C',EN)+
    case(3,100,'Case temperature +100 °C',EN),
    {m:xp_in('IL',m,{'05':(1,'5.0','5.0VDC IL0512S 35mA'),'12':(2,'12.0','12.0VDC IL1212S 20mA'),'24':(2,'24.0','24.0VDC IL2412S 10mA')}) for m in ('IL0505S','IL0512S','IL1205S','IL1212S','IL2405S','IL2412S')},
    ('SIP4 11.68x7.5x10.16mm',[11.68,7.5,10.16],SIP4_NAMES,3,'Mechanical details','11.68 && 7.50 -Vin +Vin -Vout +Vout && 10.16'),match='(?i){0}'+END,notes=[UNREG,'The drawing names the pins and gives them no numbers.'])
NO_MV = 'The sheet prints the ripple as a share of the output voltage: see ripple_pct.'


def pct_ripple(proof):
    return row('ripple_pct',2,'//1',1,OUP,P20+', of the output voltage',proof)


xp('VCE05','30 June 2026','isolated AC-DC module, 5 W',[(1,MR,'{mpn} {vo}VDC {ma}mA {x}mA {w}W')],
    row('vin_ac_min_V',2,'85//',1,INP,'input voltage range, RMS','Input voltage range 85 264 VAC')+row('vin_ac_max_V',2,'//264',1,INP,'input voltage range, RMS','Input voltage range 85 264 VAC')+row('no_load_W',2,'//0.3',1,INP,'no load','No load input power 0.3 W')+
    row('inrush_A',2,'//40',1,INP,'cold start, 230 V AC','Inrush current 40 A At 230/277VAC')+row('efficiency_full_load_pct',2,'/78/',1,GE,'one figure for the series, model dependent','Efficiency 78 % Model dependent')+
    row('isolation_kV',2,'3000//',1e-3,GE,'AC, input to output','Isolation: Input to Output 3000 VAC')+row('clock_kHz',2,'/40/',1,GE,'switching frequency','Switching Frequency 40 kHz')+ambient(3,70,'Operating temperature -25 +70 °C',EN,'operating ambient range from -25 C, with derating'),
    {f'VCE05US{v}':row('ripple_mV',2,'//180',1,OUP,P20,'180 mV pk-pk 3.3 & 5V') if v in ('03','05') else pct_ripple('1 % pk-pk 9V to 48V models') for v in ('03','05','12','15','24')},
    ('Module 33.02x27.94x19.05mm',[33.02,27.94,19.05],{'1':'L','2':'N','3':'VOUT-','4':'VOUT+'},5,'Mechanical details','33.02 (1.30) && 27.94 && 19.05'),match='(?i){0}'+END,
    gaps={'ripple_mV':NO_MV,'quiescent_uA':NO_IQ_AC,'cout_max_uF':NO_CLOAD},notes=['The suffix -P is the open-frame version with another body.'])
xp('ECE05','21 April 2026','isolated AC-DC module, 5 W, 1 x 1 inch',[(1,MR,'{mpn} {vo}VDC {a}A {x}A {eff.open}% {w}W',{'eff':'full load, 115 V AC'})],
    row('vin_ac_min_V',2,'85//',1,INP,'input voltage range, RMS','Input voltage range 85 264 VAC')+row('vin_ac_max_V',2,'//264',1,INP,'input voltage range, RMS','Input voltage range 85 264 VAC')+row('no_load_W',2,'//0.3',1,INP,'no load','No load input power 0.3 W')+
    row('inrush_A',2,'//10',1,INP,'230 V AC','5A at 115VAC, 10A at 230VAC')+row('input_full_load_A',2,'//0.1',1,INP,'full load, 230 V AC','Input current 0.1 A rms At 230VAC')+
    row('isolation_kV',2,'4000//',1e-3,GE,'AC, input to output','4000 VAC')+row('clock_kHz',2,'/130/',1,GE,'switching frequency','Switching frequency 130 kHz')+ambient(3,70,'Operating temperature -25 +70 °C',EN,'operating ambient range from -25 C, with derating'),
    {f'ECE05US{v}':row('ripple_mV',2,'//60',1,OUP,P20,'60 mV pk-pk 3.3 & 5') if v in ('03','05') else pct_ripple('1 % pk-pk All other models') for v in ('03','05','12','15','24')},
    ('Module 25.4x25.4x15.24mm',[25.4,25.4,15.24],{'1':'N','2':'L','3':'NC','4':'VOUT-','5':'VOUT+'},4,'Mechanical details','25.4 (1.00) && 15.24 (0.60)'),match='(?i){0}'+END,
    gaps={'ripple_mV':NO_MV,'quiescent_uA':NO_IQ_AC,'cout_max_uF':NO_CLOAD},notes=['The suffix -P is the open-frame version with another body.'])

# --- Aimtec ------------------------------------------------------------------------------------------------------------------------
IOP,GS,MOD = 'Isolation Specifications',GEN,'Models'


def aimtec(name,rev,summary,template,rows,parts,package,cond=None,**more):
    SHEETS['Aimtec '+name] = dict(maker='Aimtec',docs=[('aimtec-'+name,rev)],series=f'Aimtec {name}',summary=summary,table=[(1,MOD,template,cond or {})],rows=rows,parts=dict.fromkeys(parts,''),package=package,**more)


aimtec('AMSR-78-Z','F 051e R2','non-isolated step-down module, 0.5 A, pins of a 78xx','{mpn} {vl}-{vh} {vo} {ma} {cout} {effl} {effh}',
    row('quiescent_uA',1,'//8',1e3,IN,'no load','No load Input Current 8 mA')+row('ripple_mV',1,'//60',1,OUT,P20,'Ripple & Noise 20MHz Bandwidth 60 mV p-p')+row('clock_kHz',1,'/330/',1,GS,'full load','Switching frequency 100% load 330 KHz')+
    ambient(1,85,'Operating temperature Without derating -40 to +85',GS,'operating ambient range from -40 C, without derating')+case(1,100,'Case temperature 100',GS),
    ('AMSR-781.8Z','AMSR-783.3Z','AMSR-7805Z','AMSR-787.2Z','AMSR-7809Z','AMSR-7812Z','AMSR-7815Z'),('SIP3 11.68x7.5x9.65mm',[11.68,7.5,9.65],PINS3,1,GS+' (pins: p. 2)','11.68 x 9.65 x 7.50 mm'),
    gaps={'isolation_kV':NON_ISOLATED},notes=['The body height is without the 0.5 mm feet.'])
aimtec('AM1S-Z','F 051e R6.L','isolated unregulated DC-DC module, 1 W, SIP4','{mpn} {vl}-{vh} {vo} {ma} {x} {cout} {iin.open} {q.open} {eff.open}',
    row('ripple_mV',2,'//100',1,OUT,P20,'Ripple & Noise At 20MHz Bandwidth 100 mV p-p')+row('clock_kHz',2,'/80/',1,GS,'full load, variable','Switching frequency 100% load , Variable 80 KHz')+row('isolation_kV',2,'1000//',1e-3,IOP,'DC, input to output, 60 s','Tested I/O voltage 60sec 1000, 3000 VDC')+
    row('isolation_capacitance_pF',2,'/60/',1,IOP,'input to output','Capacitance 60 pF')+ambient(2,85,'Operating temperature Full Load without Derating -40 to +85',GS,'operating ambient range from -40 C, without derating')+case(2,100,'Max Case temperature 100',GS),
    [f'AM1S-{x}SZ' for x in ('0303','0305','0503','0505','0512','0515','1205','1212','2403','2405','2412')],('SIP4 11.68x6x10.15mm',[11.68,6.0,10.15],P4,2,GS+' (pins: p. 3)','11.68 x 6.00 x 10.15 mm'),
    code='(.*)Z',match='(?i){0}Z?'+END,notes=[UNREG,'The suffix H30 is the version tested at 3000 V DC. Z stands for the lead-free version.'])
aimtec('AM2S-Z','F 051e R11.H','isolated unregulated DC-DC module, 2 W, SIP4','{mpn} {vl}-{vh} {vo} {ma} {cout} {iin.typ} {q.max} {x} {eff.open}',
    row('ripple_mV',2,'//150',1,OUT,P20,'Ripple & Noise At 20MHz Bandwidth 150 mV p-p')+row('clock_kHz',2,'/70/',1,GS,'full load','Switching Frequency 100% load 70 KHz')+row('isolation_kV',2,'1000//',1e-3,IOP,'DC, input to output, 60 s','Tested I/O voltage 60 sec 1000 or 3000 VDC')+
    row('isolation_capacitance_pF',2,'/60/',1,IOP,'input to output','Capacitance 60 pF')+ambient(2,85,'Operating Temperature -40 to +85',GS,'operating ambient range from -40 C')+case(2,100,'Max Case Temperature 100',GS),
    [f'AM2S-{x}SZ' for x in ('0505','0512','0515','1205','1212','2405','2412')],('SIP4 11.68x7.5x10.15mm',[11.68,7.5,10.15],P4,2,GS+' (pins: p. 3)','11.68 x 7.50 x 10.15 mm'),
    code='(.*)Z',match='(?i){0}Z?'+END,notes=[UNREG,'The suffix H30 is the version tested at 3000 V DC. Z stands for the lead-free version.'])

# --- long series -------------------------------------------------------------------------------------------------------------------
# The records kept of series with many voltage variants: what boards name and a spread of input, output and power. The tables above
# declare more; partgen_module.py writes such a part when its number is given.
RECORDED = {
    'tdn5wi':'0911WI 0912WI 0922WI 2410WI 2411WI 2412WI 2415WI 4811WI 4812WI','thm10':'0511 0512 0522 1211 1212 2410 2411 2412 2415 4811',
    'tmr2':'0511 0512 0522 1211 1212 2410 2411 2412 2422 4811','tmr3':'0511 0512 1211 1212 1222 2410 2411 2412 2422 4811',
    'tmr6':'0511 0512 1211 1212 2410 2411 2412 2415 2422 4811','tmr9':'1211 1212 1223 2410 2411 2412 2422 2423 4811 4812',
    'tma':'0505S 0505D 0512S 0512D 0515D 1205S 1212S 1212D 2405S 2412S',
    'A_S-1WR3':'A0505S A0512S A0515S A1205S A1212S A2405S A2412S B0505LS B1205LS B2405LS',
    'A_S-2WR3':'A0505S A0512S A1205S A1212S A2405S A2412S B0503S B0505S B0512S B1205S B1212S B2405S',
    'B_S-1WR3':'B0303S B0305S B0503S B0505S B0509S B0512S B0515S B1205S B1212S B2405S B2412S',
    'XP ITX':'0503SA 0505SA 0512SA 1205SA 1212SA 2403SA 2405S 2405SA 2412SA 4805SA'}
