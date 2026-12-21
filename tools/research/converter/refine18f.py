# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reprice the complete geometry archive with a revised pulse law, without new routing."""
from search18f import *
import numpy as np
from board15 import file_hash


def refine(base):
    s = profile(read(base/'input.json')['raw'])
    plans,_ = screen(s)
    ledger = read(base/'ledger.json')
    before = rank(ledger)
    for b in ledger.values():
        if 'board' not in b:
            continue
        require(file_hash(base/b['board'])==b['layout']['sha'],'changed geometry')
        opt = plans[b['template']['part']]
        require(set(b['choices'])==set(opt),'re-screen required')
        for tag,x in b['choices'].items():
            require(x['design']==opt[tag]['d'],'BOM changed')
            x['metrics'] = score(opt[tag],np.asarray(b['R']),np.asarray(b['L']),
                                b['layout']['area_mm2'],b['layout']['quality']['neck_mm'])
    after = rank(ledger)
    save(base/'ledger.json',ledger)
    save(base/'summary.json',dict(front=after,release=False,previous=before))
    print('Refined',len(before),len(after),len(set(before)&set(after)),after[0])


if __name__=='__main__':
    refine(Path(argv[1]))
