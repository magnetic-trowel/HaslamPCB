#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json,glob,statistics as st
from collections import Counter
print('== 7'); R=[]; b7={}
for f in sorted(glob.glob('out7/*.json')):
    r=json.load(open(f))
    if r.get('err'): print('ERR',r['board'],{k:v[-150:] for k,v in r['err'].items()})
    for a,v in r['arms'].items():
        for x in v: R.append((r['board'],a,x))
C={b:d for b,d in map(json.loads,open('c110.jsonl'))}
cap=lambda b,p:any(p in str(z) for z in C[b].get('filters',[]))
for a in('human','route','jf'):
    X=[x for x in R if x[1]==a]; B={}
    for b,_,x in X: B[b]=max(B.get(b,0),x['ratio30'])
    s=sorted(x['ratio30'] for _,_,x in X); cm=sorted(x['Cm_pF'] for _,_,x in X)
    print(a,'parts',len(X),Counter(x['k'] for _,_,x in X),'boards',len(B),'ratio>=1 parts',sum(v>=1 for v in s),'boards',sum(v>=1 for v in B.values()),'>=0.1 boards',sum(v>=.1 for v in B.values()),'median ratio %.4f max %.3f'%(st.median(s),s[-1]),'Cm med %.3f p90 %.3f max %.3f'%(st.median(cm),cm[int(.9*len(cm))],cm[-1]))
    for b,_,x in sorted(X,key=lambda z:-z[2]['ratio30'])[:7]: print('    ',b[:36],x['part'],x['val'],x['k'],x['z'],'Cm %.3f ratio %.3f'%(x['Cm_pF'],x['ratio30']),'cell',x['cell'],'conn',x['conn'],'strict filter',cap(b,x['part']))
P={}
for b,a,x in R: P.setdefault((b,x['part']),{})[a]=x['Cm_pF']
for a in('jf','route'):
    q=[(v[a]/v['human']) for v in P.values() if a in v and v.get('human',0)>1e-4]; print(a,'Cm ours/human median',round(st.median(q),2),'n',len(q),'higher',sum(z>1 for z in q))
print('negative Cm',sum(x['Cm_pF']<0 for *_,x in R)); print('strict filters',[(b,d['filters'][:2]) for b,d in C.items() if d.get('filters')][:6]); print('no-part boards',36-len({b for b,*_ in R}), 'default 600 ohm',sum(x['k']=='R' and x['z']==600 for _,a,x in R if a=='human'))
print('== 8'); R=[]
for f in sorted(glob.glob('out8b/*.json')):
    r=json.load(open(f))
    if r.get('err'): print('ERR',r['board'],{k:v[-200:] for k,v in r['err'].items()})
    for a,v in r['arms'].items():
        if not v: print('empty arm',r['board'],a)
        R+=[(r['board'],a,x) for x in v]
for a in('human','route','jf'):
    X=[x for x in R if x[1]==a]; Y=[x for x in X if x[2]['rings']]
    print(a,'inductors',len(X),'boards',len({x[0] for x in X}),'with rings',len(Y),'boards',len({x[0] for x in Y}),'null ring_share with rings',sum(y[2]['ring_share'] is None for y in Y),'ring>=1%% %d'%sum((y[2]['ring_share'] or 0)>=.01 for y in Y),'whole share median %.4f max %.3f, >=1%% on %d'%(st.median(x[2]['share'] for x in X),max(x[2]['share'] for x in X),sum(x[2]['share']>=.01 for x in X)))
    for b,_,x in sorted(Y,key=lambda z:-(z[2]['ring_share'] or 0))[:8]: print('    ',b[:34],x['L'],x['val'],'V%.1f I%.1f f%.0fk L%.2f dI%.2f'%(x['V'],x['I'],x['f']/1e3,x['L_uH'],x['dI']),x['body'],'ring %.2f mW share %.4f (min side below)'%(x['ring_mW'],x['ring_share']),'all copper %.1f mW %.3f stage %.0f'%(x['P_mW'],x['share'],x['stage_mW']),x['rings'][:3])
    print('   most negative',min([y[2]['ring_share'] for y in Y] or [0]))
