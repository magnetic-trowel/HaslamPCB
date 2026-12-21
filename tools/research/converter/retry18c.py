# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Bounded independent replacements, preserving failures and timing in the ledger."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from time import sleep
import sys
import buck18c as buck
import power18c as fly
from kit13 import read,save
from study16d import timed
from pareto10 import prune


def recover(base,workers):
    config = read(base/'input.json')
    original = read(base/'summary.json')
    if 'initial_failures' in original:
        return
    ledger = read(base/'ledger.json')
    save(base/'first-pass.json',original)
    small = 'spec' in config
    attempts = {}
    for k,x in ledger.items():
        if 'reason' in x:
            attempts[k] = [x['reason']]
    def work():
        with ProcessPoolExecutor(workers) as pool:
            for round_id in (1,2):
                tasks = {}
                for key in attempts:
                    if 'reason' not in ledger[key]:
                        continue
                    i = int(key[3:] if small else key[1:])
                    seed = config['seed']+i+1000003*round_id
                    path = base/f'{key}.kicad_pcb'
                    if small:
                        part = next(p for p in (buck.ADI,buck.TI) if key.startswith(p[:3]))
                        tasks[key] = (path,seed,config['spec'],part,None)
                    else:
                        opts = config['options']
                        choice = list(opts)[(i+round_id)%len(opts)]
                        tasks[key] = (path,seed,config['job'],choice,opts[choice],None)
                for k,b in zip(tasks,pool.map(buck.work if small else fly.work,tasks.values()),strict=True):
                    ledger[k] = dict(b,retry=round_id)
                    if 'reason' in b:
                        attempts[k].append(b['reason'])
    _,clock = timed(work)
    report = dict(original,initial_failures=original['failures'],recovery=clock,retry_reasons=attempts,
                  failures=Counter(v['reason'] for v in ledger.values() if 'reason' in v))
    scores = {}
    if small:
        for part in report['models']:
            vals = {k:[x['metrics'][a] for a in buck.AXES_C] for k,x in ledger.items() if x.get('part')==part}
            matched = {k:v for k,v in vals.items() if part in config['decision']['candidates']
                       and ledger[k]['metrics']['margin_V']>=0}
            scores.update(matched)
            report['models'][part] = dict(routed=len(vals),eligible=len(matched),
                front=sorted(prune(matched),key=lambda k:matched[k]),diagnostic=min(vals,key=vals.get) if vals else None)
    else:
        scores = {k+':'+i:[y['metrics'][a] for a in fly.OBJECTIVES] for k,x in ledger.items()
                    for i,y in x.get('alternatives',{}).items() if 'metrics' in y}
        report['assignments'] = len(scores)
        report['rejected'] = Counter(y['reason'] for x in ledger.values()
                    for y in x.get('alternatives',{}).values() if 'reason' in y)
    report['front'] = sorted(prune(scores),key=lambda k:scores[k])
    save(base/'ledger.json',ledger)
    save(base/'summary.json',report)
    print(base.name,len(scores),len(report['front']),report['failures'],clock,flush=True,file=sys.stderr)


if __name__=='__main__':
    from audit18c import study
    root,workers = Path(sys.argv[1]),int(sys.argv[2])
    for name in sys.argv[3:]:
        while not (root/name/'clock.json').exists():
            sleep(2)
        recover(root/name,workers)
        study(root,name,workers)
