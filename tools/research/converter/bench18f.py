# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Alternate identical numbers of new physical trials in a warm single worker."""
from pathlib import Path
from time import perf_counter
from sys import argv
from collections import Counter
from cell18d import routed,ADI,DD,normalize
from search18f import work,read,save,screen,profile


if __name__=='__main__':
    root = Path(argv[1])
    folder = root/'timing'
    folder.mkdir(exist_ok=True)
    raw = read(Path('cell18f.json'))
    old = normalize(raw)
    plans = list(screen(profile(raw))[0].values())
    rows = []
    for i in range(-1,18):
        for modern in (i%2==0,i%2!=0):
            name = 'preset' if modern else 'adjustable'
            p,seed = folder/f'{name}{i}.kicad_pcb',8042900+i
            start = perf_counter()
            if modern:
                b = work((p,plans[i%len(plans)],seed,None))
            else:
                b = routed((p,old,[ADI,DD[0]][i%2],seed,None))
            wall = perf_counter()-start
            if i>=0:
                rows.append(dict(name=name,seed=seed,wall=wall,routed='layout' in b,
                    scored=len(b.get('choices',b.get('alternatives',{})))))
                save(root/'timing.json',rows)
                print(i,name,wall,flush=True)
