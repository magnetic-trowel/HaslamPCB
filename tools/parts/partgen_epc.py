# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for EPC's enhancement-mode GaN transistors from the data sheet.

    python partgen_epc.py CACHE_DIR EPC2001C [...] | all [--out records/mosfet] [--rows]

CACHE_DIR/epc holds `<part>.pdf`. Tables are read by their printed rules (ruled.py), figures by the caption above their
frame, their curves by the legend. What differs from a silicon MOSFET is said in each record: no body diode (the channel
conducts in reverse at a higher voltage, without stored charge) and a gate rated for about 6 V.
"""
import argparse
import datetime
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import figcurves
import figread
import figvec
import partgen_fet
import ruled
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_nexfet import at,charge
from partgen_onsemi import inside,plain

sig = partgen_fet.sig
SYMBOL = {'BVDSS':'bvdss_V','IDSS':'idss_uA','VGSTH':'vgs_th_V','VSD':'body_diode_vf_V','CISS':'ciss_pF','COSS':'coss_pF','CRSS':'crss_pF','COSSER':'co_er_pF','COSSTR':'co_tr_pF',
          'RG':'rg_ohm','QG':'qg_nC','QGS':'qgs_nC','QGD':'qgd_nC','QGTH':'qg_th_nC','QOSS':'qoss_nC','QRR':'qrr_nC','RθJC':'theta_jc_K_W','RθJB':'theta_jb_K_W'}
UNIT = {'V':1,'mV':1e-3,'A':1,'mA':1e-3,'pF':1,'nF':1e3,'nC':1,'pC':1e-3,'Ω':1,'mΩ':1,'°C/W':1,'µA':1}
FACTOR = {('idss_uA','mA'):1e3,('idss_uA','µA'):1}
ROLES = dict(cap='Capacitance',gate='Gate Charge',rds_v='for Various Temperatures',diode='Reverse Drain',rds_t='Normalized On')


def caption(pdf,page,frame):
    """The words printed just above a frame, which hold the figure's title."""
    xml = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    x0,y0,x1,_ = frame
    words = [(float(m[2]),float(m[1]),m[5]) for m in re.finditer(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)<',xml)]
    return ' '.join(w for y,x,w in sorted((round(y),x,w) for y,x,w in words if y0-26<y<y0-3 and x0-45<x<x1+15)).replace('R DS(on)','RDS(on)')


# Axis ends read off the figure where the labels do not say them: exponents are raised digits, or the foot of the logarithmic axis is printed 0
ENDS = {'EPC2012C':{(3,450,150):(('linear',0,200),('log!',.1,1000))},'EPC2007C':{(3,450,150):(('linear',0,100),('log',.1,1000))}}
DIMENSION = {'IDSS':('µA','mA'),'IGSS':('µA','mA'),'BVDSS':('V',),'VGSTH':('V',),'VSD':('V',),'RDSON':('mΩ',),'RG':('Ω',)}


# side views in use, in um: die, what stands under it (solder, or copper and solder of a pillar), printed total height
SIDE = ((695,87,795),(518,120,638),(685,100,815),(685,100,785),(695,100,795),(510,280,790),(685,200,885),(625,165,815),(625,165,None),(685,(65,35),None),(518,(62,3,35),618))


class NotRead(Exception):
    """A curve that could not be told from the others."""


def trace(g,want=None):
    """One curve of a figure, joined from its pieces: the one drawn in the colour of the legend entry that starts with
    `want`, or the only coloured one. A legend sample and its curve may differ slightly in colour."""
    rgb = lambda c:[float(v) for v in re.findall(r'([\d.]+)%',c)] or [0,0,0]
    apart = lambda a,b:sum(abs(x-y) for x,y in zip(rgb(a),rgb(b)))
    wide = .1*(g['limits'][1]-g['limits'][0])
    drawn = [t for t in g['traces'] if len(t['points'])>2 and sum(rgb(t['colour']))>30 and not (len(t['points'])==5 and t['points'][0]==t['points'][-1])]
    drawn = [t for t in drawn if max(p[0] for p in t['points'])-min(p[0] for p in t['points'])>wide]
    colours = {t['colour'] for t in drawn}
    if want:
        said = [c for c,l in g['legend'] if re.sub(r'[\s˚°º]','',l).upper().startswith(want)]
        near = {min(colours,key=lambda k:apart(k,c)) for c in said} if colours else set()
        near = {k for k in near if min(apart(k,c) for c in said)<25}
    else:
        near = colours
    if len(near)!=1:
        raise NotRead(f'{want}: colours {near}')
    pieces = sorted((sorted(t['points']) for t in drawn if t['colour'] in near),key=lambda p:p[0][0])
    out = []
    for p in pieces:
        if out and p[0][0]<out[-1][0]-.02*(g['limits'][1]-g['limits'][0]):
            raise NotRead(f'{want}: pieces overlap')
        for x,y in p:
            if not out or x-out[-1][0]>=1e-6:
                out.append((x,y))
    return out


def words(pdf,page):
    xml = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    return [((float(m[1])+float(m[3]))/2,(float(m[2])+float(m[4]))/2,m[5].replace('Ω','Ω').replace('μ','µ').replace('−','-').replace('–','-'))
            for m in re.finditer(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)<',xml)]


def rows(pdf,page):
    """Table rows (ruled.py) with min, typ and max by the place of the number under the header words. Many sheets rule no line
    between these columns; where they do, both readings must agree."""
    ws = words(pdf,page)
    for r in ruled.rows(pdf,page):
        pieces = [p.strip() for p in r.get('parameter','').split(' | ')]
        r['symbol'] = re.sub(r'[\s()#,]','',pieces[0]).upper().replace('RΘ','Rθ')
        r['what'] = re.sub(r'\s*#','',pieces[1]).strip() if len(pieces)>1 else ''
        if r['symbol']=='' and r['what'].startswith('Gate-to-Source') and 'Leakage' in r['what']:
            r['symbol'] = 'IGSS'
        if not re.match(r'(?:VDS|VDSTR|ID|VGS|TJ|TSTG|BVDSS|IDSS|IGSS|VGSTH|RDSON|VSD|[CQR]\w+|IG)$',r['symbol']):
            if any(k in r for k in ('typ','max','value')) and re.search(r'Voltage|Current|Charge|Leakage|Resistance|Capacitance',r['what']) and len(r['what'])<90:
                print('table row not recognized:',r)
            continue
        if 'cond' not in r and len(pieces)>2 and '=' in pieces[2]:
            r['cond'] = pieces[2]
        heads = [(y,x,w) for x,y,w in ws if w in ('MIN','TYP','MAX','UNIT') and y<r['y']]
        if 'value' in r or not heads:
            yield r
            continue
        y0 = max(y for y,_,_ in heads)
        cols = {w.lower():x for y,x,w in heads if abs(y-y0)<3}
        got = {}
        for x,y,w in ws:
            if abs(y-r['y'])<6.5 and re.fullmatch(r'-?[\d.,]+',w):
                k = min(cols,key=lambda k:abs(cols[k]-x))
                if k!='unit' and abs(cols[k]-x)<17:
                    if k in got:
                        raise ValueError(f'{r}: two numbers under {k}')
                    got[k] = w.replace(',','')
        clean = {k:r[k] for k in ('min','typ','max') if re.fullmatch(r'-?[\d.]+',r.get(k,''))}
        if 'max' in clean and got!=clean:
            raise ValueError(f'{r}: by place {got}')
        for k in ('min','typ','max'):
            r.pop(k,None)
        r.update(got)
        if r.get('unit','').replace('μ','µ') not in UNIT and r['symbol'] in DIMENSION and got:
            near = sorted((abs(y-r['y']),w) for x,y,w in ws if abs(x-cols['unit'])<17 and w in DIMENSION[r['symbol']])
            if near and near[0][0]<40:
                r['unit'] = near[0][1]
        yield r


def record(mpn,cache):
    pdf = cache/'epc'/f'{mpn}.pdf'
    n = partgen_fet.page_count(pdf)
    first = partgen_fet.text(pdf,1)
    if not re.search(rf'\b{mpn}\b',first) or not re.search('Enhancement',first):
        raise ValueError('not the sheet of an enhancement-mode part')
    P,lost,qrr0 = {},[],False
    def put(key,cond,page,where,**v):
        if key in P:
            raise ValueError(f'{key} twice: {P[key]} {v}')
        P[key] = dict({k:sig(float(x),6) for k,x in v.items()},cond=cond,src='ds',loc=f'p. {page} {where}')
    rds = []
    for page in (1,2):
        for r in rows(pdf,page):
            sym,what = r['symbol'],r['what']
            unit = r.get('unit','').replace('Ω','Ω').replace('μ','µ')
            value = {k:r[k].replace('−','-') for k in ('min','typ','max') if k in r}
            number = lambda s:re.fullmatch(r'±?-?[\d.,]+',s)
            if 'value' in r and sym in ('VDS','VDSTR','ID','VGS','TJ','TSTG'):
                v = r['value'].replace('−','-').replace('–','-')
                where = 'Maximum Ratings'
                if sym in ('VDS','VDSTR'):
                    if 'ontinuous' in what:
                        put('vds_max_V','continuous',page,where,max=v)
                    else:
                        key = 'vds_max_transient_V' if 'epetitive' in what else 'vds_max_pulsed_V'
                        put(key,re.sub(r' ?\(1\)$','',re.sub(r'^Drain-to-Source Voltage \(','',what)).rstrip(')')+(', 1 % duty cycle at most (note 1)' if 'epetitive' in what else ''),page,where,max=v)
                elif sym=='ID':
                    pulsed = 'ulsed' in what
                    cond = re.sub(r'RθJA = ?([\d.]+)( ?°C/W)?',r'RthJA \1 K/W',what.replace('° C','°C')).replace('°C',' C')
                    if not pulsed and 'id_A' in P:
                        lost.append(r)
                    else:
                        hot = re.search(r'\b(\d{3}) ?°C',what) if pulsed else None
                        put(f'idm_{hot[1]}C_A' if hot else 'idm_A' if pulsed else 'id_A',plain(cond.replace('(',', ').replace(')','')).lower().replace('ta ','TA ').replace('tj ','TJ ').replace('tc ','TC ').replace('rthja','RthJA').replace(' k/w',' K/W').replace(' c',' C').replace('µs','us').replace('tpulse','pulse').replace('Continuous','continuous'),page,where,max=v)
                elif sym=='VGS' and 'ecommended' in what:
                    lo,hi = re.fullmatch(r'([\d.]+) ?(?:-|to) ?([\d.]+)',v).groups()
                    put('vgs_drive_V','recommended operating range',page,where,min=lo,max=hi)
                elif sym=='VGS' and 'ransient' in what:
                    put('vgs_max_transient_V','gate to source, repetitive transient, 1 % duty cycle at most (note 1)',page,where,**{'min' if float(v)<0 else 'max':v})
                elif sym=='VGS':
                    x = float(v.replace('+',''))
                    P.setdefault('vgs_max_V',dict(cond='gate to source, static',src='ds',loc=f'p. {page} {where}'))['max' if x>0 else 'min'] = x
                elif sym=='TJ':
                    lo,hi = re.fullmatch(r'(-?\d+) ?to ?\+?(\d+)',v).groups()
                    put('tj_max_C','operating',page,where,min=lo,max=hi)
                continue
            if not value or not all(number(v) for v in value.values()):
                continue
            cond = plain(r.get('cond','')).replace('µ','u')
            where = 'Thermal Characteristics' if sym.startswith('Rθ') else 'Static Characteristics' if sym in ('BVDSS','IDSS','IGSS','VGSTH','RDSON','VSD') else 'Dynamic Characteristics'
            if sym=='RDSON':
                rds.append((r,value,cond,page))
            elif sym=='IGSS':
                hot = re.search(r'TJ (\d+) C',cond)
                key = 'igss_reverse' if 'everse' in what or 'VGS -' in cond else 'igss'
                put(f"{key}{f'_{hot[1]}C' if hot and hot[1]!='25' else ''}_uA",cond,page,where,**{k:float(v)*(1e3 if unit=='mA' else 1) for k,v in value.items()})
            elif sym in ('RθJA_JEDEC','RθJA_EVB'):
                put('theta_ja_K_W' if 'JEDEC' in sym else 'theta_ja_2_K_W',re.search(r'\((?:using )?(EPC\d+ EVB|JEDEC.*)\)',what)[1],page,where,**value)
            elif sym=='RθJA':
                board = re.search(r'Note 1: RθJA is determined with (.*?\.)(?:\s|$)',first)
                put('theta_ja_K_W' if 'theta_ja_K_W' not in P else 'theta_ja_2_K_W',(what.split('(')[0].strip()+'; '+board[1]) if board else what,page,where,**value)
            elif sym in SYMBOL:
                key = SYMBOL[sym]
                hot = re.search(r'TJ (\d+) C',cond)
                if hot and hot[1]!='25':
                    key = re.sub(r'_(\w+)$',rf'_{hot[1]}C_\1',key)
                if unit not in UNIT:
                    raise ValueError(f'unit {unit} of {sym}')
                f = FACTOR.get((SYMBOL[sym],unit),UNIT[unit])
                if key in P:
                    lost.append(r)
                    continue
                put(key,cond or what,page,where,**{k:float(v)*f for k,v in value.items()})
            else:
                lost.append(r)
    if not rds:
        raise ValueError('no RDS(on) row')
    drive = lambda c:float(re.search(r'VGS ([\d.]+) V',c)[1])
    top = max(drive(c) for _,_,c,_ in rds if 'TJ' not in c or 'TJ 25' in c)
    for r,value,cond,page in rds:
        v = drive(cond)
        hot = re.search(r'TJ (\d+) C',cond)
        key = 'rds_on'+('' if v==top else '_'+f'{v:g}V'.replace('.','V') if v%1==0 else '_'+f'{v:g}'.replace('.','V'))+(f'_{hot[1]}C' if hot and hot[1]!='25' else '')+'_mohm'
        put(key,cond,page,'Static Characteristics',**value)
    for k in ('co_er_pF','co_tr_pF'):
        if k in P and not re.search('VDS',P[k]['cond']):
            raise ValueError(f'{k}: {P[k]}')
    P['body_diode_vf_V']['cond'] += '; reverse conduction of the channel, there is no body diode'
    if 'qrr_nC' in P:
        P['qrr_nC']['cond'] = 'the sheet gives zero: the channel conducts in reverse and stores no minority carriers; the output charge qoss_nC still has to be moved'
    C,gaps,notes,figs = {},[],[],{}
    for page in range(2,min(n,5)+1):
        for g in figvec.figures(str(pdf),page,crossing=True,tol=.012,ends={(page,*k[1:]):v for k,v in ENDS.get(mpn,{}).items() if k[0]==page}):
            if 'limits' not in g:
                continue
            title = caption(pdf,page,g['frame'])
            for role,words in ROLES.items():
                key = 'cap_log' if role=='cap' and g['y']=='log' else role
                if words in title and key not in figs:
                    figs[key] = (page,g,re.search(r'Figure \d+\w?:? .*',title)[0] if 'Figure' in title else title,inside(pdf,page,g))
                    break
    def store(key,x,y,points,cond,role,note=None,ky=1.):
        page,g,title,_ = figs[role]
        pts,e = figread.fewer(points,g)
        pts = [[sig(max(a,0)),sig(b*ky) if role[:3]=='cap' or abs(b)>1e-3*g['limits'][3] else 0.] for a,b in pts] if x!='tj_C' else [[sig(a),sig(b)] for a,b in pts]
        pts = [q for i,q in enumerate(pts) if not i or q[0]>pts[i-1][0]]
        C[key] = dict(x=x,y=y,points=pts,cond=cond,method='digitized',src='ds',loc=f'p. {page}, "{re.sub(r' [0-9]+(?:[.][0-9]+)?$','',title)[:90]}"',
                      uncertainty='line vertices read from the PDF vectors, axes from the grid; '+figread.said(e),**({'note':note} if note else {}))
    def against(what,got,want):
        d = got/want-1
        if abs(d)>.4:
            raise ValueError(f'{what}: the curve reads {got:.3g}, the table says {want:g}')
        if abs(d)>.1:
            notes.append(f'{what}: the typical curve reads {got:.3g}, the table says {want:g} typical ({d:+.0%}): the figure and the table disagree.')
        return f'reads {got:.3g} against {want:g} typ in the table'
    drawn = lambda s,name,unit:(lambda m:float(m[1]) if m else None)(re.search(rf'{name} ?= ?([\d.]+) ?{unit}\b',s))
    def gap(key,why):
        gaps.append(dict(key=key,reason=why))
    # capacitances: linear axis for the two large ones, log axis for Crss
    vds = float(re.search(r'VDS ([\d.]+) V',P['coss_pF']['cond'])[1])
    try:
        role = 'cap' if 'cap' in figs else 'cap_log'
        g = figs[role][1]
        limit = g['limits'][3]
        for sym,key,name in (('Ciss','ciss_pF','ciss_vs_vds'),('Coss','coss_pF','capacitance_vs_vds'),('Crss','crss_pF','crss_vs_vds')):
            use = 'cap_log' if sym=='Crss' and 'cap_log' in figs else role
            c = trace(figs[use][1],sym.upper())
            ky = 1e3 if at(c,vds)*30<P[key]['typ'] else 1.
            store(name,'vds_V',{'Ciss':'ciss_pF','Coss':'coss_pF','Crss':'crss_pF'}[sym],c,'VGS 0 V, 25 C',use,note=f'at {vds:g} V '+against(key,at(c,vds)*ky,P[key]['typ']),ky=ky)
            if sym=='Coss':
                q = charge([[a,b*ky] for a,b in c],vds)/1e3
                P['qoss_from_coss_nC'] = dict(typ=sig(q,3),cond=f'VDS {vds:g} V, VGS 0 V',method='computed',src='ds',loc=f'integral of the Coss curve (p. {figs[use][0]}) from 0 to {vds:g} V')
                P['eoss_nJ'] = dict(typ=sig(charge([[a,b*ky] for a,b in c],vds,True)/1e3,3),cond=f'VDS {vds:g} V, VGS 0 V',method='computed',src='ds',loc='integral of Coss*V over the same curve')
                for name,got in (('co_er_pF',2e3*P['eoss_nJ']['typ']/vds**2),('co_tr_pF',1e3*P['qoss_from_coss_nC']['typ']/vds)):
                    if name in P and abs(got/P[name]['typ']-1)>.1 and re.search(rf'0 ?V? ?(?:to|-) ?{vds:g} V',P[name]['cond']):
                        notes.append(f"{name}: the integral of capacitance_vs_vds gives {got:.3g}, the table {P[name]['typ']:g} typical ({got/P[name]['typ']-1:+.0%}): the figure and the table disagree.")
    except (NotRead,KeyError,StopIteration,TypeError,IndexError) as e:
        print('figure not read:',type(e).__name__,e)
        for k in ('capacitance_vs_vds','ciss_vs_vds','crss_vs_vds'):
            if k not in C:
                gap(k,'The capacitance figure could not be read curve by curve.')
    try:
        page,g,title,s = figs['gate']
        c = trace(g)
        if P['qg_nC']['typ']*300<c[-1][0]:                    # the axis is in pC
            c = [(a/1e3,b) for a,b in c]
        v,i = drawn(s,'V ?DS','V'),drawn(s,'I ?D','A')
        full = drive(P['qg_nC']['cond'])
        x = figcurves.crossing(c,full)
        store('gate_charge','gate_charge_nC','vgs_V',c,f'VDS {v:g} V, ID {i:g} A, 25 C','gate',note=f'at {full:g} V '+against('qg_nC',x,P['qg_nC']['typ']) if x else f'the curve ends at {c[-1][1]:.3g} V, {c[-1][0]:.3g} nC')
        P['vgs_plateau_V'] = dict(typ=sig(at(c,P['qgs_nC']['typ']+P['qgd_nC']['typ']/2),3),cond=f'VDS {v:g} V, ID {i:g} A; VGS at Qgs + Qgd/2 on the gate-charge curve',method='digitized',src='ds',loc=f'p. {page}, "{re.sub(r' [0-9]+(?:[.][0-9]+)?$','',title)[:90]}"')
    except (NotRead,KeyError,TypeError,IndexError) as e:
        print('figure not read:',type(e).__name__,e)
        gap('gate_charge','The gate-charge figure could not be read.')
    try:
        page,g,title,s = figs['rds_v']
        i = drawn(s,'I ?D','A')
        for t in (25,125):
            c = trace(g,f'{t}C')
            v = drive(P['rds_on_mohm']['cond'])
            store(f'rds_on_vs_vgs_{t}C','vgs_V','rds_on_mohm',c,(f'ID {i:g} A' if i else 'drain current as printed in the figure')+f', TJ {t} C','rds_v',note=f'at {v:g} V '+against('rds_on_mohm',at(c,min(v,c[-1][0])),P['rds_on_mohm']['typ']) if t==25 and v<=c[-1][0]*1.01 else None)
    except (NotRead,KeyError,TypeError,IndexError,StopIteration) as e:
        print('figure not read:',type(e).__name__,e)
        gap('rds_on_vs_vgs','The figure of the on-resistance against the gate voltage could not be read curve by curve.')
    try:
        page,g,title,s = figs['rds_t']
        c = trace(g)
        i,v = drawn(s,'I ?D','A'),drawn(s,'V ?GS','V')
        if abs(at(c,25)-1)>.03:
            raise ValueError(f'on-resistance ratio {at(c,25):.3g} at 25 C')
        store('rds_on_vs_temperature','tj_C','rds_on_ratio',c,(f'VGS {v:g} V' if v else 'the figure states no VGS')+(f', ID {i:g} A' if i else '')+', relative to 25 C','rds_t')
    except (NotRead,KeyError,TypeError,IndexError) as e:
        print('figure not read:',type(e).__name__,e)
        gap('rds_on_vs_temperature','The temperature figure could not be read.')
    try:
        page,g,title,s = figs['diode']
        for t in (25,125):
            c = trace(g,f'{t}C')
            e = figcurves.accuracy(g)[1]
            if g['y']!='linear':
                raise ValueError('reverse conduction: not a linear current axis')
            low = 2*e*(g['limits'][3]-g['limits'][2])              # below the width of its own line the curve lies on the axis
            foot = figcurves.crossing(c,low)
            c = [(foot,low),*(p for p in c if p[1]>low and p[0]>foot)]
            i = float(re.search(r'IS ([\d.]+) A',P['body_diode_vf_V']['cond'])[1])
            want,vf = P['body_diode_vf_V']['typ'],figcurves.crossing(c,i) if i>=low else None
            if t==25 and vf and abs(vf/want-1)>.1:
                notes.append(f'body_diode_vf_V: at {i:g} A the curve body_diode_25C reads {vf:.3g} V, the table says {want:g} V typical ({vf/want-1:+.0%}): the figure and the table disagree.')
            store(f'body_diode_{t}C','vsd_V','source_current_A',c,f'VGS 0 V, TJ {t} C, typical; reverse conduction of the channel, there is no body diode; currents above {low:.2g} A only','diode',
                  note=f'The current axis is linear to {g["limits"][3]:.3g} A: it does not resolve currents below {low:.2g} A, the width of the drawn line.'+(f' For the drop at {i:g} A take body_diode_vf_V.' if i<low else ''))
    except (NotRead,KeyError,TypeError,IndexError,StopIteration) as e:
        print('figure not read:',type(e).__name__,e)
        gap('body_diode_25C','The figure of the reverse conduction could not be read curve by curve.')
    # package: the outline page of the die, or of the moulded QFN
    read = lambda k:subprocess.run(['pdftotext','-raw','-f',str(k),'-l',str(k),str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    pages = {k:read(k) for k in range(4,n+1)}
    qfn = any('Pin plating' in t for t in pages.values())
    page = next(k for k,t in pages.items() if ('SYMBOL' in t and re.search('metalized|Pin plating',t) if qfn else 'DIE OUTLINE' in t or 'PACKAGE OUTLINE' in t.upper()))
    raw = pages[page]
    pins = {}
    flat = re.sub(r'\s+',' ',raw)
    for m in re.finditer(r'(?:Pads?|Pins?|Bumps?)(?: ?nos?\.?)? ?((?:\d+(?: ?[,.&] ?| ?and ?|, and | )?)+)(?:is|are) (Gate|Drain|Source|Substrate)',flat):
        for k in re.findall(r'\d+',m[1]):
            if pins.setdefault(k,m[2])!=m[2]:
                raise ValueError(f'pad {k} is both {pins[k]} and {m[2]}')
    if qfn:
        listed = next(k for k,t in pages.items() if 'PIN DESCRIPTION' in t.upper())
        pins = dict(re.findall(r'(?m)^ *(\d) (Gate|Drain|Source)$',pages[listed]))
    if not {'Gate','Drain','Source'}<=set(pins.values()) or sorted(map(int,pins))!=list(range(1,len(pins)+1)):
        raise ValueError(f'pads {pins}')
    back = re.search(r'Pads? no\. (\d+) is Source Return for Gate Driver',flat)
    letter = {'Gate':'G','Drain':'D','Source':'S','Substrate':'substrate (connect to S)'}
    size = lambda k:float(re.search(rf'(?m)^{k} (\d{{3,4}}) (\d{{3,4}}) (\d{{3,4}})',raw)[2])/1e3
    if qfn:
        size = lambda k:float((re.search(rf'(?m)^{k} [\d.]+ ([\d.]+) [\d.]+$',raw) or re.search(rf'(?m)^{k} ([\d.]+)$',raw))[1])
        a,b = size('D'),size('E')
        tall = float(re.search(r'(?m)^A (?:[\d.]+ [\d.]+ )?([\d.]+)$',raw)[1])
        package = dict(name=f'QFN {a:g}x{b:g} mm, 7 pads, exposed top',body_mm=[max(a,b),min(a,b),tall],pins={k:letter[pins[k]] for k in sorted(pins,key=int)},src='ds',
                       loc=f'p. {page} package outline: E and D nominal, height A maximum; pad functions p. {listed}. The exposed top is connected to the source')
        if 'electrically connected to source' not in first and 'connected to source potential' not in '\n'.join(pages.values()):
            raise ValueError('top side potential')
    else:
        a,b = size('A'),size('B')
        # the side view prints die, solder and most often the total height (nominal or "Max")
        side = {int(x) for l in raw.split('\n') if not re.match(r'[A-Za-z] \d{2,4}\b',l) for x in re.findall(r'(?<![\d.])\d{2,3}(?!\d)',l)}
        under = lambda v:v if isinstance(v,tuple) else (v,)
        found = [(die,*under(solder),total) for die,solder,total in SIDE if {v for v in (die,*under(solder)) if v>9}<=side and (total is None or total in side)]
        if not found:
            raise ValueError(f'page {page} die height {sorted(side)}')
        *parts,total = found[0]
        printed = partgen_fet.text(pdf,page)       # the raw order tears rotated text apart
        if re.search(rf'{total} ?Max',printed,re.I):
            tall,said = total/1e3,'the printed maximum'
        else:                                      # the tolerance of each part that has one, above the printed or summed height
            off = {int(a):int(b) for a,b in re.findall(r'(?<!\d)(\d{2,3}) ?(?:±|\+ ?/ ?[-–−]) ?[-–−]? ?(\d{1,2})(?!\d)',printed)}
            tall = max(total or 0,sum(v+off.get(v,0) for v in parts))/1e3
            said = f"maximum, die {parts[0]} and below it {' and '.join(map(str,parts[1:]))} um with the printed tolerances {', '.join(f'{v} +/- {off[v]}' for v in parts if v in off)}"
        kind = 'bars' if 'older Bar' in raw or 'solder bars' in first else 'bumps'
        package = dict(name=f'LGA die {a:.2f} x {b:.2f} mm (EPC, bare die with solder {kind})',body_mm=[max(sig(a),sig(b)),min(sig(a),sig(b)),sig(tall)],pins={k:'S (source return of the gate driver)' if back and k==back[1] else letter[pins[k]] for k in sorted(pins,key=int)},src='ds',
                       loc=f'p. {page} die outline: A and B nominal; height '+said+'. Pad functions from the list beside the drawing')
    gap('package.lands_mm',f'The land pattern is drawn on p. {page}'+(' or the next page' if page<n else '')+' and was not taken over; it is defined by the solder mask.')
    for k,why in (('qrr_nC','The sheet does not list it; the part has no body diode.'),('co_er_pF',None),('spice_model','EPC offers device models on its web site; none was fetched.'),('stock','No distributor listing looked up.'),('theta_jc_K_W','No junction-to-case value in the thermal table.')):
        if why and k not in P:
            gap(k,why)
    if 'min' not in P['vgs_max_V'] or 'max' not in P['vgs_max_V']:
        raise ValueError(f"gate rating {P['vgs_max_V']}")
    if not vds==float(re.search(r'VDS ([\d.]+) V',P['qg_nC']['cond'])[1]):
        notes.append('Capacitances and gate charge are given at different drain voltages.')
    if P['qgs_nC']['typ']+P['qgd_nC']['typ']>P['qg_nC']['typ']*1.05:
        raise ValueError('gate charges do not add up')
    rev = re.findall(r'Revised:? ([A-Z][a-z]+,* ?(?:\d+, )?\d{4})','\n'.join(partgen_fet.text(pdf,k) for k in range(1,n+1)))
    bare = [] if rev else re.findall(r'(?m)^[^\S\n]*([A-Z][a-z]+ \d+, 20\d\d)$',first)
    g = P['vgs_max_V']
    notes = [f"GaN transistor, not a silicon MOSFET: the gate stands only {g['min']:g} to {g['max']:g} V, and the sheet's on-resistance is at {top:g} V. A 10 V or 12 V gate drive destroys it.",
             'There is no body diode. In reverse the channel conducts at body_diode_vf_V with the gate at 0 V, and a negative gate voltage adds to that drop. No recovery charge is stored, but the output charge is moved at every edge.']+notes
    p = P['rds_on_mohm']
    summary = f"{mpn}: {P['vds_max_V']['max']:g} V N-channel enhancement-mode GaN transistor, {p['typ']:g} / {p['max']:g} mohm typ/max at VGS {top:g} V, Qg {P['qg_nC']['typ']:g} nC, Qoss {P['qoss_nC']['typ']:g} nC, no recovery charge, gate limit {g['max']:g} V, {a:.1f} x {b:.1f} mm {'QFN' if qfn else 'die'}."
    rec = dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Efficient Power Conversion',**{'class':'mosfet'},polarity='N',status='research record',summary=summary,
               family=f"EPC eGaN FETs, {P['vds_max_V']['max']:g} V, enhancement-mode GaN on silicon",variants=[],
               sources=[dict(id='ds',kind='datasheet',url=f'https://epc-co.com/epc/documents/datasheets/{mpn}_datasheet.pdf',revision='Revised '+rev[0].replace(',,',',') if rev else bare[0] if bare else f"copyright {re.search(r'© ?(20[0-9][0-9])',first)[1]}, no revision date printed",retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())],
               package=package,params=P,curves=C,models=[],gaps=gaps,ambiguities=[],notes=notes)
    return rec,lost


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+')
    a.add_argument('--out',type=Path,default=partlib.ROOT/'mosfet')
    a = a.parse_args(argv)
    bad = 0
    for mpn in PARTS if 'all' in a.part else a.part:
        try:
            rec,lost = record(mpn,a.cache)
            path = a.out/partlib.filename(mpn)
            problems = partlib.check(partlib.annotate(rec),path)+partlib.missing(rec)
            if problems:
                raise ValueError(problems)
        except (ValueError,StopIteration,KeyError,TypeError,IndexError) as e:
            bad += 1
            t = e.__traceback__
            while t.tb_next:
                t = t.tb_next
            print(f'{mpn}: FAILED {type(e).__name__} line {t.tb_lineno} {e}'[:400])
            continue
        partlib.write(path,rec)
        print('table rows not taken:',*(lost or ['none']),sep='\n     ')
        print(rec['summary'],'| curves',list(rec['curves']),'|',rec['notes'][2:])
    return 1 if bad else 0


PARTS = '''EPC2001C EPC2007C EPC2012C EPC2014C EPC2015C EPC2016C EPC2019 EPC2021 EPC2022 EPC2023 EPC2024 EPC2029 EPC2030 EPC2031 EPC2032 EPC2033 EPC2034C EPC2036
   EPC2039 EPC2040 EPC2045 EPC2050 EPC2051 EPC2053 EPC2054 EPC2055 EPC2059 EPC2065 EPC2067 EPC2069 EPC2070 EPC2088 EPC2204 EPC2206 EPC2207 EPC2215
   EPC2218 EPC2302 EPC2304 EPC2305 EPC2306 EPC2307 EPC2308 EPC8009'''.split()

if __name__=='__main__':
    sys.exit(main())
