# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Export reviewed layouts and retain the held population in the evidence."""
from sys import argv
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from report18d import render,NAMES
from compete18d import sensitivity,materialize,read,save,cohort,candidates,file_hash,require


def package(root,names):
    out = root/'boards'
    out.mkdir(exist_ok=True)
    rows,evidence = [],{}
    for name in names:
        base = root/name
        boards,plans = cohort(base)
        items,front,_ = candidates(base,boards,plans)
        a = read(base/'audit.json')
        rank = a['selection']
        win = rank['front'][0]
        keys = [win]
        nominal = min(rank['front'],key=lambda k:items[k]['metrics']['loss_W']) if not plans else front[0]
        if name=='cell':
            used = {items[win]['part']}
            for k in rank['leaders'].values():
                if items[k]['part'] not in used:
                    used.add(items[k]['part'])
                    keys.append(k)
        elif nominal!=win:
            keys.append(nominal)
        result = dict(spec=a['spec'],winner=win,nominal=nominal,raw=front[0],
            attempts=a['attempts'],distinct=a['distinct'],assignments=len(items),
            eligible=rank['eligible'],held=rank['reasons'],front_size=len(rank['front']),
            seed=read(base/'input.json')['seed'],exports={},
            clock=read(base/('winding-clock.json' if plans else 'clock.json')))
        for i,key in enumerate(keys):
            require(any(r['key']==key for r in a['checks']),'unverified export')
            x = items[key]
            b = boards[key.split('|')[0]]
            path = out/f'{name}-{i+1}.kicad_pcb'
            p = materialize(base,path,a['spec'],b,x)
            sha = file_hash(path)
            result['exports'][key] = dict(board=path.name,sha=sha,bom={k:v['value'] for k,v in p.items()},
                metrics=x['metrics'],sensitivity=sensitivity(x))
            if not i or not plans:
                rows.append((a['spec'],path,dict(b,layout=dict(b['layout'],sha=sha)),p,x))
            m = x['metrics']
            print(name,key,m.get('cycle_efficiency',m.get('efficiency')),m.get('cycle_loss_W',m['loss_W']),
                  m['stress_loss_W'],m.get('max_C'),flush=True)
        evidence[name] = result
    if names!=NAMES:
        return
    render(out,rows[:3],True,revision='M18e',captions=['Stressed-loss leader','Shared family curve','Independent curve'])
    render(out,rows[3:],False,'stressed-loss leaders',revision='M18e')
    save(out/'results.json',evidence)
    with ZipFile(root/'M18e.zip','w',ZIP_DEFLATED) as z:
        for file in out.iterdir():
            if file.suffix in ('.png','.json','.kicad_pcb'):
                z.write(file,file.name)
        for n in names:
            for filename in ('audit','input','winding-plans','winding','ledger','challenge','pulses','cap-boundaries'):
                f = root/n/(filename+'.json')
                if f.exists():
                    z.write(f,n+'/'+f.name)
        for f in (root/'benchmark.json',Path('../../../docs/research/physics/converter-m18e.md')):
            if f.exists():
                z.write(f,f.name)


if __name__=='__main__':
    package(Path(argv[1]),argv[2:] or NAMES)
