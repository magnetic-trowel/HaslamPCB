# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class capacitor) for bulk capacitors from the ratings table of a series data sheet.

    python partgen_elcap.py CACHE_DIR SERIES [PART ...] [--out records/capacitor] [--list]

SERIES is a key of SHEETS: Panasonic FK, FT, FN (aluminium electrolytic cans), FR (radial leads), ZA, ZC, ZK, ZS (hybrid), SVPF, SVPK (OS-CON),
GX, JX (SP-Cap); Nichicon UCD, UUD, UWT, PCX, GYA; Rubycon ZLH; KYOCERA AVX TAJ. CACHE_DIR holds the sheet as <SERIES>.pdf, fetched beforehand; the
modification day of the file is its day of retrieval. Without PART every row of the table is written. The rows are read by pattern; a line
with a part number that the pattern does not match is printed, never skipped in silence. What the table does not print (sizes, endurance,
leakage formula, frequency factors) stands in SHEETS, read from the same sheet; `expect` lists the sentences it rests on, and the program
stops when the sheet no longer holds one of them. Needs pdftotext (poppler).
"""
import argparse
import datetime
import functools
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_murata import sig

PANA = 'https://industrial.panasonic.com/cdbs/www-data/pdf/'
VOLTS = {'0D':2.,'0E':2.5,'0G':4.,'0J':6.3,'1A':10.,'1C':16.,'1D':20.,'1E':25.,'1V':35.,'1H':50.,'1J':63.,'1K':80.,'2A':100.}
CAN = r'(?P<D>[\d.]+) +(?P<L>[\d.]+) +(?P<Lv>[\d.]+|[-–ー]) +\(?(?P<size>[A-Z]\d*)\)? +(?P<ripple>\d+)'
CHIP = r'(?P<D>7\.3) +(?P<L>4\.3) +(?P<H>1\.9) +(?P<ripple>\d+) +(?P<esr>[\d.]+) +○? *'
NICHI = r'(?P<cap>[\d.]+) +(?:▲ *)?(?P<D>[\d.]+) *× *(?P<L>[\d.]+) +(?P<tan>0\.\d+) +(?P<lc>[\d.]+) +'
# seat A x B and the tolerance of the height, (land gap a, length b, width c), by size code
SEAT = {'B':(4.3,.3,(1.,2.5,1.6)),'C':(5.3,.3,(1.5,2.8,1.6)),'D':(6.6,.3,(1.8,3.2,1.6)),'D8':(6.6,.3,(1.8,3.2,1.6)),'E':(8.3,.3,(2.2,4.,1.6)),'F':(8.3,.3,(3.1,4.,2.)),
        'G':(10.3,.3,(4.6,4.1,2.)),'H13':(13.5,.5,(3.9,6.2,2.)),'J16':(17.,.5,(6.,6.9,2.5)),'K16':(19.,.5,(6.,7.9,2.5)),'G12':(10.3,.3,None),'G16':(10.3,.3,None)}
FACTORS = (120,1000,10000,100000)


def panasonic(name,sheet,pages,pattern,**k):
    return dict(maker='Panasonic Industry',url=PANA+sheet,pages=pages,row=pattern,family=f'Panasonic {name}',date=r'(\d+-[A-Z][a-z]{2}-\d\d)',**k)


def under(points):
    """Function of the capacitance from [(largest capacitance, factors)]."""
    return lambda c:next(f for top,f in points if c<=top)


HYBRID = dict(tech='aluminium hybrid',kind='conductive polymer hybrid aluminium electrolytic can, surface mount',cv=.01,surge=1.25,esr_unit=1.,
              rule='I <= 0.01 CV, 2 minutes after reaching the rated voltage, 20 °C')
SHEETS = {
    'FK':panasonic('FK','RDE0000/ABA0000C1181.pdf',(3,4,5),CAN+r' +(?P<z>[\d.]+) +(?P<tan>0\.\d+) +(?P<pn>EE[EV]FK\S+) +(?P<alt>\S+)',tech='aluminium electrolytic',
                   kind='aluminium electrolytic can, surface mount, low impedance',temp=(-55,105),at=105,cv=.01,least=3.,rule='I <= 0.01 CV or 3 uA, whichever is greater, 2 minutes after reaching the rated voltage, 20 °C',
                   life=lambda r:5000 if r['D']>=12.5 or re.search(r'\dGP$',r['pn']) else 2000,life_cond='rated working voltage at 105 °C',factors=lambda c:(.75,.9,.95,1.),lands=True,ratio=lambda v:(2,3,4 if v<=16 else 3),
                   expect=['2000 hours at +105 °C','≥ ø12.5 and suffix “G” in ø8×10.2, ø10×10.2 are 5000 hours','I ≤ 0.01 CV or 3 (μA)','*3: Impedance (100 kHz / +20 °C)','*4: tan δ (120 Hz / +20 °C)','*2: Ripple current (100 kHz / +105 °C']),
    'FT':panasonic('FT','RDE0000/ABA0000C1240.pdf',(3,4),CAN+r' +(?P<esr>[\d.]+) +(?P<tan>0\.\d+) +(?P<pn>EEEFT\S+) +(?P<alt>\S+)',tech='aluminium electrolytic',
                   kind='aluminium electrolytic can, surface mount, low ESR',temp=(-55,105),at=105,cv=.01,rule='I <= 0.01 CV after 2 minutes',esr_unit=1e3,
                   life=lambda r:2000 if 'G' not in r['pn'][-4:] else 3000 if r['V']==6.3 else 5000,life_cond='rated working voltage at 105 °C',factors=under([(470,(.65,.85,.95,1.)),(2200,(.7,.9,.95,1.))]),lands=True,
                   expect=['2000 hours at +105 °C','(Suffix “G” in 6.3 V : 3000 hours, 10 V to 50 V : 5000 hours)','I ≤ 0.01 CV（μA）After 2 minutes','*3: ESR (100 kHz / +20 °C)','*4: tan δ (120 Hz / +20 °C)','*2: Ripple current (100 kHz / +105 °C']),
    'FN':panasonic('FN','RDE0000/RDE0000C1259.pdf',(3,4,5,6),CAN+r' +(?P<esr>[\d.]+) +(?P<tan>0\.\d+) +(?P<pn>EEEFN\S+) +(?P<alt>\S+)',tech='aluminium electrolytic',
                   kind='aluminium electrolytic can, surface mount, high capacitance',temp=(-55,105),at=105,cv=.01,least=3.,rule='I <= 0.01 CV or 3 uA, whichever is greater, 2 minutes after reaching the rated voltage, 20 °C',esr_unit=1e3,
                   life=lambda r:2000,life_cond='rated working voltage at 105 °C',factors=under([(470,(.65,.85,.95,1.)),(1800,(.7,.9,.95,1.))]),lands=True,ratio=lambda v:(2,3,4 if v<=16 else 3),
                   expect=['2000 hours at +105 °C','I ≤ 0.01 CV or 3 (μA)','*2: ESR (100 kHz / +20 °C)','*3: tan δ (120 Hz / +20 °C)','*1: Ripple current (100 kHz / +105 °C','10 to 470 0.65 0.85 0.95 1.00','560 to 1800 0.70 0.90 0.95 1.00']),
    'ZA':panasonic('ZA','RDD0000/ABA0000C1221.pdf',(2,),CAN+r' +(?P<esr>\d+) +(?P<tan>0\.\d+) +(?P<pn>EEHZA\S+) +(?P<alt>\S+)',temp=(-55,105),at=105,life=lambda r:10000,
                   life_cond='rated ripple current without exceeding the rated voltage at 105 °C',**HYBRID,expect=['+105 °C ± 2 °C, 10000 h, apply the rated ripple current','I ≤ 0.01 CV (μA), 2 minutes','Rated voltage × 1.25 (15 °C to 35 °C)','*1: Ripple current (100 kHz / +105 °C)','*2: ESR (100 kHz / +20 °C)','*3: tan δ (120 Hz / +20 °C)']),
    'ZC':panasonic('ZC','RDD0000/ABA0000C1234.pdf',(2,),CAN+r' +(?P<ripple2>\d+|[-–ー]) +(?P<esr>\d+) +(?P<tan>0\.\d+) +(?P<pn>EEHZC\S+) +(?P<alt>\S+)',temp=(-55,125),at=125,life=lambda r:4000,
                   life_cond='rated ripple current ("Endurance 1") without exceeding the rated voltage at 125 °C',second=(125,3000),**HYBRID,
                   expect=['+125 °C ± 2 °C, 4000 h, apply the rated ripple current','+125 °C ± 2 °C, 3000 h, apply the rated ripple current','I ≤ 0.01 CV (μA), 2 minutes','Rated voltage × 1.25 (15 °C to 35 °C)','*1: Ripple current (100 kHz / +125 °C)','*2: ESR (100 kHz / +20 °C)','*3: tan δ (120 Hz / +20 °C)']),
    'ZK':panasonic('ZK','RDD0000/ABA0000C1229.pdf',(2,),CAN+r' +(?P<esr>\d+) +(?P<tan>0\.\d+) +(?P<pn>EEHZK\S+) +(?P<alt>\S+)',temp=(-55,125),at=125,life=lambda r:4000,
                   life_cond='rated ripple current without exceeding the rated voltage at 125 °C',**HYBRID,expect=['+125 °C ± 2 °C, 4000 h, apply the rated ripple current','I ≤ 0.01 CV (μA), 2 minutes','Rated voltage × 1.25 (15 °C to 35 °C)','*1: Ripple current (100 kHz / +125 °C)','*2: ESR (100 kHz / +20 °C)','*3: tan δ (120 Hz / +20 °C)']),
    'ZS':panasonic('ZS','RDD0000/RDD0000C1244.pdf',(2,),CAN+r' +(?P<ripple2>\d+) +(?P<esr>\d+) +(?P<tan>0\.\d+) +(?P<pn>EEHZS\S+) +(?P<alt>\S+)',temp=(-55,135),at=125,life=lambda r:4000,
                   life_cond='rated ripple current ("Endurance 1") without exceeding the rated voltage at 125 °C',second=(135,4000),**HYBRID,
                   expect=['+125 °C ± 2 °C, 4000 h, apply the rated ripple current','+135 °C ± 2 °C, 4000 h, apply the rated ripple current','I ≤ 0.01 CV (μA), 2 minutes','Rated voltage × 1.25 (15 °C to 35 °C)','*1: Ripple current (100 kHz / +125 °C or +135 °C)','*2: ESR (100 kHz / +20 °C)','*3: tan δ (120 Hz / +20 °C)']),
    'SVPF':panasonic('SVPF (OS-CON)','AAB8000/AAB8000C177.pdf',(2,),r'(?P<D>[\d.]+) +(?P<L>[\d.]+) +(?:[A-F]\d+ +)?(?P<ripple>\d{4}) +(?P<esr>\d+) +(?P<tan>0\.\d+) +(?P<lc>\d+) +(?P<pn>\d+SVPF\d+MX?)',tech='aluminium polymer',
                     kind='conductive polymer aluminium solid can, surface mount',temp=(-55,105),at=105,esr_unit=1.,rule='after 2 minutes; voltage and temperature are not in the footnote',life=lambda r:5000,life_cond='rated voltage at 105 °C',
                     factors=lambda c:(.05,.3,.7,1.),seat={(5.,5.9):5.3,(6.3,5.9):6.6,(8.,6.9):8.3,(8.,10.):8.3,(8.,11.9):8.3,(10.,10.):10.3,(10.,12.6):10.3},
                     expect=['+105 ℃ 5000 h, rated voltage applied','*1: Ripple current (100 kHz / +105 ℃)','*2: ESR (100 kHz to 300 kHz / +20 ℃)','*3: tan δ (120 Hz / +20 ℃)','*4: After 2 minutes']),
    'SVPK':panasonic('SVPK (OS-CON)','AAB8000/AAB8000C226.pdf',(2,),r'(?P<D>[\d.]+) +(?P<L>[\d.]+) +(?P<sz>[A-F]\d+) +(?P<ripple>\d{3,4}) +(?P<ripple2>\d{4}) +(?P<esr>\d+) +(?P<tan>0\.\d+) +(?P<lc>\d+) +(?P<pn>\d+SVPK\d+M)',tech='aluminium polymer',
                     kind='conductive polymer aluminium solid can, surface mount',temp=(-55,125),at=125,hot_column=105,esr_unit=1.,rule='after 2 minutes; voltage and temperature are not in the footnote',life=lambda r:1000,life_cond='rated voltage at 125 °C',
                     factors=lambda c:(.05,.3,.7,1.),seat={(5.,5.9):5.3,(6.3,5.9):6.6,(8.,6.9):8.3,(8.,11.9):8.3,(10.,12.6):10.3},
                     expect=['+125 ℃ 1000 h, rated voltage applied','*1: Ripple current (100 kHz / +105 ℃ < Tx ≦ +125 ℃) /Allowable ripple current (100 kHz / Tx ≦ +105 ℃)','*2: ESR (100 kHz to 300 kHz / +20 ℃)','*3: tan δ (120 Hz / +20 ℃)','*4: After 2 minutes','Coefficient 0.05 0.3 0.7 1']),
    'GX':panasonic('GX (SP-Cap)','ABE0000/ABE0000C61.pdf',(2,),CHIP+r'(?P<pn>EEFGX\S+R)\b',tech='aluminium polymer',kind='conductive polymer aluminium chip',temp=(-55,105),at=45,cv=.1,surge=1.25,tan=.06,esr_unit=1.,hot=((85,.7),(105,.25)),
                   rule='I <= 0.1 CV, 2 minutes',life=lambda r:2000,life_cond='rated voltage at 105 °C',
                   expect=['+105 °C 2000 h, rated voltage applied','I ≤ 0.1 CV (μA) 2 minutes','≤ 0.06 (120 Hz / + 20 °C)','Rated voltage × 1.25 (15 °C to 35 °C)','*1: Ripple current (100 kHz / +45 °C)','*2: ESR (100 kHz / +20 °C)','Coefficient 1.0 0.7 0.25']),
    'JX':panasonic('JX (SP-Cap)','ABE0000/ast-ind-199072.pdf',(2,),CHIP+r'(?P<pn>EEFJX\S+)',tech='aluminium polymer',kind='conductive polymer aluminium chip',temp=(-55,125),at=45,cv=.1,surge=1.25,tan=.1,esr_unit=1.,hot=((85,.7),(125,.25)),
                   rule='I <= 0.1 CV, 2 minutes',life=lambda r:3000,life_cond='category voltage at 125 °C',category={2.:1.6,2.5:2.,4.:3.2,6.3:5.},
                   expect=['+125 °C 3000 h, category voltage applied','I ≤ 0.1 CV (μA) 2 minutes','≤ 0.1 (120 Hz / + 20 °C)','Rated voltage × 1.25 (15 °C to 35 °C)','*1: Ripple current (100 kHz / +45 °C)','*2: ESR (100 kHz / +20 °C)','Coefficient 1.0 0.7 0.25','1.6 V, 2.0 V, 3.2 V, 5.0 V']),
    'FR':panasonic('FR-A','RDF0000/ABA0000C1259.pdf',(3,4,5,6),r'(?P<D>[\d.]+) +(?P<L>[\d.]+) +(?P<ripple>\d+) +(?P<z>0\.\d{3}) +(?P<life>\d+) +(?P<lead>0\.\d) +(?P<pitch>[\d.]+) .*?(?P<pn>EEUFR\w+)',tech='aluminium electrolytic',
                   kind='aluminium electrolytic, radial leads, low impedance',temp=(-40,105),at=105,cv=.01,rule='I <= 0.01 CV, 2 minutes after reaching the rated voltage, 20 °C ("whichever is greater" names no second figure)',
                   tans={6.3:.22,10.:.19,16.:.16,25.:.14,35.:.12,50.:.1,63.:.09,100.:.08},below=1000,tan_rule='For capacitance value >= 1000 uF, add 0.02 per every 1000 uF',life=lambda r:r['life'],life_cond='DC voltage with the rated ripple current at 105 °C, their peak not above the rated voltage',
                   factors=under([(33,(.55,.75,.9,1.)),(330,(.7,.85,.95,1.)),(1000,(.75,.9,.98,1.)),(8200,(.8,.95,1.,1.))]),
                   expect=['I ≤ 0.01 CV (μA), whichever is greater, 2 minutes','0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08','For capacitance value ≥ 1000 μF, add 0.02 per every 1000 μF','*1: Ripple current (100 kHz / +105 °C)','*2: Impedance (100 kHz / +20 °C)']),
    'UCD':dict(height=lambda D,L:(.3,.3) if D<=6.3 or L==6.2 else (.5,.5) if D<=10 else (1.,1.),maker='Nichicon',url='https://www.nichicon.co.jp/english/series_items/catalog_pdf/e-ucd.pdf',pages=(2,3,4),family='Nichicon UCD',date=r'(CAT\.\w+)',row=NICHI+r'(?P<z>[\d.]+) +(?P<ripple>\d+) +(?P<pn>UCD\S+)',tech='aluminium electrolytic',
               kind='aluminium electrolytic can, surface mount, low impedance',temp=(-55,105),at=105,rule="after 2 minutes' application of the rated voltage at 20 °C",life=lambda r:2000 if r['L']<=7.7 or r['L']==10 and r['V']>=63 else 5000,life_cond='rated voltage at 105 °C',
               factors=lambda c:(.5,.83,1.,1.),ratio=lambda v:(2,3,4 if v<=16 else 3),seat={4.:4.3,5.:5.3,6.3:6.6,8.:8.3,10.:10.3,12.5:13.6,16.:17.1,18.:19.1},
               expect=['6.3 〜 50V 2000hrs. 5000hrs. 5000hrs. 5000hrs.','63 〜100V 2000hrs. 2000hrs. — 5000hrs.','Coefficient 0.35 0.50 0.64 0.83 1.00',"After 2 minutes' application of rated voltage at 20°C"]),
    'UUD':dict(height=lambda D,L:(.3,.3) if D<=6.3 else (.5,.5),maker='Nichicon',url='https://www.nichicon.co.jp/english/series_items/catalog_pdf/e-uud.pdf',pages=(2,3),family='Nichicon UUD',date=r'(CAT\.\w+)',row=NICHI+r'(?P<z>[\d.]+) +(?P<ripple>\d+) +(?P<pn>UUD\S+)',tech='aluminium electrolytic',
               kind='aluminium electrolytic can, surface mount, low impedance',temp=(-55,105),at=105,rule="after 2 minutes' application of the rated voltage at 20 °C",life=lambda r:2000 if r['D']<=6.3 else 5000,life_cond='rated voltage at 105 °C',
               factors=lambda c:(.5,.83,1.,1.),seat={4.:4.3,5.:5.3,6.3:6.6,8.:8.3,10.:10.3},expect=['rated voltage is applied for 5000 hours (2000','hours for φD = 4, 5 and 6.3) at 105°C','0.35 0.50 0.64 0.83 1.00',"After 2 minutes' application of rated voltage at 20°C"]),
    'UWT':dict(height=lambda D,L:(.2,.1) if L==5.4 else (.3,.3) if D<=6.3 else (.5,.5),maker='Nichicon',url='https://www.nichicon.co.jp/english/series_items/catalog_pdf/e-uwt.pdf',pages=(2,3),family='Nichicon UWT',date=r'(CAT\.\w+)',row=NICHI+r'(?P<ripple>[\d.]+) +(?P<pn>UWT\S+)',tech='aluminium electrolytic',
               kind='aluminium electrolytic can, surface mount, general purpose',temp=(-55,105),at=105,at_f='120Hz',rule="after 2 minutes' application of the rated voltage at 20 °C",life=lambda r:1000,life_cond='rated voltage at 105 °C',
               factors=lambda c:(1.,1.36,1.5,1.5),seat={4.:4.3,5.:5.3,6.3:6.6,8.:8.3,10.:10.3},expect=['1000 hours at 105°C','0.70 1.00 1.17 1.36 1.50',"After 2 minutes' application of rated voltage at 20°C",'（105℃/120Hz）']),
    'PCX':dict(height=lambda D,L:(.4,.1),maker='Nichicon',url='https://www.nichicon.co.jp/english/series_items/catalog_pdf/e-pcx.pdf',pages=(2,),family='Nichicon PCX',date=r'(CAT\.\w+)',row=NICHI+r'(?P<esr>[\d.]+) +(?P<ripple>\d+) +(?P<ripple2>\d+) +(?P<pn>PCX\S+)',tech='aluminium polymer',
               kind='conductive polymer aluminium solid can, surface mount',temp=(-55,125),at=105,esr_unit=1.,rule="after 2 minutes' application of the rated voltage at 20 °C",life=lambda r:1500 if r['D']==6.3 else 3000,life_cond='rated voltage at 125 °C',factors=lambda c:(.05,.3,.7,1.),
               surges={16.:18.4,20.:23.,25.:28.7,35.:40.2,50.:57.5},hot_column=125,seat={6.3:6.6,8.:8.3,10.:10.3},heights={6.:5.9,7.:6.9,8.:7.9,10.:9.9,12.:11.9,12.7:12.6},
               expect=['applied for 3000 hours (φD = 6.3:1500hours) at 125°C','Coefficient 0.05 0.30 0.70 1.00',"After 2 minutes' application of rated voltage at 20°C",'at 100kHz, 20°C','18.4','23.0','28.7','40.2','57.5']),
    'GYA':dict(height=lambda D,L:(.3,.3) if D<=6.3 else (.5,.5),maker='Nichicon',url='https://www.nichicon.co.jp/english/series_items/catalog_pdf/e-gya.pdf',pages=(2,),family='Nichicon GYA',date=r'(CAT\.\w+)',row=NICHI+r'(?P<esr>[\d.]+) +(?P<ripple>\d+) +(?P<pn>GYA\S+)',tech='aluminium hybrid',
               kind='conductive polymer hybrid aluminium electrolytic can, surface mount',temp=(-55,125),at=125,esr_unit=1.,rule="after 2 minutes' application of the rated voltage at 20 °C",life=lambda r:4000,life_cond='DC bias plus the rated ripple current at 125 °C, the peak not above the rated voltage',
               factors=lambda c:(.15,.4,.75,1.),seat={6.3:6.6,8.:8.3,10.:10.3},heights={10.:10.3},expect=['ripple current is applied for 4000 hours at 125°C','Coefficient 0.15 0.40 0.75 1.00',"After 2 minutes' application of rated voltage at 20°C",'at 100kHz, 20°C']),
    'ZLH':dict(maker='Rubycon',url='https://www.rubycon.co.jp/wp-content/uploads/catalog-aluminum/ZLH.pdf',pages=(2,3),family='Rubycon ZLH',date=None,tech='aluminium electrolytic',row=None,
               kind='aluminium electrolytic, radial leads, low impedance',temp=(-40,105),at=105,cv=.01,least=3.,rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',tans={6.3:.22,10.:.19,16.:.16,25.:.14,35.:.12,50.:.1,63.:.09,80.:.08,100.:.08},below=1001,
               tan_rule='When capacitance is over 1000 uF, tan delta shall be added 0.02 to the listed value with increase of every 1000 uF',life=lambda r:6000 if r['D']<=6.3 else 8000 if r['D']==8 else 10000,life_cond='rated voltage with the rated ripple current at 105 °C',
               factors=under([(33,(.42,.7,.9,1.)),(270,(.5,.73,.92,1.)),(680,(.55,.77,.94,1.)),(1800,(.6,.8,.96,1.)),(8200,(.7,.85,.98,1.))]),pitch={5.:2.,6.3:2.5,8.:3.5,10.:5.,12.5:5.,16.:7.5,18.:7.5},
               columns=((6.3,10.,16.),(25.,35.,50.)),expect=['I＝0.01CV or 3μA whichever is greater','0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08 0.08','φD≦ 6.3 6000','φD＝8 8000','φD≧10 10000']),
    'TAJ':dict(maker='KYOCERA AVX',url='https://datasheets.kyocera-avx.com/TAJ.pdf',pages=(3,4,5,6,7,8,9,10,11),family='KYOCERA AVX TAJ',date=r'(TDS-PTNO-\d+ +\| +Rev +\d+)',tech='tantalum',kind='tantalum (MnO2) chip',temp=(-55,125),
               row=r'(?P<pn>TAJ\w+[*M]\w+#NJ) +(?P<size>[A-Z]) +(?P<cap>[\d.]+) +(?P<V>[\d.]+) +85 +(?P<vc>[\d.]+) +125 +(?P<lc>[\d.]+) +(?P<df>[\d.]+) +(?P<esr>[\d.]+) +(?P<r25>\d+) +(?P<r85>\d+) +(?P<r125>\d+) +(?P<msl>\d)',
               esr_unit=1e3,rule='rated voltage, after 5 minutes, 25 °C (p. 11 footnote)',life=lambda r:2000,life_cond='rated voltage at 85 °C and/or category voltage at 125 °C, circuit impedance <= 0.1 ohm/V',
               surges={2.5:3.3,4.:5.2,6.3:8.,10.:13.,16.:20.,20.:26.,25.:32.,35.:46.,50.:65.},hot_surges={2.5:2.2,4.:3.4,6.3:5.,10.:8.,16.:13.,20.:16.,25.:20.,35.:28.,50.:40.},
               expect=['Surge Voltage (VS) ≤ +125°C: 2.2 3.4 5 8 13 16 20 28 40','Capacitance and DF are measured at 120Hz, 0.5V RMS with a maximum DC bias of 2.2 volts. DCL is measured at rated voltage after 5 minutes','voltage (Uc) at 125ºC for 2000 hours','Surge Voltage (VS) ≤ +85°C: 3.3 5.2 8 13 20 26 32 46 65','All technical data relate to an ambient temperature of +25°C']),
}
# height: tolerance (below, above) of L by D and L, from the drawings on p. 1
# TAJ: EIA metric code, usual inch code, L, W, H (nominal, +0.2 -0.1; low profile: largest)
TAJ_CASE = {'A':('3216-18','1206',3.2,1.6,1.6),'B':('3528-21','1411',3.5,2.8,1.9),'C':('6032-28','2312',6.,3.2,2.6),'D':('7343-31','2917',7.3,4.3,2.9),'E':('7343-43','2917',7.3,4.3,4.1),
            'W':('6032-15','2312',6.,3.2,1.5),'Y':('7343-20','2917',7.3,4.3,2.),'V':('7361-38','2924',7.3,6.1,3.55),'T':('3528-12','1411',3.5,2.8,1.2),'S':('3216-12','1206',3.2,1.6,1.2),
            'F':('6032-20','2312',6.,3.2,2.),'H':('3528-15','1411',3.5,2.8,1.5),'K':('3216-10','1206',3.2,1.6,1.),'P':('2012-15','0805',2.05,1.35,1.5),'R':('2012-12','0805',2.05,1.3,1.2),'X':('7343-15','2917',7.3,4.3,1.5)}


@functools.lru_cache(maxsize=None)
def text(pdf,first,last):
    r = subprocess.run(['pdftotext','-layout','-f',str(first),'-l',str(last),str(pdf),'-'],check=True,capture_output=True)
    return re.sub(r'[ \t　]+',' ',r.stdout.decode('utf-8'))


def number(v):
    try:
        return float(v)
    except (TypeError,ValueError):
        return v


def code(c):
    """'4R7' -> 4.7, '101' -> 100 (uF)."""
    return float(c.replace('R','.')) if 'R' in c else float(c[:2])*10**int(c[2])


def zlh(line,state,sheet,page):
    """The two halves of a line of Rubycon's table; the voltage changes where the smallest case comes again."""
    out = []
    for m in re.finditer(r'(?P<cap>\d+) (?P<D>[\d.]+)×(?P<L>[\d.]+) (?P<ripple>\d+) (?P<z>[\d.]+) (?P<cold>[\d.]+)',line):
        side = 0 if len(out)==0 and not state.get('only_right') else 1
        r = {k:number(v) for k,v in m.groupdict().items()}
        if r['D']==5:
            state[side] = state.get(side,-1)+1
        r['V'] = sheet['columns'][side][state[side]]
        r['pn'] = f"{r['V']:g}ZLH{r['cap']:g}MEFC{r['D']:g}X{r['L']:g}"
        out.append(r)
    return out


def rows(key,cache):
    """The rows of a sheet as dicts and the lines with a part number that did not match."""
    sheet = SHEETS[key]
    pdf = Path(cache)/f'{key}.pdf'
    found,lost,state = [],[],{}
    for p in sheet['pages'] if key!='ZLH' else sheet['pages'][:1]:
        for line in text(pdf,p,p).splitlines():
            if key=='ZLH':
                got = zlh(line,state,sheet,p)
                if len(got)==1 and '×' in line:
                    lost.append(line)
                found += [dict(r,page=p) for r in got]
                continue
            m = re.search(sheet['row'],line)
            if not m:
                if re.search(r'EE[EVHFU]?\w{2}\w*\d{2}\w*|\d+SVP[FK]\d|(UCD|UUD|UWT|PCX|GYA)\d\w\d|TAJ\w\d{3}[*M]',line) and 'e.g.' not in line:
                    lost.append(line)
                continue
            r = {k:number(v) if k not in ('pn','alt','size','Lv') else v for k,v in m.groupdict().items()}
            pn = r['pn'].replace('( )','')
            if 'V' not in r or 'cap' not in r:
                q = re.match(r'(\d+)SVP[FK](\d+)M|(?:EE[EVHFU]\w\w|UCD|UUD|UWT|PCX|GYA)(\d[A-Z]|[A-Z])(\d\d\d|\dR\d)',pn)
                r['V'] = float(q[1]) if q[1] else VOLTS.get(q[3]) or VOLTS['1'+q[3]] if q[3]!='J' else 6.3
                cap = float(q[2]) if q[1] else code(q[4])
                if r.setdefault('cap',cap)!=cap:
                    raise ValueError(f'{pn}: {r["cap"]} uF printed')
                for t in re.findall(r'(?<!\S)[\d.]+(?!\S)',line[:m.start()]):
                    if float(t) not in (cap,r['V'],*(sheet.get('category',{}).values())):
                        raise ValueError(f'{pn}: {t} stands before the row')
            found.append(dict(r,pn=pn,page=p))
    return found,lost


def record(key,r,cache):
    s = SHEETS[key]
    pdf = Path(cache)/f'{key}.pdf'
    whole = text(pdf,1,14)
    flat = re.sub(r'\s+',' ',whole)
    for e in s['expect']:
        if e not in flat:
            raise ValueError(f'the sheet no longer says "{e}"')
    date = s['date'] and re.search(s['date'],text(pdf,r['page'],r['page']) if s['maker'].startswith('Pana') else flat)
    raw = pdf.read_bytes()
    src = [dict(id='sheet',kind='datasheet',url=s['url'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(raw).hexdigest(),
                revision=f"{s['family']} series data sheet"+(f', {date[1]}' if date else ', without a date'))]
    pn,variants = r['pn'],[]
    if key=='UCD' and '□□' in pn:
        a,b = ('CL','CS') if r['D']==6.3 else ('NL','NS') if r['D']<=10 else ('NJ','NS')
        pn,variants = pn.replace('□□',a),[pn.replace('□□',b)+' (vibration resistance)']
    if key=='GYA' and '□' in pn:
        pn,variants = pn.replace('□','Q'),[pn.replace('□','W')+' (vibration resistance)']
    if re.match('EE',r.get('alt') or ''):
        variants = [r['alt']+f" (vibration-proof, height {r['Lv']} mm)"]
    tol = 20
    if key=='TAJ':
        tol = 10 if '*' in pn else 20
        pn = pn.replace('*','K').replace('#','R')
        variants = [pn[:7]+'M'+pn[8:]+' (+-20 %)'] if tol==10 else []
    row = f"p. {r['page']} ratings table, row {r['pn']}"
    cap,V = r['cap'],r['V']
    P,gaps,notes = {},[],[]
    put = lambda k,cond,loc=row,method=None,**v:P.__setitem__(k,dict(**v,cond=cond,src='sheet',loc=loc,**({'method':method} if method else {})))
    spec = 'p. 1 "Specifications"' if key!='TAJ' else 'p. 1 "Technical Specifications"'
    small = '120 Hz, 20 °C' if key!='TAJ' else '120 Hz, 0.5 V rms, at most 2.2 V DC, 25 °C (p. 11 footnote)'
    put('capacitance_uF',small+'; limits computed as nominal x (1 +- tolerance)',method='computed',min=sig(cap*(1-tol/100)),typ=cap,max=sig(cap*(1+tol/100)))
    put('capacitance_tolerance_pct',small if key!='TAJ' else 'ordering code '+('K' if tol==10 else 'M'),spec if key!='TAJ' else 'p. 1 "How to order"',min=-tol,max=tol)
    put('rated_V','rated voltage'+(' up to 85 °C' if key=='TAJ' else ' up to 105 °C' if key=='JX' else ''),max=V)
    if key=='TAJ':
        put('category_V','category voltage at 125 °C',max=r['vc'])
    if 'category' in s:
        put('category_V','category voltage at 125 °C',f"p. {r['page']} ratings table, column \"Category voltage\"",max=s['category'][V])
    if 'surge' in s:
        put('surge_V',f"{s['surge']:g} x rated voltage, 15 to 35 °C",spec,'computed',max=sig(s['surge']*V))
    if 'surges' in s:
        put('surge_V','surge voltage'+(' up to 85 °C' if key=='TAJ' else ''),spec if key=='TAJ' else f"p. {r['page']} ratings table, column \"Surge Voltage\"",max=s['surges'][V])
    if 'hot_surges' in s:
        put('surge_125C_V','surge voltage up to 125 °C',spec,max=s['hot_surges'][V])
    lo,hi = s['temp']
    put('temperature_min_C','category temperature' if key!='TAJ' else 'operating temperature',spec,min=lo)
    put('temperature_max_C','category temperature' if key!='TAJ' else 'operating temperature, at the category voltage above 85 °C',spec,max=hi)
    if key=='TAJ':
        put('rated_temperature_C','highest temperature at the rated voltage',max=85)
        put('dissipation_factor_fraction',small,max=sig(r['df']/100))
    elif 'tan' in r:
        put('dissipation_factor_fraction',small,max=r['tan'])
    elif 'tan' in s:
        put('dissipation_factor_fraction',small,spec,max=s['tan'])
    elif cap<s['below']:
        put('dissipation_factor_fraction',f'{small}, value for {V:g} V',spec,max=s['tans'][V])
    else:
        gaps.append(dict(key='dissipation_factor_fraction',reason=f"the sheet gives {s['tans'][V]:g} for {V:g} V and the rule \"{s['tan_rule']}\", which leaves the value at {cap:g} uF open"))
    word = '' if key in ('SVPF','SVPK','GX','JX','UCD','UUD','GYA','ZLH','TAJ') else '; the column does not say max., read as the limit'
    if 'esr' in r:
        put('esr_100kHz_mohm','100 kHz'+(' to 300 kHz' if key in ('SVPF','SVPK') else '')+(', 25 °C' if key=='TAJ' else ', 20 °C')+word,max=sig(r['esr']*s['esr_unit']))
    elif 'z' not in r:
        gaps.append(dict(key='esr_100kHz_mohm',reason='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature'))
    else:
        put('impedance_100kHz_mohm','100 kHz, 20 °C'+word,max=sig(r['z']*1e3))
        if 'cold' in r:
            put('impedance_100kHz_m10C_mohm','100 kHz, -10 °C',max=sig(r['cold']*1e3))
    if key=='TAJ':
        for t in (25,85,125):
            put(f'ripple_current_100kHz_{t}C_A',f'100 kHz, {t} °C, rms',max=sig(r[f'r{t}']/1e3))
    else:
        f = s.get('at_f','100kHz')
        put(f"ripple_current_{f}_{s['at']}C_A",f"{f.replace('Hz',' Hz').replace('k Hz',' kHz')}, {s['at']} °C, rms",max=sig(r['ripple']/1e3))
    if isinstance(r.get('ripple2'),float):
        t,h = s.get('second',(s.get('hot_column'),None))
        if t!=s['at']:
            put(f'ripple_current_100kHz_{t}C_A',f'100 kHz, {t} °C, rms'+(f' ("Endurance 2": {h} h at {t} °C)' if h else ''),max=sig(r['ripple2']/1e3))
        else:
            notes.append(f"With a rated life of {h} h at {t} °C (\"Endurance 2\") the sheet allows {r['ripple2']/1e3:g} A at 100 kHz.")
    for t,k in s.get('hot',()):
        put(f'ripple_current_100kHz_{t}C_A',f'100 kHz, {t} °C, rms: {k:g} x the current at 45 °C',f"p. {r['page']} \"Temperature coefficient of ripple current\"",'computed',max=sig(k*r['ripple']/1e3))
    if 'lc' in r:
        put('leakage_current_uA',s['rule'],max=r['lc'])
    else:
        put('leakage_current_uA',s['rule'],spec,'computed',max=sig(max(s['cv']*cap*V,s.get('least',0))))
    hours = s['life'](r)
    put('endurance_s',f"{hours:g} h, {s['life_cond']}",spec if key!='TAJ' else 'p. 12 "Qualification table"',min=hours*3600.)
    if 'factors' in s:
        for f,k in zip(FACTORS,s['factors'](cap)):
            put(f"ripple_factor_{f if f<1000 else f//1000}{'Hz' if f<1000 else 'kHz'}_fraction",'factor on the rated ripple current','p. 1 frequency correction of the ripple current',typ=k)
    if 'ratio' in s:
        for t,k in zip((25,40,55),s['ratio'](V)):
            put(f'impedance_ratio_m{t}C_ratio',f'Z(-{t} °C)/Z(+20 °C) at 120 Hz',spec,max=k)
    if key=='TAJ':
        put('msl_count','moisture sensitivity level',typ=int(r['msl']))

    D,L = r.get('D'),r.get('L')
    pins = {'1':'anode (+)','2':'cathode (-)'}
    if key in ('GX','JX'):
        for n,v,t in (('length',7.3,.2),('width',4.3,.2),('thickness',1.9,.1)):
            put(f'body_{n}_mm','','p. 1 "Dimensions"',min=sig(v-t),typ=v,max=sig(v+t))
        package = dict(name='2917 (7343 metric) chip, height 1.9 mm',body_mm=[7.3,4.3,2.],pins=pins,src='sheet',loc='p. 1 "Dimensions": terminals 2.4 mm wide, 1.3 mm long; body height: the maximum; no land pattern on this sheet, pin numbers are those of this record')
    elif key=='TAJ':
        metric,inch,x,y,z = TAJ_CASE[r['size']]
        flat_case = r['size'] in 'FHKPRSTWXY'
        put('body_thickness_mm','low-profile case, maximum' if flat_case else '',f"p. 1 case dimensions, row {r['size']}",**(dict(max=z) if flat_case else dict(min=sig(z-.1),typ=z,max=sig(z+.2))))
        package = dict(name=f"{inch} ({metric} metric, AVX case {r['size']})",body_mm=[x,y,P['body_thickness_mm']['max']],pins={'1':'anode (+), polarity band','2':'cathode (-)'},src='sheet',
                       loc=f"p. 1 case dimensions, row {r['size']}"+'; body height: the maximum'+(', EIA code 1210 on the sheet' if inch=='1411' else '')+'; no land pattern on this sheet, pin numbers are those of this record')
    elif key in ('FR','ZLH'):
        pitch = r['pitch'] if 'pitch' in r else s['pitch'][D]
        t = 1.5 if L<=16 else 2. if L>=20 else None
        at = 'p. 1 "Dimensions"' if key=='FR' else 'p. 2 "Dimensions"'
        put('lead_pitch_mm','straight leads',at if key=='ZLH' else row,min=sig(pitch-.5),typ=pitch,max=sig(pitch+.5))
        put('body_height_mm','length without the leads',f"{at} and {row}",typ=L,max=sig(L+t))
        package = dict(name=f'radial can {D:g} x {L:g} mm, {pitch:g} mm pitch',body_mm=[D,D,sig(L+t)],pins=pins,src='sheet',loc=f"{at} and {row}: diameter nominal, +0.5 mm at most; body height: the maximum, length +{t:g} mm; the longer lead is the anode")
    else:
        lands = None
        if 'size' in r:
            seat,dl,land = SEAT[r['size']]
            lands = land if s.get('lands') else None
            if not re.search(rf"(?<!\S)(?:{r['size']} )?{D:.1f} {L:.1f}"+(f'±{dl:g} ' if r['size'] not in ('G12','G16') else ' ')+f'{seat:.1f} ',flat):
                raise ValueError(f"size {r['size']} is not on the sheet as in SEAT")
            if lands and not re.search(rf"(?<!\S){r['size']}(?:, K21)? ?\([^)]*[)）] {lands[0]:.1f} {lands[1]:.1f} {lands[2]:.1f} ",flat):
                raise ValueError(f"land of size {r['size']} is not on the sheet as in SEAT")
            put('body_height_mm','','p. 1 "Dimensions"',min=sig(L-dl),typ=L,max=sig(L+dl))
        else:
            seat = s['seat'].get(D) or s['seat'].get((D,L))
            L = s.get('heights',{}).get(L,L)
            if key in ('SVPF','SVPK'):
                a,b = (.5,.5) if L==10 else (.4,.1)
                put('body_height_mm','','p. 1 "Dimensions"',min=sig(L-a),typ=L,max=sig(L+b))
            else:
                a,b = s['height'](D,L)
                put('body_height_mm','','p. 1 "Dimensions", column L and the tolerance on the drawing of the size',min=sig(L-a),typ=L,max=sig(L+b))
        package = dict(name=f'SMD can {D:g} x {L:g} mm',body_mm=[seat,seat,P['body_height_mm']['max']],pins={'1':'anode (+)','2':'cathode (-), side of the black mark on the can' if key not in ('SVPF','SVPK','PCX') else 'cathode (-), side of the coloured mark on the can'})
        if lands:
            a,b,c = lands
            package |= dict(lands_mm=[[1,-sig((a+b)/2),0,b,c],[2,sig((a+b)/2),0,b,c]],src='sheet',loc=f"p. 2 \"Land / Pad pattern\", standard products, size {r['size']}: gap a {a:g}, length b {b:g}, width c {c:g} mm; body from p. 1 \"Dimensions\": seat A x B; body height: the maximum; pin numbers are those of this record")
        else:
            package |= dict(src='sheet',loc='p. 1 "Dimensions": seat; body height: the maximum; no land pattern on this sheet, pin numbers are those of this record')
    if key in ('ZA','ZC','ZK','ZS'):
        notes.append(f"Factors on the rated ripple current from 100 Hz to 500 kHz are on p. {r['page']} of the sheet.")
    if key=='ZLH':
        notes.append('The part number is put together from the numbering rule on p. 1 (voltage, series, capacitance, tolerance M, option EFC, case size); the table lists no part numbers.')
    notes.append('Generated by partgen_elcap.py; the sheet gives no curve of impedance or ESR over frequency for this part.')
    P = {k:{a:(float(b) if a in ('min','typ','max') and not isinstance(b,int) else b) for a,b in v.items()} for k,v in P.items()}
    main = max((k for k in P if k.startswith('ripple_current_')),key=lambda k:P[k]['max'])
    ohms = [f"{P[k]['max']:g} mohm {n} at 100 kHz, " for k,n in (('esr_100kHz_mohm','ESR'),('impedance_100kHz_mohm','impedance')) if k in P]
    _,_,f,t,_ = main.split('_')
    hot = f" ({P['category_V']['max']:g} V at {hi:g} °C)" if 'category_V' in P else ''
    return dict(schema=partlib.SCHEMA,mpn=pn,manufacturer=s['maker'],**{'class':'capacitor'},technology=s['tech'],status='research record',
                summary=f"{s['family']} {s['kind']}, {cap:g} uF +-{tol} % {V:g} V{hot}, {package['name']}, {''.join(ohms)}{P[main]['max']:g} A ripple at {f}, {t[:-1]} °C, {hours:g} h",
                family=f"{s['family']} {s['kind']}",**({'variants':variants} if variants else {}),sources=src,package=package,params=P,gaps=gaps,notes=notes)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',choices=SHEETS)
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'capacitor'))
    ap.add_argument('--list',action='store_true')
    a = ap.parse_args(argv)
    found,lost = rows(a.series,a.cache)
    for line in lost:
        print(f'{a.series}: NOT MATCHED {line.strip()}')
    left,failed,n = set(a.parts),0,0
    for r in found:
        try:
            rec = record(a.series,r,a.cache)
            if a.parts and rec['mpn'] not in left:
                continue
            left.discard(rec['mpn'])
            if not rec['gaps']:
                del rec['gaps']
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError,AttributeError) as e:
            failed += 1
            print(f"{r['pn']}: FAILED {type(e).__name__} {e}")
            continue
        n += 1
        if a.list:
            print(rec['summary'],'|',rec['mpn'])
        else:
            partlib.write(Path(a.out)/partlib.filename(rec['mpn']),rec)
    print(f'{a.series}: {len(found)} rows read, {n} records, {len(lost)} lines not matched, {failed} failed'+(f'; not in the table: {sorted(left)}' if left else ''))
    return 1 if failed or left else 0


if __name__=='__main__':
    sys.exit(main())
