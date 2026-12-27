# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Decompose starting-layout fallbacks and paired screening errors."""
import json
import sys
from pathlib import Path
import numpy as np


def describe(pairs):
    ok=[p for p in pairs if all(a['valid'] for a in p)]
    stats={}
    for group,sub in [('matched',ok),('both_new',[p for p in ok if all(a['pick'] for a in p)]),
                      ('both_new_clear',[p for p in ok if p[1]['clear'] and all(a['pick'] for a in p)])]:
        if not sub:
            continue
        axis=('watts','rise','mutual','peak')
        measured=np.array([[[a['verified'][k] for k in axis] for a in p] for p in sub])
        delta=measured[:,0]-measured[:,1]
        # Two-method front independently calculated by strict paired dominance.
        def front(d):
            return np.c_[~((d>=0).all(1)&(d>0).any(1)),~((d<=0).all(1)&(d<0).any(1))]
        predicted=np.array([[a['prediction'] for a in p] for p in sub])
        truth=front(delta[:,:3])
        forecast=front(predicted[:,0]-predicted[:,1])
        stats[group]=dict(n=len(sub),axes=axis,means=measured.mean(0).tolist(),
            medians=np.median(measured,axis=0).tolist(),wins=(delta>1e-10).sum(0).tolist(),
            savings=(1-measured[:,1].mean(0)/measured[:,0].mean(0)).tolist(),
            loss_error=np.median(abs(predicted[:,:,0]/measured[:,:,0]-1),axis=0).tolist(),
            retained=[int((truth&forecast).sum()),int(truth.sum())])
    for j,name in enumerate('kl'):
        rows=[p[j] for p in pairs]
        tried=[m for a in rows for m in a['moves']]
        local=[m for m in tried if 'target' in m and 'routing' in m]
        fresh=[m for m in tried if 'target' not in m and 'routing' in m]
        late=sum(not a['pick'] and any(m.get('late') for m in a['moves']) for a in rows)
        stats[name]=dict(fallback=sum(not a['pick'] for a in rows),late=late,
                         routing_fresh=np.median([m['routing'] for m in fresh]),
                         cpu_used=np.mean([sum(m['cpu'] for m in a['moves'] if not m.get('late')) for a in rows]))
        if local:
            stats[name].update(local=len(local),routing_local=np.median([m['routing'] for m in local]),
                reused=sum(m['reused'] for m in local)/sum(m['paths'] for m in local),
                winners=sum(any(m.get('id')==a['pick'] and 'target' in m for m in a['moves']) for a in rows))
    return stats


if __name__=='__main__':
    folder=Path(sys.argv[1])
    data=json.loads((folder/'results.json').read_text())
    stats=describe(data['rows'])
    assert stats['matched']['retained']==[data['summary']['all'][k] for k in ('screen','front')]
    (folder/'paired.json').write_text(json.dumps(stats,indent=2))
    print(stats)
