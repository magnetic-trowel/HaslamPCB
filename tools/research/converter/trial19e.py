# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Materialize a negotiated power and switch group assignment."""
from trial19d import request,materialize,RouteExchange
from haslam.stage.clusters import evolve,rescue,discover
import json,sys,os,subprocess
from pathlib import Path


def propose(src,dest,seed):
    base=request(src)
    ex=RouteExchange(src,base.board,base.offer,base.menu)
    ex.search(rounds=2,count=8)
    best,layout=evolve(ex,seed,generations=4,beam=8)
    if not layout and discover(base.board):
        best,layout=rescue(base)
        ex=base
    materialize(src,dest,ex,best,'hybrid')
    file=dest/'clusters.json'
    file.write_text(json.dumps(layout,indent=1))
    if layout:
        subprocess.run([os.environ['HASLAM_KICAD_PYTHON'],Path(__file__).with_name('move19e.py'),
                        dest/src.name,file,dest/src.name],check=True)
    print('held switch parts',len(layout),flush=True)


if __name__=='__main__':
    dest=Path(sys.argv[2])
    propose(Path(sys.argv[1]),dest,int(dest.parent.name))
