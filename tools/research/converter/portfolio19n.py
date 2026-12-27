# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Benchmark adapters for two historical hosts, sharing dispatch, fields and selection."""
from pathlib import Path
import json
import os
import sys
import shutil
import numpy as np
from haslam.stage.operating import operating
from haslam.physics.pipeline import Physics, Model, Observation
from haslam.stage.opportunities import Routing, compare
from trial19f import load, filled, copy_host, drc, apply
from results19l import clear
from haslam.physics.copper_sheet import OpenCircuit, Unsupported


def context(pcb, family, pitch):
    b = load(pcb)
    fills = filled(pcb)
    if family == 'solar':
        from field19i import DRIVE
        from trial19j import SENSE
        from trial19l import antenna
        field = operating(b,fills,DRIVE,[.25]*4,pitch=pitch,sense=SENSE)
        return Routing(b,fills,DRIVE,field,('GND',),('SW1','SW2'),('FB','FBG'),
                       tuple(antenna(b)),True,(.46,.23,.16))
    if family != 'dual':
        raise ValueError(family)
    from field19d import sources
    from trial19g import ground,Distribution
    drive = {n:{k:[float(np.mean(v))] for k,v in row.items()} for n,row in sources(b)[0].items()}
    field = operating(b,fills,drive,[1.],pitch=pitch)
    noise, ac, heat, _ = ground(b,fills,pitch=pitch,adjoint=True)
    field['noise'] = noise
    profile = Distribution(b,field['samples'],field['amps'],heat,'GND',ac)
    protected = tuple({t.net for t in b.tracks if t.net.split('/')[-1].startswith(('FB','DIV','RESET','GATE'))})
    switches = tuple(n for n in drive if 'SW' in n)
    return Routing(b,fills,drive,field,('GND',),switches,protected,(),False,(.6,.3,.2),profile)


def assess(pcb, family, pitch, receipt=None):
    c = context(pcb,family,pitch)
    base = dict(watts=c.field['watts'], worst_net=max(c.field['loss'].values()))
    def solar(board,fills):
        from audit19j import extract
        from reference19m import project
        old = extract(pcb,pitch,fills)
        np.testing.assert_allclose(old['watts'],base['watts'],rtol=1e-7)
        loop = project(pcb,pitch,1.)
        yield Observation(dict(rise=old['rise'],peak=old['peak'],sense=max(old['kelvin_mv']),
                               pickup=loop['pickup'],ac=loop['ac'],gate=loop['gate']),
                          dict(reference_W=old['watts'],kelvin_mV=list(old['kelvin_mv']),
                               pickup_uV=loop['pickup']))
    def dual(board,fills):
        from trial19f import solve
        old = solve(board,fills,pitch=pitch)[0]
        np.testing.assert_allclose(sum(old.values()),base['watts'],rtol=1e-7)
        yield Observation(dict(pickup=c.field['noise']*1e6),
                          dict(reference_W=sum(old.values()),ground_V=c.field['noise']))
    model = (Model('solar_loop',solar,('rise','peak','sense','pickup','ac','gate'),
                   ('reference_W','kelvin_mV','pickup_uV')) if family=='solar' else
             Model('dual_ground',dual,('pickup',),('reference_W','ground_V')))
    physics = Physics((model,),('solar_loop' if family=='solar' else 'dual_ground',))
    metrics, = physics.augment(c.board,c.fills,[base],receipt if receipt is not None else {})
    return c,metrics


def search(src, dest, family, pitch=.65):
    dest.mkdir(parents=True,exist_ok=True)
    parent = copy_host(src,dest/'parent')
    shutil.copy(src/parent.name,parent)
    if any(drc(parent).values()) or (family=='solar' and not clear(parent)):
        raise ValueError(f'Invalid parent {src.name}')
    receipts = {"parent":{}}
    ctx, base = assess(parent,family,pitch,receipts["parent"])
    record = dict(family=family,base=base,pitch=pitch,trace={},physics=receipts,barrels=len(ctx.field['barrels']))
    def measure(name,spec):
        p = copy_host(src,dest/name)
        p.write_text(apply(parent.read_text(),spec))
        status = drc(p)
        if any(status.values()):
            return 'DRC or connectivity '+str(status)
        if family=='solar' and not clear(p):
            return 'antenna'
        try:
            child, values = assess(p,family,pitch,receipts.setdefault(name,{}))
        except (OpenCircuit,Unsupported) as e:
            return str(e) or type(e).__name__
        return child,[values]
    try:
        front,boxes = compare(ctx,[base],measure,trace=record['trace'])
        record.update(front=front,best=min(boxes,key=lambda k:boxes[k]['watts'][0]))
    finally:
        (dest/'run.json').write_text(json.dumps(record,indent=2))
    return record


def run(key):
    dest = Path(os.environ['N'])
    family = 'dual' if '-' in key else 'solar'
    src = dest.parent/'m19h'/key/'base' if family=='dual' else dest.parent/'m19m'/('solar-'+key)
    result = search(src,dest/key,family)
    print(key,result['front'],result['best'],flush=True)


def advance(job):
    root,key,name,family = job
    result = search(root/key/name,root/'second'/(key+'-'+name),family)
    print(key,name,result['front'],flush=True)


if __name__=='__main__':
    from multiprocessing import Pool
    if len(sys.argv)<2:
        raise SystemExit('Supply a host key or --advance')
    if sys.argv[1]=='--advance':
        root = Path(os.environ['N'])
        jobs = []
        for f in sorted(root.glob('*/run.json')):
            data = json.loads(f.read_text())
            if not data['trace']['complete']:
                raise ValueError('Incomplete first generation')
            jobs.extend((root,f.parent.name,k,data['family']) for k in data['front'] if k!='parent')
        if not jobs:
            raise SystemExit('No qualifying parents')
        with Pool(4) as pool:
            pool.map(advance,jobs)
    else:
        with Pool(min(len(sys.argv)-1,4)) as pool:
            pool.map(run,sys.argv[1:])
