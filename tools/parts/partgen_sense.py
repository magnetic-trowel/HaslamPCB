# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of current-sense resistors (class sense_resistor).

    partgen_sense.py CACHE MPN... | all [--show]          rowgen.py describes the entries

The resistance is not in a table of the sheet: it is the value code of the part number, checked against the range that the sheet offers.
A line of a sheet here is  name|page|min/typ/max|condition ; an empty condition is the usual one of that fact (COND).
"""
import re
import sys

import rowgen

F = {}
COND = {'resistance_tolerance_pct':'at 25 C','pd_W':'continuous, at power_at_C and below','power_zero_C':'the derating line reaches no power',
        'temperature_min_C':'operating','temperature_max_C':'operating'}
A,T = 'ambient, full power up to here','terminal, full power up to here'
ESL = 'The sheet gives no inductance.'
EMF = 'The sheet gives no thermal EMF.'
ZERO = 'The sheet is a series overview without a derating curve.'
NOLAND = 'The sheet gives no land pattern.'
TOP = 'Top view, y down, origin at the pattern centre.'


def table(text):
    out = []
    for l in filter(None,text.split('\n')):
        name,page,values,*cond = l.split('|')
        cond = cond[0] if cond else ''
        out.append('|'.join([name,page,values,'1',{'A':A,'T':T}.get(cond,cond) or COND.get(name,'')]))
    return '\n'.join(out)


def two(length,width,gap):
    """Lands of a two-terminal chip: the pads' length along the part, their width across it, the gap between them."""
    x = round((gap+length)/2,4)
    return [[1,-x,0,length,width],[2,x,0,length,width]]


def case(size,body,page,pads=None,why=NOLAND,note=''):
    """Pads: length, width and gap as printed; body nominal with the maximum height."""
    if not pads:
        return dict(name=size,body_mm=body,loc=f'p. {page} dimensions, body nominal, height maximum',nolands=why)
    return dict(name=size,body_mm=body,lands_mm=two(*map(float,pads.split())),numbers=pads,note=TOP+note,
                loc=f'p. {page} recommended solder pads, length, width and gap {pads} mm. Body nominal, height maximum')


def bare(size,page):
    return dict(name=size,loc=f'p. {page} size column',nolands=NOLAND)


def sheet(file,maker,family,revision,summary,text,code,parts,**k):
    """code: where the part number is explained; a part: (milliohm, rows, package) or with a dict of anything else."""
    gaps = {'esl_nH':ESL,'emf_uV_C':EMF,**k.pop('gaps',{})}
    F[file] = dict(maker=maker,family=family,revision=revision,summary=summary+', {what}',rows=table(text),gaps=gaps,parts={},**k)
    for mpn,(r,rows,pkg,*more) in parts.items():
        more = more[0] if more else {}
        F[file]['parts'][mpn] = dict(dict(pins='1 2',rows=table(rows),pkg=pkg,what=f'{r:g} mohm',printed=re.match(r'(WSL[PF]?\d{4}|(PMR|LTR|PSR|GMR)\d+|[^-]+)',mpn)[0],
            calc={'resistance_mohm':(dict(typ=r),'nominal at 25 C, the value code of the part number',code)}),**more)


# --- Vishay
RANGE = 'the sheet states a range for the whole series'
WSL = """resistance_tolerance_pct|1|±//1.0
esl_nH|1|0.5//5|the sheet states a range for the whole series
emf_uV_C|1|//3
power_at_C|3|//70|A
power_zero_C|3|//170
temperature_min_C|2|-65//
temperature_max_C|2|//170"""
W12,W25 = [3.2,1.6,.889],[6.35,3.18,.889]
TC = 'component, including the terminals, -55 to 155 C'
sheet('lcsc/C844904','Vishay','Vishay Dale WSL, Power Metal Strip resistors','22-Feb-2021','current-sense resistor, welded metal strip',WSL,'p. 1 global part number information',
 {'WSL2512R1000FEA':(100,f'pd_W|1|//1.0\ntempco_ppm_C|2|±//75|{TC}',case('2512',W25,2,'1.65 3.68 4.06')),
  'WSL2512R0200FEA':(20,f'pd_W|1|//1.0\ntempco_ppm_C|2|±//75|{TC}',case('2512',W25,2,'1.65 3.68 4.06')),
  'WSL20105L000FEA':(5,f'pd_W|1|//0.5\ntempco_ppm_C|2|±//110|{TC}',case('2010',[5.08,2.54,.889],2,'2.36 3.05 1.40')),
  'WSL1206R1800FEA':(180,f'pd_W|1|//0.25\ntempco_ppm_C|2|±//75|{TC}',case('1206',W12,2,'1.65 1.93 1.80'))})
sheet('lcsc/C844496','Vishay','Vishay Dale WSLP, Power Metal Strip resistors of high power','09-Aug-2022','current-sense resistor, welded metal strip',WSL,'p. 1 global part number information',
 {'WSLP0805R0200FEA':(20,f'pd_W|1|//0.5\ntempco_ppm_C|2|±//75|{TC}',case('0805',[2.03,1.27,.533],2,'1.02 1.27 0.50')),
  'WSLP12061L000FEA':(1,f'pd_W|1|//1.0\ntempco_ppm_C|2|±//275|{TC}',case('1206',W12,2,'2.18 1.93 0.74')),
  'WSLP25125L000FEA':(5,f'pd_W|1|//3.0\ntempco_ppm_C|2|±//110|{TC}',case('2512',W25,2,'2.11 3.68 3.18')),
  'WSLP2512R0100FEA':(10,f'pd_W|1|//3.0\ntempco_ppm_C|2|±//75|{TC}',case('2512',W25,2,'1.65 3.68 4.06'))})
WF = 'component, including the terminals, -55 to 150 C'
sheet('lcsc/C2093674','Vishay','Vishay Dale WSLF, Power Metal Strip resistors of low value','30-Jun-2020','current-sense resistor, bare welded metal strip',"""resistance_tolerance_pct|1|±//1.0
esl_nH|1|//2
emf_uV_C|1|//3
power_at_C|3|//70|A
power_zero_C|3|//170
temperature_min_C|2|-65//
temperature_max_C|2|//170""",'p. 1 global part number information',
 {'WSLF2512L5000FEA':(.5,f'pd_W|1|//6.0\ntempco_ppm_C|2|±//200|{WF}\nthermal_resistance_K_W|2|/6.7/|element to terminal',case('2512',[6.35,3.02,1.22],2,'1.80 3.40 3.40')),
  'WSLF25121L000FEA':(1,f'pd_W|1|//5.0\ntempco_ppm_C|2|±//170|{WF}\nthermal_resistance_K_W|2|/12.1/|element to terminal',case('2512',[6.35,3.02,.81],2,'1.80 3.40 3.40'))},
 notes=['The sheet also rates the part by its terminal temperature, 3.0 W at 100 C (p. 1). The full power needs a board that takes the heat away (p. 2 note).',
        'Height: the standoff H with its upper limit and the thickness of the element (D1), which the sheet gives without a tolerance.'])
# --- Bourns
CRF = """resistance_tolerance_pct|1|±//1
tempco_ppm_C|1|±//50
esl_nH|1|//5
power_at_C|1|//70|A
power_zero_C|1|//170
temperature_min_C|1|-55//
temperature_max_C|1|//170"""
sheet('bourns/cra','Bourns','Bourns CRA2512, metal alloy sense resistors','REV. 07/26','current-sense resistor, metal alloy chip',CRF+'\nemf_uV_C|1|//40\npd_W|1|//3','p. 1 how to order',
 {f'CRA2512-FZ-R{r:03}ELF':(r,'pd_W|1|//3',case('2512',[6.4,3.2,1.1],1,'2.1 4.0 4.1')) for r in (10,20,100)})
sheet('bourns/crf','Bourns','Bourns CRF, metal alloy sense resistors','CRF Series - High Power Current Sense Chip Resistor','current-sense resistor, metal alloy chip',CRF,'p. 1 how to order',
 {'CRF0805-FZ-R010ELF':(10,'pd_W|1|//0.5\nemf_uV_C|1|//3',case('0805',[2,1.25,.8],3,'1.15 1.4 1.2')),
  'CRF1206-FZ-R005ELF':(5,'pd_W|1|//1\nemf_uV_C|1|//3',case('1206',[3.2,1.65,.8],3,'1.7 1.8 1.6')),
  'CRF2512-FZ-R001ELF':(1,'pd_W|1|//2\nemf_uV_C|1|//40',case('2512',[6.4,3.2,.8],3,'3.1 4.0 1.3'))},undated=True)
CSS = """resistance_tolerance_pct|1|±//1
power_at_C|3|//70|T
power_zero_C|3|//170
temperature_min_C|1|-55//
temperature_max_C|1|//170"""
sheet('bourns/css2h-2512','Bourns','Bourns CSS2H-2512, welded metal strip sense resistors','CSS2H-2512 Series Current Sense Resistor','current-sense resistor, bare welded metal strip',CSS,'p. 1 how to order',
 {f'CSS2H-2512{m}{c}F':(r,f'pd_W|1|//{p}\ntempco_ppm_C|1|±//{t}|including the copper terminals\nesl_nH|1|//{l}',case('2512',[6.35,3.05,h],2,'1.80 3.40 3.40'),{'printed':f'CSS2H-2512{m}{c}x'})
  for m,c,r,p,t,l,h in (('R-','L500',.5,6,100,2,1.21),('R-','1L00',1,5,75,2,.78),('K-','2L00',2,5,75,5,1.09),('K-','3L00',3,4,75,5,.81))},undated=True,
 gaps=dict(emf_uV_C='The sheet says "low thermal EMF" and gives no number.'))
# --- ROHM: series overviews without a drawing
R = """resistance_tolerance_pct|1|±//1
power_at_C|1|//{}|{}
temperature_min_C|1|-{}//
temperature_max_C|1|//{}"""
ROHM = dict(power_zero_C=ZERO)
sheet('rohm/pmr-e','ROHM','ROHM PMR, metal plate shunt resistors','2026.09 - Rev.002','current-sense resistor, metal plate chip','resistance_tolerance_pct|1|±//1','p. 2 composition of part number',
 {'PMR10EZPFV2L00':(2,'pd_W|1|//1\ntempco_ppm_C|1|±//100\n'+R.format(130,'T',65,155),bare('0805',1)),
  'PMR18EZPFV1L00':(1,'pd_W|1|//3\ntempco_ppm_C|1|±//100\n'+R.format(110,'T',65,155),bare('1206',1)),
  'PMR25HZPFV1L00':(1,'pd_W|1|//2\ntempco_ppm_C|1|±//75\n'+R.format(130,'T',65,175),bare('1210',1)),
  'PMR100HZPFV3L00':(3,'pd_W|1|//3\ntempco_ppm_C|1|±//100\n'+R.format(110,'T',65,175),bare('2512',1))},gaps=ROHM)
sheet('rohm/ltr-low-e','ROHM','ROHM LTR, thick film shunt resistors with long side terminals','2026.10 Rev.003','current-sense resistor, thick film chip with long side terminals','resistance_tolerance_pct|1|±//1','p. 1 composition of part number',
 {'LTR18EZPFSR047':(47,'pd_W|1|//1.5\ntempco_ppm_C|1|0//200\n'+R.format(70,'A',55,155),bare('0612',1)),
  'LTR50UZPFSR020':(20,'pd_W|1|//3\ntempco_ppm_C|1|0//200\n'+R.format(70,'A',55,155),bare('1020',1))},gaps=ROHM)
PSR = 'The sheet also rates the part at a higher terminal temperature: {} (p. 1).'
sheet('rohm/psr-e','ROHM','ROHM PSR, high power metal plate shunt resistors','2025.10 Rev.001','current-sense resistor, bare metal plate',R.format(75,'T',65,175),'p. 1 composition of part number',
 {'PSR100KTQFH1L00':(1,'pd_W|1|//8\ntempco_ppm_C|1|0//100',bare('2512',1),{'notes':[PSR.format('4 W at 140 C')]}),
  'PSR400ITQFF0L50':(.5,'pd_W|1|//10\ntempco_ppm_C|1|0//100',bare('3921',1),{'notes':[PSR.format('5 W at 130 C')]}),
  'PSR500HTQFF0L50':(.5,'pd_W|1|//10\ntempco_ppm_C|1|0//150',bare('5931',1),{'notes':[PSR.format('7 W at 120 C')]})},gaps=ROHM)
sheet('rohm/gmr-e','ROHM','ROHM GMR, high power metal plate shunt resistors on a heat spreader','2026.03 Rev.002','current-sense resistor, metal plate chip',R.format(70,'T',65,170),'p. 2 part number list',
 {'GMR100HJBFA10L0':(10,'pd_W|1|//7\ntempco_ppm_C|1|±//20|20 to 60 C',bare('2512',1),{'notes':[PSR.format('5 W at 110 C')]}),
  'GMR320HJAAFD5L00':(5,'pd_W|1|//10\ntempco_ppm_C|1|0//50|20 to 60 C',bare('2817',1),{'notes':[PSR.format('7 W at 110 C')]}),
  'GMR50HJBFA10L0':(10,'pd_W|1|//4\ntempco_ppm_C|1|±//25|20 to 60 C\npower_at_C|1|//90|T',bare('2010',1))},gaps=ROHM)
# --- KOA
sheet('koa/tlrh','KOA Speer','KOA TLRH, metal plate sense resistors','11/14/25','current-sense resistor, metal plate chip','resistance_tolerance_pct|2|±//1','p. 1 ordering information',
 {'TLRH2ATTD27L0F':(27,'pd_W|2|//0.50\ntempco_ppm_C|2|±//75|25 to 100 C\npower_at_C|2|//105|T\npower_zero_C|1|//155\ntemperature_min_C|2|-65//\ntemperature_max_C|2|//155\nthermal_resistance_K_W|2|/123/|hot spot to terminal, on the maker\'s board',
    case('0805',[2,1.25,.4],1)),
  'TLRH3AWTTE33L0F':(33,'pd_W|2|//2.0\ntempco_ppm_C|2|±//50|25 to 100 C\npower_at_C|2|//105|T\npower_zero_C|1|//170\ntemperature_min_C|2|-65//\ntemperature_max_C|2|//170',case('2512',[6.3,3.2,.7],1)),
  'TLRH3APTTE10L0F':(10,'pd_W|2|//5.0\ntempco_ppm_C|2|±//75|25 to 100 C\npower_at_C|2|//85|T\npower_zero_C|1|//170\ntemperature_min_C|2|-65//\ntemperature_max_C|2|//170',case('2512',[6.3,3.2,.7],1))})
for m in F['koa/tlrh']['parts']:
    F['koa/tlrh']['parts'][m]['printed'] = 'TLRH'
sheet('koa/ur73','KOA Speer','KOA UR73, thick film sense resistors','11/17/24','current-sense resistor, thick film chip',"""resistance_tolerance_pct|1|±//1
tempco_ppm_C|2|±//100
power_at_C|2|//70|A
power_zero_C|2|//125
temperature_min_C|2|-55//
temperature_max_C|2|//125""",'p. 1 ordering information',
 {'UR732BTTDR100F':(100,'pd_W|2|//0.5',case('1206',[3.2,1.6,.7],1),{'notes':['Rated terminal temperature: 85 C (p. 2). The sheet gives it priority over the ambient temperature.']}),
  'UR73D3ATTE33L0F':(33,'pd_W|2|//1',case('2512',[6.3,3.1,.7],1),{'notes':['Rated terminal temperature: 95 C (p. 2). The sheet gives it priority over the ambient temperature.']})})
for m in F['koa/ur73']['parts']:
    F['koa/ur73']['parts'][m]['printed'] = 'UR73'
# --- Susumu
SU = 'The sheet gives the inductance only in a figure over the frequency, for groups by the distance between the terminals.'
sheet('susumu/krl','Susumu','Susumu PRL and RL, sense resistors with long side terminals','Low resistance chip resistors','current-sense resistor, chip with long side terminals','resistance_tolerance_pct|1|±//1\npower_at_C|2|//70|A\npower_zero_C|2|//125\ntemperature_max_C|1|//125',
 'p. 1 part numbering system',
 {'PRL1632-R100-F-T5':(100,'pd_W|1|//1\ntempco_ppm_C|1|±//50\ntemperature_min_C|1|-40//',case('0612',[3.2,1.6,.6],1)),
  'PRL3264-R010-F-T5':(10,'pd_W|1|//2\ntempco_ppm_C|1|0//200\ntemperature_min_C|1|-40//',case('1225',[6.4,3.2,.6],1)),
  'RL3720WT-R002-F':(2,'pd_W|1|//1\ntempco_ppm_C|1|0//350\ntemperature_min_C|1|-55//',case('0815',[3.75,2,.7],1),{'printed':'RL3720W'})},undated=True,gaps=dict(esl_nH=SU))
# --- TA-I
sheet('lcsc/C160920','TA-I Technology','TA-I RL, alloy film sense resistors','2014/08/06','current-sense resistor, alloy film chip',"""resistance_tolerance_pct|2|±//1
tempco_ppm_C|2|±//200
power_at_C|3|//70|A
power_zero_C|3|//155
temperature_min_C|2|-55//
temperature_max_C|2|//155""",'p. 1 type designation',
 {'RL25FENR100':(100,'pd_W|2|//1',case('2512',[6.3,3.2,.65],2),{'printed':'RL25'}),
  'RL12FTNR200':(200,'',case('1206',[3.1,1.55,.65],2),{'printed':'RL12'})})
F['lcsc/C160920']['parts']['RL12FTNR200']['calc']['pd_W'] = (dict(max=.5),COND['pd_W'],'p. 2 electrical characteristics, printed as 1/2W')
sheet('lcsc/C163089','TA-I Technology','TA-I RLM, metal foil sense resistors','2017/12/21','current-sense resistor, metal alloy chip',"""resistance_tolerance_pct|2|±//1
tempco_ppm_C|2|±//50
power_at_C|3|//70|A
power_zero_C|3|//170
temperature_min_C|2|-55//
temperature_max_C|2|//170""",'p. 1 type designation',
 {'RLM10FTSMR010':(10,'',case('0805',[2,1.25,.8],1,why='The gap of the recommended pads for 3 to 20 mohm is cut off in the sheet ("1.").')),
  'RLM10FTSMR002':(2,'',case('0805',[2,1.25,.8],3,'1.15 1.4 0.7'))})
for m in F['lcsc/C163089']['parts'].values():
    m.update(printed='RLM10')
    m['calc']['pd_W'] = (dict(max=.5),COND['pd_W'],'p. 1 type designation, power code S, printed as 1/2W')
# --- PSA
sheet('lcsc/C464975','PSA (Prosperity Dielectrics)','PSA FMF, metal strip sense resistors','FMF-Rev.14.0.G20','current-sense resistor, molded metal strip',"""resistance_tolerance_pct|4|±//1
esl_nH|3|//1.0
power_at_C|4|//70|A
power_zero_C|4|//170
temperature_min_C|4|-55//
temperature_max_C|4|//170""",'p. 5 part number',
 {'FMF06FTHR005-LH':(5,'pd_W|4|//1\ntempco_ppm_C|4|±//70',case('1206',[3.1,1.65,.8],3),{'printed':'FMF06'}),
  'FMF25FPJR010-LH':(10,'pd_W|4|//2\ntempco_ppm_C|4|±//70',case('2512',[6.2,3.25,.8],3),{'printed':'FMF25'})})
# --- JIERR
sheet('lcsc/C49164950','JIERR','JIERR JER, metal alloy sense resistors','PATCH RESISTOR','current-sense resistor, metal alloy chip',"""resistance_tolerance_pct|1|±//1
tempco_ppm_C|2|±//50
power_at_C|3|//70|A
power_zero_C|3|//170
temperature_min_C|3|-55//
temperature_max_C|3|//170""",'p. 1 part number key',
 {'JER12061FR010':(10,'pd_W|2|//1',case('1206',[3.2,1.6,.8],5,'1.7 1.8 1.6'),{'printed':'JER1206'}),
  'JER25123FR010':(10,'pd_W|2|//3',case('2512',[6.4,3.2,1],5,'2.1 4.0 4.1'),{'printed':'JER'})},undated=True)
# --- Panasonic
sheet('panasonic/erj8','Panasonic','Panasonic ERJ, thick film low resistance chip resistors','29-Sep-23','current-sense resistor, thick film on both sides of the chip','resistance_tolerance_pct|2|±//1\npower_at_C|2|//70|A\ntemperature_min_C|2|-55//','p. 1 explanation of part numbers',
 {'ERJ8BWFR010V':(10,'pd_W|2|//1\ntempco_ppm_C|2|0//200\npower_zero_C|4|//155\ntemperature_max_C|2|//155',case('1206',[3.2,1.6,.75],5),{'printed':'ERJ8BW'}),
  'ERJ8CWFR010V':(10,'pd_W|2|//1\ntempco_ppm_C|2|±//75\npower_zero_C|4|//125\ntemperature_max_C|2|//125',case('1206',[3.2,1.6,.75],5),{'printed':'ERJ8CW'}),
  'ERJ6BWFR020V':(20,'pd_W|2|//0.5\ntempco_ppm_C|2|0//200\npower_zero_C|4|//155\ntemperature_max_C|2|//155',case('0805',[2,1.25,.75],5),{'printed':'ERJ6BW'})})
# --- Ohmite: four terminals
def lvk(size,body,d,e,f,g,note=''):
    x,y = round((f+g)/2,4),round((d+e)/2,4)
    return dict(name=size,body_mm=body,lands_mm=[[1,-x,-y,g,d],[2,x,-y,g,d],[3,x,y,g,d],[4,-x,y,g,d]],numbers=f'{d:.2f} {e:.2f} {f:.2f} {g:.2f}',
                loc=f'p. 2 land pattern: pads {g:g} x {d:g} mm, {f:g} apart along the long side of the part, {e:g} across. Body nominal, height maximum',note=TOP+' The sheet does not number the terminals: 1 to 4 run clockwise from the top left.'+note)


LVK = """power_at_C|1|//70|A
power_zero_C|1|//125
temperature_min_C|1|-40//
temperature_max_C|1|//125
resistance_tolerance_pct|1|±//1"""
sheet('lcsc/C2479080','Ohmite','Ohmite LVK, four-terminal sense resistors','rev 7/20-1','current-sense resistor, metal alloy chip with four terminals',LVK,'p. 3 ordering information',
 {'LVK12R012FER':(12,'pd_W|1|//0.5\ntempco_ppm_C|1|±//50',lvk('1206',[3.2,1.6,.65],1.1,.3,1.0,1.75),{'printed':'LVK12','pins':'SENSE1 SENSE2 FORCE2 FORCE1'}),
  'LVK24R020FER':(20,'pd_W|1|//1.0\ntempco_ppm_C|1|±//50',lvk('2412',[6.4,3.2,.65],1.9,.6,2.0,3.25),{'printed':'LVK24','pins':'SENSE1 SENSE2 FORCE2 FORCE1'}),
  'LVK25R005FER':(5,'pd_W|1|//2.0\ntempco_ppm_C|1|±//100',lvk('1224',[6.4,3.2,.7],1.4,2.2,1.0,3.3,' The current runs across the short side of this size, so the two force terminals share one half of the long side; either half may be used.'),
     {'pins':'FORCE1 SENSE1 SENSE2 FORCE2'})})


def fc(size,body,a,b,c,d,e):
    w,x,h = round((b-a)/2,4),round((a+b)/4,4),c+d+e
    s,f = round(-h/2+c/2,4),round(h/2-e/2,4)
    return dict(name=size,body_mm=body,lands_mm=[[1,-x,s,w,c],[2,x,s,w,c],[3,x,f,w,e],[4,-x,f,w,e]],numbers=f'{a:g} {b:g} {c:g} {d:g} {e:g}',
                loc=f'p. 2 land pattern: columns {a:g} apart and {b:g} mm over all, small pads {c:g} long, gap {d:g}, large pads {e:g} long. Body nominal, height maximum',
                note=TOP+' The sheet does not number the terminals: 1 and 2 are the small sensing pads, 3 and 4 the large current pads. The long side lies along y.')


sheet('lcsc/C2482547','Ohmite','Ohmite FC4L, four-terminal metal foil sense resistors','rev 8/19-1','current-sense resistor, metal foil chip with four terminals',"""resistance_tolerance_pct|1|±//1
tempco_ppm_C|1|±//50
power_at_C|1|//70|A
power_zero_C|2|//155
temperature_min_C|1|-55//
temperature_max_C|1|//155""",'p. 3 part number key',
 {'FC4L32R010FER':(10,'pd_W|1|//1',fc('0612',[3.2,1.6,.7],.4,2.7,.35,.3,2.7),{'printed':'FC4L32R010FER','pins':'SENSE1 SENSE2 FORCE2 FORCE1'}),
  'FC4L64R005FER':(5,'pd_W|1|//2',fc('1225',[6.4,3.2,.7],2.0,4.4,.7,.5,5.4),{'printed':'FC4L64R005FER','pins':'SENSE1 SENSE2 FORCE2 FORCE1'})})
# --- YAGEO
sheet('lcsc/C375691','YAGEO','YAGEO PA_E 2512, metal sense resistors','Jan. 31, 2018 V.10','current-sense resistor, metal strip chip',"""resistance_tolerance_pct|4|±//1
power_at_C|4|//70|A
power_zero_C|4|//170
temperature_min_C|4|-55//
temperature_max_C|4|//170""",'p. 2 ordering information',
 {'PA2512FKE7T0R01E':(10,'pd_W|4|//3\ntempco_ppm_C|4|±//50',case('2512',[6.35,3.18,.88],4)),
  'PA2512FKF070R003E':(3,'pd_W|4|//1\ntempco_ppm_C|4|±//100',case('2512',[6.35,3.18,.88],4))})
for m in F['lcsc/C375691']['parts'].values():
    m['printed'] = 'PA2512'
sheet('lcsc/C875861','YAGEO','YAGEO PT, thick film sense resistors','Dec. 04, 2023 V.3','current-sense resistor, thick film chip',"""resistance_tolerance_pct|2|±//1
power_at_C|6|//70|A
power_zero_C|6|//155
temperature_min_C|5|-55//
temperature_max_C|5|//155
tempco_ppm_C|5|±//100""",'p. 2 ordering information',
 {'PT2512FK-7W0R1L':(100,'pd_W|5|//2',case('2512',[6.35,3.2,.65],4),{'printed':'PT2512'}),
  'PT1206FR-7W0R1L':(100,'',case('1206',[3.1,1.6,.65],4),{'printed':'PT1206'})})
F['lcsc/C875861']['parts']['PT1206FR-7W0R1L']['calc']['pd_W'] = (dict(max=.5),COND['pd_W'],'p. 5 electrical characteristics, printed as 1/2 W')
sheet('lcsc/C326592','YAGEO','YAGEO RL, thick film low ohmic resistors','Jun. 01, 2017 V.2','current-sense resistor, thick film chip',"""resistance_tolerance_pct|5|±//1
power_at_C|6|//70|A
power_zero_C|6|//155
temperature_min_C|5|-55//
temperature_max_C|5|//155""",'p. 2 ordering information',
 {'RL2512FK-070R01L':(10,'pd_W|5|//1\ntempco_ppm_C|5|±//1,500',case('2512',[6.35,3.2,.65],4),{'printed':'RL2512'}),
  'RL1206FR-070R1L':(100,'tempco_ppm_C|5|±//600',case('1206',[3.1,1.6,.65],4),{'printed':'RL1206'})})
F['lcsc/C326592']['parts']['RL1206FR-070R1L']['calc']['pd_W'] = (dict(max=.25),COND['pd_W'],'p. 5 electrical characteristics, printed as 1/4W')
# --- Milliohm
sheet('lcsc/C500739','Milliohm','Milliohm LR2512D, encapsulated alloy sense resistors','HoS20260612-63','current-sense resistor, molded metal alloy',"""resistance_tolerance_pct|3|±//1
pd_W|3|//3
tempco_ppm_C|3|±//25
power_at_C|4|//70|A
power_zero_C|4|//170
temperature_min_C|3|-55//
temperature_max_C|3|//170""",'p. 3 selection example',{'LR2512D-3W-5mR-1%':(5,'pd_W|3|//3',case('2512',[6.4,3.2,1],4,'2.1 4.0 4.1'))})
sheet('lcsc/C2904230','Milliohm','Milliohm HoJLR2512, encapsulated alloy sense resistors','2020-04-13','current-sense resistor, molded metal alloy',"""resistance_tolerance_pct|1|±//1
pd_W|2|//3
tempco_ppm_C|2|±//50
power_at_C|2|//70|A
power_zero_C|2|//170
temperature_min_C|2|-50//
temperature_max_C|2|//170""",'p. 1 product number',{'HoJLR2512-3W-100mR-1%':(100,'pd_W|2|//3',case('2512',[6.4,3.2,.9],3,'2.1 4.0 4.1'))})
sheet('lcsc/C500725','Milliohm','Milliohm HoLR2512, encapsulated alloy sense resistors','2019-04-13','current-sense resistor, molded metal alloy',"""resistance_tolerance_pct|1|±//1
pd_W|2|//2
tempco_ppm_C|2|±//75
power_at_C|2|//70|A
power_zero_C|2|//170
temperature_min_C|2|-55//
temperature_max_C|2|//170""",'p. 1 product number',{'HoLR2512-2W-10mR-1%-75ppm':(10,'pd_W|2|//2',case('2512',[6.4,3.2,.9],3,'2.1 4 4.1'))})
# --- Stackpole
sheet('lcsc/C2479049','Stackpole','Stackpole CSNL, metal plate sense resistors','10/22/2020','current-sense resistor, metal plate chip',"""resistance_tolerance_pct|1|±//1
tempco_ppm_C|1|±//50
power_zero_C|2|//170
temperature_min_C|2|-55//
temperature_max_C|2|//170""",'p. 4 how to order',
 {'CSNL2512FT2L00':(2,'pd_W|1|//2\npower_at_C|1|//70|A',case('2512',[6.35,3.18,.55],3,'1.63 3.40 3.54'),{'printed':'CSNL2512'}),
  'CSNL1206FT10L0':(10,'pd_W|1|//1\npower_at_C|1|//80|A',case('1206',[3.2,1.6,.9],3,'1.60 2.18 1.00'),{'printed':'CSNL1206'})})
sheet('lcsc/C346863','Stackpole','Stackpole CSM, molded metal plate sense resistors','06/28/2018','current-sense resistor, molded metal plate',"""resistance_tolerance_pct|1|±//1
esl_nH|1|//5|the sheet says typical, below this
tempco_ppm_C|1|±//75|25 to 125 C
pd_W|1|//3
power_at_C|1|//70|A
power_zero_C|1|//170
temperature_min_C|1|-55//
temperature_max_C|1|//170""",'p. 3 how to order',
 {'CSM2512FT1L00':(1,'pd_W|1|//3',case('2512',[6.4,3.2,.9],2,None,'The recommended pads are one set for all values, with a gap of 4.10 mm; the terminals of the values up to 4 mohm leave 2.40 mm.'),{'printed':'CSM2512'}),
  'CSM2512FT10L0':(10,'pd_W|1|//3',case('2512',[6.4,3.2,.9],2,'2.10 4.00 4.10'),{'printed':'CSM2512'})})
sheet('lcsc/C2545952','Stackpole','Stackpole CSR and CSRN, thick film sense resistors','03/23/2020','current-sense resistor, thick film chip',"""resistance_tolerance_pct|1|±//1
esl_nH|1|//0.2|the sheet says typical, below this
tempco_ppm_C|1|±//200
pd_W|1|//2
power_at_C|4|//70|A
power_zero_C|4|//155
temperature_min_C|4|-55//
temperature_max_C|4|//155""",'p. 9 how to order',
 {'CSRN2512FTR200':(200,'pd_W|1|//2',case('2512',[6.35,3.15,.7],5,'1.60 3.20 4.90'),{'printed':'CSRN2512'})})

if __name__=='__main__':
    sys.exit(rowgen.main('sense_resistor',F,__doc__))
