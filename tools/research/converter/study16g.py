# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed elapsed search windows. Finish the last batch for a separate cold audit."""
from study16d import timed,search,SPECS,save,audit,Path,sys

LIMIT = dict(boost=300,crossing=500)


def run(root,arm,rail):
    d = root/(arm+'-'+rail)
    s = (dict(SPECS[rail],vin_V=[5.5,9.5],current_out_A=1.1) if rail=='boost'
         else dict(SPECS[rail],vin_V=[8.5,15.5],current_out_A=1.85))
    spec = dict(s,load_cases=[[v,.75*s['current_out_A']] for v in s['vin_V']])
    level = dict(r2=2,g=3)[arm]
    result,profile = timed(lambda:search(spec,d,budget=256,batch=4,workers=4,variants=3 if level==3 else 1,
        portfolio=True,settle=True,relax=level,seconds=LIMIT[rail],
        seed=167451 if rail=='boost' else 167453))
    save(d/'timing.json',dict(profile,limit_s=LIMIT[rail]))
    print(d.name,len(result['front']),profile,flush=True)


def replay(root,rail):
    """Regenerate successful reserved routes from the pre-placement seed."""
    from geometry16 import route
    from joint16 import read,require
    from tempfile import TemporaryDirectory
    d = root/('g-'+rail)
    seed = read(d/'input.json')['seed']
    matched = []
    with TemporaryDirectory() as tmp:
        for key,item in read(d/'ledger.json').items():
            if item['strategy']!='reserve' or 'copper' not in item:
                continue
            r = read(d/(key+'.route'))
            regenerated = route((Path(tmp),key,r['model'],r['intent'],seed+int(key[1:])*101,
                                 None,r['stack'],r['width'],r['pour']))
            require(regenerated and all(regenerated[k]==r[k] for k in ('copper','seed','style','reservation_pass')),
                    'reserved route mismatch '+key)
            matched.append(key)
    save(d/'replayed.json',matched)
    print(rail,len(matched),'reserved starts reproduced',flush=True)


if __name__=='__main__':
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True,parents=True)
    for arg in sys.argv[2:]:
        if arg.startswith('replay-'):
            replay(root,arg[7:])
        elif arg.startswith('audit-'):
            d = root/arg[6:]
            report,time = timed(lambda:audit(d,4))
            save(d/'audit.json',dict(report,profile=time))
            print(arg,report['cases'],time,flush=True)
        else:
            run(root,*arg.split('-'))
