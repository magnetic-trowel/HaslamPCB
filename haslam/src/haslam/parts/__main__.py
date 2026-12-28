# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.parts [check [DIR] | find NAME | generic CLASS [KIND] FACT=VALUE... | index | compare | shares]"""
import re
import sys

from . import board,generic,library,lookuptable,rowtable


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


def describe(name):
    """What the board physics takes for a board text `name`, one line a fact, and every ambiguity of the records behind it."""
    from haslam.excite.beliefs import lookup
    out = [f'  {k} = {typ:g}'+(f' ({lo:g} to {hi:g})' if lo<hi else '')+f'   {src}' for k,(typ,lo,hi,src) in lookup(name).items()]
    full,one = find(name)
    for p in [*full,*([one] if one else [])]:
        out += [f"  {p.stem} AMBIGUOUS ({a['kind']}): {a['says']} Used: {a['used']}" for a in library.load(p).get('ambiguities',[])]
    return out


# a board record's class for a part whose full record has a narrower one: a driver of gates, a converter that drives LEDs or a transformer
WIDER = (('driver','gate_driver'),('driver','controller'),('ic','controller'))


def compare():
    """Rows (board record, full record, fact, board value, full value) where the ranges of the two do not touch within 1 % and no
    ambiguity of the board record says why. A full record named `AO3401A(UMW)` is that maker's part under another maker's number."""
    recs = board.records()
    pattern = {bp:re.compile(re.sub(r'^\(\?i\)','',b['match']),re.I) for bp,b in recs.items()}     # more patterns than re caches
    rows = []
    for path in sorted(library.ROOT.glob('*/*.json')):
        mpn = path.stem
        maker = re.search(r'\(([^()]+)\)$',mpn)
        for bp,b in recs.items():
            if maker and maker[1].lower() not in b.get('manufacturer','').lower() or not pattern[bp].match(mpn):
                continue
            other = library.load(path)
            if other['class']!=b['class'] and (b['class'],other['class']) not in WIDER:
                continue
            said = {k for a in b.get('ambiguities',[]) for k in a['keys']}
            for k,p in b['params'].items():
                if k in said:
                    continue
                q = other['params'].get(k)
                if q is None:
                    continue
                if k=='theta_jc_K_W' and p.get('typ')==other['params'].get('theta_jc_top_K_W',{}).get('typ',0):
                    continue                        # an older board record that holds the top of the case under this name; to be moved with the others
                v,w = ([x[n] for n in ('min','typ','max') if n in x] for x in (p,q))
                if min(v)>max(w)*1.01 or min(w)>max(v)*1.01:
                    rows.append((bp.name,mpn,k,v,w))
    return rows


def main(argv):
    what = argv[0] if argv else 'check'
    if what=='index':
        lookuptable.FILE.write_text(lookuptable.build(board.records()),encoding='utf-8')
        rowtable.DIR.mkdir(exist_ok=True)
        for kind,text in generic.tables().items():
            (rowtable.DIR/f'{kind}.json').write_text(text,encoding='utf-8',newline='\n')
        return library.main(['','--index'])
    if what=='find' and len(argv)==2:
        full,one = find(argv[1])
        for p in full:
            print('full ',p)
        print('board',one or 'none')
        rows = describe(argv[1])
        print('the board physics uses:' if rows else 'the board physics uses its priors for this part',*rows,sep='\n')
        return 0 if full or one else 1
    if what=='generic' and argv[1:] and argv[1] in generic.LAWS:
        known = {k:float(v) for k,_,v in (a.partition('=') for a in argv[2:] if '=' in a)}
        same = next((a for a in argv[2:] if '=' not in a),None)
        for q in generic.LAWS[argv[1]]:
            e = generic.bias_loss(known,same) if q=='loss_ratio' and known.get('bias_V') else generic.estimate(argv[1],q,known,same)
            print(f'{q} = {e.typ:.3g} ({e.low:.3g} to {e.high:.3g})   {e.basis}' if e else f'{q}: no estimate, {e.reason}')
        return 0
    if what=='compare':
        rows = compare()
        for r in rows:
            print(*r)
        return 1 if rows else 0
    if what=='shares':
        for g,(x,n,lo,hi) in board.typ_of_max(board.records().values()).items():
            print(f"{g!r}:({x},{n},{lo},{hi}),"+f'      # in board.TYP_OF_MAX: {board.TYP_OF_MAX.get(g)}'*(board.TYP_OF_MAX.get(g)!=(x,n,lo,hi)))
        moved = board.moved_shares(board.records().values())
        for g,(x,y) in moved.items():
            print(f'MOVED {g}: {x} in the table, {y} now')
        return 1 if moved else 0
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
