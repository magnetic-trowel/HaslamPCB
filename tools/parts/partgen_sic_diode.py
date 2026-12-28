# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of silicon carbide Schottky diodes (class diode) of ROHM, Wolfspeed, Infineon, ST and others.

    python partgen_sic_diode.py CACHE PART... | all [--out records/diode] [--jobs N]

The figures are read and the records are written by partgen_onsemi_diode.py; this file declares the sheets. A sheet whose table
always has one layout is read by `rows_of`: each row is named by a pattern, and each row of the table that no pattern takes stops the part.
"""
import math
import re
import sys

import figauto
import figvec
import partgen_onsemi_diode as base
from partgen_fet import text
from partgen_onsemi_diode import lin,log
from partgen_wbg import middle

PARTS = {}
CACHE = next((base.Path(a) for a in sys.argv[1:] if (base.Path(a)/'rohm').is_dir()),None)
MODEL = 'The sheet names no SPICE model; none was looked for elsewhere.'


def add(mpn,file,maker,rows,package,volts,amps,family,**k):
    PARTS[mpn] = (dict(dict(maker=maker,file=file,rows=rows,package=package,auto=True,ambient='TJ',fit=(amps/10,amps),model_why=MODEL,
        family=family,what=f'{volts} V {amps:g} A silicon carbide Schottky diode in {package["name"].split(" (")[0]}'),**k),{})


def traces(strokes,x0,y0,x1,y1):
    """Curves plotted from a measurement, thousands of points with the steps of the instrument: pieces joined, the foot below 4 % of the axis left
    out, and the rest averaged in sixty steps of the current."""
    lines = [l if l[0][1]>l[-1][1] else l[::-1] for w,l in strokes if len(l)>100]           # upwards on the page: y falls
    k = 0
    while k<len(lines):
        near = next((j for j,b in enumerate(lines) if j!=k and math.dist(lines[k][-1],b[0])<2),None)
        if near is None:
            k += 1
        else:
            lines[k] += lines.pop(near)
            k = 0
    out = []
    for l in lines:
        steps = [[] for _ in range(60)]
        for x,y in l:
            s = (y1-y)/(y1-y0)
            if x0<=x<=x1 and .04<=s<1:
                steps[int((s-.04)/.96*60)].append((x,y))
        if any(steps[:6]):           # a curve drawn only in its upper part is left out
            out.append([tuple(sum(v)/len(v) for v in zip(*q)) for q in steps if q])
    return out


def drawn(pdf,spec,n):
    """(figure, curves) of a plot in which each curve is one path, a stroke thicker than every other line or of many points, or a filled outline. The axes come from the
    printed labels unless spec declares their ends; a third entry there is the frame itself, in page points, for a sheet whose axes are no plain lines."""
    page,caption,ends = spec
    if len(ends or ())==3:
        (x0,y0,x1,y1),ends = ends[2],ends[:2]
    else:
        (x0,y0,x1,y1),below,left = figauto.locate(str(pdf),page,caption,bool(ends))
    if not ends:
        ends = []
        for lab,lo,hi in ((below,x0,x1),(left,y1,y0)):
            kind,a,b = figauto.axis(lab,lo,hi)
            s = abs(math.log10(b/a) if kind=='log' else b-a)
            ends.append((kind,figauto.nice(kind,a,s),figauto.nice(kind,b,s)))
    (kx,a,b),(ky,c,d) = [(k.rstrip('!'),u,v) for k,u,v in ends]
    at = lambda kind,u,v:(lambda q:u*(v/u)**q) if kind=='log' else (lambda q:u+(v-u)*q)
    fx,fy = at(kx,a,b),at(ky,c,d)
    svg = figvec._tool('pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-')
    span = lambda q,i:max(p[i] for p in q)-min(p[i] for p in q)
    def good(l):
        """It runs through this plot, and is not a curve of the plot above, drawn on beyond its frame (unless it starts on this one's axis)."""
        q = figvec._clip(l,x0,y0,x1,y1)
        return len(q)>4 and span(q,0)>.15*(x1-x0) and span(q,1)>.05*(y1-y0) and (sum(y<y0 for x,y in l)<.5*len(l) or abs(max(y for x,y in l)-y1)<5)
    strokes = [(w,l) for _,_,w,ls in figvec._paths(svg) for l in ls if w>.7]
    if n>1 and sum(len(l)>1500 and good(l) for w,l in strokes)>=n-1:
        strokes = [(2.,l) for l in traces([(w,l) for w,l in strokes if x0-5<min(x for x,y in l) and max(x for x,y in l)<x1+5 and max(y for x,y in l)<y1+5],x0,y0,x1,y1)]
    strokes = [(w,l) for k,(w,l) in enumerate(strokes) if good(l) and (w,l) not in strokes[:k]]          # some are drawn twice
    lines = [l for w,l in strokes if w>=1.3]
    lines = lines if len(lines)==n else [l for w,l in strokes if len(l)>20]
    if len(lines)!=n:
        lines = []
        for m in re.finditer(r'<path style=" *stroke:none;fill-rule:\w+;fill:rgb\(([\d.]+)%[^"]*" d="([^"]*)"',svg[svg.find('</defs>'):]):
            for part in m[2].split('M')[1:] if float(m[1])<40 else ():
                q = [(float(u),float(v)) for u,v in re.findall(r'(-?[\d.]+) (-?[\d.]+)',part)]
                if len(q)>40 and span(q,0)>.15*(x1-x0) and good(mid := middle(figvec.outline(part))) and not any(len(l)==len(mid) and math.dist(l[0]+l[-1],mid[0]+mid[-1])<.1 for l in lines):        # some draw a figure twice
                    lines.append(mid)
    curves = []
    for l in lines:
        q = figvec._clip(l,x0,y0,x1,y1)
        if len(q)>4:
            q = q if q[0][0]<q[-1][0] else q[::-1]
            curves.append([(fx((x-x0)/(x1-x0)),fy((y1-y)/(y1-y0))) for x,y in q])
    if len(curves)!=n:
        raise ValueError(f'p. {page} {caption}: {len(curves)} paths look like curves, {n} expected')
    return dict(x=kx,y=ky,limits=(a,b,c,d),frame=(x0,y0,x1,y1),title='',traces=[]),curves


def leads(name,body,pins,loc,note=None):
    """A through-hole package, with body_mm only where the sheet draws it."""
    return dict(name=name,**(dict(body_mm=body) if body else {}),pins=pins,loc=loc,note=note)


# --- ROHM
def rows_of(pdf,page,patterns,start,stop):
    """Rows of a table that is laid out alike in all sheets: [(pattern, row)], the groups of the pattern put into the row."""
    out,seen = [],False
    for line in text(pdf,page).split('\n'):
        line = re.sub(r'\s+',' ',line).strip()
        if not seen or not line:
            seen = seen or bool(re.search(start,line))
            continue
        if re.search(stop,line):
            break
        hits = [(p,r,m) for p,r in patterns if (m := re.search(p,line))]
        if len(hits)>1:
            raise ValueError(f'p. {page}: two patterns take {line!r}')
        out += [r.format(*m.groups()) for _,r,m in hits if r]
        if not hits and re.search(r'\d',line):
            raise ValueError(f'p. {page}: no pattern takes {line!r}')
    return out


N = r'([\d.]+)'
RATINGS = [(rf'repetitive peak\) VRM {N} V',r'vrrm_V|1|//{}|1|repetitive peak'),(r'\(DC\) VR',''),
 (rf'\(Tc ?= ?{N}°C\)(?: \*\d?)? IF {N} (?:\*\d )?A','if_avg_A|1|//{1}|1|continuous, TC {0} C'),
 (rf'sinusoidal, Tv?j ?= ?25°C(?: IFSM)? {N} A','ifsm_A|1|//{}|1|half sine pulse of 10 ms, 25 C'),(rf'sinusoidal, Tv?j ?= ?150°C(?: IFSM)? {N} A','ifsm_150C_A|1|//{}|1|half sine pulse of 10 ms, 150 C'),
 (rf'square, Tv?j ?= ?25°C(?: IFSM)? {N} A','ifsm_10us_A|1|//{}|1|square pulse of 10 us, 25 C'),
 (rf'IFRM {N}','ifrm_A|1|//{}|1|repetitive peak, duty 10 %, TC 100 C, TJ 150 C'),
 (rf'Total power dis\w+ PD {N}','pd_W|1|//{}|1|TC 25 C'),(rf'[Jj]unction temperature Tv?j {N} °C','tj_max_C|1|//{}|1|junction'),
 (r'A ?2 ?s|As|^[\d *]+$|^(2 )?i ?(2 ?)?t (2 )?value|storage temp|^\*',''),]
TABLE = [(r'VDC|Min\.|Conditions|^\d$|^-$',''),
 (rf'IF ?= ?{N}A ?, ?Tv?j ?= ?25°C - {N} {N} V','vf_V|2|/{1}/{2}|1|IF {0} A, 25 C'),(rf'IF ?= ?{N}A ?, ?Tv?j ?= ?(150|175)°C - {N} - V','vf_{1}C_V|2|/{2}/|1|IF {0} A, {1} C'),(rf'IF ?= ?{N}A ?, ?Tv?j ?= ?(150|175)°C - {N} {N} V','vf_{1}C_V|2|/{2}/{3}|1|IF {0} A, {1} C'),
 (rf'VR ?= ?{N}V ?, ?Tv?j ?= ?25°C - {N} {N} ','ir_uA|2|/{1}/{2}|1|VR {0} V, 25 C'),(rf'VR ?= ?{N}V ?, ?Tv?j ?= ?(150|175)°C - {N} - ','ir_{1}C_uA|2|/{2}/|1|VR {0} V, {1} C'),(rf'VR ?= ?{N}V ?, ?Tv?j ?= ?(150|175)°C - {N} {N} ','ir_{1}C_uA|2|/{2}/{3}|1|VR {0} V, {1} C'),
 (rf'VR ?= ?1V ?, ?f ?= ?1MHz - {N} - pF','cj_pF|2|/{}/|1|total capacitance, VR 1 V, 1 MHz, 25 C'),(rf'VR ?= ?(\d{{3}})V ?, ?f ?= ?1MHz - {N} - pF','cj_{0}V_pF|2|/{1}/|1|total capacitance, VR {0} V, 1 MHz, 25 C'),
 (rf'QC VR ?= ?{N}V ?, ?di/dt ?= ?{N}A/\S*s - {N} - nC','qc_{0}V_nC|2|/{2}/|1|total capacitive charge, VR {0} V, {1} A/us, 25 C'),(r'Switching time',''),
 (rf'L ?= ?1mH - {N} - mJ','eas_J|2|/{}/|0.001|single pulse avalanche, 1 mH; the sheet gives it as typical'),
 (rf'Rth\(?[jJ]-?[cC]\)? - - {N} {N} ','theta_K_W|2|/{}/{}|1|junction to case')]
FIG = lambda n,c:f'^^Fig\\.{n} {c}'
F1,F3,F4 = FIG(1,'V'),FIG(3,'V'),FIG(4,'V')
AC3 = {'1':'K (cathode, tab)','2':'K (cathode)','3':'A (anode)'}


def rohm(mpn,volts,amps,**k):
    file = mpn.lower()+'-e'
    if not CACHE:
        return
    pdf = CACHE/'rohm'/(file+'.pdf')
    head = text(pdf,1)
    case = mpn[6:]
    if case=='AJ':
        pkg = dict(name='TO-263-3 (TO-263AB, ROHM LPTL)',pins={'1':'K (cathode, tab)','2':'NC','3':'K (cathode)','4':'A (anode)'},loc='p. 1 outline, pins (1) to (4) as the sheet numbers them')
    elif case=='AM':
        pkg = leads('TO-220-2 full pack (TO-220FM-2LGE)',[15.87,10.1,4.8],{'1':'K (cathode)','2':'A (anode)'},'p. 1 pins, p. 6 dimensions: nominal length and width, thickness the maximum','Insulated package: no exposed tab.')
    elif case=='AG' and mpn[3]=='3':
        pkg = leads('TO-220-2 (TO-220ACGE)',[15.37,10.16,4.64],AC3,'p. 1 pins, numbered as in the sheet; p. 6 dimensions: nominal length and width, thickness the maximum')
    else:
        pkg = leads('TO-220-2 (TO-220AC)',None,AC3,'p. 1 outline, pins numbered as in the sheet: (1) is the tab')
    date = re.search(r'(\d+\.\S+\.20\d\d) *- *(Rev\.\d+)',head)
    add(mpn,file,'ROHM','\n'.join(rows_of(pdf,1,RATINGS,'Absolute maximum','www.rohm')+rows_of(pdf,2,TABLE,'Electrical characteristics','Typical Transient')),pkg,volts,amps,
        f'ROHM {mpn[:4]} series, silicon carbide (SiC) Schottky diode, {"3rd" if mpn[3]=="3" else "2nd"} generation',revision=f'{date[1]} - {date[2]}',address='https://fscdn.rohm.com/en/products/databook/datasheet/discrete/sic/sbd/'+file+'.pdf',
        vf=(3,F1,[175,125,75,25,-25],1,(lin(0,2.5),log(.001,10 if mpn=='SCS304AH' else 100))),ir=(3,F3,[-25,25,75,125,175],1,(lin(0,volts),log(.001,10 if mpn[3]=='3' else 1000))),cj=(3,F4,(log(.01,1000),log(10 if mpn=='SCS205KG' else 1,10000 if amps>15 else 1000))),
        labels={F1:'Fig.1 VF - IF Characteristics',F3:'Fig.3 VR - IR Characteristics',F4:'Fig.4 VR - Ct Characteristics'},reader=drawn,**({} if int(date[1][-4:])>2018 else dict(ambient='TA')),why={} if 'body_mm' in pkg else dict(body_mm='The sheet draws the outline and gives no dimensions.'),**k)


for _m,_v,_a in (('SCS206AG',650,6),('SCS208AG',650,8),('SCS210AG',650,10),('SCS212AG',650,12),('SCS220AG',650,20),('SCS205KG',1200,5),('SCS210KG',1200,10),('SCS220KG',1200,20),('SCS206AJ',650,6),('SCS210AJ',650,10),('SCS310AJ',650,10),
    ('SCS304AH',650,4),('SCS306AH',650,6),('SCS308AH',650,8),('SCS310AH',650,10),('SCS306AM',650,6),('SCS306AG',650,6)):
    try:
        rohm(_m,_v,_a)
    except ValueError as e:
        print(f'FAILED {_m}: {e}')


# --- Wolfspeed
def wolf_rows(pdf,volts):
    """The rows of a Wolfspeed diode sheet. The conditions name each value; only the first pulse pair of 10 ms, the repetitive one, and the second
    are told apart by their order, and so are current and power, which both stand against the case temperature."""
    lines = [(p,re.sub(r'\s+',' ',l).strip().replace('˚','°').replace('º','°').replace('Tj','TJ')) for p in (1,2) for l in text(pdf,p).split('\n')]
    first = next(i for i,(_,l) in enumerate(lines) if 'Maximum Ratings' in l)
    take = lambda rx,n,before=3:hits if len(hits := [m for p,l in lines[first:] if p<before and (m := re.search(rx,l))])==n else (_ for _ in ()).throw(ValueError(f'{rx}: {[h[0] for h in hits]}, {n} expected'))
    T = r'T[CcJ] ?= ?(\d+) ?°C'
    dc = take(rf'(?:^|[A-Za-z] )([\d.]+)(?: [AW])? {T}(?: Fig\. ?\d)?$',5,2)
    half = take(rf'(?:^|[A-Za-z] )([\d.]+)(?: A)? {T} ?, ?t[Pp] ?= ?10 ms, Half',4)
    short = take(rf'(?:^|[A-Za-z] )([\d.]+)(?: A)? {T} ?, ?t[Pp] ?= ?10 [µμm]s, Pulse',2)
    vf = take(r'(?:^|[A-Za-z] )([\d.]+) ([\d.]+) (?:V )?IF ?= ?([\d.]+) ?A,? TJ ?= ?(\d+) ?°C',2)
    ir = take(rf'(?:^|[A-Za-z] )([\d.]+) ([\d.]+) (?:[µμ]A )?VR ?= ?{volts} V,? TJ ?= ?(\d+) ?°C',2)
    c = take(r'(?:^|[A-Za-z] )([\d.]+) (?:pF )?VR ?= ?(\d+) V, TJ ?= ?25 ?°C, f = 1 MHz',3)
    qc = take(r'Charge (?:QC )?([\d.]+) nC',1)[0][1]
    at = take(r'Stored Energy (?:EC )?[\d.]+ .J VR ?= ?(\d+) V',1)[0][1]
    th = take(r'Thermal Resistance.*? ([\d.]+) °C ?/ ?W',1)[0][1]
    if [m[2] for m in dc[::3]]!=['25','25'] or [m[2] for m in half+short]!=['25','110']*3 or [m[2] for m in c]!=['0',str(int(at)//2),at]:
        raise ValueError(f'the order of the rows is another one: {[m[0] for m in dc+half+short+c]}')
    out = [f'vrrm_V|1|//{volts}|1|repetitive peak',f'if_avg_A|1|//{dc[2][1]}|1|continuous, TC {dc[2][2]} C',f'if_25C_A|1|//{dc[0][1]}|1|continuous, TC 25 C',f'if_{dc[1][2]}C_A|1|//{dc[1][1]}|1|continuous, TC {dc[1][2]} C',
        f'ifrm_A|1|//{half[0][1]}|1|repetitive peak, half sine pulse of 10 ms, TC 25 C',f'ifsm_A|1|//{half[2][1]}|1|half sine pulse of 10 ms, TC 25 C',f'ifsm_110C_A|1|//{half[3][1]}|1|half sine pulse of 10 ms, TC 110 C',
        f'ifsm_10us_A|1|//{short[0][1]}|1|pulse of 10 us, TC 25 C',f'pd_W|1|//{dc[3][1]}|1|TC 25 C','tj_max_C|TJ|//175|1|junction']
    for m,k in zip(vf,('vf_V','vf_175C_V')):
        out.append(f'{k}|2|/{m[1]}/{m[2]}|1|IF {m[3]} A, {m[4]} C')
    for m,k in zip(ir,('ir_uA','ir_175C_uA')):
        out.append(f'{k}|2|/{m[1]}/{m[2]}|1|VR {volts} V, {m[3]} C')
    out += [f'{"cj_pF" if m[2]=="0" else f"cj_{m[2]}V_pF"}|2|/{m[1]}/|1|total capacitance, VR {m[2]} V, 1 MHz, 25 C' for m in c]
    out += [f'qc_{at}V_nC|2|/{qc}/|1|total capacitive charge, VR {at} V, 25 C',f'theta_K_W|2|/{th}/|1|junction to case; the sheet gives no maximum']
    tj = next(p for p in (1,2) if '175' in re.sub(r'\D',' ',' '.join(l for l in text(pdf,p).split('\n') if '+175' in l)).split())
    return '\n'.join(out).replace('|TJ|',f'|{tj}|')


KTAB = {'1':'K (cathode)','2':'A (anode)','3':'K (cathode, tab)'}
def dpak(e):
    return dict(name='TO-252-2 (DPAK)',body_mm=[e,6.248,2.413],pins=KTAB,lands_mm=[[1,-2.39,5.,1.3,2.4],[2,2.39,5.,1.3,2.4],[3,0,-2.95,6.2,6.5]],
        loc='p. 5 package dimensions (body maxima) and "Recommended Solder Pad Layout": tab pad 6.2 x 6.5 mm, lead pads 1.3 x 2.4 mm at 2.39 mm from the centre line, 12.4 mm over all',note='The sheet calls the tab CASE; numbered 3 here.')
D2 = dict(name='TO-263-2 (D2PAK)',body_mm=[10.28,9.4,4.57],pins=KTAB,lands_mm=[[1,-2.54,6.217,1.54,3.556],[2,2.54,6.217,1.54,3.556],[3,0,-3.55,10.668,8.89]],
    loc='p. 5 package dimensions (body maxima) and "Recommended Solder Pad Layout": tab pad 10.668 x 8.890 mm, lead pads 1.540 x 3.556 mm at 2.540 mm from the centre line, 15.990 mm over all',note='The sheet calls the tab CASE; numbered 3 here.')
def to220(page):
    return leads('TO-220-2 (TO-220AC)',[15.621,10.414,4.699],KTAB,f'p. {page} package dimensions: E, A and P, maxima','The sheet calls the tab CASE; numbered 3 here.')
W1,W6 = 'Figure 1.','Figure 6.'
FAR = ('The figure draws the leakage on a linear axis up to several times the current at the rated voltage and beyond that voltage: within the rating the curves lie on the axis.')
RASTER = 'The figure is a picture without vector curves; not read.'


def wolf(mpn,code,volts,amps,package,gen,rev,ends=None,boxes=None):
    if not CACHE:
        return
    k = dict(ir_why=FAR)
    if ends:
        (*o,v,i),(*u,c) = ends
        e1,e6 = (lin(o[0] if o else 0,v),lin(0,i)),(log(u[0] if u else .1,1000),lin(0,c))
        k.update(vf=(2,W1,[175,125,75,25,-55][:4 if mpn=='C4D05120E' else 5],1,(*e1,boxes[0])),cj=(3,W6,(*e6,boxes[1])),labels={W1:'Figure 1 Forward Characteristics',W6:'Figure 6 Capacitance vs. Reverse Voltage'},crossed=True,reader=drawn,by_top=mpn[:3]=='C4D')
    else:
        k = dict(figures_why=RASTER)
    if mpn=='C4D05120E':
        k['notes'] = ['Figure 1 draws the -55 C forward curve only above 3 A; it is not taken.']
    add(mpn,code,'Wolfspeed',wolf_rows(CACHE/'lcsc'/(code+'.pdf'),volts),package,volts,amps,f'Wolfspeed {mpn[:3]} series, silicon carbide (SiC) Schottky diode, {gen} generation',revision=rev,
        **k)


A3,B3 = [(70.5,429.9,283.8,661.3),(354.1,411.1,558.7,641.1)],[(70.5,430.,283.8,662.1),(354.7,411.2,562.2,644.)]
for _a in (('C3D04060E','C191085',600,4,dpak(7.341),'3rd','Rev. F, 08-2016',((4,12),(250,)),A3),('C3D04060A','C5693023',600,4,to220(5),'3rd','Rev. G, 08-2016',((4,12),(250,)),A3),
        ('C3D10060A','C5713495',600,10,to220(5),'3rd','Rev. E, 12-2015',((5,30),(500,)),B3),('C3D10065E','C191087',650,10,dpak(7.341),'3rd','Rev. B, 01-2018',((5,30),(500,)),B3),
        ('C3D02060E','C7453717',600,2,dpak(7.341),'3rd','Rev. E, 10-2016',((4,6),(200,)),[(65.8,429.9,283.8,661.3),(353.8,410.1,562.2,641.)]),
        ('C3D08065I','C5589529',650,8,leads('TO-220-2 isolated',[15.74,10.25,4.72],{'1':'K (cathode)','2':'A (anode)'},'p. 5 package dimensions: E1 + F, D and A, maxima','Insulated package: the tab is isolated from the diode for 2.5 kV (p. 1).'),'3rd','Rev. C, 01-2018',((4,20),(450,)),[(71.6,429.,283.4,665.3),(354.7,411.1,562.2,641.1)]),
        ('C4D02120E','C7457230',1200,2,dpak(7.341),'4th','Rev. I, 01-2017',((3.5,4),(180,)),[(68.8,432.7,284.,672.8),(356.7,431.8,566.1,662.6)]),('C4D05120E','C5713497',1200,5,dpak(7.341),'4th','Rev. F, 01-2017',((4.5,10),(.01,450)),[(67.,428.1,288.7,671.3),(355.3,433.6,568.9,671.6)]),
        ('C4D10120E','C7455325',1200,10,dpak(7.341),'4th','Rev. G, 01-2017',((4,20),(800,)),[(65.7,429.9,289.1,672.9),(356.4,419.7,567.9,656.1)]),('C6D08065E','C5713493',650,8,dpak(6.73),'6th','Rev. A, 05-2020',((.5,2.5,20),(600,)),[(70.3,431.,286.2,662.2),(354.3,410.5,562.7,640.9)]),
        ('C6D10065G','C7453729',650,10,D2,'6th','Rev. 0, July 2021'),('C6D10065A','C7497906',650,10,to220(6),'6th','Rev. 1, March 2023')):
    try:
        wolf(*_a)
    except ValueError as e:
        print(f'FAILED {_a[0]}: {e}')


# --- declared rows, for sheets each maker lays out anew
def shorthand(volts,amps,pages,ratings,vf,ir,cj,qc,theta):
    """Rows from short notes. ratings: 'IF at TC=A ...; ifsm; ifsm hot; ifsm_10us; ifrm; pd; tj' with '-' for none; vf: 'typ/max, typ/max at TEMP'; ir: 'TEMP=typ/max'
    at `volts` unless 'V@TEMP=...'; cj: 'V=pF'; qc: 'V=nC, condition'; theta: 'typ/max'. Pages: ratings, characteristics, and the page of the dynamic ones if it is another."""
    a,b,d = (*pages,pages[-1])[:3]
    dc,surge,surge_hot,pulse,again,pd,tj = [x.strip() for x in ratings.split(';')]
    out = [f'vrrm_V|{a}|//{volts}|1|repetitive peak']
    for k,x in enumerate(dc.split()):
        t,i = x.split('=')
        out.append(f'{"if_avg_A" if not k else f"if_{t}C_A"}|{a}|//{i}|1|continuous, TC {t} C')
    s_hot,at = (surge_hot.split('@')+['150'])[:2]
    for key,v,c in (('ifsm_A',surge,'half sine pulse of 10 ms, TC 25 C'),(f'ifsm_{at}C_A',s_hot,f'half sine pulse of 10 ms, TC {at} C'),('ifsm_10us_A',pulse,'pulse of 10 us, TC 25 C'),('ifrm_A',again,'repetitive peak, half sine pulse of 10 ms, TC 25 C'),('pd_W',pd,'TC 25 C'),('tj_max_C',tj,'junction')):
        if v!='-':
            out.append(f'{key}|{a}|//{v}|1|{c}')
    for x in vf.split():
        t,v = x.split('=')
        out.append(f'{"vf_V" if t=="25" else f"vf_{t}C_V"}|{b}|/{v}{"" if "/" in v else "/"}|1|IF {amps:g} A, {t} C')
    for x in ir.split():
        t,v = x.split('=')
        u,t = t.split('@') if '@' in t else (volts,t)
        out.append(f'{"ir_uA" if t=="25" else f"ir_{t}C_uA"}|{b}|/{v}{"" if "/" in v else "/"}|1|VR {u} V, {t} C')
    for k,x in enumerate(cj.split()):
        u,v = x.split('=')
        out.append(f'{f"cj_{u}V_pF" if k else "cj_pF"}|{d}|/{v}/|1|total capacitance, VR {u} V, 1 MHz, 25 C')
    for x in qc.split(' + '):
        u,v = x.split(', ')[0].split('=')
        out.append(f'qc_{u}V_nC|{d}|/{v}/|1|total capacitive charge, VR {u} V'+''.join(', '+w for w in x.split(', ')[1:]))
    out.append(f'theta_K_W|{theta.split("@")[1] if "@" in theta else a}|/{theta.split("@")[0]}{"" if "/" in theta else "/"}|1|junction to case')
    return '\n'.join(out)


# --- Infineon
K12 = {'1':'K (cathode)','2':'A (anode)','3':'K (cathode, tab)'}
PG220 = lambda page:leads('TO-220-2 (Infineon PG-TO220-2)',[15.95,10.2,4.5],K12,f'p. 2 pins, p. {page} package outline: D, E and A, maxima','The sheet calls the tab CASE; numbered 3 here.')
PG247 = lambda pins,note:leads('TO-247-3 (Infineon PG-TO247-3)',[21.1,16.13,5.21],pins,'p. 2 pins, p. 9 package outline: D, E and A, maxima',note)
PG263 = dict(name='TO-263-2 (D2PAK, Infineon PG-TO263-2)',body_mm=[10.2,9.45,4.5],pins=K12,lands_mm=[[1,-2.54,5.775,1.35,4.6],[2,2.54,5.775,1.35,4.6],[3,0,-3.375,10.8,9.4]],
    loc='p. 2 pins, p. 9 package outline (body maxima) and footprint: tab pad 10.80 x 9.40 mm, lead pads 1.35 x 4.60 mm with 3.73 mm between them, 16.15 mm over all',note='The sheet calls the tab CASE; numbered 3 here.')
PG252 = dict(name='TO-252-2 (DPAK, Infineon PG-TO252-2)',body_mm=[6.65,6.22,2.35],pins=K12,loc='p. 2 pins, p. 9 package outline: E, D and A, maxima',note='The sheet calls the tab backside; numbered 3 here.')
VSON4 = dict(name='VSON-4 8 x 8 mm (Infineon ThinPAK 8x8, PG-VSON-4)',body_mm=[8.1,8.1,1.1],pins={'1':'NC','2':'NC','3':'A (anode)','4':'A (anode)','5':'K (cathode, exposed pad)'},
    lands_mm=[[1,-3,4.2,1.,1.],[2,-1,4.2,1.,1.],[3,1,4.2,1.,1.],[4,3,4.2,1.,1.],[5,0,-1.43,7.2,4.75]],loc='p. 2 pins (bottom view), p. 9 package outline (body maxima) and footprint, dimensions F1 to F8 from its lower datum point',note='Top view, y down.')
I1,I2,I3 = 'Typical forward characteristics','Typ. reverse current vs. reverse voltage','Typ. capacitance vs. reverse voltage'
HOT5 = [175,150,100,25,-55]


def infineon(mpn,volts,amps,package,rev,gen,short,page=(4,5),plots=None,hot=HOT5,**k):
    """plots: the frames of the forward, reverse and capacitance plots and their axis ends."""
    if plots:
        (f1,v,i),(f2,o,top),(f3,c) = plots
        k.update(vf=(page[1]+1,I1,hot,1,(lin(0,v),lin(0,i),f1)),ir=(page[1]+2,I2,hot[::-1],1e6,(lin(o,volts),log(1e-9,top),f2)),cj=(page[1]+2,I3,(log(.1,1000),lin(0,c),f3)),crossed=True,reader=drawn,by_top=True)
    else:
        k.update(figures_why=RASTER)
    add(mpn,mpn.lower(),'Infineon',shorthand(volts,amps,page,*short),package,volts,amps,f'Infineon {gen} series, silicon carbide (SiC) Schottky diode',revision=rev,address=f'https://www.infineon.com/assets/row/public/documents/24/49/infineon-{mpn.lower()}-datasheet-en.pdf',**k)


C65 = '1=300 300=40 600=39'
G5,G5H,G6 = 'thinQ! 5th generation','CoolSiC 5th generation','CoolSiC 6th generation'
Q4 = ', 200 A/us, 150 C'
infineon('IDH10G65C5',650,10,PG220(9),'Rev. 2.2, 2012-12-10',G5,('140=10;82;71;431;-;89;175','25=1.5/1.7 150=1.8/2.1','25=0.5/180 150=2.0/1250',C65,'400=15'+Q4,'1.0/1.7'),plots=(((98.,488.8,269.3,673.8),3,20),((357.2,150.2,519.9,333.7),100,1e-5),((355.,467.5,517.7,641.),400)))
infineon('IDH16G65C5',650,16,PG220(9),'Rev. 2.2, 2012-12-10',G5,('135=16;124;105;637;-;129;175','25=1.5/1.7 150=1.8/2.1','25=0.85/200 150=3.2/1400','1=470 300=61 600=60','400=23'+Q4,'0.7/1.2'),plots=(((101.3,489.2,272.2,673.8),3,32),((358.2,150.2,521.,333.7),100,1e-5),((355.,467.5,517.7,641.),600)))
infineon('IDK10G65C5',650,10,PG263,'Rev. 2.1, 2017-08-11',G5,('140=10;82;71;431;-;89;175','25=1.5/1.8 150=1.8/2.2','25=0.5/180 150=2.0/1250',C65,'400=15'+Q4,'1.0/1.7'),plots=(((98.1,505.9,269.2,690.7),3,20),((358.5,149.9,521.2,333.1),100,1e-5),((355.1,467.1,517.7,640.5),400)))
infineon('IDL10G65C5',650,10,VSON4,'Rev. 2.0, 2013-12-05',G5,('125=10;50;43;431;-;113;150','25=1.5/1.7 150=1.8/2.1','25=0.5/180 150=2.0/1250',C65,'400=15'+Q4,'0.8/1.1'),plots=(((101.5,487.9,272.5,672.),2.5,20),((364.9,165.3,505.5,327.8),100,1e-5),((355.3,466.8,517.8,640.1),400)),hot=HOT5[1:],
    notes=['The key table on p. 2 gives the 10 A for TC below 150 C, the ratings on p. 4 for TC below 125 C; the ratings are kept.'])
infineon('IDW10G65C5',650,10,PG247({'1':'NC','2':'K (cathode, tab)','3':'A (anode)'},'The tab is the cathode, pin 2.'),'Rev. 2.2, 2013-01-15',G5,('130=10;58;46;431;-;65;175','25=1.5/1.7 150=1.8/2.1','25=0.5/180 150=2.0/1250',C65,'400=15'+Q4,'1.8/2.3'),plots=(((95.2,485.,268.1,675.4),3,20),((353.6,150.2,516.3,333.7),100,1e-5),((351.5,469.7,514.2,643.3),400)))
for _m,_r,*_n in (('IDH05G120C5','Rev. 2.2, 2021-03-01','161=5.0 135=9.2 25=19.1;59;50;472;-;109;175','25=1.50/1.8 150=1.95/2.6','25=2.5/33 150=12/175','1=301 400=21 800=17','800=24, 150 C','1.06/1.37'),
        ('IDH10G120C5','Rev. 2.2, 2021-03-01','155=10.0 135=15.2 25=31.9;99;84;711;-;165;175','25=1.5/1.8 150=2.0/2.6','25=4/62 150=22/320','1=525 400=37 800=29','800=41, 150 C','0.7/0.91'),
        ('IDH20G120C5','Rev. 2.2, 2021-03-01','150=20 135=27 25=56;198;168;1200;-;330;175','25=1.5/1.8 150=2.0/2.6','25=8.5/123 150=44/630','1=1050 400=74 800=59','800=82, 150 C','0.35/0.46'),
        ('IDM05G120C5','Rev. 2.1, 2021-06-09','164=5 135=10.8 25=22.2;59;50;472;-;144;175','25=1.50/1.8 150=1.95/2.6','25=2.5/33 150=12/175','1=301 400=21 800=17','800=24, 150 C','0.8/1.04'),
        ('IDM10G120C5','Rev. 2.1, 2021-06-09','160=10 135=18 25=38;99;84;711;-;223;175','25=1.5/1.8 150=2.0/2.6','25=4/62 150=22/320','1=525 400=37 800=29','800=41, 150 C','0.5/0.7')):
    infineon(_m,1200,int(_m[3:5]),PG220(9) if _m[2]=='H' else PG252,_r,G5H,_n)
infineon('IDW40G120C5B',1200,20,PG247({'1':'A1 (anode of diode 1)','2':'K (common cathode, tab)','3':'A2 (anode of diode 2)'},'Two diodes: every rating and curve in this record is for one of them; the sheet gives each value per leg and per device.'),'Rev. 2.2, 2021-03-01',G5H,('148=20 135=25 25=55;145;140;1575;-;201;175','25=1.4/1.65 150=1.7/2.30','25=12/166 150=59/850','1=1296 400=92 800=73','800=101, 150 C and 25 C','0.6/0.8'),
    plots=(((96.3,415.2,272.9,605.4),2.5,40),((365.5,119.6,506.1,282.),200,1e-4),((354.7,415.3,522.1,588.2),1600)),what='dual 1200 V 20 A per diode silicon carbide Schottky diode, common cathode, in TO-247-3')
for _m,*_n in (('IDH08G65C6','145=8 125=11 25=20;47;37;530;35;63;175','25=1.25/1.35 150=1.5','420@25=0.8/27 420@125=27 420@150=62','1=401 300=24 600=23','400=12.2'+Q4,'1.4/2.4'),
        ('IDH10G65C6','140=10 125=13 25=24;55;44;600;44;72;175','25=1.25/1.35 150=1.5','420@25=1.0/33 420@125=33 420@150=77','1=495 300=29 600=28','400=14.7'+Q4,'1.3/2.1'),
        ('IDH20G65C6','135=20 125=22 25=41;99;79;780;87;108;175','25=1.25/1.35 150=1.5','420@25=2.0/67 420@125=66 420@150=153','1=970 300=57 600=55','400=26.8'+Q4,'0.8/1.3')):
    infineon(_m,650,int(_m[3:5]),PG220(8),'Rev. 2.0, 2017-05-23',G6,_n,(3,4))


# --- ST
LEFT = 'The sheet names the leads by letter; numbered here from the left with the leads down, the tab last.'
def st220(page,ins=False):
    return leads('TO-220-2 insulated (ST TO-220AC Ins)',[15.9,10.4,4.6],{'1':'K (cathode)','2':'A (anode)'},f'p. 1 leads, p. {page} package data: A, B and C, maxima','Insulated package: the tab is isolated from the diode for 2500 V RMS (p. 1). '+LEFT.replace(', the tab last','')) if ins \
        else leads('TO-220-2 (ST TO-220AC)',[15.75,10.4,4.6],K12,f'p. 1 leads, p. {page} package data: L6, H2 and A, maxima',LEFT)
NCK = {'1':'NC','2':'A (anode)','3':'K (cathode, tab)'}
STD = lambda a:dict(name='TO-252-2 (DPAK, ST)',body_mm=[6.6,6.2,2.4],pins=NCK,lands_mm=[[1,-2.286,3.95,1.5,2.8],[2,2.286,3.95,1.5,2.8],[3,0,-2.3,6.3,6.1]],
    loc=f'p. 1 leads, p. {a} package data (body maxima) and recommended footprint: tab pad 6.3 x 6.1 mm, lead pads 1.5 x 2.8 mm, 4.572 mm apart, 10.7 mm over all',note=LEFT)
STG = lambda a:dict(name='TO-263-2 (D2PAK, ST)',body_mm=[10.4,9.35,4.6],pins=NCK,lands_mm=[[1,-2.54,6.7,1.6,3.5],[2,2.54,6.7,1.6,3.5],[3,0,-3.575,12.2,9.75]],
    loc=f'p. 1 leads, p. {a} package data (body maxima) and recommended footprint: tab pad 12.2 x 9.75 mm, lead pads 1.6 x 3.5 mm, 5.08 mm apart, 16.9 mm over all',note=LEFT)
S1,S3,S6 = '^^Figure 1\\.','^^Figure 3\\.','^^Figure 6\\.'


def st(mpn,code,amps,package,rev,short,again,top=None,**k):
    if top:
        k.update(vf=(4,S1,[175,150,100,25],1,None),ir=(4,S3,[25,150,175],1,(lin(0,650),log(1e-2,top))),cj=(5,S6,None),crossed=True,ambient=dict(vf='TA',ir='TJ',cj='TJ'),
            labels={S1:'Figure 1 Forward voltage drop versus forward current (typical values, low level)',S3:'Figure 3 Reverse leakage current versus reverse voltage applied',S6:'Figure 6 Junction capacitance versus reverse voltage applied'})
    add(mpn,code,'STMicroelectronics',shorthand(650,amps,(2,2,3),*short)+f'\nifrm_A|2|//{again.split()[0]}|1|repetitive peak, duty 0.1, TC {again.split()[1]} C, TJ 175 C',package,650,amps,
        f'ST STPSC{"H" if "H" in mpn else ""} series, silicon carbide (SiC) Schottky diode'+('' if 'H' not in mpn else ', high surge'),revision=rev,**k)


for _m,_c,_a,_r,_t,_case,_hot,_agn,_p,_s,_v,_i,_q in (('STPSC6H065','C2970591',6,'DS9064 Rev 9, January 2020',100,135,110,'25','1.6/2.4 2.9/4.2','60;52@125;400;-;-;175','25=1.56/1.75 150=1.98/2.50','25=5/60 150=50/250',('0=300 400=30','400=18')),
        ('STPSC8H065','C2970570',8,'DS9225 Rev 8, January 2020',1000,140,95,'33','1.3/1.6 2.45/3.8','75;69@125;420;-;-;175','25=1.56/1.75 150=1.98/2.50','25=7/80 150=65/335',('0=414 400=38','400=23.5'))):
    for _end,_pkg in (('D',st220(11)),('DI',st220(13,True)),('B-TR',STD(7)),('G-TR',STG(9))):
        _ins = _end=='DI'
        st(_m+_end,_c,_a,_pkg,_r,(f'{_hot if _ins else _case}={_a};{_s}',_v,_i,*_q,_p.split()[_ins]),f'{_agn} {95 if _ins else _case}',_t)
st('STPSC10065D','C2942354',10,st220(7),'DS12185 Rev 3, March 2021',('150=10;48;39@125;210;-;-;175','25=1.30/1.45 150=1.45/1.65 175=1.50','25=7/130 150=53/900','0=670 400=55','400=34','1.0/1.5'),'42 150',figures_why='The curves of the figures are drawn in many short pieces that the figure readers do not join; not read.')


# --- GeneSiC
GN = {'12A':leads('TO-220-2 (TO-220AC)',[16.,10.36,4.64],K12,'p. 6 package outline, maxima','The sheet calls the tab Case; numbered 3 here.'),
    'H':leads('TO-247-2',[21.1,16.13,5.21],K12,'p. 6 package outline, maxima; leads 10.88 mm apart','The sheet calls the tab Case; numbered 3 here.'),
    'E':dict(name='TO-252-2 (DPAK)',body_mm=[6.73,6.22,2.38],pins=K12,lands_mm=[[1,-2.29,4.,1.4,3.],[2,2.29,4.,1.4,3.],[3,0,-2.25,6.,6.5]],
        loc='p. 6 package outline (body maxima) and recommended solder pad layout: tab pad 6.00 x 6.50 mm, lead pads 1.40 x 3.00 mm at 2.29 mm from the centre line, 6.25 mm from the centre of the tab pad to theirs',note='The sheet calls the tab Case; numbered 3 here.')}


def genesic(mpn,volts,amps,package,rev,short,avalanche):
    add(mpn,mpn,'GeneSiC',shorthand(volts,amps,(1,2),*short)+f'\neas_J|1|//{avalanche.split()[0]}|0.001|single pulse, L {avalanche.split()[1]} mH, IAS {amps:g} A',GN[package],volts,amps,'GeneSiC Gen4 MPS series, silicon carbide (SiC) merged-PiN Schottky diode',
        revision=rev,address=f'https://genesicsemi.com/sic-schottky-mps/{mpn}/{mpn}.pdf',figures_why='The figures are pictures without vector curves; not read. The maker\'s straight-line forward model stands in the vf_knee and rd rows.',line=5)


genesic('GB05MPS17-247',1700,5,'H','Rev 21/Jun',('165=5 135=11 100=16;54;43;270;32;155;175','25=1.5/1.8 175=2.1','25=1/10 175=5','1=470 1200=26','600=37, 200 A/us + 1200=54, 200 A/us','0.97@2'),'131 10.4')
genesic('GD05MPS17H',1700,5,'H','Rev 21/Jun',('164=5 135=10 100=15;50;40;250;30;141;175','25=1.5/1.8 175=2.1','25=1/20 175=4','1=361 1200=20','600=28, 200 A/us + 1200=41, 200 A/us','1.06@2'),'100 8')
genesic('GD02MPS12E',1200,2,'E','Rev 21/Jul',('166=2 135=5 100=7;16;12;80;9;65;175','25=1.5/1.8 175=1.9','25=1/10 175=2','1=73 800=4','400=4, 200 A/us + 800=6, 200 A/us','2.31@2'),'19 9.0')
genesic('GD05MPS12A',1200,5,'12A','Rev 1, July 2020',('157=5 135=8 100=12;50;40;250;30;78;175','25=1.5/1.8 175=1.9','25=1/5 175=4','1=184 800=11','400=11, 200 A/us + 800=16, 200 A/us','1.92@2'),'55 4.3')
genesic('GD10MPS12A',1200,10,'12A','Rev 21/Jul',('157=10 135=16 100=24;80;64;400;48;163;175','25=1.5/1.8 175=1.9','25=1/10 175=7','1=367 800=21','400=22, 200 A/us + 800=32, 200 A/us','0.92@2'),'91 1.8')
genesic('GD10MPS12E',1200,10,'E','Rev 21/Jul',('160=10 135=18 100=26;80;64;400;48;198;175','25=1.5/1.8 175=1.9','25=1/10 175=7','1=367 800=21','400=22, 200 A/us + 800=32, 200 A/us','0.76@2'),'91 1.8')
genesic('GD20MPS12H',1200,20,'H','Rev 22/May',('151=20 135=27 100=39;160;128;800;96;234;175','25=1.5/1.8 175=1.9','25=1/10 175=14','1=737 800=43','400=45, 200 A/us + 800=65, 200 A/us','0.64@2'),'181 0.9')


def straight(pdf,page):
    """The forward model a sheet prints, VF = VBI + RDIFF*IF with VBI and RDIFF as polynomials of the junction temperature: its values at 25 and 125 C."""
    t = text(pdf,page)
    m,n,a,b,c = (float(re.search(rf'\b{k} = (-?[\d.e-]+) \(',t)[1]) for k in 'mnabc')
    out = {}
    for tj,tag in ((25,''),(125,'_125C')):
        why = f"at TJ {tj} C, from the maker's straight-line model VF = VBI + RDIFF*IF with "
        out[f'vf_knee_fit{tag}_V'] = dict(typ=base.sig(n+m*tj),cond=why+f'VBI = {m:g}*TJ + {n:g} V',src='ds',loc=f'p. {page} Forward Curve Model Equation',method='computed')
        out[f'rd_fit{tag}_ohm'] = dict(typ=base.sig(a*tj**2+b*tj+c),cond=why+f'RDIFF = {a:g}*TJ^2 + {b:g}*TJ + {c:g} ohm',src='ds',loc=f'p. {page} Forward Curve Model Equation',method='computed')
    return out


def tables(mpn,cache):
    """The record of a sheet whose figures are pictures: its tables, and a gap for each curve."""
    f = PARTS[mpn][0]
    if 'vf' in f:
        base.ordered = by_top if f.get('by_top') else ordered
        return onsemi(mpn,cache)
    pdf = cache/('lcsc' if re.fullmatch(r'C\d+',f['file']) else f['maker'].lower())/(f['file']+'.pdf')
    p = base.declared(pdf,f['rows'].strip())
    for k,v in p.items():
        v['loc'] = re.match(r'p\. \d+',v['loc'])[0]+(' Maximum ratings' if k[:3] in ('vrr','if_','ifs','ifr','tj_','pd_') else ' Thermal characteristics' if k.startswith('theta') else ' Electrical characteristics')
    if 'line' in f:
        p.update(straight(pdf,f['line']))
    gaps = [dict(key='spice_model',reason=f['model_why'])]+[dict(key=k,reason=f['figures_why']) for k in ('vf_vs_if','ir_vs_vr','cj_vs_vr')]
    gaps += [dict(key='qrr_nC',reason='No reverse-recovery data published: a Schottky diode has only the charge of its junction, the qc rows.')]+[dict(key=k,reason=v) for k,v in f.get('why',{}).items()]
    if 'lands_mm' not in f['package']:
        gaps.append(dict(key='lands_mm',reason='The data sheet gives no land pattern.'))
    gaps.append(dict(key='stock',reason='No distributor listing looked up.'))
    address = f['address'] if 'address' in f else pdf.with_suffix('.url').read_text().strip()
    source = dict(id='ds',kind='datasheet',url=address,revision=f['revision'],retrieved=base.datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=base.hashlib.sha256(pdf.read_bytes()).hexdigest())
    vf,ir = p['vf_V'],p['ir_uA']
    return dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'diode'},status='research record',
        summary=f"{mpn}: {f['what']}; VF {vf.get('typ') or vf['max']:g} V {'typ' if 'typ' in vf else 'max'} ({vf['cond'].split(',')[0]}), IR {ir['max']:g} uA max at 25 C, no curves, no SPICE model.",
        family=f['family'],variants=[],sources=[source],package={**{k:v for k,v in f['package'].items() if v is not None},'src':'ds'},params=p,curves={},models=[],gaps=gaps,notes=f.get('notes',[]))


def by_top(curves,temps,what,x_for=None):
    """Forward curves whose foot is too noisy to tell them apart: named by their voltage at the highest current common to all, far above the crossing."""
    if not x_for or len(curves)!=len(temps):
        return ordered(curves,temps,what,x_for)
    at = min(c[-1][0] for c in curves)
    volts = [base.figcurves.value(c,at) for c in curves]
    if min(b-a for a,b in zip(sorted(volts),sorted(volts)[1:]))<2*x_for:
        raise ValueError(f'{what}: the curves do not part at {at:g} A')
    return dict(zip(sorted(temps),[c for _,c in sorted(zip(volts,curves),key=lambda q:q[0])]))


DRAWN = {           # finds of curvecheck.py that were compared with the page and are what the sheet draws
    'C3D02060E':dict(vf_vs_if_175C='the line of the figure has a shoulder near 0.1 A'),
    'C4D05120E':dict.fromkeys(('vf_vs_if','vf_vs_if_75C','vf_vs_if_125C'),'the lines of the figure are ragged, the trace of a measurement'),
}
for _m,_d in DRAWN.items():
    if _m in PARTS:                 # a sheet that is not in the cache leaves its parts out
        PARTS[_m][0]['drawn'] = _d


onsemi,ordered = base.record,base.ordered


def main():
    base.record = tables
    base.PARTS.clear()
    base.PARTS.update(PARTS)
    return base.main()


if __name__=='__main__':
    sys.exit(main())
