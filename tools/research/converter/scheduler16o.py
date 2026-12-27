# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Select the next unit of work without reading the held-out controls."""
from collections import Counter,defaultdict
from math import log,sqrt
from random import Random
from statistics import median
from joint16 import digest,vector


def action_rates(completed,active,front):
    """Count successful assignments once, charging failures to the attempted action."""
    trials,cost,hits = Counter(),defaultdict(list),Counter()
    for x in completed:
        action = x['decision']['action']
        trials[action] += 1
        cost[action].append(x['duration'])
        hits[action] += int(x['name']+'-'+x['model'][:12] in front)
    for x in active:
        trials[x['decision']['action']] += 1
    avg = median([x['duration'] for x in completed]) if completed else 1.
    def score(a):
        if not trials[a]:
            return 1e6
        explore = sqrt(2*log(1+sum(trials.values()))/trials[a])
        rate = hits[a]/max(len(cost[a]),1)
        return (rate+explore)*avg/max(median(cost[a]) if cost[a] else avg,1e-6)
    return {a:score(a) for a in ('start','edit','assign')}


def pilot_summary(p):
    rows = p.get('rows',[])
    if rows and all('loss_W' in r and 'headroom_A' in r and 'ripple_V' in r for r in rows):
        return dict(loss_W=p.get('cycle_loss_W',max(r['loss_W'] for r in rows)),headroom_A=min(r['headroom_A'] for r in rows),
                    ripple_V=max(r['ripple_V'] for r in rows))
    return {}


class Scheduler:
    def __init__(self,families,pilots,axes,variants,seed,widths,pours,stacks,policy):
        self.pilots = pilots
        self.axes = axes
        self.variants = variants
        self.policy = policy
        self.seed = seed
        self.widths = widths
        self.stacks = stacks
        self.pours = pours
        rng = Random(seed)
        self.groups = [list(families[k]) for k in sorted(families)]
        rng.shuffle(self.groups)
        self.group = {}
        self.summary = {}
        for group in self.groups:
            rng.shuffle(group)
            for m in group:
                k = digest(m)
                self.group[k] = group
                self.summary[k] = pilot_summary(pilots[k])
        self.starts = 0

    def start(self,index,protected):
        # The independent arm uses no scores, feedback or parent geometry.
        i = self.starts
        self.starts += 1
        turn,g = divmod(i,len(self.groups))
        family = self.groups[g]
        m = family[turn%len(family)]
        pour = self.pours=='on' or self.pours=='auto' and bool((turn+g+self.seed)%2)
        stack = self.stacks[(turn+g+self.seed)%len(self.stacks)]
        width = self.widths[(turn+g+self.seed)%len(self.widths)]
        graded = bool((turn//2+g)%2)
        intent = dict(self.pilots[digest(m)]['intent'],graded=graded,early=graded,
                      reserve_width=graded,quiet=True)
        job = (f'g{index:05}',m,intent,self.seed+i*101,None,stack,width,pour)
        return job,'graded' if graded else 'fresh',None,protected

    def assignment(self,records,layouts,front,busy,attempted,warm):
        if not front or self.variants<2:
            return
        done = defaultdict(set)
        for x in records.values():
            done[x['layout']].add(digest(x['model']))
        values = [vector(records[k]['metrics'],self.axes) for k in front]
        best = tuple(map(min,zip(*values)))
        options = []
        for k in sorted(front):
            rec = records[k]
            name = rec['layout']
            if name in busy or len(done[name])>=self.variants:
                continue
            base = digest(rec['model'])
            old = self.summary[base]
            for m in self.group[base]:
                key = digest(m)
                if key in done[name] or (name,key) in attempted:
                    continue
                # Pilot differences only order trials. Use actual solves for publication.
                # No proxy values for missing physics or cross-model geometry reuse.
                guess = rec['metrics'].copy()
                new = self.summary[key]
                for a in new.keys() & old.keys() & guess.keys():
                    guess[a] += new[a]-old[a]
                predicted = vector(guess,self.axes)
                improves = sum(x<y for x,y in zip(predicted,best))
                worse = sum(all(x<=y for x,y in zip(row,predicted)) and row!=predicted
                            for row in values)
                # Prefer new objective extremes, then a warm first alternative.
                rank = (-improves,name not in warm,len(done[name]),worse,
                        sum(x>y for x,y in zip(predicted,vector(rec['metrics'],self.axes))),
                        name,key,k)
                options.append((rank,(layouts[name],m,k)))
        if options:
            return min(options,key=lambda x:x[0])[1]

    def select(self,records,layouts,bank,completed,active,attempted,warm,full,reserve):
        if self.policy=='starts':
            return None,dict(action='start',reason='independent')
        front = set(bank['front'])
        rates = action_rates(completed,active,front)
        choices = ['start']
        if front:
            choices.append('edit')
        cross = self.assignment(records,layouts,front,{x['name'] for x in active},attempted,warm)
        if cross:
            choices.append('assign')
        # Charge pending work, sample every footprint family, then let observed
        # cost and useful yield determine whether to edit or complete a layout.
        if cross and (full or reserve):
            action,reason = 'assign','completion'
        elif self.starts<2*len(self.groups) and not full:
            action,reason = 'start','coverage'
        else:
            action,reason = max(choices,key=rates.get),'rate'
        return (cross if action=='assign' else None),dict(action=action,reason=reason,rates=rates,
                                                         available=choices,warm=len(warm))
