# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Revalidate the proposed pose of every group after each accepted update."""
from pathlib import Path
import json,sys,time
from multiprocessing import Pool
from feedback19h import advance
from trial19h import folders,load,read


def affected(folder):
    record=read(folder/'h.json')
    rows=record['trials']
    if len(rows)!=2 or 'dc' not in rows[0] or rows[0]['dc']>=read(folder/'g.json')['dc']:
        return False
    filename=read(folder/'base/route.json')['family']+'.kicad_pcb'
    def pose(stage):
        return {f.ref:(f.x,f.y) for f in load(folder/stage/filename).footprints}
    if not (folder/'move1'/filename).exists():
        return False
    first=pose(rows[0]['stage'])
    latest=pose('move1')
    blank=pose('blank')
    return any(latest[r]==v and first[r]!=v for r,v in blank.items())


def replay(folder):
    if (folder/'carryover.json').exists():
        return
    if read(folder/'g.json').get('failed'):
        return
    while len(read(folder/'h.json')['trials'])<2:
        time.sleep(2)
    if affected(folder):
        old=read(folder/'h.json')
        (folder/'carryover.json').write_text(json.dumps(old))
        first=old['trials'][0]
        (folder/'h.json').write_text(json.dumps(dict(cpu=first['cpu'],dc=first['dc'],trials=[first])))
        return advance(folder)


if __name__=='__main__':
    with Pool(int(sys.argv[2])) as pool:
        for r in pool.imap_unordered(replay,folders(Path(sys.argv[1]))[8:]):
            print(r,flush=True)
