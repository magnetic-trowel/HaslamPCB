# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild the finalists with a different mesh and challenge each field retry."""
from itertools import combinations
from pathlib import Path
import sys

from compare16e import source,ARMS
from joint16 import read,save,file_hash,require,simulate,diagnostics,extract
from audit15 import vector
from audit14b import brute
from recover16e import retry


def challenge(folder,k,reason):
    path = folder/(k+'.kicad_pcb')
    stored = read(folder/(k+'.json'))
    model = stored['model']
    require(file_hash(path)==read(folder/(k+'.cold'))['sha'],'changed board')
    if reason:
        f = retry(path,model,reason,control=True)
    else:
        f = extract(path,model,True,span=1.35,repair_seams=True,grant=6<<30)
    require(f['modes']==f['cycles'],'reduced field')
    rows = simulate(model,f,[1.,1.25],True,retry_transition=True)
    return dict(values=vector(rows),flags=diagnostics(model,rows,refinement=2)['flags'],
                faces=f['faces'],pitch=f.get('retry',{}).get('pitch',1.35))


def run(old,root,rail):
    folder = root/('portfolio-'+rail)
    result = read(folder/'joint.json')
    ledger = read(folder/'ledger.json')
    jobs = {k:(folder,k,(ledger[r['layout']].get('retry') or {}).get('reason'))
            for k,r in result['records'].items() if k in result['front'] or ledger[r['layout']].get('retry')}
    prior = []
    for a in ARMS:
        d = source(old,a,rail)
        k = read(d/'joint.json')['front'][0]
        prior.append((read(d/(k+'.cold'))['values'],a,k,d))
    _,arm,key,d = min(prior)
    jobs[arm+'-'+key] = d,key,None
    if (root/'frontier.json').exists():
        for r in read(root/'frontier.json')['choices']:
            if r['rail']==rail and r['arm']!='portfolio':
                jobs[r['arm']+'-'+r['id']] = source(old,r['arm'],rail),r['id'],None
    rows = {}
    for name,(d,k,reason) in jobs.items():
        ref = read(d/(k+'.cold'))
        row = rows[name] = dict(original=ref.get('values'),flags=ref.get('flags'),retry=reason)
        try:
            row['control'] = challenge(d,k,reason)
        except (ArithmeticError,ValueError,MemoryError) as e:
            row['failure'] = str(e)
        print(name,row,flush=True)
    def valid(r):
        return r.get('values') and not r['flags']
    original = {k:r['original'] for k,r in rows.items() if r['original'] and not r['flags']
                and valid(r.get('control',{}))}
    alternate = {k:rows[k]['control']['values'] for k in original}
    changed = [(a,b,j) for a,b in combinations(original,2) for j in range(4)
               if (original[a][j]-original[b][j])*(alternate[a][j]-alternate[b][j])<=0
               and (original[a][j]!=original[b][j] or alternate[a][j]!=alternate[b][j])]
    save(root/('mesh-'+rail+'.json'),dict(rows=rows,changed=changed,
         initial=sorted(brute(original,4)),refined=sorted(brute(alternate,4))))


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
