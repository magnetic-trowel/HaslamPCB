# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Serial paired timings. Alternate first solver, warm each before collecting."""
from pathlib import Path
from audit10 import population
from evolve10 import score,Choice,write


def compare(out):
    items = population(out)
    records = []
    for idx in range(0,len(items),5):
        item = items[idx]
        d = Choice(**item['choice'])
        r = item['rows'][idx%2]
        file = out/(r['id']+'.kicad_pcb')
        if not records:
            for fast in (True,False):
                score(file,d,fast)
        times = {'id':r['id']}
        for fast in (idx%2==0,idx%2!=0):
            times['screen' if fast else 'reference'] = score(file,d,fast)['seconds']
        records.append(times)
    write(out/'serial.json',records)


if __name__=='__main__':
    import sys
    compare(Path(sys.argv[1]))
