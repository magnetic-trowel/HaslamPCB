# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b routing controls. Coordinates in mm until PEEC import."""
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree as ET
import json
import os
import subprocess
import numpy as np
from shapely import union_all
from shapely.geometry import LineString,Polygon,Point,box
from build8 import FR
from wave8 import phasor

F = np.array([100,250,500,750,1000])*1e6
CASES = ('plane','slot','transition','coupled','buck_c1','buck_c4','buck_output')


@dataclass
class Route:
    core: tuple
    h: float
    sheets: list  # (layer index, polygon)
    vias: list    # (x,y,plated wall centre radius)
    ports: list   # (lower, upper, direction)
    buck: bool = False


def route(key,board=None):
    if key not in CASES:
        raise ValueError(key)
    if key.startswith('buck'):
        return buck(key,board)
    plane = box(-2,-1.6,2.4,1.6)
    if key=='slot':
        plane = plane.difference(Polygon([(-1.2,-2),(-.6,-2),(.7,.8),(.1,.8)]))
    ys = [-.6,.6] if key=='coupled' else [0.]
    sheets,holes,ports = [],[],[]
    for y in ys:
        trace = box(-2,y-.4,2,y+.4)
        if key=='transition':
            # Bottom signal tongue in a clearance cut from the plane edge.
            plane = plane.difference(box(-1.4,-2,1.4,.8))
            sheets.append((0,box(-1.2,-.4,1.2,.4)))
            trace = box(-2,-.4,2.2,.4).difference(box(-.4,-1,.4,1))
            holes.extend([(-.8,0.,.2),(.8,0.,.2)])
        sheets.extend((1,p) for p in parts(trace))
        holes.append((1.8 if key=='transition' else 1.6,y,.2))
        ports.append(((-2,y-.4,0),(-2,y+.4,FR.core_mm),2))
    return Route((-4,-3,4,3),FR.core_mm,sheets+[(0,plane)],holes,ports)


def parts(g):
    return [g] if g.geom_type=='Polygon' else list(g.geoms)


def grid(lo,hi,step,edges,margin):
    x = list(np.linspace(lo,hi,round((hi-lo)/step)+1))
    for sign in (1,-1):
        d = step
        for _ in range(8):
            x.append(x[-1]+d)
            d = min(.6,d*1.4)
        while x[-1]<edges[sign==1]+margin:
            x.append(x[-1]+.6)
        x.extend(x[-1]+.6*np.arange(1,10))
        x = [-v for v in x[::-1]]
    lines = np.array(x)
    for e in (-edges[0],edges[1]):
        lines[np.argmin(abs(lines-e))] = e
    if min(np.diff(lines))<step*.45:
        raise ValueError('collapsed grid')
    return ','.join(f'{v:.10g}' for v in lines)


def xml(r,step,margin=2.,window=1.,drive=0,slow=False,loss_band=None,local_grid=()):
    root = ET.Element('openEMS')
    add = ET.SubElement
    fd = add(root,'FDTD',NumberOfTimesteps=str(round(window*240/step)),
             endCriteria='1e-7',f_max='3e10')
    if loss_band is not None:
        if not np.isfinite(loss_band) or loss_band<max(F):
            raise ValueError('excitation must cover extraction band')
        fd.set('f_max',str(loss_band))
        fd.set('OverSampling','40')
    add(fd,'Excitation',Type='0',f0='0',fc=str(loss_band) if loss_band else ('1e10' if slow else '3e10'))
    add(fd,'BoundaryCond',**{a+b:'PML_8' for a in 'xyz' for b in ('min','max')})
    cs = add(root,'ContinuousStructure',CoordSystem='0')
    mesh = add(cs,'RectilinearGrid',DeltaUnit='0.001',CoordSystem='0')
    x,y,u,v = r.core
    bounds = ((.3,10.1),(-1.2,8.6)) if r.buck else ((-2.,2.),(-1.6,1.6))
    for axis,(a,b),edges in zip('XY',bounds,((-x,u),(-y,v))):
        lines = grid(a,b,step,edges,margin)
        for direction,lo,hi,count in local_grid:
            if direction!=axis:
                continue
            old = np.fromstring(lines,sep=',')
            refined = np.sort(np.r_[old[(old<lo)|(old>hi)],np.linspace(lo,hi,count+1)])
            if min(np.diff(refined))<1e-6:
                raise ValueError('degenerate local grid')
            lines = ','.join(f'{v:.10g}' for v in refined)
        add(mesh,axis+'Lines').text = lines
    add(mesh,'ZLines').text = grid(0,r.h,step,(0,r.h),margin)
    props = add(cs,'Properties')
    def primitive(tag,name,shape='Box',priority=10,**attrs):
        obj = add(props,tag,Name=name,**attrs)
        return obj,add(add(obj,'Primitives'),shape,Priority=str(priority))
    def ends(shape,p,q):
        for i,xyz in enumerate((p,q),1):
            add(shape,'P'+str(i),**dict(zip('XYZ',map(str,xyz))))
    def rect(tag,name,p,q,**kw):
        obj,shape = primitive(tag,name,**kw)
        ends(shape,p,q)
        return obj
    material = rect('Material' if r.buck else 'DebyeMaterial','core',(x,y,0),(u,v,r.h),priority=1)
    add(material,'Property',**(dict(Epsilon='4.2',Kappa=str(2*np.pi*5e8*8.854e-12*4.2*.02))
                               if r.buck else FR.properties()))
    for i,(layer,p) in enumerate(r.sheets):
        if p.interiors:
            raise ValueError('unrepresented copper cutout')
        _,shape = primitive('ConductingSheet','cu'+str(i),'Polygon',**FR.metal()[1])
        shape.set('NormDir','2')
        shape.set('Elevation',str(layer*r.h))
        for a,b in list(p.exterior.coords)[:-1]:
            add(shape,'Vertex',X1=str(a),X2=str(b))
    for i,(a,b,rad) in enumerate(r.vias):
        _,shape = primitive('Metal','via'+str(i),'Cylinder',priority=20)
        shape.set('Radius',str(rad))
        ends(shape,(a,b,0),(a,b,r.h))
    for i,(a,b,d) in enumerate(r.ports):
        n = str(i)
        rect('LumpedElement','load'+n,a,b,Direction=str(d),R='200' if slow else '50',Caps='1',priority=30)
        if drive==i:
            rect('Excitation','src',a,b,Type='0',Excite='0,0,-1' if d==2 else '0,-1,0')
        mid = (np.array(a)+b)/2
        p,q = mid.copy(),mid.copy()
        p[d],q[d] = a[d],b[d]
        rect('ProbeBox','v'+n,p,q,Type='0',Weight='-1')
        p,q = list(a),list(b)
        p[d] = q[d] = mid[d]
        rect('ProbeBox','i'+n,p,q,Type='1',Weight='1',NormDir=str(d))
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def run(folder,r,step,**kw):
    folder.mkdir(parents=True,exist_ok=False)
    start = perf_counter()
    (folder/'route.xml').write_bytes(xml(r,step,**kw))
    with (folder/'solver.log').open('w') as log:
        subprocess.run([os.environ.get('OPENEMS_BIN','openEMS'),'route.xml','--numThreads=2'],
                       cwd=folder,stdout=log,stderr=subprocess.STDOUT,check=True,
                       timeout=3600 if kw.get('loss_band') else 1200)
    elapsed = perf_counter()-start
    (folder/'seconds').write_text(str(elapsed))
    print(folder.name,elapsed,flush=True)


def buck(key,board):
    """Load all copper from the saved M7.5 balanced design, mm."""
    from mount5 import load,pad_shape,place_geom
    from hashlib import sha256
    import csv
    src = Path(__file__).resolve().parents[3]/'docs/research/physics/buck-m75.csv'
    with src.open() as f:
        expected = next(row['sha256'] for row in csv.DictReader(f) if row['id']=='balanced')
    board = Path(board) if board else Path(__file__).with_name('balanced8.kicad_pcb')
    # KiCad saved this fixture with CRLF. Git can normalize record endings.
    if sha256(board.read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')).hexdigest()!=expected:
        raise ValueError('expected the saved M7.5 balanced board')
    b = load(board)
    pads = {(f.ref,p.number):place_geom(pad_shape(p,'F.Cu'),f.x,f.y,f.rot,f.side)
            for f in b.footprints for p in f.pads}
    copper = [[],list(pads.values())]
    for t in b.tracks:
        if t.mid:
            raise ValueError('unexpected arc')
        copper[int(t.layer=='F.Cu')].append(LineString([t.start,t.end]).buffer(t.width/2,quad_segs=4))
    vias = []
    for via in b.vias:
        vias.append((via.x,via.y,(via.drill+.020)/2))
        for layer in copper:
            layer.append(Point(via.x,via.y).buffer(via.size/2,quad_segs=4))
    # Bridge the component lands with the same copper sheet on both solvers.
    # Drive U1 across the open pad gap, keeping unused terminals open.
    out = key=='buck_output'
    for ref in (['L1','C6'] if out else [key.split('_')[1].upper()]):
        copper[1].append(union_all([pads[ref,'1'],pads[ref,'2']]).envelope)
    a,bottom = (pads['U1',n].bounds for n in (('2','3') if out else ('1','2')))
    h = b.stackup.gaps[0]
    ports = [((a[0],a[3],h),(a[2],bottom[1],h),1)]
    sheets = [(i,p) for i,layer in enumerate(copper) for p in parts(union_all(layer))]
    return Route(b.outline[0].bounds,h,sheets,vias,ports,True)


def mesh_route(r,span):
    from mesh2 import Copper,Contact,Barrel,build,Mesh
    from mount5 import si
    from shapely import affinity
    h = r.h*.001
    sheets = [Copper('board',i*h,si(p.simplify(.012)),18e-6) for i,p in r.sheets]
    barrels = [Barrel('board',(x*.001,y*.001),0.,h,rad*.001,20e-6,8)
               for x,y,rad in r.vias]
    contacts,drives,feeds = [],[],[]
    for i,(a,b,d) in enumerate(r.ports):
        # Sum the signed terminal pair and its physical closing current.
        # A 1 um separation avoids stitching the ideal port faces twice.
        tag = str(i)
        def edge(at):
            if d==2:
                return LineString([a[:2],b[:2]])
            y = (a,b)[at][1]
            return LineString([(a[0],y),(b[0],y)])
        for j in (0,1):
            contacts.append(Contact(tag+str(j),'board',h if d==1 or j else 0.,si(edge(j))))
        drives.append([(tag+'1',tag+'0'),(tag+'a',tag+'b')])
        w = b[1]-a[1] if d==2 else b[0]-a[0]
        length = b[d]-a[d]-.002
        net = 'launch'+tag
        pad = [Contact(tag+s,net,0.,si(LineString([(0,v),(w,v)])))
               for s,v in [('a',0),('b',length)]]
        m = build([Copper(net,0.,si(box(0,0,w,length)),18e-6)],pad,span=span*.001)
        xyz = m.xyz.copy()
        if d==2:
            xyz[:,:,1:] = m.xyz[:,:,:2]
            xyz[:,:,0] = 0.
        xyz += np.array(a)*.001
        xyz[:,:,d] += 1e-6
        ends = []
        for j,c in enumerate(pad):
            shape = affinity.translate(edge(j),yoff=(.001 if j==0 else -.001) if d==1 else 0.)
            ends.append(Contact(c.name,net,h if d==1 else (1e-6 if j==0 else h-1e-6),si(shape)))
        feeds.append((m,xyz,ends))
    m = build(sheets,contacts,barrels,span=span*.001)
    for feed,xyz,ends in feeds:
        m = Mesh(np.concatenate((m.xyz,xyz)),np.r_[m.sheet,feed.sheet],
                 np.r_[m.thickness,feed.thickness],m.electrodes+tuple(ends),
                 m.pads+feed.pads,m.nets+feed.nets)
    return m,drives


def peec(r,span,depth=2,*,dense=False):
    from prism import extrude
    from diffusion import cycle_field,reduce
    start = perf_counter()
    m,drives = mesh_route(r,span)
    args,_ = extrude(m,drives,depth,band=max(F),grant=1800<<20,assembly=True)
    field = (reduce if dense else cycle_field)(*args).ports
    setup = perf_counter()-start
    z = field.impedance(F)
    v = z[:,0,0]
    if len(drives)==2:
        load = z[:,1,0]/(50+z[:,1,1])
        v = np.stack([v-z[:,0,1]*load,50*load])
    return np.atleast_2d(v),dict(faces=len(m.xyz),setup=setup,seconds=perf_counter()-start)


def measured(folder,r,drive=0):
    import re
    log = (folder/'solver.log').read_text()
    allowed = ('Max. number of timesteps was reached',)
    if ET.parse(folder/'route.xml').find('FDTD').get('OverSampling')=='40':
        # These runs deliberately retain the fine mesh and inspect tail sensitivity.
        allowed += ('the timestep seems to be very small',
                    'max. number of timesteps is smaller than three times the excitation')
    if ('Time for ' not in log or 'FDTD cells' not in log or
            any('warning' in l.lower() and not any(s in l for s in allowed)
                for l in log.splitlines())):
        raise ArithmeticError('check solver warnings')
    stop = int(re.search(r'Time for (\d+) iterations',log)[1])*float(
        re.search(r'FDTD timestep is: (\S+)',log)[1])
    v,i = [np.array([phasor(folder/(prefix+str(k)),stop,F) for k in range(len(r.ports))])
           for prefix in ('v','i')]
    load = float(ET.parse(folder/'route.xml').find('.//LumpedElement').get('R'))
    if min(abs(v[drive]+load*i[drive]))<.01*max(abs(v[drive]+load*i[drive])):
        raise ArithmeticError('weak excitation')
    if len(i)==2:
        other = 1-drive
        if max(abs((v[other]+load*i[other])/(v[other]-load*i[other])))>.02:
            raise ArithmeticError('receiver mismatch')
    if min(abs(i[drive]))==0:
        raise ArithmeticError('zero drive')
    z = v/i[drive]
    if not np.isfinite(z).all():
        raise ArithmeticError('invalid spectrum')
    return z if drive==0 else z[::-1]


def folder(root,k,i):
    return root/(('via' if k=='transition' else k)+str(i))


def suite(root):
    """Regenerate the two or three mesh levels and independent controls."""
    for key in CASES:
        r = route(key)
        for i,step in enumerate((.2,.1)):
            run(folder(root,key,i),r,step)
        if key in ('transition','slot','coupled'):
            run(folder(root,key,2),r,1/15)
        if r.buck:
            run(root/(key+'_check'),r,.2,window=2.,slow=True)
            if key!='buck_c4':
                run(root/(key+'_ref'),r,.1,window=2.,slow=True)
    run(root/'reverse',route('coupled'),.1,drive=1)
    run(root/'slot_long',route('slot'),.2,window=2.)
    run(root/'slot_outer',route('slot'),.2,margin=5.)


def reference(path,r,step,**kw):
    if (path/'route.xml').read_bytes()!=xml(r,step,**kw):
        raise ValueError('openEMS geometry or launch mismatch')
    start = perf_counter()
    z = measured(path,r,kw.get('drive',0))
    elapsed = float((path/'seconds').read_text())+perf_counter()-start
    if not np.isfinite(elapsed) or elapsed<=0:
        raise ValueError('invalid time')
    return z,elapsed


def relative(a,b):
    if a.shape!=b.shape or not np.isfinite([a,b]).all() or np.any(abs(b)==0):
        raise ArithmeticError('undefined comparison')
    return float(max(abs(a/b-1).flat))


def tail_check(path):
    """Independent direct real/imaginary sums. Taper the final 35% as a sensitivity check."""
    def integrate(name):
        t,y = np.loadtxt(path/name,comments='%').T
        taper = (1+np.cos(np.pi*np.maximum(t/t[-1]-.65,0)/.35))/2
        theta = 2*np.pi*np.outer(F,t)
        return np.sum((np.cos(theta)-1j*np.sin(theta))*y*taper,axis=1)
    return integrate('v0')/integrate('i0')


def controls(root):
    r = route('slot')
    a = reference(folder(root,'slot',0),r,.2)[0]
    b = reference(root/'slot_long',r,.2,window=2.)[0]
    c = reference(root/'slot_outer',r,.2,margin=5.)[0]
    r = route('coupled')
    forward = reference(folder(root,'coupled',1),r,.1)[0]
    reverse = reference(root/'reverse',r,.1,drive=1)[0]
    checks = dict(slot_duration=relative(b,a),slot_boundary=relative(c,a),
                  reverse_transfer=relative(reverse[1],forward[1]))
    if max(checks.values())>.005:
        raise ArithmeticError(('unresolved full-wave controls',checks))
    return checks


def references(root,k,r):
    levels = [reference(folder(root,k,i),r,h) for i,h in enumerate((.2,.1))]
    diagnostic = dict(initial_mesh=relative(levels[0][0][0].imag,levels[1][0][0].imag))
    if k in ('transition','slot','coupled'):
        levels.append(reference(folder(root,k,2),r,1/15))
    if r.buck:
        coarse = reference(root/(k+'_check'),r,.2,window=2.,slow=True)
        diagnostic['initial_min_R'] = float(min(levels[0][0][0].real))
        diagnostic['longer_min_R'] = float(min(coarse[0][0].real))
        diagnostic['change_with_longer_launch'] = relative(levels[0][0][0],coarse[0][0])
        if k!='buck_c4':
            levels = [coarse,reference(root/(k+'_ref'),r,.1,window=2.,slow=True)]
    old,ref = levels[-2][0],levels[-1][0]
    if np.any(ref[0].imag<=0) or np.any(old[0].imag<=0):
        raise ArithmeticError('noninductive reference')
    diagnostic['fdtd_mesh'] = relative(old[0].imag,ref[0].imag)
    final = folder(root,k,len(levels)-1)
    if r.buck and k!='buck_c4':
        final = root/(k+'_ref')
    tapered = tail_check(final)
    diagnostic['L_taper'] = relative(tapered.imag,ref[0].imag)
    diagnostic['R_taper_ohm'] = float(max(abs(tapered.real-ref[0].real)))
    diagnostic['step_limit'] = 'Max. number of timesteps was reached' in (final/'solver.log').read_text()
    diagnostic['positive_R'] = bool(min(ref[0].real)>0)
    diagnostic['R_mesh_ohm'] = float(max(abs(old[0].real-ref[0].real)))
    if len(ref)>1:
        diagnostic['pickup_mesh'] = relative(old[1],ref[1])
    return ref,levels[-1][1],diagnostic


def model(root,key,r,span,reuse):
    file = root/f'{key}_{span}.json'
    if not reuse:
        z,timing = peec(r,span)
        file.write_text(json.dumps(dict(**timing,re=z.real.tolist(),im=z.imag.tolist()),allow_nan=False))
    data = json.loads(file.read_text())
    z = np.asarray(data['re'])+1j*np.asarray(data['im'])
    if z.shape!=(len(r.ports),len(F)) or not np.isfinite(z).all() or np.any(z[0].real<=0):
        raise ArithmeticError('invalid PEEC prediction')
    return z,data['seconds']


def compare(root,reuse=False):
    import csv
    report = dict(controls=controls(root),cases={})
    rows = []
    for k in CASES:
        r = route(k)
        ref,t,stats = references(root,k,r)
        spans = (.47,.42) if r.buck else (.34,.28)
        (coarse,_),(fine,seconds) = [model(root,k,r,h,reuse) for h in spans]
        stats.update(peec_mesh=relative(coarse[0].imag,fine[0].imag),
                     L_error=relative(fine[0].imag,ref[0].imag),
                     Z_error=relative(fine[0],ref[0]),
                     R_abs_ohm=float(max(abs(fine[0].real-ref[0].real))),
                     field_seconds=seconds,openems_seconds=t)
        stats['L_screen'] = bool(stats['positive_R'] and stats['L_error']<=.05
                                 and max(stats['peec_mesh'],stats['fdtd_mesh'],stats['L_taper'])<=.05)
        if len(ref)>1:
            stats.update(pickup_error=relative(fine[1],ref[1]),
                         pickup_peec_mesh=relative(coarse[1],fine[1]),
                         pickup_phase_deg=float(max(abs(np.angle(fine[1]/ref[1],deg=True)))))
            stats['pickup_screen'] = max(stats['pickup_error'],stats['pickup_mesh'],
                                         stats['pickup_peec_mesh'])<=.1
        for i,(a,b) in enumerate(zip(fine,ref,strict=True)):
            for f,u,v in zip(F,a,b,strict=True):
                rows.append([k,'transfer' if i else 'drive',f,u.real,u.imag,v.real,v.imag,
                             u.imag/(2*np.pi*f),v.imag/(2*np.pi*f),abs(u/v-1)])
        report['cases'][k] = stats
    with (root/'routes.csv').open('w',newline='') as file:
        out = csv.writer(file,lineterminator='\n')
        out.writerow(['id','response','Hz','peec_re_ohm','peec_im_ohm','fdtd_re_ohm',
                      'fdtd_im_ohm','peec_effective_H','fdtd_effective_H','relative_complex_error'])
        out.writerows(rows)
    (root/'routes.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    return report


def depth_control(root):
    """Isolate through-thickness sensitivity on the same coarse plane mesh."""
    r = route('plane')
    ref,_ = reference(folder(root,'plane',1),r,.1)
    samples = []
    for n in (2,4,8):
        v,info = peec(r,.65,n)
        samples.append(dict(depth=n,R_ohm=v[0].real.tolist(),seconds=info['seconds'],
                            L_error=relative(v[0].imag,ref[0].imag)))
    (root/'depth.json').write_text(json.dumps(samples,indent=2,allow_nan=False))
    return samples


def benchmark(root):
    """Serial matched reruns, including assembly, solve and readout.

    Geometry construction is common and excluded. The solvers receive
    the same polygon objects. Verify the timed answers against saved runs.
    """
    results = {}
    peec(route('plane'),.65)  # warm library imports, quadrature and JIT
    for key,i in [('plane',1),('coupled',1),('buck_c4',0)]:
        r = route(key)
        span = .42 if r.buck else .28
        step = (.2,.1)[i]
        p = root/('timing_'+key)
        start = perf_counter()
        run(p,r,step)
        value = measured(p,r)
        wall = perf_counter()-start
        old,_ = reference(folder(root,key,i),r,step)
        change = relative(value,old)
        if change>.001:
            raise ArithmeticError('timing replay mismatch')
        elapsed = []
        for _ in range(3):
            start = perf_counter()
            z,_ = peec(r,span)
            elapsed.append(perf_counter()-start)
        expected,_ = model(root,key,r,span,True)
        if relative(z,expected)>1e-7:
            raise ArithmeticError('field replay mismatch')
        results[key] = dict(openems_s=wall,peec_s=elapsed,ratio=wall/np.median(elapsed),
                            fdtd_replay_error=change,step_mm=step,span_mm=span)
        (root/'benchmark.json').write_text(json.dumps(results,indent=2,allow_nan=False))
    return results


if __name__=='__main__':
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--replay',action='store_true',help='recompute PEEC from saved openEMS trials')
    cli.add_argument('--benchmark',action='store_true',help='extra serial reruns in a fresh timing directory per case')
    opts = cli.parse_args()
    if not opts.replay:
        suite(opts.root)
    print(compare(opts.root))
    print(depth_control(opts.root))
    if opts.benchmark:
        print(benchmark(opts.root))
