# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed elapsed search windows. Both arms use the streaming coordinator."""
from study16d import timed,search,SPECS,save,Path,sys

LIMIT = dict(boost=320,crossing=500)


def run(root,arm,rail):
    d = root/(arm+'-'+rail)
    s = (dict(SPECS[rail],vin_V=[5.85,9.65],current_out_A=1.12) if rail=='boost'
         else dict(SPECS[rail],vin_V=[8.9,15.1],current_out_A=1.62))
    spec = dict(s,load_cases=[[v,.75*s['current_out_A']] for v in s['vin_V']])
    level = dict(j=6,k=7)[arm]
    result,profile = timed(lambda:search(spec,d,budget=256,batch=4,workers=4,variants=4,
        portfolio=True,settle=True,relax=level,seconds=LIMIT[rail],
        seed=171301 if rail=='boost' else 171307))
    save(d/'timing.json',dict(profile,limit_s=LIMIT[rail]))
    print(d.name,len(result['front']),profile,flush=True)


if __name__=='__main__':
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True,parents=True)
    for arg in sys.argv[2:]:
        run(root,*arg.split('-'))
