# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later


"""Repeat the two M16j grid-sensitive cases at fixed current and phase resolution."""
from pathlib import Path
from time import perf_counter
import sys
from interference16j import pickup,score
from recover16e import checked
from surface16k import network_pair
from joint16 import read,save,file_hash,require


def sweep(root,out):
    results = {}
    for name in ('i-crossing','j-crossing'):
        k = read(root/'results.json')['campaigns'][name]['winners']['efficiency']['id']
        d = root/name
        path = d/(k+'.kicad_pcb')
        cold = read(d/(k+'.cold'))
        require(file_hash(path)==cold['sha'],'changed board')
        m = read(d/(k+'.json'))['model']
        probe = pickup(path,checked(path,m,density=True),step=.00020)
        rows = []
        for pitch in (.48,.30,.24,.18,.15):
            for offset in (0.,.5):
                start = perf_counter()
                matrix = network_pair(path,pitch,shift=(offset*pitch,)*2,backend='MMD_AT_PLUS_A')[1]
                values,_ = score(m,cold['rows'],matrix,probe,512)
                rows.append(dict(pitch_mm=pitch,shift_cells=offset,seconds=perf_counter()-start,
                    **{a:values[a] for a in ('noise_V','electric_V','edge_shift_s')}))
                print(name,rows[-1],flush=True)
        results[name] = dict(id=k,sweep=rows)
        save(out,results)


if __name__=='__main__':
    sweep(Path(sys.argv[1]),Path(sys.argv[2]))
