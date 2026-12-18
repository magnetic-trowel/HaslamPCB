# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M12e geometry workers for reviewed M14 applications."""
from dataclasses import replace
from time import perf_counter
from shapely.errors import GEOSException
from subprocess import SubprocessError
from kit13 import library,read,save,digest
from catalog13 import reviewed,require
from replay13 import Inputs,decode,spread
from problem14 import Problem,plan,graph
from catalog9b import Choice,nets_for,auxiliary
from fresh12 import place,recover,render,inspect
from place10 import mutate
from pour10 import layout,corridor,route,fill
from solve12d import stage
from run12 import version
from fresh12 import digest as file_hash


def compile_jobs(request,eligible,*,option_index=0):
    db,_ = reviewed()
    lib = library()
    require(version()==lib['model_revision'],'stale solver')
    problem = Problem.parse(request)
    models = {}
    for key in eligible:
        card = db['controllers'][key]
        app = plan(problem,card,db,lib,option_index=option_index)
        base = lib['fixtures'][app['fixture']]['inputs']
        basis = Choice(**base['choice'])
        option = app['selected']
        choice = replace(basis,clock=option['clock_kHz'][1],choke=option.get('choke',basis.choke))
        app.update(basis=basis,stack=option.get('stack',base['stack']),builds=lib['builds'],
                   switches=db['networks'][card['family']]['switches'])
        checks = auxiliary(choice,app['parts'],app['controller'],output=app['output_V'],lines=problem.lines)
        nets = nets_for(app['parts'])
        models[key] = dict(choice=choice,app=app,nets=nets,checks=checks,seed=base['seed'],
                           width=base['width_mm'],half=base['half_mm'],header=lib['kicad_header'],
                           revision=lib['model_revision'])
    require(models,'no reviewed applications')
    return models


def job(model,record,path):
    app = dict(model['app'],stack=record['stack'])
    return (path,record['sha'],record['stack'],model['choice']),app


def evaluate(model,record,path,index,cache=None,parent=None):
    task,app = job(model,record,path)
    scenario = decode(app['builds'][index],Inputs())
    return process_stage(task,index,scenario,app,cache,parent)


def local_snapshot(path,sha):
    """Same planar geometry in a board-centered coordinate system."""
    from mount5 import load,saved_fills
    from shapely.affinity import translate
    from shapely import union_all
    b = load(path)
    center = union_all(b.outline).centroid
    dx,dy = -center.x,-center.y
    for part in [*b.footprints,*b.vias]:
        part.x += dx
        part.y += dy
    for f in b.footprints:
        for p in f.pads:
            p.x += dx
            p.y += dy
    for track in b.tracks:
        for attr in ('start','end','mid'):
            point = getattr(track,attr)
            if point is not None:
                setattr(track,attr,(point[0]+dx,point[1]+dy))
    b.outline = [translate(g,dx,dy) for g in b.outline]
    return dict(board=b,sha=sha,fills=[(n,l,translate(g,dx,dy)) for n,l,g in saved_fills(path)])


def process_stage(task,index,scenario,app,cache=None,parent=None):
    start = perf_counter()
    snapshot = None
    span = 1.5
    try:
        return stage(task,index,cache,parent,scenario=scenario,application=app)
    except MemoryError as exc:
        # The unetched geometry can have more cells than its stressed build.
        # Retry only completion on the projected basis with a bounded larger
        # workspace. Never lower resolution or omit a corner to pass.
        if index or 'dense workspace needs' not in str(exc):
            raise
    except GEOSException as exc:
        # Recenter the complete board to resolve floating-point degeneracy.
        if index or 'Unable to find a convex corner' not in str(exc):
            raise
        snapshot = local_snapshot(task[0],task[1])
    except ArithmeticError as exc:
        if index or str(exc)!='nonpositive diffusion time':
            raise
        # Remesh more finely. Never clip negative eigenvalues.
        span = 1.25
    from adaptfab11 import thermal_geometry,Fabricated
    from field12d import project
    from heat12d import thermal,CompactHeat
    from solve12d import Coupled,simulate_batch,points
    path,sha,_,d = task
    require(file_hash(path)==sha,'stale board')
    process,cards = scenario
    domain = thermal_geometry(Fabricated(path,d,process,span=span,snapshot=snapshot))
    sources = project(domain.mesh,domain.drives,process.er,{},grant=6<<30)[0]
    solver = Coupled(domain,thermal(domain),d,None,True,sources=CompactHeat(sources),application=app)
    batch = simulate_batch(solver,cards)
    rows = [(index,r) for r in points({'batch':batch},d,'batch',cards,cases=app['cases'])]
    require(file_hash(path)==sha,'board changed')
    return dict(seconds=perf_counter()-start,rows=rows,large_workspace=True,span_mm=span,recentered=snapshot is not None)


def copper(path,*,board=None,fills=None):
    from mount5 import load,saved_fills
    b = load(path) if board is None else board
    fills = saved_fills(path) if fills is None else fills
    return digest(dict(
        tracks=sorted((t.layer,t.net,t.width,*sorted([t.start,t.end])) for t in b.tracks),
        pads=sorted((p.x,p.y,p.net or '',p.size) for f in b.footprints for p in f.pads),
        vias=sorted((v.x,v.y,v.size,v.drill,v.net) for v in b.vias),
        fills=sorted((n,l,g.normalize().wkb_hex) for n,l,g in fills)))


def edit_net(tracks,seed):
    nets = sorted({r[-2] for r in tracks if r[-1]>.2})
    require(nets,'no power traces')
    net = nets[seed%len(nets)]
    step = (.05,-.05,.1,-.1)[seed//len(nets)%4]
    return [(*r[:-1],round(r[-1]+step,3)) if r[-2]==net and r[-1]>.2 else r for r in tracks]


def candidate(task):
    out,model,key,index,generation,parent,seed = task
    start = perf_counter()
    name = f'b{index:05}'
    path = out/(name+'.kicad_pcb')
    app,d = model['app'],model['choice']
    parts = app['parts']
    control = generation==0 and seed is None
    old = read(out/(parent+'.json')) if parent else None
    if old:
        require(old['card']==key and file_hash(out/(parent+'.kicad_pcb'))==old['sha'],'parent mismatch')
        previous = read(out/(parent+'.routes'))
        require(digest(previous)==old['route_hash'],'changed parent routes')
    errors = []
    for trial in range(1 if control else 8):
        solving = False
        t = model['seed'] if control else seed+trial
        stack = old['stack'] if old else app['stack']
        widths = model.get('widths') or (.55,.65,.75,.85,.95,1.05)
        width = model['width'] if control else widths[(index+trial)%len(widths)]
        half = model['half']
        radius = None
        if d.integrated:
            if not control and not old and not app['selected'].get('spread'):
                stack = ('thin','standard','heavy')[index%3]
            if app['selected'].get('spread') or (not control and index%5==0):
                radius = 11 if control else (9,10,11,12)[(index+trial)%4]
        if not control and d.integrated:
            if model.get('pours')=='on':
                radius = (9,10,11,12)[(index+trial)%4]
            elif model.get('pours')=='off':
                radius = None
        try:
            edit = 'control' if control else 'seed'
            if old and index%3==0 and trial<4:
                pos,tracks,vias = previous
                width = old['width']
                if d.integrated:
                    lines = edit_net(tracks,t),vias
                    if model.get('pours','auto')=='auto':
                        radius = old['radius']
                    edit = 'trace'
                else:
                    lines = tracks,vias
                    half = round(old['half']-.2*(trial+1),3)
                    require(2<=half<=3.6,'pour limits')
                    edit = 'pour'
            else:
                if old:
                    pos = mutate(parts,previous[0],t)
                    edit = 'move'
                else:
                    pos = place(parts,t) if d.integrated else layout(parts,t)
                if d.integrated:
                    lines = recover(parts,pos,t,width,[])
                    require(lines,'unrouted')
                else:
                    lines = route(parts,pos,t,width,plane=corridor(pos,3.6))
            routes = (pos,*lines)
            if d.integrated:
                plain = render(parts,pos,stack,*lines,header=model['header'])
                path.write_text(plain)
                if radius:
                    for r in ((11,10,13,9,14,8,7) if control else (radius,)):
                        path.write_text(plain)
                        spread(path,pos,model['nets'],r,exclude_lands=not control)
                        violations = read(path.with_suffix('.drc.json'))['violations']
                        if all(x['type']=='lib_footprint_issues' for x in violations):
                            radius = r
                            break
                    else:
                        raise ValueError('pour DRC')
                warnings = inspect(path,parts,stack)
            else:
                _,warnings = fill(path,d,routes,half,stack,header=model['header'],parts=parts)
            record = dict(name=name,card=key,parent=parent,edit=edit,generation=generation,seed=t,
                          width=width,half=half,radius=radius,stack=stack,warnings=warnings,
                          sha=file_hash(path),route_hash=digest(routes),copper=copper(path),
                          placement=digest(pos),route_s=perf_counter()-start)
            if old and old['copper']==record['copper']:
                raise ValueError('unchanged geometry')
            solving = True
            fast = evaluate(model,record,path,1,model.get('cache',out/'cache'),parent)
            # Only the populated network can represent this board in the archive.
            fast['results'] = {d.key:fast['results'][d.key]}
            record.update(fast=fast,errors=errors,elapsed_s=perf_counter()-start)
            save(out/(name+'.routes'),routes)
            save(out/(name+'.json'),record)
            return record
        except (ValueError,ArithmeticError,RuntimeError,MemoryError,GEOSException,SubprocessError) as exc:
            errors.append([t,type(exc).__name__,str(exc)[:120]])
            if solving:
                break
    failed = dict(name=name,card=key,errors=errors,parent=parent,elapsed_s=perf_counter()-start)
    save(out/(name+'.failed'),failed)
    return failed
