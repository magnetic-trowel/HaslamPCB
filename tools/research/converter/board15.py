# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Route reference stages, reimport filled copper and solve balanced terminal drives."""
from time import perf_counter
from subprocess import run,SubprocessError
import os
import numpy as np
import shapely as sh
from shapely.errors import GEOSException
from scipy.sparse.linalg import splu
from kit13 import read,save,library,digest
from catalog13 import require
from stage15 import ports,circuit,WIDTHS,ASSUMPTIONS
from layout14 import copper,file_hash
from fresh12 import place,recover,render,inspect
from place10 import mutate
from catalog9b import nets_for
from feedback9b import check_parts
from return10 import Return
from fab11 import shape_board,Process,si
from mesh2 import Copper,Contact,Barrel,build
from thermal86 import Domain
from heat12d import thermal
from adaptfab11 import thermal_geometry
from bench86 import condition
from field2 import Dense
from mount5 import load,saved_fills
from kicad_command import kicad_cli


def route_board(path,m,seed,parent,stack,width,pour,*,modern=False):
    import maze10
    from place10 import BODY
    BODY['XGL6060'] = (6.71,6.91)
    BODY['REFERENCE6'] = (7.4,5.2)
    if m.get('package_model'):
        from package15b import parts as package_parts,BODIES
        BODY.update(BODIES)
        parts = package_parts(m)
    else:
        parts = circuit(m)
    pos = mutate(parts,parent['pos'],seed) if parent else place(parts,seed)
    info = {}
    # Preserve existing power paths on fresh starts when the original
    # router can connect them. Retry the identical placement before moving.
    if modern=='portfolio' and not parent:
        from route15c import Policy
        previous = maze10.POWER
        try:
            maze10.POWER = (*previous,'LX')
            lines = recover(parts,pos,seed,width,[])
            if lines:
                data = emit(path,parts,pos,stack,lines,pour)
                from escape10 import fanout
                prefix = sum(len(v) for v in fanout(parts['U1'])[1].values())
                policy = Policy(parts,pos,width,None,0)
                # Cache the minimum-width spine without fixed package exits.
                skeleton = dict(signature=policy.signature,vias=lines[1],
                                tracks=[(*t[:-1],.2) for t in lines[0][prefix:]])
                return dict(**data,skeleton=skeleton,reused=[],legacy_seed=True)
        except (ValueError,ArithmeticError,SubprocessError,GEOSException):
            pass
        finally:
            maze10.POWER = previous
    if modern:
        from route15c import connect
        lines,info = connect(parts,pos,seed,width,parent)
    else:
        previous = maze10.POWER
        try:
            maze10.POWER = (*previous,'LX')
            lines = recover(parts,pos,seed,width,[])
        finally:
            maze10.POWER = previous
        require(lines,'unrouted')
    return dict(**info,**emit(path,parts,pos,stack,lines,pour))


def thermal_zone(bus,center,radius):
    """Grow only near the controller. Keep the routed corridor as the DRC witness."""
    from dataclasses import replace
    from shapely.geometry import Polygon,box
    if not bus or not radius:
        return None
    x,y = center
    wing = box(x-radius,y-radius,x+radius,y+radius).intersection(box(11,11,69,59))
    core = Polygon(bus.outline)
    merged = core.union(wing)
    if merged.geom_type!='Polygon' or merged.interiors or merged.area<=core.area:
        return None
    return replace(bus,outline=tuple(merged.exterior.coords[:-1]))


def roundtrip_parts(board,parts):
    """Compare rotated two-land local offsets on KiCad's integer nanometre grid.

    The existing tolerance is one nm. Binary subtraction can make exactly
    one nm appear larger. Normalize only that boundary for the shared checker.
    Never change the supplied parts, exported geometry or field inputs.
    """
    from decimal import Decimal
    result = parts.copy()
    for f in board.footprints:
        if not f.rot or f.ref not in parts or len(f.pads)!=2:
            continue
        part = parts[f.ref]
        offsets = {a.number:(a.lx,a.ly) for a in f.pads}
        if len(offsets)!=2 or len(part['lands'])!=2:
            continue
        lands = []
        for i,x,y,w,h in part['lands']:
            def boundary(a,b):
                if abs(a-b)>1e-6 and abs(Decimal(str(a))-Decimal(str(b)))==Decimal('0.000001'):
                    return b
                return a
            u,v = offsets.get(str(i),(x,y))
            lands.append([i,boundary(x,u),boundary(y,v),w,h])
        result[f.ref] = dict(part,lands=lands)
    return result


def stable_ids(plain):
    """KiCad sorts refilled tracks and drills by UUID within each net."""
    from uuid import NAMESPACE_URL,uuid5
    lines = plain.splitlines(keepends=True)
    for i,line in enumerate(lines):
        if line.lstrip().startswith(('(segment ','(via ','(zone ')) and '(uuid ' not in line:
            end = line.index('(hatch') if line.lstrip().startswith('(zone ') else line.rindex(')')
            uid = uuid5(NAMESPACE_URL,f'haslampcb/copper/{i}/{line.strip()}')
            lines[i] = line[:end]+f' (uuid "{uid}") '+line[end:]
    return ''.join(lines)


def check_host_parts(board,parts):
    """Verify the new host stack separately from the frozen M13 research stacks."""
    st = board.stackup
    require(st.source=='file' and st.copper==['F.Cu','B.Cu'] and st.cu_thickness==[.035,.035]
            and st.gaps==[1.51] and st.er==[4.5], 'unexpected JLC two-layer stack')
    require(board.tracks and sorted(f.ref for f in board.footprints)==sorted(parts),'incomplete board')
    for f in board.footprints:
        p = parts[f.ref]
        require((f.value,f.lib_id)==(p['value'],'M9:'+p['package']),'component mismatch '+f.ref)
        require({a.number:a.net or '' for a in f.pads}==p['pins'],'pin mismatch '+f.ref)
        lands = {str(n):xywh for n,*xywh in p['lands']}
        require(len(f.pads)==len(lands)==len(p['lands'])==len({a.number for a in f.pads})
                and all(a.number in lands and a.shape==p.get('pad_shape','rect')
                        and np.allclose([a.lx,a.ly,*a.size],lands[a.number],rtol=0,atol=1e-6)
                        for a in f.pads),'land mismatch '+f.ref)


def emit(path,parts,pos,stack,lines,pour,*,bus=None,spread=None,angles=None,zones=(),stable=False,validator=None):
    # Keep the reviewed buck model and its signed-off stack catalog immutable.
    plain = render(parts,pos,'standard' if stack=='jlc2' else stack,*lines,header=library()['kicad_header'])
    if stack=='jlc2':
        # The nominal 1.6 mm includes two 10 um masks in board_spec.JLC_2L.
        plain = plain.replace('(thickness 1.53)', '(thickness 1.51)').replace('(epsilon_r 4.2)', '(epsilon_r 4.5)')
    if angles:
        from evolve16d import render_angles
        plain = render_angles(plain,angles)
    if bus:
        code = 1+sorted(nets_for(parts)).index(bus.net)
        plain = plain.rstrip()[:-1]+(spread or bus).zone(code,.25,.25)+'\n)'
    elif pour:
        codes = sorted(nets_for(parts))
        layers = [('F.Cu',pour['net'])]
        if any(n==1+codes.index('GND') for x,y,n in lines[1]):
            layers.append(('B.Cu','GND'))
        for layer,net in layers:
            anchor = {'GND':'U1','OUT':'C6','VIN':'C1'}[net]
            x,y = pos[anchor]
            r = pour['radius']
            outline = [(max(11,min(69,x+i*r)),max(11,min(59,y+j*r)))
                       for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
            zone = Return(net,layer,outline,{anchor:(x,y)},anchor)
            plain = plain.rstrip()[:-1]+zone.zone(1+codes.index(net),.25,.25)+'\n)'
    for zone in zones:
        code = 1+sorted(nets_for(parts)).index(zone.net)
        plain = plain.rstrip()[:-1]+zone.zone(code,.25,.25)+'\n)'
    if parts.get('U1',{}).get('pad_shape')=='circle':
        import re
        plain = re.sub(r'(\(pad "[A-E][123]" smd )rect',r'\1circle',plain)
    if stable:
        plain = stable_ids(plain)
    path.write_text(plain)
    # KiCad checks its actual refill in the same invocation.
    report = path.with_suffix('.screen.json' if validator else '.drc.json')
    if validator:
        validator(path,bool(pour or bus or zones),report)
    else:
        run([*kicad_cli(),'pcb','drc',
         *(['--refill-zones','--save-board'] if pour or bus or zones else []),'--format','json','-o',str(report),str(path)],
         check=True,capture_output=True,timeout=120)
    drc = read(report)
    require(not drc['unconnected_items'] and all(v['type']=='lib_footprint_issues'
            for v in drc['violations']),'connectivity or DRC failure')
    board = load(path)
    checked = roundtrip_parts(board,parts)
    if stack=='jlc2':
        check_host_parts(board,checked)
    else:
        check_parts(board,checked,stack)
    if angles:
        from evolve16d import check_angles
        check_angles(board,angles)
    fills = list(saved_fills(path))
    for zone in zones:
        require(any(n==zone.net and l==zone.layer and g.intersects(sh.Polygon(zone.outline))
                    for n,l,g in fills),'empty added pour')
    if bus:
        bus.verify(fills,board.vias)
    elif pour:
        require(any(net==pour['net'] and l=='F.Cu' for net,l,g in fills),'empty front pour')
    return dict(pos=pos,sha=file_hash(path),copper=copper(path,board=board,fills=fills),warnings=len(drc['violations']),
                widths=sorted(set(t.width for t in board.tracks)),
                thermal_outline=spread.outline if spread else None,
                fills_mm2=sum(g.area for _,_,g in fills))


PLATING_M = .020e-3


def align_contacts(sheets,contacts):
    """Node coincident pad/trace boundaries in SI, with the M2 seam tolerance."""
    from dataclasses import replace
    by_net = {(c.net,c.z):c.shape for c in sheets}
    result = []
    for pad in contacts:
        area = by_net[pad.net,pad.z]
        original = pad.shape
        if area.covers(original):
            result.append(pad)
            continue
        # Overlay can split a rotated edge at a point a few ulps off its line.
        # Neither buffer nor enlarge any copper. Reject material area changes.
        eps = 1e-14
        g = sh.snap(original,area,eps)
        if not area.covers(g):
            # Compound exposed pads can have another crossing on the same
            # rotated edge. Node that crossing too, subject to both error bounds.
            g = g.intersection(area)
        require(g.is_valid and g.geom_type=='Polygon' and area.covers(g)
                and g.symmetric_difference(original).area<=eps*original.length
                and g.hausdorff_distance(original)<=eps,'pad outside copper')
        result.append(replace(pad,shape=g))
    return result


class StageBoard(Domain):
    def __init__(self,path,kind,span,packaged=False,*,repair_seams=False,port_drives=None,thermal_contacts=None,accelerated=False,incremental=None,process=None):
        process = process or Process()
        self.process = process
        outline,cu,pads,holes,foil,gap = shape_board(path,process)
        self.outline,self.gap_m,self.conductivity = outline,gap*.001,process.conductivity
        self.top = self.spacing_mm = gap+sum(foil)/2
        self.thickness = foil*.001
        z = {'F.Cu':self.top*.001,'B.Cu':0.}
        self.drives = ports(kind) if port_drives is None else port_drives
        groups = []
        if packaged:
            from package15b import drives,terminals
            self.drives = drives(kind)
            groups = terminals(kind)
        names = sorted({n for drive in self.drives for pair in drive for n in pair})
        names += [n for group in groups for n in group[1:]]
        contacts = [Contact(k,pads[k][0],z['F.Cu'],si(pads[k][1])) for k in names]
        nets = {c.net for c in contacts}
        sheets = [Copper(n,z[l],si(g),self.thickness[int(l=='B.Cu')])
                  for (n,l),g in cu.items() if n in nets]
        vias = [Barrel(n,(x*.001,y*.001),0.,self.top*.001,r*.001,process.plating*.001,8)
                for n,x,y,r in holes if n in nets]
        kwargs = {}
        if accelerated:
            from refine18h import FastMesh
            kwargs["mesh_type"] = FastMesh
        if incremental:
            kwargs.update(mesh_type=incremental.mesh_type,region_fill=incremental.fill)
        try:
            mesh = build(sheets,contacts,vias,span=span*.001,repair_seams=repair_seams,**kwargs)
        except ValueError as exc:
            if (not packaged and port_drives is None) or not repair_seams or str(exc)!='pad outside copper':
                raise
            contacts = align_contacts(sheets,contacts)
            mesh = build(sheets,contacts,vias,span=span*.001,repair_seams=True,**kwargs)
        self.mesh = condition(mesh)
        if groups:
            from dataclasses import replace
            mapping = {n:g[0] for g in groups for n in g}
            canonical = [p for p in self.mesh.electrodes if mapping.get(p.name,p.name)==p.name]
            ids = {p.name:i for i,p in enumerate(canonical)}
            indices = [ids[mapping.get(p.name,p.name)] for p in self.mesh.electrodes]
            self.mesh = replace(self.mesh,electrodes=tuple(canonical),
                                pads=tuple(indices[i] if i>=0 else -1 for i in self.mesh.pads))
        if incremental:
            return
        disks = [sh.Point(x,y).buffer(r,quad_segs=2) for _,x,y,r in holes]
        self.holes = sh.union_all(disks)
        self.rim = np.array([[a,b] for g in disks for a,b in
            zip(g.exterior.coords,list(g.exterior.coords)[1:])]).reshape(-1,2,2)
        self.plating = np.full(len(self.rim),process.plating*.001)
        self.foils = [sh.union_all([g for (n,l),g in cu.items() if l==layer]).difference(self.holes)
                      for layer in z]
        self.patches = [len(sh.get_parts(g)) for g in self.foils]
        self.contacts = {k:v for k,v in ASSUMPTIONS['contact_K_W'].items() if k!='D1' or kind=='diode'}
        if thermal_contacts is not None:
            self.contacts = thermal_contacts
        self.pads = [sh.union_all([g for k,(_,g) in pads.items() if k.split('.')[0]==ref])
                     for ref in self.contacts]


def extract(path,m,direct=False,span=1.5,*,port_drives=None,thermal_contacts=None,electrical_only=False,projection=None,accelerated=False,incremental=None):
    start = perf_counter()
    if incremental and (not electrical_only or port_drives is None):
        raise ValueError('incremental mode requires explicit electrical ports')
    d = StageBoard(path,m['kind'],span,port_drives=port_drives,incremental=incremental,
            thermal_contacts=thermal_contacts,repair_seams=port_drives is not None,accelerated=accelerated)
    if not electrical_only:
        d = thermal_geometry(d)
    f = Dense(d.mesh,0,grant=2<<30,sparse_dc=accelerated)
    rhs = np.zeros((f.matrix.shape[0],len(d.drives)))
    for j,drive in enumerate(d.drives):
        for a,b in drive:
            i,k = f.names.index(a),f.names.index(b)
            require(f.component[i]==f.component[k],'open drive')
            rhs[f.e+i,j] += 1.
            rhs[f.e+k,j] -= 1.
    if direct:
        current = np.column_stack([sum(f.solve(a,b).current for a,b in drive) for drive in d.drives])
    else:
        keep = np.ones(len(rhs),bool)
        keep[f.e+f.gauges] = False
        sol = np.zeros_like(rhs)
        sol[keep] = splu(f.matrix[keep][:,keep].tocsc()).solve(rhs[keep])
        require(np.max(abs(f.matrix@sol-rhs))<1e-8,'KCL residual')
        current = sol[:f.e]
    local = (f.B@current).reshape(-1,3,len(d.drives))
    w = f.arms.transpose(0,2,1)@local
    div = local.sum(axis=1)
    mass = w.transpose(0,2,1)@w+f.variance[:,None,None]*div[:,:,None]*div[:,None,:]
    heat = mass*(d.mesh.sheet/f.area)[:,None,None]
    R = heat.sum(axis=0)
    np.linalg.cholesky(R)
    # Magnetostatic energy at the DC current distribution, projected into the
    # same ports as the resistance. Keep the complete mutual matrix.
    if projection is not None:
        L = projection(d.mesh,w,div,f.variance)
    else:
        from kernel12d import magnetic
        G = magnetic(d.mesh)
        L = sum(a.T@(G@a) for a in w.transpose(1,0,2))
        L += div.T@((G.diagonal()*f.variance)[:,None]*div)
        L *= 1e-7
        del G
    np.linalg.cholesky(L)
    t = perf_counter()
    if electrical_only:
        return dict(R=R,L=L,faces=len(heat),field_s=t-start,thermal_s=0.)
    model = thermal(d)
    return dict(R=R,L=L,heat=heat,thermal=model,contacts=list(d.contacts),faces=len(heat),
                field_s=t-start,thermal_s=perf_counter()-t)
