# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of quartz crystals and ceramic resonators (classes crystal and resonator).

    partgen_crystal.py CACHE MPN... | all [--show]      rowgen.py describes the entries

A crystal sheet covers a range of frequencies: the part number names the frequency and its options, a table gives the ESR by frequency band. BANDS holds
that table as printed; the band a part falls into is chosen here, so that a part cannot carry the resistance of another frequency.
"""
import sys

import rowgen

F,R = {},{}
TOP = 'Top view, y down, origin at the pattern centre.'
NOC1 = 'The sheet prints no motional capacitance.'
FOUR,TWO = '1=XTAL1 2=GND 3=XTAL2 4=GND','1=XTAL1 2=XTAL2'


def four(length,width,dx,dy):
    """Four pads: 1 at the lower left, then counterclockwise, as every sheet here numbers them in its top view."""
    return [[n,round(x*dx/2,4),round(y*dy/2,4),length,width] for n,x,y in ((1,-1,1),(2,1,1),(3,1,-1),(4,-1,-1))]


def two(length,width,dx):
    return [[1,-dx/2,0,length,width],[2,dx/2,0,length,width]]


def case(name,body,page,lands=None,text='',size='nominal body, maximum height'):
    """A package; text is the printed dimensions of the land pattern."""
    if lands is None:
        return dict(name=name,body_mm=body,loc=f'p. {page} dimensions; {size}',nolands=text)
    return dict(name=name,body_mm=body,lands_mm=lands,note=TOP,loc=f'p. {page} drawings, land pattern {text} mm; {size}')


def esr(bands,mhz,page):
    """The row of the band a frequency lies in. A line of bands: from, to (as printed, MHz), ohm, mode."""
    hits = [b.split() for b in bands.split(';') if float(b.split()[0])<=mhz<=float(b.split()[1])]
    if len(hits)!=1:
        raise ValueError(f'{mhz} MHz lies in {len(hits)} bands')
    lo,hi,ohm,*mode = hits[0]
    return f"esr_ohm|{page}|//{ohm}|1|{lo} to {hi} MHz{', '+' '.join(mode) if mode else ''}"


def sheet(file,maker,family,revision,name,rows,pkg,parts,pins=FOUR,gaps=(),notes=(),what='quartz crystal',**k):
    """parts = {MPN: (words, rows, options)}"""
    F[file] = dict(maker=maker,family=family,revision=revision,summary=what+', {what}',rows=rows,pkg=pkg,gaps=dict(gaps),notes=list(notes),parts={},**k)
    for mpn,(words,own,*more) in parts.items():
        F[file]['parts'][mpn] = dict(dict(printed=name,pins=pins,what=words,rows='\n'.join(own)),**(more[0] if more else {}))


# --- Abracon. The part number holds, in this order, the frequency, the load (blank: standard), temperature, tolerance and stability (blank: standard) and packing
TEMP = dict(E=(0,70),B=(-20,70),C=(-30,70),N=(-30,85),D=(-40,85),J=(-40,105),K=(-40,125))
TOLERANCE = {'1':10,'7':15,'2':20,'3':25,'4':30}
STABILITY = dict(U=10,G=15,X=20,W=25,Y=30,H=35)


def abracon(file,series,revision,pkg,bands,table,options,parts,load=18,tol=50,stab=50,c0='//7',c0says='',drive='/10/100',pins=FOUR,bandpage=None,gaps=None,**k):
    """table, options: the pages of the electrical table and of the part number. A part: load, temperature letter, tolerance digit, stability letter; - for blank."""
    out = {}
    for mpn,code in parts.items():
        mhz = float(mpn.split('-')[1].replace('MHZ',''))
        c,t,a,s = code.split()
        lo,hi = TEMP[t]
        rows = [f'load_capacitance_pF|{table}|/{load}/|1|standard' if c=='-' else f'load_capacitance_pF|{options}|/{c}/|1|chosen by the part number' if 'loads' in k else '',
                f'temperature_min_C|{options}|{lo}//|1|operating, option {t}',f'temperature_max_C|{options}|//{hi}|1|operating, option {t}',
                f'frequency_tolerance_ppm|{table}|±//{tol}|1|25 C, standard' if a=='-' else f'frequency_tolerance_ppm|{options}|±//{TOLERANCE[a]}|1|25 C, option {a}',
                f'frequency_stability_ppm|{table}|±//{stab}|1|over the operating range against 25 C, standard' if s=='-' else
                f'frequency_stability_ppm|{options}|±//{STABILITY[s]}|1|over the operating range against 25 C, option {s}',esr(bands,mhz,bandpage or table)]
        calc = dict(frequency_Hz=(dict(typ=round(mhz*1e6,3)),'the frequency in the part number, in MHz',f'p. {options} part identification'))
        if c!='-' and not rows[0]:
            calc['load_capacitance_pF'] = (dict(typ=float(c)),'the load in the part number, in pF',f'p. {options} part identification')
        out[mpn] = (f'{mhz:g} MHz, {load if c=="-" else c} pF',list(filter(None,rows)),dict(calc=calc))
    k.pop('loads',None)
    sheet('abracon/'+file,'Abracon',f'Abracon {series}',revision,series,f'shunt_capacitance_pF|{table}|{c0}|1|{c0says}\ndrive_level_uW|{table}|{drive}|1|',pkg,out,pins,gaps or dict(motional_capacitance_fF=NOC1),**k)


FARMODEL = 'The sheet prints it only in the circuits of p. 5, for 10, 27 and 50 MHz at 4 and 6 pF (1.54 to 4.14 fF), not at the frequency of this part.'
HC49 = '3.579545 4.999 180 fundamental;5.000 5.999 120 fundamental;6.000 7.999 100 fundamental;8.000 8.999 80 fundamental;9.000 9.999 60 fundamental;10.000 15.999 50 fundamental;16.000 50.000 40 fundamental'
abracon('abm8','ABM8','07-29-20',case('3225 ceramic, 4 pads',[3.2,2.5,.8],2,four(1.3,1.05,2.3,1.75),'pads 1.3 x 1.05, gaps 1.0 and 0.7'),
 '8.000 9.999 400;10.000 11.999 200;12.000 15.999 120;16.000 19.999 70;20.000 29.999 50;30.000 39.999 40;40.000 54.000 35',1,1,
 {'ABM8-8.000MHZ-B2-T':'- B 2 -','ABM8-12.000MHZ-B2-T':'- B 2 -','ABM8-16.000MHZ-B2-T':'- B 2 -','ABM8-25.000MHZ-B2-T':'- B 2 -',
  'ABM8-12.000MHZ-D2Y-T':'- D 2 Y','ABM8-24.000MHZ-D2Y-T':'- D 2 Y','ABM8-25.000MHZ-D2Y-T':'- D 2 Y'},c0='//3.0',load='18.0')
abracon('abm3','ABM3','04-25-22',case('5032 ceramic, 2 pads',[5.,3.2,1.3],3,two(1.9,2.4,4.1),'overall 6.0, gap 2.2, width 2.4'),
 '8.000 8.999 140 fundamental;9.000 9.999 120 fundamental;10.000 15.999 60 fundamental;16.000 19.999 40 fundamental;20.000 29.999 30 fundamental;30.000 54.000 25 fundamental',1,2,
 {'ABM3-8.000MHZ-D2Y-T':'- D 2 Y','ABM3-12.000MHZ-D2Y-T':'- D 2 Y','ABM3-16.000MHZ-B2-T':'- B 2 -','ABM3-25.000MHZ-D2Y-T':'- D 2 Y'},pins=TWO)
abracon('abm3b','ABM3B','Revision: U',case('5032 ceramic, 4 pads',[5.,3.2,1.1],3,four(1.8,1.2,4.,2.4),'pads 1.80 x 1.20, pitch 4.00 and 2.40'),
 '8 9.999 200 fundamental;10 11.999 100 fundamental;12 15.999 70 fundamental;16 50 50 fundamental',1,2,
 {'ABM3B-8.000MHZ-B2-T':'- B 2 -','ABM3B-12.000MHZ-B2-T':'- B 2 -','ABM3B-16.000MHZ-B2-T':'- B 2 -','ABM3B-25.000MHZ-B2-T':'- B 2 -'},c0='//7.0',load='18.0')
abracon('ABM3C','ABM3C','09-07-21',case('5032 ceramic, 4 pads',[5.,3.2,1.3],2,four(1.6,1.3,3.8,2.3),'pads 1.6 x 1.3, pitch 3.8 and 2.3'),
 '10.000 15.999 60;16.000 50.000 50',1,1,{'ABM3C-12.000MHZ-D4Y-T':'- D 4 Y','ABM3C-16.000MHZ-D4Y-T':'- D 4 Y','ABM3C-25.000MHZ-D4Y-T':'- D 4 Y'})
abracon('ABM7','ABM7','Revision: T',case('6035 ceramic, 2 pads',[6.,3.5,1.4],3,two(1.9,2.6,4.3),'pads 1.90 x 2.60, gap 2.40'),
 '8.000 9.999 100;10.000 11.999 80;12.000 15.999 60;16.000 48.000 50',1,2,
 {'ABM7-8.000MHZ-D2Y-T':'- D 2 Y','ABM7-12.000MHZ-D2Y-T':'- D 2 Y','ABM7-16.000MHZ-D2Y-T':'- D 2 Y','ABM7-25.000MHZ-D2Y-T':'- D 2 Y'},pins=TWO)
abracon('ABM8G','ABM8G','08.13.15',case('3225 ceramic, 4 pads',[3.2,2.5,1.],2,four(1.4,1.2,2.2,1.7),'pads 1.4 x 1.2, pitch 2.2 and 1.7'),
 '12.000 12.000 120;12.001 20.000 80;20.001 28.000 60;28.001 50.000 50',1,1,
 {'ABM8G-12.000MHZ-18-D2Y-T':'18 D 2 Y','ABM8G-16.000MHZ-18-D2Y-T':'18 D 2 Y','ABM8G-25.000MHZ-18-D2Y-T':'18 D 2 Y','ABM8G-40.000MHZ-18-D2Y-T':'18 D 2 Y'},c0='//5.0')
abracon('ABM8W','ABM8W','07-11-22',case('3225 ceramic, 4 pads',[3.2,2.5,.8],7,four(1.4,1.15,2.2,1.6),'pads 1.40 x 1.15, pitch 2.20 and 1.60'),
 '10.0000 11.9999 200 typically below 100 ohm;12.0000 15.9999 100 typically below 60 ohm;16.0000 19.9999 70 typically below 40 ohm;20.0000 29.9999 50 typically below 25 ohm;'
 '30.0000 39.9999 40 typically below 20 ohm;40.0000 54.0000 30 typically below 18 ohm',1,2,
 {'ABM8W-16.0000MHZ-8-B1U-T3':'8 B 1 U','ABM8W-24.0000MHZ-6-D1X-T3':'6 D 1 X','ABM8W-32.0000MHZ-7-D1X-T3':'7 D 1 X','ABM8W-40.0000MHZ-4-D1X-T3':'4 D 1 X'},c0='//2.0',c0says='typically below 1.2 pF',loads=True,
 gaps=dict(motional_capacitance_fF=FARMODEL,spice_model='The sheet prints equivalent circuits (C0, R1, L1, C1) on p. 5, none at the frequency of this part.'))
abracon('ABM11','ABM11','06.19.15',case('2016 ceramic, 4 pads',[2.,1.6,.59],2,four(.75,.65,1.3,1.),'pads 0.75 x 0.65, gaps 0.55 and 0.35'),
 '16.000 17.999 150;18.000 20.999 120;21.000 29.999 100;30.000 37.999 80;38.000 50.000 60',1,1,
 {'ABM11-16.000MHZ-D2X-T3':'- D 2 X','ABM11-26.000MHZ-D2X-T3':'- D 2 X','ABM11-32.000MHZ-D2X-T3':'- D 2 X'},c0='//7.0',load=10)
abracon('abls','ABLS','Sept. 7th, 2022',case('HC-49/US SMD',[11.4,4.7,4.2],3,two(5.6,2.1,9.5),'pads 5.6 x 2.1, pitch 9.5'),HC49,1,2,
 {'ABLS-8.000MHZ-B4-T':'- B 4 -','ABLS-12.000MHZ-B4-T':'- B 4 -','ABLS-16.000MHZ-B4-T':'- B 4 -','ABLS-4.000MHZ-B4-T':'- B 4 -'},pins=TWO,drive='/100/1000')
abracon('ABLS2','ABLS2','11.15.2016',case('HC-49/US SMD, low profile',[11.4,4.7,3.3],3,two(5.6,2.1,9.5),'pads 5.6 x 2.1, pitch 9.5'),HC49,1,2,
 {'ABLS2-8.000MHZ-D4Y-T':'- D 4 Y','ABLS2-12.000MHZ-D4Y-T':'- D 4 Y','ABLS2-16.000MHZ-D4Y-T':'- D 4 Y','ABLS2-20.000MHZ-D4Y-T':'- D 4 Y'},pins=TWO,drive='/100/1000')
abracon('ABL','ABL','03-31-23',case('HC-49/US, radial, 4.88 mm pitch',[11.5,5.,3.5],4,None,'Leaded part: the sheet gives leads of 0.457 mm at 4.88 mm pitch, no pads.','maximum body, height without leads'),
 HC49.replace('3.579545','3.579'),1,3,{'ABL-8.000MHZ-B2':'- B 2 -','ABL-12.000MHZ-B2':'- B 2 -','ABL-16.000MHZ-B2':'- B 2 -','ABL-4.000MHZ-B2':'- B 2 -'},pins=TWO,drive='/100/1000',bandpage=2,
 notes=['The leads carry no numbers in the sheet; the crystal is symmetrical.'])


def fork(file,maker,family,revision,name,rows,pkg,page,parts,pins=TWO,gaps=None,**k):
    """Tuning forks of 32.768 kHz that differ in their load. parts = {MPN: (load, rows)}"""
    out = {}
    for mpn,(load,*own) in parts.items():
        out[mpn] = (f'32.768 kHz tuning fork, {load} pF',[f'load_capacitance_pF|{page}|/{load}/|1|chosen by the part number',*own])
    sheet(file,maker,family,revision,name,'frequency_Hz|1|/32.768/|1000|\n'+rows,pkg,out,pins,dict(motional_capacitance_fF=NOC1) if gaps is None else gaps,**k)


fork('abracon/abs07','Abracon','Abracon ABS07','08-10-22','ABS07','esr_ohm|1|//70|1000|-40 to 85 C\nshunt_capacitance_pF|1|//2.0|1|typical 0.9 to 1.2 pF\ndrive_level_uW|1|/0.1/0.5|1|\nfrequency_tolerance_ppm|1|±//20|1|25 C\n'
     'tempco_ppm_C2|1|-0.040/-0.036/|1|\nturnover_C|1|20/25/30|1|\ntemperature_min_C|1|-40//|1|operating\ntemperature_max_C|1|//85|1|operating',
     case('3215 ceramic, 2 pads',[3.2,1.5,.9],4,two(1.1,1.9,2.5),'pads 1.1 x 1.9, gap 1.4'),3,
     {'ABS07-32.768KHZ-T':('12.5',),'ABS07-32.768KHZ-9-T':('9',),'ABS07-32.768KHZ-7-T':('7',),'ABS07-32.768KHZ-6-T':('6',)})
fork('abracon/ABS06','Abracon','Abracon ABS06','11-23-20','ABS06','esr_ohm|1|//90|1000|-40 to 85 C\ndrive_level_uW|1|/0.1/0.5|1|\nfrequency_tolerance_ppm|1|±//20|1|25 C, at 0.5 uW\n'
     'tempco_ppm_C2|1|-0.04/-0.03/-0.02|1|\nturnover_C|1|20/25/30|1|\ntemperature_min_C|1|-40//|1|operating\ntemperature_max_C|1|//85|1|operating',
     case('2012 ceramic, 2 pads',[2.,1.2,.6],2,two(.75,1.4,1.45),'pads 0.75 x 1.4, gap 0.7'),1,
     {'ABS06-32.768KHZ-T':('12.5',),'ABS06-32.768KHZ-9-T':('9',),'ABS06-32.768KHZ-7-T':('7',),'ABS06-32.768KHZ-6-T':('6',)},
     gaps=dict(motional_capacitance_fF=NOC1,shunt_capacitance_pF='The sheet prints no shunt capacitance.'))
fork('abracon/ABS25','Abracon','Abracon ABS25','09-30-19','ABS25','esr_ohm|1|//50|1000|\nshunt_capacitance_pF|1|/1.35/|1|32.768 kHz\ndrive_level_uW|1|//1|1|\nfrequency_tolerance_ppm|1|±//20|1|25 C, 32.768 kHz\n'
     'tempco_ppm_C2|1|/-0.035/|1|+-0.01\nturnover_C|1|20/25/30|1|\ntemperature_min_C|1|-40//|1|operating\ntemperature_max_C|1|//85|1|operating',
     case('8038 moulded, 4 leads',[8.,3.8,2.6],2,four(1.3,1.9,5.5,3.2),'pads 1.3 x 1.9, gaps 4.2 and 1.3'),1,
     {'ABS25-32.768KHZ-T':('12.5',),'ABS25-32.768KHZ-6-T':('6',)},pins='1=XTAL1 2=NC 3=NC 4=XTAL2',
     notes=['Pins 2 and 3 are joined inside the case and float, so the sheet; they must not be grounded through the crystal pins.'],
     calc=dict(motional_capacitance_fF=(dict(typ=3.),'C0 of 1.35 pF over the printed ratio C0/C1 of 450 (typical), 32.768 kHz','p. 1 capacitance ratio')),gaps={})


# --- ECS. The part number is ECS-(frequency code)-(load)-(package); the second page lists the codes with their frequencies
def ecs(file,series,revision,pkg,bands,suffix,parts,c0,drive,tol,stab,temp,listed=True,pins=FOUR,load='20',table=1,**k):
    out = {}
    for code,mhz in (p.split('=') for p in parts.split()):
        own = [f'load_capacitance_pF|1|/{load}/|1|chosen by the part number',esr(bands,float(mhz),table)]
        calc = {}
        if listed:
            own.append(f'frequency_Hz|2|/{mhz}/|1000000|frequency code {code}')
        else:
            calc = dict(calc=dict(frequency_Hz=(dict(typ=round(float(mhz)*1e6)),f'frequency code {code} of the part number, in units of 0.1 MHz','p. 1 part numbering guide')))
        out[f'ECS-{code}-{load}-{suffix}'] = (f'{float(mhz):g} MHz, {load} pF',own,calc)
    sheet('ecs/'+file,'ECS Inc.',f'ECS {series}',revision,series,f'shunt_capacitance_pF|1|{c0}|1|\ndrive_level_uW|1|//{drive}|1|\nfrequency_tolerance_ppm|1|±//{tol}|1|25 C\n'
          f'frequency_stability_ppm|1|±//{stab}|1|{temp[0]} to {temp[1]} C\ntemperature_min_C|1|{temp[0]}//|1|operating\ntemperature_max_C|1|//{temp[1]}|1|operating',pkg,out,pins,dict(motional_capacitance_fF=NOC1),**k)


ecs('ecx32','ECX-32','Rev.2021',case('3225 ceramic, 4 pads',[3.2,2.5,.8],1,four(1.3,1.1,2.3,1.8),'pads 1.3 x 1.1, pitch 2.3 and 1.8'),
    '8.000 9.999 400;10.000 15.999 100;16.000 19.999 80;20.000 23.999 60;24.000 54.000 40','33-TR','80=8.000 120=12.000 160=16.000 250=25.000','//5','100','50','50',(-20,70))
ecs('ecx1637','ECX-1637','Rev.2017',case('2016 ceramic, 4 pads',[2.,1.6,.55],1,four(.85,.75,1.35,1.05),'pads 0.85 x 0.75, pitch 1.35 and 1.05'),
    '16.000 23.999 100;24.000 25.999 80;26.000 39.999 60;40.000 80.000 50','37-TR','160=16.000 240=24.000 260=26.000 320=32.000','//5','100','50','50',(-20,70),load='8')
ecs('ECX-33Q','ECX-33Q','Rev.2023',case('3225 ceramic, 4 pads',[3.2,2.5,.8],1,four(1.3,1.1,2.3,1.8),'pads 1.3 x 1.1, pitch 2.3 and 1.8'),
    '8.000 9.999 500;10.000 15.999 100;16.000 19.999 80;20.000 23.999 60;24.000 54.000 40','33Q-DU-TR','80=8.000 120=12.000 160=16.000 200=20.000','//7','100','30','100',(-55,125))
ecs('csm7x','CSM-7X','Rev.2020',case('HC-49/US SMD',[11.35,4.8,4.3],1,two(5.5,2.,9.5),'pads 5.5 x 2.0, gap 4.0',size='maximum body'),
    '3.57 4.999 150 fundamental;5.000 5.999 80 fundamental;6.000 6.999 70 fundamental;7.000 8.999 60 fundamental;9.000 12.999 50 fundamental;13.000 19.999 40 fundamental;20.000 40.000 30 fundamental',
    '5PX-TR','80=8.000 120=12.000 160=16.000 200=20.000','//7','500','30','50',(-10,70),listed=False,pins=TWO)
ecs('hc-49usx','HC-49USX','Rev.2017',case('HC-49/US, radial, 4.88 mm pitch',[11.35,4.65,3.5],1,None,'Leaded part: the sheet gives leads of 0.43 mm at 4.88 mm pitch, no pads.','maximum body, height without leads'),
    '3.570 3.999 200 fundamental;4.000 4.999 150 fundamental;5.000 5.999 120 fundamental;6.000 6.999 100 fundamental;7.000 8.999 80 fundamental;9.000 12.999 60 fundamental;13.000 19.999 40 fundamental;20.000 30.000 30 fundamental',
    '4X','040=4.000 080=8.000 120=12.000 160=16.000','//7','500','30','50',(-10,70),pins=TWO,notes=['The leads carry no numbers in the sheet; the crystal is symmetrical.'])
ECSFORK = 'frequency_tolerance_ppm|1|±//20|1|25 C\ntemperature_min_C|1|-40//|1|operating\ntemperature_max_C|1|//85|1|operating\n'
fork('ecs/ecx-31b','ECS Inc.','ECS ECX-31B','Rev.2022','ECX-31B',ECSFORK+'drive_level_uW|1|/0.1/1.0|1|\nesr_ohm|1|//70|1000|\nshunt_capacitance_pF|1|/1.05/|1|\n'
     'tempco_ppm_C2|1|-0.040/-0.034/-0.028|1|the sheet prints -0.028 under Min and -0.040 under Max|~\nturnover_C|1|20/25/30|1|',
     case('3215 ceramic, 2 pads',[3.2,1.5,.9],1,two(1.1,1.9,2.5),'pads 1.1 x 1.9, gap 1.4'),1,
     {'ECS-.327-12.5-34B-TR':('12.5',),'ECS-.327-9-34B-TR':('9',),'ECS-.327-7-34B-TR':('7',),'ECS-.327-6-34B-TR':('6',)})
fork('ecs/ECX-12R','ECS Inc.','ECS ECX-12R','Rev.2018','ECX-12R',ECSFORK+'drive_level_uW|1|//1.0|1|\nesr_ohm|1|//70|1000|\nshunt_capacitance_pF|1|/1.3/|1|\ntempco_ppm_C2|1|-0.036/-0.033/-0.03|1|\nturnover_C|1|20/25/30|1|',
     case('2012 ceramic, 2 pads',[2.,1.2,.6],1,two(.8,1.3,1.4),'pads 0.8 x 1.3, pitch 1.4'),1,
     {'ECS-.327-12.5-12R-TR':('12.5',),'ECS-.327-9-12R-TR':('9',),'ECS-.327-7-12R-TR':('7',),'ECS-.327-6-12R-TR':('6',)})
fork('ecs/ecx-306x','ECS Inc.','ECS ECX-306X','Rev.2020','ECX-306X',ECSFORK+'drive_level_uW|1|//1.0|1|\nesr_ohm|1|//50|1000|\nshunt_capacitance_pF|1|/1.35/|1|\ntempco_ppm_C2|1|-0.040/-0.034/-0.028|1|\nturnover_C|1|20/25/30|1|',
     case('8038 moulded, 4 leads',[8.,3.8,2.5],1,four(1.3,1.9,5.5,3.2),'pads 1.3 x 1.9, gaps 4.2 and 1.3',size='maximum body'),1,
     {'ECS-.327-12.5-17X-TR':('12.5',),'ECS-.327-9-17X-TR':('9',),'ECS-.327-7-17X-TR':('7',),'ECS-.327-6-17X-TR':('6',)},pins='1=XTAL1 2=NC 3=NC 4=XTAL2',
     notes=['Pins 2 and 3 are joined inside the case and lead nowhere, so the drawing.'])


# --- Micro Crystal: the only maker here that prints C1 beside C0. The ordering code is a line of values; distributors join it with dashes
def micro(file,name,revision,pkg,facts,loads,**k):
    typ,most,c1,c0,drive = facts.split()
    fork('microcrystal/'+file,'Micro Crystal',f'Micro Crystal {name}','Version '+revision,name,f'esr_ohm|1|/{typ}/{most}|1000|\nmotional_capacitance_fF|1|/{c1}/|1|\nshunt_capacitance_pF|1|/{c0}/|1|\n'
         f'drive_level_uW|1|//{drive}|1|\nfrequency_tolerance_ppm|1|±//20|1|25 C\ntempco_ppm_C2|1|/-0.035/|1|+-10 %\nturnover_C|1|/25/|1|+-5 C\ntemperature_min_C|2|-40//|1|operating, TA\n'
         'temperature_max_C|2|//85|1|operating, TA',pkg,1,{f'{name}-32.768KHZ-{c}PF-20PPM-TA-QC':(f'{float(c):.1f}',) for c in loads.split()},gaps={},**k)


LEADS = dict(pins='1=XTAL1 2=XTAL2 3=NC',notes=['The leads carry no numbers in the sheet: 1 and 2 are the leads, 3 is the pad under the metal can.'])
def can(length,width,x,lead,wide,at,y):
    return [[1,at,y,lead,wide],[2,at,-y,lead,wide],[3,x,0,length,width]]
micro('cm7v','CM7V-T1A','8.0/10.2016',case('3215 ceramic, 2 pads',[3.2,1.5,.65],1,two(1.,1.8,2.5),'pads 1.0 x 1.8, gap 1.5'),'50 70 3.7 1.2 1.0','12.5 9 7 6')
micro('cm8v','CM8V-T1A','8.2/11.2025',case('2012 ceramic, 2 pads',[2.,1.2,.6],1,two(.8,1.5,1.5),'pads 0.8 x 1.5, gap 0.7'),'55 70 4.7 1.2 0.5','12.5 9 7 4')
micro('cc7v','CC7V-T1A','8.1/03.2021',case('3215 ceramic, 2 pads',[3.2,1.5,.9],1,two(1.,1.8,2.5),'pads 1.0 x 1.8, gap 1.5'),'50 70 3.7 1.2 1.0','12.5 9 7')
micro('CM9V-T1A','CM9V-T1A','8.3/06.2025',case('1610 ceramic, 2 pads',[1.6,1.,.5],1,two(.6,1.2,1.2),'pads 0.6 x 1.2, gap 0.6'),'65 80 6.2 1.4 0.5','12.5 9 7')
micro('MS1V-T1K','MS1V-T1K','8.2/04.2022',case('Metal can 2.0 x 6.1 mm, formed leads',[6.1,2.,2.08],1,can(2.5,3.,-2.9,1.6,1.,3.35,1.3),'can 2.5 x 3.0, leads 1.6 x 1.0, gaps 4.2 and 1.6'),'45 60 2.25 0.9 1.0','12.5 9 7',**LEADS)
micro('MS3V-T1R','MS3V-T1R','8.3/04.2022',case('Metal can 1.4 x 5.2 mm, formed leads',[5.2,1.4,1.48],1,can(2.4,1.5,-2.45,1.1,.6,3.1,.45),'can 2.4 x 1.5, leads 1.1 x 0.6, gaps 3.8 and 0.3'),'50 65 2.25 0.9 1.0','12.5 9 7',**LEADS)

fork('lcsc/C32346','Epson','Epson FC-135','FC-135 32.768000 kHz','Q13FC13500004xx','esr_ohm|1|//70|1000|\nmotional_capacitance_fF|1|/3.4/|1|\nshunt_capacitance_pF|1|/1/|1|\ndrive_level_uW|1|/0.1/0.5|1|\n'
     'frequency_tolerance_ppm|1|±//20.0|1|25 C, 0.1 uW\ntempco_ppm_C2|1|-0.04//|1|the sheet prints it as the largest magnitude, under Max\nturnover_C|1|20/25/30|1|\ntemperature_min_C|1|-40//|1|operating\ntemperature_max_C|1|//85|1|operating',
     case('3215 ceramic, 2 pads',[3.2,1.5,.9],1,two(1.,1.8,2.5),'pads 1.0 x 1.8, pitch 2.5'),1,{'Q13FC13500004':('12.5',)},gaps={},undated=True)


def fox(parts):
    """FC3BA, tolerance C 30 ppm, stability C 30 ppm, load E 10 pF, range M -40 to 85 C, frequency in MHz, T3 reel."""
    bands = '8.000 9.999999 500 fundamental;10.000 11.999999 150 fundamental;12.000 15.999999 80 fundamental;16.000 19.999999 60 fundamental;20.000 24.999999 50 fundamental;25.000 53.999999 40 fundamental'
    out = {f'FC3BACCEM{f}-T3':(f'{f} MHz, 10 pF',[esr(bands,float(f),1)],
           dict(calc=dict(frequency_Hz=(dict(typ=round(float(f)*1e6)),'the frequency in the part number, in MHz','p. 2 part identification')))) for f in parts.split()}
    sheet('fox/c3ba','Fox Electronics','Fox FC3BA','07/21/2020','FC3BA','shunt_capacitance_pF|1|//3|1|\ndrive_level_uW|1|//100|1|\nload_capacitance_pF|2|/10/|1|code E\nfrequency_tolerance_ppm|2|±//30|1|25 C, code C\n'
          'frequency_stability_ppm|2|±//30|1|against 25 C, code C\ntemperature_min_C|2|-40//|1|operating, code M\ntemperature_max_C|2|//85|1|operating, code M',
          case('3225 ceramic, 4 pads',[3.2,2.5,.8],1,four(1.3,1.3,2.1,1.7),'pads 1.3 x 1.3, gaps 0.80 and 0.40'),out,FOUR,dict(motional_capacitance_fF=NOC1))
fox('8.0 12.0 16.0 25.0')


# --- YXC: the sheets are images of a page for the series; the frequency, load and tolerance of a part number stand on the distributor's page
def yxc(series,pkg,page,parts,pins=FOUR,**k):
    """A part: product number, MHz, pF, tolerance, stability, temperatures, ohm as the product page prints them, ohm of the sheet's band."""
    for mpn,line in parts.items():
        c,mhz,pf,tol,stab,lo,hi,ohm,band = line.split()
        P = dict(frequency_Hz=('Frequency',mhz+'MHz',dict(typ=round(float(mhz)*1e6)),''),load_capacitance_pF=('Load Capacitance',pf+'pF',dict(typ=float(pf)),''),
                 frequency_tolerance_ppm=('Normal temperature Frequency Tolerance',f'±{tol}ppm',dict(min=-float(tol),max=float(tol)),'25 C'),frequency_stability_ppm=('Frequency Stability',f'±{stab}ppm',dict(min=-float(stab),max=float(stab)),'over the operating range'),
                 temperature_min_C=('Operating Temperature',f'{lo}℃~+{hi}℃',dict(min=float(lo)),'operating'),temperature_max_C=('Operating Temperature',f'{lo}℃~+{hi}℃',dict(max=float(hi)),'operating'),esr_ohm=('Equivalent Series Resistance(ESR)',ohm+'Ω',dict(max=float(ohm)),'the sheet gives '+band.replace('_',' ')))
        seen = {k:(v,cond,'p. 1 specifications') for k,(v,cond) in page.items()}
        sheet('lcsc/'+c,'YXC',f'YXC {series}','undated','', '',pkg,{mpn:(f'{mhz} MHz, {pf} pF, series {series}',[],dict(web=dict(file=f'lcsc/{c}.html',params=P),seen=seen))},pins,dict(motional_capacitance_fF=NOC1),image=True,**k)


yxc('YSX321SL',case('3225 ceramic, 4 pads',[3.2,2.5,.8],1,four(1.4,1.2,2.2,1.7),'pads 1.4 x 1.2, gaps 0.8 and 0.5'),
    dict(shunt_capacitance_pF=(dict(max=3.),''),drive_level_uW=(dict(typ=100.,max=200.),'')),
    {'X322512MSB4SI':'C9002 12 20 10 20 -40 85 80 80_ohm_from_12_to_15_MHz',
     'X322516MLB4SI':'C13738 16 9 10 20 -40 85 50 50_ohm_from_16_to_31_MHz','X322525MOB4SI':'C9006 25 12 10 20 -40 85 50 50_ohm_from_16_to_31_MHz'})


sheet('lcsc/C1985843','NDK','NDK NX3225SA','2008E_NX3225SA_e','STD-CSR-6','load_capacitance_pF|1|/8/|1|STD-CSR-6\ndrive_level_uW|1|/10/200|1|\nfrequency_tolerance_ppm|1|±//15|1|25 C\nfrequency_stability_ppm|1|±//25|1|over the operating range against 25 C\n'
      'temperature_min_C|1|-40//|1|operating\ntemperature_max_C|1|//85|1|operating',case('3225 ceramic, 4 pads',[3.2,2.5,.6],1,four(1.4,1.2,2.2,1.6),'pads 1.4 x 1.2, pitch 2.2 and 1.6'),
      {f'NX3225SA-{f}.000MHz-STD-CSR-6':(f'{f} MHz, 8 pF',[esr('12 12.999 100 fundamental;13 19.999 80 fundamental;20 64 50 fundamental',float(f),1)],
       dict(calc=dict(frequency_Hz=(dict(typ=f*1e6),'the frequency named in the order','p. 1 specifications')))) for f in (12,16,24,26)},
      FOUR,dict(motional_capacitance_fF=NOC1,shunt_capacitance_pF='The sheet prints no shunt capacitance.'))


# --- Murata resonators: the tolerance is that of the oscillation frequency in the circuit of the sheet
def murata(file,mpn,family,revision,mhz,tol,stab,cap,ohm,pkg,swapped,**k):
    R['lcsc/'+file] = dict(maker='Murata',family=family,revision=revision,summary='ceramic resonator, {what}',pkg=pkg,rows=f'frequency_Hz|2|/{mhz}/|1000000|\nfrequency_tolerance_pct|2|±//{tol}|1|25 C, pin 1 at the input of the oscillator and 3 at its output; {swapped} % with the two exchanged\n'
        f'frequency_stability_pct|2|±//{stab}|1|-40 to 85 C against 25 C\nload_capacitance_pF|2|/{cap}/|1|each of the two inside, +-20 %, 1 MHz\nesr_ohm|2|//{ohm}|1|\ntemperature_min_C|1|-40//|1|operating\ntemperature_max_C|1|//85|1|operating',
        parts={mpn:dict(pins='1=XTAL1 2=GND 3=XTAL2',what=f'{float(mhz):g} MHz, two capacitors of {cap} pF inside',**k)})


def three(width,length,pitch):
    return [[n,(n-2)*pitch,0,width,length] for n in (1,2,3)]


murata('C341521','CSTNE16M0V530000R0','Murata CSTNE_V','JGC42-8830A','16.000','0.50','0.30','15','40',case('3213 ceramic, 3 pads',[3.2,1.3,1.],3,three(.4,1.9,1.2),'pads 0.4 x 1.9, pitch 1.2'),'0.60',
       notes=['The sheet allows at most 6 V DC and 15 V peak to peak, and an ageing of +-0.20 % after 1000 h at 85 C.'],gaps=dict(shunt_capacitance_pF='The sheet prints no shunt capacitance, only the two built-in capacitors.'))

# The catalogue covers all sizes: the part number carries the frequency and the load (last digit but the packing), the tables the rest by type and frequency
def catalogue(series,stab,ageing,pkg,parts,varies=''):
    """A part: product number, MHz, pF, ohm at most, then ohm, mH, pF, pF of the equivalent circuit."""
    for line in parts.strip().splitlines():
        mpn,mhz,cap,ohm,r1,l1,c1,c0 = line.split()
        says = 'standard value of the equivalent circuit, not a limit'
        R[f'lcsc/C32180#{mpn}'] = dict(maker='Murata',family=f'Murata {series}',revision='P17E',summary='ceramic resonator, {what}',pkg=pkg,
            rows=f'frequency_tolerance_pct|16|±//0.5|1|25 C, connected in the direction printed: 1 at the input of the inverter, 3 at its output\nfrequency_stability_pct|16|±//{stab}|1|-20 to 80 C{varies}\n'
                 f'esr_ohm|16|//{ohm}|1|the limit of the band the frequency lies in; {r1} is the standard value (p. 31)\n'
                 f'motional_inductance_mH|31|/{l1}/|1|{says}\nmotional_capacitance_fF|31|/{c1}/|1000|{says}\nshunt_capacitance_pF|31|/{c0}/|1|{says}',
            parts={mpn+'-R0':dict(pins='1=XTAL1 2=GND 3=XTAL2',what=f'{float(mhz):g} MHz, two capacitors of {cap} pF inside',
                calc=dict(frequency_Hz=(dict(typ=round(float(mhz)*1e6)),'the frequency in the part number, in MHz','p. 6 part numbering'),
                          load_capacitance_pF=(dict(typ=float(cap)),'each of the two inside, from the digit of the part number','p. 6 part numbering')),
                notes=[f'The catalogue gives an ageing of +-{ageing} % (p. 16) and warns that the figures may not hold when the part is connected the other way round.'],
                gaps=dict(temperature_min_C='The catalogue prints no operating range, only the -20 to 80 C over which the stability is stated.',
                          temperature_max_C='The catalogue prints no operating range, only the -20 to 80 C over which the stability is stated.',
                          drive_level_uW='The catalogue prints no drive level.'))})


NOMINAL = 'nominal body, the sheet prints no tolerance'
catalogue('CSTCC_G','0.3','0.3',case('7230 ceramic, 3 pads',[7.2,3.,1.8],7,[[1,-2.5,0,1.2,3.8],[2,0,0,1.4,3.8],[3,2.5,0,1.2,3.8]],'pads 1.2, 1.4 and 1.2 x 3.8 (to 4.4), pitch 2.5',NOMINAL),
          'CSTCC2M00G53 2.00 15 80 16.1 1.8473 3.8235 17.3264','; the catalogue says that it varies with the frequency and the capacitors inside')
catalogue('CSTCR_G','0.2','0.1',case('4520 ceramic, 3 pads',[4.5,2.,1.2],7,three(.8,2.6,1.5),'pads 0.8 x 2.6 with a waist of 0.4, pitch 1.5',NOMINAL),"""
CSTCR4M00G53 4.00 15 60 16.0 0.8445 2.0176 15.5455
CSTCR6M00G53 6.00 15 50 11.9 0.3899 1.9396 14.9946""")
catalogue('CSTCE_G','0.2','0.1',case('3213 ceramic, 3 pads',[3.2,1.3,.8],7,three(.4,1.9,1.2),'pads 0.4 x 1.9 (to 2.1), pitch 1.2',NOMINAL),"""
CSTCE8M00G52 8.00 10 40 7.5 0.2621 1.6201 13.4902
CSTCE10M0G52 10.0 10 40 7.2 0.1674 1.6477 13.4755
CSTCE12M0G52 12.0 10 30 5.8 0.1175 1.6023 13.1239""")
catalogue('CSTCE_V','0.3','0.3',case('3213 ceramic, 3 pads',[3.2,1.3,1.],7,three(.3,1.6,.95),'pads 0.3 x 1.6, pitch 0.95',NOMINAL),"""
CSTCE16M0V53 16.0 15 40 10.4 0.1084 0.9563 7.7184
CSTCE20M0V53 20.0 15 40 11.0 0.0791 0.8366 6.7052""")

if __name__=='__main__':
    sys.exit(rowgen.main('crystal',F,__doc__) or rowgen.main('resonator',R,__doc__))
