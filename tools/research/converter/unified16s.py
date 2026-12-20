# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Host-aware search with named operators and measured improvement per worker second."""
from collections import Counter,defaultdict
from math import sqrt,log
from joint16 import digest,signature,vector
from pareto10 import prune
from regrow16r import Regrow

# A search policy chooses operators by name. The field backend provides the
# same local sensitivities and current graph to every eligible edit.
FAMILIES = {
    'placement': ('joint','tighten','rotate','cluster','flow','pose','swap','all'),
    'path': ('paths','shoulder','branch','settle','shortcut','sharp'),
    'network': ('descent','bypass','reinforce','shove','slide','relieve','stitch'),
    'topology': ('migrate','rewire','controller','exchange','evolve'),
}
REBUILD = set(FAMILIES['topology'])


def available(base,donors,protected):
    return [op for group in FAMILIES.values() for op in group
            if not (op in REBUILD and protected or op=='migrate' and not donors
                    or op in ('stitch','slide') and not base['pour'])]


def key_of(row):
    return row['name']+'-'+row['model'][:12]


def served(layout):
    if 'fits' in layout:
        return set(map(tuple,layout['fits']))
    return {(layout['site_id'],h) for h in layout['served']}


def evidence(records,layouts,axes,completed,active):
    pools = defaultdict(dict)
    for k,r in records.items():
        if r['status']=='verified':
            layout = layouts[r['layout']]
            for host in served(layout):
                pools[host][k] = vector(r['metrics'],axes)
    elite = Counter(k for pool in pools.values() for k in prune(pool))
    credit,cost,n = Counter(),Counter(),Counter()
    visited = set()
    for row in completed:
        k = key_of(row)
        op = row['strategy']
        action = row['decision']['action']
        gain = 0.
        if k in elite:
            rec = records[k]
            base = layouts[rec['layout']]
            fits = served(base)
            gain = len(fits-visited)+elite[k]/len(fits)
            visited.update(fits)
            parent = row['decision'].get('parent_key')
            if parent in records:
                v,w = (vector(records[i]['metrics'],axes) for i in (parent,k))
                gain += sum(max(a-b,0)/max(abs(a),abs(b),1e-15) for a,b in zip(v,w))
        for label in (op,action):
            credit[label] += gain
            cost[label] += row['duration']
            n[label] += 1
    mean = sum(cost.values())/max(1,sum(n.values())) or 1.
    for row in active:
        for label in (row['strategy'],row['decision']['action']):
            n[label] += 1
            cost[label] += mean
    def value(label):
        # Finite prior lets productive operators compete with untried ones.
        return credit[label]*mean/(cost[label]+mean)+sqrt(2*log(len(completed)+2)/(1+n[label]))
    return elite,n,value


class Unified(Regrow):
    def select(self,records,layouts,bank,completed,active,attempted,warm,full,reserve):
        cross,info = super().select(records,layouts,bank,completed,active,attempted,warm,full,reserve)
        if full or cross and (not reserve or any(x['decision']['action']=='edit' for x in completed+active)):
            return cross,info
        site = info['site']
        if cross:
            # A short campaign can enter the tail after one worker wave.
            # Keep a physical refinement possible before electrical completion.
            info.pop('pitch',None)
        elite,n,value = evidence(records,layouts,self.axes,completed,active)
        local = sorted(k for k in elite if layouts[records[k]['layout']]['site_id']==site)
        # Give each new interface a refinement trial before repeating starts.
        edited = sum(j['decision']['site']==site and j['decision']['action']=='edit'
                     for j in completed+active)
        num = n['edit']
        if not local:
            info.pop('parent_key',None)
            info.update(action='start',cell=self.next_cell)
            return None,info
        if (edited and info['action']=='start' and value('start')>value('edit')
                         and num**2>=len(completed)):
            return None,info
        busy = {x['parent'] for x in active}
        axis = self.axes[num%len(self.axes)]
        def rank(k):
            r = records[k]
            return r['layout'] in busy,vector(r['metrics'],[axis])[0],-elite[k],k
        key = min(local,key=rank)
        r = records[key]
        base = layouts[r['layout']]
        # Transfer a relative component group across different host islands.
        donors = [k for k in elite if layouts[records[k]['layout']]['site_id']!=site
                  and signature(records[k]['model'])==signature(r['model'])]
        self.context = base,r,donors and min(donors,key=rank),n,value,records,layouts
        return None,dict(site=site,action='edit',reason='physical_rate',parent_key=key,
                         rates={k:value(k) for k in ('start','edit','assign')})

    def edit(self,job,decision,protected):
        base,r,donor,n,value,records,layouts = self.context
        options = available(base,donor,protected)
        first = ['descent','paths','joint','migrate','rotate','cluster']
        order = [x for x in first if x in options]
        i = self.seed%len(order)
        priority = order[i:]+order[:i]+options
        op = max(priority,key=value)
        count = n[op]
        parent = dict(base,model=r['model'],intent=r['intent'],target=count%3,
                      relax=10,continuous=True,path_grade=bool(count%2))
        if op=='descent':
            parent.update(descent=dict(mode='hybrid',iterations=12+6*(count%3),block=5,
                          target='noise_V' if count%4==3 else 'loss_W'),graph_step=count%3)
        if op=='migrate':
            other = layouts[records[donor]['layout']]
            parent.update(donor=dict(pos=other['pos'],angles=other.get('angles',{})),donor_name=other['name'])
        decision.update(available=options,selected=op,score=value(op))
        return ((job[0],r['model'],r['intent'],job[3],parent,base['stack'],max(self.widths),base['pour']),
                op,None if op in REBUILD else op,protected)
