# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute the two pinned M12 controls with packet inputs. Never import candidate code."""
import sys
from pathlib import Path
from kit13 import ROOT,digest,save,library
from registry import INPUTS
sys.path.insert(0,str(ROOT.parent/'buck'))


class Inputs:
    """Fail closed if an adapter asks for a field outside the upfront contract."""
    def __init__(self):
        self.reads = set()

    def take(self,scope,row,key):
        if key not in INPUTS[scope]:
            raise KeyError(f'undeclared {scope}.{key}')
        self.reads.add(scope+'.'+key)
        return row[key]


    def unpack(self,scope,row):
        return {key:self.take(scope,row,key) for key in row}


def decode(build,access):
    from fab11 import Process
    from coupled11 import PartCase,Corner
    from sample11 import Draw
    build = access.unpack('build',build)
    cards = []
    for item in build['cases']:
        case = access.unpack('case',item)
        params = access.unpack('parameters',case['parameters'])
        params['corner'] = Corner(**access.unpack('corner',params['corner']))
        if case['kind']=='Draw':
            params['caps'] = tuple(params['caps'])
        cards.append({'Draw':Draw,'PartCase':PartCase}[case['kind']](**params))
    return Process(**access.unpack('process',build['process'])),cards


def execute(folder,data,report,dest):
    from catalog9b import Choice,build,records,auxiliary,STACKS
    from run12 import version
    from fresh12 import place,recover,render,inspect,options,envelope
    from pour10 import layout,corridor,fill,route
    from solve12d import stage
    from hashlib import sha256
    from kit13 import read
    if report['status']!='research_ready' or report['packet_sha256']!=digest(data):
        raise ValueError('unchecked portfolio')
    lib = read(folder/'library.json')
    if digest(lib)!=digest(library()):
        raise ValueError('changed model library')
    access = Inputs()
    def get(k):
        return access.take('library',lib,k)
    domain = {k:access.take('request',data['request']['requirements'],k)['value']
              for k in INPUTS['request']}
    if (domain!=lib['domain'] or get('model_revision')!=version() or get('stackups')!=STACKS or
            get('line_V')!=[11,13,15]):
        raise ValueError('stale fixed-model binding')
    header = get('kicad_header')
    cases = [decode(x,access) for x in get('builds')]
    dest.mkdir(parents=True,exist_ok=False)
    results = {}
    for name in report['eligible']:
        raw = lib['fixtures'][name]['inputs']
        def field(k):
            return access.take('fixture',raw,k)
        d = Choice(**access.unpack('choice',field('choice')))
        parts,stack,t = field('parts'),field('stack'),field('seed')
        parts = {k:access.unpack('component',v) for k,v in parts.items()}
        access.unpack('stack',lib['stackups'][stack])
        width,half = field('width_mm'),field('half_mm')
        # The legacy thermal and board builders also instantiate parts. Check
        # equality before using them. New MPNs cannot borrow those models.
        if digest(parts)!=digest(build(d)) or parts['U1']['mpn']!=data['parts'][name]['mpn']:
            raise ValueError('model mismatch')
        records(parts)
        auxiliary(d,parts)
        pcb = dest/(name+'.kicad_pcb')
        if d.integrated:
            pos = place(parts,t)
            lines = recover(parts,pos,t,width,[])
            if not lines:
                raise ValueError('control route failed')
            routes = (pos,*lines)
            pcb.write_text(render(parts,pos,stack,*lines,header=header))
            warnings = inspect(pcb,parts,stack)
        else:
            pos = layout(parts,t)
            routes = (pos,*route(parts,pos,t,width,plane=corridor(pos,3.6)))
            _,warnings = fill(pcb,d,routes,half,stack,header=header)
        job = pcb,sha256(pcb.read_bytes()).hexdigest(),stack,d
        rows = [r for i,case in enumerate(cases) for r in stage(job,i,scenario=case)['rows']]
        metrics = {q.key:envelope(rows,q) for q in options(d)}
        save(dest/(name+'.json'),dict(rows=rows,results=metrics,routes=routes,sha256=job[1]))
        results[name] = dict(mpn=parts['U1']['mpn'],conditions=len(rows),warnings=warnings,
                             routes=digest(routes),metrics=metrics)
    summary = dict(report=report,reads=sorted(access.reads),results=results,release=False)
    save(dest/'report.json',summary)
    return summary
