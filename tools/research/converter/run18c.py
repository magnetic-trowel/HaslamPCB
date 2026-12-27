# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Small current- or power-profile intake for the M18c research providers."""
from math import isfinite
from pathlib import Path
from kit13 import save,read,digest
from supply18c import select,card,ADI,TI,FLY
from study16d import timed
from retry18c import recover
from catalog13 import require
from layout14 import file_hash


def normalize(spec):
    def numeric(x):
        return type(x) in (int,float) and isfinite(x)
    fields = {'vin_V','vout_V','loads','ambient_C','isolated'}
    require(isinstance(spec,dict) and fields<=spec.keys()<=fields|{'corridor_mm','host'},
            'specify input, output, loads, ambient and isolation')
    v = spec['vin_V']
    require(isinstance(v,list) and len(v)==2 and all(numeric(a) for a in v) and
            0<v[0]<=v[1] and numeric(spec['vout_V']) and spec['vout_V']>0,'invalid voltages')
    require(numeric(spec['ambient_C']) and spec['ambient_C']==25,'research calibrated at 25 C only')
    require(type(spec['isolated'])==bool and isinstance(spec['loads'],list) and spec['loads'],'invalid profile')
    rows = []
    for x in spec['loads']:
        require(isinstance(x,dict) and set(x) in ({'mA','fraction'},{'W','fraction'})
                and all(numeric(a) and a>0 for a in x.values()),'provide mA or W and positive fraction')
        rows.append(dict(fraction=x['fraction'],power_W=x['W'] if 'W' in x else spec['vout_V']*x['mA']/1000))
    require(abs(sum(x['fraction'] for x in rows)-1.)<1e-10,'time weights must sum to one')
    r = {k:a for k,a in spec.items() if k!='loads'}
    r.update(rated_W=max(x['power_W'] for x in rows),profile=rows)
    if spec['isolated'] or 'host' in spec or 'corridor_mm' in spec:
        from host18b import geometry
        require(numeric(r.get('corridor_mm')) and r['corridor_mm']>0,'state a positive research gap')
        if 'host' in r:
            geometry(r['host'],r['corridor_mm'])
    return r


def alternatives(out,selection):
    summary = read(out/'summary.json')
    ledger = read(out/'ledger.json')
    config = read(out/'input.json')
    front = summary['front']
    if selection=='all':
        ids = [k for k,b in ledger.items() if 'metrics' in b] if 'spec' in config else [
            k+':'+i for k,b in ledger.items() for i,x in b.get('alternatives',{}).items() if 'metrics' in x]
    else:
        ids = front if selection=='front' else front[:selection]
    result = []
    for ident in ids:
        k,*idx = ident.split(':')
        b = ledger[k]
        require(file_hash(out/b['board'])==b['layout']['sha'],'changed exported board')
        if idx:
            part = FLY
            design = config['options'][b['key']][int(idx[0])]
            metrics = b['alternatives'][idx[0]]['metrics']
        else:
            part = b['part']
            metrics = b['metrics']
            design = dict(top_ohm=b['top_ohm'],bottom_ohm=180000)
        result.append(dict(id=ident,controller=part,board=b['board'],design=design,metrics=metrics))
    return dict(release=False,choices=result,front=len(front),failures=summary['failures'],
                scope='Research only. See converter-m18c.md. No fabrication or isolation certification.')


def run(raw,out,layouts,workers,seed):
    s = normalize(raw)
    choice = select(s)
    require(workers>0 and layouts>0 and seed>=0,'invalid search budget')
    if not choice['candidates']:
        return dict(choice,status='unsupported')
    if FLY in choice['candidates']:
        from power18c import search
        require('corridor_mm' in s,'supply a planar gap for flyback research')
    else:
        from buck18c import search
        require(not ('host' in s or 'corridor_mm' in s),'buck does not support isolation-slot constraints')
    _,clock = timed(lambda:search(out,s,layouts,workers,seed))
    save(out/'clock.json',clock)
    recover(out,workers)
    evidence = {k:digest(card(k)) for k in choice['candidates']}
    save(out/'research.json',dict(profile=raw,selection=choice,components=evidence))
    r = alternatives(out,1)
    warnings = ['Stock snapshot only. No production BOM, safety qualification or hardware validation.']
    if FLY in choice['candidates']:
        warnings.append('Estimated capacitor derating, clamp and magnetic losses. Primary feedback and temperature are approximate.')
    else:
        warnings.append('Typical 1.8 V efficiency curves. Endpoint clipping outside measured lines and loads. No guaranteed dropout or regulation tolerance.')
    return dict(r,selection=choice,uncertainties=warnings,status='research' if r['choices'] else 'exhausted',
                assumptions='Nominal DC input, min/mid/max line, estimated pulse and steady thermal behavior. '
                'Components are sourced research records. Independent replay and switch tests are separate.')
