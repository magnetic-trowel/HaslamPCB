# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rows of the ruled parameter tables of a data sheet page.

A table is read by its printed rules, not by its text order: every piece of text belongs to the cell
whose four rules surround it, so a condition printed once beside six rows is found for all six, and
an empty Min or Max cell stays empty. Pieces of text carry their font, because many sheets write
micro and ohm as `m` and `W` in a symbol font; those two come back as µ and Ω.

    for row in rows('sheet.pdf',2): print(row)
"""
import html
import re
import subprocess

import figvec

GREEK = re.compile(r'Symbol|IntDutch|MathematicalPi|Universal|GreekMath',re.I)
PRIVATE = {0xf0b1:'±',0xf0b0:'°',0xf06d:'µ',0xf057:'Ω',0xf044:'Δ',0xf071:'θ',0xf0a3:'≤',0xf02d:'-'}      # symbol font characters left in the private area
EMPTY = ((.47,'µ'),(.54,'Δ'),(.66,'Ω'))       # Greek of a symbol font without a character in the text layer: known by its width over the line height, up to each limit
HEAD = {'min':'min','typ':'typ','max':'max','value':'value','values':'value','rating':'value','ratings':'value','limit':'value','unit':'unit','units':'unit','symbol':'symbol','type':'type',
        'parameter':'parameter','characteristic':'parameter','testcondition':'cond','testconditions':'cond','condition':'cond','conditions':'cond'}
NUMBER = re.compile(r'[±+-]?\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:to|/)\s*[+-]?\s*\d+(?:\.\d+)?)?')


def empty(width,before,after):
    """The Greek letter of `width` line heights whose character the text layer leaves out, between two texts; None if unknown."""
    if width<=EMPTY[0][0] and re.search(r'[RZ]$',before.strip()):
        return 'θ'                                # Rθ, Zθ: as wide as a µ
    if re.match(r'\s*(?:A|s)\b',after) and re.search(r'[\d/]\s*$',before):
        return 'µ'                                # a space may be part of the same piece
    return next((g for limit,g in EMPTY if width<=limit),None)


def pieces(pdf,page):
    """(x centre, y centre, left, right, height, text) of each run of text, in points."""
    xml = subprocess.run(['pdftohtml','-xml','-i','-f',str(page),'-l',str(page),'-stdout',str(pdf)],capture_output=True,check=True).stdout.decode('utf-8','replace')
    fonts = {m[1]:m[2] for m in re.finditer(r'<fontspec id="(\d+)" size="\d+" family="([^"]*)"',xml)}
    zoom = 1.5
    out = []
    found = [(m,html.unescape(re.sub('<[^>]*>','',m[6]))) for m in re.finditer(r'<text top="(-?\d+)" left="(-?\d+)" width="(-?\d+)" height="(-?\d+)" font="(\d+)">(.*?)</text>',xml,re.S)]
    for k,(m,t) in enumerate(found):
        if not t.strip() and int(m[3])>0 and GREEK.search(fonts.get(m[5],'')):
            t = empty(int(m[3])/int(m[4]),found[k-1][1] if k else '',found[k+1][1] if k+1<len(found) else '') or t
        elif GREEK.search(fonts.get(m[5],'')):
            t = t.translate(str.maketrans('mWDqb','µΩΔθβ'))
        t = t.translate(PRIVATE)
        t = re.sub('[−–‐]','-',t).replace('μ','µ').replace('Ω','Ω')
        top,left,width,height = (int(m[k])/zoom for k in (1,2,3,4))
        if t.strip():
            out.append((left+width/2,top+height/2,left,left+width,height,t))
    return out


def rules(pdf,page):
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    hs,vs = [],[]
    for _,_,_,lines in figvec._paths(svg,True):
        for l in lines:
            for a,b in zip(l,l[1:]):
                if abs(a[1]-b[1])<.6 and abs(a[0]-b[0])>4:
                    hs.append(((a[1]+b[1])/2,min(a[0],b[0]),max(a[0],b[0])))
                elif abs(a[0]-b[0])<.6 and abs(a[1]-b[1])>4:
                    vs.append(((a[0]+b[0])/2,min(a[1],b[1]),max(a[1],b[1])))
    return hs,vs


def lines(found):
    """The text of one cell, line by line: [(y, text)]; a subscript joins the line it hangs on."""
    out = []
    for p in sorted(found,key=lambda p:-p[4]):
        near = [l for l in out if abs(l[0]-p[1])<max(4.2,.45*l[2])]
        if near:
            min(near,key=lambda l:abs(l[0]-p[1]))[1].append(p)
        else:
            out.append([p[1],[p],p[4]])
    text = []
    for y,ps,_ in sorted(out,key=lambda l:l[0]):
        ps.sort(key=lambda p:p[2])
        s = ''
        for k,p in enumerate(ps):
            s += (' ' if k and p[2]-ps[k-1][3]>1.2 else '')+p[5]
        text.append((y,re.sub(r'\s+',' ',s).strip()))
    return text


def rows(pdf,page):
    """[{page, table, symbol, parameter, cond, unit, min, typ, max, value}] in printed order; a cell without text is left out."""
    ps = pieces(pdf,page)
    hs,vs = rules(pdf,page)
    def cell(x,y):
        up = [h[0] for h in hs if h[1]-1<x<h[2]+1 and h[0]<y]
        down = [h[0] for h in hs if h[1]-1<x<h[2]+1 and h[0]>y]
        if not up or not down:
            return None
        left = [v[0] for v in vs if v[1]-1<y<v[2]+1 and v[0]<x]
        right = [v[0] for v in vs if v[1]-1<y<v[2]+1 and v[0]>x]
        if not left or not right:
            return None
        return max(left),max(up),min(right),min(down)
    # words of two cells that the text layer runs together are parted at the rule between them
    parted = []
    for p in ps:
        words = p[5].strip().split(' ')
        wall = [v[0] for v in vs if p[2]+3<v[0]<p[3]-3 and v[1]-1<p[1]<v[2]+1]
        if len(wall)==1 and len(words)>1 and cell(p[0],p[1]):
            each = (p[3]-p[2])/len(p[5].strip())
            n = min(range(1,len(words)),key=lambda n:abs(p[2]+each*(len(' '.join(words[:n]))+.5)-wall[0]))
            a,b = p[2]+each*len(' '.join(words[:n])),p[3]-each*len(' '.join(words[n:]))
            if a<wall[0]+3 and b>wall[0]-3:
                parted += [((p[2]+a)/2,p[1],p[2],a,p[4],' '.join(words[:n])),((b+p[3])/2,p[1],b,p[3],p[4],' '.join(words[n:]))]
                continue
        parted.append(p)
    ps = parted
    held = {}
    for p in ps:
        c = cell(p[0],p[1])
        if c:
            held.setdefault(tuple(round(v) for v in c),[]).append(p)
    def inside(x,y):
        c = cell(x,y)
        return lines(held.get(tuple(round(v) for v in c),[])) if c else []
    heads,named = [],[]
    for c,found in held.items():
        t = ''.join(s for _,s in lines(found))
        k = HEAD.get(re.sub(r'[\s.()]','',t).lower())
        if k:
            heads.append((c[1],c[0],c[2],c[3],k,t.lower().startswith('rating')))
        elif re.fullmatch(r'[A-Z]{2,5}\d[A-Z0-9]{4,}',t):         # the part's name heads its values
            named.append((c[1],c[0],c[2],c[3],'value',False))
    beside_it = lambda n:{h[4]:h[1] for h in heads if abs(h[0]-n[0])<4}
    heads += [n for n in named if (o := beside_it(n)).get('symbol',1e9)<n[1]<o.get('unit',0) and not {'value','typ','max'}&o.keys()]
    # `Rating` heads the values of some sheets and the parameters of those that have a `Value` column beside it
    heads = [(*h[:4],'parameter' if h[5] and any(abs(o[0]-h[0])<4 and o[4]=='value' and not o[5] for o in heads) else h[4]) for h in heads]
    tables = []
    for h in sorted(heads):
        if tables and abs(tables[-1]['top']-h[0])<4 and h[4] not in tables[-1]['cols']:
            tables[-1]['cols'][h[4]] = h[1:3]
        elif h[4] in ('min','typ','max','value','symbol','parameter','cond','unit','type'):
            tables.append(dict(top=h[0],bottom=h[3],cols={h[4]:h[1:3]}))
    tables = [t for t in tables if len(t['cols'])>2 and ({'typ','max','value'}&t['cols'].keys())]
    out = []
    for k,t in enumerate(tables):
        cols = t['cols']
        right = max(c[1] for c in cols.values())
        end = next((u['top'] for u in tables[k+1:] if min(c[0] for c in u['cols'].values())<right and u['top']>t['bottom']),1e9)
        name = lambda p:next((n for n in ('min','typ','max','value') if n in cols and cols[n][0]<p[0]<cols[n][1]),None)
        found = {}
        for p in ps:
            n = name(p)
            if n and t['bottom']<p[1]<end and cell(p[0],p[1]):
                y = next((y for y in found if abs(y-p[1])<4),p[1])
                found.setdefault(y,{}).setdefault(n,[]).append(p)
        first = min(cols[n][0] for n in ('min','typ','max','value') if n in cols)
        for y,vals in sorted(found.items()):
            for n in list(vals):                     # a range broken over two lines
                z = [v for v in found if 0<v-y<15]
                if z and re.search(r'\bto$',vals[n][-1][5].strip()) and n in found[z[0]]:
                    vals[n] = vals[n]+found[z[0]].pop(n)
            if not vals:
                continue
            row = dict(page=page,table=k,y=y)
            for n,q in vals.items():
                row[n] = ' '.join(s for _,s in lines(q))
            mates = max(len(inside(sum(cols[n])/2,y)) for n in vals)       # several values in one cell: only the text beside this one is its own
            def beside(x,whole=False):
                got = inside(x,y)
                if mates>1 and len(got)>1 and not whole:
                    near = [s for v,s in got if abs(v-y)<4]
                    head = near and near[0].split(' ')[0]!=got[0][1].split(' ')[0] and x<cols.get('cond',(first,))[0]
                    return ' '.join([got[0][1]]+near if head else near or [s for _,s in got])
                items = [l for l in got if re.match(r'-\s|\(Note',l[1])]        # one name, then a line for each value beside it
                if len(items)>1 and not whole and min(abs(v-y) for v,_ in items)<8:
                    mine = min(items,key=lambda l:abs(l[0]-y))
                    return ' '.join(s for v,s in got if (v,s) not in items or (v,s)==mine)
                return ' '.join(s for _,s in got)
            for n in ('symbol','parameter','unit'):
                if n in cols:
                    row[n] = beside(sum(cols[n])/2)
            a = max([cols[n][1] for n in ('symbol','parameter') if n in cols and cols[n][1]<=first+1],default=first)
            if 'type' in cols:
                row['type'] = beside(sum(cols['type'])/2)
            start = cols['cond'][0] if 'cond' in cols else a
            stops = sorted({start,first,*(v[0] for v in vs if start<v[0]<first and v[1]-1<y<v[2]+1)})
            seen = []
            for l,r in zip(stops,stops[1:]):
                if r-l>8 and not ('type' in cols and cols['type'][0]-1<(l+r)/2<cols['type'][1]):
                    s = beside((l+r)/2)
                    if s and s not in seen:
                        seen.append(s)
            row['cond'] = ', '.join(s.rstrip(',; ') for s in seen)
            if 'parameter' in cols:                  # conditions printed in split cells of the parameter column
                l,r = cols['parameter']
                inner = sorted({l,r,*(v[0] for v in vs if l+4<v[0]<r-4 and v[1]-1<y<v[2]+1)})
                if len(inner)>2:
                    row['parameter'] = ' | '.join(dict.fromkeys(beside((a+b)/2) for a,b in zip(inner,inner[1:]) if b-a>8))
            out.append({a:b for a,b in row.items() if b not in ('',None) and not (a in ('min','typ','max') and b.strip()=='-')})
    return out


if __name__=='__main__':
    import sys
    for n in sys.argv[2:]:
        for r in rows(sys.argv[1],int(n)):
            print(r)
