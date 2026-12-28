# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute reviewed M12-family applications with packet inputs. Never import candidate code."""
import sys
from pathlib import Path
from kit13 import ROOT,digest,save,library
from registry import INPUTS
sys.path.insert(0,str(ROOT.parent/'buck'))


from collections.abc import Mapping
from kicad_command import kicad_cli


class Tracked(Mapping):
    """Guard reads made by the parser, planner and component compiler."""
    def __init__(self,access,scope,values):
        self.access,self.scope,self.values_ = access,scope,values

    def __getitem__(self,key):
        return self.access.take(self.scope,self.values_,key)

    def get(self,key,default=None):
        if key not in INPUTS[self.scope]:
            raise KeyError(f'undeclared {self.scope}.{key}')
        return self[key] if key in self.values_ else default

    def __iter__(self):
        return iter(self.values_)

    def __len__(self):
        return len(self.values_)

    def __deepcopy__(self,memo):
        from copy import deepcopy
        return {k:deepcopy(self[k],memo) for k in self}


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


def spread(path,pos,nets,radius,*,exclude_lands=False):
    # Refill local ground copper on both faces, then import the actual polygons.
    import subprocess,os
    from return10 import Return
    from mount5 import saved_fills
    x,y = pos['U1']
    zones = []
    for layer in ('F.Cu','B.Cu'):
        box = tuple((x+i*radius,y+j*radius) for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)])
        zone = Return('GND',layer,box,{'U1':(x,y)},'U1')
        zones.append(zone.zone(sorted(nets).index('GND')+1,.22,.2))
    plain = path.read_text().rstrip()[:-1]+'\n'.join(zones)
    path.write_text(plain+'\n)')
    def refill():
        subprocess.run([*kicad_cli(),'pcb','drc','--refill-zones',
                    '--save-board','--format','json','-o',str(path.with_suffix('.drc.json')),str(path)],
                   capture_output=True,check=True,timeout=90)
    refill()
    from shapely import union_all
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    fills = list(saved_fills(path))
    front = union_all([g for _,layer,g in fills if layer=='F.Cu'])
    if exclude_lands:
        from mount5 import load
        from shapely import box
        board = load(path)
        obstacles = [box(p.x-p.size[0]/2,p.y-p.size[1]/2,p.x+p.size[0]/2,p.y+p.size[1]/2)
                     for f in board.footprints for p in f.pads]
        obstacles.extend(Point(v.x,v.y).buffer(v.size/2) for v in board.vias)
        front = front.difference(union_all(obstacles))
    sites = []
    for _,layer,g in fills:
        if layer!='B.Cu':
            continue
        area = g.intersection(front).buffer(-.52)
        for ref in ('U1','C1','C2','C3','C4','C6','C7','L1'):
            if area.is_empty or ref not in pos:
                continue
            point = nearest_points(area,Point(pos[ref]))[0]
            sites.append(point)
            area = area.difference(point.buffer(2.0))
    code = sorted(nets).index('GND')+1
    vias = ''.join(f' (via (at {q.x:.4f} {q.y:.4f}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net {code}))' for q in sites)
    path.write_text(plain+vias+'\n)')
    refill()


def execute(folder,data,report,dest):
    from catalog13 import reviewed
    from problem14 import Problem,plan,graph
    from dataclasses import replace
    from catalog9b import Choice,build,nets_for,auxiliary,STACKS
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
    request = dict(data['request'])
    request['requirements'] = Tracked(access,'request',request['requirements'])
    problem = Problem.parse(Tracked(access,'intent',request))
    fixtures = {}
    for name,item in lib['fixtures'].items():
        raw = dict(item['inputs'])
        raw['parts'] = {k:Tracked(access,'component',p) for k,p in raw['parts'].items()}
        raw['choice'] = Tracked(access,'choice',raw['choice'])
        fixtures[name] = dict(item,inputs=Tracked(access,'fixture',raw))
    planning = Tracked(access,'library',dict(lib,fixtures=fixtures))
    if (get('model_revision')!=version() or get('stackups')!=STACKS or
            not get('line_V')):
        raise ValueError('stale solver binding')
    header = get('kicad_header')
    cases = [decode(x,access) for x in get('builds')]
    dest.mkdir(parents=True,exist_ok=False)
    results = {}
    db,review = reviewed()
    for name in report['eligible']:
        c = db['controllers'][name]
        application = plan(problem,c,db,planning)
        c = application['controller']
        raw = lib['fixtures'][application['fixture']]['inputs']
        def field(k):
            return access.take('fixture',raw,k)
        d = Choice(**access.unpack('choice',field('choice')))
        parts,stack,t = field('parts'),field('stack'),field('seed')
        parts = {k:access.unpack('component',v) for k,v in parts.items()}
        access.unpack('stack',lib['stackups'][stack])
        width,half = field('width_mm'),field('half_mm')
        if digest(parts)!=digest(build(d)) or c['mpn']!=data['parts'][name]['mpn']:
            raise ValueError('model mismatch')
        application['basis'] = d
        selected = application['selected']
        d = replace(d,clock=c['clock_kHz'][1],choke=selected.get('choke',d.choke))
        stack = selected.get('stack',stack)
        application.update(stack=stack,builds=lib['builds'],switches=db['networks'][c['family']]['switches'])
        parts = application['parts']
        nets = nets_for(parts)
        checks = auxiliary(d,parts,c,output=application['output_V'],lines=problem.lines)
        checks['enabled_typical_max_line_V'] = application['enabled_typical_max_line_V']
        if d.integrated:
            checks['soft_start_range_s'] = [ref*parts['C14']['F']/(current*1e-6)
                for ref,current in zip(c['feedback_V'][::2],c['soft_start_uA'][::-2])]
        if not d.integrated and checks['bias_drop_V']>min(problem.lines)-c['recommended_V'][0]:
            raise ValueError('insufficient startup bias')
        pcb = dest/(name+'.kicad_pcb')
        if d.integrated:
            pos = place(parts,t)
            lines = recover(parts,pos,t,width,[])
            if not lines:
                raise ValueError('control route failed')
            routes = (pos,*lines)
            pcb.write_text(render(parts,pos,stack,*lines,header=header))
            if selected.get('spread'):
                plain = pcb.read_text()
                for radius in (11,10,13,9,14,8,7):
                    pcb.write_text(plain)
                    spread(pcb,pos,nets,radius)
                    violations = read(pcb.with_suffix('.drc.json'))['violations']
                    if all(x['type']=='lib_footprint_issues' for x in violations):
                        break
            warnings = inspect(pcb,parts,stack)
        else:
            pos = layout(parts,t)
            routes = (pos,*route(parts,pos,t,width,plane=corridor(pos,3.6)))
            _,warnings = fill(pcb,d,routes,half,stack,header=header,parts=parts)
        job = pcb,sha256(pcb.read_bytes()).hexdigest(),stack,d
        try:
            rows = [r for i,case in enumerate(cases)
                    for r in stage(job,i,scenario=case,application=application)['rows']]
        except (ArithmeticError,ValueError) as exc:
            # No partial envelopes when a correlated case leaves model coverage.
            report.setdefault('unresolved_solutions',{})[name] = str(exc)
            continue
        metrics = {q.key:envelope(rows,q) for q in options(d)}
        save(dest/(name+'.json'),dict(graph=graph(application,nets,lib['model_revision']),parts=parts,nets=nets,checks=checks,claims=review["policy"],rows=rows,results=metrics,routes=routes,sha256=job[1]))
        results[name] = dict(mpn=parts['U1']['mpn'],conditions=len(rows),warnings=warnings,
                             routes=digest(routes),metrics=metrics)
    if not results:
        raise ValueError('no complete operating envelope '+str(report.get('unresolved_solutions')))
    summary = dict(report=report,claims=review['policy'],reads=sorted(access.reads),results=results,release=False)
    save(dest/'report.json',summary)
    return summary
