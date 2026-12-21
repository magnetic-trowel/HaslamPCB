# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""New matched hosts. Charge extra starts to the shared policy."""
from pathlib import Path
import sys
from study16z import jobs,block,save,read,require,new


def diversify(source,j):
    d = source/j['source']
    eligible = new.compatible(d,read(d/'joint.json'),j['sites'],[j['host']],4,diverse=True)
    return dict(j,extra=[k for k in eligible if k not in j['keys']])


def main(source,root,limit,count):
    root.mkdir(exist_ok=True,parents=True)
    plan = root/'plan.json'
    if not plan.exists():
        rows = [diversify(source,j) for j in jobs(source,count,factor=347)]
        save(plan,dict(jobs=sorted(rows,key=lambda j:j['name'][-1]),limit=limit))
    data = read(plan)
    require(data['limit']==limit and len(data['jobs'])==count*4,'changed plan')
    for i,j in enumerate(data['jobs']):
        versions = [12,13,14]
        paths = [root/(j['name']+'-'+str(v))/'race.json' for v in versions]
        if not all(p.exists() for p in paths):
            print('Starting',i,j['name'],len(j['extra']),flush=True)
            block([(source,root,j,v,limit) for v in versions[i%3:]+versions[:i%3]])


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),float(sys.argv[3]),int(sys.argv[4]))
