# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""openEMS CLI control for the M8b broadside pair. Geometry in mm."""
from pathlib import Path
import os
import subprocess
import xml.etree.ElementTree as ET
import numpy as np


def axis(half,step,margin):
    x = list(np.linspace(0,half,round(half/step)+1))
    d = step
    while x[-1]<half+margin:
        x.append(x[-1]+d)
        d = min(d*1.35,.5)
    x.extend(x[-1]+.5*np.arange(1,10))
    return np.r_[-np.array(x[:0:-1]),x]


def write(path,step=.1,margin=4.,duration=210,build=None):
    offset,resistance,width = 2.,150.,.6
    h = .2 if build is None else build.core_mm/2
    doc = ET.Element('openEMS')
    child = ET.SubElement
    fd = child(doc,'FDTD',NumberOfTimesteps=str(round(duration/step)),endCriteria='1e-6',f_max='3e10')
    child(fd,'Excitation',Type='0',f0='0',fc='3e10')
    child(fd,'BoundaryCond',**{a+b:'PML_8' for a in 'xyz' for b in ('min','max')})
    cs = child(doc,'ContinuousStructure',CoordSystem='0')
    grid = child(cs,'RectilinearGrid',DeltaUnit='0.001',CoordSystem='0')
    for name,half in zip('XYZ',(2.,.3,h)):
        lines = axis(half,step,margin)
        if build is not None and name!='Z':
            i = np.argmin(abs(lines-(5. if name=='X' else 3.)))
            lines[i] = 5. if name=='X' else 3.
            lines[-i-1] = -lines[i]
        child(grid,name+'Lines').text = ','.join(f'{v:.10g}' for v in lines)
    props = child(cs,'Properties')
    def box(tag,name,p,q,**kw):
        item = child(props,tag,Name=name,**kw)
        shape = child(child(item,'Primitives'),'Box',Priority='10')
        for i,xyz in enumerate((p,q),1):
            child(shape,'P'+str(i),**dict(zip('XYZ',map(str,xyz))))
        return item
    if build is not None:
        properties = build.properties()
        tag = 'DebyeMaterial' if 'EpsilonDelta_1' in properties else 'Material'
        core = box(tag,'core',(-5.,-3.,-h),(5.,3.,h))
        core.find('Primitives/Box').set('Priority','1')
        child(core,'Property',**properties)
    for k,z in enumerate((-h,h)):
        metal = ('Metal',{}) if build is None else build.metal()
        box(metal[0],f'plate{k}',(-2.,-.3,z),(2.,.3,z),**metal[1])
    for k,x in enumerate((-offset,offset)):
        p,q = (x,-width/2,-h),(x,width/2,h)
        box('LumpedElement',f'load{k}',p,q,Direction='2',Caps='1',R=str(resistance))
        if k==0:
            box('Excitation','drive',p,q,Type='0',Excite='0,0,-1')
        box('ProbeBox',f'v{k}',(x,0,-h),(x,0,h),Type='0',Weight='-1')
        box('ProbeBox',f'i{k}',(x,-width/2,0),(x,width/2,0),Type='1',Weight='1',NormDir='2')
    ET.ElementTree(doc).write(path,encoding='utf-8',xml_declaration=True)


def run(root,**kw):
    root.mkdir(parents=True,exist_ok=False)
    write(root/'pair.xml',**kw)
    with (root/'solver.log').open('w') as log:
        subprocess.run([os.environ.get('OPENEMS_BIN','openEMS'),'pair.xml','--numThreads=2'],
                       cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=900,check=True)


# Distinct controls for geometry resolution, PML distance and record length.
CASES = {'wide':{},'mid':dict(step=.05),'fine':dict(step=1/30),
         'outer':dict(step=.05,margin=7.),'long':dict(duration=420)}
F = np.arange(1,41)*5e8
Z0 = 150.


def elements(n=48,panel_order=16,thickness=1e-6):
    """Use the sheet capacitance and magnetic high-frequency limit.

    Treat the two vertical port currents as a second differential pair.
    Uniform longitudinal basis, transverse redistribution, no fitted data.
    """
    from qualify8 import panel
    from diffusion import Bar,bars
    c = panel('broadside',panel_order)
    def inductance(length,gap):
        parts = [Bar(0,z,.0006,thickness) for z in (0.,gap)]
        a = bars(parts,length,np.array([[1.],[-1.]]),n,2,band=1e9,grant=900<<20)
        return float(a.ports.L[0,0])
    return float((c[0,0]-c[0,1])/2),inductance(.004,.0004),inductance(.0004,.004)


def scattering(even,odd):
    """Even and odd input admittances -> S11, S21 of a symmetric two-port."""
    a,b = [(1-Z0*y)/(1+Z0*y) for y in (even,odd)]
    return np.stack(((a+b)/2,(a-b)/2),axis=-1)


def predict(f,values,distributed=False):
    c,l,ends = values
    s = 2j*np.pi*f
    if distributed:
        # Lossless uniform line with half the port inductance at each end.
        t = np.tanh(s*np.sqrt(l*c)/2)
        z = np.sqrt(l/c)
        return scattering(1/(z/t+s*ends/2),1/(z*t+s*ends/2))
    # Symmetric pi section.
    return scattering(s*c/2,s*c/2+2/(s*(l+ends)))


def phasor(path,stop,f=F):
    # Use each original time base, including Yee's half-step current offset.
    t,y = np.loadtxt(path,comments='%').T
    dt = np.diff(t)
    if len(t)<64 or not np.isfinite([t,y]).all() or min(dt)<=0 or max(dt)*max(f)>=.5:
        raise ValueError('invalid probe trace')
    np.testing.assert_allclose(dt,dt[0],rtol=1e-6,atol=0.)
    if abs(t[-1]-stop)>1.1*dt[0]:
        raise ValueError('truncated probe trace')
    return dt[0]*(np.exp(-2j*np.pi*np.outer(f,t)) @ y)


def extract(root,f=F):
    log = (root/'solver.log').read_text()
    if ('Time for ' not in log or 'FDTD cells' not in log or
            any('warning' in line.lower() and 'Max. number of timesteps' not in line
                for line in log.splitlines())):
        raise ValueError('incomplete or suspect openEMS run')
    import re
    steps = int(re.search(r'Time for (\d+) iterations',log)[1])
    stop = steps*float(re.search(r'FDTD timestep is: (\S+)',log)[1])
    v,i,w,j = (phasor(root/p,stop,f) for p in ('v0','i0','v1','i1'))
    if min(abs(v+Z0*i))<.01*max(abs(v+Z0*i)):
        raise ArithmeticError('insufficient incident spectrum')
    # Normalize both ports by resolving symmetry channels. The second
    # physical resistor is not assumed perfectly matched on the Yee mesh.
    even,odd = (i+j)/(v+w),(i-j)/(v-w)
    S = scattering(even,odd)
    cap = even/(1j*np.pi*f)
    ind = 1/(odd*1j*np.pi*f)
    mismatch = np.max(abs((w+Z0*j)/(w-Z0*j)))
    if (not np.isfinite([even,odd,cap,ind]).all() or not mismatch<.02
            or np.max(np.sum(abs(S)**2,axis=1))>1.005):
        raise ArithmeticError('port or energy check failed')
    return S,dict(effective_fF=float(cap[0].real*1e15),effective_nH=float(ind[0].real*1e9),
                  receiver_reflection=float(mismatch),time_limit='Max. number of timesteps' in log)


def delta(a,b):
    return (np.max(abs(a-b),axis=1),abs(np.angle(a[:,1]/b[:,1],deg=True)))


def through(passed):
    # Stop at the first failed sample, even if later samples agree.
    return float(np.max(F*np.logical_and.accumulate(passed))/1e9)


def compare(root):
    import csv
    import json
    from io import BytesIO
    traces,stats = {},{}
    for key,options in CASES.items():
        expected = BytesIO()
        write(expected,**options)
        if (root/key/'pair.xml').read_text()!=expected.getvalue().decode():
            raise ValueError('stale geometry or solver settings')
        traces[key],stats[key] = extract(root/key)
    values = elements()
    control = elements(24,12,2e-6)
    if max(abs(np.array(control)/values-1))>.01:
        raise ArithmeticError('unresolved quasistatic elements')
    report = dict(runs=stats,C_F=values[0],line_H=values[1],ends_H=values[2])
    ref = traces['fine']
    columns = {'GHz':F/1e9}
    def record(key,s):
        for j,name in enumerate(('S11','S21')):
            columns[key+'_'+name+'_re'] = s[:,j].real
            columns[key+'_'+name+'_im'] = s[:,j].imag
    for key,s in traces.items():
        record(key,s)
    stable = np.ones(len(F),bool)
    budget = np.zeros((2,len(F)))
    for key,x,y in [('coarse','wide','mid'),('mesh','mid','fine'),
                    ('boundary','mid','outer'),('duration','wide','long')]:
        diff,phase = delta(traces[x],traces[y])
        columns[key+'_abs'] = diff
        columns[key+'_deg'] = phase
        report[key] = dict(max_abs=float(max(diff)),max_deg=float(max(phase)))
        if key!='coarse':
            stable &= (diff<(.02 if key=='mesh' else .005)) & (phase<1.)
            budget += np.array([diff,phase])
    report['resolved_through_GHz'] = through(stable)
    for key in ('pi','distributed'):
        s = predict(F,values,key=='distributed')
        record(key,s)
        diff,phase = delta(s,ref)
        columns[key+'_abs'] = diff
        columns[key+'_deg'] = phase
        ok = stable & (diff+budget[0]<.05) & (phase+budget[1]<3.)
        columns[key+'_pass'] = ok.astype(int)
        report[key] = dict(through_GHz=through(ok),max_abs=float(max(diff)),
                           max_deg=float(max(phase)))
    with (root/'sweep.csv').open('w',newline='') as file:
        writer = csv.writer(file,lineterminator='\n')
        writer.writerow(columns)
        writer.writerows(zip(*columns.values(),strict=True))
    (root/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    return report


if __name__=='__main__':
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--replay',action='store_true')
    args = cli.parse_args()
    if not args.replay:
        for key,options in CASES.items():
            run(args.root/key,**options)
    print(compare(args.root))
