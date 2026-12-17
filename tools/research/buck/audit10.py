# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exhaustive M10 validation. No selection step reads reference data."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import json
from evolve10 import digest,score,Choice,write,STAGES



def population(out,partial=False):
    config = json.loads((out/'run.json').read_text())
    result = []
    hashes = set()
    for stage in STAGES:
        for g in range(config['generations']):
            for i in range(config['count']):
                name = f'{stage[0]}{g:02d}-{i:03d}'
                path = out/(name+'.json')
                if partial and not path.exists():
                    continue
                item = json.loads(path.read_text())
                d = Choice(**item['choice'])
                if d.stage!=stage or item['generation']!=g or item['id']!=name or len(item['rows'])!=2:
                    raise ValueError('invalid family')
                for j,r in enumerate(item['rows']):
                    board = out/(r['id']+'.kicad_pcb')
                    if r['id']!=name+'-'+str(j) or digest(board)!=r['sha256'] or r['sha256'] in hashes:
                        raise ValueError('duplicate or changed board '+r['id'])
                    hashes.add(r['sha256'])
                result.append(item)
    return result


def audit_one(out,d,row):
    board = out/(row['id']+'.kicad_pcb')
    target = board.with_suffix('.audit')
    if digest(board)!=row['sha256']:
        raise ValueError('changed input')
    if not target.exists() or 'error' in json.loads(target.read_text()):
        try:
            result = score(board,d,False)
        except (MemoryError,RuntimeError,ArithmeticError,ValueError) as exc:
            result = dict(error=type(exc).__name__+' '+str(exc)[:100])
        if digest(board)!=row['sha256']:
            raise ValueError('changed during reference')
        write(target,dict(result,sha256=row['sha256']))
    a = json.loads(target.read_text())
    if a['sha256']!=row['sha256']:
        raise ValueError('stale reference')
    return a.get('error')


def shortlist(row):
    v = row['screen']
    return v['filtered_V']<=.018 and v['peak_A']<=2.45


def guarded(rows):
    """Empirical post-study guard for unconstrained four-axis comparisons."""
    def certain(a,b):
        x,y = a['screen'],b['screen']
        return (a['length_mm']<=b['length_mm'] and a['vias']<=b['vias'] and
                x['loss_W']*1.025 < y['loss_W']*.975 and
                x['filtered_V']*1.05 < y['filtered_V']*.95)
    return {r['id'] for r in rows if not any(certain(q,r) for q in rows)}


def audit(out,workers=3,partial=False,after=-1,selected=False):
    items = population(out,partial)
    keep = set()
    if selected=='guard':
        for stage in STAGES:
            keep.update(guarded([r for item in items if item['choice']['stage']==stage
                                 for r in item['rows']]))
    with ProcessPoolExecutor(workers) as pool:
        jobs = {pool.submit(audit_one,out,Choice(**item['choice']),r):r['id']
                for item in reversed(items) if item['generation']>after for r in item['rows']
                if not selected or (r['id'] in keep if selected=='guard' else shortlist(r))}
        for n,f in enumerate(as_completed(jobs),1):
            error = f.result()
            if n%10==0 or error:
                print(n,jobs[f],error,flush=True)


if __name__=='__main__':
    import sys
    audit(Path(sys.argv[1]),int(sys.argv[2]),'--partial' in sys.argv,0 if '--children' in sys.argv else -1,
          'guard' if '--guard' in sys.argv else '--shortlist' in sys.argv)
