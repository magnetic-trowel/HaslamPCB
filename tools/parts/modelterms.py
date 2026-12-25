#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""modelterms.py CACHE [--records]: find the model files of a cache folder that carry a proprietary licence notice and add their SHA-256
to haslam/parts/marked_models.json, which the library checks: no value of a record may come from such a file. Hashes already in the list
stay, whether the cache holds the file or not. --records also takes the values of listed files out of the records on disk.
Run it after fetching models and before writing records."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from haslam.parts import library

LIST = library.ROOT.parent/'marked_models.json'
NOTICE = re.compile(rb'UNPUBLISHED\W+LICENSED\W+SOFTWARE|Commercial\W+Use\W+or\W+Resale\W+Restricted',re.I)
NOT_MODELS = ('.pdf','.html','.htm','.zip','.png','.jpg','.json')


def marked(data):
    """True when the text of a model file carries such a notice."""
    return bool(NOTICE.search(data))


def scan(cache):
    for p in sorted(Path(cache).rglob('*')):
        if p.is_file() and p.suffix.lower() not in NOT_MODELS and p.stat().st_size<4e6:
            data = p.read_bytes()
            if marked(data):
                yield hashlib.sha256(data).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('cache',type=Path)
    ap.add_argument('--records',action='store_true')
    a = ap.parse_args()
    d = json.loads(LIST.read_text())
    new = set(scan(a.cache))-set(d['sha256'])
    d['sha256'] = sorted({*d['sha256'],*new})
    LIST.write_text(json.dumps(d,indent=1)+'\n')
    library.marked_models.cache_clear()
    print(f"{len(new)} new, {len(d['sha256'])} listed")
    if a.records:
        n = 0
        for p in sorted(library.ROOT.glob('*/*.json')):
            r = json.loads(p.read_text())
            if any(s.get('sha256') in library.marked_models() for s in r['sources']):
                library.write(p,r)
                n += 1
        print(f'{n} records rewritten')


if __name__=='__main__':
    main()
