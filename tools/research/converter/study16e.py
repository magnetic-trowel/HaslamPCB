# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched M16d pooled budgets, new adaptive search and independent cold controls."""
from study16d import timed,search,SPECS,save,audit,Path,sys


def run(root,rail,budget=144):
    spec = SPECS[rail]
    loads = [[v,.75*spec['current_out_A']] for v in spec['vin_V']]
    out = root/('portfolio-'+rail)
    result,profile = timed(lambda:search(dict(spec,load_cases=loads),out,portfolio=True,
        budget=budget,batch=6,workers=4,variants=1,seed=161207 if rail=='boost' else 161209))
    save(out/'timing.json',profile)
    print(out.name,len(result['front']),profile,flush=True)


def displacement(root):
    """Seek a real routed collateral move outside the timed search."""
    from joint16 import read,require
    from displace16e import reconnect,candidates,parts,legalize
    out = root/'displacement'
    out.mkdir(exist_ok=True)
    for rail in ('boost','crossing'):
        for path in sorted((root/('portfolio-'+rail)).glob('*.route')):
            parent = read(path)
            p = parts(parent['model'])
            for seed in (1,5,9,13):
                pos,angles,anchors = next(candidates(p,parent,'controller',seed))
                try:
                    after = legalize(p,pos,angles,anchors)
                except ValueError:
                    continue
                if all(tuple(pos[k])==after[k] for k in pos if k not in anchors):
                    continue
                job = ('challenge',parent['model'],parent['intent'],seed,parent,
                       parent['stack'],parent['width'],False)
                r,_ = reconnect(out,job,'controller')
                if r and set(r['mutation']['moved'])-set(r['mutation']['anchors']):
                    require(all(tuple(r['pos'][k])==tuple(pos[k]) for k,v in p.items()
                                if v['package']=='wire'),'moved interface')
                    save(out/'result.json',dict(rail=rail,parent=path.stem,seed=seed,
                                                 mutation=r['mutation'],sha=r['sha']))
                    return
    raise ValueError('no collateral move routed')


if __name__=='__main__':
    root = Path(sys.argv[1])
    root.mkdir(parents=True,exist_ok=True)
    for name in sys.argv[2:]:
        if name=='displacement':
            displacement(root)
        elif name.startswith('audit-'):
            out = root/('portfolio-'+name[6:])
            result,profile = timed(lambda:audit(out,4))
            save(out/'audit.json',dict(result,profile=profile))
            print(name,result['cases'],profile,flush=True)
        else:
            run(root,name)
