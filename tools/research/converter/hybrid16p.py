# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M16o.3. Joint physical coverage, selective edits and electrical completion."""
from collections import Counter
from math import isqrt
from pareto10 import prune
from joint16 import digest,vector
from scheduler16o import Scheduler,action_rates


class Hybrid(Scheduler):
    prototype = False

    def __init__(self,*args):
        super().__init__(*args)
        # Cover each interface family at the low sheet resistance end first.
        stacks = sorted(self.stacks,key=('heavy','standard','thin').index)
        pours = (True,False) if self.pours=='auto' else (self.pours=='on',)
        self.cells = [(g,stack,pours[(j+k)%len(pours)]) for j in range(len(pours))
                      for k,stack in enumerate(stacks) for g in range(len(self.groups))]
        self.visits = Counter()
        self.family_id = {digest(m):i for i,group in enumerate(self.groups) for m in group}
        self.last_start = 0

    def coverage(self,records,layouts,active):
        covered = {(self.family_id[digest(r['model'])],layouts[r['layout']]['stack'],
                    layouts[r['layout']]['pour']) for r in records.values() if r['status']=='verified'}
        waiting = {tuple(x['decision']['cell']) for x in active if 'cell' in x['decision']}
        # Retry failed launches once with a different placement and configuration.
        missing = [c for c in self.cells[:2*len(self.groups)] if c not in covered
                   and c not in waiting and self.visits[c]<2]
        cells = missing or [c for c in self.cells if c not in waiting] or self.cells
        self.next_cell = min(cells,key=lambda c:(self.visits[c],c in covered))
        return bool(missing)

    def start(self,index,protected):
        turn,i = divmod(self.starts,len(self.cells))
        cell = self.cells[i] if self.prototype else self.next_cell
        g,stack,pour = cell
        self.visits[cell] += 1
        family = self.groups[g]
        count = self.visits[g]
        self.visits[g] += 1
        self.starts += 1
        axis = ('loss_W','ripple_V','headroom_A')[count%3]
        def key(m):
            k = digest(m)
            p = self.summary[k]
            return (self.visits[k],vector(p,[axis])[0] if p else float('inf'))
        m = min(family,key=key)
        k = digest(m)
        self.visits[k] += 1
        graded = (count+turn)%2==0 if self.prototype else (count+self.visits[cell]-1)%2==0
        hint = dict(self.pilots[k]['intent'],graded=graded,early=graded,
                    reserve_width=graded,quiet=True)
        width = max(self.widths) if graded else self.widths[(index+self.seed)%len(self.widths)]
        job = (f'g{index:05}',m,hint,self.seed+101*index,None,stack,width,pour)
        return job,'graded' if graded else 'fresh',None,protected

    def parent(self,records,layouts,front,completed,active):
        busy = {x['parent'] for x in active}
        trials = Counter()
        stalled = Counter()
        for job in completed:
            if job['decision']['action']!='edit':
                continue
            parent = job['decision']['parent_key']
            trials[parent] += 1
            child = job['name']+'-'+job['model'][:12]
            if child not in front:
                stalled[parent] += 1
        values = {k:vector(records[k]['metrics'],self.axes) for k in front}
        if not values:
            return
        best = tuple(map(min,zip(*values.values())))
        def quality(k):
            v = values[k]
            wins = sum(a==b for a,b in zip(v,best))
            dominated = sum(all(x<=y for x,y in zip(row,v)) and row!=v for row in values.values())
            return (dominated,stalled[k],trials[k],-wins,v,k)
        choices = [k for k in front if records[k]['layout'] not in busy and
                   stalled[k]<=trials[k]-stalled[k]]
        if choices:
            return min(choices,key=quality)

    def select(self,records,layouts,bank,completed,active,attempted,warm,full,reserve):
        front = set(bank['front'])
        if not self.prototype:
            front = set(prune({k:vector(records[k]['metrics'],self.axes) for k in sorted(front)}))
        cover = self.starts<len(self.groups)*2 if self.prototype else self.coverage(records,layouts,active)
        step = len(completed)+len(active)
        parent = self.parent(records,layouts,front,completed,active)
        cross = self.assignment(records,layouts,front,{x['name'] for x in active},attempted,warm)
        rates = action_rates(completed,active,front)
        choices = ['start']
        if parent:
            choices.append('edit')
        if cross:
            choices.append('assign')
        if cross and (full or reserve):
            action,reason = 'assign','completion'
        elif cover:
            action,reason = 'start','cover'
        elif not self.prototype and step-self.last_start>isqrt(step):
            action,reason = 'start','restart'
        else:
            action,reason = max(choices,key=rates.get),'cost'
        info = dict(action=action,reason=reason,rates=rates,available=choices)
        if action=='start' and not self.prototype:
            info['cell'] = self.next_cell
            self.last_start = step
        if action=='edit':
            info['parent_key'] = parent
        return (cross if action=='assign' else None),info
