# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold serial timing and independent unprojected switching checks."""
from pathlib import Path
from time import perf_counter
import json
import numpy as np
from bench84 import load_mesh,direct,Anchor,GRANT,PORTS,SPANS,digest
from buck85 import simulate


def replay(root,mode):
    # First complete family of each kind, chosen without reading objectives.
    first = {}
    for s in json.loads((root/'manifest.json').read_text())['seeds']:
        pair = json.loads((root/f'{s}.json').read_text())
        first.setdefault(pair[0]['kind'],pair)
        if len(first)==3:
            break
    if len(first)!=3:
        raise ValueError('need three routing classes')
    results = []
    for kind,pair in first.items():
        paths = [root/(r['id']+'.kicad_pcb') for r in pair]
        if any(digest(p)!=r['sha256'] for p,r in zip(paths,pair)):
            raise ValueError('changed geometry')
        if mode=='control':
            for p,r in zip(paths,pair):
                m = load_mesh(p,SPANS[1])
                full = simulate(p,m,True,full=True)
                refined = simulate(p,m,True,pitch=.1)
                row = dict(id=p.stem,kind=kind,full=full,refined=refined,
                           fine=r['fine']['buck']['values'])
                print(row,flush=True)
                results.append(row)
        elif mode=='serial':
            a,b = [load_mesh(p,SPANS[0]) for p in paths]
            t = perf_counter()
            anchor = Anchor(a,PORTS,grant=GRANT)
            startup = perf_counter()-t
            samples = []
            def cold():
                t = perf_counter()
                z = direct(b,PORTS,grant=GRANT)
                return z,perf_counter()-t
            for i in range(3):
                if i%2:
                    ref,seconds = cold()
                z,stats = anchor.trial(b)
                if not i%2:
                    ref,seconds = cold()
                np.testing.assert_allclose(z,ref,rtol=1e-7,atol=1e-10)
                samples.append([seconds,stats['seconds']])
            del anchor
            row = dict(kind=kind,id=paths[1].stem,startup=startup,samples=samples)
            print(row,flush=True)
            results.append(row)
        else:
            raise ValueError('unknown replay')
    (root/(mode+'.json')).write_text(json.dumps(results,allow_nan=False))


if __name__=='__main__':
    import sys
    replay(Path(sys.argv[1]),sys.argv[2])
