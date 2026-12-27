# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Closed-loop refinement. Resume from the best measured stage, re-solve after every move."""
import json,sys
from pathlib import Path
from multiprocessing import Pool
from trial19h import read,folders,measure,cpu,cache_field
from evolve19h import step


def advance(folder,rounds=2):
    info=read(folder/'base/route.json')
    original=read(folder/'g.json')
    if original.get('failed'):
        return
    record=read(folder/'h.json')
    trials=record['trials']
    best=min([original]+[x for x in trials if 'dc' in x],key=lambda x:x['dc'])
    for k in range(len(trials),rounds):
        start=cpu()
        source=folder/best['stage']
        field=folder/'weights.json' if best is original else source/'weights.json'
        if not field.exists():
            cache_field(source,measure(source/(info['family']+'.kicad_pcb')))
        row,feedback=step(folder,best,read(field),k,info)
        if feedback and row['dc']<best['dc']:
            best=row
            if k+1<rounds:
                cache_field(folder/row['stage'],feedback)
        row['cpu']=record['cpu']+cpu()-start
        trials.append(row)
        record.update(cpu=row['cpu'],dc=best['dc'])
        path=folder/'h.json'
        path.with_suffix('.pending').write_text(json.dumps(record))
        path.with_suffix('.pending').replace(path)
    return folder.name,record['cpu'],record['dc']


if __name__=='__main__':
    with Pool(int(sys.argv[2])) as pool:
        for r in pool.imap_unordered(advance,folders(Path(sys.argv[1]))[8:]):
            print(r,flush=True)
