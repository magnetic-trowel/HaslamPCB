# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay a sequence of inheritable neighborhood moves on saved frontier members."""
from pathlib import Path
import sys
from time import perf_counter
from subprocess import SubprocessError
from shapely.errors import GEOSException
from joint16 import read,save,simulate,diagnostics,file_hash,require
from evolve16d import refine
from compact16f import describe,loop_span,tracks_of,parts,load
from recover16e import checked
from audit15 import vector


def report(path,r):
    b = load(path)
    return dict(describe(tracks_of(b),b.vias,r['intent']['loads']),
                internal_mm=loop_span(parts(r['model']),r['pos'],r.get('angles',{}),r['intent']['links']))


def run(source,out,index,methods=('settle','relieve','bypass')):
    out.mkdir(exist_ok=True,parents=True)
    key = read(source/'joint.json')['front'][index]
    data = read(source/(key+'.json'))
    name = data['layout']
    parent = read(source/(name+'.route'))
    parent['intent'] = data['intent']
    parent['model'] = data['model']
    src = source/(name+'.kicad_pcb')
    require(parent['sha']==file_hash(src),'stale source')
    results = dict(initial=dict(name=key,geometry=report(src,parent),values=read(source/(key+'.cold'))['values']))
    for method in methods:
        label = method if method not in results else method+str(len(results))
        row = results[label] = {}
        dest = out/(label+'.kicad_pcb')
        start = perf_counter()
        try:
            g = refine(dest,src,parent,parent['model'],method,0,parent['intent'].get('heat',[]),(),parent['width'])
            row.update(route_s=perf_counter()-start)
            r = dict(parent,**g)
            r.update(name=label,parent=parent['name'],requested=method)
            r.pop('skeleton',None)
            save(out/(label+'.route'),r)
            row.update(moved=g['mutation']['moved'],geometry=report(dest,r))
            t = perf_counter()
            f = checked(dest,r['model'])
            require(f['modes']==f['cycles'],'incomplete field')
            rows = simulate(r['model'],f,[1.,1.25],True,retry_transition=True)
            flags = diagnostics(r['model'],rows,refinement=2)['flags']
            row.update(values=vector(rows),flags=flags,direct_s=perf_counter()-t)
            if not flags:
                parent,src = r,dest
            del f
        except (ValueError,ArithmeticError,MemoryError,GEOSException,SubprocessError) as e:
            row.update(error=str(e) if not isinstance(e,SubprocessError) else 'DRC execution')
        print(out.name,method,row.get('moved'),row.get('values'),row.get('error'),flush=True)
        save(out/'changes.json',results)


if __name__=='__main__':
    old,out = map(Path,sys.argv[1:3])
    for rail in ('boost','crossing'):
        for index in range(int(sys.argv[3])):
            run(old/('portfolio-'+rail),out/(rail+str(index)),index)
