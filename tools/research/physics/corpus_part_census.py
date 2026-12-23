# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpus census: which capacitors, inductors, diodes, transistors and chips designs name.

    python corpus_part_census.py CORPUS_DIR -o out.jsonl [-j 16]

One row per board: id, repo, and [reference prefix, value, footprint, part-number properties] with a
count, for the reference prefixes in KEEP. A light read of the .kicad_pcb (no KiCad), with the
footprint reader of corpus_parts_scan.py. Which of them have a record in the converter parts library is
answered by tools/research/converter/corpus_coverage.py.
"""
import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from corpus_parts_scan import footprints

KEEP = {'C','L','FB','D','Q','U','IC','T','M','PS','VR','REG','V','Z','ZD','LD','CR','DC','CP'}
NUMBER = re.compile(r'mpn|part.?(no|num|#)|manufacturer.?part|mfr|^mfg|lcsc|jlc|^pn$|^p/n$|digi.?key|mouser|^sku$|^device$|^model$',re.I)


def one(job):
    folder,ident,repo = job
    rows = Counter()
    try:
        text = (Path(folder)/'board.kicad_pcb').read_text(encoding='utf-8',errors='replace')
        for f in footprints(text):
            m = re.match(r'[A-Za-z]+',f['ref'])
            if m and m[0].upper() in KEEP:
                nums = tuple(sorted({v.strip() for k,v in f['props'].items() if NUMBER.search(k) and v.strip() and len(v)<60}))
                rows[(m[0].upper(),f['value'].strip(),f['lib'],nums)] += 1
    except Exception as e:              # a malformed board is recorded, not fatal
        return dict(id=ident,repo=repo,error=f'{type(e).__name__}: {e}',parts=[])
    return dict(id=ident,repo=repo,parts=[[*k[:3],list(k[3]),n] for k,n in rows.items()])


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('corpus',type=Path)
    a.add_argument('-o','--out',type=Path,required=True)
    a.add_argument('-j',type=int,default=8)
    a = a.parse_args(argv)
    jobs = []
    for line in (a.corpus/'manifest.jsonl').read_text().splitlines():
        r = json.loads(line)
        jobs.append((str(a.corpus/r['path']),r['id'],r.get('repo') or r['id']))
    with open(a.out,'w') as out,ProcessPoolExecutor(a.j) as pool:
        for r in pool.map(one,jobs,chunksize=16):
            out.write(json.dumps(r,ensure_ascii=False)+'\n')


if __name__=='__main__':
    sys.exit(main())
