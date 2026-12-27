# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate suspect coupling before dense assembly on an archived converter route."""
import argparse
import json
from pathlib import Path
from kit13 import read
from board15 import StageBoard,file_hash,require
from package15b import drives
from adaptive15e import adapt,estimate
from broad15b import BAND,field_options
from energy15f import preflight


def diagnose(folder,name,adaptive=False):
    path = folder/(name+'.kicad_pcb')
    data = folder/(name+'.json')
    r = read(data if data.exists() else path.with_suffix('.route'))
    require(r['sha']==file_hash(path),'changed layout')
    kind = r['model']['kind']
    def build(span):
        return StageBoard(path,kind,span,True,repair_seams=r.get('repair_seams',False)).mesh
    options = field_options(r)
    history = []
    if adaptive or options.get('adaptive'):
        mesh,history = adapt(build,drives(kind),BAND,4<<30,3.5 if adaptive else options['span'],
                             resolved_mm=0. if adaptive else options.get('resolved_mm',0.))
    else:
        mesh = build(options.get('span',1.5))
    return dict(layout=name,sha=r['sha'],faces=len(mesh.xyz),estimated_bytes=estimate(mesh),
                refinement=history,original_kernel=preflight(mesh),
                scope='Shared-edge warning only. A full energy test is still required.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('name')
    parser.add_argument('--adaptive',action='store_true',help='rebuild the initial 4 GiB adaptive mesh')
    args = parser.parse_args()
    print(json.dumps(diagnose(args.folder,args.name,args.adaptive),indent=2,allow_nan=False))
