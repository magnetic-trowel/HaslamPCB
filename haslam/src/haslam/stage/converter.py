# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Bind a synthesized converter to a host by pin number, role and land geometry."""
from __future__ import annotations

from collections import Counter
from math import dist
from haslam.board import transform
from haslam.module import SCHEMA, plan


def _internal(board, members):
    """Peel the fixture-only leaves. Split at T junctions before pruning.
    Keep layer changes as graph edges and protect actual component contacts.
    """
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union

    def vertex(net, layer, xy):
        return net, layer, tuple(round(v, 6) for v in xy)

    edges = []
    pins = [p for f in members for p in f.pads]
    for net,layer in sorted({(t.net,t.layer) for t in board.tracks}):
        lines = [(LineString([t.start,t.end]),t.width) for t in board.tracks if (t.net,t.layer)==(net,layer)]
        joined = unary_union([g for g,_ in lines])
        taps = [(v.x,v.y) for v in board.vias if v.net==net]
        taps += [(p.x,p.y) for p in pins if p.net==net and layer=='F.Cu']
        for line in getattr(joined,'geoms',[joined]):
            for a,b in zip(line.coords,list(line.coords)[1:]):
                segment = LineString([a,b])
                width = max(w for g,w in lines if g.distance(segment.centroid)<1e-7)
                nodes = {vertex(net,layer,xy) for xy in [a,b,*taps] if segment.distance(Point(xy))<1e-7}
                nodes = sorted(nodes,key=lambda n:dist(n[2],a))
                edges.extend((u,v,width) for u,v in zip(nodes,nodes[1:]))
    for via in board.vias:
        edges.append((vertex(via.net,'F.Cu',(via.x,via.y)),vertex(via.net,'B.Cu',(via.x,via.y)),via))
    protected = {u for a,b,_ in edges for u in (a,b)
                 if u[1]=='F.Cu' and any(p.net==u[0] and dist((p.x,p.y),u[2])<=min(p.size)/2 for p in pins)}
    while edges:
        degree = Counter(u for a,b,_ in edges for u in (a,b))
        remove = {k for k,n in degree.items() if n==1 and k not in protected}
        if not remove:
            break
        edges = [e for e in edges if e[0] not in remove and e[1] not in remove]
    return edges


def template(board, first, *, controller='U1', fixtures=('J1','J2'), ports=('C1','C2'),
             roles=None, refs=None, cell_kind='buck'):
    """Anchor-local geometry with no dependency on test-board UUIDs or net names."""
    from shapely.geometry import Point
    fs = {f.ref:f for f in board.footprints if f.ref not in fixtures}
    anchor = fs[controller]
    if not set(ports)<=fs.keys() or (refs is not None and set(refs)!=fs.keys()):
        raise ValueError('Missing port or incomplete reference map')
    if any(f.side!='F' for f in fs.values()):
        raise ValueError('expected front-mounted parts')
    def local(x,y):
        return list(transform.to_local(x,y,anchor.x,anchor.y,anchor.rot,anchor.side))
    parts = {}
    for name,f in fs.items():
        ref = refs[name] if refs is not None else name[0]+str(first+int(name[1:])-1)
        parts[name] = dict(ref=ref,value=f.value,pose=dict(x=local(f.x,f.y)[0],y=local(f.x,f.y)[1],
            rot=(f.rot-anchor.rot)%360,side_flip=False),pads=[
                dict(number=p.number,net=p.net,x=local(p.x,p.y)[0],y=local(p.x,p.y)[1],
                     land=[p.lx,p.ly,*p.size],shape=p.shape) for p in f.pads])
    if len({part['ref'] for part in parts.values()}) != len(parts):
        raise ValueError('Duplicate host references')
    tracks,vias = [],[]
    for (net,layer,a),(_,other,b),item in _internal(board,fs.values()):
        if layer==other:
            tracks.append(dict(net=net,layer=layer,width=item,a=local(*a),b=local(*b)))
        else:
            vias.append(dict(net=net,x=local(*a)[0],y=local(*a)[1],size=item.size,drill=item.drill))
    # Recipes describe a standalone synthesized module. Never infer electrical
    # ownership from a ground-net spelling or a zone's bounding box.
    nets = {p.net for f in fs.values() for p in f.pads if p.net}
    if len(board.stackup.copper)!=2:
        raise ValueError('converter recipe currently requires two layers')
    if any(z.net not in nets or z.outline is None or not z.layers
           or not set(z.layers)<=set(board.stackup.copper) for z in board.zones):
        raise ValueError('unowned or unsupported converter zone')
    # A parallel barrel may be connected through a fill, not a centreline.
    # Retain zone-linked barrels and check actual capture on the host after refill.
    for v in board.vias:
        if any(v.net==u['net'] and dist(local(v.x,v.y),[u['x'],u['y']])<1e-6 for u in vias):
            continue
        if any(z.net==v.net and z.outline.covers(Point(v.x,v.y)) for z in board.zones):
            x,y = local(v.x,v.y)
            vias.append(dict(net=v.net,x=x,y=y,size=v.size,drill=v.drill))
    copper = [dict(layer=layer,net=z.net,priority=z.priority,clearance=z.clearance,
                   min_thickness=z.min_thickness,connect=z.connect,
                   outline=[local(*pt) for pt in z.outline.exterior.coords],
                   holes=[[local(*pt) for pt in h.coords] for h in z.outline.interiors])
              for z in board.zones for layer in z.layers]
    return dict(schema='haslam.converter/1',parts=parts,tracks=tracks,vias=vias,copper=copper,
                controller=controller,port_parts=list(ports),roles=roles,cell_kind=cell_kind,
                stack=board.stackup.to_dict(),coverage=dict(
                    source_vias=len(board.vias),internal_vias=len(vias),fixture_vias=len(board.vias)-len(vias),
                    zone_layers=len(copper),internal_tracks=len(tracks)))


def net_roles(recipe):
    roles = dict(recipe.get('roles') or {'VIN':'vin','GND':'gnd','OUT':'vout','SW':'sw','SET':'set','PG':'pg'})
    if len(set(roles.values()))!=len(roles):
        raise ValueError('Ambiguous net roles')
    # Preserve private support networks (bootstrap, divider, soft-start,
    # enable) independently for each instance on a shared host.
    for item in recipe['parts'].values():
        for p in item['pads']:
            if p['net'] and p['net'] not in roles:
                roles[p['net']] = 'local.'+p['net']
    return roles


def layout_pads(footprint):
    """Exclude stencil and solder mask apertures from electrical ownership, never holes or copper. A power
    transistor's drain tab carries both, and a mask aperture kept as a land without a net blocked the tab."""
    return [p for p in footprint.pads if p.number or p.net or getattr(p,"drill",None)
            or not getattr(p,"layers",()) or any(l.endswith(".Cu") for l in p.layers)]


def bind(board, recipe):
    """Reject a stale BOM, terminal swap, stack change or incomplete host match."""
    if recipe.get('schema')!='haslam.converter/1':
        raise ValueError('invalid converter recipe')
    if 'engine' in recipe or 'selection' in recipe:
        from haslam.physics.coverage import check_recipe
        check_recipe(recipe)
    stack = board.stackup.to_dict()
    for k in ('copper','cu_thickness','gaps','er'):
        if stack.get(k)!=recipe['stack'][k]:
            raise ValueError('host stack mismatch at '+k)
    by = {f.ref:f for f in board.footprints}
    controller = recipe.get('controller','U1')
    roles = net_roles(recipe)
    names,slots = {},[]
    for name,item in recipe['parts'].items():
        ref = item['ref']
        f = by.get(ref)
        if f is None or f.side!='F' or f.locked or sum(g.ref==ref for g in board.footprints)!=1:
            raise ValueError('missing, locked, duplicate or flipped member '+ref)
        if item['value'] != (f.fields.get('MPN') or f.value) and not (name=='R1' and item['value']==f.value):
            raise ValueError('component mismatch '+ref)
        pins = sorted(layout_pads(f),key=lambda p:(p.number,p.lx,p.ly,*p.size,p.shape))
        lands = sorted(item['pads'],key=lambda x:(x['number'],*x['land'],x['shape']))
        if [p.number for p in pins]!=[x['number'] for x in lands]:
            raise ValueError('pin list mismatch '+ref)
        for x,p in zip(lands,pins):
            if bool(p.net)!=bool(x['net']) or x['shape']!=p.shape or dist(x['land'],[p.lx,p.ly,*p.size])>1e-5:
                raise ValueError(f'land mismatch {ref}.{p.number}')
            if not p.net:
                continue
            role = roles[x['net']]
            if names.setdefault(role,p.net)!=p.net:
                raise ValueError('split module net '+role)
        if name!=controller:
            slots.append(dict(ref=ref,lib_id=f.lib_id,pose=item['pose'],
                pads=[dict(p,net=roles[p['net']]) for p in item['pads'] if p['net']]))
    if len(set(names.values()))!=len(names):
        raise ValueError('shorted module roles')
    a = recipe['parts'][controller]
    # A controller can have a separate inferred cell for each switching pin.
    # Legalization and the loop solver use the brief's full ID, unlike intent.
    from haslam.circuit.brief import build
    prefix = 'cell:'+recipe.get('cell_kind','buck')+':'+a['ref']
    matches = [s['id'] for s in build(board,facts=False)['structures']
               if s['id']==prefix or (s['id'].startswith(prefix+':') and
                                      s.get('sw') and s['sw']==names.get('sw'))]
    if len(matches)>1:
        raise ValueError('ambiguous converter cell '+prefix)
    cell = matches[0] if matches else prefix
    # Reference planes surrounding the whole module are refillable. Treating
    # their initial fill as fixed metal seals every port on both layers.
    from shapely.geometry import Polygon, MultiPoint
    lands = MultiPoint([(p["x"],p["y"]) for part in recipe["parts"].values() for p in part["pads"]])

    def zone(z):
        role = roles[z["net"]]
        plane = role == "gnd" and Polygon(z["outline"],z.get("holes",[])).covers(lands)
        return dict(z,net=role,name=f"haslam-pst:{cell}:{role}" + (":plane" if plane else ""))

    module = dict(schema=SCHEMA,source=dict(cell=cell,anchor=a['ref'],engine=recipe.get('engine') or recipe['placement_engine']),
        anchor=dict(ref=a['ref'],lib_id=by[a['ref']].lib_id,pins={p['number']:roles[p['net']] for p in a['pads'] if p['net']}),
        slots=slots,nets=names,ports=[],soft=[],applies=dict(copper_layers=len(board.stackup.copper),stackup=stack),
        copper=[zone(z) for z in recipe['copper']],
        tracks=[dict(t,net=roles[t['net']]) for t in recipe['tracks']],
        vias=[dict(v,net=roles[v['net']]) for v in recipe['vias']])
    for k in recipe.get('port_parts', ('C1','C2')):
        for p in recipe['parts'][k]['pads']:
            if not p['net']:
                continue
            module['ports'].append(dict(kind='track',net=roles[p['net']],layer='F.Cu',x=p['x'],y=p['y'],
                                        width=min(p['land'][2:])))
    probe = plan(board,module,a['ref'],fit_tol=1e-5)
    if probe['unmatched'] or set(probe['refs'])!={p['ref'] for p in recipe['parts'].values()}:
        raise ValueError('host module fit failed')
    coverage = recipe.get('coverage')
    if coverage and (coverage['zone_layers'],coverage['internal_tracks'],coverage['internal_vias']) != (
            len(module['copper']),len(module['tracks']),len(module['vias'])):
        raise ValueError('converter recipe lost copper')
    if probe['vias_dropped'] or any(len(probe[a])!=len(module[b]) for a,b in
                                    [('tracks','tracks'),('zones','copper'),('vias','vias')]):
        raise ValueError('incomplete copper transfer')
    return module
