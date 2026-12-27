# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Post-route copper offers. Write a new candidate, retaining the parent."""
import json,sys,os,subprocess,shutil
from pathlib import Path
from haslam.stage.spread import proposals
from haslam.stage.clusters import discover
from field19d import load,fills_of,score,LOADS
from kicad_command import kicad_cli


def finish(folder,out):
    host=folder.name.split('-')[0]
    path=folder/(host+'.kicad_pcb')
    b=load(path)
    channels=discover(b)
    currents={}
    for c in channels:
        amps=LOADS[int(c.connector[1:])-2]
        currents[c.rail]=currents.get(c.rail,0.)+amps
        currents[c.drain]=amps
        currents[c.return_net]=currents.get(c.return_net,0.)+amps
    spec=proposals(b,fills_of(path),currents.keys(),currents)
    out.mkdir()
    for pattern in ('*.kicad_pro','*.kicad_dru','*.haslam_intent.json','*.kicad_sch','fp-lib-table'):
        for f in folder.glob(pattern):
            shutil.copy(f,out)
    shutil.copytree(folder/'agreement',out/'agreement')
    (out/'add.json').write_text(json.dumps(spec))
    print(folder.name,len(spec['zones']),len(spec['vias']),flush=True)
    subprocess.run([os.environ['HASLAM_KICAD_PYTHON'],Path(__file__).with_name('fill19e.py'),
                    path,out/path.name,out/'add.json'],check=True)
    subprocess.run([*kicad_cli(),'pcb','drc','--refill-zones','--schematic-parity','--format','json',
                    '-o',out/'drc.json',out/path.name],check=True)
    row=score(out,.5,3)
    (out/'score.json').write_text(json.dumps(row))
    print(out.name,row['errors'][:3],row['open'],[s['total_W'] for s in row.get('solves',[])])


if __name__=='__main__':
    finish(*map(Path,sys.argv[1:]))
