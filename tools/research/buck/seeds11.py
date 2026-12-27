# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Schedule high-potential boards first. Predicted ranks affect order only."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import sys
import json
from clock11 import write,jobs
from study11 import load_results
from adaptive11 import fronts,screen,VIEWS


def advance(out,pool,archive,batch,views,divisions):
    certified = fronts(archive,views)
    tasks = [(j,r,certified,views,divisions) for j,r in batch]
    for item in pool.map(screen,tasks):
        name = item['id']
        write(out/(name+'.lazy'),item)
        if item['complete']:
            archive.update({name+'/'+r['key']:r for r in item['rows']})
        print(name,item['rows'][0]['cases'],round(item['seconds'],2),flush=True)


def seeds(out,prior,discrete,integrated,views=VIEWS,divisions=8):
    start = perf_counter()
    out.mkdir(exist_ok=True)
    rows,t,_,_ = load_results(prior,discrete,integrated)
    priority = {k.split('/')[0] for view in fronts(rows,views).values() for k in view}
    batch = [(j,[r for r in rows.values() if r['board']==j[0].stem]) for j in jobs(discrete,integrated)]
    batch.sort(key=lambda pair:pair[0][0].stem not in priority)
    archive = {}
    with ProcessPoolExecutor(4) as pool:
        for i in range(0,len(batch),4):
            advance(out,pool,archive,batch[i:i+4],views,divisions)
    write(out/'seed.json',dict(ids=[j[0].stem for j,r in batch],views=views,divisions=divisions,
                              prior_seconds=sum(t.values()),wall=perf_counter()-start))


if __name__=='__main__':
    views = json.loads(Path(sys.argv[5]).read_text()) if len(sys.argv)>5 else VIEWS
    seeds(*map(Path,sys.argv[1:5]),views=views)
