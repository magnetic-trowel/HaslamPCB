# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Allocate a common host budget to coverage, geometry and electrical alternatives."""
from collections import Counter,defaultdict
from math import sqrt
from unified16s import Unified,evidence,served
from module16q import promotion
from joint16 import signature


def gaps(sites,records,layouts,completed,active):
    fits = defaultdict(set)
    for r in records.values():
        if r['status']=='verified':
            b = layouts[r['layout']]
            for i,h in served(b):
                fits[i].add(h)
    tried = Counter()
    busy = set()
    for row in completed+active:
        d = row['decision']
        if 'target' in d:
            key = d['site'],d['target']
            tried[key] += 1
            if row in active:
                busy.add(key)
    choices = []
    for i,s in enumerate(sites):
        for k,h in enumerate(s['cases']):
            if k in fits[i] or (i,k) in busy:
                continue
            y = s['anchors']['J1'][1]
            separation = abs(y-h['sensitive_mm'][0][1]) if h.get('sensitive_mm') else float('inf')
            room = min(separation,max(q[1] for q in h['free_mm'])-y)
            choices.append(((tried[i,k],len(fits[i]),sum(j==i for j,_ in busy),-room,i,k),i,k))
    return sorted(choices),fits


class Adaptive(Unified):
    def select(self,records,layouts,bank,completed,active,attempted,warm,full,reserve):
        self.coverage(records,layouts,active)
        elite,n,rate = evidence(records,layouts,self.axes,completed,active)
        gaps_left,fits = gaps(self.sites,records,layouts,completed,active)
        busy = {x['name'] for x in active}
        parent = self.parent(records,layouts,set(elite),completed,active)
        cross = self.assignment(records,layouts,set(elite),busy,attempted,warm)
        missing = len(gaps_left)/sum(len(s['cases']) for s in self.sites)
        scores = {'start':rate('start')*(1+missing)}
        if parent:
            scores['edit'] = rate('edit')
        if cross:
            scores['assign'] = rate('assign')/(1+missing)
        # Preserve broad initial coverage, then guarantee trials for refinement
        # even when the remaining geometries have repeatedly failed.
        # Estimate the marginal value of an assignment from the component
        # share of total loss. Account for immutable copper and missing hosts.
        if cross:
            x = records[cross[2]]['metrics'] if cross[2] in records else None
            if x:
                scores['assign'] *= max(0.,1-x['copper_W']/x['loss_W'])
        in_flight = Counter(row['decision']['action'] for row in active)
        # Reserve is a warning based on twice the median job time. In a
        # short run it can arrive while a whole interface is still empty.
        # Do not spend that interval repeatedly promoting one warm design.
        isolated = any(not fits[i] for i in range(len(self.sites)))
        exhausted = n['assign']>=sqrt(1+n['start']+n['edit'])
        if full or reserve and cross and not isolated and not (missing and exhausted):
            action = 'assign' if cross else 'start'
        elif isolated and gaps_left or not elite or n['start']<max(len(self.sites),len(self.groups)*2):
            action = 'start'
        elif reserve and gaps_left and exhausted:
            action = 'start'
        elif gaps_left and in_flight['edit'] and n['start']<len(self.sites)*2:
            action = 'start'
        elif parent and n['edit']**2<=n['start']:
            action = 'edit'
        else:
            action = max(scores,key=scores.get)
        info = dict(action=action,reason='opportunity',rates=scores,missing=missing)
        if action=='assign':
            info.update(site=cross[0]['site_id'],pitch=promotion(records,cross[0]['name'],self.axes))
            return cross,info
        if action=='start':
            if gaps_left:
                # Prefer an unblocked first trial on each interface. An empty
                # site must not monopolize later starts after repeated failures.
                trials = Counter(x['decision']['site'] for x in completed+active
                                 if x['decision']['action']=='start')
                _,i,h = min(gaps_left,key=lambda g:(bool(trials[g[1]]),g[0][0],
                            len(fits[g[1]])+sum(row['decision']['site']==g[1] for row in active),
                            g[0][3]+trials[g[1]]/sqrt(1+len(completed)),g[1:]))
                info['target'] = h
            else:
                i = min(range(len(self.sites)),key=lambda i:len(fits[i]))
            info.update(site=i,cell=self.next_cell)
            return None,info
        r = records[parent]
        base = layouts[r['layout']]
        info.update(site=base['site_id'],parent_key=parent)
        donors = sorted(k for k in elite if layouts[records[k]['layout']]['site_id']!=base['site_id']
                        and signature(records[k]['model'])==signature(r['model']))
        copper = r['metrics']['copper_W']/r['metrics']['loss_W']
        # Allocate distinct trials across the three movement scales before
        # rewarding refinements. Topology changes remain optional for protected nets.
        priority = ['rotate','cluster','rewire','paths','descent','joint']
        first = next((op for op in priority if not n[op]),None)
        def value(op):
            benefit = copper if op in ('cluster','paths','descent') else 0.
            return rate(op)+benefit+int(op in priority and n[op]==0)+2*(op==first)
        self.context = base,r,donors and donors[0],n,value,records,layouts
        info['copper_fraction'] = copper
        return None,info

    def edit(self,job,decision,protected):
        task,op,method,guard = super().edit(job,decision,protected)
        task[4]['coupled_clearance'] = True
        return task,op,method,guard
