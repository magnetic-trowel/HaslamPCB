# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed elapsed search windows. Both arms use the streaming coordinator."""
from study16d import timed,search,SPECS,save,Path,sys

LIMIT = dict(boost=190,crossing=280)


def run(root,arm,rail):
    d = root/(arm+'-'+rail)
    s = (dict(SPECS[rail],vin_V=[5.65,9.35],current_out_A=1.16) if rail=='boost'
         else dict(SPECS[rail],vin_V=[8.35,15.65],current_out_A=1.61))
    spec = dict(s,load_cases=[[v,.74*s['current_out_A']] for v in s['vin_V']])
    level = dict(m=9,n=10)[arm]
    result,profile = timed(lambda:search(spec,d,budget=256,batch=4,workers=4,variants=4,
        portfolio=True,settle=True,relax=level,seconds=LIMIT[rail],
        seed=236501 if rail=='boost' else 236507))
    save(d/'timing.json',dict(profile,limit_s=LIMIT[rail]))
    print(d.name,len(result['front']),profile,flush=True)


if __name__=='__main__':
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True,parents=True)
    for arg in sys.argv[2:]:
        run(root,*arg.split('-'))
