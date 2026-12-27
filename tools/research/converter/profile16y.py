# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Isolate hot-path speed changes using the same native geometry and operating point."""
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
import sys,cProfile,pstats
import numpy as np
import shapely as sh
from attach16r import read,save,require,group
from loss16w import attribute
from copper16w import Track,parts,Return,load,tracks_of,obstacles,grow,obstacle,guard,affordable,WIDTHS


def profile(root):
    job = read(root/'plan.json')['jobs'][0]
    d = root/(job['name']+'-12')
    k,h,sites = job['key'],job['host'],job['sites']
    r = read(d/(job['layout']+'.route'))
    model = read(d/(k+'.json'))['model']
    t = perf_counter()
    trace = {}
    row, = group(d,[k],sites,[h],trace=trace,cache={})['rows']
    t1 = perf_counter()
    direct = attribute(d,k,sites[h['site']],h)
    t2 = perf_counter()
    cold = group(d,[k],sites,[h],cache={})['rows'][0]
    t3 = perf_counter()
    require(row['pose']==cold['pose']==direct['pose'],'mismatched parent pose')
    board = load(d/(job['layout']+'.kicad_pcb'))
    tracks = tracks_of(board)
    holes = [(v.x,v.y,v.net) for v in board.vias]
    bus = Return(**r['distribution_bus']) if r.get('distribution_bus') else None
    obs = obstacles(parts(model),r['pos'],r.get('angles',{}),holes,bus)
    loss = {x['index']:x['mW'] for x in trace['rows'] if x['kind']=='track' and x['mW'] is not None}
    fixed = set(read(d/'policy.json').get('protected',[]))
    limit = max(read(d/'input.json')['routing']['widths'] or WIDTHS)
    original = Track.line
    timings = [[],[]]
    shape = None
    for i in [0,1,1,0,0,1]:
        with patch.object(Track,'line',original if i else lambda t:sh.LineString([t.a,t.b])):
            start = perf_counter()
            result = grow(tracks,obs,loss,limit,fixed)
            timings[i].append(perf_counter()-start)
            require(shape is None or result==shape,'changed conductor')
            shape = result
    return dict(parent_screen_s=t3-t2,parent_repeat_s=t2-t1,parent_capture_s=t1-t,
                copper_difference_W=abs(direct['split']['copper_W']-trace['split']['copper_W']),
                centered_tracks=len(tracks),output_tracks=len(shape),
                uncached_centerlines_s=timings[0],cached_centerlines_s=timings[1])


if __name__=='__main__':
    root = Path(sys.argv[1])
    pr = cProfile.Profile()
    pr.enable()
    result = profile(root)
    pr.disable()
    pstats.Stats(pr).strip_dirs().sort_stats('cumtime').print_stats(12)
    save(root/'profile.json',result)
    print(result)
