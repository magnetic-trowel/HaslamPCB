# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Enumerate both M9 templates. Separate electrical screens from release evidence."""
from dataclasses import asdict,replace
import csv
import json
from pathlib import Path
from time import perf_counter
from alternate8c import alternate
from audit8c import skyline
from catalog9b import choices,build,records,auxiliary,CLOCKS,STACKS
from circuit9 import board
from evidence8c import request
from ports9 import fixtures
from real8c import simulate,Corner,Compensation
from verify8c import HIGH,LOW
from study import brief

AXES = ('loss_W','filtered_V','partial_USD','land_mm2','divider_span_V')
SCENARIOS = [('nominal',Corner(),1),('slow',HIGH,0),('fast',LOW,2)]


def evaluate(d,parts,boundaries,n=512,reference=True,*,point_solver=simulate,scenarios=SCENARIOS):
    a = auxiliary(d,parts)
    clock = CLOCKS[d.stage,d.clock]
    network = (Compensation(divider_scale=d.scale) if d.integrated else
               Compensation(series_R=parts['R4']['ohm'],shunt_C=parts['C10']['F'],divider_scale=d.scale))
    failures = set()
    if not d.integrated and a['trip_at_typical_dcr_high_offset_A']>{'472':4.4,'562':4.2}[d.choke]:
        failures.add('trip exceeds 30 percent bias curve at typical DCR')
    if a['enable_V'][0]<1.28 or a['enable_V'][1]>4 or a.get('boot_sag_V',0)>.5:
        failures.add('auxiliary voltage')
    cases = []
    if not boundaries or not scenarios:
        raise ValueError('no geometry evidence or scenarios')
    for b in boundaries:
        if sorted(p['vin'] for p in b['points'])!=[11,13,15]:
            raise ValueError('missing line')
        for scenario,c,index in scenarios:
            if d.choke=='562':
                c = alternate(c)
            elif d.choke=='222':
                c = replace(c,nominal_uH=2.2,dcr=.015 if c.dcr==HIGH.dcr else .0135)
            if isinstance(index,tuple):
                num,den = index
                if not 0<=num<=den or den<=0:
                    raise ValueError('invalid clock fraction')
                fs = (clock[0]+(clock[-1]-clock[0])*num/den)*1e3
            else:
                fs = clock[index]*1e3
            if not d.integrated and fs!=c.fs:
                raise ValueError('oscillator mismatch')
            for r in b['points']:
                if not d.integrated:
                    r = dict(r,sense_tau_s=parts['R10']['ohm']*parts['C15']['F'],point_id=id(r))
                v = point_solver(r,c,n,reference,network=network,population=d.bank,
                                 integrated_hz=fs if d.integrated else None)
                vin = r['vin']
                extra = vin**2/(parts['R7']['ohm']+parts['R8']['ohm'])
                reasons = []
                if d.integrated:
                    if v['cout_F']<(15e-6 if d.clock==500 else 10e-6):
                        reasons.append('effective C')
                    if scenario=='nominal' and v['ripple_A']<.3:
                        reasons.append('minimum current ripple')
                    if v['duty']/fs<70e-9 or (1-v['duty'])/fs<140e-9:
                        reasons.append('pulse width')
                    if v['peak_A']>a['high_trip_min_A'] or v['peak_A']-v['ripple_A']>a['low_trip_min_A']:
                        reasons.append('internal current limit')
                else:
                    if v['phase_deg']<=0 or (v['gain_dB'] is not None and v['gain_dB']<=0):
                        reasons.append('nonpositive stability margin')
                    if v['crossings']!=1:
                        reasons.append('unresolved multiple crossings')
                    rd = c.dcr*(1+.00393*(r['temperature_C']['L1']-25))
                    v['trip_min_A'] = (.99*parts['R11']['ohm']*9.5e-6-.005)/rd
                    if v['sensed_peak_A']>=v['trip_min_A']:
                        reasons.append('hot DCR trip')
                v['watts']['auxiliary'] = extra
                v['loss_W'] += extra
                v['efficiency'] = 5/(5+v['loss_W'])
                cases.append(dict(v,boundary=b['id'],scenario=scenario,reasons=reasons))
                failures.update(reasons)
    costs = records(parts)
    metrics = dict(loss_W=max(v['loss_W'] for v in cases),
                   filtered_V=max(v['ripple_V'] for v in cases),
                   wide_V=max(v['wide_V'] for v in cases),peak_A=max(v['peak_A'] for v in cases),
                   partial_USD=costs['partial_USD'],divider_span_V=a['divider_V'][1]-a['divider_V'][0],
                   land_mm2=sum(w*h for p in parts.values() for _,_,_,w,h in p['lands']))
    if not d.integrated:
        metrics.update(phase_deg=min(v['phase_deg'] for v in cases),
                       gain_dB=min((v['gain_dB'] for v in cases if v['gain_dB'] is not None),default=None),
                       max_cross_ratio=max(v['fc_Hz']/v['fs_Hz'] for v in cases),
                       min_cross_Hz=min(v['fc_Hz'] for v in cases))
    warnings = ['wideband convergence', 'proxy temperatures', 'partial sourcing']
    if d.integrated:
        warnings += ['internal compensation unverified','assumed bridge switching charge and timing']
        if d.choke=='562':
            warnings.append('off-table inductance requires loop verification')
    else:
        warnings.append('cold trip, saturation and fault protection unverified')
    return dict(metrics,choice=asdict(d),reasons=sorted(failures),warnings=warnings,cases=cases,auxiliary=a,
                stability='unknown' if d.integrated else 'averaged',release=False)


def fronts(scores):
    result = {}
    for group in ('integrated','discrete','common'):
        axes = AXES+(('phase_deg','min_cross_Hz') if group=='discrete' else ())
        vectors = {k:[(-1 if a not in AXES else 1)*s[a] for a in axes] for k,s in scores.items()
                   if not s['reasons'] and group in ('common',s['choice']['stage'])}
        result[group] = sorted(skyline(vectors))
    return result


def write(path,data):
    path.write_text(json.dumps(data,allow_nan=False,indent=1)+'\n',encoding='utf-8')


def export(folder,d,study,score):
    parts = build(d)
    info = records(parts)
    folder.mkdir(parents=True)
    with (folder/'bom.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['ref','value','package','mpn','unit_USD','observed_stock','status'])
        for ref,p in parts.items():
            src = info['sources'].get(p['mpn'],{})
            w.writerow([ref,p['value'],p['package'],p['mpn'],src.get('unit_USD'),
                        src.get('stock'),src.get('status','unselected')])
    for k,stack in STACKS.items():
        (folder/(k+'.kicad_pcb')).write_text(board(parts,info['nets'],**stack))
    questions = request()['questions']
    if d.integrated:
        questions = [q for q in questions if q['id']!='fet']
        for q in questions:
            if q['id']=='controller':
                q['question']='Supply TPS62933 internal compensation, switching loss and limit evidence.'
            q['refs'] = [k for k in q['refs'] if k in parts]
    write(folder/'circuit.json',dict(schema='haslam.buck-circuit/2',release=False,stage='unrouted',
          intentional_open={'U1.1':'500 kHz RT'} if d.integrated and d.clock==500 else {},
          unreviewed_lands=[k for k,v in parts.items() if not v['mpn']],
          clock_kHz=dict(zip(('low','nominal','high'),CLOCKS[d.stage,d.clock])),
          required=study['required'],choice=asdict(d),parts=parts,stacks=STACKS,questions=questions,
          stability=score['stability'],warnings=score['warnings'],auxiliary=score['auxiliary'],**info))
    write(folder/'cases.json',score['cases'])


def search(out,study,n=512,reference=True):
    if study.get('schema')!='haslam.buck-study/1' or study.get('required')!=dict(
            topology='single_nonisolated_synchronous_buck',vin_V=[11,15],vout_nominal_V=3.32,power_out_W=5):
        raise ValueError('unsupported study')
    if out.exists() and any(out.iterdir()):
        raise ValueError('use an empty output directory')
    out.mkdir(parents=True,exist_ok=True)
    start = perf_counter()
    rows,options = {},{d.key:d for d in choices()}
    boundaries = fixtures()
    for k,d in options.items():
        rows[k] = evaluate(d,build(d),boundaries,n,reference)
    seconds = perf_counter()-start
    sets = fronts(rows)
    selected = sorted(set().union(*sets.values()))
    for k in selected:
        export(out/k,options[k],study,rows[k])
    for s in rows.values():
        s['failures'] = [[r['boundary'],r['scenario'],r['vin'],r['reasons']]
                         for r in s.pop('cases') if r['reasons']]
    result = dict(schema='haslam.buck-search/2',required=study['required'],release=False,
                  unresolved=study.get('unresolved',[]),fronts=sets,axes=AXES,seconds=seconds,
                  boundaries=[b['id'] for b in boundaries],harmonics=n,reference=reference,
                  unsupported=['integrated loop margin and switching parameters',
                               'complete pricing and availability','actual temperatures and raw spikes',
                               'production footprints and stack qualification'],scores=rows)
    write(out/'search.json',result)
    with (out/'ranking.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['candidate','fronts','reasons','stability',*AXES,'peak_A','wide_V'])
        for k,v in rows.items():
            w.writerow([k,'|'.join(g for g,ids in sets.items() if k in ids),'|'.join(v['reasons']),
                        v['stability'],*[v[a] for a in AXES],v['peak_A'],v['wide_V']])
    print(len(rows),sum(not s['reasons'] for s in rows.values()),round(seconds,2),
          {k:len(v) for k,v in sets.items()})
    return result


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--study',type=Path)
    parser.add_argument('--screen',action='store_true')
    args = parser.parse_args()
    search(args.output,brief(args.study),128 if args.screen else 512,not args.screen)
