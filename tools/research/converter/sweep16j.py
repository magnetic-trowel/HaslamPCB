# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Hold induction and power fixed while testing electric mesh direction."""
from pathlib import Path
import sys
from joint16 import read,save
from recover16e import checked
from interference16j import score,pickup
from noise16i import field


def sweep(root):
    results = read(root/'results.json')
    out = {}
    for arm in ('i-crossing','j-crossing'):
        d = root/arm
        k = results['campaigns'][arm]['winners']['efficiency']['id']
        p = d/(k+'.kicad_pcb')
        m = read(d/(k+'.json'))['model']
        rows = read(d/(k+'.cold'))['rows']
        probe = pickup(p,checked(p,m,density=True),step=.00020)
        trials = []
        for pitch in (.135,.10,.08,.065,.055):
            v,_ = score(m,rows,field(p,pitch,adaptive=True),probe,512)
            trials.append(dict(pitch_mm=pitch,**{a:v[a] for a in ('noise_V','electric_V','edge_shift_s')}))
            print(arm,trials[-1],flush=True)
        out[arm] = dict(id=k,sweep=trials)
    save(root/'sweep.json',out)


if __name__=='__main__':
    sweep(Path(sys.argv[1]))
