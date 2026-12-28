# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rows of a MOSFET data sheet's tables by the place of their words on the page.

`table(pdf, pages)` finds each table head (Min, Typ, Max or Limit, Value, Rating), gives every number to the
column it stands under, names the row by its symbol and reads the test conditions of the row, or of the group
of rows that shares them. Numbers that no known row takes are returned too, so that nothing is lost silently.
Signs are dropped: a MOSFET record stores magnitudes.
"""
import functools
import re
import subprocess
from xml.etree import ElementTree

NUMBER = re.compile(r'[±+-]{0,2}(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?|\.\d+)([a-f](?:,[a-f]*)?|\([\d,]+\)|\*\d*)?')
CLEAN = str.maketrans({**{c:'-' for c in '\u2212\u2013\u2010\u2011\uff0d'},**{c:'u' for c in '\u03bc\u00b5\uf06d'},**{c:'\u03a9' for c in '\u2126\uf057'},**{c:'\u00b0' for c in '\u02da\u00ba\uf0b0'},'\u2103':'\u00b0C',
    **{c:'=' for c in '\uff1d\u22cd\u2243\u2248\u2252'},**{c:'<' for c in '\u2264\u2266\uff1c\uf0a3'},'\uff0e':'.','\uff0c':',','\uff1b':';','\uff1a':':','\uff08':'(','\uff09':')','\uff5e':'~','\uff36':'V','\u00a0':' ','\uf020':' ','\uf0b1':'\u00b1','\u0192':'f'})
# key: the symbols that name its row, without blanks, in lower case
SYMBOL = dict(
    vds_max_V=r'vdss?|bvdss', vgs_max_V=r'vgss?|vgsm|vgs[dn]?', id_A=r'id(\(tc\))?|ids', idm_A=r'idm|idp|id\(?pulsed?\)?|id,pulse', is_A=r'is|isd|if', ism_A=r'ism|isp|isdm', pd_W=r'pd|ptot|pdsm', tj_max_C=r'tj|tj,tstg|tj,?tst[gq]|tch|tj/tstg|tj&tstg|tstg|tstq|tj;tstg',
    eas_J=r'eas|eds\(al\)s|wdss', ias_A=r'ias|iar|ial\(?s?\)?', theta_ja_K_W=r'r(th|θ)?\(?j-?a\)?(\(?max\)?)?|rthja|rth\(j-a\)|rθja', theta_jc_K_W=r'r(th|θ)?\(?j-?c\)?|rthj-?case|rth\(j-c\)|rθjc|rthjmb|rth\(j-mb\)', theta_jl_K_W=r'rθjl|rthjl|rθjf|rthjf|rth\(j-sp\)',
    bvdss_V=r'(v?\(?br\)?|b)v?dss|vdss?|bvds|v\(br\)dss', vgs_th_V=r'vgs\(?th\)?|vth\(?gs\)?|vgsth|vgs\(to\)|vth', igss_nA=r'[il]gss', idss_uA=r'[il]dss', rds_on_mohm=r'rds\(?on\)?|rdson', gfs_S=r'gfs|\|?yfs\|?|gm', vsd=r'vsd|vf\(sd\)|vfsd|vf|vdsf',
    ciss_pF=r'ciss', coss_pF=r'coss', crss_pF=r'crss', rg_ohm=r'rg|rg\(?int\)?', qg=r'qg(\(?tot\)?)?|qg\([\d.]+v\)', qg_th=r'qg\(?th\)?', qgs_nC=r'qgs1?', qgd_nC=r'qgd', qoss_nC=r'qoss', td_on_ns=r'td\(?on\)?|tdon|ton', tr_ns=r'tr', td_off_ns=r'td\(?off\)?|tdoff|toff', tf_ns=r'tf',
    coer=r'co\(?er\)?|coss,?\(?e(r|ff)\.?\)?(\(er\))?|coeff',cotr=r'co\(?tr\)?|coss,?\(?tr\)?|coss\(tr\)', trr_ns=r'trr', qrr_nC=r'qrr?', irrm_A=r'irrm?|irm')
DIMENSION = dict(V='V',A='A',W='W',J='J',nA='A',uA='A',mohm='Ω',ohm='Ω',S='S',pF='F',nC='C',ns='s',C='°',K_W='K/W')
UNIT = {'V':('V',1),'mV':('V',1e-3),'A':('A',1),'mA':('A',1e-3),'uA':('A',1e-6),'nA':('A',1e-9),'W':('W',1),'mW':('W',1e-3),'J':('J',1),'mJ':('J',1e-3),'Ω':('Ω',1),'mΩ':('Ω',1e-3),'ohm':('Ω',1),'S':('S',1),'mS':('S',1e-3),'ms*':('S',1e-3),
        'pF':('F',1e-12),'nF':('F',1e-9),'nC':('C',1e-9),'uC':('C',1e-6),'pC':('C',1e-12),'ns':('s',1e-9),'Ns':('s',1e-9),'nS':('s',1e-9),'us':('s',1e-6),'°C':('°',1),'°C/W':('K/W',1),'K/W':('K/W',1),'C/W':('K/W',1)}
BASE = dict(V=1,A=1,W=1,J=1,nA=1e-9,uA=1e-6,mohm=1e-3,ohm=1,S=1,pF=1e-12,nC=1e-9,ns=1e-9,C=1,K_W=1)
GROUP = {**{k:'cap' for k in ('ciss_pF','coss_pF','crss_pF')},**{k:'gate' for k in ('qg','qgs_nC','qgd_nC')},**{k:'switch' for k in ('td_on_ns','tr_ns','td_off_ns','tf_ns')},**{k:'recovery' for k in ('trr_ns','qrr_nC','irrm_A')}}


@functools.lru_cache(None)
def words(pdf,page):
    """(x0, y0, x1, y1, text) of every word of a page, minus signs and Greek letters in one spelling."""
    xml = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,check=True).stdout.decode('utf8','replace')
    out = []
    for m in re.finditer(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>',xml,re.S):
        t = re.sub(r'&(amp|lt|gt|quot|#39);',lambda e:{'amp':'&','lt':'<','gt':'>','quot':'"','#39':"'"}[e[1]],m[5]).translate(CLEAN).strip()
        if t:
            out.append([*(float(v) for v in m.groups()[:4]),t])
    return [tuple(w) for w in subscripts(out)]


def subscripts(ws):
    """Subscripts and raised signs joined to the word they follow: smaller, off its line and touching it."""
    ws = sorted(ws,key=lambda w:w[0])
    done = []
    for w in ws:
        host = None
        if re.search(r'[A-Za-z(°)&|]',w[4]):
            for h in reversed(done):
                low = (w[1]+w[3])/2-(h[1]+h[3])/2
                if -1.2<w[0]-h[2]<1.9 and .7<abs(low)<7 and w[1]<h[3]+1 and w[3]>h[1]-1 and re.search(r'[A-Za-zθΩ)|°]$',h[4]) and h[3]-h[1]>w[3]-w[1]-.3:
                    host = h
                    break
        if host:
            host[2],host[4] = w[2],host[4]+w[4]
        else:
            done.append(w)
    return done


def lines(ws,off=2.6):
    """Words in lines: the middles of neighbours differ by less than `off` points."""
    out = []
    for w in sorted(ws,key=lambda w:(w[1]+w[3])/2):
        y = (w[1]+w[3])/2
        if out and y-out[-1][0]<off:
            out[-1][1].append(w)
        else:
            out.append([y,[w]])
    return [(y,sorted(l)) for y,l in out]


def heads(ws):
    """(y, {column: middle}, left border) of each table head."""
    out = []
    for y,l in lines(ws,4.):
        c = {}
        for w in l:
            t = w[4].lower().strip('.:')
            name = dict(min='min',minimum='min',typ='typ',typical='typ',type='typ',max='max',maximum='max',limit='value',limits='value',value='value',values='value',rating='value',ratings='value').get(t)
            if name and name not in c:
                c[name] = (w[0]+w[2])/2
        if 'max' in c and ('min' in c or 'typ' in c) or 'value' in c and any(re.fullmatch('(?i)symbols?|units?|parameter',w[4]) for w in l):
            if 'max' in c:
                c.pop('value',None)
            out.append((y,c,l))
    return out


def compact(l):
    return ''.join(w[4] for w in l)


def condition(text):
    """The test conditions of a text as {name: value}: volts, amperes, ohms."""
    t = re.sub(r'\s*([=<~±])\s*',r'\1',re.sub(r'(?<=[\d.]) (?=[a-zA-ZΩ°])|(?<=[-=]) (?=\d)','',text))
    out = {}
    if re.search(r'(?i)V[DG]S=V[GD]S',t):
        out['same'] = True
    for name,pat,unit in (('VDS',r'(?<![A-Z])V(?:DS|DD|DSS)',1),('VGS',r'(?<![A-Z])V(?:GS|GEN|G|GSS)(?![D(])',1),('ID',r'(?<![A-Z(])I(?:DS|D)(?![MS]S)',1),('IS',r'(?<![A-Z])I(?:SD|S|F)(?![SM])',1),('VR',r'(?<![A-Z])V(?:R|RR)',1),
                          ('RG',r'(?<![A-Z])R(?:GEN|G\(ext\)|GS|G|g)',1),('RL',r'(?<![A-Z])R(?:L|D)',1)):
        m = re.search(r'(?i:'+pat+r')[=<]?(±|\+/-)?[=]?(?:0V?to|0V?~)?[-+]*(\d+(?:\.\d+)?)(mA|uA|nA|A|V|mV|kΩ|Ω)?',t)
        if m:
            v = float(m[2])*{'mA':1e-3,'uA':1e-6,'nA':1e-9,'mV':1e-3,'kΩ':1e3}.get(m[3],1)
            out[name] = round(v,12)
    m = re.search(r'(?i)d[il][fs]?[dr]?/dt=[-]?(\d+)A/u',t)
    if m:
        out['didt'] = float(m[1])
    m = re.search(r'(?i)f=([\d.]+)(MHz|kHz)',t)
    if m:
        out['f'] = float(m[1])*(1 if m[2].lower()=='mhz' else 1e-3)
    m = re.search(r'(?i)T(j|c|a|vj|mb|ch|sp)?=([-]?\d+)',t)
    if m:
        out['T'] = (m[1] or 'a').lower(),float(m[2])
    return out


class Row(dict):
    """key, page, y, min/typ/max (as printed), unit factor, cond (dict), text."""


def symbols(l,which):
    """(key, x of the word) of the symbol in a line: words and pairs of neighbouring words are tried."""
    for i in range(len(l)):
        for n in (1,2,3):
            if i+n>len(l) or n>1 and l[i+n-1][0]-l[i+n-2][2]>5:
                break
            if i+n<len(l) and re.match('[=<]',l[i+n][4]) or '=' in l[i+n-1][4]:      # a test condition
                continue
            t = re.sub(r'(\*+\d*|\(?note\s*\d*\)?)$','',''.join(w[4] for w in l[i:i+n]).lower()).strip(',;')
            for t in (t,re.sub(r'(?<=[a-z)])\(?\d\)?$','',t),re.sub(r'[a-f](,[a-f])*$','',t)):
                for key in which:
                    if re.fullmatch(SYMBOL[key],t):
                        return key,l[i][0]
    return None


def ratings_keys():
    return ('vds_max_V','vgs_max_V','idm_A','id_A','ism_A','is_A','pd_W','tj_max_C','eas_J','ias_A','theta_ja_K_W','theta_jc_K_W','theta_jl_K_W')


def electric_keys():
    return ('bvdss_V','vgs_th_V','igss_nA','idss_uA','rds_on_mohm','gfs_S','vsd','ciss_pF','coss_pF','crss_pF','coer','cotr','rg_ohm','qg_th','qg','qgs_nC','qgd_nC','qoss_nC','td_on_ns','tr_ns','td_off_ns','tf_ns','trr_ns','qrr_nC','irrm_A','is_A','ism_A')


def rows(pdf,page,skip_heads=()):
    """Every row with a number in a value column on a page: Row objects with key None where no symbol was found."""
    ws = words(str(pdf),page)
    hs = heads(ws)
    out = []
    for n,(y0,cols,head) in enumerate(hs):
        y1 = hs[n+1][0]-2 if n+1<len(hs) else 1e9
        stop = [y for y,l in lines(ws) if y>y0 and re.match(r'(?i)(notes?\b|\*1|a\.|1\)|\(1\)|\[1\])',l[0][4]) and (len(l)>2 or re.match('(?i)note',l[0][4])) or y>y0 and re.search(r'(?i)www\.|©|semiconductor ltd|rev\.? ?[\d.]+$',' '.join(w[4] for w in l))]
        y1 = min([y1,*stop])
        body = [w for w in ws if y0+4<(w[1]+w[3])/2<y1]
        ls = lines(body)
        mid = sorted(cols.values())
        gap = min([b-a for a,b in zip(mid,mid[1:])],default=60)
        left,right = mid[0]-max(.55*gap,14),mid[-1]+max(.55*gap,14)
        if 'value' in cols:
            left,right = mid[0]-45,mid[0]+45
        rating = 'value' in cols or not any(symbols(l,('rds_on_mohm','ciss_pF','trr_ns','qg','bvdss_V','td_on_ns','vsd')) for _,l in ls) or any(symbols(l,('idm_A','eas_J','pd_W')) for _,l in ls) and not any(symbols(l,('rds_on_mohm','ciss_pF')) for _,l in ls)
        keys = ratings_keys() if rating else electric_keys()
        syms,values,units,conds = [],[],[],[]
        for y,l in ls:
            side = [w for w in l if not left<(w[0]+w[2])/2<right]
            s = symbols([w for w in side if w[0]<left],keys)
            if s:
                syms.append((y,s[0]))
            for w in l:
                x = (w[0]+w[2])/2
                m = NUMBER.fullmatch(w[4])
                if m and left<x<right:
                    c = min(cols,key=lambda c:abs(cols[c]-x))
                    if values and values[-1][0]==y and c not in values[-1][1]:
                        values[-1][1][c] = Printed(m[1])
                    else:
                        values.append((y,{c:Printed(m[1])},m[2] or ''))
                if w[0]>mid[-1] and w[4].strip('()') in UNIT:
                    units.append(((w[1]+w[3])/2,*UNIT[w[4].strip('()')]))
            text = ' '.join(w[4] for w in side)
            if re.search(r'[=<±]|°C|sec|steady|t ?<',text,re.I):
                conds.append((y,text))
        for n_,(y,v,note) in enumerate(values):
            up = values[n_-1][0] if n_ else y-20
            down = values[n_+1][0] if n_+1<len(values) else y+20
            s = min(syms,key=lambda s:abs(s[0]-y),default=None)
            out.append(Row(key=s[1] if s else None,far=abs(s[0]-y) if s else 99,page=page,y=y,up=y-.45*(y-up),down=y+.45*(down-y),values=v,note=note,units=units,conds=conds,syms=syms,taken={v[0] for v in values},rating=rating,head=n,
                           line=' '.join(w[4] for w in next(l for yy,l in ls if yy==y))))
    return out


def unit(row,key):
    """The factor from the printed unit to the unit at the end of the key: the nearest unit of the right kind."""
    end = re.search(r'_(K_W|[A-Za-z]+)$',key)[1]
    near = [(abs(u[0]-row['y']),u[2]) for u in row['units'] if u[1]==DIMENSION[end]]
    if near and min(near)[0]>2.6 and 'middle' in row:
        near = [(abs(u[0]-row['middle']),u[2]) for u in row['units'] if u[1]==DIMENSION[end]]
    return min(near)[1]/BASE[end] if near else None


NEEDS = dict(rds=('VGS','ID'),bvdss_V=('VGS','ID'),vgs_th_V=('ID',),gfs_S=('VDS','ID'),igss_nA=('VGS',),idss_uA=('VDS',),vsd=('IS',),cap=('VDS','VGS','f'),gate=('VDS','ID','VGS'),switch=('VDS','VGS','ID','RG','RL'),recovery=('IS','didt','VR'),rg_ohm=('f',),qoss_nC=('VDS',))


def near(row,group,need):
    """The conditions of a row: of its own line first, then of the nearest lines within its group of rows."""
    lo,hi = min(r['up'] for r in group),max(r['down'] for r in group)
    own,seen = {},[]
    for y,text in sorted(row['conds'],key=lambda c:abs(c[0]-row['y'])):
        if not lo<=y<=hi and abs(y-row['y'])>8.5:
            continue
        got = condition(text)
        taken = any(r is not row and r['key']=='qg' and abs(r['y']-y)<3 for r in group) and abs(y-row['y'])>3 and len([1 for yy,t in row['conds'] if 'VGS' in condition(t) and lo<=yy<=hi])>1
        for k,v in got.items():
            if k=='T' and abs(y-row['y'])>8.5:
                continue
            if k not in own and not (taken and k=='VGS' and row['key']=='qg'):
                own[k] = v
        seen.append(text)
    if own.get('T') and row['key'] in ('rds_on_mohm','idss_uA') and not {'VGS','VDS'}&set(own):      # a line of conditions alone, printed above rows for two temperatures
        bare = [t for y,t in row['conds'] if 0<row['y']-y<45 and (y not in row['taken'] or row['key']=='idss_uA') and ({'VGS','ID'} if row['key']=='rds_on_mohm' else {'VDS','VGS'})<=set(condition(t))]
        if bare:
            own.update({k:v for k,v in condition(bare[-1]).items() if k!='T'})
    return own


class Printed(float):
    """A number that remembers how the sheet writes it."""
    def __new__(cls,text):
        out = super().__new__(cls,text.replace(',',''))
        out.text = text
        return out


def g(v):
    return getattr(v,'text',None) or f'{v:.10g}'


def amps(v):
    return f'{g(v*1e6)} uA' if v<.00095 else f'{g(v*1e3)} mA' if v<.0995 else f'{g(v)} A'


def said(c,names):
    """Conditions in the words of the records."""
    word = dict(VDS=lambda v:f'VDS {g(v)} V',VGS=lambda v:f'VGS {g(v)} V',ID=lambda v:'ID '+amps(v),IS=lambda v:'IS '+amps(v),VR=lambda v:f'VR {g(v)} V',RG=lambda v:f'RG {g(v)} ohm',RL=lambda v:f'RL {g(v)} ohm',
                f=lambda v:f'f {g(v)} MHz',didt=lambda v:f'di/dt {g(v)} A/us',T=lambda v:f'T{v[0].upper()} {g(v[1])} C')
    return ', '.join(word[n](c[n]) for n in names if n in c)


def volts(v):
    return f'{v:g}V' if v%1==0 else f'{v:g}'.replace('.','V')


def notes_of(pdf,page):
    """{letter or number: text} of the footnotes under the tables of a page."""
    out = {}
    for _,l in lines(words(str(pdf),page)):
        m = re.match(r'\(?([a-h]|\d{1,2})[.)]\s+(.*)',' '.join(w[4] for w in l))
        if m and m[1] not in out:
            out[m[1]] = m[2].strip().rstrip('.')
    return out


def stars(pdf,pages):
    """{number: text} of the footnotes marked *1, *2 ... in the tables."""
    out = {}
    for p in pages:
        for _,l in lines(words(str(pdf),p)):
            m = re.match(r'\*(\d)\s*(.*)',' '.join(w[4] for w in l))
            if m and m[1] not in out:
                out[m[1]] = m[2].strip().rstrip('.')
    return out


def limited(r):
    m = re.search(r'(?i)(silicon|package|chip)',r['line'])
    return m and m[1].lower().replace('chip','silicon')


def ratings(pdf,R,left):
    """Entry lines of the absolute maximum and thermal tables. A block of rows for several temperatures belongs to the symbol printed beside its middle."""
    out = []
    pages = sorted({r['page'] for r in R})
    star = stars(pdf,range(pages[0],pages[-1]+3)) if pages else {}
    for r in R:
        r['star'] = [star[x] for x in re.findall(r'\*(\d)',r['line']) if x in star]
        t = near(r,[r],()).get('T')
        for x in r['star']:
            m = re.match(r'T([ca])\s*=\s*(\d+)',x,re.I)
            t = t or m and (m[1].lower(),float(m[2]))
        if t is None and re.search(r'(?i)T\s*[ca]\s*=?\s*(\d+)',r['line']):
            m = re.search(r'(?i)T\s*([ca])\s*=?\s*(\d+)',r['line'])
            t = (m[1].lower(),float(m[2]))
        r['T'] = t
    taken = set()
    for n,h in dict.fromkeys((r['page'],r['head']) for r in R):
        rs = [r for r in R if (r['page'],r['head'])==(n,h)]
        for y,key in rs[0]['syms']:
            best = None
            for size in (6,5,4,3,2):
                for i in range(len(rs)-size+1):
                    b = rs[i:i+size]
                    if abs(sum(r['y'] for r in b)/size-y)<3.2 and b[-1]['y']-b[0]['y']<20*size and all(r['T'] for r in b) and len({(r['T'],limited(r)) for r in b})==size and not any(id(r) in taken or any(abs(r['y']-z)<1.3 for z,_ in r['syms'] if z!=y) for r in b):
                        best = best or b
            best = best or [min((r for r in rs if id(r) not in taken and abs(r['y']-y)<13 and unit(r,key) and not re.search(r'(?i)derat|mW/',r['line']) and not any(abs(r['y']-z)<1.3 for z,_ in r['syms'] if z!=y)),key=lambda r:abs(r['y']-y),default=None)]
            for r in best:
                if r:
                    taken.add(id(r))
                    r['key'],r['far'] = key,0
    for r in R:
        if id(r) not in taken:
            r['key'] = None
    title = {p:re.search(r'(?i)(?:maximum|rating).{0,60}?T\s*([acj])\s*=\s*\+?25',' '.join(w[4] for _,l in lines(words(str(pdf),p)) for w in l)) for p in {r['page'] for r in R}}
    cased = any(r['T'] and r['T'][0]=='c' and r['key'] in ('id_A','pd_W') for r in R)
    seen = {}
    for r in R:
        k,v,line = r['key'],r['values'],r['line']
        top = v.get('value',v.get('max'))
        if k=='vds_max_V' and re.search(r'(?i)tj,? ?max',line) or k is None or r['far']>12 or top is None and k!='tj_max_C' and 'typ' not in v:
            left.append((r['page'],line))
            continue
        foot = notes_of(pdf,r['page'])
        tail = re.findall(r'(?<![A-Za-z])([a-h])(?![A-Za-z])',line.split('°C')[-1]) if 'value' in v else []
        extra = ''.join(', '+x[0].lower()+x[1:] for x in r['star'] if re.match('(?i)mounted|limited',x))+''.join(', '+foot[x] for x in dict.fromkeys(re.findall('[a-h]',r['note'])+tail) if x in foot)
        t = r['T'] or (title[r['page']] and (title[r['page']][1].lower(),25.)) or None
        when = f'T{t[0].upper()} {g(t[1])} C' if t else 'temperature not stated'
        if k=='vds_max_V':
            line_ = f"{k}|{r['page']}|//{g(top)}|1|{when}"
        elif k=='vgs_max_V':
            low = 'min' in v and v['min']!=top
            line_ = f"{k}|{r['page']}|{'-'+g(v['min']) if low else ''}//{'' if low else '±'}{g(top)}|1|{when}"
        elif k=='tj_max_C':
            m = re.search(r'-\s*(\d+)[\s-]*(?:to|~|\+|°C|°|\s|C)+\s*(\d+)',line)
            low = g(v['min']) if 'min' in v else m[1] if m else next((x['line'][1:] for x in R if re.fullmatch(r'-\d\d',x['line']) and x['page']==r['page'] and abs(x['y']-r['y'])<6),'')
            line_ = f"{k}|{r['page']}|{'-'+low if low else ''}//{m[2] if m else g(top or 0)}|1|"+('operating junction and storage temperature' if re.search('(?i)stor|stg',line) else 'junction temperature')
        else:
            r['values'] = {('max' if n=='value' else n):q for n,q in v.items()} if 'min' not in v or 'max' not in v else {'max':v['max']}
            f = unit(r,k)
            if f is None:
                left.append((r['page'],'no unit: '+line))
                continue
            base,cond = k,when
            if k in ('id_A','pd_W') and t:
                hot = t[1]!=25
                if t[0]=='c':
                    base = k if not hot and k=='id_A' else k.replace('_',f'_tc{g(t[1])}_') if hot or k=='pd_W' else k
                elif cased:
                    base = {'id_A':'idsm','pd_W':'pdsm'}[k]+(f'_{g(t[1])}C' if hot else '')+k[2:]
                else:
                    base = k.replace('_',f'_{g(t[1])}C_') if hot else k
                cond = ('continuous, ' if k=='id_A' else '')+when+(f', {limited(r)} limited' if limited(r) else '')
                if limited(r)=='silicon' and any(limited(x)=='package' and x['T']==t for x in R):
                    base = base.replace('id_','id_silicon_',1)
            elif k=='idm_A':
                cond = 'pulsed'
            elif k in ('is_A','ism_A'):
                cond = ('continuous' if k=='is_A' else 'pulsed')+' body diode current'+(', '+when if r['T'] else '')
            elif k in ('eas_J','ias_A'):
                cond = 'single pulse'
            elif k.startswith('theta'):
                m = re.search(r'(?i)<\s*(\d+) ?s|steady',line)
                cond = {'ja':'junction to ambient','jc':'junction to case','jl':'junction to lead, foot or solder point'}[k[6:8]]+(', '+('steady state' if m[0].lower()=='steady' else f't < {m[1]} s') if m else '')
                if m and m[1]:
                    base = k.replace('_K_W',f'_{m[1]}s_K_W')
            q = r['values']
            line_ = f"{base}|{r['page']}|{'/'.join(g(q[n]) if n in q else '' for n in ('min','typ','max'))}|{g(f)}|{cond}{extra}"
        name = line_.split('|')[0]
        if name in seen and name=='theta_ja_K_W' and extra:      # a second board
            name = 'theta_ja_board_K_W'
            line_ = line_.replace('theta_ja_K_W',name,1)
        if name in seen:
            if name!='tj_max_C' or '-' in seen[name]:
                left.append((r['page'],f'second {name}: '+line))
                continue
            out.remove(seen[name])
        seen[name] = line_
        out.append(line_)
    for a,b in (('idsm_A','id_A'),('pdsm_W','pd_W')):          # one rating only: the main key
        if a in seen and not any(x in seen for x in (b,'pd_tc25_W','id_tc100_A') if x[:2]==b[:2]):
            out[out.index(seen[a])] = seen[a].replace(a,b,1)
    if '-' not in seen.get('tj_max_C',''):
        for p in dict.fromkeys(r['page'] for r in R):
            for _,l in lines(words(str(pdf),p)):
                m = re.search(r'T\s*[jJ].*?-\s*(\d+)\s*(?:°?C)?\s*(?:to|~|-)\s*\+?\s*(\d{3})',' '.join(w[4] for w in l))
                if m and '-' not in seen.get('tj_max_C',''):
                    if 'tj_max_C' in seen:
                        out.remove(seen['tj_max_C'])
                    seen['tj_max_C'] = f'tj_max_C|{p}|-{m[1]}//{m[2]}|1|operating junction and storage temperature'
                    out.append(seen['tj_max_C'])
    return out


def draft(pdf,pages):
    """(entry lines, numbers no row took) for review by eye; the lines are what partgen_fet.declared reads."""
    out,left,R = [],[],[r for p in pages for r in rows(pdf,p)]
    def put(key,r,cond,values=None):
        v,f = r['values'],unit(r,key)
        if f is None:
            left.append((r['page'],'no unit: '+r['line']))
            return
        t = '/'.join(g(v[k]) if k in v else '' for k in ('min','typ','max')) if values is None else values
        out.append(f"{key}|{r['page']}|{t}|{g(f)}|{cond}")
    E,used = [r for r in R if not r['rating']],set()
    for r in E:
        own = near(r,[r],())
        if 'VGS' in own and 'ID' in own and 'VDS' not in own and 'IS' not in own and own['VGS']>0 and not (r['far']<2.6 and r['key'] and r['key']!='rds_on_mohm') and not (r['key'] in GROUP and r['far']<9):
            r['key'] = 'rds_on_mohm'
        elif own.get('VGS')==0 and own.get('VDS',0)>0 and not {'ID','IS','f'}&set(own) and r['far']>2.6:
            r['key'] = 'idss_uA'
    first = lambda k:[r for r in E if r['key']==k]
    def once(k,limit=1):
        rs = first(k)
        if k in ('vgs_th_V','bvdss_V'):
            rs.sort(key=lambda r:'coeff' in r['line'].lower() or not ('min' in r['values'] or 'max' in r['values']))
        for r in rs[limit:]:
            left.append((r['page'],r['line']))
        return rs[:limit]
    out += ratings(pdf,[x for x in R if x['rating']],left)
    for k in ('bvdss_V','vgs_th_V','igss_nA'):
        for r in once(k):
            c = near(r,[r],())
            put(k,r,{'bvdss_V':said(c,('VGS','ID')),'vgs_th_V':('VDS = VGS, ' if c.get('same') else said(c,('VDS',))+', ' if 'VDS' in c else '')+said(c,('ID',)),'igss_nA':said(c,('VGS','VDS'))}[k])
    leak = first('idss_uA')
    for r in leak:
        same = [x['y'] for x in leak if (x['page'],x['head'])==(r['page'],r['head'])]
        r['middle'] = (min(same)+max(same))/2
        c = near(r,[r],())
        if c.get('VGS',0)>0:                       # the drain current of an on transistor
            left.append((r['page'],r['line']))
            continue
        t = c.get('T',('j',25))[1]
        put('idss_uA' if t==25 else f'idss_{g(t)}C_uA',r,said(c,('VDS','VGS'))+('' if t==25 else f', TJ {g(t)} C'))
    rds = [(near(r,[r],()),r) for r in first('rds_on_mohm')]
    for _,r in rds:                                # one unit is printed beside the middle of the rows of one symbol
        same = [x['y'] for _,x in rds if (x['page'],x['head'])==(r['page'],r['head'])]
        r['middle'] = (min(same)+max(same))/2
    last = None
    for c,_ in rds:                                # a row for a hot junction that repeats no gate voltage belongs to the row above
        if 'VGS' not in c and last and 'T' in c:
            c.update({k:last[k] for k in ('VGS','ID') if k in last and k not in c})
        last = c
    drives = [c.get('VGS') for c,_ in rds if c.get('T',('j',25))[1]==25]
    gate = first('qg')
    qv = [float(m[1]) if (m := re.search(r'Qg\(([\d.]+)V\)',r['line'])) else near(r,[x for x in E if GROUP.get(x['key'])=='gate' and x['page']==r['page']],()).get('VGS') for r in gate]
    main = 4.5 if 4.5 in drives and (4.5 in qv or max(d or 0 for d in drives)==4.5) else max((d or 0 for d in drives),default=0)
    seen = set()
    for c,r in rds:
        t = c.get('T',('j',25))[1]
        k = 'rds_on_'+('' if c.get('VGS')==main else volts(c.get('VGS',0))+'_')+('' if t==25 else g(t)+'C_')+'mohm'
        if k in seen:
            left.append((r['page'],'second row of the same drive: '+r['line']))
            continue
        seen.add(k)
        put(k,r,said(c,('VGS','ID'))+f', TJ {g(t)} C')
    for k,names in (('gfs_S',('VDS','ID')),):
        for r in once(k):
            put(k,r,said(near(r,[r],()),names))
    for r in once('vsd'):
        c = near(r,[r],())
        put('body_diode_vf_V',r,said({**c,'IS':c.get('IS',c.get('ID',0))},('IS','VGS'))+', TJ 25 C')
    for group,names in (('cap',('VDS','VGS','f')),('gate',('VDS','ID','VGS')),('switch',('VDS','VGS','ID','RL','RG')),('recovery',('IS','didt','VR'))):
        rs = [r for r in E if GROUP.get(r['key'])==group]
        count = {}
        for r in rs:
            block = [x for x in rs if x['page']==r['page'] and x['head']==r['head']]
            n = count[r['key']] = count.get(r['key'],0)+1
            c = near(r,block,())
            m = re.search(r'Qg\(([\d.]+)V\)',r['line'])
            if m:
                c['VGS'] = float(m[1])
            if r['key']=='qg':
                k = 'qg_nC' if c.get('VGS')==main or len(gate)==1 or main not in qv and n==1 else f"qg_{volts(c.get('VGS',0))}_nC"
            else:
                k = r['key']
                if n>1:
                    left.append((r['page'],f'second {k}: '+r['line']))
                    continue
            text = said(c,names)
            put(k,r,text if group!='recovery' else text.replace('IS ','IF '))
    for r in once('rg_ohm'):
        put('rg_ohm',r,said(near(r,[r],()),('VGS','VDS','f')))
    for r in once('qoss_nC'):
        put('qoss_nC',r,said(near(r,[r],()),('VDS','VGS')))
    for k in ('is_A',):
        for r in once(k):
            if not any(l.startswith('is_A|') for l in out):
                put(k,r,'continuous body diode current')
    left += [(r['page'],r['line']) for r in E if r['key'] in (None,'qg_th','ism_A','irrm_A','coer','cotr')]
    return out,left


if __name__=='__main__':
    import sys
    for f in sys.argv[2:]:
        a,b = (int(x) for x in sys.argv[1].split('-'))
        rows_,rest = draft(f,range(a,b+1))
        print('==',f); print('\n'.join(rows_)); print('\n'.join(f'   left p.{p}: {t}' for p,t in rest))
