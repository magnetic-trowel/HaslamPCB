# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Retain alternatives under model ambiguity. Rank by worst stressed duty loss."""
from collections import Counter
from review18e import snapshot,check
from pareto10 import prune
from layout14 import file_hash
from catalog13 import require


def select(base,boards,items,s,axes):
    vectors,held,seen = {},{},{}
    small = not s['isolated']
    extra = ['event_only_W','wake_only_W'] if small else []
    for key,x in items.items():
        k = key.split('|')[0]
        b = boards[k]
        if k not in seen:
            path = base/b['board']
            require(file_hash(path)==b['layout']['sha'],'copper changed')
            seen[k] = snapshot(path)
        check(seen[k],x['part'],x['design'],s['vout_V'])
        m = x['metrics']
        if small and m['trip_margin_A']<0:
            held[key] = 'peak unreachable on first pulse'
            continue
        vectors[key] = [m[a] for a in [*axes,*extra] if a!='stress_loss_W']
        vectors[key].insert(0,m['stress_loss_W'])
    front = sorted(prune(vectors),key=lambda k:(vectors[k],k))
    leaders = {}
    for k in sorted(vectors,key=lambda k:(vectors[k],k)):
        leaders.setdefault(items[k]['group'],k)
    return dict(front=front,leaders=leaders,checked_boards=len(seen),eligible=len(vectors),
                held=held,reasons=Counter(held.values()),release=False)
