# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""ABBA clearance timing on actual starts, with identical loss order."""
from pathlib import Path
import sys
from time import perf_counter
from statistics import median
from copper16w import parts,Return,load,tracks_of,obstacles,grow,WIDTHS
from flow16x import redistribute
from attach16r import read,save,require,group


def profile(root):
    rows = []
    for j in read(root/'plan.json')['jobs'][:2]:
        d = root/(j['name']+'-13')
        k = j['keys'][0]
        data = read(d/(k+'.json'))
        r = read(d/(data['layout']+'.route'))
        trace = {}
        group(d,[k],j['sites'],[j['host']],trace=trace,cache={})
        board = load(d/(data['layout']+'.kicad_pcb'))
        tracks = tracks_of(board)
        vs = [(v.x,v.y,v.net) for v in board.vias]
        bus = Return(**r['distribution_bus']) if r.get('distribution_bus') else None
        obs = obstacles(parts(data['model']),r['pos'],r.get('angles',{}),vs,bus)
        loss = {x['index']:x['mW'] for x in trace['rows'] if x['kind']=='track' and x['mW'] is not None}
        fixed = set(read(d/'policy.json').get('protected',[]))
        limit = max(read(d/'input.json')['routing']['widths'] or WIDTHS)
        for fn,args in [(grow,()),(redistribute,(['flow','shield'],))]:
            timings = [[],[]]
            expected = None
            for fast in (False,True,True,False,False,True):
                t = perf_counter()
                shape = fn(tracks,obs,loss,limit,fixed,*args,fast=fast)
                timings[fast].append(perf_counter()-t)
                if expected is None:
                    expected = shape
                require(shape==expected,'changed clearance decision')
            rows.append(dict(case=j['name'],operator=fn.__name__,before_s=timings[0],indexed_s=timings[1],
                        speedup=median(timings[0])/median(timings[1]),tracks=len(tracks),output=len(expected)))
            print(rows[-1],flush=True)
    save(root/'profile.json',rows)


if __name__=='__main__':
    profile(Path(sys.argv[1]))
