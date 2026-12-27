# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Serial matched rerun, one retained and one skipped per architecture."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from catalog9b import Choice
from screen12 import screen
from fresh12 import solve,write
from run12 import read


def time_sample(out):
    decision = read(out/'selection.json')
    records = []
    for stage in 'di':
        for status in ('witnesses','verified'):
            n = min(name for name in decision[status] if name.startswith(stage))
            item = read(out/(n+'.json'))
            job = out/(n+'.kicad_pcb'),item['sha'],item['stack'],Choice(**item['choice'])
            row = dict(name=n,selected=status=='verified')
            with TemporaryDirectory() as tmp:
                for direct in (row['selected'],not row['selected']):
                    start = perf_counter()
                    result = solve(job,True) if direct else screen(job,Path(tmp))
                    method = 'direct' if direct else 'fast'
                    row[method] = perf_counter()-start
                    if method in item and item[method]['results']!=result['results']:
                        raise ValueError('nonrepeatable solve')
            records.append(row)
            print(row,flush=True)
    write(out/'serial.json',records)


if __name__=='__main__':
    time_sample(Path(sys.argv[1]))
