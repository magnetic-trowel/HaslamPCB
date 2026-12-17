# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct the accepted boards from seeds without using any saved tracks."""
from pathlib import Path
import json
from audit10 import population
from evolve10 import Choice,build,place,mutate,recover,render


def replay(out):
    items = population(out)
    positions = {}
    robust = json.loads((out/'run.json').read_text()).get('passive_retry',False)
    for item in items:
        p = build(Choice(**item['choice']))
        seed = item['seed']
        pos = (mutate(p,positions[item['parent']],seed) if item['parent'] else place(p,seed))
        positions[item['id']] = pos
        if pos!={k:tuple(v) for k,v in item['pos'].items()}:
            raise ValueError('placement drift '+item['id'])
        tracks,vias = recover(p,pos,seed,item['rows'][1]['width'],[],robust)
        for r in item['rows']:
            traces = [(*t[:-1],min(r['width'],t[-1])) for t in tracks]
            if render(p,pos,item['stack'],traces,vias)!=(out/(r['id']+'.kicad_pcb')).read_text():
                raise ValueError('copper drift '+r['id'])
    print('Reconstructed',2*len(items),'boards')


if __name__=='__main__':
    import sys
    replay(Path(sys.argv[1]))
