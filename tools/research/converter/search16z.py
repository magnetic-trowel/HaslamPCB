# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Adaptive losses, coupling gaps and material ablation in loaded refinement."""
import numpy as np
from hybrid16y import League,POOLS,ZONES
from pareto10 import prune


def gaps(scores):
    """Rank rectangles by area. Rescaling either axis preserves order."""
    points = {}
    for k,x in scores.items():
        points.setdefault((x[0],x[4]),k)
    keys = sorted(prune({k:v for v,k in points.items()}),key=lambda k:scores[k][0])
    return sorted([(float((scores[b][0]-scores[a][0])*(scores[a][4]-scores[b][4])),a,b)
                   for a,b in zip(keys,keys[1:])],reverse=True)


class Adaptive(League):
    def __init__(self,scores,zones):
        super().__init__(scores,zones)
        self.stale = 0
        self.turn = 0
        self.reason = 'budget'
        self.intervals = gaps(scores)

    def propose(self,remaining):
        self.turn += 1
        if self.stale>=2*len(POOLS)+len(self.roots):
            self.reason = 'stalled'
            return None
        if self.turn<=4:
            return super().propose(remaining)
        trials = []
        # Back off material probes if recent removals failed to improve
        # any axis. Leave the opening specialist round intact.
        removals = self.history['prune']+self.history['unpair']
        period = 8 if len(removals)>=2 and not any(g for _,g in removals) else 5
        if self.turn%period==0:
            for key in sorted(self.scores,key=lambda k:self.scores[k][0]):
                kinds = ('unpair','prune') if len(removals)%2==0 else ('prune','unpair')
                trials.extend((key,m) for m in kinds)
        elif self.turn%2==0 or self.stale>=len(POOLS):
            for _,left,right in self.intervals:
                for mode in ('flow+shield+quiet+compact','wide+bridge+shield+quiet+compact+knee',
                             'lean+shield','field+flow','quiet'):
                    trials.append((left,mode))
                for mode in ('wide+bridge+select','bridge+knee+wide+shield','flow+bridge','flow+shove'):
                    trials.append((right,mode))
        for k,mode in trials:
            if (k,mode) in self.tried or not self.zones and ZONES.intersection(mode.split('+')):
                continue
            if self.history[mode] and np.median([t for t,_ in self.history[mode]])>remaining:
                continue
            self.tried.add((k,mode))
            return ('material' if mode in ('unpair','prune') else 'gap',k,mode)
        return super().propose(remaining)

    def observe(self,mode,duration,key=None,vector=None):
        before = self.intervals
        gain = super().observe(mode,duration,key,vector)
        if key is not None:
            self.intervals = gaps(self.scores)
        if before!=self.intervals and key is not None:
            for area,a,b in before:
                if self.scores[a][0]<vector[0]<self.scores[b][0] and vector[4]<self.scores[a][4]:
                    gain += (self.scores[b][0]-vector[0])*(self.scores[a][4]-vector[4])/area
                    self.history[mode][-1] = (duration,gain)
        self.stale = 0 if gain>0 else self.stale+1
        return gain
