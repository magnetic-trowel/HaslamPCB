# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sensitivity check on QR finalists and near-limit candidates."""
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
from audit10 import population
from evolve10 import Choice,score,write


def refine(job):
    out,d,i = job
    try:
        return i,score(out/(i+'.kicad_pcb'),d,False,span=1.2)
    except (ValueError,RuntimeError,ArithmeticError) as e:
        return i,dict(error=str(e))


def check(out):
    choices = {r['id']:Choice(**item['choice']) for item in population(out) for r in item['rows']}
    with (out/'buck-m10.csv').open() as f:
        targets = [r['id'] for r in csv.DictReader(f) if r['front']=='True' or
                   abs(float(r['reference_filtered_V'])-.015)<.0005]
    with ProcessPoolExecutor(2) as pool:
        result = dict(pool.map(refine,[(out,choices[i],i) for i in targets]))
    write(out/'refinement.json',result)


if __name__=='__main__':
    import sys
    check(Path(sys.argv[1]))
