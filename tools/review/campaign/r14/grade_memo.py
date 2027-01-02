# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental finite-volume matrix reuse. Never write official grade packets."""
from pathlib import Path
from collections import OrderedDict
from time import perf_counter
import argparse
from importlib.util import module_from_spec, spec_from_file_location

import gates12
import dc10
import inputs10
import lock10
import shapely as sh
from verify import plain


def duplicate(module):
    # Give the diagnostic private globals. Mutating the reference solver
    # would invalidate its signed field-plan and stage receipts.
    import sys
    spec=spec_from_file_location("memo_"+module.__name__,module.__file__)
    copy=module_from_spec(spec)
    sys.modules[spec.name]=copy
    spec.loader.exec_module(copy)
    return copy


class Assembly:
    def __init__(self,assemble,limit=64*1024*1024):
        self.assemble=assemble
        self.limit=limit
        self.data=OrderedDict()
        self.bytes=self.hits=self.misses=0

    def __call__(self,metal,pads,pitch,phase,budget,offset):
        # Match complete ordered inputs including GEOS' precision model.
        def geo(g):
            return (g.wkb,sh.get_precision(g))
        contacts=tuple((k,geo(g)) for k,g in pads)
        key=(geo(metal),contacts,pitch,tuple(phase),budget,offset)
        if key in self.data:
            self.hits+=1
            self.data.move_to_end(key)
            return self.data[key][0]
        self.misses+=1
        entry=self.assemble(metal,pads,pitch,phase,budget,offset)
        size=len(key[0][0])+sum(len(g[0])+128 for k,g in contacts)+1024
        for a in entry[:3]:
            a.flags.writeable=False
            size+=a.nbytes
        if size<=self.limit:
            while self.bytes+size>self.limit:
                self.bytes-=self.data.popitem(last=False)[1][1]
            self.data[key]=entry,size
            self.bytes+=size
        return entry


def strip(x):
    if isinstance(x,list):
        return [strip(v) for v in x]
    if isinstance(x,dict):
        return {k:strip(v) for k,v in x.items() if k not in ("seconds","elapsed_s")}
    return x


def test(root,plan,limit):
    engine=duplicate(dc10)
    engine.fv8=duplicate(dc10.fv8)
    cache=engine.fv8._sheet=Assembly(engine.fv8._sheet)
    pin=gates12.pin(plan)
    seen=set()
    for row,record in gates12.frozen(root,root/"audit.json"):
        if record["job"] in seen or len(seen)>=limit:
            continue
        native,saved=gates12.entry(root,pin,row,record)
        if saved is None or not native["strict"]:
            continue
        seen.add(record["job"])
        _,b,fills=saved
        cfg=inputs10.inputs(row["data"],b)
        refs=[]
        for model in (dc10,engine):
            start=perf_counter()
            data=strip(plain(model.dc_study(b,fills,cfg)))
            if not data["complete"]:
                raise ValueError("unresolved independent FV")
            refs.append((lock10.digest(data),perf_counter()-start))
        if refs[0][0]!=refs[1][0]:
            raise ValueError("memoization changed a numerical result")
        print(row["board"],row["arm"],refs[0][0],round(refs[0][1],2),round(refs[1][1],2),
              cache.hits,cache.misses,cache.bytes,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("plan",type=Path)
    p.add_argument("--limit",type=int,default=2)
    a=p.parse_args()
    test(a.root,a.plan,a.limit)
