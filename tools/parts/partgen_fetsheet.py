# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""MOSFET records of the makers in tools/parts/fets/*.txt, from the maker's sheet.

    python partgen_fetsheet.py CACHE_DIR PART [PART ...|all] [--out records/mosfet]
    python partgen_fetsheet.py CACHE_DIR --check PART [PART ...|all]                           rows against line, column and condition (rowcheck.py)
    python partgen_fetsheet.py CACHE_DIR --draft pages=1-2,maker=Panjit,... FILE.pdf [...]     entries for review by eye

An entry is a head (`# MPN`, then `key: value` lines; `ambiguity: kind|keys|says|used`; `cut: {curve: (lowest x kept, note)}`) and rows `key|page|min/typ/max as printed|factor|condition`.
--draft reads the tables by place (fettable.py) and prints entries and the numbers no row took; each entry was compared with the
sheet before it was stored. When a record is made every number must be printed on the page it is declared for
(partgen_fet.declared), and the curves are read from vector figures and compared with the table (partgen_fet.add_curves).
A number that the text layer lacks or stores in a private code goes into a head line `drawn: row [&& row]`, read by eye from the page; its note says so.
"""
import argparse
import ast
import datetime
import hashlib
import re
import sys
from pathlib import Path

import fetchannel
import fetpkg
import fetpkg_asia
import partgen_fet as base
import rowcheck
from haslam.parts import library as partlib

HERE = Path(__file__).parent/'fets'
BITMAP = 'The figures of this sheet are bitmaps; not digitized.'
WHY_MODEL = 'The sheet names no SPICE model and none was looked for.'
TECH = (('super junction',r'super.?junction'),('shielded gate trench',r'shielded.?gate|split.?gate|\bSGT\b'),('trench',r'trench'),('planar',r'planar'))


def entries():
    """{mpn: entry} of all text files; `defaults` heads a file and holds for the entries below it."""
    out = {}
    for path in sorted(HERE.glob('*.txt')):
        shared = {}
        for block in re.split(r'(?m)^# ',path.read_text())[1:]:
            name,*rest = block.splitlines()
            head = {k:v.strip() for k,v in (l.split(':',1) for l in rest if re.match(r'[a-z_]+:',l))}
            rows = '\n'.join(l for l in rest if '|' in l and not re.match(r'[a-z_]+:',l))
            if name.strip()=='defaults':
                shared = head
                continue
            if name in out:
                raise ValueError(f'{name} twice')
            out[name.strip()] = {**shared,**head,'rows':rows}
    return out


def options(f):
    """The options of partgen_fet.add_curves: a Python dict in the entry."""
    o = ast.literal_eval(f['curves']) if f.get('curves') else {}
    if not f.get('curves'):
        o['raster'] = f.get('no_curves') or BITMAP
    if 'figures' in o:                           # the output and transfer figures are read by fetchannel
        o['figures'] = {r:v for r,v in o['figures'].items() if r in ('rds_t','rds_v','diode','gate','cap')}
    return {**o,'polarity':f['polarity'],'strict':True}


def cold(rec,order):
    """option `cold` = gate voltages, highest curve first at the cold end. Normalized RDS(on) curves of a sheet that draws them as short pieces
    all meet at 25 C, where the joining may go on along the wrong one: gives each curve the part below 25 C that the drawing order shows to be its own."""
    C = {float(re.search(r'VGS ([\d.]+) V',c['cond'])[1]):c for k,c in rec['curves'].items() if k.startswith('rds_on_vs_temperature')}
    if sorted(C)!=sorted(order):
        raise ValueError(f'cold: {order} against the curves {sorted(C)}')
    left,right = [],{}
    for v,c in C.items():
        p = c['points']
        a,b = next((a,b) for a,b in zip(p,p[1:]) if a[0]<=25<=b[0])
        y = round(a[1]+(b[1]-a[1])*(25-a[0])/(b[0]-a[0]),4)
        left.append([q for q in p if q[0]<20])
        right[v] = [[25,y]]+[q for q in p if q[0]>30]
    left.sort(key=lambda p: -p[0][1])
    for v,p in zip(order,left):
        C[v]['points'] = p+right[v]


def turns(points):
    """How often a curve turns back, by more than 0.4 % of its height."""
    span = max(y for _,y in points)-min(y for _,y in points)
    up = [b[1]>a[1] for a,b in zip(points,points[1:]) if abs(b[1]-a[1])>.004*span]
    return sum(a!=b for a,b in zip(up,up[1:]))


def trim(rec,transfer=False,upto=None):
    """Cut the pieces of the frame that the reader took for the ends of a transfer or body-diode curve; the hot diode curve must lie at the lower voltage.
    The transfer curves, which fetchannel adds, are cut in a second call. upto: the current above which the diode curves run into each other in the drawing."""
    for key,c in rec['curves'].items():
        if key.startswith('transfer')!=transfer:
            continue
        if key.endswith('_vs_vds'):                           # left of zero some makers go on with the gate voltage
            q = c['points']
            i = next((i for i,z in enumerate(q) if z[0]>=0),0)
            if i:
                (a,b),(d,e) = q[i-1],q[i]
                c['points'] = [*([[0.,base.sig(b+(e-b)*a/(a-d))]] if d>0 else []),*q[i:]]
        if key.endswith('_vs_vds'):                           # a thick line drawn as two edges, read from one to the other and back: its middle
            for _ in range(4):
                q = c['points']
                if len(q)<6 or turns(q)<4:
                    break
                c['points'] = [q[0],*([base.sig((a+d)/2),base.sig((b+e)/2)] for (a,b),(d,e) in zip(q[1:-1],q[2:-1])),q[-1]]
        if not key.startswith(('transfer','body_diode')):
            continue
        p = c['points']
        top = max(range(len(p)),key=lambda i:p[i][1])
        if p[-1][1]<.1*p[top][1]:                             # a way back to the axis
            p = p[:top+1]
        if transfer and len(p)>3 and p[-1][1]-p[-2][1]<.005*p[top][1] and p[-1][0]-p[-2][0]>.2*(p[-1][0]-p[0][0]):
            p = p[:-1]                                        # along the top of the frame
        low = min(y for _,y in p)
        start = max(i for i,(_,y) in enumerate(p) if y<=1.05*low)
        if low>0 and start<len(p)-8:                          # a way along the axis, or the corner of the chart
            p = p[start:]
        if upto and not transfer:
            p = p[:next((i for i,z in enumerate(p) if z[1]>upto),len(p))]
            c['note'] = '; '.join(x for x in (c.get('note'),f'read up to {upto:g} A: the lines of the drawing run into each other above') if x)
        c['points'] = p
    if transfer:
        return
    diode = [rec['curves'][k] for t in range(200,-60,-1) if (k := f'body_diode_{t}C') in rec['curves']]
    for warm,cold in zip(diode,diode[1:]):                    # the reader orders them by the lowest current, which was a piece of the frame
        (a,b) = (warm['points'],cold['points'])
        low = max(a[0][1],b[0][1],min(a[-1][1],b[-1][1])/100)*1.5
        if base.figcurves.crossing(a,low)>base.figcurves.crossing(b,low):
            warm['points'],cold['points'] = b,a
            vf = rec['params'].get('body_diode_vf_V',{})
            if warm is diode[0] and cold is rec['curves'].get('body_diode_25C') and 'is read from the curve' in vf.get('note',''):
                vf['typ'] = base.sig(base.figcurves.crossing(a,base.cond_value(vf,'IS')),3)
                if vf['typ']>vf['max']:
                    raise ValueError(f'body diode: {vf["typ"]} V read from the figure is above the table maximum')


def record(name,f,cache):
    pdf = cache/f'{f["file"]}.pdf'
    P = base.declared(pdf,f['rows'])
    for row in f['drawn'].split(' && ') if 'drawn' in f else ():
        key,page,values,factor,cond = row.split('|')
        P[key] = {**{k:base.sig(float(v)*float(factor),6) for k,v in zip(('min','typ','max'),values.split('/')) if v},'cond':cond,'src':'ds','loc':f'p. {page} '+('ratings' if '_max_' in key else 'electrical characteristics'),
                  'note':'Read by eye from the drawn page: the text layer of the sheet does not hold this number as printed.'}
    pages = lambda *n:''.join(base.text(pdf,p) for p in n)
    if not f['revision'].startswith('undated') and f['revision'].split(',')[0] not in pages(1,2,base.page_count(pdf)):
        raise ValueError('the revision is not printed on p. 1, 2 or the last')
    pkg = dict(getattr(fetpkg if hasattr(fetpkg,f['package']) else fetpkg_asia,f['package']))
    page = int(f['pkg_page'])
    caption,no_lands = pkg.pop('caption'),pkg.pop('no_lands',None)
    front = pkg.pop('front',None)
    if front and not re.search(front,pages(1)):
        raise ValueError(f'p. 1 does not name {front}')
    drawing = pkg.pop('drawing',None)            # a separate package drawing of the maker: file in the cache, address, revision, words it prints
    if drawing:
        shown = cache/drawing[0]
        if missing := [w for w in (drawing[2].split(',')[0],*drawing[3].split()) if w not in base.text(shown,1)]:
            raise ValueError(f'{shown.name} does not print {missing}')
    if not re.search(caption,pages(page)):
        raise ValueError(f'p. {page} has no "{caption}"')
    if not drawing:
        pkg['loc'] = f'p. {page} '+pkg['loc']
    if 'body_mm' in pkg and 'maximum' not in pkg['loc']:
        pkg['loc'] += f". The height in body_mm, {pkg['body_mm'][2]:g} mm, is the maximum"
    no_pins = pkg.pop('no_pins',None)
    no_body = pkg.pop('no_body',None)            # a sheet without an outline drawing
    if 'body_mm' in pkg and no_body or 'body_mm' not in pkg and not no_body and not hasattr(fetpkg,f['package']):
        raise ValueError('a body or the reason why there is none')
    gap_why = {**({'package.body_mm':no_body} if no_body else {}),**({'package.lands_mm':no_lands} if no_lands else {}),**({'package.pins':no_pins} if no_pins else {})}
    if 'lands_mm' not in pkg and not no_lands:
        raise ValueError('no land pattern and no reason')
    if 'pins' not in pkg and not no_pins:
        raise ValueError('no pins and no reason')
    side = next(p for p in (pdf.with_suffix('.url'),Path(f'{pdf}.url')) if p.exists())
    no_face = re.search(r'SOT-?(23|323|363|523|563|26)|SC-?59|SO-8|SOP-?8|SOIC|TSMT|1206|TO-220F|FULLPAK|SIS|TO-3PF|TO-220FM',pkg['name']) and not re.search('Advance|PowerPAK|PowerFLAT',pkg['name']) \
        and not any(re.search('pad|tab',v) for v in pkg.get('pins',{}).values())
    if 'theta_jc_K_W' in P and no_face and 'face' not in P['theta_jc_K_W']['cond']:            # no exposed pad or tab that the words could mean
        P['theta_jc_K_W']['cond'] += '; face not stated'
    sources = [dict(id='ds',kind='datasheet',url=side.read_text().split()[0],revision=f['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                    sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())]
    if drawing:
        sources += [dict(id='pkg',kind='datasheet',url=drawing[1],revision=drawing[2],retrieved=datetime.date.fromtimestamp(shown.stat().st_mtime).isoformat(),sha256=hashlib.sha256(shown.read_bytes()).hexdigest())]
    polarity = f['polarity']
    rec = dict(schema=partlib.SCHEMA,mpn=name,manufacturer=f['maker'],**{'class':'mosfet'},polarity=polarity,status='research record',summary='',family=f['family'],
               sources=sources,package={**pkg,'src':'pkg' if drawing else 'ds'},params=P,curves={},models=[],gaps=[],notes=[v for k,v in f.items() if k.startswith('note')])
    if 'lcsc.com' in sources[0]['url']:
        rec['notes'].append(f'Read from a distributor\'s copy of the sheet ({f["revision"]}); the maker may have issued a later one.')
    o = options(f)
    if o.pop('pieces',False):                    # curves drawn step by step
        way = {k:o[k] for k in ('tol','crossing','rules','ribbons','strokes') if k in o}
        o['figs'] = {r:(p,fetchannel.positive(fetchannel.joined(base.figvec.figures(str(pdf),p,**way)[k])),title) for r,(p,k,title) in o['figures'].items()}
        channel_way = (way,True)
    else:
        channel_way = ({k:o[k] for k in ('tol','crossing','rules','ribbons','ends') if k in o},)
    said = o.pop('cap_f',None)                   # the frequency printed in the capacitance figure, where it is not 1 MHz
    if f.get('trim'):                            # only the files whose defaults ask for it: it changes curves
        o['clean'] = lambda rec,upto=o.pop('diode_top',None):trim(rec,upto=upto)
    base.add_curves(rec,pdf,o)
    if o.get('cold'):
        cold(rec,o['cold'])
    for key in ('ciss_vs_vds','capacitance_vs_vds','crss_vs_vds'):
        if said and key in rec['curves']:
            rec['curves'][key]['cond'] = rec['curves'][key]['cond'].replace('f 1 MHz',f'f {said}')
    if o.get('labels',{}).get('rds_v')=='not printed' and (c := rec['curves'].get('rds_on_vs_vgs_25C')):
        c['cond'] = c['cond'].replace(', 25 C',', TJ not printed at the figure, taken as 25 C like the table')
    if f.get('channel'):
        fetchannel.add(rec,pdf,ast.literal_eval(f['channel']),*channel_way)
    if f.get('trim'):
        trim(rec,transfer=True)
    for key,(low,why) in ast.literal_eval(f.get('cut','{}')).items():         # a first stretch that is drawn but cannot be the transistor
        c = rec['curves'][key]
        c['points'] = [p for p in c['points'] if p[0]>=low]
        c['note'] = '; '.join(x for x in (c.get('note'),why) if x)
    for key,k in (('ciss_vs_vds','ciss_pF'),('capacitance_vs_vds','coss_pF'),('crss_vs_vds','crss_pF')):       # a figure that ends below the voltage of the table is no comparison
        c = rec['curves'].get(key)
        at = c and base.cond_value(P[k],'VDS')
        if c and c.get('note') and c['points'][-1][0]<.98*at:
            c['note'] = f'The figure ends at {c["points"][-1][0]:.3g} V; the table is for {at:g} V.'
    if o.get('raster') and 'qoss_nC' in P:
        rec['gaps'] = [g for g in rec['gaps'] if g['key']!='qoss_nC']
    lead = next((f' (junction to {part} is {k}).' for k,part in (('theta_jl_K_W','lead, foot or solder point'),) if k in P),'; only junction to ambient.')
    have = {*P,*rec['curves'],*(g['key'] for g in rec['gaps'])}
    for key,why in (*gap_why.items(),('qg_nC','No gate charge in the table.'),('qgs_nC','No gate-source charge in the table.'),('qgd_nC','No gate-drain charge in the table.'),('rg_ohm','The sheet gives no gate resistance.'),*(() if 'tj_abs_max_C' in P else (('tj_max_C','The sheet gives no junction temperature limit.'),)),
                    ('body_diode_vf_V','No body-diode voltage in the table.'),('qrr_nC','The sheet gives no reverse-recovery charge.'),('theta_jc_K_W','No junction-to-case value'+lead),*((('tj_max_C','Only the absolute maximum of the junction is given. See tj_abs_max_C.'),) if 'tj_abs_max_C' in P else ()),('spice_model',WHY_MODEL),('stock','No distributor listing looked up.'),
                    *((key,f[k]) for key,k in (('transfer_25C','gap_transfer'),('output','gap_output')) if k in f)):
        if key not in have:
            rec['gaps'].append(dict(key=key,reason=f.get('gap_'+key.lower()) or why))
    doubts = [dict(zip(('kind','keys','says','used'),(x.strip() for x in v.split('|')))) for k,v in f.items() if k.startswith('ambiguity')]
    if doubts:
        rec['ambiguities'] = [{**d,'keys':d['keys'].split()} for d in doubts]
    if f.get('dual'):
        rec['notes'].append('Two equal transistors in one package. Every current, resistance, charge and capacitance is for one transistor. '+f['dual'])
    if polarity=='P':
        rec['notes'].append('P-channel: every VDS, VGS, ID, threshold and charge here is a magnitude; polarity carries the sign.')
    r,drive = P['rds_on_mohm'],base.cond_value(P['rds_on_mohm'],'VGS')
    ohm = f"{r['max']:g} mohm max" if 'typ' not in r else f"{r['typ']:g} mohm typ" if 'max' not in r else f"{r['typ']/1e3:g} / {r['max']/1e3:g} ohm typ/max" if r['typ']>=500 else f"{r['typ']:g} / {r['max']:g} mohm typ/max"
    q = P.get('qg_nC')
    rec['summary'] = (f"{P['vds_max_V']['max']:g} V {'dual ' if f.get('dual') else ''}{polarity}-channel MOSFET in {pkg['name'].split(' (')[0]}; {ohm} at VGS {drive:g} V, "
                      +(f"Qg {q.get('typ',q.get('max')):g} nC{'' if 'typ' in q else ' max'} at {base.cond_value(q,'VGS'):g} V, " if q else '')+f"VGS max {P['vgs_max_V']['max']:g} V, {(P.get('id_A') or P['id_tsp25_A'])['max']:g} A continuous.")
    return rec


def draft(files,meta):
    import fettable
    a,b = (int(x) for x in meta.pop('pages').split('-'))
    for file in map(Path,files):
        rows,left = fettable.draft(file,range(a,b+1))
        one = ' '.join(base.text(file,1).split())
        tech = next((t for t,r in TECH if re.search(r,one,re.I)),None)
        polarity = 'P' if re.search(r'(?i)\bP[\s-]*(ch\b|channel)',one) and not re.search(r'(?i)\bN[\s-]*(ch\b|channel)',one) else 'N'
        print(f"\n# {file.stem}\nfile: {file.parent.name}/{file.stem}\npolarity: {polarity}\ntech: {tech}\n"+'\n'.join(f'{k}: {v}' for k,v in meta.items()))
        print('\n'.join(rows))
        for p,t in left:
            print(f'  left p.{p}: {t}',file=sys.stderr)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+')
    a.add_argument('--draft',metavar='KEY=VALUE,...')
    a.add_argument('--check',action='store_true')
    a.add_argument('--out',type=Path,default=partlib.ROOT/'mosfet')
    a = a.parse_args(argv)
    if a.draft:
        return draft(a.part,dict(x.split('=',1) for x in a.draft.split(',')))
    E,bad = entries(),0
    if a.check:
        for name in E if 'all' in a.part else a.part:
            for key,why in rowcheck.check(a.cache/f'{E[name]["file"]}.pdf',E[name]['rows']):
                print(f'{name}: {key}: {why}')
        return 0
    for name in E if 'all' in a.part else a.part:
        try:
            rec = record(name,E[name],a.cache)
            path = a.out/partlib.filename(name)
            problems = partlib.check(partlib.annotate(rec),path)+partlib.missing(rec)
            if problems:
                raise ValueError(problems)
        except (ValueError,StopIteration,KeyError,TypeError,IndexError,FileNotFoundError) as e:
            bad += 1
            print(f'{name}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(path,rec)
        print(name,rec['summary'],*[f"\n    {k} {len(c['points'])} {c.get('note','')}" for k,c in rec['curves'].items()])
    return 1 if bad else 0


if __name__=='__main__':
    sys.exit(main())
