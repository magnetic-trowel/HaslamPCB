# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Read-only replay of pinned routed boards. No solver-selected expectations."""
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import json
import sys

from haslam.excite import evaluate, hotloop, capacitive, heat, ripple
from haslam.physics.coverage import verified
from mount5 import parse, kids, first, value
from physics19n2 import copper, load

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE/'boards19n4.json').read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def files(folder, key, download=False):
    spec = CASES[key]
    manifest = HERE.parents[2]/'bench/manifests/wide.jsonl'
    row = next(x for x in map(json.loads,manifest.read_text(encoding='utf8').splitlines()) if x['id']==spec['id'])
    for kind,digest in [('pcb',row['pcb_sha256']),('sch',spec['schematic_sha256'])]:
        path = folder/(key+'.kicad_'+kind)
        if not path.exists() and download:
            from urllib.parse import quote
            from urllib.request import urlopen
            url = row['repo'].replace('https://github.com/','https://raw.githubusercontent.com/')
            require(url.startswith('https://raw.githubusercontent.com/'),'unexpected source')
            data = urlopen(url+'/'+row['commit']+'/'+quote(row[kind+'_path']),timeout=45).read()
            require(sha256(data).hexdigest()==digest,'download mismatch')
            path.write_bytes(data)
        require(sha256(path.read_bytes()).hexdigest()==digest,'unexpected '+path.name)
    return folder/(key+'.kicad_pcb')


def reference(path,spec):
    """Use original symbol definitions and pad numbers, independent of pin role inference."""
    sch = parse(path.with_suffix('.kicad_sch').read_text(encoding='utf-8-sig'))
    symbols = {s[1]:s for s in kids(first(sch,'lib_symbols'),'symbol')}
    pins = {}
    parts = {}
    for item in kids(sch,'symbol'):
        props = {p[1]:p[2] for p in kids(item,'property')}
        ref = props.get('Reference','')
        if ref.startswith(('U','Q','L')):
            parts[ref] = props.get('Value')
        if ref==spec['ref']:
            for unit in kids(symbols[value(item,'lib_id')],'symbol'):
                for pin in kids(unit,'pin'):
                    pins[value(pin,'number')] = value(pin,'name')
    require(parts[spec['ref']]==spec['value'],'wrong controller')
    board = load(path)
    by_ref = {fp.ref:fp for fp in board.footprints}
    for ref,mpn in parts.items():
        require(by_ref[ref].value==mpn,'assembly differs from schematic '+ref)
    padmap = {pad.number:pad.net for pad in by_ref[spec['ref']].pads}
    nets = {padmap[num] for num,fn in pins.items() if fn in spec['pins'] and num in padmap and padmap[num]}
    require(len(nets)==len(spec['pins']),'missing or shorted outputs')
    if spec['family'] in ('buck','boost'):
        require(any(pad.net in nets for ref,f in by_ref.items() if ref.startswith('L')
                    for pad in f.pads),'controller has no winding on switch node')
    return nets,parts


def recognize(path,spec,parts):
    from haslam.circuit import brief, values
    from haslam.excite.beliefs import lookup
    kinds = {p['ref']:p.get('subtype') for p in brief.build(load(path))['parts'].values()
             if p['ref'].startswith('U')}
    require(kinds==spec['roles'],f'unexpected component roles {kinds}')
    for ref,value_ in parts.items():
        if not (ref.startswith('L') and values.inductance(value_) is not None):
            require(lookup(value_),'missing component data '+ref+' '+value_)
    return kinds


def replay(folder,key):
    spec = CASES[key]
    path = files(folder,key)
    nets,parts = reference(path,spec)
    roles = recognize(path,spec,parts)
    with ExitStack() as stack:
        calls = {label:stack.enter_context(patch.object(module,fn,wraps=getattr(module,fn)))
                 for label,module,fn in [('dc',evaluate,'_dc_harms'),('thermal',heat,'evaluate'),
                    ('loops',hotloop,'cell_rows'),('electric',capacitive,'couplings'),('ripple',ripple,'loss')]}
        ev = evaluate.evaluate(str(path),pitch=.42,cell_pitch=.21,nsub=2,n_corners=2,
                               fills=copper(path),log=lambda *_:None)
        counts = {name:spy.call_count for name,spy in calls.items()}
        srcs = calls['loops'].call_args.args[4] if counts['loops'] else []
        active = [s for s in srcs if s.kind=='cell']
    require(counts['dc'] and counts['thermal'],'missing base solve')
    require(len(active)==len(nets)==len(ev['cells']),'missing or extra commutation cells')
    if nets:
        sealed = spec['family']=='sealed buck'
        expected = 'half_bridge' if spec['family']=='bridge' else spec['family'].split()[-1]
        require(all(s.meta['cls']==expected for s in active),'topology')
        require({s.meta['bus' if sealed else 'sw'] for s in active}==nets,'wrong switch nets')
        require(all(row.get('external_port',False)==sealed for row in ev['cells']),'port boundary')
        require(counts['electric'] or sealed,'switch capacitance')
        if expected in ('buck','boost') and not sealed:
            require(counts['ripple']==7,'ripple corners')
    require(verified(ev) and ev['total']['complete'],str(ev['capabilities']['missing']))
    use = [dict(subject=x['subject'],parameter=x['name'],typ=x['typ'])
           for x in ev['ledger'] if x['source']=='part_table']
    require(use,'no component data reached the ledger')
    # Independent device-level checks. Count each physical conducting path.
    for s in active:
        if spec['family']=='sealed buck':
            continue
        parameter = 'R_path_ohm' if spec['family']=='bridge' else 'R_on_ohm'
        require(any(x['subject']==s.name.removeprefix('cell:') and x['parameter']==parameter for x in use),
                'missing switch resistance '+s.name)
        require(ev['part_power_W'].get(spec['ref'],0)>0,'no heat from controller')
    for ref in spec.get('bias',[]):
        require(any(x['subject'].startswith('dc:'+ref+'@') and x['parameter']=='I_A'
                    for x in use),'no catalog supply current '+ref)
    for axis in ('loss.copper','temp.junction'):
        require(not verified(dict(ev,observations=[o for o in ev['observations'] if o['id']!=axis])),
                'dropped '+axis)
    for cell in ev['cells']:
        require(not verified(dict(ev,cells=[r for r in ev['cells'] if r is not cell])),'lost loop')
    for model in use:
        if model['subject'].startswith('dc:'):
            model['subject'],model['rail'] = model['subject'].split('@',1)
    return dict(calls=counts,roles=roles,models=use,outputs=sorted(nets),cells=[r['source'] for r in ev['cells']],
                parts=parts,devices_W={k:v for k,v in ev['part_power_W'].items() if k in parts},
                winding=[s for s in ev['assumptions'] if 'winding' in s],
                uncertain=len(ev['questions']),complete=True)


if __name__=='__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True,parents=True)
    if '--recognize' in sys.argv:
        for key,spec in CASES.items():
            path = files(folder,key)
            print(key,recognize(path,spec,reference(path,spec)[1]))
    elif '--fetch' in sys.argv:
        for key in CASES:
            files(folder,key,True)
    else:
        for key in sys.argv[2:] or CASES:
            record = replay(folder,key)
            (folder/(key+'.result')).write_text(json.dumps(record,indent=2,allow_nan=False)+'\n')
            print(key,record['calls'],flush=True)
