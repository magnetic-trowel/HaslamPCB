# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Portable numerical evidence, excluding local paths, model bytes and logs."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from itertools import combinations
import csv,sys
import numpy as np
from report17 import analyze,read,save,require


def bundle(root):
    summary = analyze(root)
    rows = []
    for x in read(root/'check-plan.json'):
        r = read(root/'checks'/(x['name']+'-'+x['key']+'.json'))
        for p in r.get('points',[]):
            for load,z in zip(['idle','rated'],p['loads'],strict=True):
                row = dict(campaign=x['name'],key=x['key'],copper=x['copper'],mpn=r['controller'],
                           stack=r['stack'],load=load,vin=p['vin'],amps=z['amps'],mode=z['mode'])
                for label,v in [('fast',z['fast']),('full',z['full']),('spice',z['spice']['measured'])]:
                    row.update({label+'_'+k:value for k,value in v.items()})
                    if label!='spice':
                        row[label+'_cycle_efficiency'] = p[label]['cycle']['efficiency']
                rows.append(row)
    with (root/'measurements.csv').open('w',newline='') as out:
        w = csv.DictWriter(out,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    hosts = root/'hosts'
    duties = read(hosts/'duty.json')
    complete = [x for x in duties if 'points' in x]
    pairs = [(x,y) for x,y in combinations(complete,2) if x['name'].rsplit('-',1)[0]==y['name'].rsplit('-',1)[0]]
    summary['host'] = dict(policy=read(hosts/'summary.json'),audit=read(hosts/'audit.json'),
         cold=read(hosts/'cold-clock.json'),fits=[j['eligible_hosts'] for j in read(hosts/'plan.json')['jobs']],
         samples=len(complete),max_cycle_error=max(x['max_delta'] for x in complete),pairs=len(pairs),
         matches=sum(int(np.sign(x['worst']-y['worst'])==np.sign(x['screen_worst']-y['screen_worst'])) for x,y in pairs))
    for rail in ('boost','crossing'):
        best = max((x for x in complete if x['name'].startswith(rail)),key=lambda x:x['worst'])
        summary['host'][rail] = dict(name=best['name'],key=best['key'],mpn=best['controller'],
                nominal_min=best['nominal_min'],corner=min(best['points'],key=lambda x:x['efficiency']))
    summary['intake'] = read(root/'briefs.json')
    summary['buck'] = {n:read(root/'buck'/(n+'.json')) for n in ('timing','stage','eligibility','vendor17')}
    summary['sensitivity'] = read(root/'sensitivity.json')['pairs']
    save(root/'report.json',summary)
    files = ['manifest.json','report.json','measurements.csv','check-plan.json','sensitivity.json',
             'hosts/plan.json','hosts/curves.json','hosts/duty.json','buck/audit.json']
    with ZipFile(root/'acceptance.zip','w',ZIP_DEFLATED) as z:
        z.write(root.parent/'.m16aa/acceptance/manifest.json','frozen.json')
        for file in files:
            z.write(root/file,file)
        for file in sorted((root/'checks').glob('*.json')):
            z.write(file,'checks/'+file.name)
    with ZipFile(root/'acceptance.zip') as z:
        require(z.testzip() is None,'damaged archive')
    print(len(rows),'rows',len(summary['campaigns']),'campaigns')


if __name__=='__main__':
    bundle(Path(sys.argv[1]))
