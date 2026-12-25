#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Do opens fall with via spots for the same connection at equal local density? Mantel-Haenszel, repositories drawn with replacement.
usage: open_links_density.py ROWS_DIR CORPUS [label]"""
import glob
import sys

import numpy as np
import open_links as o
lab=sys.argv[3] if len(sys.argv)>3 else 'end'
B=[o.Board(p,sys.argv[2],lab) for p in sorted(glob.glob(sys.argv[1]+'/*.json.gz'))]
rp=[b.repo for b in B]; u,ix=np.unique(rp,return_inverse=True)
def q(v,n): return np.searchsorted(np.quantile(v,np.arange(1,n)/n),v)
def mh(strat,ex,sel=lambda b:True):
    out=[]
    for b in B:
        m=~b.zone & sel(b); y,e=b.y[m],ex(b)[m]
        S=np.c_[tuple(f(b)[m] for f in strat)] if strat else np.zeros((m.sum(),1))
        _,s=np.unique(S,axis=0,return_inverse=True); s=s.ravel(); n=np.bincount(s) if len(s) else np.zeros(1)
        c=lambda z:np.bincount(s,z,len(n)).astype(float)
        with np.errstate(all='ignore'):
            a,bb,cc,d=c(y&e),c(~y&e),c(y&~e),c(~y&~e)
            inf=((a+cc)*(bb+d)*(a+bb)*(cc+d)>0)
            out.append((np.nansum(a*d/n),np.nansum(bb*cc/n),(a+cc)[inf].sum()))
    O=np.array(out); A,C=np.bincount(ix,O[:,0]),np.bincount(ix,O[:,1])
    d=np.random.default_rng(5).integers(0,len(u),(4000,len(u)))
    with np.errstate(all='ignore'): lo,hi=np.nanpercentile(A[d].sum(1)/C[d].sum(1),[2.5,97.5])
    return f"OR {O[:,0].sum()/O[:,1].sum():.2f} [{lo:.2f}, {hi:.2f}]  opens in informative strata {int(O[:,2].sum())} on {(O[:,2]>0).sum()} boards"
conn=lambda b:np.unique(b.key,return_inverse=True)[1]
dn=lambda k:lambda b:q(b.raw['dens'],k)
ln=lambda k:lambda b:q(b.raw['len'],k)
ch=lambda b:q(b.raw['chan'],5)
low=lambda b:b.raw['vias']<4
print('low share',np.mean(np.concatenate([low(b)[~b.zone] for b in B])))
for t,s in (('raw',[]),('connection',[conn]),('connection x density decile (R2)',[conn,dn(10)]),('connection x density 20',[conn,dn(20)]),
            ('connection x density 10 x length 5',[conn,dn(10),ln(5)]),('density 10 x length 10',[dn(10),ln(10)]),('connection x density 10 x gap to parts 5',[conn,dn(10),ch])):
    print(f'{t:45s}',mh(s,low))
print('reverse: density above median, by connection x via spots:',mh([conn,lambda b:np.digitize(b.raw['vias'],[1,4,8,16,32,48])],lambda b:q(b.raw['dens'],2)==1))
print('density above median, by connection              :',mh([conn],lambda b:q(b.raw['dens'],2)==1))
for h in (8,16): print(f'< {h} spots, connection x density decile',mh([conn,dn(10)],lambda b:b.raw['vias']<h))
