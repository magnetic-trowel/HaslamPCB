# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reimport an M10 routing result. Check geometry before rescoring."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import numpy as np
from catalog9b import Choice,STACKS,build
from mount5 import geometry,extrude,load
from diffusion import reduce
from bench86 import condition
from real8c import REFS
from search9b import evaluate,fixtures,fronts,write

BAND = 120e6
HARMONICS = 80  # 1.35 MHz maximum clock -> 108 MHz


def check_parts(b,parts,stack):
    spec = STACKS[stack]
    if (b.stackup.source!='file' or b.stackup.copper!=['F.Cu','B.Cu'] or
            b.stackup.cu_thickness!=[spec['foil']]*2 or b.stackup.gaps!=[spec['core']] or
            b.stackup.er!=[4.2]):
        raise ValueError('unexpected board stack')
    if len(parts)!=len(b.footprints) or {f.ref for f in b.footprints}!=set(parts):
        raise ValueError('component mismatch')
    for f in b.footprints:
        p = parts[f.ref]
        if f.value!=p['value'] or f.lib_id!='M9:'+p['package']:
            raise ValueError('value or package mismatch '+f.ref)
        if len(f.pads)!=len(p['lands']) or {a.number:a.net or '' for a in f.pads}!=p['pins']:
            raise ValueError('pin mismatch '+f.ref)
        by_pin = {}
        for i,x,y,w,h in p['lands']:
            by_pin.setdefault(str(i),[]).append((x,y,w,h))
        for a in f.pads:
            targets = by_pin[a.number]
            land = next((r for r in targets if np.allclose([a.lx,a.ly,*a.size],r,rtol=0,atol=1e-6)),None)
            if a.shape!=p.get('pad_shape','rect') or land is None:
                raise ValueError('unreviewed land '+f.ref)
            targets.remove(land)
    if not b.tracks:
        raise ValueError('unrouted')


def inspect(path,parts,stack):
    check_parts(load(path),parts,stack)
    with TemporaryDirectory() as wd:
        report = Path(wd)/'drc.json'
        subprocess.run([os.environ.get('HASLAM_KICAD_CLI','kicad-cli'),'pcb','drc','--format','json',
                        '--output',str(report),str(path)],capture_output=True,check=True,timeout=90)
        drc = json.loads(report.read_text(encoding='utf-8-sig'))
    if drc['unconnected_items'] or any(x['type']!='lib_footprint_issues' for x in drc['violations']):
        raise ValueError('connectivity or DRC failure')
    return len(drc['violations'])


def port_drives(d):
    # Discrete bridge uses representative source and drain contacts.
    vin,gnd,sw = ('U1.3','U1.4','U1.5') if d.integrated else ('Q1.9','Q2.1','Q2.9')
    feed = [('J1.1',vin),(gnd,'J1.2')]
    if not d.integrated:
        feed.append(('Q1.1',sw))
    drives = [feed]
    for k in d.bank:
        j = 'J1' if k in REFS[:4] else 'J2'
        drives.append([(j+'.1',k+'.1'),(k+'.2',j+'.2')])
    drives.append([(sw,'L1.1'),('L1.2','J2.1'),('J2.2',gnd)])
    return drives


def extract(path,d,span,*,band=BAND,solver=reduce,refinement=None):
    drives = port_drives(d)
    mesh,_ = geometry(path,(),(),drives=drives,span=span)
    diagnostics = {}
    if refinement is None:
        mesh = condition(mesh)
        assembly = extrude(mesh,drives,1,band=band,eps_r=4.2,grant=4<<30,assembly=True)
        field = solver(*assembly[0]).ports
    else:
        from amr10 import adaptive
        if solver is not reduce:
            raise ValueError('adaptive refinement selects its own solver')
        result = adaptive(mesh,drives,band=band,eps_r=4.2,grant=4<<30,**refinement)
        field = result.field.ports
        diagnostics['refinement'] = dict(status=result.status,history=result.history)
    refs = REFS+d.bank[d.inputs+2:]
    size = len(refs)+3
    indices = np.array([0,*[2+refs.index(k) for k in d.bank],size-1])
    def expand(z):
        result = np.zeros((size,size))
        result[np.ix_(indices,indices)] = z
        return result
    return dict(R_ohm=expand(field.R),L_H=expand(field.L),routing=(indices,field),**diagnostics)


def feedback(folder,path,stack,span=1.6):
    payload = json.loads((folder/'circuit.json').read_text())
    d = Choice(**payload['choice'])
    parts = build(d)
    if payload['parts']!=json.loads(json.dumps(parts)):
        raise ValueError('stale circuit')
    def digest():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    sha = digest()
    warnings = inspect(path,parts,stack)
    electrical = extract(path,d,span)
    if digest()!=sha:
        raise ValueError('board changed during extraction')
    proxy = fixtures()
    boundaries = [dict(id=b['id'],points=[dict(p,**electrical) for p in b['points']])
                  for b in proxy]
    original = evaluate(d,parts,proxy,HARMONICS)
    updated = evaluate(d,parts,boundaries,HARMONICS)
    return dict(sha256=sha,stack=stack,library_warnings=warnings,span_mm=span,
                proxy=original,routed=updated,decision_changed=bool(original['reasons'])!=bool(updated['reasons']),
                uncertainty=['fixed inherited device temperatures','ambient copper resistivity',
                             'one cell through thickness','limited bandwidth','provisional lands'],
                release=False)


def compare(root,paths,dest):
    results = {}
    for key,stack,path in paths:
        name = key+'_'+stack
        if name in results:
            raise ValueError('duplicate route')
        coarse = feedback(root/key,path,stack)
        fine = feedback(root/key,path,stack,1.15)
        if fine['sha256']!=coarse['sha256']:
            raise ValueError('geometry changed between levels')
        fine['coarse'] = coarse['routed']
        fine['mesh_shift_V'] = fine['routed']['filtered_V']-fine['coarse']['filtered_V']
        fine['mesh_changed_decision'] = bool(fine['coarse']['reasons'])!=bool(fine['routed']['reasons'])
        results[name] = fine
    if not results:
        raise ValueError('no routes')
    sets = {tier:fronts({k:r[tier] for k,r in results.items()}) for tier in ('proxy','coarse','routed')}
    write(dest,dict(results=results,fronts=sets,retain_for_review=sorted(
        set().union(*(set(ids) for tier in sets.values() for ids in tier.values()))),release=False))
    return sets


if __name__=='__main__':
    import sys
    root = Path(sys.argv[1])
    paths = [(path.parent.name,path.name.split('-')[0],path)
             for path in sorted(root.glob('*/*-routed.kicad_pcb'))]
    print(compare(root,paths,root/'feedback.json'))
