# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two brief-scan outputs on boards both have: cells, rails, feedback victims, decap ICs, structure kinds."""
import json, sys, glob, collections
def load(d):
    out = {}
    for f in glob.glob(f"{d}/*.jsonl"):
        for l in open(f):
            r = json.loads(l); out[r['board']] = r
    return out
A, B = load(sys.argv[1]), load(sys.argv[2])
com = [b for b in B if b in A and 'error' not in A[b] and 'error' not in B[b] and 'rails' in A[b] and 'rails' in B[b]]
print('boards compared', len(com), ' errors B', sum(1 for b in B if 'error' in B[b]))
def diff(key, f):
    g = l = 0; gb = lb = 0; ex = []
    for b in com:
        a, c = f(A[b]), f(B[b])
        if c - a: gb += 1; g += len(c - a); ex.append((b, sorted(c - a)[:3], 'gain'))
        if a - c: lb += 1; l += len(a - c); ex.append((b, sorted(a - c)[:3], 'lost'))
    print(f"{key:14s} A {sum(len(f(A[b])) for b in com):6d} B {sum(len(f(B[b])) for b in com):6d}  gained {g} on {gb} boards, lost {l} on {lb} boards")
    return ex
ex = {}
ex['cells'] = diff('cells', lambda r: {c['id'] for c in r['cells']})
ex['rails'] = diff('rails', lambda r: set(r['rails']))
ex['feedback'] = diff('feedback', lambda r: set(r['feedback']))
ex['decap_ics'] = diff('decap ICs', lambda r: set(r['decap_ics']))
kinds = collections.Counter(); kb = collections.Counter()
for b in com:
    kinds.update(A[b]['kinds']); kb.update(B[b]['kinds'])
print('kinds A->B', {k: (kinds[k], kb[k]) for k in sorted(set(kinds) | set(kb)) if kinds[k] != kb[k]})
w = lambda r: len(r.get('converters_without_cell') or [])
print('converters without cell A', sum(w(A[b]) for b in com), 'B', sum(w(B[b]) for b in com))
if len(sys.argv) > 3:
    for k in sys.argv[3].split(','):
        print(f'--- {k} examples'); [print('  ', e) for e in ex[k][:int(sys.argv[4]) if len(sys.argv) > 4 else 12]]
