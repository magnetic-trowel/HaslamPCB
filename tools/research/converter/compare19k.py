# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Recompute paired statistics from the portable evidence, independently of the search."""
import json
import sys
from pathlib import Path
import numpy as np


def compare(rows,periodic=False,offset=48120):
    pairs=[p for p in rows if all(r['valid'] and 'spectrum' in r and 'fine' in r for r in p)
           and (not periodic or (p[0]['seed']-offset)%13==0)]
    def objectives(r):
        modes=r['spectrum']['modes']
        return [r['fine']['watts'],r['fine']['rise'],1000*r['fine']['mutual'],
                np.mean(r['spectrum']['ground']),sum(m['ac_w'] for m in modes),
                max(m['pickup_uv'] for m in modes)]
    data=np.array([[objectives(r) for r in p] for p in pairs])
    delta=data[:,0]-data[:,1]
    def pareto(x):
        d=x[:,0]-x[:,1]
        return np.c_[~((d>=0).all(1)&(d>0).any(1)),~((d<=0).all(1)&(d<0).any(1))]
    coarse=np.array([[[r['verified'][k] for k in ('watts','rise','mutual')] for r in p] for p in pairs])
    raw=pareto(coarse)
    refined=pareto(data[:,:,:3])
    extended=pareto(data)
    pickup=pareto(data[:,:,[0,1,5]])
    return dict(hosts=len(data),axes=['forward_W','rise_K','mutual_pH','ground_W','ac_W','max_pickup_uV'],
                median=np.median(data,axis=0).tolist(),means=data.mean(axis=0).tolist(),
                k_wins=(delta>0).sum(0).tolist(),pickup_direction=int(sum(delta[:,2]*delta[:,5]>0)),
                retained={name:[int((raw&truth).sum()),int(truth.sum())] for name,truth in
                          [('fine',refined),('extended',extended),('pickup',pickup)]})


if __name__=='__main__':
    folder=Path(sys.argv[1])
    data=json.loads((folder/'results.json').read_text())
    result=dict(shortlist=compare(data['rows']),periodic=compare(data['rows'],True))
    (folder/'comparison.json').write_text(json.dumps(result,indent=2))
    print(result)
