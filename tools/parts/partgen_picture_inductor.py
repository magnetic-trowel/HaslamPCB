# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for inductors whose sheets print their graphs as pictures.

    python partgen_picture_inductor.py LCSC_CACHE_DIR [PART ...] [--out records/inductor]

LCSC_CACHE_DIR holds C<code>.pdf (and C<code>.url) as downloaded from datasheet.lcsc.com. Tables are read
from the PDF text. Graphs are colour pictures: a curve is the widest patch of its colour (pieces cut by the
other curve are joined), its centre line is taken column by column, and the grid lines give the vertical scale. The axis ends are printed in the picture,
so they are written down here (AXES), after looking at each graph. A curve is accepted only if it starts within
5 % of the nominal inductance, and its value at the table's typical saturation current is put in the note.
"""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_murata import sig
from ratings import define

DPI = 300
# cjiang FXL catalogue: page and position of the graph (row by row, two a row), right end of the current axis, top of the inductance axis
AXES = {
    'FXL0420':{'1R0':(78,6,10,1),'1R2':(78,7,12,1.2),'1R5':(79,0,10,1.5),'2R2':(79,1,8,2.2),'3R3':(79,2,6,3.3),'4R7':(79,3,5,4.7),
               '6R8':(79,4,4,6.8),'100':(79,5,3.5,10),'220':(79,6,2.5,22)},
    'FXL0630':{'1R0':(89,0,24,1),'1R5':(89,1,24,1.5),'2R2':(89,2,16,2.2),'3R3':(89,3,16,3.3),'4R7':(89,4,12,4.7),'5R6':(89,5,10,6),
               '6R8':(89,6,9,6.8),'8R2':(89,7,9,8.2),'100':(90,0,9,10),'150':(90,1,7,15),'220':(90,2,4.5,22),'330':(90,3,4,33)},
    'FXL1040':{'1R0':(95,0,45,1),'1R5':(95,1,40,1.5),'2R2':(95,2,27,2.2),'3R3':(95,3,27,3.3),'4R7':(95,4,22,4.7),'6R8':(95,5,20,6.8),
               '8R2':(95,6,14,8.2),'100':(95,7,14,10),'150':(96,0,12,15),'220':(96,1,9,22),'330':(96,2,8,33),'470':(96,3,6,47),
               '680':(96,4,5,68),'101':(96,5,4,100)},
}
# length, width, height maximum; land gap a, overall b, width c (p. 5)
SIZE = {'FXL0420':(4.4,4.2,2.0,2.2,5.2,2.5),'FXL0630':(7.0,6.6,3.0,3.7,8.4,3.5),'FXL1040':(11.5,10.0,4.0,5.4,13.6,4.1)}


def colour(a,which):
    r,g,b = (a[...,i].astype(int) for i in range(3))
    return (r-g>60)&(r-b>40) if which=='red' else (b-r>60)


def runs(a,which):
    """Curves of a colour as (mask, box), widest first. The two curves cross, and the one drawn on top cuts the
    other, so pieces that continue each other across a short gap are one curve."""
    c = colour(a,which)
    lab,n = ndimage.label(ndimage.binary_dilation(c,iterations=2))
    left = [dict(ids=[i+1],x0=b[1].start,x1=b[1].stop,y0=b[0].start,y1=b[0].stop) for i,b in enumerate(ndimage.find_objects(lab)) if b[1].stop-b[1].start>DPI//25]
    def edge(q,x):
        """Mean row of a piece at its first or last columns."""
        m = np.isin(lab[q['y0']:q['y1'],max(x-6,q['x0']):min(x+6,q['x1'])],q['ids'])
        return q['y0']+np.flatnonzero(m.any(1)).mean()
    out = []
    while left:
        q = left.pop(max(range(len(left)),key=lambda i:left[i]['x1']-left[i]['x0']))
        while True:
            for k,o in enumerate(left):
                if 0<=o['x0']-q['x1']+4<DPI/5 and abs(edge(q,q['x1'])-edge(o,o['x0']))<DPI/8 or \
                   0<=q['x0']-o['x1']+4<DPI/5 and abs(edge(q,q['x0'])-edge(o,o['x1']))<DPI/8:
                    break
            else:
                break
            o = left.pop(k)
            q = dict(ids=q['ids']+o['ids'],x0=min(q['x0'],o['x0']),x1=max(q['x1'],o['x1']),y0=min(q['y0'],o['y0']),y1=max(q['y1'],o['y1']))
        out.append((np.isin(lab,q['ids'])&c,q))
        if q['x1']-q['x0']<DPI:
            break
    return sorted(out,key=lambda t:t[1]['x0']-t[1]['x1'])


def trace(a,which):
    """Column numbers and centre rows of the widest curve of a colour."""
    m = runs(a,which)[0][0]
    cols = np.flatnonzero(m.any(0))
    return cols,np.array([np.flatnonzero(m[:,c]).mean() for c in cols])


def grid(a,x0,x1):
    """Rows of the horizontal grid lines between columns x0 and x1: grey, nearly unbroken."""
    part = a[:,x0+4:x1-4].astype(int)
    grey = (part.max(2)-part.min(2)<40)&(part.max(2)<245)
    hit = grey.mean(1)>.8
    lab,n = ndimage.label(hit)
    return [float(np.mean(np.flatnonzero(lab==i+1))) for i in range(n)]


def curves(a,xmax,top,temp_top):
    """(L against A, K against A) from one graph; both curves start at 0 A, red one ends at the axis end."""
    c,r = trace(a,'red')
    x0,x1 = c[0],c[-1]
    g = grid(a,x0,x1)
    if len(g)!=6 or max(np.diff(g))>1.15*min(np.diff(g)):
        raise ValueError(f'grid lines at {g}')
    y = lambda rows,full:(g[-1]-rows)/(g[-1]-g[0])*full
    x = lambda cols:(cols-x0)/(x1-x0)*xmax
    out = []
    for cols,rows,full in ((c,r,top),(*trace(a,'blue'),temp_top)):
        xs,ys = x(cols),y(rows,full)
        at = np.linspace(0,min(xmax,xs[-1]),13)
        width = xmax/60
        pts = []
        for v in at:
            near = np.abs(xs-v)<=width
            k = np.polyfit(xs[near]-v,ys[near],1)[1]
            pts.append([sig(float(v),3),sig(max(float(k),0),4)])
        out.append(pts)
    return out


def graph(pdf,page,index):
    """The index-th graph of a rendered page, row by row: the area under and around each wide red curve."""
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(['pdftoppm','-r',str(DPI),'-png','-singlefile','-f',str(page),'-l',str(page),str(pdf),t+'/p'],check=True)
        a = np.array(Image.open(t+'/p.png').convert('RGB'))
    found = sorted((q['y0'],q['x0'],q['x1']) for _,q in runs(a,'red') if q['x1']-q['x0']>1.3*DPI)
    order,row = [],[]
    for f in found+[(10**9,0,0)]:
        if row and f[0]-row[0][0]>.5*DPI:
            order += sorted(row,key=lambda f:f[1])
            row = []
        row.append(f)
    top,x0,x1 = order[index]
    return a[max(top-DPI//8,0):top+int(1.35*DPI),max(x0-10,0):x1+10]


def source(cache,code,revision):
    p = Path(cache)/f'{code}.pdf'
    return p,dict(id='ds',kind='datasheet',url=(Path(cache)/f'{code}.url').read_text().strip(),revision=revision,
                  retrieved=datetime.date.fromtimestamp(p.stat().st_mtime).isoformat(),sha256=hashlib.sha256(p.read_bytes()).hexdigest())


PINS = {'1':'winding terminal (no polarity; pin numbering is this record\'s convention)','2':'winding terminal'}
NOLOSS = [dict(key='loss_model',reason='The sheet publishes no AC resistance or core loss; copper loss from dcr_mohm is a lower bound.'),
          dict(key='stock',reason='Distributor stock was not looked up')]


def lands(gap,overall,width):
    x,w = sig((gap+overall)/4),sig((overall-gap)/2)
    return [[1,-x,0,w,width],[2,x,0,w,width]]


def fxl(mpn,cache):
    series,code = mpn[:7],mpn.split('-')[1]
    page,index,xmax,top = AXES[series][code]
    pdf,src = source(cache,'C177242','cjiang (SZ CJIANG TECHNOLOGY) FXL series catalogue, 110 pages, LCSC mirror')
    text = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace').split('\f')
    tpage,row = next((i,l) for i,p in enumerate(text,1) for l in p.splitlines() if re.match(rf'\s*{mpn}\s',l))
    v = [float(x) for x in row.split()[1:]]
    if len(v) not in (8,9):
        raise ValueError('row: '+row.strip())
    L,dcr,sat,satt,heat20,heat40,q,srf = v[:8]
    loc = f'p. {tpage} table, row {mpn}'
    ind,temp = curves(graph(pdf,page,index),xmax,top,100)
    if abs(ind[0][1]/L-1)>.05:
        raise ValueError(f'curve starts at {ind[0][1]}, nominal {L}')
    at = float(np.interp(satt,*zip(*ind)))/ind[0][1] if satt<=xmax else None
    rise = float(np.interp(heat40,*zip(*temp)))
    print(f'  {mpn}: at Isat typ {satt:g} A L is {100*(at or 0):.0f} %; at Irms typ {heat40:g} A rise {rise:.0f} K')
    p = lambda cond,**k:dict(k,cond=cond,src='ds',loc=loc)
    P = dict(inductance_uH=p('100 kHz, 1 V; tolerance ±20 %',typ=L),inductance_tolerance_pct=p('100 kHz, 1 V',min=-20,max=20),
        inductance_test_frequency_kHz=p('1 V',typ=100),dcr_mohm=p('DC, 25 °C; the table has only the maximum',max=dcr),
        isat_A=p('inductance about 30 % below its zero-current value, 25 °C, column TYP.',typ=satt),isat_rated_A=p('about 30 % drop, 25 °C, column MAX. (the rating)',max=sat),
        irms_A=p('40 °C temperature rise from 25 °C ambient, column TYP.',typ=heat40),irms_40K_rise_A=p('40 °C rise, column TYP.',typ=heat40),
        irms_rated_A=p('20 °C temperature rise from 25 °C ambient, column MAX. (the rating)',max=heat20),irms_20K_rise_A=p('20 °C rise, column MAX.',max=heat20),
        srf_MHz=p('self-resonant frequency, minimum',min=srf),quality_factor_ratio=p('100 kHz, 1 V',typ=q),
        temperature_max_C=dict(min=-55,max=125,cond='operating range; ambient plus temperature rise must stay at or below 125 °C',src='ds',loc='p. 27 notes 2 and 9'))
    if len(v)==9:
        P['voltage_max_V'] = p('withstand voltage',max=v[8])
    define(P,drop=30,rise=40,rated_rise=20)
    dig = dict(src='ds',loc=f'p. {page} graph {mpn}',method='digitized')
    C = dict(
        inductance_vs_current=dict(x='current_A',y='inductance_uH',points=ind,cond='25 °C, typical; measurement frequency not stated on the graph',**dig,uncertainty='about 1 % of full scale (picture in the sheet)',
            note=f'At the table\'s typical saturation current ({satt:g} A) the curve is at {100*at:.0f} % of its zero-current value; the table says about 70 %.' if at else f'The graph ends at {xmax:g} A, before the typical saturation current of the table ({satt:g} A).'),
        temperature_rise_vs_current=dict(x='current_A',y='temperature_rise_K',points=temp,cond='25 °C ambient; board not stated',**dig,uncertainty='about 1 K',
            note=f'At the 40 °C current of the table ({heat40:g} A) the curve reads {rise:.0f} K.'))
    a,b,h,gap,over,wide = SIZE[series]
    notes = ['The curves are pictures in the catalogue; the saturation graph is smooth and typical, not a limit.']
    if at and abs(at-.7)>.06:
        notes.append(f'Table and graph disagree on saturation: {100*at:.0f} % of the zero-current inductance is left at the typical saturation current where the table says about 70 %.')
    if abs(rise-40)>8:
        notes.append(f'Table and graph disagree on heating: {rise:.0f} K on the graph at the current the table gives for 40 K.')
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Changjiang Microelectronics Tech (cjiang, CJIANG 長江微電)',**{'class':'inductor'},status='research record',
        summary=f'{L:g} µH ±20 % moulded power inductor, {a:g} x {b:g} x {h:g} mm, DCR {dcr:g} mΩ max, rated {sat:g} A at about 30 % inductance drop, {heat40:g} A typ at 40 °C rise; L and temperature rise against current digitized.',
        family=series,variants=['Suffixes: A1 higher current, R1 lower DCR, Y1 both, V50/V75 higher withstand voltage; each has its own table row'],sources=[src],
        package=dict(name=series,body_mm=[a,b,h],pins=PINS,lands_mm=lands(gap,over,wide),src='ds',loc=f'p. 5 dimensions table and Recommend Land Pattern (typ): a {gap:g}, b {over:g}, c {wide:g} mm; height is the maximum'),
        params=P,curves=C,models=[],gaps=NOLOSS,notes=notes)


def aota(mpn,cache):
    pdf,src = source(cache,'C42411119','Abracon AOTA-B201610S3R3-101-T data sheet, Revision A, 9/13/2024, LCSC mirror')
    t = subprocess.run(['pdftotext','-layout','-l','4',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
    if 'AOTA-B201610S3R3-101-T' not in t:
        raise ValueError('other sheet')
    p = lambda cond,**k:dict(k,cond=cond,src='ds',loc='p. 1 Standard Specifications table')
    P = dict(inductance_uH=p('1 MHz, 1.0 V; tolerance ±20 % (code M)',typ=3.3),inductance_tolerance_pct=p('1 MHz, 1.0 V',min=-20,max=20),
        inductance_test_frequency_kHz=p('1.0 V',typ=1000),dcr_mohm=p('DC',typ=115,max=140),srf_MHz=p('self-resonant frequency, minimum',min=21),
        isat_A=p('30 % inductance drop, column Typ',typ=2.8),isat_rated_A=p('30 % inductance drop, column Max (the rating)',max=2.4),
        irms_A=p('40 °C temperature rise, column Typ',typ=2.3),irms_rated_A=p('40 °C temperature rise, column Max (the rating)',max=2.1),
        temperature_max_C=p('operating temperature',min=-40,max=125),voltage_max_V=p('maximum voltage',max=20))
    define(P,drop=30,rise=40)
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['pdfimages','-png','-f','2','-l','2',str(pdf),d+'/i'],check=True)
        pics = {Image.open(f).size:np.array(Image.open(f).convert('RGB')) for f in Path(d).glob('*.png')}
    # plot frames in pixels (left, right, top, bottom) read from the grid of each picture; axis ends as printed
    C = {}
    for key,size,frame,xmax,top,ends,y,unc in (
            ('inductance_vs_current',(307,205),(53,295,8,164.5),3,3.5,2.65,'inductance_uH','about 0.02 µH'),
            ('temperature_rise_vs_current',(300,194),(44.5,285.5,8.5,151.5),3,50,2.41,'temperature_rise_K','about 0.7 K')):
        a = pics[size].astype(int)
        weight = np.clip(a[...,0]-a[...,1]-20,0,None)              # nothing else in the picture is red
        cols = np.flatnonzero(weight.sum(0)>40)
        rows = (weight*np.arange(len(a))[:,None]).sum(0)[cols]/weight.sum(0)[cols]
        x = (cols+.5-frame[0])/(frame[1]-frame[0])*xmax
        v = (frame[3]-rows-.5)/(frame[3]-frame[2])*top
        at = np.linspace(0,ends,12)
        C[key] = dict(x='current_A',y=y,points=[[sig(float(a),3),sig(max(float(np.interp(a,x,ndimage.uniform_filter1d(v,3))),0),3)] for a in at],
                      cond='typical; conditions not stated on the graph',src='ds',loc='p. 2 graph',method='digitized',uncertainty=unc+' (small picture)')
    ind,temp = C['inductance_vs_current']['points'],C['temperature_rise_vs_current']['points']
    print('  AOTA',ind,temp)
    C['inductance_vs_current']['note'] = f'{100*(1-ind[-1][1]/ind[0][1]):.0f} % below the zero-current value at the last point ({ind[-1][0]:g} A); the table gives 30 % at 2.8 A typical.'
    C['temperature_rise_vs_current']['note'] = f'{np.interp(2.3,*zip(*temp)):.0f} K at the 2.3 A the table gives as typical for 40 °C.'
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Abracon LLC',**{'class':'inductor'},status='research record',
        summary='3.3 µH ±20 % moulded power inductor, 2.0 x 1.6 x 1.0 mm, DCR 115 mΩ typ / 140 mΩ max, rated 2.4 A at 30 % inductance drop and 2.1 A at 40 °C rise; L and temperature rise against current digitized.',
        family='AOTA-B201610S',variants=['-T: tape and reel'],sources=[src],
        package=dict(name='AOTA-B201610S (2016 metric / 0806 inch)',body_mm=[2.0,1.6,1.0],pins=PINS,lands_mm=lands(1.0,3.0,1.6),src='ds',loc='p. 4 mechanical drawing and Recommended Land Pattern: lands 1.00 x 1.60 mm, gap 1.00 mm; height is the maximum'),
        params=P,curves=C,models=[],gaps=NOLOSS,notes=['The rated current of a design is the smaller of the two ratings, 2.1 A.'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    a = ap.parse_args(argv)
    every = ['AOTA-B201610S3R3-101-T']+[f'{s}-{c}-M' for s,d in AXES.items() for c in d]
    failed = 0
    for mpn in a.parts or every:
        path = Path(a.out)/partlib.filename(mpn)
        try:
            if path.exists():
                raise ValueError('record exists')
            rec = json.loads(json.dumps((aota if mpn.startswith('AOTA') else fxl)(mpn,a.cache)))
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,StopIteration) as e:
            failed += 1
            print(f'{mpn}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(path,rec)
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
