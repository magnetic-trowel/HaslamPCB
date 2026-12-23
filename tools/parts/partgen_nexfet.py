# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for TI NexFET power MOSFETs from TI's data sheet and PSpice model.

    python partgen_nexfet.py CACHE_DIR PART [PART ...] [--out records/mosfet] [--spice]

CACHE_DIR holds, per part, `csd….pdf` (data sheet), `CSD….html` (product page) and the unpacked
PSpice zip in `models/<zip>/` beside `models/<zip>.zip`. Nothing is downloaded and nothing from
the cache is committed.

The electrical table is parsed from the sheet; the curves are read from its vector figures
(figvec.py). What the text does not give reliably is declared per part in PARTS: the package
(pinout and land drawing, looked at by eye, since the same package carries different pinouts)
and the page 1 ratings, whose two-column layout interleaves. Each declared rating must occur on
page 1 or the part is refused. Curves are compared with the table and every disagreement above
10 % is written into the record.

--spice then runs the model (spicefet.py, needs ngspice) and stores what it measures.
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

import figvec
import _haslam  # noqa: F401
from haslam.parts import library as partlib
import spicefet


def _so8(xs,ws,hs,xf,wf,xp,wp,hp,pitch):
    """Pins 1-4 down the left, 5-8 up the right as fingers of the pad, land 9."""
    ys = [(i-1.5)*pitch for i in range(4)]
    rows = [[i+1,xs,ys[i],ws,hs] for i in range(4)]+[[5+i,xf,ys[3-i],wf,hs] for i in range(4)]+[[9,xp,0,wp,hp]]
    return [[r[0]]+[round(v,4) for v in r[1:]] for r in rows]


_N8 = {'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D','9':'D (exposed drain pad)'}
_P8 = {'1':'D','2':'D','3':'D','4':'G','5':'S','6':'S','7':'S','8':'S','9':'S (exposed source pad)'}
_ONE = 'The exposed pad is one copper shape: land 9 is its body and lands 5-8 are its fingers, so they abut.'
_TURNED = 'Pin 1 at top left, y down (the drawing is turned 180 degrees). '+_ONE
_Q3A = _so8(-1.55,.6,.3,1.5325,.635,.3275,1.775,2.45,.65)
_Q5B = _so8(-2.77,1.372,.71,3.161,.59,.941,3.85,4.52,1.27)


def q3a(outline,pattern,polarity='N',drawing='7.2 Q3A Recommended PCB Pattern'):
    return dict(name=f'Q3A (VSONP DNH, SON 3.3 x 3.3 mm, 8 pins + exposed {"drain" if polarity=="N" else "source"} pad)',
        body_mm=[3.0,3.15,.9],pins=_N8 if polarity=='N' else _P8,lands_mm=_Q3A,src='ds',
        loc=f'body_mm = [x, y, height] in land coordinates: moulded body 2.9-3.1 by 3.05-3.25 without flash, 3.5 max over the leads, '
            f'0.9 max high (package outline, p. {outline}). Lands from {drawing}, p. {pattern}: pins 1-4 0.600 x 0.300 at pitch 0.650, '
            f'centred 1.550 left of the package centre; pad body 1.775 x 2.450 from 0.560 left of it, with 0.635 x 0.300 fingers. '
            f'These are solder mask openings (the drawing puts metal under the mask). Pin 1 at top left, y down, as drawn. {_ONE} Pin functions from the Top View on p. 1.')


def q5b(outline,pattern):
    return dict(name='Q5B (VSON-CLIP DNK, SON 5 x 6 mm, 8 pins + exposed drain pad)',body_mm=[6.0,5.0,1.05],pins=_N8,lands_mm=_Q5B,src='ds',
        loc=f'body_mm = [x, y, height] in land coordinates: E1 6.00 nom across the pin rows, D1 5.00 nom, A 1.05 max (7.1 Q5B Package Dimensions, p. {outline}). '
            f'Lands from 7.2 Recommended PCB Pattern, p. {pattern}: pins 1-4 1.372 x 0.710 at pitch 1.270, drain copper 4.440 x 4.520 with 0.590-deep fingers, '
            f'1.100 gap; drain edges 3.456 and 0.984 from the centre line. {_TURNED} Pin functions from the Top View on p. 1.')


def q5a(outline,pattern):
    return dict(name='Q5A (VSONP DQJ, SON 5 x 6 mm, 8 pins + exposed drain pad)',body_mm=[5.75,4.9,1.1],pins=_N8,
        lands_mm=_so8(-2.7525,.7,.65,2.7875,.63,.3375,4.27,4.46,1.27),src='ds',
        loc=f'body_mm = [x, y, height] in land coordinates: E1 5.75 nom, D1 4.90 nom, A 1.10 max; lead span E 6.00 nom (7.1 Q5A Package Dimensions, p. {outline}). '
            f'Lands from the MIN column of 7.2 Recommended PCB Pattern, p. {pattern}, the only column whose dimensions close (4 x F4 + 3 x F5 = 4 x 0.65 + 3 x 0.62 = F3 = 4.46, '
            f'pitch 1.27; the MAX column does not): F1 6.205 overall, F7 0.70 deep source and gate lands, F6 0.63 drain fingers, F10 4.90 drain copper. {_TURNED} Pin functions from the Top View on p. 1.')


def q5a_2025(outline,pattern):
    return dict(name='Q5A (VSONP DQJ, SON 5 x 6 mm, 8 pins + exposed drain pad)',body_mm=[5.75,4.9,1.1],pins=_N8,
        lands_mm=_so8(-2.753,.75,.675,2.7995,.655,.3245,4.295,4.485,1.27),src='ds',
        loc=f'body_mm = [x, y, height] in land coordinates: body 5.7-5.8 by 4.8-5.0, 5.9-6.1 over the leads, 1.10 max high (DQJ0008A package outline, p. {outline}). '
            f'Lands from the DQJ0008A example board layout (drawing 4218866/C, 02/2025), p. {pattern}: pins 1-4 0.750 x 0.675 at pitch 1.270, centred 2.753 left of the package centre; '
            f'drain copper 4.950 x 4.485 from 1.823 left of it, with 0.655 x 0.675 fingers. Pin 1 at top left, y down, as drawn. {_ONE} Pin functions from the Top View on p. 1.')


_Q2P = dict(name='Q2 (WSON DQK, SON 2 x 2 mm, 6 pins + exposed source and drain pads)',body_mm=[2.0,2.0,.8],
    pins={'1':'S','2':'S','3':'G','4':'D','5':'S','6':'S','7':'D (exposed drain pad)','8':'S (exposed source pad)'},
    lands_mm=[[1,-.9225,-.65,.455,.4],[2,-.9225,0,.455,.4],[3,-.9225,.65,.455,.4],[4,.9225,.65,.455,.4],[5,.9225,0,.455,.4],
              [6,.9225,-.65,.455,.4],[7,.096,.65,.85,.4],[8,0,-.325,1.1,1.05]],src='lands',
    loc='body_mm = [x, y, height] in land coordinates: 2.0 x 2.0 nom, 0.80 max high (DQK mechanical drawing in the CSD25310Q2 data sheet, p. 13). That sheet has no land pattern; '
        'the lands are 7.2 Recommended PCB Pattern, p. 9, of the CSD17313Q2 data sheet, the same DQK package. Pin functions and which pad is which from the Top View on p. 1 of the CSD25310Q2 sheet: '
        'unlike CSD17313Q2, pins 1, 2, 5, 6 and the large pad (land 8) are SOURCE, pin 4 and the small pad (land 7) are DRAIN. Pin 1 at top left, y down.')

def q5b_2021(outline,pattern):
    return dict(name='Q5B (VSON-CLIP DNK, SON 5 x 6 mm, 8 pins + exposed drain pad)',body_mm=[6.0,5.0,1.0],pins=_N8,
        lands_mm=_so8(-2.82,.76,.41,2.87,.66,.75,3.58,4.0,1.27),src='ds',
        loc=f'body_mm = [x, y, height] in land coordinates: 5.9-6.1 by 4.9-5.1, 1.0 max high (DNK0008A package outline, p. {outline}). '
            f'Lands from the DNK0008A example board layout (drawing 4226669/A, 04/2021), p. {pattern}: pins 1-4 0.760 x 0.410 at pitch 1.270, centred 2.820 left of the package centre; '
            f'drain copper 4.240 long from 1.040 left of it, body 3.580 x 4.000 with 0.410 wide fingers (the two 0.369 x 0.700 tie-bar tabs at its left corners are left out). '
            f'These are solder mask openings, smaller than the lands of the older Q5B sheets. Pin 1 at top left, y down, as drawn. {_ONE} Pin functions from the Top View on p. 1.')


def q5(outline,pattern):
    return dict(name='Q5 (VSON-CLIP DQH, SON 5 x 6 mm, 8 pins + exposed drain pad)',body_mm=[6.0,5.0,1.05],pins=_N8,
        lands_mm=_so8(-2.795,.81,.41,2.795,.81,.38,4.02,4.42,1.27),src='ds',
        loc=f'body_mm = [x, y, height] in land coordinates: 5.9-6.1 by 4.9-5.1, 1.05 max high (DQH0008A package outline, p. {outline}). '
            f'Lands from the DQH0008A example board layout (drawing 4223292/A, 10/2016), p. {pattern}: pins 1-4 0.810 x 0.410 at pitch 1.270, centred 2.795 left of the package centre; '
            f'drain body 4.020 x 4.420 ending 2.390 right of it, then 0.810 x 0.410 fingers. These are solder mask openings. Pin 1 at top left, y down, as drawn. {_ONE} Pin functions from the Top View on p. 1.')


def q3(outline,pattern):
    return dict(name='Q3 (VSON-CLIP DQG, SON 3.3 x 3.3 mm, 8 pins + exposed drain pad)',body_mm=[3.3,3.3,1.1],pins=_N8,
        lands_mm=_so8(-1.435,.63,.5,1.545,.41,.39,1.9,2.45,.65),src='ds',
        loc=f'body_mm = [x, y, height] in land coordinates: E 3.30 nom, D 3.30 nom, A 1.10 max (7.1 Q3 Package Dimensions, p. {outline}). '
            f'Lands from 7.2 Recommended PCB Pattern, p. {pattern}: 3.500 overall, pins 1-4 0.630 x 0.500 at pitch 0.650, 0.560 gap, drain body 1.900 x 2.450 with 0.410-deep fingers. '
            f'Pin 1 at top left, y down (the drawing is turned 90 degrees clockwise). {_ONE}')


def q2n(outline,pattern):
    return dict(_Q2P,pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D','7':'S (exposed source pad)','8':'D (exposed drain pad)'},src='ds',
        loc=f'body_mm = [x, y, height] in land coordinates: E 2.0, D 2.0, A 0.80 max (7.1 Q2 Package Dimensions, p. {outline}). Lands from 7.1.1 Recommended PCB Pattern, p. {pattern}: '
            f'six 0.455 x 0.400 lands, pitch 0.650, rows 2.300 overall; drain pad 1.100 x 1.050 with 0.145 gaps; source pad 0.850 x 0.400. Pin functions from the Top View on p. 1. '
            f'Pin 1 at top left, y down (the drawing is turned 90 degrees clockwise).')


# ratings: page 1. id = package, silicon at TC 25 C, on the 1 in2 board; eas = (J, A).
PARTS = {
 'CSD16570Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM132',tina='SLPM200',vgs=(-20,20),id=(100,456,59),idm=400,pd=(3.2,195),eas=(.480,98),ja=40),
 'CSD17570Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM136',tina='SLPM206',vgs=(-20,20),id=(100,407,53),idm=400,pd=(3.2,None),eas=(.450,90),ja=40),
 'CSD17576Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM127',tina=None,vgs=(-20,20),id=(100,184,30),idm=400,pd=(3.1,125),eas=(.115,48),ja=40),
 'CSD17577Q5A':dict(polarity='N',package=q5a(8,9),zip='SLPM140',tina='SLPM216',vgs=(-20,20),id=(60,83,22),idm=280,pd=(3,53),eas=(.039,28),ja=40),
 'CSD17579Q3A':dict(polarity='N',package=q3a(8,9),zip='SLVMAK8',tina='SLPM217',vgs=(-20,20),id=(20,39,11),idm=106,pd=(2.5,29),eas=(.014,17),ja=50),
 'CSD17579Q5A':dict(polarity='N',package=q5a(8,9),zip='SLPM344',tina=None,vgs=(-20,20),id=(25,46,14),idm=105,pd=(3.1,36),eas=(.0145,17),ja=40),
 'CSD17581Q5A':dict(polarity='N',package=q5a_2025(12,13),zip='SLPM342',tina=None,vgs=(-20,20),id=(60,123,24),idm=256,pd=(3.1,83),eas=(.076,39),ja=40,
    notes=["TI's PSpice file for this part is its CSD17581Q3A file under another name, which itself is close to the CSD17577Q3A: rated charges are about twice the simulated ones and its on-resistance is high. Do not use the model for switching."]),
 'CSD18502Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM055',tina=None,vgs=(-20,20),id=(100,204,26),idm=400,pd=(3.2,156),eas=(.387,88),ja=40),
 'CSD18509Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM128',tina='SLPM218',vgs=(-20,20),id=(100,299,38),idm=400,pd=(3.1,195),eas=(.345,83),ja=40),
 'CSD18512Q5B':dict(polarity='N',package=q5b_2021(12,13),zip='SLPM328',tina=None,vgs=(-20,20),id=(100,211,32),idm=400,pd=(3.1,139),eas=(.205,64),ja=40),
 'CSD18513Q5A':dict(polarity='N',package=q5a_2025(12,13),zip='SLPM329',tina=None,vgs=(-20,20),id=(100,124,22),idm=400,pd=(3.1,96),eas=(.106,46),ja=40),
 'CSD18514Q5A':dict(polarity='N',package=q5a_2025(12,13),zip='SLPM327',tina=None,vgs=(-20,20),id=(50,89,18),idm=237,pd=(3.1,74),eas=(.055,33),ja=40),
 'CSD18537NQ5A':dict(polarity='N',package=q5a(9,10),zip='SLPM185',tina='SLPM226',vgs=(-20,20),id=(50,54,11),idm=151,pd=(3.2,75),eas=(.055,33),ja=40),
 'CSD19502Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM097',tina='SLPM163',vgs=(-20,20),id=(100,157,17),idm=400,pd=(3.1,195),eas=(.274,74),ja=40,
    notes=["The PSpice Cgs is a table capacitor (subcircuit cgs) whose sensing capacitor sits on the drain node, so its current follows dVDS/dt instead of dVGS/dt and acts as gate-drain capacitance. The same file structure in TI's CSD19533Q5A, CSD18504Q5A and others uses a plain Cgs capacitor. Do not use the model for gate charge or switching; its on-resistance and threshold are sound.","The EC Coss and Crss (925 and 17 pF, stated at VDS 40 V) match Figure 5 at 80 V, not at 40 V, where it reads 1580 and 28.9 pF. The curve is the one closer to the rated Qoss."]),
 'CSD16321Q5':dict(polarity='N',package=q5(13,14),zip='SLIM298',tina=None,vgs=(-8,10),id=(100,177,29),idm=400,pd=(3.1,113),eas=(.218,66),ja=40,warm=8),
 'CSD17571Q2':dict(polarity='N',package=q2n(8,9),zip='SLPM092',tina=None,vgs=(-20,20),id=(22,None,7.6),idm=39,pd=(2.5,None),eas=(.0072,12),ja=50),
 'CSD17573Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM126',tina='SLPM207',vgs=(-20,20),id=(100,332,43),idm=400,pd=(3.2,195),eas=(.289,76),ja=40),
 'CSD17575Q3':dict(polarity='N',package=q3(8,9),zip='SLPM125',tina='SLPM214',vgs=(-20,20),id=(60,182,27),idm=240,pd=(2.8,108),eas=(.115,48),ja=45),
 'CSD17578Q3A':dict(polarity='N',package=q3a(8,9),zip='SLVMAL2',tina='SLPM208',vgs=(-20,20),id=(20,54,14),idm=142,pd=(2.5,37),eas=(.024,22),ja=50),
 'CSD18511Q5A':dict(polarity='N',package=q5a_2025(12,13),zip='SLPM304',tina=None,vgs=(-20,20),id=(100,159,27),idm=400,pd=(3.1,104),eas=(.157,56),ja=40),
 'CSD18531Q5A':dict(polarity='N',package=q5a(9,10),zip='SLPM043',tina='SLPM219',vgs=(-20,20),id=(100,134,19),idm=400,pd=(3.8,156),eas=(.224,67),ja=40,tj=175),
 'CSD18532Q5B':dict(polarity='N',package=q5b_2021(13,14),zip='SLPM054',tina='SLPM220',vgs=(-20,20),id=(100,172,23),idm=400,pd=(3.2,156),eas=(.320,80),ja=40),
 'CSD18533Q5A':dict(polarity='N',package=q5a(8,9),zip='SLPM048',tina='SLPM222',vgs=(-20,20),id=(100,103,17),idm=267,pd=(3.2,116),eas=(.140,53),ja=40),
 'CSD19534Q5A':dict(polarity='N',package=q5a(9,10),zip='SLPM119',tina='SLPM324',vgs=(-20,20),id=(50,44,10),idm=137,pd=(3.2,63),eas=(.055,33),ja=40),
 'CSD17581Q3A':dict(polarity='N',package=q3a(8,9),zip='SLPM343',tina=None,vgs=(-20,20),id=(60,101,21),idm=154,pd=(2.8,63),eas=(.076,39),ja=45,
    notes=["TI's PSpice file for this part is its CSD17577Q3A netlist with three values changed (RSP, KT1, NCH): same width, diode and capacitances, although this part is rated about twice the gate and output charge. Do not use the model for switching; its on-resistance is high too."]),
 'CSD18504Q5A':dict(polarity='N',package=q5a_2025(13,14),zip='SLPM042',tina='SLPM088',vgs=(-20,20),id=(50,75,15),idm=275,pd=(3.1,77),eas=(.092,43),ja=40),
 'CSD18510Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM319',tina='SLPM321',vgs=(-20,20),id=(100,300,42),idm=400,pd=(3.1,156),eas=(.328,81),ja=40),
 'CSD18534Q5A':dict(polarity='N',package=q5a(8,9),zip='SLPM058',tina='SLPM223',vgs=(-20,20),id=(50,69,13),idm=229,pd=(3.1,77),eas=(.080,40),ja=40),
 'CSD18543Q3A':dict(polarity='N',package=q3a(8,9),zip='SLPM286',tina='SLPM313',vgs=(-20,20),id=(35,60,12),idm=156,pd=(2.8,66),eas=(.055,33),ja=45),
 'CSD19532Q5B':dict(polarity='N',package=q5b(8,9),zip='SLPM094',tina='SLPM230',vgs=(-20,20),id=(100,140,17),idm=400,pd=(3.1,195),eas=(.274,74),ja=40,
    notes=["The PSpice Cgs is a table capacitor (subcircuit cgs) whose sensing capacitor sits on the drain node, so its current follows dVDS/dt instead of dVGS/dt: about 1.5 nF acts as gate-drain capacitance. The same file structure in TI's CSD19533Q5A, CSD18504Q5A and others uses a plain Cgs capacitor. Do not use the model for gate charge or switching; its on-resistance, threshold and Coss are sound."]),
 'CSD19533Q5A':dict(polarity='N',package=q5a(9,10),zip='SLPM103',tina='SLPM306',vgs=(-20,20),id=(100,75,13),idm=231,pd=(3.2,96),eas=(.106,46),ja=40),
 'CSD19538Q3A':dict(polarity='N',package=q3a(10,11,drawing='the DNH0008A example board layout'),zip='SLPM184',tina=None,vgs=(-20,20),id=(15,14,4.9),idm=37,pd=(2.8,23),eas=(.0081,12.7),ja=45,
    notes=['Reel size: page 1 says 3000 pcs for the 13-inch reel, the package option addendum in the same file says 2500.']),
 'CSD25310Q2':dict(polarity='P',package=_Q2P,zip='SLPM105',tina=None,vgs=(-8,8),id=(20,None,9.6),idm=48,pd=(2.9,None),eas=None,ja=43,
    lands=('CSD17313Q2','csd17313q2.pdf','SLPS260E - MARCH 2010 - REVISED SEPTEMBER 2015'),
    notes=['VGS is limited to +/-8 V: a 12 V gate drive exceeds the rating.','Pinout differs from the N-channel CSD17313Q2 in the same package: source and drain pins and pads are exchanged.']),
 'CSD25402Q3A':dict(polarity='P',package=q3a(8,9,'P'),zip='SLPM096',tina=None,vgs=(-12,12),id=(35,76,15),idm=148,pd=(2.8,69),eas=None,ja=45,
    notes=['Pinout differs from the N-channel Q3A parts in the same package (e.g. CSD18543Q3A): pins 1-3 drain, pad and pins 5-8 source.']),
}
EXACT = 'vector path vertices read from the PDF figure (tools/research/converter/figvec.py), axes fitted to the grid lines; '
LIN,LOG = EXACT+'about +/-0.3 % of full scale',EXACT+'about +/-1 % of value on the log axis'
GRID = [0,.25,.5,.75,1,1.5,2,2.5,3,3.5,4,5,6,7,7.5,8,8.5,9,9.5,10,10.5,11,12,13.5,14,15,16,18,20,22,24,25,26,28,30,33,36,40,45,48,50,55,60,65,70,75,80,85,90,95,100]


def sig(x,n=4):
    return float(f'{x:.{n}g}')


def volts(v):
    """10 -> '10V', 2.5 -> '2V5' (parameter names carry no dot)."""
    return f'{v:g}V' if v%1==0 else f'{v:g}'.replace('.','V')


def page(pdf,n,layout=True):
    text = subprocess.run(['pdftotext',*(['-layout'] if layout else []),'-f',str(n),'-l',str(n),str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    return re.sub('[\u2212\u2013]','-',text).replace('\u2126','\u03a9').replace('\u00b5','\u03bc').replace('\u0192','f').replace('RqJ','R\u03b8J').replace('R \u03b8J','R\u03b8J')   # one minus, ohm, micro sign, f, theta


def electrical(text):
    """The electrical table as {name: [magnitudes in column order]}, plus the test conditions.

    Magnitudes: P-channel sheets print negatives, and the record's polarity carries the sign."""
    number = re.compile(r'^-?\d+(?:\.\d+)?$')
    rows,cond,rds = {},{},[]
    names = dict(ciss='CISS',coss='COSS',crss='CRSS',rg='RG',qg='QG',qgd='QGD',qgs='QGS',qgth=r'QG\(TH\)',qoss='QOSS',vth=r'VGS\(TH\)',gfs='GFS',bv='BVDSS',
                 idss='IDSS',igss='IGSS',tdon=r'TD\(ON\)',tr='TR',tdoff=r'TD\(OFF\)',tf='TF',vsd='VSD',qrr='QRR',trr='TRR')
    text = re.sub('(static|dynamic|diode) characteristics',lambda m:m[0].upper(),text,flags=re.I)
    text = re.sub(r'VDS=','VDS =',text)
    body = text[text.index('STATIC CHARACTERISTICS'):]
    body = re.split('Thermal (?:Information|Characteristics)',body,flags=re.I)[0]
    for line in body.splitlines():
        cells = [c for c in re.split(r'\s{2,}',line.strip()) if c]
        cells = [x for c in cells for x in (c.split() if re.fullmatch(r'[\d. -]+',c) else [c])]
        if not cells:
            continue
        values = []
        for c in reversed(cells):
            if number.match(c):
                values.insert(0,abs(float(c)))
            elif values:
                break
        m = re.search(r'VGS = -?([\d.]+) ?V, IDS? = -?([\d.]+) ?A',line)
        if m and len(values)==2 and not cells[0].startswith(('td','tr','VSD')):
            rds.append((float(m[1]),float(m[2]),*values))
            continue
        for k,pattern in names.items():
            if re.match(pattern+'$',cells[0].split(' ')[0],re.I) and values:
                if k=='qg':
                    g = re.search(r'\(-?([\d.]+) ?V\)',line)
                    rows.setdefault('qg',[]).append((float(g[1]),*values))
                else:
                    rows[k] = values
    flat = re.sub(r'\s+',' ',body)
    dynamic,diode = flat[flat.index('DYNAMIC'):flat.index('DIODE CHAR')],flat[flat.index('DIODE CHAR'):]
    first = lambda pattern,s:tuple(float(v) for v in re.search(pattern,s).groups())
    v = r'-?([\d.]+) ?V'
    a = r'-?([\d.]+) ?A'
    cond['cap'] = first(rf'VGS = 0 ?V, VDS = {v}',dynamic)[0]
    cond['q'] = first(rf'(?:VDS = {v}, IDS? = {a})(?! ?,? ?RG)',dynamic)
    cond['qoss'] = first(rf'VDS = {v}, VGS = 0 ?V',dynamic)[0]
    cond['sw'] = first(rf'VDS = {v}, VGS = (?!0 ?V){v}',dynamic)+first('RG = ([\\d.]+)',dynamic)
    cond['gfs'] = first(rf'gfs .*?VDS = {v}, IDS? = {a}',flat)
    cond['rr'] = first(rf'V[DS]+ ?= {v}, IF = {a}',diode)+first(r'di/dt = ([\d.]+) ?A/.s',diode)
    cond['idss'] = first(rf'IDSS .*?VDS = {v}',flat)[0]
    cond['igss'] = first(r'IGSS .*?VGS = [±+-]?([\d.]+)(?:/-[\d.]+)? ?V',flat)[0]
    missing = [k for k in names if k not in rows]
    if missing or len(rds)<2:
        raise ValueError(f'electrical table: missing {missing}, RDS(on) rows {rds}')
    return rows,cond,rds


def model_facts(lib):
    """Package and diode numbers of a NexFET netlist (literal or .param arithmetic)."""
    text = Path(lib).read_text(errors='replace').upper()
    text = re.sub(r'\n\+',' ',text.replace('\r',''))
    text = '\n'.join(l for l in text.splitlines() if not l.startswith('*'))
    env = {}
    def value(s):
        s = re.sub(r'(?<![A-Z\d.])(\d+\.?\d*(?:E[+-]?\d+)?|\.\d+(?:E[+-]?\d+)?)',lambda m:m[0].lower(),s.strip('{} '))
        for k in sorted(env,key=len,reverse=True):
            s = re.sub(rf'\b{k}\b',repr(env[k]),s)
        if not re.fullmatch(r'[\d.e+\-*/() ]+',s):
            raise ValueError(s)
        return float(eval(s,{'__builtins__':{}}))   # digits and arithmetic only, checked above
    for k,s in re.findall(r'\.PARAM\s+(\w+)\s*=?\s*(\{[^}]*\}|\S+)',text):
        env[k] = value(s)
    def element(names):
        for l in text.splitlines():
            m = re.match(rf'({names})\s+\S+\s+\S+\s+(RTEMP\s+)?(\{{[^}}]*\}}|\S+)',l.strip())
            if m:
                return value(m[3])
    diode = re.search(r'\.MODEL\s+DBD\s+D\s*\(([^)]*)\)',text)[1]
    diode = {k:v for k,v in re.findall(r'(\w+)\s*=\s*(\S+)',diode)}
    area = re.search(r'^\s*DBD\s+\S+\s+\S+\s+DBD[ \t]*(\{[^}]*\})?',text,re.M)[1]
    rt = re.search(r'\.MODEL\s+RTEMP\s+RES\s*\(\s*TC1\s*=\s*(\{[^}]*\}|\S+)\s+TC2\s*=\s*(\{[^}]*\}|[^\s)]+)',text)
    head = Path(lib).read_text(errors='replace')
    date = re.search(r'\* *Date: *(\S+)',head)
    version = re.search(r'\* *Model Version: *(.+?)\s*$',head,re.M)
    return dict(rg=element('RGG'),lg=element('LGG'),ls=element('LSS|L'),ld=element('LDD'),rdd=element('RDD'),tc=(value(rt[1]),value(rt[2])),
                bv=float(diode['BV']) if 'BV' in diode else None,tt=float(diode['TT']) if 'TT' in diode else None,
                card=', '.join(f'{k} {diode[k].lower()}' for k in ('IS','N','RS') if k in diode)+(f', area {value(area):.4g}' if area else ''),
                date=date[1] if date else 'undated',version=version[1] if version else 'no version line')


def trace(fig,want=None):
    """The one curve of a figure, or the one whose legend starts with `want`; x ascending, no repeated x."""
    traces = [t for t in fig['traces'] if not (len(t['points'])==5 and t['points'][0]==t['points'][-1])]
    if want:
        clean = lambda s:re.sub(r'\s','',s.replace('−','-').replace('º','°').replace('q','°'))
        colours = [c for c,l in fig['legend'] if clean(l).startswith(want)]
        if len(colours)!=1:
            raise ValueError(f'{want}: legend {fig["legend"]}')
        traces = [t for t in traces if t['colour']==colours[0]]
    if len(traces)!=1:
        raise ValueError(f'{want}: {len(traces)} traces')
    out = []
    for x,y in sorted(traces[0]['points']):
        if not out or x-out[-1][0]>=1e-6:
            out.append((x,y))
    return out


def at(points,x):
    p = np.array(points)
    return float(np.interp(x,p[:,0],p[:,1]))


def inverse(points,y):
    p = np.array(sorted((b,a) for a,b in points))
    return float(np.interp(y,p[:,0],p[:,1]))


def charge(points,v,energy=False):
    x = np.linspace(0,v,4001)
    y = np.interp(x,*np.array(points).T)*(x if energy else 1)
    return float(np.sum((y[1:]+y[:-1])*np.diff(x))/2)


def record(mpn,cache):
    f = PARTS[mpn]
    n = f['polarity']=='N'
    pdf,html = cache/f'{mpn.lower()}.pdf',cache/f'{mpn}.html'
    sha = lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    front = page(pdf,1)
    tp = next(k for k in (2,3,4) if re.search('static characteristics\\s*$',page(pdf,k),re.I|re.M))   # the electrical table
    p3,p4 = page(pdf,tp),page(pdf,tp+1)
    ec,cond,rds = electrical(p3)
    problems = []
    for v in (*f['id'],f['idm'],*f['pd'],f['ja'],*((sig(f['eas'][0]*1e3),f['eas'][1]) if f['eas'] else ()),f['vgs'][1]):
        if v is not None and not re.search(rf'(?<![\d.]){v:g}(?:\.0)?(?![\d]|\.\d)',front):
            problems.append(f'{v:g} is not on page 1')
    if problems:
        raise ValueError(f'{mpn}: {problems}')
    revision = ' '.join(re.search(r'(SLPS\d+[A-Z]?)\s*-\s*([A-Z]+ \d{4}(?:\s*-\s*REVISED [A-Z]+ \d{4})?)',re.sub(' +',' ',p3+p4+page(pdf,2))).group(0).split())
    whole = subprocess.run(['pdftotext','-layout',str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    addendum = re.search(r'PACKAGE OPTION ADDENDUM\s+www\.ti\.com\s+(\S+)',whole)[1]
    variants = [dict(mpn=m[1],note=f'{m[3]} pcs, {m[4].lower()} tape and reel; {m[2]} (package option addendum)')
                for m in re.finditer(r'^ *(CSD\w+) +(Active|NRND|Obsolete) +.*?\| \d+ +(\d+) \| (LARGE|SMALL) T&R',whole,re.M)]
    prefix = '4-' if re.search(r'Figure 4-5\.',whole) else ''
    section = '4' if prefix else '5'
    # Figures 2.. in reading order; blocks without axes are not figures.
    figs = [(pg,g) for pg in (tp+1,tp+2,tp+3) for g in figvec.figures(str(pdf),pg) if 'x None, y None' not in g.get('error','')]
    if len(figs)!=(11 if f['eas'] else 10):
        raise ValueError(f'{mpn}: {len(figs)} figures on pages {tp+1}-{tp+3}')
    last = len(figs)+1
    fig = lambda k:figs[k-2][1]
    where = lambda k:f'Figure {prefix}{k}, p. {figs[k-2][0]}'
    name = lambda k:f'Figure {prefix}{k}'
    vds = ec['bv'][0]
    primary = 4.5 if any(r[0]==4.5 for r in rds) else min(r[0] for r in rds)
    rds = sorted(rds,key=lambda r:(r[0]!=primary,r[0]))
    v0,current,t0,m0 = rds[0]
    qv,qi = cond['q']
    C,notes = {},[]
    def curve(key,x,y,points,condition,k,uncertainty,**more):
        pts = [[sig(max(a,0) if abs(a)<2e-3 else a),sig(max(b,0) if abs(b)<3e-3 else b)] for a,b in points]
        pts = [q for k,q in enumerate(pts) if not k or q[0]>pts[k-1][0]]   # vertices closer than the rounding
        C[key] = dict(x=x,y=y,points=pts,cond=condition,method='digitized',src='ds',loc=where(k),uncertainty=uncertainty,**more)
    minus = '' if n else '-'
    label = lambda v:f'VGS={minus}{v:g}V'
    # RDS(on) against temperature, primary drive first.
    vt = f.get('warm',v0)   # the gate drive the temperature figure is drawn at
    drives = [vt] if vt!=v0 else [v0]+[r[0] for r in rds[1:] if any(re.sub(r'[\s]','',l.replace('−','-')).startswith(label(r[0])) for _,l in fig(8)['legend'])]
    warm = {}
    for v in drives:
        warm[v] = trace(fig(8),label(v) if vt==v0 else None)
        if abs(at(warm[v],25)-1)>.03:
            raise ValueError(f'{mpn}: {name(8)} is {at(warm[v],25):.3f} at 25 C')
        curve('rds_on_vs_temperature'+('' if v==vt else '_vgs'+volts(v)),'temperature_C','rds_on_normalized_ratio',warm[v],
              f'VGS {v:g} V, ID {current:g} A; x = case temperature TC; normalized to 25 C',8,LIN)
    cap = {}
    for k,key,what in (('Coss','capacitance_vs_vds','Coss = Cds + Cgd'),('Ciss','ciss_vs_vds','Ciss = Cgd + Cgs'),('Crss','crss_vs_vds','Crss = Cgd')):
        full = cap[k] = trace(fig(5),k+'=')
        thin = full
        if len(full)>100:
            thin = [tuple(q) for q in figvec.sample(full,[full[0][0]]+[g for g in GRID if full[0][0]<g<full[-1][0]]+[full[-1][0]],logy=True)]
            worst = max(abs(at(thin,x)/y-1) for x,y in full)
            if worst>.06:
                notes.append(f'{key}: the printed trace is thinned to {len(thin)} points; linear interpolation between them is up to {worst:.0%} off the trace.')
        rated,got = ec[k.lower()][0],at(full,cond['cap'])
        note = f"at {cond['cap']:g} V the curve reads {got:.3g} pF vs EC typ {rated:g}"
        if full[0][0]>.01:
            note += f'; the printed trace starts at {full[0][0]:.2f} V'
        if abs(got/rated-1)>.1:
            note += f' ({got/rated-1:+.0%}: the figure and the table disagree)'
        curve(key,'vds_V',k.lower()+'_pF',thin,what+'; the figure states no bias or frequency; the EC rows are at VGS 0 V, f 1 MHz',5,LOG,note=note)
    gate = trace(fig(4))
    qgd,qgs = ec['qgd'][0],ec['qgs'][0]
    plateau = at(gate,qgs+qgd/2)
    says = lambda v,t:(f'{inverse(gate,v):.3g} nC at {v:g} V (EC {t:g} typ)' if v<=gate[-1][1]+.01 else
                       f'the trace ends at {gate[-1][1]:.2f} V, {gate[-1][0]:.3g} nC (EC {t:g} typ at {v:g} V)')
    curve('gate_charge','gate_charge_nC','vgs_V',gate,f'VDS {qv:g} V, ID {qi:g} A, TA 25 C',4,LIN,note='; '.join(says(q[0],q[1]) for q in ec['qg']))
    r25,r125 = trace(fig(7),'TC=25'),trace(fig(7),'TC=125')
    seen = [(r[0],at(r25,r[0]),r[2]) for r in rds if r25[0][0]<=r[0] and r[1]==current]
    curve('rds_on_vs_vgs_25C','vgs_V','rds_on_mohm',r25,f'ID {current:g} A, TC 25 C',7,LIN,
          note='; '.join(f'{v:g} V reads {g:.3g} mohm vs EC typ {t:g}'+(f' ({g/t-1:+.0%}: the figure and the table disagree)' if abs(g/t-1)>.1 else '') for v,g,t in seen))
    curve('rds_on_vs_vgs_125C','vgs_V','rds_on_mohm',r125,f'ID {current:g} A, TC 125 C',7,LIN)
    vth = trace(fig(6))
    if abs(at(vth,25)/ec['vth'][1]-1)>.1:
        notes.append(f"{name(6)} reads VGS(th) {at(vth,25):.2f} V at 25 C; the EC table gives {ec['vth'][1]:g} V typ.")
    curve('threshold_vs_temperature','temperature_C','vgs_th_V',vth,'ID 250 uA; x = case temperature TC',6,LIN)
    d25 = trace(fig(9),'TC=25')
    vsd = inverse(d25,current)
    curve('body_diode_25C','vsd_V','source_current_A',d25,'TC 25 C (typical)',9,EXACT+'about +/-0.003 V',note=f"at {current:g} A the curve reads {vsd:.2f} V vs EC typ {ec['vsd'][0]:g}")
    curve('body_diode_125C','vsd_V','source_current_A',trace(fig(9),'TC=125'),'TC 125 C (typical)',9,EXACT+'about +/-0.003 V')
    curve('transfer_25C','vgs_V','id_A',trace(fig(3),'TC=25'),'VDS 5 V, TC 25 C',3,LIN)
    if not re.search(r'VDS ?= ?-?5 ?V',page(pdf,figs[1][0])):
        raise ValueError(f'{mpn}: transfer curve is not at VDS 5 V')
    curve('drain_current_vs_case_temperature','case_temperature_C','id_max_A',trace(fig(last)),'maximum continuous drain current',last,LIN)

    p = {}
    table,ratings,thermal = f'{section}.1 Electrical Characteristics, p. {tp}','Absolute Maximum Ratings, p. 1',f'{section}.2 Thermal Information'
    def put(key,condition,loc=table,src='ds',method=None,**v):
        p[key] = {**{k:x for k,x in v.items() if x is not None},'cond':condition,'src':src,'loc':loc,**({'method':method} if method else {})}
    span = lambda v:dict(typ=v[0],max=v[1] if len(v)>1 else None)
    put('vds_max_V','TA 25 C',ratings,max=vds)
    put('bvdss_V','VGS 0 V, ID 250 uA',min=vds)
    put('vgs_max_V','TA 25 C',ratings,min=f['vgs'][0],max=f['vgs'][1])
    put('vgs_th_V','VDS = VGS, ID 250 uA, TA 25 C',**dict(zip(('min','typ','max'),ec['vth'])))
    lowest = min(r[0] for r in rds)
    for k,(v,i,t,m) in enumerate(rds):
        put('rds_on_mohm' if k==0 else f'rds_on_{volts(v)}_mohm',f'VGS {v:g} V, ID {i:g} A, TA 25 C'+('; the lowest rated gate drive, there is no 4.5 V row' if v==lowest>4.5 else ''),typ=t,max=m)
    put('gfs_S',f"VDS {cond['gfs'][0]:g} V, ID {cond['gfs'][1]:g} A",typ=ec['gfs'][0])
    put('idss_uA',f"VGS 0 V, VDS {cond['idss']:g} V",max=ec['idss'][0])
    put('igss_nA',f"VDS 0 V, VGS {cond['igss']:g} V",max=ec['igss'][0])
    for k in ('ciss','coss','crss'):
        put(k+'_pF',f"VGS 0 V, VDS {cond['cap']:g} V, f 1 MHz",**span(ec[k]))
    put('rg_ohm','series gate resistance',**span(ec['rg']))
    q = f'VDS {qv:g} V, ID {qi:g} A'
    for k,(v,*x) in enumerate(ec['qg']):
        put('qg_nC' if k==0 else f'qg_{volts(v)}_nC',q+f', VGS 0 to {v:g} V'+('; the only rated gate charge' if len(ec['qg'])==1 and v!=4.5 else ''),**span(x))
    if ec['qg'][0][0]==10 and lowest==6:
        put('qg_6V_nC',q+f', VGS 0 to 6 V, read from {name(4)}; not a rated value',where(4),method='digitized',typ=sig(inverse(gate,6)))
    put('qgd_nC',q,typ=qgd)
    put('qgs_nC',q,typ=qgs)
    put('qg_th_nC',q+', charge at Vth',typ=ec['qgth'][0])
    qoss,vo = ec['qoss'][0],cond['qoss']
    put('qoss_nC',f'VDS {vo:g} V, VGS 0 V',typ=qoss)
    sw = f"VDS {cond['sw'][0]:g} V, VGS {cond['sw'][1]:g} V, ID {current:g} A, RG {cond['sw'][2]:g} ohm"
    for k,s in (('td_on_ns','tdon'),('tr_ns','tr'),('td_off_ns','tdoff'),('tf_ns','tf')):
        put(k,sw,typ=ec[s][0])
    put('body_diode_vf_V',f'ISD {current:g} A, VGS 0 V, TA 25 C',**span(ec['vsd']))
    rr = 'VDS {:g} V, IF {:g} A, di/dt {:g} A/us'.format(*cond['rr'])
    put('qrr_nC',rr,typ=ec['qrr'][0])
    put('trr_ns',rr,typ=ec['trr'][0])
    package,silicon,board = f['id']
    ja = f['ja']
    jc = float(re.search(r'RθJC .*?(\d+(?:\.\d+)?)\s*(?:°C/W)?\s*$',p4 if 'RθJC ' in p4 and 'Thermal Resistance Junction' in p4 else p3,re.M)[1])
    jamax = float(re.search(r'RθJA .*?(\d+(?:\.\d+)?)\s*(?:°C/W)?\s*$',p4 if 'Thermal Resistance Junction' in p4 else p3,re.M)[1])
    small = sorted(float(v) for v in re.findall(r'RθJA = (\d+)',p4))
    if len(small)!=2 or small[0]!=jamax:
        raise ValueError(f'{mpn}: thermal pictures {small}, table {jamax}')
    put('id_package_A','continuous, package limited',ratings,max=package)
    if silicon:
        put('id_silicon_A','continuous, silicon limited, TC 25 C',ratings,max=silicon)
    put('id_board_A',f'continuous, typical RθJA {ja} C/W on 1 in2 2-oz Cu, 0.06 in FR4 (note 1)',ratings,max=board)
    put('idm_A','pulsed (note 2)',ratings,max=f['idm'])
    put('pd_W',f'typical RθJA {ja} C/W board (note 1)',ratings,max=f['pd'][0])
    if f['pd'][1]:
        put('pd_tc25_W','TC 25 C',ratings,max=f['pd'][1])
    if f['eas']:
        put('eas_J',f"single pulse, ID {f['eas'][1]:g} A, L 0.1 mH, RG 25 ohm (table value {f['eas'][0]*1e3:g} mJ)",ratings,max=f['eas'][0])
    put('tj_max_C','operating junction and storage temperature',ratings,min=-55,max=f.get('tj',150))
    put('theta_jc_K_W','device on a 1 in2 2-oz Cu pad on a 1.5 x 1.5 in, 0.06 in FR4 board; specified by design',thermal,max=jc)
    put('theta_ja_K_W',f'1 in2 (6.45 cm2) 2-oz Cu pad on 0.06 in FR4; typ from Absolute Maximum Ratings note 1, max from {section}.2',thermal+'; Absolute Maximum Ratings note 1, p. 1',typ=ja,max=jamax)
    put('theta_ja_min_pad_K_W','minimum pad area of 2-oz Cu',f'package thermal graphic above {section}.3, p. {tp+1}',max=small[1])
    put('vgs_plateau_V',f'{q}; {name(4)} VGS at Qg = Qgs + Qgd/2 = {qgs+qgd/2:.3g} nC',where(4),method='digitized',typ=round(plateau,2))
    q5 = charge(cap['Coss'],vo)/1e3
    put('qoss_fig5_nC',f'integral of the {name(5)} Coss curve from 0 to {vo:g} V (EC: {qoss:g} nC)',where(5),method='computed',typ=sig(q5,3))
    put('eoss_fig5_nJ',f'integral of Coss*V from 0 to {vo:g} V on the {name(5)} curve',where(5),method='computed',typ=sig(charge(cap['Coss'],vo,True)/1e3,3))
    folder = cache/'models'/f['zip'].lower()
    lib, = [x for x in folder.iterdir() if x.suffix.lower()=='.lib']
    subckt = re.search(rf'^\.SUBCKT\s+({mpn})\s+1\s+2\s+3',lib.read_text(errors='replace'),re.M|re.I)[1]
    m = model_facts(lib)
    ml = f"{f['zip']} {lib.name}"
    listed = [('rg_model_ohm',m['rg'],'RGG gate resistor (data sheet RG {} ohm typ)'.format(f"{ec['rg'][0]:g}")),('lg_model_nH',m['lg']*1e9,'LGG gate lead inductance'),
              ('ls_model_nH',m['ls']*1e9,'source inductance'),('ld_model_nH',m['ld']*1e9,'LDD drain inductance'),
              ('rdd_model_mohm',m['rdd']*1e3,'RDD, temperature-dependent (RTEMP), in series with the BSIM3 channel'),
              ('rtemp_tc1_ppm_C',m['tc'][0]*1e6,f"RTEMP TC1; TC2 {m['tc'][1]:g} /C^2")]
    if m['bv']:
        listed.append(('diode_bv_model_V',m['bv'],'body diode DBD BV'))
    if m['tt'] is not None:
        listed.append(('diode_tt_model_ns',m['tt']*1e9,f"body diode DBD transit time TT; {m['card']}"))
    for k,v,c in listed:
        put(k,c,ml,'model','model',typ=sig(v))
    t,y = np.array(warm[vt]).T
    y = y/np.interp(25,t,y)-1
    t = t-25
    a1,a2 = np.linalg.lstsq(np.stack([t,t*t],1),y,rcond=None)[0]
    residual = float(np.abs(a1*t+a2*t*t-y).max())
    loss = dict(expr='P_cond_W = I_rms_A^2 * 1e-3*r25_mohm*(1 + a1*(Tj_C - 25) + a2*(Tj_C - 25)^2)',coefficients=dict(r25_mohm=t0,a1=sig(a1),a2=sig(a2)),
        valid=f'VGS {v0:g} V, Tj {min(t)+25:.0f} to {max(t)+25:.0f} C; r25 is the EC typ at ID {current:g} A (max {m0:g} mohm); a1, a2 fit to {name(8)} (VGS {vt:g} V, ID {current:g} A), max residual {residual:.4f} of the normalized value',
        method='fit',src='ds',loc=f'{section}.1 RDS(on) row and {where(8)}',note='Switching, gate and recovery terms: equations.switching_loss.')
    drive = 10. if vds>30 else 4.5
    rg = ec['rg'][0]
    up,down = qgd*(1.5+rg)/(drive-plateau),qgd*(1.5+rg)/plateau
    equations = dict(switching_loss=dict(
        expr='First-order hard-switching terms: P_SW = V_IN*I*f_SW*(t_r + t_f)/2 with t_r ~ Q_gd*(R_up + R_G)/(V_DR - V_pl), t_f ~ Q_gd*(R_dn + R_G)/V_pl; P_GATE = Q_g*V_DR*f_SW; P_RR = Q_rr*V_IN*f_SW; P_D = V_SD*I*t_dead*f_SW',
        src='ds',loc=f'{section}.1 (Qgd, Qg, RG, Qrr, VSD) and {name(4)} (plateau)',method='computed',
        check=f"V_DR {drive:g} V, V_pl {plateau:.2f} V, Qgd {qgd:g} nC, RG {rg:g} ohm, assumed driver 1.5 ohm up and down: t_r ~ {up:.2g} ns, t_f ~ {down:.2g} ns; P_RR at {vo:g} V, 500 kHz = {ec['qrr'][0]*vo*.5:.0f} mW",
        note=f'Estimate only: excludes Coss and loop inductance. Data sheet switching times are at {sw}.'))
    if abs(q5/qoss-1)>.05:
        notes.append(f'Integrating the {name(5)} Coss curve to {vo:g} V gives {q5:.3g} nC; the EC table gives {qoss:g} nC typ ({q5/qoss-1:+.0%}). Both are recorded; they are not reconciled.')
    stored = (m['tt'] or 0)*current*1e9
    notes.append((f"The PSpice body diode has TT {m['tt']*1e9:g} ns, i.e. about {stored:.3g} nC of stored charge at {current:g} A," if m['tt'] else 'The PSpice body diode sets no transit time, so it stores no charge,')+
        f" against the EC Qrr of {ec['qrr'][0]:g} nC: a simulation with this model does not reproduce the rated reverse recovery. Add the recovery loss from qrr_nC.")
    if not .7*rg<=m['rg']<=1.5*rg:
        notes.append(f"The PSpice gate resistance is {m['rg']:g} ohm; the EC table gives {rg:g} ohm typ"+(f" / {ec['rg'][1]:g} max." if len(ec['rg'])>1 else '.'))
    if lowest==6:
        notes.append('Not specified for 4.5-5 V gate drive: the lowest RDS(on) row is VGS 6 V. rds_on_mohm is that 6 V row and qg_nC the 10 V row, so do not multiply the two as if they shared a gate voltage; qg_6V_nC is read from the gate-charge figure.')
    if not n:
        notes.append('P-channel: every VDS, VGS, ID, threshold and charge here is a magnitude (the data sheet prints them negative); polarity carries the sign. On at VGS below the negative of vgs_th_V.')
    for v,i,t,mx in rds:
        if mx>2*t:
            notes.append(f'At VGS {v:g} V the maximum RDS(on) is {mx:g} mohm, {mx/t:.2g} times typical: that drive is not a design point.')
    if f['eas']:
        notes.append('Avalanche energy recorded as eas_J because mJ is not a schema unit token.')
    notes += f.get('notes',[])
    url = f"https://www.ti.com/lit/zip/{f['zip']}"
    served = re.search(rf"{f['zip']}[A-Z]?\.ZIP",html.read_text(errors='replace'),re.I)[0].upper()
    title = f"{mpn} PSpice model, {served} on the product page; {m['version']}, dated {m['date']}"
    date = lambda path:datetime.date.fromtimestamp(Path(path).stat().st_mtime).isoformat()
    sources = [dict(id='ds',kind='datasheet',url=f'https://www.ti.com/lit/ds/symlink/{mpn.lower()}.pdf',revision=f'{revision} (package option addendum dated {addendum})',retrieved=date(pdf),sha256=sha(pdf)),
               dict(id='prod',kind='web',url=f'https://www.ti.com/product/{mpn}',revision='product page, read for the model list',retrieved=date(html),sha256=sha(html)),
               dict(id='model',kind='model',url=url,revision=title,retrieved=date(f'{folder}.zip'),sha256=sha(f'{folder}.zip'),note=f'inner {lib.name} sha256 {sha(lib)}; not committed')]
    if f.get('lands'):
        other,file,rev = f['lands']
        sources.append(dict(id='lands',kind='datasheet',url=f'https://www.ti.com/lit/ds/symlink/{file}',revision=f'{rev}; used only for the land pattern of the shared package',retrieved=date(cache/file),sha256=sha(cache/file)))
    models = [dict(url=url,kind='spice',note=f'{title}. Subckt {subckt}, nodes 1=D 2=G 3=S, BSIM3 (LEVEL 7) channel. TI as-is disclaimer. Not committed.')]
    if f['tina']:
        models.append(dict(url=f"https://www.ti.com/lit/zip/{f['tina']}",kind='spice',note=f'{mpn} TINA-TI model listed on the product page; not downloaded.'))
    gaps = [dict(key='transient_thermal_impedance',reason=f'{name(1)} (normalized Zth vs pulse width) not digitized.'),
            dict(key='saturation_characteristics',reason=f'{name(2)} (ID vs VDS) not recorded; the 25 C transfer curve is.'),
            dict(key='safe_operating_area',reason=f'{name(10)} (SOA) not digitized.'),
            dict(key='qrr_vs_di_dt',reason=f'Qrr and trr only at {rr}; no curve versus current, di/dt or temperature.'),
            dict(key='stock',reason='No distributor listing looked up.')]
    if not f['eas']:
        gaps.insert(3,dict(key='avalanche_energy_J',reason='No avalanche rating is published.'))
    if not silicon:
        gaps.insert(3,dict(key='id_silicon_A',reason='No case-temperature-limited current or power is published.'))
    summary = (f"{mpn}: {vds:g} V {f['polarity']}-channel NexFET, "+' / '.join(f'{r[2]:g} mohm ({r[0]:g} V)' for r in sorted(rds))+f", in SON {f['package']['name'].split(' (')[0]}; Qg "+
        ' / '.join(f'{x[1]:g} nC ({x[0]:g} V)' for x in ec['qg'])+f", Qgd {qgd:g} nC, Qrr {ec['qrr'][0]:g} nC, RG {rg:g} ohm typ.")
    return dict(schema='haslam.part/1',mpn=mpn,manufacturer='Texas Instruments',**{'class':'mosfet'},polarity=f['polarity'],status='research record',summary=summary,family=mpn,
        variants=variants,sources=sources,package=f['package'],params=p,curves=C,loss_model=loss,equations=equations,models=models,gaps=gaps,notes=notes),lib,subckt


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'mosfet')
    a.add_argument('--spice',action='store_true')
    a = a.parse_args(argv)
    for mpn in PARTS if 'all' in a.part else a.part:
        rec,lib,subckt = record(mpn,a.cache)
        path = a.out/f'{mpn}.json'
        problems = partlib.check(rec,path)
        if problems:
            raise SystemExit(f'{mpn}: {problems}')
        path.write_text(json.dumps(rec,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
        print(rec['summary'])
        for k,c in rec['curves'].items():
            if 'note' in c:
                print('  ',k,c['note'])
        if a.spice:
            spicefet.store(path,lib,subckt)


if __name__=='__main__':
    sys.exit(main())
