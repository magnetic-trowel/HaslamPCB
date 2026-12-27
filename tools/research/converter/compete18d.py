# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Automatic part competition and materialization of electrically scored substitutions."""
from contextlib import redirect_stdout
import sys
from audit18d import cohort,candidates,run as audit
import cell18d as cell
import fly18d as fly
import pair18d as pair
from run18c import normalize
from starts18d import setup
from layout14 import file_hash
from board15 import load
from kit13 import read,save,digest
from catalog13 import require
from study16d import timed


def materialize(base,dest,s,b,x):
    d,part = x['design'],x['part']
    v = s['vout_V']
    if 'uH' in d:
        p,_ = cell.bom(part,v,d['uH'])
        orig,_ = cell.bom(b['part'],v,4.7 if b['part']==cell.ADI else 2.2)
    else:
        ti = part in fly.TI
        p = pair.parts(d,v,part)
        orig = pair.parts(b['template'],v,fly.TI[0] if ti else fly.LT[0])
        p['D2']['value'] = str(d['clamp_V'])+'V clamp'
    src = base/b['board']
    require(file_hash(src)==b['layout']['sha'],'modified board')
    text = src.read_text(encoding='utf8')
    for k,old in orig.items():
        require(p[k]['pins']==old['pins'] and p[k]['lands']==old['lands'],'substitution requires rerouting')
        if old['value']!=p[k]['value']:
            token = '(property "Value" "'+old['value']+'"'
            require(text.count(token)==1,'ambiguous value '+k)
            text = text.replace(token,'(property "Value" "'+p[k]['value']+'"')
        if old['package']!=p[k]['package']:
            text = text.replace('"M9:'+old['package']+'"','"M9:'+p[k]['package']+'"')
    dest.write_text(text,encoding='utf8')
    for f in load(dest).footprints:
        require({a.number:a.net for a in f.pads}==p[f.ref]['pins'],'terminal mismatch')
        if f.ref=='T1':
            pads = {str(i):(x,y,w,h) for i,x,y,w,h in p['T1']['lands']}
            require(len(f.pads)==len(pads) and all(
                max(abs(u-v) for u,v in zip((pad.lx,pad.ly,*pad.size),pads[pad.number]))<1e-5
                for pad in f.pads),'winding land pattern mismatch')
    if 'uH' not in d:
        fly.validate(dest,p,b['host'],b['gap'])
    from review18e import check,snapshot
    check(snapshot(dest),part,d,v,final=True)
    return p


def sensitivity(x):
    if 'uH' not in x['design']:
        return {}
    from packet18e import minimum_capacitance
    params = cell.card(x['part'])['params']
    c = minimum_capacitance(x['design'],params['reference_V']['typ'],params['burst_peak_A']['typ'])
    return dict(min_first_pulse_uF=c,assumed_effective_uF=10.)


def choices(base,selection=1):
    boards,plans = cohort(base)
    items,front,best = candidates(base,boards,plans)
    report = read(base/'audit.json')
    # Historical ledgers sorted tied controller vectors by process-dependent
    # set iteration. Validate membership, then compare the deterministic order.
    require(len(report['front'])==len(front) and set(report['front'])==set(front),'changed frontier')
    require('selection' in report,'rerun M18e screening before exporting legacy competition results')
    ranking = report['selection']
    from select18e import select
    require(ranking==select(base,boards,items,report['spec'],pair.OBJECTIVES if plans else cell.AXES_C),
            'changed selection')
    front = ranking['front']
    keys = ([k for k in items if k not in ranking['held']] if selection=='all'
            else front if selection=='front' else front[:selection])
    result = []
    dest = base/'alternatives'
    dest.mkdir(exist_ok=True)
    verified = {x['key'] for x in report.get('checks',[])}
    for k in keys:
        x = items[k]
        b = boards[k.split('|')[0]]
        path = dest/(digest(k)[:16]+'.kicad_pcb')
        p = materialize(base,path,report['spec'],b,x)
        note = 'Controller startup and actual efficiency require confirmation.'
        if x['part'] in cell.DD and x['design']['uH']!=2.2:
            note = ('Inductor transfer depends on assumed energy per pulse. A 4.7 uH low-line simulation '
                    'failed to regulate with peak-only reset. Verify the actual reset law before selection.')
        result.append(dict(id=k,part=x['part'],metrics=x['metrics'],sensitivity=sensitivity(x),spice_conduction=k in verified,uncertainty=note,
                           board=path.relative_to(base).as_posix(),sha=file_hash(path),
                           bom={ref:a['value'] for ref,a in p.items()}))
    return dict(choices=result,front=len(front),held=ranking['reasons'],ranking='stress_loss_W',
                stress=('Continuous bias and twice the core loss prior' if plans else
                        '4.41 point curve stress and worse of event scaling or constant overhead'),
                status='research' if front else 'no supported design',release=False,
                scope='Nominal 25 C. Shared footprint substitutions, typical losses. Verify stock and all production parts.',
                caveats='Family curve transfer and switching overhead uncertain. SPICE checks conduction only. '
                        'Doubled terminals assume equal sharing. No isolation qualification. '
                        'First-pulse reachability uses nominal capacitance. Stress cases are not statistical bounds.')


def run(raw,out,count,workers,seed):
    s = normalize(raw)
    require(count>0 and workers>0 and seed>=0,'invalid budget')
    with redirect_stdout(sys.stderr):
        if s['isolated']:
            setup(out,s,count,seed)
            _,clock = timed(lambda:pair.run(out,workers,count))
            save(out/'winding-clock.json',clock)
        else:
            require('host' not in s and 'corridor_mm' not in s and
                    1.8<=s['vout_V']<=1.81 and 1.6<s['vin_V'][0]<=s['vin_V'][1]<=5.5 and
                    all(.001<=r['power_W']/s['vout_V']<=.1 for r in s['profile']),
                    'outside M18d 1.8 V curve domain')
            _,clock = timed(lambda:cell.run(out,s,count,workers,seed))
            save(out/'clock.json',clock)
        audit(out,workers)
    save(out/'competition-profile.json',raw)
    return choices(out)
