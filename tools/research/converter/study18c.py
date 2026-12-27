# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reproducible M18c cohorts. Seeds separate from development pilots."""
from pathlib import Path
import sys
from cell18b import from_current
from kit13 import read,save
from study16d import timed

SEED = 1911173
CASES = [('logic',18,30,5,5,1889563),('stepup',9,15,12,4.2,1890331),('low',15,24,3.3,4.95,1891123)]


def run(root,mode,count,workers):
    if mode=='cell':
        from buck18c import search
        s = dict(from_current(read(Path(__file__).with_name('cell18b.json'))),isolated=False)
        out = root/'cell'
        result,clock = timed(lambda:search(out,s,count,workers,SEED,compare=False))
        print(result['failures'],len(result['front']),clock,flush=True)
        save(out/'clock.json',clock)
    elif mode=='fly':
        from power18c import search
        for name,lo,hi,v,p,seed in CASES:
            out = root/name
            spec = dict(vin_V=[lo,hi],vout_V=v,rated_W=p,isolated=True,ambient_C=25,
                profile=[dict(power_W=.1,fraction=.95),dict(power_W=p,fraction=.05)])
            result,clock = timed(lambda:search(out,spec,count,workers,seed))
            print(name,result['failures'],len(result['front']),clock,flush=True)
            save(out/'clock.json',clock)
    else:
        raise ValueError('unknown study')


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
