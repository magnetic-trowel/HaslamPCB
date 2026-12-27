# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Out-of-window direct electrothermal and fine pickup reference for every assignment."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict
from pathlib import Path
import sys
from audit16 import independent
from joint16 import read,save,digest,require,file_hash,metrics,signature
from interference16j import score,pickup
from field16l import adaptive_pair


def control(job,*,thermal=False,backend='reverse'):
    d,keys = job
    field = identity = None
    for k in keys:
        record = read(d/(k+'.json'))
        model = record['model']
        token = (record['layout'],signature(model))
        identity = identity or token
        require(token==identity,'mixed geometry')
        board = d/(k+'.kicad_pcb')
        path = d/(k+'.reference')
        if path.exists():
            check = read(path)
            require(check['sha']==file_hash(board) and check['model']==digest(model),'stale audit')
            if ('error' in check or not (thermal or (d.parent/'thermal-ports').exists())
                    or ((d/(k+'.heat.npz')).exists() and (d/(record['layout']+'.thermal.npz')).exists())):
                continue
        captured = []
        independent((d,k),capture=captured,thermal=thermal)
        cold = read(d/(k+'.cold'))
        if 'error' in cold:
            # An out-of-domain operating point cannot be ranked. Keep the
            # failure separate from resolved boards with violated limits.
            require(record['status']=='unresolved','control failed on resolved candidate '+k)
            save(path,dict(sha=cold['sha'],model=digest(model),error=cold['error'],
                           cases=0,flags=None,fine=None))
            continue
        base = captured.pop()
        if field is None:
            field = adaptive_pair(board,.24,single=True,backend=backend)
        fine,_ = score(model,cold['rows'],field,pickup(board,base),256)
        save(path,dict(sha=cold['sha'],model=digest(model),flags=cold['flags'],cases=cold['cases'],
                       fine=dict(metrics(cold['rows']),**fine)))
        del base
    return len(keys)


def audit(root,workers,*,backend='reverse'):
    jobs = []
    for name in read(root/'manifest.json'):
        d = root/name
        groups = defaultdict(list)
        for k,r in read(d/'joint.json')['records'].items():
            groups[r['layout']].append(k)
        jobs.extend((d,keys) for keys in groups.values())
    print('layouts',len(jobs),flush=True)
    with ProcessPoolExecutor(workers) as pool:
        count = 0
        for i,f in enumerate(as_completed([pool.submit(control,j,backend=backend) for j in jobs]),1):
            count += f.result()
            if i%10==0 or i==len(jobs):
                print(i,count,flush=True)


if __name__=='__main__':
    audit(Path(sys.argv[1]),int(sys.argv[2]))
