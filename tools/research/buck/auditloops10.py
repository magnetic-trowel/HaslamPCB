# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify automatic loops against a separate dense solve and exact dominance."""
import csv
import json
from pathlib import Path
import numpy as np
from audit8c import skyline
from pareto10 import prune,shortlist
from loops10 import KINDS,field,digest,write,sample


def metrics(row,key):
    z = row[key]
    # One ampere RMS per loop. Compare worst self terms and mutual magnitudes.
    r = np.array(z['real'])[2]
    l = np.array(z['imag'])[2]/(2*np.pi*1e7)
    return [float(np.diag(r).max()),float(np.diag(l).max()),
            float(abs(l-np.diag(np.diag(l))).max()),row['area']]


def error(row,a,b):
    def matrix(key):
        return np.array(row[key]['real'])+1j*np.array(row[key]['imag'])
    x,y = matrix(a),matrix(b)
    return float(max(np.linalg.norm(x-y,axis=(1,2))/np.linalg.norm(y,axis=(1,2))))


def read(out,count):
    rows = {}
    for kind in KINDS:
        for i in range(count):
            pair = json.loads((out/f'{kind}-{i:02d}.json').read_text())
            if len(pair)!=2:
                raise ValueError('missing sibling')
            for side,r in enumerate(pair):
                k = f'{kind}-{i:02d}-{side}'
                if r['id']!=k or 'error' in r or digest(out/(k+'.kicad_pcb'))!=r['sha']:
                    raise ValueError('invalid or missing board '+k)
                rows[k] = r
    return rows


def report(out,count,dense=False,matched=False):
    rows = read(out,count)
    coarse = {k:r['screen'] for k,r in rows.items()}
    dense = dense or matched
    target = 'dense' if dense else 'full'
    if dense:
        for k,r in rows.items():
            data = json.loads((out/(k+'.1.ref')).read_text())
            if data['sha']!=r['sha']:
                raise ValueError('stale mesh audit')
            r[target] = data
            if matched:
                screen = json.loads((out/(k+'.1.fast')).read_text())
                if screen['sha']!=r['sha']:
                    raise ValueError('stale screen')
                r['screen'] = screen
    summary = {}
    coarse_keep = set()
    coarse_refine = set()
    for kind in KINDS:
        group = [k for k in rows if k.startswith(kind+'-')]
        original = {k:metrics(dict(rows[k],original=coarse[k]),'original') for k in group}
        coarse_keep.update(prune(original))
        coarse_refine.update(shortlist(original,2))
        x,y = [{k:metrics(rows[k],method) for k in group} for method in ('screen',target)]
        kept,actual = prune(x),skyline(y)
        if kept!=skyline(x):
            raise ValueError('pruning error')
        signs = []
        for j in range(3):
            def delta(data):
                return np.diff(np.array(list(data.values()))[:,j].reshape(-1,2),axis=1)
            a,b = delta(x),delta(y)
            signs.append([int(np.sum(a*b>0)),int(np.sum(b!=0))])
        chosen = shortlist(x,2)
        summary[kind] = dict(front=sorted(actual),shared=len(kept&actual),selected=len(kept),
                             refined=len(chosen),recovered=len(actual&chosen),
                             direction=signs,errors=[error(rows[k],'screen',target) for k in group],
                             fine=[error(rows[k],'full','fine') for k in group if 'fine' in rows[k]])
    name = 'matched' if matched else 'dense' if dense else 'loops'
    with (out/(name+'.csv')).open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['id','sha256','plan_s','length_mm','vias','screen_s','full_s','max_relative_Z',
                    'max_self_R_ohm','max_self_L_H','max_mutual_H','area_mm2','front',
                    'coarse_relative_Z','coarse_front','coarse_two_layers'])
        for k,r in rows.items():
            w.writerow([k,r['sha'],r['plan_s'],r['length'],r['vias'],r['screen']['seconds'],
                        r[target]['seconds'],error(r,'screen',target),*metrics(r,target),
                        k in summary[k.split('-')[0]]['front'],error(dict(r,original=coarse[k]),'original',target),
                        k in coarse_keep,k in coarse_refine])
    write(out/(name+'.json'),summary)
    return summary


if __name__=='__main__':
    import sys
    report(Path(sys.argv[1]),int(sys.argv[2]),'--dense' in sys.argv or '--matched' in sys.argv,
           '--matched' in sys.argv)
