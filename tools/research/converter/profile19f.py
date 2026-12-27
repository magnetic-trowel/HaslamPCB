# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired cold CPU timings, alternating execution order on previously unseen hosts."""
from pathlib import Path
import json,sys,time
from unittest.mock import patch
import numpy as np
from haslam.physics import copper_sheet as sheet
from elastic19f import filled
from field19d import verify,load


def profile(root):
    rows=[]
    for i,file in enumerate(sorted((root/'run').glob('*/trial.json'))):
        row=json.loads(file.read_text())
        if row['index'] not in (17,51,68) or 'dc' not in row:
            continue
        path=file.parent/(row['family']+'.kicad_pcb')
        b=load(path)
        fills=filled(path)
        record={'case':file.parent.name}
        results=[]
        for enabled in [bool(i%2),not bool(i%2)]:
            sheet._solve.cache_clear()
            sheet._mesh.cache_clear()
            with patch.object(sheet,'_mesh',sheet._mesh if enabled else sheet._mesh.__wrapped__):
                start=time.process_time()
                data,_=verify(b,fills,.5,3)
                record['cached' if enabled else 'fresh']=time.process_time()-start
                results.append([data[k] for k in ('total_W','peak_C','ground_V','flyback_W')])
        record['max_abs']=np.max(np.abs(np.diff(results,axis=0))).item()
        rows.append(record)
        print(record,flush=True)
    (root/'profile.json').write_text(json.dumps(rows,indent=2))


if __name__=='__main__':
    profile(Path(sys.argv[1]))
