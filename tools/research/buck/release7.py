# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Export replayable numerical evidence. Never include local KiCad preferences."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZIP_DEFLATED
from geometry7 import digest
from rank7 import rank,table
from verify7 import audit,hosts


def reopen(path,expected):
    if digest(path)!=expected:
        raise ValueError("changed after extraction")
    cli = os.environ.get('HASLAM_KICAD_CLI','kicad-cli')
    with TemporaryDirectory() as tmp:
        out = Path(tmp)/'check.json'
        subprocess.run([cli,'pcb','drc','--refill-zones','--all-track-errors',
                        '--format','json','-o',str(out),str(path)],
                       check=True,capture_output=True,timeout=120)
        drc = json.loads(out.read_text(encoding='utf-8-sig'))
    if (drc['source']!=path.name or digest(path)!=expected or drc['unconnected_items']
            or drc['violations']):
        raise ValueError(("saved KiCad DRC",path.name,drc['violations']))
    return dict(board=path.name,sha256=expected,kicad=drc['kicad_version'],
                unconnected=0,violations=0)


def release(root,target):
    result = rank(root)
    manifest = json.loads((root/'search.json').read_text())
    selected = audit(root,manifest,True)
    hosts(root,selected,True)
    checks = [reopen(root/(k+'.kicad_pcb'),r['digest']) for k,r in result['rows'].items()]
    with TemporaryDirectory() as tmp,ZipFile(target,'x',compression=ZIP_DEFLATED) as out:
        csv = Path(tmp)/'candidates.csv'
        table(csv,result)
        out.write(csv,csv.name)
        out.write(root/'search.json','search.json')
        out.writestr('checks.json',json.dumps(checks,indent=2))
        out.writestr('result.json',json.dumps(result,allow_nan=False))
        for k in result['rows']:
            suffixes = ['kicad_pcb','json','record','full','fine']
            if k in selected:
                suffixes.extend(['refined-composed','refined-isolated'])
            for suffix in suffixes:
                path = root/(k+'.'+suffix)
                out.write(path,path.name)
    print('clean saved boards',len(checks))


if __name__=='__main__':
    import sys
    release(Path(sys.argv[1]),Path(sys.argv[2]))
