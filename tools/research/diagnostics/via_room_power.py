#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Could a routed A/B see the opens via_room.py gives room to? Spread of opens over the stored starts. usage: via_room_power.py ROWS_DIR ROOM_DIR"""
import glob
import gzip
import json
import sys

import numpy as np
un={}
for p in sorted(glob.glob(sys.argv[1] + '/*.gz')):
    d=json.load(gzip.open(p)); un[d['board']]=np.array([q['un'] for q in d['check']],float)
g={}
for p in glob.glob(sys.argv[2] + '/*.json'):
    d=json.load(open(p)); J=[s for s in d['starts'] if 'low' in s]
    if J: g[d['board']]=sum(x['open'] for s in J for x in s['low'] if x['fail'] is None and x['v1']>=x['v0']+4)/len(J)
for name,S in (('boards with opens in 16 starts',[b for b in un if un[b].sum()>0]),('boards with any gained open',[b for b in g if g[b]>0])):
    for n in (4,16):
        se=np.sqrt(sum(2*un[b].var(ddof=1)/n for b in S)); 
        for lab,f in (('OR 3.13',1-1/3.13),('all gained opens close',1.)):
            e=f*sum(g.get(b,0) for b in S)
            print(name,len(S),'starts/arm',n,lab,f'expected fewer opens summed over boards {e:.1f} of {sum(un[b].mean() for b in S):.0f}, SE {se:.1f}, ratio {e/se:.2f}')
