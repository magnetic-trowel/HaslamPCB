# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Separate experiment. Bridge existing via groups with otherwise unused internal copper."""
from results19m import load,selected,ROOT,R,Pool,json,sys,np
from trial19f import load as board,filled,copy_host,drc
from elastic19f import apply
from audit19j import extract
from results19l import clear
from trial19l import antenna
from haslam.stage.boundary import overlays


def trial(job):
    r,sw=job
    src=R/str(r['seed'])/'m'/str(r['pick'])
    folder=ROOT/'parallel'/str(r['seed'])/str(int(sw))
    p=copy_host(src,folder)
    orig=src/'check'/p.name
    b=board(orig)
    before=r['verified']
    zones=overlays(b,filled(orig),before['loss'],voids=antenna(b),exclude=() if sw else ('SW1','SW2'),
                   layers=(b.stackup.copper[-1],b.stackup.copper[2]))
    p.write_text(apply((src/p.name).read_text(),dict(zones=zones,vias=[])))
    check=drc(p)
    if any(check.values()) or not clear(p):
        return r['seed'],sw,'rejected',check
    after=extract(p,.6,filled(p))
    row=dict(seed=r['seed'],sw=sw,added=len(zones),before=before,after=after)
    (folder/'measurement.json').write_text(json.dumps(row))
    return r['seed'],sw,len(zones),round(before['watts'],4),round(after['watts'],4),max(after['kelvin_mv'])


def compare_overlays(count):
    choices=selected(load(),24)['m']
    with Pool(3) as pool:
        for result in pool.imap_unordered(trial,[(choices[i],sw) for i in sorted(choices)[:count] for sw in (False,True)]):
            print(result,flush=True)


def extra(job):
    from reference19m import project
    seed,variant,pick=job
    p=(R/str(seed)/'m'/str(pick)/'check' if variant<0 else ROOT/'parallel'/str(seed)/str(variant))
    out=p/'broadband.json'
    if not out.exists():
        out.write_text(json.dumps(project(p/'sun.kicad_pcb')))
    return seed,variant,json.loads(out.read_text())['pickup']


def check_overlays(out):
    designs=selected(load(),24)['m']
    jobs=[(i,v,designs[i]['pick']) for i in sorted(designs)[:6] for v in (-1,0,1)]
    with Pool(3) as pool:
        for result in pool.imap_unordered(extra,jobs):
            print(result,flush=True)
    rows=[]
    for i,v,n in jobs:
        folder=R/str(i)/'m'/str(n)/'check' if v<0 else ROOT/'parallel'/str(i)/str(v)
        x=json.loads((folder/'broadband.json').read_text())
        data=designs[i]['verified'] if v<0 else json.loads((folder/'measurement.json').read_text())['after']
        rows.append(dict(seed=i,variant=v,dc=data['watts'],peak=data['peak'],ac=x['ac'],pickup=x['pickup'],
                         loss={k:float(np.mean(q)) for k,q in data['loss'].items()}))
    out.write_text(json.dumps(rows,indent=2))


def extend_best(out):
    import shutil
    from results19k import read
    from report19m import release
    leader=read(out/'summary.json')['winners']['watts']
    r=selected(load(),24)['m'][leader]
    data=[]
    for variant in (False,True):
        result=trial((r,variant))
        if result[2]=='rejected':
            continue
        row=read(ROOT/'parallel'/str(leader)/str(int(variant))/'measurement.json')
        if np.all(np.asarray(row['after']['kelvin_mv'])<=np.asarray(row['before']['kelvin_mv'])+1e-5):
            data.append(row)
    if not data:
        return dict(attempts=2,eligible=0,exported=False)
    winner=min(data,key=lambda a:a['after']['watts'])
    dest=R/str(leader)/'overlay'/'1'
    src=ROOT/'parallel'/str(leader)/str(int(winner['sw']))
    dest.mkdir(parents=True,exist_ok=True)
    for f in src.iterdir():
        if f.is_file():
            shutil.copy(f,dest)
    release(dict_job(leader,data,winner,out))
    return dict(attempts=2,eligible=len(data),zones=winner['added'],exported=True)


def dict_job(leader,data,winner,out):
    return dict(seed=leader,arm='overlay',pick=1,measurements=data,before=winner['before'],
                selection='Extra copper trial outside the time comparison'),out


if __name__=='__main__':
    from pathlib import Path
    if sys.argv[1]=='extend':
        extend_best(Path(sys.argv[2]))
    elif sys.argv[1]=='check':
        check_overlays(Path(sys.argv[2])/'overlays.json')
    else:
        compare_overlays(int(sys.argv[1]))
