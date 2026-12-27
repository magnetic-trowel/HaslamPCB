# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed elapsed search windows. Finish the last batch for a separate cold audit."""
from study16d import timed,search,SPECS,save,audit,Path,sys

LIMIT = dict(boost=144,crossing=240)


def run(root,arm,rail):
    d = root/(arm+'-'+rail)
    s = SPECS[rail]
    spec = dict(s,load_cases=[[v,.75*s['current_out_A']] for v in s['vin_V']])
    level = dict(e=0,f=0,r1=1,r2=2)[arm]
    result,profile = timed(lambda:search(spec,d,budget=180,batch=4,workers=4,variants=1,
        portfolio=True,settle=arm!='e',relax=level,seconds=LIMIT[rail],
        seed=162107 if rail=='boost' else 162109))
    save(d/'timing.json',dict(profile,limit_s=LIMIT[rail]))
    print(d.name,len(result['front']),profile,flush=True)


if __name__=='__main__':
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True,parents=True)
    for arg in sys.argv[2:]:
        if arg.startswith('audit-'):
            d = root/arg[6:]
            report,time = timed(lambda:audit(d,4))
            save(d/'audit.json',dict(report,profile=time))
            print(arg,report['cases'],time,flush=True)
        else:
            run(root,*arg.split('-'))
