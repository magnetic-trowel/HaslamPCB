# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M4.5 staged design-loop estimates. Only a direct audit certifies a front."""
from collections import OrderedDict
from dataclasses import dataclass
from time import perf_counter
import numpy as np

from broadband import BAND, GRANT
from cases45 import Layout
from cycle45 import operating_point
from diffusion import bars
from field2 import Unsupported


@dataclass(frozen=True)
class Level:
    width: int
    depth: int
    quadrature: int
    shifts: int
    step_ns: float
    # Scheduling margins only. No claim that these enclose actual errors.
    margin: tuple


LEVELS = {
    "screen": Level(6,3,120,7,.4,(.002,.01)),
    "refine": Level(12,6,160,8,.15,(.0008,.005)),
    "final": Level(20,10,200,10,.05,(.0003,.003)),
}


def geometry(layout):
    """Cheap physical check and DC estimate. Never prune by DC ranking."""
    parts,length,_ = layout.prisms()
    return sum(c.rho*length/(c.width*c.thickness) for c in parts[:2])


def dominates(a,b):
    return all(x<=y for x,y in zip(a,b,strict=True)) and any(x<y for x,y in zip(a,b))


def classify(boxes):
    """Return conservative survivors and a better candidate for every deferral."""
    for lo,hi in boxes.values():
        if len(lo)!=2 or len(hi)!=2 or not np.isfinite([lo,hi]).all() or np.any(np.less(hi,lo)):
            raise ValueError("invalid objective interval")
    # Sweep the loss axis once. Among eligible upper endpoints remember
    # the least receiver swing, breaking ties by lower loss. Strict
    # dominance keeps identical points and prevents self-deferral.
    uppers = sorted(boxes,key=lambda key:boxes[key][1][0])
    best = None
    pos = 0
    reasons = {}
    for key in sorted(boxes,key=lambda key:boxes[key][0][0]):
        lo = boxes[key][0]
        while pos<len(uppers) and boxes[uppers[pos]][1][0]<=lo[0]:
            other = uppers[pos]
            pos += 1
            x,y = boxes[other][1]
            if best is None or (y,x)<best[:2]:
                best = y,x,other
        if best is not None and dominates(boxes[best[2]][1],lo):
            reasons[key] = best[2]
    return sorted(set(boxes)-set(reasons)),reasons


def front(values):
    return classify({k:(v[:2],v[:2]) for k,v in values.items()})[0]


class Engine:
    """Bounded in-process cache. No periodic solution is accepted without solving."""
    levels = LEVELS
    copper_C = None

    def __init__(self,*,grant=GRANT,capacity=32):
        if type(capacity)!=int or capacity<1:
            raise ValueError("positive cache capacity required")
        self.grant,self.capacity = grant,capacity
        self.fields = OrderedDict()
        self.seeds = OrderedDict()

    def remember(self,cache,key,value):
        cache[key] = value
        cache.move_to_end(key)
        if len(cache)>self.capacity:
            cache.popitem(last=False)

    def build(self,layout,spec):
        field = bars(*layout.prisms(),spec.width,spec.depth,band=BAND,grant=self.grant,
                     points=spec.quadrature)
        return field.ports.compact(spec.shifts),None

    def score(self,layout,level,vin=13.):
        return self.evaluate(layout,level,vin)[0]

    def device(self,model,vin):
        return None  # use the nominal M3 circuit

    def evaluate(self,layout,level,vin):
        start = perf_counter()
        spec = self.levels[level]
        if not isinstance(layout,Layout) or not 11<=vin<=15:
            raise Unsupported("outside buck study")
        key = (layout,spec,BAND,self.copper_C)
        cached = key in self.fields
        if not cached:
            self.remember(self.fields,key,self.build(layout,spec))
        self.fields.move_to_end(key)
        model,local = self.fields[key]
        circuit = self.device(model,vin)
        setup = perf_counter()-start
        # Keep just the previous physical starting point for each line.
        seed = self.seeds.get(vin)
        try:
            x,data,count = operating_point(model,vin,spec.step_ns,seed,circuit=circuit)
        except (ArithmeticError,ValueError,np.linalg.LinAlgError):
            if seed is None:
                raise
            x,data,count = operating_point(model,vin,spec.step_ns,circuit=circuit)
        if not np.isfinite(data).all() or min(data[:5])<=0:
            raise ArithmeticError("invalid simulated observables")
        self.remember(self.seeds,vin,x)
        return dict(values=data[:5].tolist(),duty=float(x[-1]),mean=float(data[5]),
                    balance=float(data[6]),cycles=count,cached=cached,
                    valley_A=float(data[7]),peak_A=float(data[8]),
                    setup=setup,seconds=perf_counter()-start),x,local,circuit


def search(layouts,lines=(13.,),*,engine=None):
    """Order by worst per-case total loss and receiver Vpp.

    Refine survivors and keep every empirical deferral on the audit queue.
    Failed or unsupported solves can never become winners.
    """
    if not lines or len(set(lines))!=len(lines):
        raise ValueError("distinct operating points required")
    engine = engine or Engine()
    records,invalid,unknown = {},{},{}
    for name,layout in layouts.items():
        try:
            geometry(layout)
        except ValueError as exc:
            invalid[name] = str(exc)
            continue
        records[name] = {}
    active = sorted(records)
    stages = {}
    estimates,worst_lines = {},{}
    boxes = {}
    for level,spec in engine.levels.items():
        for name in active:
            rows = records[name][level] = {}
            try:
                for line in lines:
                    rows[line] = engine.score(layouts[name],level,line)
            except (ValueError,ArithmeticError,MemoryError,np.linalg.LinAlgError) as exc:
                unknown[name] = str(exc)
                boxes.pop(name,None)
                estimates.pop(name,None)
                worst_lines.pop(name,None)
                continue
            value = np.max([row['values'] for row in rows.values()],axis=0)
            estimates[name] = value.tolist()
            worst_lines[name] = [[v for v,row in rows.items() if row['values'][j]==y]
                                 for j,y in enumerate(value)]
            delta = value[:2]*spec.margin
            boxes[name] = ((value[:2]-delta).tolist(),(value[:2]+delta).tolist())
        # Reconsider a deferral when the earlier witness changes on refinement.
        active,witness = classify(boxes)
        stages[level] = dict(retained=active,witness=witness)
    return dict(state="provisional",stages=stages,front=front(estimates),records=records,
                invalid=invalid,unresolved=unknown,intervals=boxes,worst_lines=worst_lines,
                audit_queue=active+sorted(witness)+sorted(unknown))


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    from cases45 import CASES
    parser = argparse.ArgumentParser(description="M4.5 coupled layout search, dimensions in mm")
    parser.add_argument('--layouts',help='JSON object mapping candidate names to Layout arguments')
    parser.add_argument('--lines',type=float,nargs='+',default=[13.])
    args = parser.parse_args()
    layouts = CASES
    if args.layouts:
        raw = json.loads(Path(args.layouts).read_text(encoding="utf-8"))
        layouts = {name:Layout(**params) for name,params in raw.items()}
    report = search(layouts,args.lines)
    report['geometry_mm'] = {name:vars(layout) for name,layout in layouts.items()}
    report['value_order'] = ['total_W','victim_Vpp','copper_W','sw_max_V','ripple_Vpp']
    print(json.dumps(report,indent=2,allow_nan=False))
