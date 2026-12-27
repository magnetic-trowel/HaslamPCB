# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Three-way paired comparison using every verified route and every fitting host."""
from pathlib import Path
import sys
from study16t import manifest,timed
from audit16o import audit as cold
from audit16s import audit
from benchmark16s import collect,dispatch,challenge,tasks,accumulate,report,summarize,leaders,render
from joint16 import read,save,require

ARMS = ('regrow','unified','adaptive')


def run(root,workers):
    jobs = manifest()
    require(read(root/'manifest.json')==jobs,'changed jobs')
    if workers:
        _,timing = timed(lambda:cold(root,workers,backend='reverse_cholesky'))
        save(root/'cold-time.json',timing)
    runs = {k:collect(root/k,j) for k,j in jobs.items()}
    main = tasks(root,jobs,runs)
    if workers:
        _,clock = timed(lambda:dispatch(main,workers))
        save(root/'parent-time.json',clock)
    extra = challenge(main)
    if workers:
        _,clock = timed(lambda:dispatch(extra,workers))
        save(root/'sibling-time.json',clock)
    for name,r in runs.items():
        accumulate(r,main[name]+extra[name])
    report(root,jobs,runs,arms=len(ARMS))
    summarize(root,ARMS)
    audit(root)
    leaders(root,'adaptive')
    render(root,'M16o.7')


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
