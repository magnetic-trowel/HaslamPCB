# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent electric-field screen on the complete two-layer host."""
from collections import defaultdict
from pathlib import Path
import json
import sys
import shapely as sh
from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of,pad_poly
from noise16i import maxwell


def coupling(path,pitch):
    board=load(path)
    pieces=defaultdict(list)
    for net,by in fills_of(path).items():
        for layer,gs in by.items():
            pieces[net,layer].extend(gs)
    for f in board.footprints:
        for p in f.pads:
            for l in board.stackup.copper:
                if l in p.layers or '*.Cu' in p.layers:
                    pieces[p.net,l].append(pad_poly(f,p))
    for v in board.vias:
        for l in board.stackup.copper:
            pieces[v.net,l].append(sh.Point(v.x,v.y).buffer(v.size/2))
    for t in board.tracks:
        if t.mid:
            raise ValueError('arc segmentation required')
        pieces[t.net,t.layer].append(sh.LineString([t.start,t.end]).buffer(t.width/2))
    cu={k:sh.union_all(gs) for k,gs in pieces.items() if k[0]}
    names,c=maxwell(cu,board.stackup.gaps[0],pitch,4.2)
    pairs={}
    for i,a in enumerate(names):
        if a.endswith('/SW') or '/DRAIN' in a:
            pairs[a]={n:-c[i,j]*1e15 for j,n in enumerate(names)
                      if n.endswith(('/FB','/DIV','/RESET')) or '/GATE' in n}
    if len(pairs)!=5 or any(len(row)!=8 for row in pairs.values()):
        raise ValueError('incomplete aggressor or victim set')
    return dict(pitch=pitch,pairs_fF=pairs,maximum_fF=max(max(x.values()) for x in pairs.values()))


if __name__=='__main__':
    for folder in map(Path,sys.argv[1:]):
        path=folder/(folder.name.split('-')[0]+'.kicad_pcb')
        rows=[coupling(path,p) for p in (.25,.16)]
        (folder/'coupling.json').write_text(json.dumps(rows))
        print(folder.name,[round(r['maximum_fF'],2) for r in rows],flush=True)
