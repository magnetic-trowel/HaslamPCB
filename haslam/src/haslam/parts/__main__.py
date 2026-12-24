# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.parts [check [DIR] | find NAME | index | compare]"""
import re
import sys

from . import board,library


def find(name):
    """(paths of the full records whose part number starts with `name`, or that `name` starts with; path of the board
    record the board physics would use for a part of that name, or None)."""
    from haslam.excite.beliefs import best_match
    plain = lambda x:re.sub(r'[^A-Z0-9]','',x.upper())
    want = plain(name)
    full = [p for p in sorted(library.ROOT.glob('*/*.json')) if plain(p.stem).startswith(want) or len(plain(p.stem))>4 and want.startswith(plain(p.stem))]
    recs = board.records()
    hit = best_match(list(recs.items()),lambda x:x[1]['match'],name,name)
    return full,hit and hit[0]


def compare():
    """Rows (board record, full record, fact, board value, full value) where the ranges of the two do not touch within 1 %."""
    recs = board.records()
    rows = []
    for path in sorted(library.ROOT.glob('*/*.json')):
        mpn = path.stem
        for bp,b in recs.items():
            if not re.match(re.sub(r'^\(\?i\)','',b['match']),mpn,re.I):
                continue
            other = library.load(path)
            if other['class']!=b['class']:
                continue
            for k,p in b['params'].items():
                q = other['params'].get(k)
                if q is None:
                    continue
                v,w = ([x[n] for n in ('min','typ','max') if n in x] for x in (p,q))
                if min(v)>max(w)*1.01 or min(w)>max(v)*1.01:
                    rows.append((bp.name,mpn,k,v,w))
    return rows


def main(argv):
    what = argv[0] if argv else 'check'
    if what=='index':
        return library.main(['','--index'])
    if what=='find' and len(argv)==2:
        full,one = find(argv[1])
        for p in full:
            print('full ',p)
        print('board',one or 'none: the board physics uses its priors for this part')
        return 0 if full or one else 1
    if what=='compare':
        for r in compare():
            print(*r)
        return 0
    if what!='check':
        print(__doc__)
        return 2
    bad = library.main(['',*argv[1:]])
    for path,rec in ({} if argv[1:] else board.records()).items():
        for why in library.check(rec,path):
            print(f'ERROR board/{path.name}: {why}'); bad = 1
    if not argv[1:]:
        print(f'{len(board.records())} board records')
    return bad


if __name__=='__main__':
    sys.exit(main(sys.argv[1:]))
