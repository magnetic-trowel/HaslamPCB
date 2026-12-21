# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""One suggested design and optional reviewed alternatives for the 1.80 V power domain."""
from pathlib import Path
from contextlib import redirect_stdout
import sys
from audit18f import run as audit,resolve,export
from search18f import read,save,run as search,timed,rank,require
from kit13 import digest
from model18f import electrical,profile
from board15 import file_hash


def choices(out,selection=1):
    a = read(out/'audit.json')
    cfg = read(out/'input.json')
    ledger = read(out/'ledger.json')
    front = rank(ledger)
    require(front==a['front'],'stale ranking')
    keys = ([k+'|'+tag for k,b in ledger.items() for tag in b.get('choices',{})]
            if selection=='all' else front if selection=='front' else front[:selection])
    results = []
    dest = out/'alternatives'
    dest.mkdir(exist_ok=True)
    mean = sum(r['fraction']*(r['mA']*.0018 if 'mA' in r else r['W']) for r in cfg['raw']['loads'])
    for key in keys:
        b,x = resolve(ledger,key)
        path = dest/(digest(key)[:16]+'.kicad_pcb')
        p = export(out,path,b,x['design'])
        m = x['metrics']
        results.append(dict(id=key,board=path.relative_to(out).as_posix(),sha=file_hash(path),
            bom={k:v['value'] for k,v in p.items()},metrics=m,efficiency=mean/(mean+m['loss_W']),
            histogram_efficiency=mean/(mean+m['battery_W']),
            spice_intervals=any(c['key']==key for c in a['checks'])))
    return dict(status='research',release=False,choices=results,front=len(front),held=cfg['held'],
        electrical_only=electrical(profile(cfg['raw'])),source=cfg['raw'].get('battery','Uniform voltage sensitivity, Simpson weights, zero source resistance'),
        scope='25 C typical curves clipped at measured endpoints. Nominal capacitor values. '
              'Check bias, startup, supply limits, vendor models and routing before fabrication. '
              'SPICE interval checks exclude packet energy and internal control.')


def run(raw,out,count,workers,seed):
    with redirect_stdout(sys.stderr):
        _,clock = timed(lambda:search(raw,out,count,workers,seed))
        save(out/'clock.json',clock)
        audit(out,workers)
    save(out/'preset-profile.json',raw)
    return choices(out)
