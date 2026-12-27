# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Re-evaluate only incomplete assignments. Debit all attempted CPU time."""
import sys,json
from time import process_time
from pathlib import Path
from sweep19e import audit,scene,Exchange,library
from haslam.stage.clusters import rescue


def retry(row):
    arm=row['policies']['e']
    if 'access_W' in arm:
        return
    board,offer,menu,_=scene(row['fixture'],row['seed'])
    start=process_time()
    try:
        ex=Exchange(library()[0].path,board,offer,menu)
        best,layout=rescue(ex)
        if layout:
            arm.update(access_W=audit(ex,best,layout),choice=ex.describe(best))
    except ValueError as error:
        if 'no feasible reply' not in str(error):
            raise
    arm.update(retry=True,cpu_s=arm['cpu_s']+process_time()-start)


if __name__=='__main__':
    with Path(sys.argv[2]).open('x') as f:
        for row in map(json.loads,Path(sys.argv[1]).read_text().splitlines()):
            retry(row)
            print(json.dumps(row),file=f)
