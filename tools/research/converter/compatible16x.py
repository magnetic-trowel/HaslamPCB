# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Conditional physics cohort. Sample using only the frozen native envelope."""
from pathlib import Path
import sys
from study16x import fixtures,read,save,require,envelope,Fitter,run
from audit16x import verify


def compatible(d,j):
    k = j['key']
    route = read(d/(j['layout']+'.route'))
    fit = Fitter(envelope(d/(j['layout']+'.kicad_pcb'),route,read(d/(k+'.json'))['model']))
    chosen = []
    for index in range(100):
        sites,hosts = fixtures(j['rail'],j['seed'],host_seed=j['seed']*211+1000*index+int(j['rail']=='boost'))
        require(sites==j['sites'],'changed sites')
        for h in hosts:
            if fit.fit(sites[h['site']],h):
                chosen.append(h)
                if len(chosen)==24:
                    return dict(sites=sites,hosts=chosen)
    raise ValueError('insufficient eligible hosts')


def plan(root):
    import shutil
    target = root/'conditional'
    jobs = []
    for p in sorted(root.glob('*-10/frozen.json')):
        j = read(p)
        cohort = compatible(p.parent,j)
        for v in ('10','11'):
            src = p.parent.with_name(p.parent.name[:-2]+v)
            d = target/src.name
            d.mkdir(exist_ok=True,parents=True)
            save(d/'holdout.json',cohort)
            info = read(src/'frozen.json')
            save(d/'frozen.json',info)
            for k in info['keys']:
                if k==j['key'] and v=='11':
                    continue
                name = read(src/(k+'.json'))['layout']
                for file in [k+'.json',name+'.route',name+'.kicad_pcb']:
                    shutil.copyfile(src/file,d/file)
                if not (d/(k+'.audit')).exists():
                    jobs.append((d,k,cohort['sites'],cohort['hosts']))
    return jobs


if __name__=='__main__':
    run(verify,plan(Path(sys.argv[1])),int(sys.argv[2]))
