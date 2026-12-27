# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproject archived measurements without solving again or prescribing tradeoffs."""
import csv
import json
from pathlib import Path
import numpy as np
from audit8c import match,skyline
from evolve10 import Choice,write,digest
from pareto10 import prune

MIN = ('loss_W','filtered_V','wide_V','peak_A','partial_USD','land_mm2','length_mm','vias','pour_mm2')
MAX = ('phase_deg','gain_dB','min_cross_Hz','trip_margin_A')
VIEWS = dict(electrical=('loss_W','filtered_V'),
             layout=('loss_W','filtered_V','length_mm','vias'),
             joint=('loss_W','filtered_V','partial_USD','phase_deg','gain_dB','min_cross_Hz'))


def project(records,axes):
    if not axes or set(axes)-set(MIN+MAX):
        raise ValueError('select known objectives')
    vectors = {}
    for k,r in records.items():
        if r['reasons']:
            continue
        if not all(r[a] is not None and np.isfinite(r[a]) for a in axes):
            raise ValueError('missing or non-finite objective')
        vectors[k] = [r[a] if a in MIN else -r[a] for a in axes]
    return vectors


def read(out,count=18,screen='fast',screen_only=False):
    records = {'fast':{}} if screen_only else {'fast':{},'full':{}}
    times = {key:[] for key in records}
    hashes = set()
    for i in range(count):
        a = json.loads((out/f'p{i:02d}.json').read_text())
        if len(a['pair'])!=2:
            raise ValueError('incomplete pair')
        for side,r in enumerate(a['pair']):
            path = out/(r['id']+'.kicad_pcb')
            if (r['id']!=f'p{i:02d}-{side}' or digest(path)!=r['sha'] or r['sha'] in hashes):
                raise ValueError('duplicate or changed board')
            hashes.add(r['sha'])
            for mode in records:
                data = r[screen if mode=='fast' else mode]
                times[mode].append(data['seconds'])
                for v in data['rows']:
                    d = Choice(**v['choice'])
                    key = f"{r['id']}-{d.series}-{d.shunt}"
                    if key in records[mode] or len(v['cases'])!=27 or any(
                        v['choice'][k]!=val for k,val in a['choice'].items() if k not in ('series','shunt')):
                        raise ValueError('inconsistent joint evaluation')
                    records[mode][key] = dict(v,id=key,board=r['id'],sha=r['sha'],length_mm=a['length'],
                                              vias=a['vias'],pour_mm2=r['area'],stack=a['stack'])
    if len(records['fast'])!=count*12 or any(r.keys()!=records['fast'].keys() for r in records.values()):
        raise ValueError('missing component comparisons')
    return records,times


def assess(records,times,views):
    x,y = records['fast'],records['full']
    screens,refs = map(np.array,(times['fast'],times['full']))
    stats = dict(count=len(y),fast_s=sum(screens),full_s=sum(refs),wins=int(sum(screens<refs)),
                 speedup=sum(refs)/sum(screens),fronts={},errors={},directions={})
    for view,axes in views.items():
        a,b = project(x,axes),project(y,axes)
        stats['fronts'][view] = dict(match(a,b),axes=axes,ids=sorted(skyline(b)))
        # Rescore all tied variants of the first two screen fronts together.
        # This is a workload replay. Only the exhaustive result is authoritative.
        first = prune(a)
        if first!=skyline(a):
            raise ArithmeticError('pruning differs from exhaustive oracle')
        stats['fronts'][view]['surviving_boards'] = len({x[k]['board'] for k in first})
        second = prune({k:v for k,v in a.items() if k not in first})
        boards = {x[k]['board'] for k in first|second}
        selected = {k:v for k,v in b.items() if y[k]['board'] in boards}
        stats['fronts'][view]['two_layers'] = dict(match(selected,b),boards=len(boards))
    for axis in ('loss_W','filtered_V','peak_A','wide_V','phase_deg','gain_dB'):
        ref = np.array([y[k][axis] for k in y])
        diff = abs(ref-[x[k][axis] for k in y])
        stats['errors'][axis] = dict(absolute=np.percentile(diff,[50,95,100]).tolist(),
                                     percent=np.percentile(100*diff/abs(ref),[50,95,100]).tolist())
    # Count each physical pair once for PWM metrics unaffected by compensation.
    for axis in ('loss_W','filtered_V','phase_deg','gain_dB'):
        pairs = [(k,k.replace('-0-','-1-',1)) for k in y if k[4]=='0' and
                 (axis in MAX or k.endswith('-1000-68'))]
        if axis in MAX:
            pairs += [(k,k.replace('-820-','-1200-')) for k in y if '-820-' in k]
        def delta(rows):
            return np.array([rows[b][axis]-rows[a][axis] for a,b in pairs])
        df,dr = delta(x),delta(y)
        stats['directions'][axis] = dict(pairs=len(pairs),correct=int(sum(df*dr>0)),
                                          ties=int(sum(dr==0)),worst_missed=float(max(abs(dr[df*dr<=0]),default=0)))
    return stats


def report(out,axes=()):
    records,times = read(out)
    views = dict(VIEWS)
    if axes:
        views['custom'] = axes
    stats = assess(records,times,views)
    if 'pilot' in json.loads((out/'p00.json').read_text())['pair'][0]:
        stats['pilot'] = assess(*read(out,screen='pilot'),views)
        stats['coarse'] = assess(*read(out,screen='coarse'),views)
    stats['minimize'],stats['maximize'] = MIN,MAX
    write(out/'tradeoffs.json',stats)
    with (out/'joint.csv').open('w',newline='') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['id','board','sha','circuit','stack','flags',*views,*MIN,*MAX,
                         *['screen_'+a for a in MIN+MAX]])
        for k,v in records['full'].items():
            writer.writerow([k,v['board'],v['sha'],Choice(**v['choice']).key,v['stack'],'|'.join(v['reasons']),
                             *[k in stats['fronts'][name]['ids'] for name in views],
                             *[records[m][k][a] for m in ('full','fast') for a in MIN+MAX]])
    return stats


if __name__=='__main__':
    import sys
    print(report(Path(sys.argv[1]),sys.argv[2:])['fronts'])
