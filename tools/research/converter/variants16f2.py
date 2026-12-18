# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Untimed electrical crossover control on the winning copper of each rail."""
from pathlib import Path
import sys
from shutil import copyfile
from joint16 import read,save,require,signature,solve,DEFAULT,vector
from audit16 import independent
from audit14b import brute


def test(root,rail):
    point = min((x for x in read(root/'verified.json')['choices'] if x['rail']==rail),key=lambda x:x['loss_W'])
    d = root/(point['arm']+'-'+rail)
    out = root/('variants-'+rail)
    out.mkdir()
    name = point['layout']
    for f in (name+'.route',name+'.kicad_pcb','input.json'):
        copyfile(d/f,out/f)
    r = read(out/(name+'.route'))
    options = [m for m in read(out/'input.json')['options'] if signature(m)==signature(r['model'])]
    data = solve((out,r,options,DEFAULT,{}, {},set()))
    require(data['status']=='extracted','field')
    truth = {}
    for k,x in data['records'].items():
        if x['status']!='verified':
            continue
        _,cold = independent((out,k))
        require('values' in cold and not cold['flags'] and tuple(cold['values'])==vector(x['metrics'],DEFAULT),'cold mismatch')
        truth[k] = cold['values']
        print(rail,k,x['model']['C'],x['model']['L'],x['model']['fs'],truth[k],flush=True)
    save(out/'variants.json',dict(source=point,front=brute(truth,4),records=data['records']))


if __name__=='__main__':
    for rail in sys.argv[2:]:
        test(Path(sys.argv[1]),rail)
