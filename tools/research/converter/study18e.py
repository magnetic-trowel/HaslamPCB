# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fresh host cohorts and matched controller assignments."""
from pathlib import Path
from sys import argv
from starts18d import setup,CASES,timed,save,run


def spec(lo,hi,v,p):
    return dict(vin_V=[lo,hi],vout_V=v,rated_W=p,isolated=True,ambient_C=25,corridor_mm=4.,
        profile=[dict(power_W=.1,fraction=.95),dict(power_W=p,fraction=.05)])


if __name__=='__main__':
    root,workers,count = Path(argv[1]),int(argv[2]),int(argv[3])
    for name,lo,hi,v,p,seed in CASES:
        out = root/name
        setup(out,spec(lo,hi,v,p),count,seed+1500002)
        _,clock = timed(lambda:run(out,workers,count))
        save(out/'winding-clock.json',clock)
