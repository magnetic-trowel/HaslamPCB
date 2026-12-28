# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class inductor) for small layer and wire-wound inductors of TDK (MLF, MLJ, MLP, MLZ), Fenghua (VHF, CMI, CMH), Yanchuang (SCHF), Chilisin (CS, LS, BSCH), EMTEK (LCF, LCD) and Samsung (CIH, CIG).

    python partgen_small_inductors.py CACHE_DIR [SERIES ...] [--out records/inductor]

CACHE_DIR holds SHEET.pdf with its address in SHEET.pdf.url. Dimensions, lands, the order of the columns and the meaning of the ratings are written down in SHEETS as read from
the drawings; the revision and the rating sentences are checked against the text. One tolerance per value is written, the first of the sheet's own list that the row offers.
The curves of the TDK sheets are read from the vector drawing: a curve belongs to the part whose label has the colour of the curve and whose nominal value is where the curve
starts. A label with no such curve, or with more than one, gives no curve and is printed; where the colours differ, the only curve that starts there is taken and printed. Table rows that do not read are printed too.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it with --part MPN; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
import math
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
import chosen
import figvec
from haslam.parts import library as partlib
from partgen_bourns_tdk_rf import nominal
from partgen_coilcraft_rf import E24
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import sig
from ratings import define

CERAMIC,FERRITE,WOUND = 'multilayer ceramic chip inductor','multilayer ferrite chip inductor','wire-wound ceramic chip inductor'
C0201,C0402,C0603,C0805 = '0201 (0603 metric)','0402 (1005 metric)','0603 (1608 metric)','0805 (2012 metric)'
P0603,P0805 = (.6,.8,.6,.8),(.8,1.,.8,1.2)
WARM15 = 'Irms for a 15℃ temperature rise from 25℃ ambient with current'
SURFACE = '升20℃并达到热平衡的电流'
COLD = 'Operating temperature range: –55 to +125°C'
# series: sheet, maker, kind, case, body (length, width, height), lands (pad, gap, pad, pad width) or None, columns after the value and its tolerance, temperature rise of the rated
# current, temperatures, revision, sentences that must be there.
# Columns: f test frequency of L and Q in MHz, u of Q alone, x not used, q least Q, p typical Q, s least and t typical SRF in MHz, S and T in GHz, R largest and d typical resistance in ohm,
# i current in mA, k largest and j typical saturation current in mA, h body height in mm.
CS = ('Chilisin',WOUND)
LS = ('Chilisin','wire-wound ferrite chip inductor')
DROP10 = 'IDC for Inductance drop 10% from its value without current'
BS = ('Chilisin',CERAMIC)
LESS10 = 'IDC：Applied the current to coils, the inductance shall be less than 10% initial value'
RATE30 = 'Applied the current to coils, the temperature rise shall not be more than 30℃'
OWN,OWN105 = 'Operating temperature range－55℃～125℃(Including self - temperature rise)','Operating temperature range－25℃～105℃(Including self - temperature rise)'
HEAT40 = 'DC current value when the self-generation of heat rises to 40℃ (Reference ambient temperature:25℃)'
EM = ('EMTEK','wire-wound chip inductor')
SHEETS = {
 'VHF160808H':('VHF160808H','Fenghua',CERAMIC,C0603,(1.6,.8,.8),None,'q R f x s i',None,(-40.,85.),'21.01',['-40℃～+85℃']),
 'VHF100505HQ':('VHF100505HQ','Fenghua',CERAMIC+' with high Q',C0402,(1.,.5,.5),None,'q R f x s i',None,(-55.,125.),'21.01',['-55℃～+125℃']),
 'CMI201209':('CMI2012','Fenghua',FERRITE,C0805,(2.,1.2,.9),None,'q R f x s i',None,(-40.,85.),'22.01',['-40℃～+85℃']),
 'CMI201212':('CMI2012','Fenghua',FERRITE,C0805,(2.,1.2,1.2),None,'q R f x s i',None,(-40.,85.),'22.01',['-40℃～+85℃']),
 'CMH160808B':('CMH160808B','Fenghua','multilayer ferrite power inductor',C0603,(1.6,.8,.8),None,'d f x s i',None,(-40.,85.),'22.01',['-40℃～+85℃']),
 'SCHF060303':('SCHF','Yanchuang',CERAMIC,C0201,(.6,.3,.3),None,'q f s R i',20.,(-55.,125.),'2019年1月1日',[SURFACE,'060303系列和100505系列：- 55℃ ~ +125℃']),
 'SCHF100505':('SCHF','Yanchuang',CERAMIC,C0402,(1.,.5,.5),None,'f q s R i',20.,(-55.,125.),'2019年1月1日',[SURFACE,'060303系列和100505系列：- 55℃ ~ +125℃']),
 'SCHF160808':('SCHF','Yanchuang',CERAMIC,C0603,(1.6,.8,.8),None,'f q s R i',20.,(-40.,85.),'2019年1月1日',[SURFACE,'160808系列和201209系列：-40℃ ~ +85℃']),
 'SCHF201209':('SCHF','Yanchuang',CERAMIC,C0805,(2.,1.2,.9),None,'f q s R i',20.,(-40.,85.),'2019年1月1日',[SURFACE,'160808系列和201209系列：-40℃ ~ +85℃']),
 'MLF1608':('MLF1608','TDK',FERRITE,C0603,(1.6,.8,.8),P0603,'q p f x s t R d i',None,(-55.,125.),'20190111',[COLD]),
 'MLF2012':('MLF2012','TDK',FERRITE,C0805,(2.,1.25,None),P0805,'q p f x s t R d i h',None,(-55.,125.),'20190205',[COLD]),
 'MLJ1608':('MLJ1608','TDK',FERRITE,C0603,(1.6,.8,.8),P0603,'q f x s t R k j i',None,(-55.,125.),'20190111',[COLD]),
 'MLZ1608':('MLZ1608','TDK',FERRITE+' for decoupling',C0603,(1.6,.8,.8),P0603,'f x d k i',20.,(-55.,125.),'20201224',[COLD+' (including self-temperature rise)','inductance ratio has decreased by 50% max','temperature has risen to 20°C typ']),
 'MLZ2012':('MLZ2012','TDK',FERRITE+' for decoupling',C0805,(2.,1.25,None),P0805,'h f x d k i',20.,(-55.,125.),'20240402',[COLD+' (including self-temperature rise)','inductance ratio has decreased by 50% max','temperature has risen to 20°C typ']),
 'MLP2012':('MLP2012','TDK','multilayer ferrite power inductor',C0805,(2.,1.25,None),P0805,'f d i',40.,(-40.,125.),'20231128',['Operating temperature range: –40 to +125°C (including self-temperature rise)','temperature has risen to 40°C max']),
 'MLP2016':('MLP2016','TDK','multilayer ferrite power inductor','0806 (2016 metric)',(2.,1.6,None),(.8,1.,.8,1.6),'f d i',40.,(-40.,125.),'20230426',['Operating temperature range: –40 to +125°C (including self-temperature rise)','temperature has risen to 40°C max']),
 'CS0201':('CS',*CS,C0201,(.58,.46,.45),(.18,.23,.18,.46),'f q T R i',15.,(-40.,125.),None,[WARM15]),
 'CS0402':('CS',*CS,C0402,(1.19,.7,.66),(.36,.46,.36,.66),'f q S R i',15.,(-40.,125.),None,[WARM15]),
 'CS0603':('CS',*CS,C0603,(1.6,1.02,.82),(.64,.64,.64,1.02),'f q s R i',15.,(-40.,125.),None,[WARM15]),
 'CS0805':('CS',*CS,C0805,(2.35,1.73,1.52),(1.02,.76,1.02,1.78),'f q u s R i',15.,(-40.,125.),None,[WARM15]),
 'CS1008':('CS',*CS,'1008 (2520 metric)',(2.92,2.79,2.1),(1.02,1.27,1.02,2.54),'f q u s R i',15.,(-40.,125.),None,[WARM15]),
 'CS1812':('CS',*CS,'1812 (4532 metric)',(4.95,3.81,3.43),(1.14,3.,1.14,3.05),'f q u s R i',15.,(-40.,125.),None,[WARM15]),
 'LS0201':('LS',*LS,C0201,(.58,.46,.45),(.18,.22,.18,.46),'f p s R i',15.,(-25.,105.),None,[WARM15,OWN105]),
 'LS0402':('LS',*LS,C0402,(1.02,.55,.56),(.38,.44,.38,.65),'f p t R i',15.,(-25.,105.),None,[WARM15,OWN105]),
 'LS0603':('LS',*LS,C0603,(1.6,1.1,.9),(.64,.64,.64,1.02),'f p s R k',None,(-25.,105.),None,[DROP10,OWN105]),
 'LS0805':('LS',*LS,C0805,(2.4,1.72,1.52),(1.02,.76,1.02,1.78),'f p s R k',None,(-25.,105.),None,[DROP10,OWN105]),
 'LS1008':('LS',*LS,'1008 (2520 metric)',(2.99,2.5,2.2),(1.02,1.27,1.02,2.54),'f p u s R k',None,(-25.,105.),None,[DROP10,OWN105]),
 'BSCH00060303':('BSCH',*BS,C0201,(.6,.3,.3),(.3,.3,.3,.3),'f q s R i',30.,(-55.,125.),None,[RATE30,OWN]),
 'BSCH00100505-CS':('BSCH',*BS,C0402,(1.,.5,.5),(.45,.4,.45,.5),'f q t R k',None,(-55.,125.),None,[LESS10,OWN]),
 'BSCH00100505-CP':('BSCH',*BS,C0402,(1.,.5,.5),(.45,.4,.45,.5),'f q t R i',30.,(-55.,125.),None,[RATE30,OWN]),
 'BSCH00100505-SM':('BSCH',*BS,C0402,(1.,.5,.5),(.45,.4,.45,.5),'f q s R k',None,(-55.,125.),None,[LESS10,OWN]),
 'BSCH00160808':('BSCH',*BS,C0603,(1.6,.8,.8),(.575,.75,.575,.7),'f q t R k',None,(-55.,125.),None,[LESS10,OWN]),
 'LCF0603':('LCF0603',*EM,C0603,(1.8,1.2,1.1),(.64,.64,.64,1.02),'s R k i',None,(-25.,85.),None,['Idc for Inductance drop 10% from its value without current','Operating temperature range from -25℃ to 85℃']),
 'LCD0603':('LCD0603',*EM,C0603,(1.8,1.2,1.),(.64,.64,.64,1.02),'t d j i',15.,(-25.,85.),None,['Idc for Inductance drop 10% from its value without current','Irms for a 15℃ rise above 25℃ ambient','Operating temperature range from -25℃ to 85℃']),
 'CIH05T':('CIH05T','Samsung Electro-Mechanics',CERAMIC,C0402,(1.,.5,.5),(.45,.5,.45,.5),'q s R i',None,(-55.,125.),'201310',['Operating temperature range –55 to +125°C','internal Ls value is decreased within 5%','is increased within 20℃']),
 'CIG21W':('CIG21W','Samsung Electro-Mechanics','multilayer ferrite power inductor',C0805,(2.,1.25,.9),(.8,.8,.8,1.3),'d i',40.,(-40.,125.),'Ver. 201310',[HEAT40,'Operating temperature range: –40 to +125°C ( Including self-temperature rise)']),
 'CIG21C':('CIG21C','Samsung Electro-Mechanics','multilayer ferrite power inductor',C0805,(2.,1.25,.9),(.8,.8,.8,1.3),'d i',40.,(-40.,125.),'Ver. 201306',[HEAT40,'Operating temperature range: –40 to +125°C ( Including self-temperature rise)']),
}
# tolerance of the height in mm (minus, plus) where the drawing gives one; the other sheets print the largest height
THICK = {'CMH160808B':(.2,.2),'CMI201209':(.2,.2),'CMI201212':(.2,.2),'VHF100505HQ':(.15,.15),'VHF160808H':(.2,.2),'SCHF060303':(.03,.03),'SCHF100505':(.15,.15),'SCHF160808':(.2,.2),
         'SCHF201209':(.2,.2),'CIG21C':(.1,.1),'CIG21W':(.1,.1),'CIH05T':(.05,.05),'MLF1608':(.15,.15),'MLF2012':(.2,.2),'MLJ1608':(.15,.15),'MLP2012':{.5:(.05,.05),.85:(.15,.15)},
         'MLP2016':(.15,.15),'MLZ1608':(.15,.15),'MLZ2012':(.2,.2),'CS0603':(.1,.2),'LS0402':(.1,.1),'LS0603':(.1,.2),'BSCH00060303':(.03,.03),'BSCH00100505-CS':(.1,.1),
         'BSCH00100505-CP':(.1,.1),'BSCH00100505-SM':(.1,.1),'BSCH00160808':(.15,.15)}
DRAWN = {'VHF160808H':'p. 4 section 1','VHF100505HQ':'p. 4 section 1','CMI2012':'p. 4 section 1','CMH160808B':'p. 4 section 1','SCHF':'p. 3 section 2','MLF1608':'p. 8 Shape & Dimensions, Recommended Land Pattern',
         'MLF2012':'p. 8 Shape & Dimensions, Recommended Land Pattern','MLJ1608':'p. 3 Shape & Dimensions, Recommended Land Pattern','MLZ1608':'p. 5 Shape & Dimensions, Recommended Land Pattern',
         'MLZ2012':'p. 11 Shape & Dimensions, Recommended Land Pattern','MLP2012':'p. 8 Shape & Dimensions, Recommended Land Pattern','CS':'pp. 2-3 Shape and Dimensions / Recommended Pattern',
         'LS':'p. 2 Shape and Dimensions / Recommended Pattern','BSCH':'p. 1 Shape and Dimensions, Recommended Pattern',
         'LCF0603':'p. 1 Shapes and Dimensions, Recommended Footprint','LCD0603':'p. 1 Shapes and Dimensions, Recommended Footprint',
         'MLP2016':'p. 5 Shape & Dimensions, Recommended Land Pattern','CIH05T':'p. 1 Dimension, Recommended Land Pattern; the middle of the ranges: gap and width 0.45 to 0.55, overall 1.25 to 1.55 mm',
         'CIG21W':'p. 1 Dimension, Recommended Land Pattern','CIG21C':'p. 1 Dimension, Recommended Land Pattern'}
DROP = {'LS0603':10.,'LS0805':10.,'LS1008':10.,'BSCH00100505-CS':10.,'BSCH00100505-SM':10.,'BSCH00160808':10.,'MLZ1608':50.,'MLZ2012':50.,'LCF0603':10.,'LCD0603':10.}
NUMBER = r'(?<![\w.])\d+(?:\.\d+)?(?![\w.])'
# figures of the TDK sheets: page, 0 upper or 1 lower on the page, quantity, first letters of the labelled parts after the series name (MLP: type and height letter), fit tolerance
FIGURES = {
 'MLP2012':[(p,k,q,t,.004) for p,t in ((3,'HM'),(4,'VT'),(5,'VM'),(6,'ST'),(7,'SM')) for k,q in ((0,'Lf'),(1,'Li'))],
 'MLP2016':[(p,k,q,t,.004) for p,t in ((2,'HM'),(3,'VM'),(4,'SM')) for k,q in ((0,'Lf'),(1,'Li'))],
 'MLZ1608':[(2,0,'Lf','',.004),(3,0,'Li','',.004)],
 'MLZ2012':[(3,0,'Lf','',.004),(3,1,'Lf','',.004),(4,0,'Lf','',.004),(6,0,'Li','',.004),(6,1,'Li','',.012),(7,0,'Li','',.004),(7,1,'Li','',.004)]
           +[(8,0,'Zf','',.004),(8,1,'Zf','',.004),(9,0,'Zf','',.004),(10,0,'Zf','',.004)],
 'MLF1608':[(4,0,'Lf','',.004),(4,1,'Lf','',.004),(5,0,'Lf','',.004)],
 'MLF2012':[(4,0,'Lf','',.004),(4,1,'Lf','',.004)],
 'MLJ1608':[(2,0,'Lf','',.004)],
}
# figures whose tick labels do not fit their grid (three decades printed over four drawn), so that every curve starts far from its nominal value; not read
MISPRINTED = {'MLF2012':(5,'CK'),'MLZ2012':(5,'N')}
QUANTITY = {'Lf':('inductance_vs_frequency','frequency_MHz','inductance_uH','typical, no DC current stated'),'Li':('inductance_vs_current','current_A','inductance_uH','typical, DC bias; temperature and test frequency not stated'),
            'Zf':('impedance_vs_frequency','frequency_MHz','impedance_ohm','typical, no DC current stated')}


def pages_of(pdf):
    return subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().replace('\uf0a3','□').replace('\uf06f','□').split('\f')


def value(cols,numbers,r):
    for c,x in zip(cols,numbers,strict=True):
        if c!='x':
            r[{'S':'s','T':'t'}.get(c,c)] = sig(float(x)*(1e3 if c in 'ST' else 1))


def tolerance(series,nh,offer):
    """Tolerance code and its meaning in nH or percent for a row of a series that leaves the letter open."""
    if series.startswith('VHF'):
        return ('S','0.3 nH') if nh<6.8 else ('J','5 %')
    if series.startswith('LC'):
        code = 'J' if 'J' in offer else 'K'
        return code,{'J':'5 %','K':'10 %'}[code]
    if series.startswith('BSCH') and '±0.3nH' in offer:
        return 'S','0.3 nH'
    return ('J','5 %') if series=='CS1812' or re.search(r'(?<!\d)5(?!\d)',offer) else ('K','10 %')


def rows(series,pages):
    """The table rows of a series: list of dicts, and the lines that name a part and do not read."""
    cols,out,odd = SHEETS[series][6].split(),[],[]
    maker = SHEETS[series][1]
    for number,page in enumerate(pages,1):
        prev = ''
        for line in page.splitlines():
            if not line.strip():
                continue
            r = None
            if maker=='TDK':
                m = re.search(rf'({series}\w+)\s*$',line)
                t = re.findall(NUMBER,re.sub(r'±\d+%','',line[:m.start()] if m else line))
                if m and '△' not in line and 'type' not in line and not (re.fullmatch(r'\s*±\d+%\s*',line[:m.start()])):
                    if series[:3]=='MLP':
                        t = t[1:]
                    if len(t)!=len(cols)+1:
                        odd.append(line.strip())
                    else:
                        r = dict(mpn=m[1],L=float(t[0]))
                elif not m and len(t)==len(cols)+1 and series[:3] in ('MLF','MLJ') and re.search(rf'({series}\w+)\s*$',prev) and re.fullmatch(r'\s*±\d+%\s*',prev[:prev.rfind(series)]):
                    r = dict(mpn=prev.split()[-1],L=float(t[0]))
                if r:
                    if series=='MLJ1608':
                        r['L'] /= 1e3
                    value(cols,t[1:],r)
                    code = re.fullmatch(rf'{series}[A-Z]{{1,2}}?(\d+N|R\d+|\dR\d|\d{{3}})([JKMDHWL])[A-Z\d]+',r['mpn'])
                    if series[:3]=='MLP':
                        r['dt'] = '±30 %' if series=='MLP2012' or r['mpn'][7]=='S' else '±25 %'
                        code = re.fullmatch(rf'{series}[HVS](R\d+|\dR\d)([MT])T0S1',r['mpn'])
                        r['h'] = {'M':.85,'T':.5}[code[2]]
                    if not code:
                        raise ValueError(f'{r["mpn"]}: name not understood')
                    r['code'] = code[1]
                    r['tol'] = {'J':('J','5 %'),'K':('K','10 %')}.get(code[2],('M','20 %'))
                prev = line
            elif maker.startswith('Samsung'):
                m = re.match(rf'\s*({series}(\d+N\d?|R10|\dR\d))(\S+)\s+(?:0805/2012\s+)?([\d.]+)\s*±\s*([\d.]+)(nH|\s*%)(?:,\s*[\d.]+(?:nH|%))?\s+(.*?)\s*$',line)
                if not m:
                    if re.match(rf'\s*{series}\S*\d\S*\s+\d',line):
                        odd.append(line.strip())
                    continue
                r = dict(code=m[2],L=float(m[4])*(1e-3 if series=='CIH05T' else 1.))
                t = m[7].split()
                if series=='CIH05T':
                    t = t[:1]+t[-3:]+t[1:-3]
                    r['f'],r['tol'] = 100.,('S','0.3 nH') if m[6]=='nH' else ('J','5 %')
                    r['Q'] = [[f,float(v)] for f,v in zip((500.,800.,1800.,2000.,2400.),t[4:],strict=True) if v!='-']
                    r['mpn'] = f'{m[1]}{r["tol"][0]}NC'
                else:
                    r['f'],r['tol'],r['mpn'],r['dt'] = 1.,('M',f'{m[5]} %'),m[1]+m[3],'±20 %'
                    t = re.sub(r'\s*±20\s*%','',m[7]).split()
                    t[1] = str(float(t[1])*1e3)
                value(cols,t[:len(cols)],r)
            else:
                if series.startswith('BSCH'):
                    size,_,last = series.partition('-')
                    m = re.match(rf'\s*({size}(\d\dN|R\d+|\dN\d))([S□]{last or "00"})\s+(\S.*)$',line)
                else:
                    m = re.match(rf'\s*({series}[A-Z]?-?(\d+N\d?|R\d+|\dR\d|\d{{3}}|\dN\d))([A-Z□]*(?:-[A-Z]+)?)\s+(\S.*)$',line)
                if not m:
                    if re.match(rf'\s*{series}.*\d\s+\d',line) or series.startswith('BSCH') and series[-3]!='-' and re.match(rf'\s*{series}\S+\s+\d',line):
                        odd.append(line.strip())
                    continue
                rest = m[4]
                t = re.split(r'\s+(?:Red|Black|Blue|Brown|Gray|Green|Orange|Violet|White|Yellow)\b',rest)[0]
                offer = ''
                r = dict(code=m[2])
                if maker=='Chilisin':
                    g = re.match(r'([\d.]+)\s+((?:J|\d+|±0\.[13]nH)(?:\s*/\s*(?:±0\.1nH|\d+(?!\.)))*)\s+(.*)$',t.replace('>',''))
                    if not g or re.search(r'\d\.(\s|$)',g[3]):
                        odd.append(line.strip())
                        continue
                    offer,t = g[2],f'{g[1]} {g[3]}'
                elif maker=='EMTEK':
                    g = re.fullmatch(r'([\d.]+)/([\d.]+)\s+([JKM,]+)\s+(\d+)/([\d.]+)\s+(.*)',t)
                    if not g:
                        odd.append(line.strip())
                        continue
                    offer,t = g[3],f'{g[1]} {g[6]}'
                    r['f'],r['u'] = float(g[2]),float(g[5])
                    r['q' if series=='LCF0603' else 'p'] = float(g[4])
                elif series.startswith('CM'):
                    offer,t = t.split(None,1)
                    t = t.replace('±30%','')
                elif series.startswith('SCHF'):
                    g = re.match(r'([\d.]+)±([\d.]+%?)\s+(.*)$',t)
                    offer,t = g[2],f'{g[1]} {g[3]}'
                t = t.split()
                if len(t)!=len(cols)+1:
                    odd.append(line.strip())
                    continue
                value(cols,t[1:],r)
                r['L'] = float(t[0])*(1. if series.startswith(('CM','LC','CS1812','LS0402','LS0603','LS0805','LS1008')) else 1e-3)
                nh = r['L']*1e3
                if series.startswith(('CM','SCHF')):
                    r['tol'] = (re.search(r'([A-Z])T$',m[3])[1],offer.strip('±')+' %' if offer.startswith('±') else offer.replace('%',' %') if '%' in offer else offer+' nH')
                else:
                    r['tol'] = tolerance(series,nh,offer)
                r['mpn'] = m[1]+(r['tol'][0]+'T' if maker=='Fenghua' and '□' in m[3] else m[3].replace('□',r['tol'][0]) if '□' in m[3] else m[3] if series.startswith(('CM','SCHF','BSCH')) else r['tol'][0]+m[3])
            if r:
                r['page'] = number
                r['nh'] = sig(r['L']*1e3)
                out.append(r)
    seen,keep = set(),[]
    for r in sorted(out,key=lambda r:0 if r['tol'][0] in 'JK' or series[:3] in ('MLZ','MLP') else 1):      # K or J before M where a TDK table prints a line for each
        key = (r['mpn'][:r['mpn'].index(r['code'])],r['code'],r['mpn'][-6:] if series[:3] in ('MLZ','MLP') else '')
        if key not in seen and any(abs(r['nh']/(e*10**d)-1)<1e-3 for e in E24 for d in range(-1,6)):
            seen.add(key)
            keep.append(r)
    return sorted(keep,key=out.index),odd


def glyphs(pdf,page):
    """Position and fill colour of every character of a page."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    return [(float(x),float(y),m[1]) for m in re.finditer(r'<g style="fill:(rgb\([^)]*\))[^"]*">(.*?)</g>',svg,re.S) for x,y in re.findall(r'<use [^>]*?x="([\d.]+)" y="([\d.]+)"',m[2])]


def near(a,b):
    a,b = ([float(v) for v in re.findall(r'[\d.]+',c)] for c in (a,b))
    return max(abs(x-y) for x,y in zip(a,b,strict=True))<1.


def curves(series,pdf,found):
    """Gives the parts their curves: r['curves'][quantity] = (page, points)."""
    for page,low,what,kind,tol in FIGURES.get(series,()):
        figs = sorted(figvec.figures(str(pdf),page,crossing=True,tol=tol),key=lambda f:f['frame'][1])
        fig = figs[low]
        if 'error' in fig:
            raise ValueError(f'{series} p. {page}: {fig["error"]}')
        x0,y0,x1,y1 = fig['frame']
        traces = [t for t in fig['traces'] if t['width']>.8]
        colours = glyphs(pdf,page)
        labels = []
        for x,y,text,left,right in figvec._words(str(pdf),page):
            if x0-5<x<x1+5 and y0-5<y<y1+5:
                own = [c for gx,gy,c in colours if left-.5<=gx<right and abs(gy-y)<5]
                labels.append((text,own[0] if own else None))
        if series[:3]=='MLP':
            mine = [r for r in found if r['mpn'][7]==kind[0] and r['mpn'][-5]==kind[1]]
            pairs = [(r,next((c for t,c in labels if re.match(rf'{r["L"]:.2f}'.rstrip('0').rstrip('.')+r'(\.0|0)?µH',t)),None)) for r in mine]
            if len(mine)==1:
                pairs = [(mine[0],traces[0]['colour'])]
        else:
            pairs = [(r,c) for t,c in labels for r in found if r['mpn'].startswith(series) and (r['mpn'][7:].startswith(t) if not series.startswith('MLZ') else r['mpn'][7:].startswith(t[:-1]) and r['mpn'][-5]==t[-1])]
        done = 0
        for r,c in pairs:
            hits,alike = [],[]
            for t in traces:
                p = min(t['points'])
                start = p[1]/(1e3 if series=='MLJ1608' else 1) if what!='Zf' else p[1]/(2*math.pi*p[0])
                if abs(math.log(start/r['L']))<math.log(1.25):
                    alike.append(t)
                    if c and near(t['colour'],c):
                        hits.append(t)
            if not hits and len(alike)==1:
                print(f'{r["mpn"]}: curve {what} on p. {page} taken by its start alone, the label has another colour')
                hits = alike
            if len(hits)!=1:
                print(f'{r["mpn"]}: no curve {what} from p. {page}: label {c}, {len(hits)} curves fit')
                continue
            done += 1
            pts = sorted(set(hits[0]['points']))
            a,b = pts[0][0],pts[-1][0]
            if what=='Li':
                if abs(a)>.005*b:
                    raise ValueError(f'{r["mpn"]}: the curve starts at {a:g} mA')
                pts[0] = (0.,pts[0][1])
                xs = [float(v) for v in (0,10,20,30,40,50,60,80,100,120,150,200,250,300,400,500,600,700,800,900,1000,1200,1500) if v<=b*1.002]
                pts[-1] = (max(b,xs[-1]),pts[-1][1])
                rows_ = [[sig(x/1e3),sig(y)] for x,y in figvec.sample(pts,xs)]
            else:
                top = max(pts,key=lambda p:p[1])[0]
                xs = sorted({v for v in (m*10.**d for d in range(-1,4) for m in (1.,1.5,2.,3.,5.,7.)) if a*.998<=v<=b*1.002}|{sig(top)})
                pts[0],pts[-1] = (min(a,xs[0]),pts[0][1]),(max(b,xs[-1]),pts[-1][1])
                rows_ = [[x,sig(y/(1e3 if series=='MLJ1608' else 1))] for x,y in figvec.sample(pts,xs,fig['x']=='log',fig['y']=='log')]
            span = '+-3 %' if fig['y']=='log' else f'+-{sig(.01*fig["limits"][3],2):g} uH (1 % of the axis)'
            r.setdefault('curves',{})[what] = (page,rows_,span)
        print(f'{series} p. {page} {what}: {len(traces)} curves, {len(pairs)} labels of the table, {done} given')


def record(series,r,pdf,count,text):
    sheet,maker,kind,case,body,pads,_,rise,temps,rev,_ = SHEETS[series]
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'{maker} {sheet} series data sheet, {rev or "no revision or date"} ({count} pages)')]
    mpn,nh,(code,said) = r['mpn'],r['nh'],r['tol']
    loc = f'p. {r["page"]} table, row {mpn}'
    if maker in ('Chilisin','EMTEK') or series.startswith('VHF'):
        loc = f'p. {r["page"]} table, row {mpn[:mpn.index(r["code"])+len(r["code"])]}'
    warm = 'temperature not stated'
    unclear,gaps,notes = [],[],[]
    if abs(nh/nominal(r['code'])-1)>1e-3:
        unclear.append(dict(kind='document',keys=['inductance_uH'],says=f'the table gives {nh:g} nH, the part number {nominal(r["code"]):g} nH',used=f'the table: {nh:g} nH'))
    pct = sig(100*float(said.split()[0])/nh) if 'nH' in said else float(said.split()[0])
    P = {'inductance_uH':dict(typ=sig(nh/1e3),cond=f'{r["f"]:g} MHz, {warm}; nominal value, tolerance ±{said}',src='sheet',loc=loc),
         'inductance_tolerance_pct':dict(min=-pct,max=pct,cond=f'±{said}, tolerance code {code}',src='sheet',loc=loc),
         'inductance_test_frequency_kHz':dict(typ=sig(r['f']*1e3),cond='',src='sheet',loc=loc)}
    q = ''
    if 'q' in r or 'p' in r:
        at = r.get('u',r['f'])
        P['quality_factor_ratio'] = dict(**({'min':r['q']} if 'q' in r else {}),**({'typ':r['p']} if 'p' in r else {}),cond=f'{at:g} MHz, {warm}',src='sheet',loc=loc)
        q = f'Q {"at least" if "q" in r else "typically"} {r.get("q",r.get("p")):g} at {at:g} MHz, '
    P['dcr_mohm'] = dict(**({'typ':sig(r['d']*1e3)} if 'd' in r else {}),**({'max':sig(r['R']*1e3)} if 'R' in r else {}),cond=f'DC, {warm}'+(f'; the sheet gives {r.get("dt","±30 %")}' if 'R' not in r else ''),src='sheet',loc=loc)
    if 's' in r or 't' in r:
        P['srf_MHz'] = dict(**({'min':r['s']} if 's' in r else {}),**({'typ':r['t']} if 't' in r else {}),cond='self-resonant frequency',src='sheet',loc=loc)
    else:
        gaps.append(dict(key='srf_MHz',reason='the table gives no self-resonant frequency'))
    amps = sig(r.get('i',r.get('k'))/1e3)
    which = 'typ' if series in ('MLZ1608','MLZ2012','CS0201','CS1812','LS0201','LS0402','LCD0603') else 'max'
    if rise:
        says = {'TDK':f'the temperature has risen by {rise:g} °C'+(' (typical, reference value; ambient up to 105 °C)' if series.startswith('MLZ') else ' at most'),'Yanchuang':'the surface warms by 20 °C at thermal equilibrium',
                'Chilisin':'temperature rises by at most 30 °C' if rise==30. else 'temperature rises by 15 °C from 25 °C ambient','EMTEK':'temperature rises by 15 °C above 25 °C ambient','Samsung Electro-Mechanics':'temperature rises by 40 °C from 25 °C ambient'}[maker]
        P['irms_A'] = {which:amps,'cond':f'{says}; board not stated','src':'sheet','loc':loc+'; meaning: '+({'Yanchuang':'p. 4, Rated Current'}.get(maker,'note below the table'))}
    elif 'i' not in r:
        gaps.append(dict(key='irms_A',reason='the sheet rates this part only by its loss of inductance (isat_A), not by its temperature rise'))
    else:
        name = {'LCF0603':'the column Irms Typ.; '}.get(series,'')
        P['rated_current_A'] = {'typ' if series=='LCF0603' else 'max':amps,'cond':'DC, 20 °C ambient; either the inductance falls by 5 % or the temperature rises by 20 °C, the sheet does not say which' if series=='CIH05T' else f'DC; {name}the sheet does not say what the rating is based on','src':'sheet','loc':loc}
        gaps.append(dict(key='irms_A',reason='the rated current (rated_current_A) is set either by loss of inductance or by temperature rise, not said which' if series=='CIH05T' else 'the sheet gives a rated current (rated_current_A) without the temperature rise behind it'))
    if series=='MLJ1608':
        P['rated_current_saturation_A'] = dict(max=sig(r['k']/1e3),cond='DC; the column Isat max.; the sheet does not say which loss of inductance it stands for',src='sheet',loc=loc)
        P['rated_current_saturation_typical_A'] = dict(typ=sig(r['j']/1e3),cond='DC; the column Isat typ., the current at which a typical part reaches the loss of inductance behind Isat max.',src='sheet',loc=loc)
        P['rated_current_temperature_A'] = dict(max=amps,cond='DC; the column Itemp max.; the sheet does not say which temperature rise it stands for',src='sheet',loc=loc)
        amps = min(amps,sig(r['k']/1e3))
        P['rated_current_A'].update(max=amps,cond='DC; the lower of the columns Isat max. and Itemp max.; the sheet does not say what the two are based on')
    drop = DROP.get(series)
    if drop:
        P['isat_A'] = dict(**{'typ' if 'j' in r else 'max':sig(r.get('k',r.get('j'))/1e3)},cond=f'DC; inductance is lower by {drop:g} %'+(' at most' if drop==50. or series.startswith('BSCH') else ' than without current'),src='sheet',loc=loc+'; meaning: note below the table')
    elif 'k' in r:
        gaps.append(dict(key='isat_A',reason='the table gives an Isat (rated_current_saturation_A), but not the loss of inductance it stands for'))
    else:
        gaps.append(dict(key='isat_A',reason='the core is ceramic; the sheet rates no saturation current' if 'ceramic' in kind else 'the core is ferrite, but the sheet rates no saturation current'))
    define(P,drop=drop,rise=rise)
    # where the sheets of Fenghua and Yanchuang state the range
    where = next((f'p. {i}' for i,p in enumerate(text,1) if re.search(r'-\s?(40|55)℃\s?[～~]\s?\+(85|125)℃|perating\s+temperature\s+range|温度区间',p)),'p. 1')
    own = 'self' in ' '.join(SHEETS[series][10]) or maker=='Chilisin'
    P['temperature_min_C'] = dict(min=temps[0],cond='operating temperature',src='sheet',loc=f'{where}, operating temperature')
    P['temperature_max_C'] = dict(max=temps[1],cond='operating temperature'+(', own temperature rise included' if own else ''),src='sheet',loc=f'{where}, operating temperature')
    C = {}
    if r.get('Q'):
        C['quality_factor_vs_frequency'] = dict(x='frequency_MHz',y='quality_factor_ratio',points=r['Q'],cond=f'typical, {warm}; the values of the table',src='sheet',loc=loc,method='table')
    for what,(page,points,span) in r.get('curves',{}).items():
        key,x,y,cond = QUANTITY[what]
        note = None
        if what=='Li':
            L0 = points[0][1]
            level = []
            for d in (10,20,30,50):
                j = next((j for j in range(1,len(points)) if points[j][1]<=L0*(1-d/100)<=points[j-1][1]),None)
                if j:
                    (a,b),(c,e) = points[j-1],points[j]
                    level.append(f'{d} % at {sig(a+(c-a)*(b-L0*(1-d/100))/(b-e) if b>e else a):.3g} A')
            note = f'Below the 0 A value {L0:g} µH by: '+(', '.join(level) if level else 'less than 10 % up to the end of the curve')+'.'
        C[key] = dict(x=x,y=y,points=points,cond=cond,src='sheet',loc=f'p. {page} figure, curve of {mpn}',method='digitized',uncertainty=span,**(dict(note=note) if note else {}))
    size = list(body)
    if size[2] is None:
        size[2] = r['h']
    thick = THICK.get(series)
    if thick:
        t = size[2]
        lo,hi = thick[t] if isinstance(thick,dict) else thick
        size[2] = sig(t+hi)
        P['body_thickness_mm'] = dict(min=sig(t-lo),typ=t,max=size[2],cond='',src='sheet',loc=DRAWN[sheet].split(',')[0].split(';')[0]+', height')
    package = dict(name=case,body_mm=size,pins=dict(TWO_ENDS),src='sheet')
    if pads:
        a,gap,_,w = pads
        x = sig((a+gap)/2,5)
        package['lands_mm'] = [[1,-x,0,a,w],[2,x,0,a,w]]
    else:
        gaps.append(dict(key='lands_mm',reason='the sheet gives no land pattern'))
    largest = maker=='EMTEK' or series in ('CS0201','CS0402','CS0805','CS1008','CS1812','LS0201','LS0805','LS1008')
    package['loc'] = DRAWN[sheet]+('; body: the largest dimensions' if largest else '; body: nominal length and width, largest height')
    if not largest and not thick:
        raise ValueError(f'{series}: nothing says that the height is the largest')
    if 'inductance_vs_current' not in C:
        gaps.append(dict(key='inductance_vs_current',reason='the curve of this part in the DC bias figure could not be told apart' if any(f[2]=='Li' for f in FIGURES.get(series,())) else 'the curve of the sheet is a small picture and is not read' if series[:3]=='CIG' else 'the sheet has no curve of inductance against current'))
    gaps.append(dict(key='loss_model',reason='no loss at large signals is published'))
    if series in ('SCHF100505','SCHF160808','SCHF201209'):
        unclear.append(dict(kind='document',keys=['quality_factor_ratio','inductance_test_frequency_kHz'],says=f'the heading puts least Q before the test frequency, which would read Q {r["f"]:g} at {r["q"]:g} MHz',used=f'the two headings are taken as swapped: Q {r["q"]:g} at {r["f"]:g} MHz'))
    if sheet=='BSCH':
        package['loc'] += {'BSCH00060303':'; pad length from the middle of the overall range 0.75 to 1.05 mm','BSCH00160808':'; the middle of the ranges: gap 0.7 to 0.8, overall 1.8 to 2.0, width 0.6 to 0.8 mm'}.get(series,'; pad length from the middle of the overall range 1.2 to 1.4 mm')
        notes.append('The sheet also draws L and Q of every part against frequency; those curves are not read.')
    if sheet in ('CS','LS'):
        notes.append('The sheet is marked: not for new design.')
    if series in ('MLF1608','MLF2012','MLJ1608'):
        notes.append('The sheet also draws Q against frequency; those curves are not read.')
    if series[:3]=='CIG':
        notes.append('The sheet also draws inductance against frequency and against direct current, on logarithmic axes as small pictures; they are not read.')
    if series=='LCF0603':
        notes.append('The sheet also draws curves of a few values against frequency; they are not read.')
    if series in MISPRINTED and mpn[7] in MISPRINTED[series][1] and not (series=='MLF2012' and 'Lf' in r.get('curves',{})):
        notes.append(f'The figure of L against frequency on p. {MISPRINTED[series][0]} is not read: its tick labels do not fit its grid.')
    family = f'{maker} {series.replace("-"," type ")} {kind}'
    res = P['dcr_mohm']
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer=maker,**{'class':'inductor'},status='research record',
                summary=f'{family}, {f"{nh/1e3:g} uH" if nh>=1e3 else f"{nh:g} nH"} ±{said}, {q}{amps:g} A, {res.get("max",res.get("typ")):g} mohm {"maximum" if "max" in res else "typical"}, {case}',family=family,
                variants=[f'{mpn}: tolerance code {code}'],sources=src,package=package,params=P,**(dict(curves=C) if C else {}),gaps=gaps,**(dict(ambiguities=unclear) if unclear else {}),
                notes=notes+['Generated by partgen_small_inductors.py.'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',nargs='*',default=[])
    ap.add_argument('--part',action='append',default=[],help='also write this part into the library')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    a = ap.parse_args(argv)
    failed = 0
    for series in a.series or SHEETS:
        pdf = Path(a.cache)/f'{SHEETS[series][0]}.pdf'
        pages = [p for p in pages_of(pdf)]
        flat = re.sub(r'\s+',' ',' '.join(pages))+re.sub(r'\s+',' ',subprocess.run(['pdftotext',str(pdf),'-'],check=True,capture_output=True).stdout.decode())
        absent = [s for s in [SHEETS[series][9] or '']+SHEETS[series][10] if s not in flat]
        if absent:
            raise ValueError(f'{series}: not in the sheet: {absent}')
        found,odd = rows(series,pages)
        print(f'{series}: {len(found)} parts; lines not read: {odd}')
        curves(series,pdf,found)
        for r in found:
            try:
                rec = record(series,r,pdf,sum(bool(p.strip()) for p in pages),pages)
                bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
                if bad:
                    raise ValueError('; '.join(bad))
            except (ValueError,KeyError,IndexError,TypeError) as e:
                failed += 1
                print(f'{r["mpn"]}: FAILED {type(e).__name__} {e}')
                continue
            chosen.write(a.out,rec,a.part)
    return 1 if chosen.absent(a.part) or failed else 0


if __name__=='__main__':
    sys.exit(main())
