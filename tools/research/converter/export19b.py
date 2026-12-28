# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Bundle portable KiCad benchmark projects. Recheck with the actual hierarchical schematic present."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
from kicad_command import kicad_cli


def export(folder,host,out):
    board = host.name
    score = json.loads((folder/'score19b.json').read_text())
    if not all(ok for ok,_ in score['gates'].values()):
        raise ValueError("failed gates")
    status = json.loads((folder/'eval/status.json').read_text())
    score['cell'], = status['cells']
    log = folder/'layout.log'
    if not log.exists():
        log = folder.with_suffix('.log')
    phases = []
    for path in sorted((folder/'work/restarts').glob('policy*/log')):
        for line in path.read_text().splitlines():
            if line.startswith("HASLAM_WORK "):
                record = json.loads(line.split(" ",1)[1])
                phases.append({k:record.get(k) for k in ('attempts','budget_s','cpu_s','best_seed','parallel')})
    score['phases'] = phases
    score['wall_s'] = int((folder/'eval/timing.tsv').read_text().splitlines()[-1].split()[-1])
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        for ext in ('.kicad_pcb','.kicad_pro','.kicad_dru','.haslam_intent.json'):
            shutil.copy(folder/(board+ext),project)
        for pattern in ('*.kicad_sch','*.kicad_sym','sym-lib-table'):
            for path in (host/'out').glob(pattern):
                shutil.copy(path,project)
        shutil.copytree(host/'footprints',project/'footprints')
        table = (folder/'fp-lib-table').read_text().replace(str(host.resolve()/'out/../footprints'),
                                                            '${KIPRJMOD}/footprints')
        (project/'fp-lib-table').write_text(table)
        (project/'benchmark.json').write_text(json.dumps(score,indent=2))
        report = folder/'eval/parity19b.json'
        subprocess.run([*kicad_cli(),'pcb','drc','--refill-zones',
                        '--schematic-parity','--format','json','-o',report,project/(board+'.kicad_pcb')],
                       check=True,capture_output=True)
        drc = json.loads(report.read_text())
        if drc['unconnected_items'] or drc['schematic_parity'] or any(v['severity']=='error' for v in drc['violations']):
            raise ValueError('export failed KiCad parity or DRC')
        files = [p for p in project.rglob('*') if p.is_file() and p.suffix!='.kicad_prl']
        for p in files:
            data = p.read_bytes()
            if any(root.as_posix().encode() in data for root in (Path.home(), host.resolve(), folder.resolve())):
                raise ValueError('nonportable path in '+p.name)
        with zipfile.ZipFile(out/(folder.name+'.zip'),'w',zipfile.ZIP_DEFLATED) as z:
            for p in files:
                z.write(p,p.relative_to(project))
        (out/(folder.name+'.json')).write_text(json.dumps(score,indent=2))
    print(folder.name,score['cell']['L_loop_nH'],score['cell']['R_loop_mohm'],score['feed_uW'],score['phases'])


if __name__=="__main__":
    export(*map(Path,sys.argv[1:]))
