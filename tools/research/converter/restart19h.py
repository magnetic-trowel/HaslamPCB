# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M19g equal-cap control with an independent maze seed on the same placement."""
from multiprocessing import Pool
from pathlib import Path
import json,sys
from trial19h import folders,cpu,read,load,copy_host,drc,baseline,retry
from fresh19g import route,emit


def restart(folder):
    folder,number=folder
    dst=folder/('restart' if number==1 else 'restart2')
    if (dst/'g.json').exists():
        return
    start=cpu()
    info=read(folder/'base/route.json')
    data={k:info[k] for k in ['index','family','seed','parent','bounds','dims']}
    data['seed']+=10007*number
    blank=dst/'blank'
    p=copy_host(folder/'blank',blank)
    p.write_bytes((folder/'blank'/p.name).read_bytes())
    target=copy_host(blank,dst/'base')
    try:
        tracks,vias,tries=route(load(p),data['seed'])
        target.write_bytes(p.read_bytes())
        emit(target,tracks,vias)
        data.update(tries=tries,**drc(target))
    except ValueError as exc:
        data.update(failed=str(exc))
    data.update(cpu=cpu()-start)
    (target.parent/'route.json').write_text(json.dumps(data))
    if data.get('failed'):
        retry(dst)
    result=baseline(dst)
    return folder.name,result['cpu'],result.get('dc')


if __name__=='__main__':
    with Pool(int(sys.argv[2])) as pool:
        for result in pool.imap_unordered(restart,[(f,int(sys.argv[3]) if len(sys.argv)>3 else 1) for f in folders(Path(sys.argv[1]))[8:]]):
            print(result,flush=True)
