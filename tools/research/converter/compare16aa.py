# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold candidate replay and separate two-state efficiency comparison."""
from pathlib import Path
import sys
from compare16z import summarize,stats,sample,run,save,read,require,audit,report
from joint16 import export
from attach16r import group


VERSIONS = ('12','13','14')


def replay(job):
    d,k = job
    path = d/(k+'.direct')
    if not path.exists() or read(path)['full']['duty'].get('unknown')=='requires discontinuous conduction or unqualified mode':
        r = read(d/'race.json')
        board = export(d,k)
        row, = group(d,[k],r['sites'],[r['host']],audit=True,all_modes=True,
                     only_full=False,accelerate=False,duty={})['rows']
        require(row['pose']==r['bank'][k]['pose'] and not row['full']['flags'],'failed cold confirmation')
        save(path,dict(row,board=board['board'],sha=board['sha']))
    return d.name,k


def duty(root,jobs):
    rows = []
    for d,k in jobs:
        x = read(d/(k+'.direct'))
        m = read(d/(k+'.json'))['model']
        full = x['full']['duty']
        row = dict(name=d.name,key=k,controller=m['card']['mpn'],**full)
        if 'points' in full:
            row['screen_worst'] = x['fast']['duty']['worst']
            for pt in row['points']:
                pt.setdefault('idle_mode','forced PWM')
            fast = x['fast']['duty']
            row['max_delta'] = max(abs(a['efficiency']-b['efficiency'])
                for a,b in zip(full['points'],fast['points'],strict=True))
        rows.append(row)
    save(root/'duty.json',rows)
    print('Duty checks',len(rows),sum('points' in r for r in rows))


def draw_cycle(root):
    from winners16r import render
    from zipfile import ZipFile,ZIP_DEFLATED
    winners = {}
    for rail,label in [('boost','Boost'),('crossing','Buck-boost')]:
        candidates = [x for x in read(root/'duty.json') if x['name'].startswith(rail+'-') and 'points' in x]
        if not candidates:
            return
        best = max(candidates,key=lambda x:x['worst'])
        d,k = root/best['name'],best['key']
        j = read(d/'race.json')
        x = read(d/(k+'.direct'))
        route = read(d/(read(d/(k+'.json'))['layout']+'.route'))
        winners[rail+'-cycle'] = dict(name=d.name,id=k,layout=route['name'],board=x['board'],sha=x['sha'],pose=x['pose'],
                controller=best['controller'],spec=j['spec'],condition=j['host'],host=j['host']['site'],
                stack=route['stack'],label=label+'   M16o.'+str(j['arm']),resources=j['bank'][k]['resources'],
                full=x['full']['metrics'],duty=min(best['points'],key=lambda z:z['efficiency']))
    render(root,'Sample',winners=winners,roles=[('cycle','Best cycle efficiency',1)])
    save(root/'cycle.json',winners)
    with ZipFile(root/'winners.zip','a',ZIP_DEFLATED) as archive:
        for tag,x in winners.items():
            archive.write(root/x['name']/x['board'],tag+'.kicad_pcb')
        for name in ('cycle.png','cycle.json'):
            archive.write(root/name,name)


def main(root,workers):
    result,_ = summarize(root,arms=VERSIONS)
    save(root/'summary.json',stats(root,result['cases'],VERSIONS))
    jobs = sample(root,result['cases'],hosts=(0,1))
    run(replay,jobs,workers)
    audit(root,jobs)
    duty(root,jobs)
    report(root,VERSIONS,sampled=True)
    draw_cycle(root)


if __name__=='__main__':
    main(Path(sys.argv[1]),int(sys.argv[2]))
