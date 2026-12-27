# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cooperative host refinement with one scored archive and one geometry ledger."""
from collections import defaultdict
from math import dist
import numpy as np
from kit13 import digest
from hybrid16y import League
from search16z import Adaptive


def raw_copper(path,sha):
    """Reconstruct nominal artwork only on a possible mesh-equivalent hit."""
    import shapely as sh
    from joint16 import require,file_hash
    from mount5 import load,saved_fills,pad_shape,place_geom
    require(file_hash(path)==sha,'stale artwork')
    b = load(path)
    pieces = defaultdict(list)
    for f in sorted(b.footprints,key=lambda f:f.ref):
        for pad in sorted(f.pads,key=lambda p:p.number):
            net = pad.net or '@'+f.ref+'.'+pad.number
            pieces[net,'F.Cu'].append(place_geom(pad_shape(pad,'F.Cu'),f.x,f.y,f.rot,f.side))
    for t in sorted(b.tracks,key=lambda t:(t.net or '',t.layer,t.start,t.end,t.width)):
        pieces[t.net,t.layer].append(sh.LineString([t.start,t.end]).buffer(t.width/2,quad_segs=8))
    for n,z,g in saved_fills(path):
        pieces[n,z].append(g)
    for v in sorted(b.vias,key=lambda v:(v.net or '',v.x,v.y,v.size,v.drill)):
        for z in b.stackup.copper:
            pieces[v.net,z].append(sh.Point(v.x,v.y).buffer(v.size/2,quad_segs=4))
    return {k:sh.union_all(v) for k,v in pieces.items()}


class Ledger:
    """Only successful screens can suppress later field solves, within one host."""
    def __init__(self):
        self.rows = defaultdict(list)

    def match(self,route,model,holes,cu,raw):
        key = digest([model,route['stack'],route['pos'],route.get('angles',{}),holes])
        for old,actual in self.rows[key]:
            if cu.keys()==old.keys() and all(cu[k].equals(old[k]) for k in cu):
                a,b = raw(),actual()
                if a.keys()==b.keys() and all(a[k].equals(b[k]) for k in a):
                    return True
        self.pending = key,cu,raw
        return False

    def accept(self):
        key,cu,raw = self.pending
        self.rows[key].append((cu,raw))


def distance(a,b):
    """Placement displacement relative to footprint span, stack and rotation."""
    keys = sorted(a['pos'].keys() & b['pos'].keys())
    if not keys:
        return 1.
    span = max(1.,np.linalg.norm(np.ptp([a['pos'][k] for k in keys],axis=0)))
    return (sum(dist(a['pos'][k],b['pos'][k])/span+
                (a.get('angles',{}).get(k,0)!=b.get('angles',{}).get(k,0)) for k in keys)/len(keys)
            +(a['stack']!=b['stack']))


class Shared(Adaptive):
    def __init__(self,scores,zones):
        super().__init__(scores,zones)
        self.queue = [(k,'wide+bridge+select') for k in self.roots[1:]]
        self.round = 0
        self.productive = {}

    def propose(self,remaining):
        self.round += 1
        if self.round>3:
            while self.queue and self.round%5!=1:
                k,m = self.queue.pop(0)
                if (k,m) not in self.tried:
                    self.tried.add((k,m))
                    return 'diverse',k,m
            if self.round%5==1:
                for k in self.parents('power')+self.parents('noise'):
                    m = 'launch+flow'
                    if (k,m) not in self.tried:
                        self.tried.add((k,m))
                        return 'launch',k,m
            if self.round%2==0 or self.stale>=len(self.roots):
                return League.propose(self,remaining)
        # Both policies read the same scores, trials, timing and reward history.
        move = super().propose(remaining)
        if move and move[2] in ('prune','unpair') and self.history[move[2]]:
            # Preserve one material probe per kind. Defer repeated ablations
            # when neither loss nor pickup improved on their last use.
            if not self.productive.get(move[2]):
                self.tried.discard(move[1:])
                return League.propose(self,remaining)
        return move

    def observe(self,mode,duration,key=None,vector=None):
        if mode in ('prune','unpair'):
            self.productive[mode] = bool(key and any(vector[i]<min(x[i] for x in self.scores.values())
                                                     for i in (0,4)))
        return super().observe(mode,duration,key,vector)
