# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed elapsed search windows. Compare synchronized baselines with streaming evolution."""
from study16d import timed,search,SPECS,save,audit,Path,sys

LIMIT = dict(boost=200,crossing=330)


def run(root,arm,rail):
    d = root/(arm+'-'+rail)
    s = (dict(SPECS[rail],vin_V=[6,10],current_out_A=1.2) if rail=='boost'
         else dict(SPECS[rail],vin_V=[9,15],current_out_A=1.7))
    spec = dict(s,load_cases=[[v,.75*s['current_out_A']] for v in s['vin_V']])
    level = dict(r2=2,g=3,h=4)[arm]
    result,profile = timed(lambda:search(spec,d,budget=256,batch=4,workers=4,variants=3 if level>=3 else 1,
        portfolio=True,settle=True,relax=level,seconds=LIMIT[rail],
        seed=168887 if rail=='boost' else 168889))
    save(d/'timing.json',dict(profile,limit_s=LIMIT[rail]))
    print(d.name,len(result['front']),profile,flush=True)


if __name__=='__main__':
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True,parents=True)
    for arg in sys.argv[2:]:
        run(root,*arg.split('-'))
