# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run identical packet validation, synthesis and routing for a batch of rail specifications."""
from pathlib import Path
import sys
import re
from time import perf_counter
from kit13 import library,control,create,save,read,ROOT
from validate13 import inspect_job
from catalog13 import selection,require


def prepare(job,spec):
    lo,hi = spec['vin_V']
    out = spec['vout_nominal_V']
    k,unit = ('current_out_A','A') if 'current_out_A' in spec else ('power_out_W','W')
    quotes = dict(topology='single nonisolated synchronous buck',vin_V=f'{lo}–{hi} V',
                  vout_nominal_V=f'{out} V',**{k:f'{spec[k]} {unit}'})
    brief = f"Design a {quotes['topology']} converter for {quotes['vin_V']} in and {quotes['vout_nominal_V']} out at {quotes[k]}."
    project = create(brief,job)
    response = dict(control(project['id'],library()),**selection())
    req = response['request']
    req.update(brief=brief,assumptions=['Steady full load at 25 C'],search_scope='Reviewed catalog',
               requirements={q:dict(value=v,quote=quotes[q]) for q,v in dict(spec,topology='single_nonisolated_synchronous_buck').items()},
               scenarios={'full':dict(input='input',output='output',vin_V=lo,vout_V=out,
                                      **{('current_A' if unit=='A' else 'power_W'):spec[k]})})
    for key,val in response.items():
        save(job/(key+'.json'),val)
    return inspect_job(job)


def audit(out,specs):
    from replay13 import execute
    summary = {}
    require(isinstance(specs,dict) and specs,'expected named rails')
    for name,spec in specs.items():
        require(re.fullmatch('[a-zA-Z0-9_-]+',name) and
                set(spec) in ({'vin_V','vout_nominal_V',load} for load in ('current_out_A','power_out_W')),
                'invalid rail name or fields')
        start = perf_counter()
        job = out/name
        report,data = prepare(job,spec)
        print(name,report['status'],report['eligible'],report['excluded'],report['issues'][:2],flush=True)
        entry = dict(status=report['status'],excluded=report['excluded'],blockers=report['blockers'],intake_s=perf_counter()-start)
        if report['eligible']:
            dest = job/'run'
            start = perf_counter()
            run = execute(job,data,report,dest)
            require(set(run['results'])==set(report['eligible']),'incomplete comparison')
            entry.update(solve_s=perf_counter()-start,results={})
            for key,stats in run['results'].items():
                board = read(dest/(key+'.json'))
                results = list(stats['metrics'].values())
                entry['results'][key]=dict(conditions=stats['conditions'],routes=stats['routes'],
                    graph=board['graph']['scenario_sha256'],checks=board['checks'],
                    nominal=[r for i,r in board['rows'] if i==0 and r['card']=='nominal'],
                    reasons=[x['reasons'] for x in results],metrics=results[0]['metrics'])
        summary[name]=entry
        save(out/'audit.json',summary)
    return summary


if __name__=='__main__':
    audit(Path(sys.argv[1]),read(Path(sys.argv[2]) if len(sys.argv)>2 else ROOT/'rails14.json'))
