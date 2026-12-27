# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M17b weighted acceptance campaigns."""
import sys,hashlib,json,re
from pathlib import Path
from study16q import fixtures,search,timed,read,save,require

from stage15 import request_spec
from brief17 import create,control,library,selection,inspect_job
from study17 import RAILS,spec

SHA = 'cc9466b15f5a9a2637f74145188853b0750c005d3cc2b16f72b6a5d298517361'


def verify(root):
    raw = (root/'freeze.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest()==SHA,'holdout changed')
    return json.loads(raw)


def submit(folder,text):
    # Bounded offline stand-in for the research agent. No access to answer key.
    if folder.exists():
        report,data = inspect_job(folder)
        require(data['request']['brief']==text,'cached request mismatch')
        return report,data['request']
    project = create(text,folder)
    kind = 'buck_boost' if 'buck-boost' in text else 'boost' if 'boost' in text else 'buck'
    stage = kind!='buck'
    refs = selection(stages=stage)
    if stage:
        refs = {k:{n:x for n,x in d.items() if n in ('tps61088','tps55340','ltc3119')} for k,d in refs.items()}
    data = dict(control(project['id'],library()),**refs)
    request = data['request']
    cases = {}
    values = dict(topology=kind) if 'buck' in text or 'boost' in text else {}
    volts = re.findall(r'([0-9.]+) *(m?)V\b',text.replace('–',' V to '))
    def si(n,u):
        return float(n)/1000 if u else float(n)
    if len(volts)>=2 and 'both' not in text:
        values['vin_V'] = sorted(si(*x) for x in volts[:2])
    if 'both' in text or 'only' in text:
        values['other'] = text
    if 'TPS61088' in text:
        values['controller'] = 'TPS61088'
    if len(volts)==3:
        out = values['vout_nominal_V'] = si(*volts[2])
        current = values['current_out_A'] = si(*re.search(r'at ([0-9.]+) *(m?)A',text).groups())
        levels = [out*current]
        idle = re.search(r'at ([0-9.]+) *(m?)W(?: output)? for ([0-9.]+)%',text)
        if idle:
            levels.insert(0,si(idle[1],idle[2]))
            frac = float(idle[3])/100
            request['operating_profile'] = [dict(power_W=p,fraction=f) for p,f in zip(levels,[frac,1-frac])]
        for i,v in enumerate(values['vin_V']):
            for j,p in enumerate(levels):
                cases[f'state{j}_{i}'] = dict(input='input',output='output',vin_V=v,vout_V=out,power_W=p)
    request.update(brief=text,requirements={k:dict(value=x,quote=text) for k,x in values.items()},
                   scenarios=cases,assumptions=['Steady endpoints at 25 C','Generic buck implemented synchronously'],
                   search_scope='Reviewed catalog')
    for k,x in data.items():
        save(folder/(k+'.json'),x)
    return inspect_job(folder)[0],request


def intake(root,m,*,light_load="M17b"):
    reports = []
    for i,b in enumerate(m['briefs']):
        report,r = submit(root/'research'/str(i),b['brief'])
        ok = report['status']=='research_ready'
        if ok:
            s = request_spec(r,light_load=light_load)
            expected = spec(b)
            if b['family']=='stepdown':
                expected['topology'] = 'buck'
            require(all(s[k]==v for k,v in expected.items()) and s['profile'][0]==dict(power_W=.1,fraction=.95),'intent changed')
            report['spec'] = s
        print(i,report['status'],report['eligible'],report['issues'][:2],report['blockers'])
        reports.append(report)
    save(root/'briefs.json',reports)
    return reports


def run(root,*,frozen=None):
    root.mkdir(exist_ok=True,parents=True)
    m = verify(root) if frozen is None else frozen
    jobs = {}
    reports = intake(root,m,light_load="M17b" if frozen is None else "M17c")
    require(all(('scenario' in b)==(r['status']=='research_ready') for b,r in zip(m['briefs'],reports,strict=True)),'acceptance intake mismatch')
    for seed in m['seeds']:
        for i,b in enumerate(m['briefs']):
            if b['family'] not in RAILS or b['variant']:
                continue
            rail,_ = RAILS[b['family']]
            sites,hosts = fixtures(rail,seed,host_seed=m['host_factor']*seed)
            jobs[f'{rail}-{seed}-portfolio'] = dict(rail=rail,sites=sites,hosts=hosts,spec=reports[i]['spec'],
                options=dict(eligible=reports[i]['eligible'],workers=m['workers'],batch=m['workers'],variants=4,budget=m['attempts'],seed=seed,relax=10,
                             evaluation='portfolio',seconds=m['seconds'][rail]))
    save(root/'manifest.json',jobs)
    for name,j in jobs.items():
        d = root/name
        if (d/'timing.json').exists():
            continue
        sites = [dict(s,cases=[h for h in j['hosts'] if h['site']==i],revision=2) for i,s in enumerate(j['sites'])]
        result,clock = timed(lambda:search(j['spec'],d,sites=sites,**j['options']))
        save(d/'timing.json',clock)
        print(name,len(result['records']),len(result['front']),clock,flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]))
