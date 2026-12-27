# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired, reproducible regression ledger for a fixed corpus and resource policy."""
from pathlib import Path
from statistics import median
import json
import sys

POLICIES='cde'


def summarize(path,budget):
    by={}
    fixtures={}
    for line in Path(path).read_text().splitlines():
        row=json.loads(line)
        i,s=row['index'],row['seed']
        if (i,s) in by or set(row['policies'])!=set(POLICIES):
            raise ValueError('duplicate or incomplete pairing')
        if fixtures.setdefault(i,row['fixture'])!=row['fixture']:
            raise ValueError('host changed across seeds')
        by[i,s]=row['policies']
    seeds=sorted({s for i,s in by})
    if not by or len(by)!=len(seeds)*len(fixtures):
        raise ValueError('unbalanced host/seed matrix')
    if len({json.dumps(f,sort_keys=True) for f in fixtures.values()})!=len(fixtures):
        raise ValueError('duplicate host geometry and loads')
    report=dict(hosts=len(fixtures),seeds=seeds,paired=len(by),cpu_cap=budget,arms={},paired_changes={})
    values={}
    for p in POLICIES:
        ok=values[p]={k:v[p]['access_W'] for k,v in by.items()
                      if v[p]['cpu_s']<=budget and 'access_W' in v[p]}
        ts=[v[p]['cpu_s'] for v in by.values()]
        report['arms'][p]=dict(feasible=len(ok),median_cpu_s=median(ts),
                              over=sum(t>budget for t in ts),median_access_W=median(ok.values()) if ok else None)
    for p in 'cd':
        a,b=values[p],values['e']
        shared=sorted(a.keys() & b.keys())
        changes=[b[k]/a[k]-1 for k in shared]
        report['paired_changes'][p]=dict(common=len(shared),better=sum(x< -1e-9 for x in changes),
            worse=sum(x>1e-9 for x in changes),median_fraction=median(changes) if changes else None,
            lost=sorted(a.keys()-b.keys()),gained=sorted(b.keys()-a.keys()))
    return report


def regress(reference,current):
    """Flag each previously passing case that vanished, failed or worsened.
    Match actual geometry and load data in addition to the generator key.
    """
    def cases(file):
        return {(r['index'],r['seed']):r for r in map(json.loads,Path(file).read_text().splitlines())}
    prior,now=cases(reference),cases(current)
    errors=[]
    for k,r in prior.items():
        if k not in now or now[k]['fixture']!=r['fixture']:
            errors.append([*k,'missing or different fixture'])
            continue
        for p,old in r['policies'].items():
            new=now[k]['policies'].get(p,{})
            if 'access_W' in old and ('access_W' not in new or new['access_W']>old['access_W']+1e-12):
                errors.append([*k,p,'access regression'])
    return errors


def screen_cli():
    result=summarize(sys.argv[1],float(sys.argv[2]))
    if len(sys.argv)>3:
        result['regressions']=regress(sys.argv[3],sys.argv[1])
    print(json.dumps(result))
    if result.get('regressions'):
        raise SystemExit(1)


def routed_regressions(before,after):
    """Detect lost physical feasibility and losses of previously attainable
    frontier points across matched, deterministic replay suites.
    """
    lost=[]
    for key,record in before.items():
        if key not in after:
            lost.append([key,'case missing'])
            continue
        current=after[key]
        if record.get('fixture')!=current.get('fixture'):
            lost.append([key,'fixture changed'])
            continue
        for arm,baseline in record['work']['300'].items():
            now=current['work']['300'].get(arm,{})
            for old in baseline['fine']:
                def reaches(p):
                    return all(x<=y+max(1e-12,abs(y)*1e-9)
                               for x,y in zip(p['vector'],old['vector'],strict=True))
                if any(reaches(other) for other in baseline['fine']
                       if other['name']!=old['name'] and other['vector']!=old['vector']):
                    continue
                if not any(reaches(p) for p in now.get('fine',[])):
                    lost.append([key,arm,old['name'],'frontier point lost'])
    return lost


if __name__=='__main__':
    if sys.argv[1]=='--boards':
        issues=routed_regressions(*(json.loads(Path(f).read_text()) for f in sys.argv[2:]))
        print(json.dumps(issues))
        raise SystemExit(int(bool(issues)))
    screen_cli()
