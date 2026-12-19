# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed elapsed search windows. Both arms use the streaming coordinator."""
from study16d import timed,search,SPECS,save,Path,sys

LIMIT = dict(boost=265,crossing=405)


def run(root,arm,rail):
    d = root/(arm+'-'+rail)
    s = (dict(SPECS[rail],vin_V=[6.15,9.35],current_out_A=1.15) if rail=='boost'
         else dict(SPECS[rail],vin_V=[8.65,15.35],current_out_A=1.58))
    spec = dict(s,load_cases=[[v,.8*s['current_out_A']] for v in s['vin_V']])
    level = dict(k=7,l=8)[arm]
    result,profile = timed(lambda:search(spec,d,budget=256,batch=4,workers=4,variants=4,
        portfolio=True,settle=True,relax=level,seconds=LIMIT[rail],
        seed=182903 if rail=='boost' else 182909))
    save(d/'timing.json',dict(profile,limit_s=LIMIT[rail]))
    print(d.name,len(result['front']),profile,flush=True)


if __name__=='__main__':
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True,parents=True)
    for arg in sys.argv[2:]:
        run(root,*arg.split('-'))
