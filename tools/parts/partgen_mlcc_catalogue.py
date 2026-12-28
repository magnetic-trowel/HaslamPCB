# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of the parts library (class capacitor) for ceramic capacitors of which only a catalogue of tables was found: TDK C and CGA, Taiyo Yuden,
Walsin, Fenghua.

    python partgen_mlcc_catalogue.py CATALOGUE.pdf PART [PART ...] [--out records/capacitor]

The catalogue is known by its hash (CATALOGUES); the copies are LCSC's. A part is accepted only where the catalogue has it: as a printed number
(TDK, Taiyo Yuden) or as a filled cell of the capacitance range grid (Walsin, Fenghua), read by position on the page. The tables of codes and
dimensions, which have merged cells, are written down here from the rendered pages. None of these catalogues has a curve, so the DC-bias, impedance,
ESR and temperature curves and the inductance are gaps: that a part has no bias curve here says nothing about how much capacitance it loses.
Needs pdftotext (poppler).
"""
import argparse
import datetime
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_murata import sig,TWO_ENDS

LCSC = 'https://datasheet.lcsc.com/datasheet/pdf/'
CATALOGUES = {
    '7557b2e8964cee061b4f6ad5c1a070f26c4f306264a51190c0054664a33f9836':('tdk','7afe59ef512a15e6ed2849227536902e.pdf?productCode=C69612',
        'TDK "MULTILAYER CERAMIC CHIP CAPACITORS", commercial grade, general (up to 75 V), C series, footer "20230302 / mlcc_commercial_general_en.fm", 57 pages; distributor mirror (LCSC product C69612)'),
    '528ac6729ad5ad217a6e612ac293eb60027dff2ee03c0b70dff6d0013a3fac64':('tdk','60658f6add88b3a06963a5ed95bbd140.pdf?productCode=C531425',
        'TDK "MULTILAYER CERAMIC CHIP CAPACITORS", automotive grade, general (up to 75 V), CGA series, August 2019, Chinese edition, footer "20190828 / mlcc_automotive_general_zh.fm", 23 pages; distributor mirror (LCSC product C531425)'),
    '936fb111944eab1d9369a8cc3264b430eeabf0488e7f608fcd3a5e12186c00fa':('taiyo','5394d578cc1605ac202c8ea2cce2cd67.pdf?productCode=C87161',
        'TAIYO YUDEN "MULTILAYER CERAMIC CAPACITORS" catalogue (Chinese/English), cover "2016 10", 52 PDF pages; distributor mirror (LCSC product C87161)'),
    '51de8aec064c52b0078ac631e2f2be642bb816c339fdb244abe3ad16d5c3ed3d':('walsin','3507744d9baccf941ed52b71c1def2c5.pdf?productCode=C2443252',
        'Walsin "Multilayer Ceramic Capacitors, General Purpose Series (4V to 100V), 0201 to 1812 Sizes" Approval Sheet, footer "ASC_General Purpose Series, Aug. 2023", 21 pages; distributor mirror (LCSC product C2443252)'),
    '705023d3be0454148a96fc2715d249a32d8ff442e70b64d1116d3490ed1d8136':('fenghua','09fe2daf22580a99fa7fea93ccb20fb7.pdf?productCode=C29823',
        'Fenghua "GENERAL TYPE MLCC" approval sheet (Chinese/English), 30 PDF pages (printed page = PDF page - 2); distributor mirror (LCSC product C29823)')}
METRIC = {'0201':'0603','0402':'1005','0603':'1608','0805':'2012','1206':'3216','1210':'3225','1812':'4532'}
INCH = {v:k for k,v in METRIC.items()}
# dielectric: lowest and highest temperature, limits of the change in percent; every catalogue here prints the same for the codes it uses
DIELECTRIC = {'X5R':(-55,85,-15,15),'X6S':(-55,105,-22,22),'X7R':(-55,125,-15,15),'X7S':(-55,125,-22,22),'X7T':(-55,125,-33,22),'C0G':(-55,125,0,30),'U2J':(-55,125,-750,120)}
TOLERANCE = {'A':(.05,'pF'),'B':(.1,'pF'),'C':(.25,'pF'),'D':(.5,'pF'),'F':(1,'%'),'G':(2,'%'),'J':(5,'%'),'K':(10,'%'),'M':(20,'%')}
DIGIT_VOLTS = {'4R0':4.,'6R3':6.3,'100':10.,'160':16.,'250':25.,'350':35.,'500':50.,'101':100.}
CLASS1 = ('C0G','U2J')


def pm(v,d,low=None):
    """nominal, + and - tolerance -> {min, typ, max}"""
    return dict(min=sig(v-(d if low is None else low)),typ=v,max=sig(v+d))


def holds(rules,size,uF):
    """Whether one of 'size sign uF' of a printed list, joined by ';', fits: '0402>=0.012;0603>0.1'"""
    for r in filter(None,rules.split(';')):
        s,sign,v = re.fullmatch(r'(\d{4})(>=|<=|>|<|=)([\d.]+)',r).groups()
        v = float(v)
        if s==size and {'>=':uF>=v*(1-1e-9),'<=':uF<=v*(1+1e-9),'>':uF>v*(1+1e-9),'<':uF<v*(1-1e-9),'=':abs(uF/v-1)<1e-9}[sign]:
            return True
    return False


# --- TDK: C catalogue p. 4 (codes), p. 3 (typical tolerances of L, W, T; the terminal width is a minimum), CGA catalogue the same
TDK = re.compile(r'(?:C(\d{4})|CGA(\d)([A-Z])([123]))(C0G|X5R|X6S|X7R|X7S|X7T)(\d[A-Z])(\w{3})([A-Z])(\d{3})([ABK])([A-Z])')
TDK_VOLTS = {'0G':4.,'0J':6.3,'1A':10.,'1C':16.,'1E':25.,'1V':35.,'1H':50.,'1N':75.}
TDK_SIZE = {'0603':(pm(.6,.03),pm(.3,.03),pm(.3,.03),.1),'1005':(pm(1.,.05),pm(.5,.05),pm(.5,.05),.1),'1608':(pm(1.6,.1),pm(.8,.1),pm(.8,.1),.2),
            '2012':(pm(2.,.2),pm(1.25,.2),pm(1.25,.2),.2),'3216':(pm(3.2,.2),pm(1.6,.2),pm(1.6,.2),.2),'3225':(pm(3.2,.4),pm(2.5,.3),pm(2.5,.3),.2),
            '4532':(pm(4.5,.4),pm(3.2,.4),pm(3.2,.4),.2)}
CGA_SIZE = {'1':'0603','2':'1005','3':'1608','4':'2012','5':'3216','6':'3225','8':'4532'}
CGA_LIFE = {'1':100,'2':200,'3':150}
# --- Taiyo Yuden: pp. 2 to 4 (codes, tolerances of the outer dimensions), p. 48 (reflow lands: gap A, length B, width C)
TY = re.compile(r'([A-Z])MK(\d{3})([AB]?)(BJ|B7|C6|C7|CG|UJ)([0-9R]{3})([A-Z])([A-Z])\w*(?:-[A-Z]+|LT)')
TY_VOLTS = {'P':2.5,'A':4.,'J':6.3,'L':10.,'E':16.,'T':25.,'G':35.,'U':50.,'H':100.}
TY_DIEL = {'BJ':'X5R','B7':'X7R','C6':'X6S','C7':'X7S','CG':'C0G','UJ':'U2J'}
TY_SIZE = {'063':(pm(.6,.03),pm(.3,.03),pm(.15,.05),((.2,.3),(.2,.3),(.25,.4))),
           '105':(pm(1.,.05),pm(.5,.05),pm(.25,.1),((.45,.55),(.4,.5),(.45,.55))),
           '107':(pm(1.6,.1),pm(.8,.1),pm(.35,.25),((.8,1.),(.6,.8),(.6,.8))),
           '212':(pm(2.,.1),pm(1.25,.1),pm(.5,.25),((.8,1.2),(.8,1.2),(.9,1.6))),
           '316':(pm(3.2,.15),pm(1.6,.15),pm(.5,.35,.25),((1.8,2.5),(1.,1.5),(1.2,2.))),
           '325':(pm(3.2,.3),pm(2.5,.2),pm(.6,.3),((1.8,2.5),(1.,1.5),(1.8,3.2))),
           '432':(pm(4.5,.4),pm(3.2,.3),pm(.9,.6),((2.5,3.5),(1.5,1.8),(2.3,3.5)))}
TY_INCH = {'063':'0201','105':'0402','107':'0603','212':'0805','316':'1206','325':'1210','432':'1812'}
TY_TOL = {('A','063'):(.05,None),('A','105'):(.1,None),('A','107'):(.15,.05),('A','212'):(.15,.05),('A','316'):(.2,None),('A','325'):(.3,None),
          ('B','063'):(.09,None),('B','105'):(.15,.05),('B','107'):(.2,0.),('B','212'):(.2,0.),('B','316'):(.3,None)}
TY_ROW = re.compile(r'(X5R|X6S|X7R|X7S|C0G|U2J)(\*1)?\s+([\d.]+)\s*([pμ])\s+(.*?)\s([\d.]+)\s+(\d+)\s+([\d.]+)(?:±([\d.]+)|\+([\d.]+)/-([\d.]+))\s+R')
# --- Walsin: p. 2 (codes), p. 3 (dimensions by size and thickness symbol: L, W, T and the band by size), only symbols without a footnote's exception
WALSIN = re.compile(r'(0201|0402|0603|0805|1206|1210|1812)([NBXSA])(\w{3})([A-Z])(\w{3})CT')
WALSIN_DIEL = {'N':'C0G','B':'X7R','X':'X5R','S':'X6S','A':'X7S'}
WALSIN_BAND = {'0201':pm(.15,.05),'0402':pm(.25,.05,.1),'0603':pm(.4,.15),'0805':pm(.5,.2),'1206':pm(.6,.2),'1210':pm(.75,.25),'1812':pm(.75,.25)}
WALSIN_SIZE = {('0201','L'):(pm(.6,.03),pm(.3,.03),pm(.3,.03)),('0402','N'):(pm(1.,.05),pm(.5,.05),pm(.5,.05)),('0402','E'):(pm(1.,.2),pm(.5,.2),pm(.5,.2)),
               ('0603','S'):(pm(1.6,.1),pm(.8,.1),pm(.8,.07)),('0603','X'):(pm(1.6,.15,.1),pm(.8,.15,.1),pm(.8,.15,.1)),
               **{('0805',k):(pm(2.,.15),pm(1.25,.1),t) for k,t in dict(A=pm(.6,.1),B=pm(.8,.1),D=pm(1.25,.1)).items()},
               **{('0805',k):(pm(2.,.2),pm(1.25,.2),t) for k,t in dict(T=pm(.85,.1),I=pm(1.25,.2)).items()},
               **{('1206',k):(pm(3.2,.15),pm(1.6,.15),t) for k,t in dict(B=pm(.8,.1),C=pm(.95,.1)).items()},
               **{('1206',k):(pm(3.2,.2),pm(1.6,.2),t) for k,t in dict(G=pm(1.6,.2),T=pm(.85,.1)).items()},
               ('1206','P'):(pm(3.2,.3,.1),pm(1.6,.3,.1),pm(1.6,.3,.1)),
               **{('1210',k):(pm(3.2,.3),pm(2.5,.2),t) for k,t in dict(C=pm(.95,.1),T=pm(.85,.1),D=pm(1.25,.1)).items()},
               **{('1210',k):(pm(3.2,.4),pm(2.5,.3),t) for k,t in dict(G=pm(1.6,.2),K=pm(2.,.2),M=pm(2.5,.3)).items()},
               **{('1812',k):(pm(4.5,.4),pm(3.2,.3),t) for k,t in dict(D=pm(1.25,.1),G=pm(1.6,.2),K=pm(2.,.2)).items()}}
# largest dissipation factor in percent by dielectric and rated voltage, p. 12: the general one, then the exceptions (size, sign, uF); the largest that fits holds
WALSIN_DF = {
    'X7R':{100.:(2.5,{3:'1206>=0.47',3.5:'1812>=4.7',5:'0603>=0.068;0805>0.1;1206>=1;1210>=2.2',10:'0805>0.22;1210>=3.3'}),
           50.:(2.5,{3:'0201>0;0603>=0.047;0805>=0.18;1206>=0.47',3.5:'1812>=4.7',5:'0201>=0.01;1210>=3.3',10:'0402>=0.012;0603>0.1;0805>0.47;1206>=2.2;1210>=10'}),
           35.:(3.5,{10:'0603>=1;0805>=2.2;1206>=2.2;1210>=10'}),
           25.:(3.5,{5:'0201>=0.01;0805>=1;1210>=10',7:'0603>=0.33',10:'0201>=0.1;0402>=0.056;0603>=0.47;0805>=2.2;1206>=4.7;1210>=22',12.5:'0402>=0.33'}),
           16.:(3.5,{5:'0201>=0.01;0402>=0.033;0603>=0.15;0805>=0.68;1206>=2.2;1210>=4.7',10:'0201>=0.022;0402>=0.15;0603>0.47;0805>=2.2;1206>=4.7;1210>=22'}),
           10.:(5,{10:'0201>=0.012;0402>=0.15;0603>=0.33;0805>=2.2;1206>=2.2;1210>=22',15:'0201>=0.1;0402>=1'}),
           6.3:(10,{15:'0201>=0.1;0402>=1;0603>=10;0805>=4.7;1206>=47;1210>=100',20:'0402>=2.2'}),4.:(15,{})},
    'X5R':{100.:(2.5,{3:'1206>=0.47',5:'0603>=0.068;0805>0.1;1206>=1;1210>=2.2',10:'0805>0.22;1210>=3.3'}),
           50.:(2.5,{3:'0201>0;0603>=0.047;0805>=0.18;1206>=0.47',5:'0201>=0.01;1210>=3.3',10:'0402>=0.012;0603>0.1;0805>=1;1206>=2.2;1210>=10',12.5:'1206=10'}),
           35.:(3.5,{10:'0603>=1;0805>=2.2;1206>=2.2;1210>=10'}),
           25.:(3.5,{5:'0201=0.01;0805>=1',7:'0603>=0.33',10:'0201>0.01;0402>=0.1;0603>=0.47;0805>=2.2;1206>=4.7;1210>=10',12.5:'0402>=0.33;0805=10'}),
           16.:(3.5,{5:'0201=0.01;0402>=0.033;0603>=0.15;0805>=0.68;1206>=2.2;1210>=4.7',10:'0201>0.01;0402>=0.22;0603>0.47;0805>=2.2;1206>=4.7;1210>=22',12.5:'0402>=1;0805=10'}),
           10.:(5,{10:'0201>=0.012;0402>=0.22;0603>=0.33;0805>=2.2;1206>=2.2;1210>=22',12.5:'0805=10',15:'0201>0.1;0402>=1;0603>=10'}),
           6.3:(10,{15:'0201>0.1;0402>=1;0603>=10;0805>=4.7;1206>=47;1210>=100',20:'0402>=2.2'}),4.:(15,{})}}
# insulation resistance of class 2 parts, p. 14: where the smaller of 10 Gohm and 100 s / C holds, and where 50 s / C; else as class 1, 500 s / C
WALSIN_100S = {50.:'0402>0.01;0603>=1;0805>=1;1206>=4.7;1210>=4.7',35.:'0805>=2.2;1206>=2.2;1210>=10',25.:'0402>=1;0603>=2.2;0805>=2.2;1206>=10;1210>=10',
               16.:'0201>=0.1;0402>=0.22;0603>=1;0805>=2.2;1206>=10;1210>=47',10.:'0201>=0.047;0402>=0.47;0603>=0.47;0805>=2.2;1206>=4.7;1210>=47'}
WALSIN_50S = {100.:'1210>=3.3',50.:'0402>=0.1;0603>=2.2;0805>=10;1206>=10',35.:'0603>=1',25.:'0201>=0.1;0402>=2.2;0603>=10;0805>=10;1206>=22',16.:'0603>=10;0402>=1;0201>=0.22',
              10.:'0201>0.1;0402>=1;0603>=10;0805>=47',6.3:'0201>=0.1;0402>=1;0603>4.7;0805>=47;1206>=10',4.:'0603>=22;0805>=47;1206>=100'}
# --- Fenghua: p. 4 (codes), p. 5 (dimensions by size code: L, W, T, band), p. 28 (reflow pads by size: gap A, length B, width C)
FENGHUA = re.compile(r'(0201|0402|0603|0805|1206|1210|1812)(CG|BS|BT|DS|B|X)(\w{3})([A-Z])(\w{3})NT')
FENGHUA_DIEL = {'CG':'C0G','X':'X5R','B':'X7R','BS':'X7S','BT':'X7T','DS':'X6S'}
FENGHUA_SIZE = {'BA':(pm(.6,.03),pm(.3,.03),pm(.3,.03),pm(.15,.05)),'CA':(pm(1.,.05),pm(.5,.05),pm(.5,.05),pm(.25,.05)),
                'DA':(pm(1.6,.1),pm(.8,.1),pm(.8,.1),pm(.35,.2)),'DB':(pm(1.6,.2),pm(.8,.2),pm(.8,.2),pm(.35,.2)),
                'EA':(pm(2.,.2),pm(1.25,.2),pm(.8,.2),pm(.5,.2)),'EB':(pm(2.,.2),pm(1.25,.2),pm(1.25,.25),pm(.5,.2)),
                'FA':(pm(3.2,.3),pm(1.6,.3),pm(.8,.2),pm(.6,.3)),'FB':(pm(3.2,.3),pm(1.6,.3),pm(1.25,.25),pm(.6,.3)),'FC':(pm(3.2,.3),pm(1.6,.3),pm(1.6,.3),pm(.6,.3)),
                'GA':(pm(3.2,.3),pm(2.5,.3),pm(1.25,.25),pm(.6,.3)),'GB':(pm(3.2,.3),pm(2.5,.3),pm(1.6,.3),pm(.6,.3)),'GD':(pm(3.2,.3),pm(2.5,.3),pm(2.5,.3),pm(.6,.3)),
                'IB':(pm(4.5,.4),pm(3.2,.3),pm(1.6,.3),pm(.6,.3)),'IC':(pm(4.5,.4),pm(3.2,.3),pm(2.,.3),pm(.6,.3))}
FENGHUA_PAD = {'BA':((.2,.25),(.2,.3),(.2,.35)),'CA':((.3,.5),(.35,.45),(.4,.6)),'DA':((.6,.8),(.6,.7),(.6,.8)),'DB':((.7,.9),(.7,.8),(.8,1.)),
               'E':((1.,1.4),(.6,.8),(1.2,1.4)),'F':((1.9,2.1),(1.,1.3),(1.6,1.9)),'G':((2.,2.4),(1.,1.3),(2.5,2.8)),'I':((2.5,3.5),(1.,1.8),(2.3,3.5))}


# largest dissipation factor (1e-4) of class 2 parts by rated voltage, PDF p. 16: capacitances (uF) up to which it holds; the first that fits
FENGHUA_DF = {50.:((250,'0402<=0.01;0603<0.1;1206<=0.68'),(350,'0201<=0.0033;0402<=0.047;0603<0.47;0805<=1;1206<=2.2'),(500,'0201<=0.01;0402<=0.1'),(750,'0805<=2.2;1206<=4.7'),(1000,'0603<=2.2;0805<=10;1206<=10')),
              25.:((250,'0402<=0.01;0603<0.1;1206<=0.68'),(350,'0201<=0.0033;0402<=0.047;0603<0.47;0805<=1'),(500,'0201<=0.01;0402<=0.22'),(750,'0805<=2.2;1206<=10'),(1000,'0201<=0.1;0402<=2.2;0603<=10;0805<=22;1206<=22'))}


def pages(pdf):
    raw = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    return raw.split('\f')


def words(pdf,page):
    """(x middle, y middle, text) of every word of a page"""
    raw = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    return [((float(a)+float(c))/2,(float(b)+float(d))/2,t) for a,b,c,d,t in re.findall(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>',raw)]


def picofarad(code):
    """'104' -> 100000., '2R4' -> 2.4"""
    return float(code.replace('R','.')) if 'R' in code else float(int(code[:2])*10**int(code[2]))


def grid(w,heads,row,volts,cell):
    """The entry of a capacitance range grid: heads the size or dielectric titles above the voltages, in order; row the test for a row label. -> {(head, volts): entry}"""
    labels = [(x,y,float(m[1])) for x,y,t in w if (m := re.fullmatch(volts,t))]
    out = {}
    for y0 in sorted({round(y) for _,y,_ in labels}):
        line = sorted((x,v) for x,y,v in labels if abs(y-y0)<=1)
        if len(line)<8:
            continue
        runs = [[line[0]]]
        for a,b in zip(line,line[1:]):
            runs.append([b]) if b[1]<=a[1] else runs[-1].append(b)
        titles = sorted((y,x,t) for x,y,t in w if t in heads and y0-60<y<y0)
        top = [(x,t) for y,x,t in titles if abs(y-titles[-1][0])<3] if titles else []
        if len(top)!=len(runs):
            continue
        columns = [(x,name,v) for run,(_,name) in zip(runs,sorted(top)) for x,v in run]
        if any(not run[0][0]-12<=x<=run[-1][0]+12 for run,(x,_) in zip(runs,sorted(top))):
            raise ValueError('the titles do not stand above their voltages')
        half = min(b[0]-a[0] for a,b in zip(columns,columns[1:]))/2
        later = [y for y in {round(y) for _,y,_ in labels} if y>y0+4 and sum(abs(yy-y)<=1 for _,yy,_ in labels)>=8]
        here = [y for x,y,t in w if y>y0+3 and y<min(later,default=1e9) and row(t)]
        if len(here)!=1:
            continue
        for x,y,t in w:
            if abs(y-here[0])<2.2 and re.fullmatch(cell,t):
                near = min(columns,key=lambda c:abs(c[0]-x))
                if abs(near[0]-x)<half:
                    out[near[1],near[2]] = t
    return out


def tdk(part,pdf,text):
    m = TDK.fullmatch(part)
    if not m:
        raise ValueError('not a TDK catalogue number')
    metric,cga,thick,life,diel,volt,code,tol,t,_,_ = m.groups()
    metric = metric or CGA_SIZE[cga]
    hits = [(n,l) for n,p in enumerate(text,1) for l in p.splitlines() if part in l.split()]
    if len(hits)!=1:
        raise ValueError(f'printed {len(hits)} times')
    page,line = hits[0]
    if f': {diel} (' not in text[page-1].replace('：',': '):
        raise ValueError('page of another dielectric')
    size,T = TDK_SIZE[metric],int(t)/100
    cell = re.compile(rf'{T:.2f}(?:±([\d.]+)|\+([\d.]+),-([\d.]+))')
    own = cell.search(line)
    if not own:                                             # a cell shared by two rows stands between them, on a line without a catalogue number
        lines = [l for l in text[page-1].splitlines() if l.strip()]
        k = lines.index(line)
        near = [q for l in lines[max(k-1,0):k+2] if not re.search(r'\bC(GA)?\d\w{12,}',l) and (q := cell.search(l))]
        own = near[0] if len({q[0] for q in near})==1 else None
    thickness = (pm(T,float(own[1])) if own[1] else pm(T,float(own[2]),float(own[3]))) if own else dict(typ=T)
    number = 'field (9)' if cga else 'field (7)'
    full = pm(2.5,.3) if cga and metric=='4532' else size[2]
    whole = not own and T==full['typ']
    if whole:                                               # the height of the whole type, with the tolerance of p. 3
        thickness = dict(full)
    out = dict(maker='TDK',inch=INCH[metric],diel=diel,volts=TDK_VOLTS[volt],pf=picofarad(code),tol=tol,code_page=4,row=f'p. {page} capacitance range table {diel}, row of {part}',
               L=size[0],W=size[1],T=thickness,band=dict(min=size[3]),dims_loc='p. 3 SHAPE & DIMENSIONS, row of the type ("Dimensional tolerances are typical values")',
               T_loc=f'p. {page} row of {part}' if own else 'p. 3 SHAPE & DIMENSIONS, row of the type ("Dimensional tolerances are typical values")' if whole else f'p. 4 {number}; the thickness cell of the table on p. {page} is shared by several rows, its tolerance was not read',
               family=f'TDK {"CGA" if cga else "C"}{cga or metric} {diel} multilayer ceramic capacitor'+(', automotive grade' if cga else ''),test='the catalogue does not state the test frequency and level',extra={})
    if cga:
        if {'A':.3,'B':.5,'C':.6,'E':.8,'F':.85,'H':1.15,'J':1.25,'L':1.6,'M':2.,'N':2.3,'P':2.5}[thick]!=T:
            raise ValueError('the thickness codes disagree')
        out['extra']['endurance_test_voltage_pct'] = dict(typ=CGA_LIFE[life],cond='voltage of the life test, percent of the rated voltage',loc=f'p. 4 field (4), code {life}')
    return out


def taiyo(part,pdf,text):
    m = TY.fullmatch(part)
    if not m:
        raise ValueError('not a Taiyo Yuden M series part number')
    volt,size,outer,dc,code,tol,_ = m.groups()
    hits = []
    for n,p in enumerate(text,1):
        for l in p.splitlines():
            for q in re.findall(r'(?:^|\s)([A-Z]MK\d{3} ?[A-Z0-9]+(?:\[\])?[A-Z]*(?:-[A-Z]+|LT))(?=\s)',l):
                if q.replace(' ','').replace('[]',tol)==part:
                    hits.append((n,l,q))
    if len(hits)!=1:
        raise ValueError(f'printed {len(hits)} times')
    page,line,printed = hits[0]
    r = TY_ROW.search(line)
    if not r:
        raise ValueError(f'row not read: {" ".join(line.split())}')
    diel,star,number,unit,tols,loss,life,t,sym,up,down = r.groups()
    v,u = TOLERANCE[tol]
    allowed = tols.replace(' ','').replace('％','').replace('%','')
    if not re.search(rf'±{v:g}{"pF" if u=="pF" else ""}(?![\d.p])',allowed):
        raise ValueError(f'tolerance {tol} is not offered: {tols}')
    pf = picofarad(code)
    if diel!=TY_DIEL[dc] or abs(float(number)*(1 if unit=='p' else 1e6)/pf-1)>1e-6:
        raise ValueError(f'row says {diel} {number} {unit}')
    L,W,band,pads = TY_SIZE[size]
    if outer:
        d = TY_TOL[outer,size]
        L,W = pm(L['typ'],*d),pm(W['typ'],*d)
    T = pm(float(t),float(sym)) if sym else pm(float(t),float(up),float(down))
    extra = dict(endurance_test_voltage_pct=dict(typ=int(life),cond='voltage of the high temperature loading test (HTLT), percent of the rated voltage',loc=f'PDF p. {page} row {printed}, column HTLT'))
    if diel in CLASS1:
        extra['q_factor_ratio'] = dict(min=float(loss),cond='1 MHz',loc=f'PDF p. {page} row {printed}, column Q')
    else:
        extra['dissipation_factor_fraction'] = dict(max=sig(float(loss)/100),cond=('1 kHz +-10 %, 1 +-0.2 Vrms' if pf<=1e7 else '120 +-10 Hz, 0.5 +-0.1 Vrms')+', no bias, after 150 °C for 1 h',loc=f'PDF p. {page} row {printed}, column tan delta; test conditions PDF p. 36 item 7')
    notes = ['The catalogue is of 2016: check the current Taiyo Yuden specification before use.']
    if star:
        notes.append('The catalogue notes for this row that X7R or X7S may be supplied instead of X5R according to the individual specification (PDF p. 5 *1).')
    return dict(maker='Taiyo Yuden',inch=TY_INCH[size],diel=diel,volts=TY_VOLTS[volt],pf=pf,tol=tol,code_page=2,row=f'PDF p. {page} row {printed}',L=L,W=W,T=T,band=band,
                dims_loc='PDF p. 4 standard external dimensions'+(f'; tolerance code {outer}, PDF p. 2' if outer else ''),T_loc=f'PDF p. {page} row {printed}',
                pads=(pads,f'PDF p. 48 recommended land dimensions for reflow-soldering, type {size}'),family=f'Taiyo Yuden M series {size} {diel} multilayer ceramic capacitor',
                test=('1 MHz +-10 %, 0.5 to 5 Vrms' if diel in CLASS1 else '1 kHz +-10 %, 1 +-0.2 Vrms, after 150 °C for 1 h' if pf<=1e7 else '120 +-10 Hz, 0.5 +-0.1 Vrms, after 150 °C for 1 h')+' (PDF p. 36 item 6)',extra=extra,notes=notes)


def rule_q(pf):
    return 1000. if pf>=30 else sig(400+20*pf)


def walsin(part,pdf,text):
    m = WALSIN.fullmatch(part)
    if not m:
        raise ValueError('not a Walsin part number')
    size,dc,code,tol,vc = m.groups()
    diel,volts,pf = WALSIN_DIEL[dc],DIGIT_VOLTS[vc],picofarad(code)
    found = {}
    for n in {'C0G':(5,6),'X7R':(7,8),'X5R':(9,),'X6S':(10,)}[diel]:
        got = grid(words(pdf,n),set(METRIC),lambda t,c=f'({code})':t==c,r'([\d.]+)',r'[A-Z]\*?')
        found |= {n:got[size,volts]} if (size,volts) in got else {}
    if len(found)!=1:
        raise ValueError(f'no cell for {size} {diel} {code} {volts:g} V')
    (page,sym), = found.items()
    if sym.endswith('*') or (size,sym) not in WALSIN_SIZE:
        raise ValueError(f'thickness symbol {sym} of {size} has an exception or was not written down')
    if (size=='0201' and pf>=1e5) or (size=='0603' and pf>1e6) or (size=='1206' and pf>=1.2e6 and volts>=100):
        raise ValueError('a footnote changes the dimensions')
    L,W,T = WALSIN_SIZE[size,sym]
    v,u = TOLERANCE[tol]
    if (u=='pF')!=(pf<10) or (diel not in CLASS1 and tol not in 'KM') or (pf<=5 and tol=='D'):
        raise ValueError(f'tolerance {tol} is not offered (p. 4)')
    extra = dict(dielectric_strength_test_pct=dict(typ=250,cond='percent of the rated voltage, rated voltage up to 100 V',loc='p. 13 item 4 Dielectric Strength'))
    if diel in CLASS1:
        extra['q_factor_ratio'] = dict(min=rule_q(pf),cond=('1 MHz' if pf<=1000 else '1 kHz')+' +-10 %, 1.0 +-0.2 Vrms',loc='p. 12 item 3: Q at least 1000 from 30 pF, 400 + 20 C below')
    elif diel in WALSIN_DF:
        base,more = WALSIN_DF[diel][volts]
        limit = max([base]+[p for p,rules in more.items() if holds(rules,size,pf*1e-6)])
        extra['dissipation_factor_fraction'] = dict(max=sig(limit/100),cond=('1 kHz +-10 %, 1.0 +-0.2 Vrms' if pf<=1e7 else '120 Hz +-20 %, 0.5 +-0.2 Vrms')+', room temperature, after 150 °C for 1 h',
                                                    loc=f'p. 12 item 3 Q/D.F., table {diel}, {volts:g} V: {"exception for" if limit!=base else "general limit, no exception for"} {size} {pf*1e-6:g} uF')
    F = pf*1e-12
    if diel in CLASS1:
        rule,ir = '10 Gohm or 500 s / C, the smaller',min(1e4,500/F*1e-6)
    elif diel in ('X6S','X7S') or holds(WALSIN_50S.get(volts,''),size,pf*1e-6):
        rule,ir = '50 s / C',50/F*1e-6
    elif volts<=6.3 or size=='1812' or volts==100 and diel=='X7R' or holds(WALSIN_100S.get(volts,''),size,pf*1e-6):
        rule,ir = '10 Gohm or 100 s / C, the smaller',min(1e4,100/F*1e-6)
    else:
        rule,ir = '10 Gohm or 500 s / C, the smaller',min(1e4,500/F*1e-6)
    extra['insulation_resistance_Mohm'] = dict(min=sig(ir),cond='rated voltage for at most 120 s, room temperature',loc=f'p. 14 item 5 Insulation Resistance: {rule}',method='computed')
    return dict(maker='Walsin Technology',inch=size,diel=diel,volts=volts,pf=pf,tol=tol,code_page=2,row=f'p. {page} capacitance range {diel}, size {size}, {volts:g} V, row ({code}): thickness symbol {sym}',
                L=L,W=W,T=T,band=WALSIN_BAND[size],dims_loc=f'p. 3 External Dimensions, {size}, thickness symbol {sym}',T_loc=f'p. 3 External Dimensions, {size}, thickness symbol {sym}',
                family=f'Walsin general-purpose series {size} {diel} multilayer ceramic capacitor',
                test=('1 MHz +-10 %, 1.0 +-0.2 Vrms' if diel in CLASS1 and pf<=1000 else '1 kHz +-10 %, 1.0 +-0.2 Vrms' if diel in CLASS1 or pf<=1e7 else '120 Hz +-20 %, 0.5 +-0.2 Vrms')+(' (p. 12 item 2)' if diel in CLASS1 else ', after 150 °C for 1 h (p. 12 item 2; it lists parts tested at 0.5 Vrms)'),extra=extra)


def fenghua(part,pdf,text):
    m = FENGHUA.fullmatch(part)
    if not m:
        raise ValueError('not a Fenghua part number')
    size,dc,code,tol,vc = m.groups()
    diel,volts,pf = FENGHUA_DIEL[dc],DIGIT_VOLTS[vc],picofarad(code)
    names = {f'{sig(pf/k):{f}}{u}' for k,u in ((1,'pF'),(1e3,'nF'),(1e6,'uF'),(1e6,'μF'),(1e6,'µF')) for f in ('g','.1f')}
    entry = {}
    for n in range(6,16):
        w = words(pdf,n)
        heads = {t for _,_,t in w}&{*METRIC,'1005','1808'} if diel in CLASS1 else {'X7R','X7S','X7T','X6S/X6T','X5R'}
        if diel in CLASS1:
            if 'C0G' not in {t for _,_,t in w}:
                continue
            got = grid(w,heads,lambda t:t in names,r'([\d.]+)V',r'[A-I][A-D]')
        else:
            if diel=='X6S':
                raise ValueError('the X6S and X6T columns are one')
            got = grid(w,heads,lambda t:t in names,r'([\d.]+)V',r'[A-I][A-D]')
            got = {(size,v):e for (h,v),e in got.items() if h==diel and e[0]=='?BCDEFG?I'['? 0201 0402 0603 0805 1206 1210 ? 1812'.split().index(size)]}
        if (size,volts) in got:
            entry[n] = got[size,volts]
    if len(entry)!=1:
        raise ValueError(f'{len(entry)} cells for {size} {diel} {pf:g} pF {volts:g} V')
    (page,sym), = entry.items()
    L,W,T,band = FENGHUA_SIZE[sym]
    v,u = TOLERANCE[tol]
    if u=='pF' and pf>10:
        raise ValueError('tolerances in pF hold up to 10 pF')
    ir = 5e4 if diel in CLASS1 and pf<=1e4 else 1e4 if diel not in CLASS1 and pf<=2.5e4 else sig((500 if diel in CLASS1 else 100)/(pf*1e-6))
    extra = dict(insulation_resistance_Mohm=dict(min=ir,cond='rated voltage, 60 +-5 s, 25 +-3 °C',loc='PDF p. 16 insulation resistance: '+('50000 Mohm up to 10 nF, 500 s / C above' if diel in CLASS1 else '10000 Mohm up to 25 nF, 100 s / C above'),method='computed'))
    if diel in CLASS1:
        extra['q_factor_ratio'] = dict(min=rule_q(pf),cond=('1 MHz' if pf<=1000 else '1 kHz')+' +-10 %, 1.0 +-0.2 Vrms',loc='PDF p. 16 dissipation factor: at most 0.1 % from 30 pF, 1/(400 + 20 C) below; Q = 1/DF',method='computed')
    elif volts in FENGHUA_DF:
        limit = next(p for p,rules in FENGHUA_DF[volts] if holds(rules,{'1210':'1206','1812':'1206'}.get(size,size),pf*1e-6))
        extra['dissipation_factor_fraction'] = dict(max=sig(limit/1e4),cond=('1 kHz +-10 %, 1.0 +-0.2 Vrms' if pf<=1e7 else '120 +-24 Hz, 0.5 +-0.1 Vrms')+', after 150 °C for 1 h and 24 h rest',loc=f'PDF p. 16 dissipation factor, class 2, {volts:g} V, {size}, {pf*1e-6:g} uF')
    pads = FENGHUA_PAD.get(sym) or FENGHUA_PAD[sym[0]]
    return dict(maker='Guangdong Fenghua Advanced Technology (FH)',inch=size,diel=diel,volts=volts,pf=pf,tol=tol,code_page=4,row=f'PDF p. {page} capacitance range {diel}, size {size}, {volts:g} V: size code {sym}',L=L,W=W,T=T,band=band,
                dims_loc=f'PDF p. 5 Product Dimensions, size code {sym}',T_loc=f'PDF p. 5 Product Dimensions, size code {sym}',pads=(pads,f'PDF p. 28 recommended reflow pad size, {size}'),
                family=f'Fenghua general type {size} {diel} multilayer ceramic capacitor',
                test=('1 MHz +-10 %, 1.0 +-0.2 Vrms' if diel in CLASS1 and pf<=1000 else '1 kHz +-10 %, 1.0 +-0.2 Vrms' if diel in CLASS1 or pf<=1e7 else '120 +-24 Hz, 0.5 +-0.1 Vrms')+(' (PDF p. 16)' if diel in CLASS1 else ', after 150 °C for 1 h and 24 h rest (PDF p. 16)'),extra=extra)


READ = dict(tdk=tdk,taiyo=taiyo,walsin=walsin,fenghua=fenghua)
WHY = dict(tdk='the TDK catalogue holds tables only, and the maker\'s product site, where TDK keeps the characteristic data, refuses automated requests',
           taiyo='the Taiyo Yuden catalogue holds tables only; its characteristic sheets are on a site whose robots.txt closes them',
           walsin='the Walsin approval sheet prints no characteristic curve and no inductance; no other Walsin data were found',
           fenghua='the Fenghua approval sheet prints no characteristic curve and no inductance; the maker\'s site did not answer')


def record(part,pdf,text=None):
    pdf = Path(pdf)
    raw = pdf.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    maker,url,revision = CATALOGUES[sha]
    d = READ[maker](part,pdf,text or pages(pdf))
    src = [dict(id='cat',kind='datasheet',url=LCSC+url,retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=sha,revision=revision)]
    P = {}

    def put(key,loc,cond='',method=None,**v):
        P[key] = dict(**v,cond=cond,src='cat',loc=loc,**({'method':method} if method else {}))

    diel,cap = d['diel'],sig(d['pf']*1e-6)
    v,u = TOLERANCE[d['tol']]
    pct = v if u=='%' else sig(100*v/d['pf'])
    lo,hi = (cap*(1-v/100),cap*(1+v/100)) if u=='%' else (cap-v*1e-6,cap+v*1e-6)
    codes = f'{"PDF " if maker in ("taiyo","fenghua") else ""}p. {d["code_page"]} part number codes'
    put('capacitance_uF',f'{d["row"]}; tolerance code {d["tol"]}, {codes}; limits computed from nominal and tolerance',f'25 °C, no DC bias; {d["test"]}','computed',min=sig(lo),typ=cap,max=sig(hi))
    put('capacitance_tolerance_pct',f'{codes}, tolerance {d["tol"]} = +-{v:g} {u}','25 °C, no DC bias',**({'method':'computed'} if u=='pF' else {}),min=-pct,max=pct)
    put('rated_V',f'{codes}, voltage code; {d["row"]}','rated DC voltage',max=d['volts'])
    tmin,tmax,clo,chi = DIELECTRIC[diel]
    where = dict(tdk='p. 4 temperature characteristics',taiyo='PDF pp. 2 and 3 temperature characteristics',walsin='p. 4 General Electrical Data',fenghua='PDF p. 5 temperature characteristics')[maker]+f', {diel}'
    put('temperature_min_C',where,'operating temperature',min=float(tmin))
    put('temperature_max_C',where,'operating temperature',max=float(tmax))
    if diel in CLASS1:
        ref = dict(tdk='the reference temperature is not printed',taiyo='slope from 20 to 85 °C (PDF p. 36 item 8; the code table on PDF p. 3 names '+('25' if diel=='C0G' else '20')+' °C as reference)').get(maker,'relative to 25 °C')
        put('capacitance_temperature_coefficient_ppm_C',where,ref,**pm(float(clo),float(chi)))
    else:
        put('capacitance_change_temp_pct',where,f'{tmin} to +{tmax} °C, '+('the reference temperature is not printed' if maker=='tdk' else 'relative to 25 °C, no DC bias'),min=float(clo),max=float(chi))
    for key,x in d['extra'].items():
        put(key,x['loc'],x['cond'],x.get('method'),**{k:x[k] for k in ('min','typ','max') if k in x})
    for key,k,loc in (('body_length_mm','L','dims_loc'),('body_width_mm','W','dims_loc'),('body_thickness_mm','T','T_loc'),('band_width_mm','band','dims_loc')):
        put(key,d[loc],'termination band' if k=='band' else '',**d[k])
    package = dict(name=f"{d['inch']} ({METRIC[d['inch']]} metric)",body_mm=[P[f'body_{k}_mm'].get('max' if k=='thickness' else 'typ',P[f'body_{k}_mm']['typ']) for k in ('length','width','thickness')],pins=dict(TWO_ENDS),src='cat')
    if 'pads' in d:
        r,loc = d['pads']
        a,b,c = (sum(x)/2 for x in r)
        package |= dict(lands_mm=[[1,-sig((a+b)/2),0,sig(b),sig(c)],[2,sig((a+b)/2),0,sig(b),sig(c)]],
                        loc=f'{loc}: gap A {r[0][0]:g} to {r[0][1]:g}, land length B {r[1][0]:g} to {r[1][1]:g}, width C {r[2][0]:g} to {r[2][1]:g} mm; mid values, centre x = (A + B)/2; body height: the maximum')
    else:
        package['loc'] = d['T_loc']+('; body height: the maximum' if 'max' in d['T'] else '; body height: nominal')+'; no land pattern in the catalogue'
    ctext = f'{cap:g} uF' if cap>=.01 else f'{sig(cap*1e3):g} nF' if cap>=1e-3 else f'{sig(cap*1e6):g} pF'
    keys = ['esl_nH','capacitance_vs_dc_bias','esr_vs_frequency','impedance_vs_frequency','capacitance_vs_temperature']
    reason = {k:f'not published: {WHY[maker]}' for k in keys}
    reason['capacitance_vs_dc_bias'] += f'. {"The loss under bias is unknown here, not zero" if diel not in CLASS1 else "The catalogue states no bias dependence for this class 1 part, and none is assumed"}.'
    return dict(schema=partlib.SCHEMA,mpn=part,manufacturer=d['maker'],**{'class':'capacitor'},status='research record',
                summary=f"{dict(walsin='Walsin',fenghua='Fenghua').get(maker,d['maker'])} {ctext} +-{v:g} {u} {d['volts']:g} V {diel} MLCC in {d['inch']}; catalogue facts only, no curves",family=d['family'],sources=src,package=package,params=P,curves={},models=[],
                gaps=[dict(key=k,reason=reason[k]) for k in keys],notes=[*d.get('notes',[]),'Generated by partgen_mlcc_catalogue.py.'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('catalogue')
    ap.add_argument('parts',nargs='+')
    ap.add_argument('--out',default=str(partlib.ROOT/'capacitor'))
    a = ap.parse_args(argv)
    failed,text = 0,pages(a.catalogue)
    for part in a.parts:
        try:
            rec = record(part,a.catalogue,text)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(part),rec)
        print(f"{part}: {rec['summary'].split(';')[0]}; {rec['params']['rated_V']['loc'].split('; ')[-1]}; body {rec['package']['body_mm']}")
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
