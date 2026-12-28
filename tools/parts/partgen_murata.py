# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Murata GRM, GRT, GCM and GCJ MLCCs from Murata's own published data.

    python partgen_murata.py CACHE_DIR PART [PART ...] [--out records/capacitor] [--check]

Per part it reads the SimSurfing product list (mlcc.csv), the reference sheet and the
technical-data PDF, the characteristics service (C against DC bias and temperature, heating
against ripple current, |Z| and R) and one SPICE netlist per DC bias. ESR, |Z| and SRF are
computed from the netlist elements (ESL from those curves, capesl.py) and compared with the service's measured |Z| and R curves; a
part whose netlist misses them is refused. Every download is kept in CACHE_DIR (one connection, a
pause after each request) and never committed.

--check: regenerate parts that already have a record and compare the shared numbers with it;
writes nothing.
"""
import argparse
import csv
import datetime
import hashlib
import io
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
import capesl
import figcurves
from haslam.parts import library as partlib

SERVICE = 'https://ds.murata.co.jp/simserve/characteristics?'
LIST = 'https://ds.murata.co.jp/simsurfing_data/data/mlcc.zip'
MEAS = 'https://ds.murata.co.jp/simsurfing_data/pdf/en-us/mlcc/sim_mlcc_measuringcond_e.pdf'
SPEC = 'https://pim.murata.com/asset/pim4/ceramicCapacitorSMD/{}-01A-EN_PDF_CERAMICCAPACITORSMD'
BIASES = (3.3,5,9,12,16,24,36,48,80)          # V; those within the rating are used
DERATING = ('Murata marks this part "Volt. & temp. derating recommended product" (tech p. 1, below the rating row). The sheet gives no derating figures: '
            'run it below its rated voltage and its maximum temperature.')
NETLIST_BIASES = (0,3.3,5,12,24,48)
SERIES_SHEET = 'GRM32EC72A106KE05'            # its Table 2 states the GRM reflow lands by chip size, not by part
PAUSE_S = 1.0
DERATED_150C = .5                              # of the rated voltage, end of the derating figure of the X8L(MURATA) sheets
TWO_ENDS = {'1':"terminal (no polarity; pin numbering is this record's convention)",'2':'terminal'}
Z_TOL,ESR_TOL = 0.03,0.10                     # largest netlist-to-measurement error accepted, 100 kHz-100 MHz
UNIT = {'p':1e-12,'n':1e-9,'u':1e-6,'μ':1e-6,'µ':1e-6,'':1.}


class Cache:
    """Downloads kept on disk with their retrieval date; one request at a time, gentle on refusals."""

    def __init__(self,root):
        self.root = Path(root)
        self.root.mkdir(parents=True,exist_ok=True)

    def get(self,name,url):
        path = self.root/name
        if not path.exists():
            for attempt in range(3):
                try:
                    req = urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
                    data = urllib.request.urlopen(req,timeout=90).read()
                    break
                except urllib.error.HTTPError as e:
                    if e.code not in (429,503) or attempt==2:
                        raise
                    time.sleep(float(e.headers.get('Retry-After') or 20*2**attempt))
            path.write_bytes(data)
            time.sleep(PAUSE_S)
        data = path.read_bytes()
        day = datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
        return data,hashlib.sha256(data).hexdigest(),day

    def text(self,name):
        """pdftotext -layout pages of a cached PDF."""
        out = subprocess.run(['pdftotext','-layout',str(self.root/name),'-'],check=True,capture_output=True)
        return out.stdout.decode('utf-8','replace').split('\f')


def sig(x,n=4):
    return float(f'{x:.{n}g}')


def key(v):
    """3.3 -> '3p3', 12 -> '12' (the names existing records use)."""
    return f'{v:g}'.replace('.','p')


def chara_url(part,kind,**param):
    q = [dict(partnumber=part,chara_type=kind,parameter=param,WorkInfo=dict(color='#EA002A',graph_set_y_name=''))]
    return SERVICE+'callback=nothing&ReqType=Characteristics&ReqChara='+ \
        urllib.parse.quote(json.dumps(q,separators=(',',':')),safe='')+'&CallBack=&WorkInfo=0'


def netlist(text):
    """Series ladder of a Murata .mod: {(node, node): [(type, value) in parallel]}."""
    branches = {}
    for line in text.splitlines():
        m = re.match(r'([CLR])\d+\s+(\S+)\s+(\S+)\s+([-+.\deE]+)\s*$',line.strip())
        if m:
            branches.setdefault((m[2],m[3]),[]).append((m[1],float(m[4])))
    if not branches:
        raise ValueError('no elements in netlist')
    ins = [a for a,_ in branches]
    outs = [b for _,b in branches]
    if len(set(ins))!=len(ins) or len(set(outs))!=len(outs) or 'port1' not in ins or 'port2' not in outs:
        raise ValueError('netlist is not a series ladder')
    return branches


def impedance(branches,f):
    """Series sum over node pairs of the parallel elements between them (checked by netlist())."""
    s = 2j*np.pi*np.asarray(f,float)
    z = 0
    for elements in branches.values():
        y = sum({'R':lambda v:1/v+0*s,'C':lambda v:s*v,'L':lambda v:1/(s*v)}[t](v) for t,v in elements)
        z = z+1/y
    return z


def curves_of(data):
    text = data.decode('utf-8','replace')
    rows = json.loads(text)['JsonCharaData'][0]['charadata']
    out = []
    for r in rows:
        pts = [(p[0][0],p[1][0]) for p in r['data'] if p[0] and p[1]]
        if r.get('error') or len(pts)<2:
            raise ValueError(f"service: {r.get('error') or 'no data'} ({r.get('caption2')})")
        out.append((r['caption2'],pts))
    return out


def land_row(pages,size,tol):
    """Reflow lands (a, b, c ranges, page, row label) for a chip size and its larger L/W tolerance."""
    num = r'(\d+(?:\.\d+)?)(?:\s*to\s*(\d+(?:\.\d+)?))?'
    for i,page in enumerate(pages,1):
        if 'Land Dimensions' not in page or 'Reflow Soldering Method' not in page:
            continue
        body = page.split('Reflow Soldering Method',1)[1].split('Table 3')[0]
        rows = []
        for line in body.splitlines():
            m = re.search(r'(\d\.\d+×\d\.\d+)\s*(?:[(（]([^)）]*)[)）])?\s+'+num+r'\s+'+num+r'\s+'+num+r'\s*$',line)
            if m and m[1]==size:
                r = [float(x) if x else None for x in m.groups()[2:]]
                rng = [(r[j],r[j+1] if r[j+1] is not None else r[j]) for j in (0,2,4)]
                rows.append((m[2] or '',rng))
        for label,rng in rows:
            tols = [float(x) for x in re.findall(r'\d+\.\d+',label)]
            if not label or ('within' in label and tol<=tols[0]+1e-9) or any(abs(tol-t)<1e-9 for t in tols):
                return rng,i,f'{size} ({label})' if label else size
    raise ValueError(f'no reflow land row for {size} +-{tol}')


def dims(row):
    """'3.2±0.3' or '1.6+0.2/-0.1' -> (min, typ, max)."""
    row = row.replace('\xad','-')                       # some sheets print the minus as a soft hyphen
    m = re.fullmatch(r'([\d.]+)±([\d.]+)',row)
    if m:
        t,d = float(m[1]),float(m[2])
        return sig(t-d),t,sig(t+d)
    m = re.fullmatch(r'([\d.]+)\+([\d.]+)/?-([\d.]+)',row)
    if not m:
        raise ValueError('dimension '+row)
    return sig(float(m[1])-float(m[3])),float(m[1]),sig(float(m[1])+float(m[2]))


def interp(pts,x):
    xs,ys = zip(*pts)
    if not xs[0]<=x<=xs[-1]:
        raise ValueError(f'{x} outside vendor curve')
    return float(np.interp(x,xs,ys))


def record(part,cache,use=''):
    raw,sha,day = cache.get('mlcc.zip',LIST)
    listing = csv.DictReader(io.TextIOWrapper(zipfile.ZipFile(io.BytesIO(raw)).open('mlcc.csv'),'utf-8'))
    row = next((r for r in listing if r['part_number']==part),None)
    if row is None:
        raise ValueError('not in mlcc.csv')
    src = [dict(id='list',kind='web',url=LIST,revision='SimSurfing MLCC product list mlcc.csv inside mlcc.zip, as served '+day,
                retrieved=day,sha256=sha)]

    def add(id,kind,url,name,revision,note=None):
        data,h,d = cache.get(name,url)
        src.append(dict(id=id,kind=kind,url=url,revision=revision,retrieved=d,sha256=h,**({'note':note} if note else {})))
        return data

    # reference sheet and technical data
    sheet = part
    try:
        add('spec','datasheet',SPEC.format(part),f'{part}.spec.pdf','')
    except urllib.error.HTTPError as e:
        if e.code!=403 or not part.startswith('GRM'):     # the host's answer for a sheet it does not have
            raise
        sheet = SERIES_SHEET
        add('spec','datasheet',SPEC.format(sheet),f'{sheet}.spec.pdf','',
            f'Sheet of another GRM part: Murata serves none for {part}. Used only for the land table, which it states for the whole GRM series by chip size.')
    own = sheet==part
    pages = cache.text(f'{sheet}.spec.pdf')
    flat = '\n'.join(pages)
    asof = re.search(r'specifications in this catalog are as of ([\w. ]+,\d{4})',flat)
    if sheet+'_' not in flat or not asof:
        raise ValueError('reference sheet does not name the part')
    src[-1]['revision'] = f'Murata reference sheet {sheet}-01A ({len([p for p in pages if p.strip()])} pages); printed: "Product specifications in this catalog are as of {asof[1]}"'
    turl = SERVICE+f'ReqType=TechPDF&partnumber={part}&techpdfname=technical_pdf_Capacitor01&lang=en'
    add('tech','characterization',turl,f'{part}.tech.pdf','')
    tech = '\n'.join(cache.text(f'{part}.tech.pdf'))
    asof = re.search(r'specifications in this PDF are as of ([\w. ]+?\d{4})',tech)
    src[-1]['revision'] = 'Murata "Chip Multilayer Ceramic Capacitor Electrical Characteristics Data" (generated PDF, 1 page)'+(f'; printed: "Product specifications in this PDF are as of {asof[1]}"' if asof else '')
    add('meas','application-note',MEAS,'measuringcond.pdf','SimSurfing Multilayer Ceramic Capacitors Characteristics Viewer Measurement Conditions, September 2022')

    rated,tc = float(row['rvol']),row['tempchar']
    class1 = tc in ('C0G','U2J','X8G','NP0')
    at_page = next((i for i,p in enumerate(pages[:5]) if 'Temp. coeff. or Cap. Change' in p),1)
    values = pages[at_page]                                # "Rated Value": p. 2, on automotive sheets p. 3
    std = re.search(r'Public STD Code[：:]\s*\[(\w+)\(MURATA\)\]',values) if own else None
    if std:                                                # Murata's own code: near the EIA one, with conditions of its own
        tc = std[1]+'(MURATA)'
    halved = own and 'with 50% rated voltage applied' in re.sub(r'\s+',' ',values)
    m = re.fullmatch(r'([\d.]+)([pnuμµ]?)F',row['capacitance_u'])
    cap = sig(float(m[1])*UNIT[m[2]]*1e6,6)
    m = re.search(r'Capacitance\s+([\d.]+)\s*([pnuμµ]?)F to ([\d.]+)\s*([pnuμµ]?)F\s+(\S+ / \S+)',tech)
    if not m:
        raise ValueError('tech PDF: capacitance limits')
    cmin,cmax,ccond = sig(float(m[1])*UNIT[m[2]]*1e6,5),sig(float(m[3])*UNIT[m[4]]*1e6,5),m[5]
    if not cmin<cap<cmax:
        raise ValueError('capacitance limits do not bracket the nominal')
    P,C = {},{}
    P['capacitance_uF'] = dict(min=cmin,typ=cap,max=cmax,cond=ccond+', 25 C',src='tech',loc='section 2 "Capacitance, D.F. and I.R."')
    tol = float(re.search(r'±([\d.]+)%',row['tolerance'])[1])
    P['capacitance_tolerance_pct'] = dict(min=-tol,max=tol,cond=ccond,src='list',loc='mlcc.csv column tolerance')
    if own and not re.search(rf'DC\s*{rated:g}V',flat) or not re.search(rf'(?<![\d.]){rated:g}Vdc',tech):
        raise ValueError('rated voltage differs between list, technical data and reference sheet')
    P['rated_V'] = dict(max=rated,cond='rated DC voltage; with AC superimposed, V(peak-to-peak) or V(zero-to-peak), whichever is larger, within rating',
                        src='tech',loc='header row "Rated Volt."; mlcc.csv column rvol')
    if own and 'Rated Voltage Derating' in values:
        if not re.search(r'exceeds 125.C',values) or float(row['opetemp-max'])!=150:
            raise ValueError('voltage derating not understood')
        P['rated_V']['cond'] = 'rated DC voltage up to 125 C product temperature, above it derated (category_V); '+P['rated_V']['cond'].split('; ',1)[1]
        P['category_V'] = dict(max=sig(DERATED_150C*rated),cond='highest DC voltage at 150 C product temperature; between 125 and 150 C on the straight line from the rated voltage',src='spec',
                               loc=f'p. {at_page+1} "Rated Voltage Derating", figure: {100*DERATED_150C:g} % of the rated voltage at 150 C',method='computed')
    m = re.search(r'(\d+)%\s*$',next((l for l in tech.splitlines() if part in l),''))
    if m:
        P['endurance_test_voltage_pct'] = dict(typ=int(m[1]),cond='durability (high-temperature load) test voltage as % of rated, at maximum operating temperature',src='tech',loc='header row "Durability (%Rated Volt.)"')
    P['temperature_min_C'] = dict(min=float(row['opetemp-min']),cond=f'operating temperature, {tc}',src='list',loc='mlcc.csv columns opetemp-min, tempchar')
    P['temperature_max_C'] = dict(max=float(row['opetemp-max']),cond=f'operating temperature, {tc}',src='list',loc='mlcc.csv column opetemp-max')
    m = re.search(r'(-?\d+) to (\d+) ?%',values)
    if own and m and not class1:
        P['capacitance_temperature_change_pct'] = dict(min=int(m[1]),max=int(m[2]),cond=f'{tc} over its temperature range, '+('with 50 % of the rated voltage applied (Murata\'s special characteristic)' if halved else 'no DC bias')+', reference 25 C',src='spec',loc=f'p. {at_page+1} "Rated Value" (Temp. coeff. or Cap. Change)'+(' and its footnote' if halved else ''))
    m = re.search(r'(-?\d+) ?(?:\+/-|±) ?(\d+) ?ppm',values)
    if own and m and class1:
        P['capacitance_temperature_coefficient_ppm_C'] = dict(min=int(m[1])-int(m[2]),typ=int(m[1]),max=int(m[1])+int(m[2]),cond=f'{tc}, 25 to 125 C',src='spec',loc=f'p. {at_page+1} "Rated Value" (Temp. coeff. or Cap. Change)')
    m = re.search(r'D\.F\.\s+([\d.]+)\s*\(max',tech)
    if m:
        P['dissipation_factor_fraction'] = dict(max=float(m[1]),cond=ccond,src='tech',loc='section 2 "D.F."')
    m = re.search(r'(?<![\w.])Q\s+(\d+)\s*\(min',tech)
    if m:
        P['q_factor_ratio'] = dict(min=int(m[1]),cond=ccond,src='tech',loc='section 2 "Q"')
    m = re.search(r'I\.R\.\s+([\d.]+)\s*([MG])ohm\s*\(min\.?\)\s+(.*?)(?:\s{2,}|$)',tech,re.M)
    if m:
        P['insulation_resistance_Mohm'] = dict(min=float(m[1])*(1000 if m[2]=='G' else 1),cond=m[3].strip(),src='tech',loc='section 2 "I.R."')
    m = re.match(r'[\d.]+',row['SRF(MHz)'])
    if m:
        P['srf_MHz'] = dict(typ=float(m[0]),cond='self-resonant frequency, 0 V, 25 C (Murata list value)',src='list',loc='mlcc.csv column SRF(MHz)')

    # measured characteristics
    vac = re.search(r'/ ?([\d.]+)Vrms',row['Condition'])[1]
    vtc = re.search(r'/ ?([\d.]+)Vrms',row['TC_Condition'])[1]
    refused = {}

    def chara(id,kind,**param):
        name = f'{part}.{id}.json'
        try:
            data,h,d = cache.get(name,chara_url(part,kind,**param))
            got = curves_of(data)
            if not got:
                raise ValueError('empty answer')
        except (ValueError,KeyError,IndexError,urllib.error.HTTPError) as e:
            refused[id] = str(e)[:120]
            return None
        src.append(dict(id=id,kind='characterization',url=chara_url(part,kind,**param),retrieved=d,sha256=h,
                        revision='SimSurfing characteristics service JSON, caption "'+'; '.join(c for c,_ in got)+'"'))
        return got

    def curve(name,x,y,pts,cond,id,loc,n=60,digits=4):
        step = max(1,-(-(len(pts)-1)//n))
        keep = pts[::step]+([pts[-1]] if (len(pts)-1)%step else [])
        C[name] = dict(x=x,y=y,points=[[sig(a,5),sig(b,digits)] for a,b in keep],cond=cond,src=id,
                       loc=loc+(f', every {step}th vendor point' if step>1 else ''),method='vendor-data')

    cat = f"{row['Condition'].split('/')[0].strip()}, {vac} Vrms"
    used = [v for v in BIASES if v<=rated]
    for id,ac,temp,cname,cond in (('ss_dcbias_abs',vac,25,'capacitance_vs_dc_bias',f'25 C, {cat}, bias applied 60 s (LCR meter, meas p. 8)'),
                                  ('ss_dcbias_abs_ac0p01','0.01',25,'capacitance_vs_dc_bias_ac10mV','25 C, AC 0.01 Vrms (small signal)'),
                                  ('ss_dcbias_abs_ac0p01_85C','0.01',85,'capacitance_vs_dc_bias_ac10mV_85C','85 C, AC 0.01 Vrms')):
        got = chara(id,'c_dcbias_capacitance',tc=str(temp),ac=str(ac))
        if not got:
            continue
        unit = cunit(cache,part,id)
        pts = [(a,b*unit*1e6) for a,b in got[0][1]]
        if not 0.4*cap<pts[0][1]<1.6*cap:
            raise ValueError(f'{id}: {pts[0][1]} uF at 0 V for a {cap} uF part')
        curve(cname,'dc_bias_V','capacitance_uF',pts,cond,id,'SimSurfing C-DC bias (capacitance)',50)
        for v in ([0]+used if temp==25 else [v for v in used if v in (12,24,48)]):
            if v==0 and id=='ss_dcbias_abs':
                continue
            suffix = '' if id=='ss_dcbias_abs' else '_smallsignal' if temp==25 else '_85C_smallsignal'
            P[f'capacitance_bias_{key(v)}V{suffix}_uF'] = dict(typ=sig(interp(pts,v)),src=id,method='vendor-data',
                cond=f'{v:g} V DC, {temp} C, '+(f'{cat} (catalogue condition)' if id=='ss_dcbias_abs' else 'AC 0.01 Vrms (small signal)'),
                loc='C-DC bias (capacitance) curve, linear interpolation between vendor points')
    half = f'{rated/2:g}'
    for id,dc,cname,cond in (('ss_temp_abs','0','capacitance_vs_temperature','0 V DC'),
                             ('ss_temp_abs_dc'+key(rated/2),half,f'capacitance_vs_temperature_dc{key(rated/2)}V',f'{half} V DC (50 % of rated)')):
        got = chara(id,'c_temp_capacitance',dc=dc,ac=vtc)
        if got:
            unit = cunit(cache,part,id)
            curve(cname,'temperature_C','capacitance_uF',[(a,b*unit*1e6) for a,b in got[0][1]],cond+f", {row['TC_Condition'].split('/')[0].strip()}, {vtc} Vrms",id,'SimSurfing C-Temp. (capacitance)',36)
    got = chara('ss_temprise','temp_rise')
    board = f'DC bias 50 % of rated ({half} V), base temperature 25 +- 3 C, part on a glass-epoxy board in an acrylic box, surface temperature by infrared thermometer (meas p. 12)'
    for caption,pts in got or []:
        f = caption.strip()
        tag = re.sub(r'[^\w]','p',f)
        if not re.fullmatch(r'[\dp]+[kMG]Hz',tag):
            raise ValueError('ripple caption '+caption)
        mono = [p for i,p in enumerate(pts) if i==0 or p[0]>pts[i-1][0]]
        curve('temperature_rise_vs_ripple_current_'+tag,'ripple_current_A','temperature_rise_K',mono,f'{f} sine, RMS current, '+board,'ss_temprise',f'SimSurfing Temp.rise, {f} curve',20)
        ys,xs = [p[1] for p in mono],[p[0] for p in mono]
        if ys[0]<=20<=ys[-1] and all(a<b for a,b in zip(ys,ys[1:])):
            P[f'ripple_current_20K_{tag}_A'] = dict(typ=sig(float(np.interp(20,ys,xs)),3),cond=f'{f} sine ripple, '+board,src='ss_temprise',loc=f'temperature rise vs ripple current, {f} curve, linear interpolation at 20 K',method='computed')
    P['temperature_rise_max_K'] = dict(max=20,cond='Murata recommendation for self-heating by ripple current (no ripple-current rating is guaranteed)',src='meas',loc='p. 11 section 5')

    # netlists: ESR, |Z|, ESL, SRF per bias
    grid = np.logspace(3,9,97)
    fine = np.logspace(4,9,5001)
    top = 1e8                                             # highest frequency of the netlist-to-measurement check
    floor = 0.                                            # lowest frequency the netlist states it holds for
    mains = {}
    for v in [b for b in NETLIST_BIASES if b<=rated and not (class1 and b)]:
        id = f'net_dc{key(v)}'
        url = SERVICE+f'ReqType=GetNetList&partnumbers={part}&dc={v:g}&tc=25'
        data,h,d = cache.get(f'{part}.{id}.mod',url)
        text = data.decode('utf-8','replace')
        head = re.search(r'\.SUBCKT\s+(\S+)',text)
        said = re.search(r'DC Bias Voltage = ([\d.]+)V',text)
        if not head or not head[1].startswith(part) or not said or abs(float(said[1])-v)>1e-9:
            raise ValueError(f'{id}: not the netlist asked for')
        m = re.search(r'Frequency Range = ([\d.]+)([kMG]?)Hz-([\d.]+)([kMG]?)Hz',text)
        lo,hi = (float(m[i])*{'':1.,'k':1e3,'M':1e6,'G':1e9}[m[i+1]] for i in (1,3))
        if lo>1e5:                                        # small class I parts: a microwave model, 100 MHz to 8.5 GHz
            grid,fine,top,floor = np.logspace(np.log10(lo),np.log10(hi),97),np.logspace(np.log10(lo),np.log10(hi),5001),hi,lo
        date = re.search(r'Data Generated on (.*)',text)
        src.append(dict(id=id,kind='model',url=url,revision=f'Murata SPICE netlist {head[1]}.mod'+(f', "Data Generated on {date[1].strip()}"' if date else ''),retrieved=d,sha256=h))
        net = netlist(text)
        mains[v] = next(val for els in net.values() for t,val in els if t=='C')
        z,zf = impedance(net,grid),impedance(net,fine)
        unc = 'model of the measured part; not compared with SimSurfing curves at this bias'
        if v in (0,12):
            a,b = (chara(f'ss_{q}_dc{key(v)}',q,dc=f'{v:g}',tc='25',form='series',modeltype='precise') for q in ('z','r'))
            if a and b:
                fz = np.array([p[0] for p in a[0][1]])*funit(cache,part,f'ss_z_dc{key(v)}')
                mz = np.array([p[1] for p in a[0][1]])
                fr = np.array([p[0] for p in b[0][1]])*funit(cache,part,f'ss_r_dc{key(v)}')
                mr = np.array([p[1] for p in b[0][1]])
                kz,kr = (fz>=max(1e5,floor))&(fz<=top),(fr>=max(1e5,floor))&(fr<=top)
                if not kz.any() or not kr.any():
                    raise ValueError(f'{id}: no measured |Z| or R points in the checked range')
                ez = np.abs(np.abs(impedance(net,fz[kz]))/mz[kz]-1)
                er = np.abs(impedance(net,fr[kr]).real/mr[kr]-1)
                if ez.max()>Z_TOL or er.max()>ESR_TOL:
                    raise ValueError(f'{id}: netlist off the measured curves by |Z| {ez.max():.1%}, ESR {er.max():.1%}')
                unc = (f'model of the measured part; checked against the SimSurfing |Z| and R curves at the same bias, {max(1e5,floor)/1e6:g}-{top/1e6:g} MHz: '
                       f'max deviation |Z| {ez.max()*100:.2g} % (at {fz[kz][ez.argmax()]/1e6:.3g} MHz), ESR {er.max()*100:.2g} % (at {fr[kr][er.argmax()]/1e6:.3g} MHz)')
        tag = '' if v==0 else f'_dc{key(v)}V'
        cond = f'{v:g} V DC, 25 C, small signal, series connection, component only (land pattern and via holes removed, meas p. 4)'
        for name,y,pts,what in (('esr','esr_mohm',[[sig(f),sig(q*1e3)] for f,q in zip(grid,z.real)],'Re Z(f)'),('impedance','impedance_mohm',with_dip(grid,z,fine,zf),'|Z(f)|')):
            C[f'{name}_vs_frequency{tag}'] = dict(x='frequency_Hz',y=y,points=pts,cond=cond,src=id,
                                                  loc=f'{what} from the Murata netlist for this DC bias, all elements',method='model',uncertainty=unc)
        i = int(np.argmin(abs(zf)))
        P[f'srf_model{tag}_MHz'] = dict(typ=sig(fine[i]/1e6,3),cond=f'frequency of minimum |Z| ({sig(abs(zf[i])*1e3,3):g} mohm), {v:g} V DC, 25 C, component only',src=id,loc='argmin |Z| on 5001 log-spaced points '+(f'{floor/1e6:g}-{top/1e6:g} MHz' if floor else '10 kHz-1 GHz')+' from the netlist',method='model')
        if i in (0,len(fine)-1):
            raise ValueError(f'{id}: no impedance minimum inside the netlist range')
        for k in (k for k in ((400,500,600,1000,2000) if v==0 else (500,)) if k*1e3>=floor):
            P[f'esr_{k}kHz{tag}_mohm' if k<1000 else f'esr_{k//1000}MHz{tag}_mohm'] = dict(typ=sig(float(impedance(net,[k*1e3])[0].real)*1e3),cond=f'{k} kHz, {v:g} V DC, 25 C',src=id,loc='Re Z of netlist',method='model')
        if v==0:
            capesl.put(P,C,id,note=' (Murata removes land pattern and via holes, meas p. 4)')

    # body and lands
    L,W = dims(row['L']),dims(row['W'])
    m = re.search(r'L\s+W\s+T\s*\n\s*(\S+)\s+(\S+)\s+(\S+)',tech)
    T = dims(m[3])
    for n,d in (('length',L),('width',W),('thickness',T)):
        P[f'body_{n}_mm'] = dict(min=d[0],typ=d[1],max=d[2],cond='',src='tech',loc='section 1 Dimension')
    size = f'{L[1]:.1f}×{W[1]:g}'
    rng,page,label = land_row(pages,size,round(max(L[2]-L[1],W[2]-W[1]),3))
    a,b,c = (sum(r)/2 for r in rng)
    for n,r in zip(('land_gap_a','land_length_b','land_width_c'),rng):
        P[n+'_mm'] = dict(min=r[0],max=r[1],cond=f'reflow soldering, chip {label}',src='spec',loc=f'p. {page} Table 2 Reflow Soldering Method')
    if floor:
        why = f'the Murata netlist holds from {floor/1e6:g} MHz (its own Frequency Range) and the measured curves start there'
        P['netlist_frequency_min_MHz'] = dict(min=floor/1e6,cond='lowest frequency the netlist, esr_vs_frequency and impedance_vs_frequency hold for',src='net_dc0',loc='header "Frequency Range"')
    metric,inch = re.match(r'(\d+)M?/(\d+)',row['LWSize_mm_inch']).groups()
    package = dict(name=f'{inch} ({metric} metric)',body_mm=[L[1],W[1],T[2]],pins=dict(TWO_ENDS),
                   lands_mm=[[1,-sig((a+b)/2),0,sig(b),sig(c)],[2,sig((a+b)/2),0,sig(b),sig(c)]],src='spec',
                   loc=f'p. {page} "2. Land Dimensions" Table 2 Reflow Soldering Method, row {label}: a {rng[0][0]} to {rng[0][1]}, b {rng[1][0]} to {rng[1][1]}, c {rng[2][0]} to {rng[2][1]} mm; mid values; a = gap between lands, b = land length along L, c = land width; centre x = (a + b)/2; body height: the maximum')

    gaps = []
    if floor:
        gaps.append(dict(key='esr_500kHz_mohm',reason='No ESR at converter frequencies: '+why+'. Below it use the nominal capacitance and dissipation_factor/q_factor.'))
    names = dict(ss_dcbias_abs='capacitance_vs_dc_bias',ss_dcbias_abs_ac0p01='capacitance_vs_dc_bias_ac10mV',
                 ss_dcbias_abs_ac0p01_85C='capacitance_vs_dc_bias_ac10mV_85C',ss_temp_abs='capacitance_vs_temperature',
                 ss_temprise='temperature_rise_vs_ripple_current')
    for id,why in refused.items():
        gaps.append(dict(key=names.get(id,id.replace('ss_temp_abs','capacitance_vs_temperature')+('V' if 'temp_abs_dc' in id else '')),reason=f'SimSurfing serves no data for this query ({why})'))
    notes = []
    if class1:
        notes.append(f'{tc} (class I): capacitance does not depend on DC bias or AC level to first order; use the nominal value with its tolerance.')
    elif 'capacitance_bias_0V_smallsignal_uF' in P:
        ss = P['capacitance_bias_0V_smallsignal_uF']['typ']
        notes.append(f'Class II AC-level dependence: at 0 V and 25 C the catalogue condition ({cat}) curve gives {C["capacitance_vs_dc_bias"]["points"][0][1]:g} uF, the 0.01 Vrms curve {ss:g} uF. Converter ripple of tens of mV is nearer the small-signal condition (engineering judgement, not a vendor statement): use the *_smallsignal_uF params and the netlist ESR/|Z| curves for ripple.')
        notes.append('Small-signal capacitance at DC bias (25 C, 0.01 Vrms): '+', '.join(f"{v:g} V {P[f'capacitance_bias_{key(v)}V_smallsignal_uF']['typ']:g} uF" for v in used)+'.')
    ambiguities = []
    pairs = [(v,P[f'capacitance_bias_{key(v)}V_smallsignal_uF']['typ'],P[f'capacitance_bias_{key(v)}V_uF']['typ']) for v in used
             if {f'capacitance_bias_{key(v)}V_smallsignal_uF',f'capacitance_bias_{key(v)}V_uF'}<=set(P)]
    if any(s>1.1*c for _,s,c in pairs):               # on nearly every part the two meet within 9 % at high bias
        ambiguities.append(dict(kind='condition',keys=['capacitance_vs_dc_bias','capacitance_vs_dc_bias_ac10mV'],
                                says=f'The two DC-bias curves Murata serves for this part separate at high bias (25 C, 0.01 Vrms against {cat}): '+'; '.join(f'{v:g} V {s:g} against {c:g} uF' for v,s,c in pairs if s>1.05*c)+'.',
                                used=f"both. For a design value take the lower, capacitance_vs_dc_bias (capacitance_bias_*V_uF); the small-signal values stand under capacitance_vs_dc_bias_ac10mV and capacitance_bias_*V_smallsignal_uF."))
    if 'temp. derating recommended' in tech:
        notes.append(DERATING)
    if row['production_status_en-us']!='B':
        notes.append(f"mlcc.csv production_status_en-us is {row['production_status_en-us']} (most parts carry B; the list does not explain its codes). Check availability before designing it in.")
    split = []
    for v in NETLIST_BIASES[1:]:
        p,z = P.get(f'capacitance_bias_{key(v)}V_smallsignal_uF'),C.get(f'impedance_vs_frequency_dc{key(v)}V')
        if p and z:
            f,r = min(C[f'esr_vs_frequency_dc{key(v)}V']['points'],key=lambda q:abs(q[0]-1e4))
            x = (dict(map(tuple,z['points']))[f]**2-r**2)**.5*1e-3
            c = 1e6/(2*np.pi*f*x)
            if abs(c/p['typ']-1)>0.05:
                split.append(f"{v:g} V {c:.3g} against {p['typ']:.3g} uF")
    if split:
        notes.append('Vendor data disagree by more than 5 %: effective capacitance at 10 kHz from the netlist against the 0.01 Vrms bias curve: '+', '.join(split)+'.')
    notes += ['Netlists are static small-signal models per DC bias and temperature; they do not model large-signal ripple, ageing or tolerance. They describe the component alone: add the land, via and plane inductance of the real board.',
              'Murata guarantees no ripple-current rating and recommends a self-heating limit of 20 K (meas p. 11); ripple_current_20K_* are the currents at that limit on Murata\'s board.' if any(k.startswith('ripple') for k in P) else 'No ripple-heating data is published for this part.',
              'Generated by partgen_murata.py.']
    val = f'{cap:g} uF' if cap>=0.1 else f'{cap*1e3:g} nF' if cap>=1e-3 else f'{cap*1e6:g} pF'
    summary = f'Murata {val} +-{tol:g} % {rated:g} V {tc} MLCC in {inch} ({metric}M)'+(f", {P['category_V']['max']:g} V at 150 C" if 'category_V' in P else '')+(f'; {use}' if use else '')+'. Vendor curves and per-bias netlists from SimSurfing; lands from Murata\'s '+part[:3]+' land table.'
    model = dict(kind='spice',url=SERVICE+f'ReqType=GetNetList&partnumbers={part}&dc=0&tc=25',
                 note='Murata SPICE netlist (.mod, series R-L-C ladder, "Copyright(C) Murata Manufacturing Co., Ltd."); static small-signal, one per dc=<V> and tc=<degC>. First series capacitor per bias at 25 C: '+', '.join(f'{v:g} V {sig(x*1e6,3):g} uF' for v,x in mains.items())+'. Files not committed.')
    return dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Murata',**{'class':'capacitor'},status='research record',summary=summary,
                family=f'Murata {part[:3]} ({metric}M) {tc} {rated:g} V',sources=src,package=package,params=P,curves=C,models=[model],gaps=gaps,**({'ambiguities':ambiguities} if ambiguities else {}),notes=notes)


def with_dip(grid,z,fine,zf):
    """[[Hz, mohm]] of |Z|: the grid, at which the ESR is given too, and as many of the fine points as a reader needs to stay within 2 % (the dip of a
    multilayer part is narrower than a step of the grid)."""
    pts = {sig(f):sig(q*1e3) for f,q in zip(grid,abs(z))}
    own = {sig(f):q*1e3 for f,q in (*zip(fine,abs(zf)),*zip(grid,abs(z)))}
    f = sorted(own)
    y = [own[k] for k in f]
    keep = figcurves.fill(f,y,[sig(q) for q in y],[k for k,q in enumerate(f) if q in pts],[.019*q for q in y])
    return [[f[k],sig(y[k])] for k in keep]


def _meta(cache,part,id):
    return json.loads((cache.root/f'{part}.{id}.json').read_bytes())['JsonCharaData'][0]['charadata'][0]


def cunit(cache,part,id):
    """Farads per unit of the service's capacitance axis."""
    return UNIT[_meta(cache,part,id)['y_subunit']]


def funit(cache,part,id):
    return {'':1.,'k':1e3,'M':1e6,'G':1e9}[_meta(cache,part,id)['x_subunit']]


def compare(new,old):
    """Largest relative differences between the shared params and curves of two records."""
    out = []
    for k,p in new['params'].items():
        q = old['params'].get(k)
        for f in ('min','typ','max'):
            if q and f in p and f in q:
                out.append((abs(p[f]-q[f])/(abs(q[f]) or 1),k+'.'+f,q[f],p[f]))
    for k,c in new['curves'].items():
        if k in old['curves'] and old['curves'][k]['y']==c['y']:
            r = dict(curves={k:old['curves'][k]})
            lo,hi = r['curves'][k]['points'][0][0],r['curves'][k]['points'][-1][0]
            for x,y in c['points']:
                if lo<=x<=hi:
                    o = partlib.interpolate(r,k,x,logx='frequency' in k,logy='frequency' in k)
                    out.append((abs(y-o)/(abs(o) or 1),f'{k}({x:g})',o,y))
    a,b = new['package'].get('lands_mm'),old['package'].get('lands_mm')
    if a and b:
        out += [(abs(x-y)/(abs(y) or 1),'lands_mm',y,x) for r,s in zip(a,b) for x,y in zip(r[1:],s[1:])]
    return sorted(out,reverse=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='+',help='PART or "PART=what it is used for"')
    ap.add_argument('--out',default=str(partlib.ROOT/'capacitor'))
    ap.add_argument('--check',action='store_true')
    a = ap.parse_args(argv)
    cache,failed = Cache(a.cache),0
    for item in a.parts:
        part,_,use = item.partition('=')
        path = Path(a.out)/partlib.filename(part)
        try:
            if not a.check and path.exists():
                raise ValueError('record exists')
            rec = record(part,cache,use)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,urllib.error.URLError) as e:
            failed += 1
            print(f'{part}: FAILED {e}')
            continue
        if a.check:
            diff = compare(rec,partlib.load(path))
            print(f'{part}: {len(diff)} shared values; largest differences:')
            for d,k,o,n in diff[:12]:
                print(f'  {d:8.2%} {k}: record {o:g}, regenerated {n:g}')
        else:
            partlib.write(path,rec)
            print(f"{part}: {len(rec['params'])} params, {len(rec['curves'])} curves, gaps {[g['key'] for g in rec['gaps']]}")
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
