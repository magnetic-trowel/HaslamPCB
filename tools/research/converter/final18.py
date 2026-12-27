# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Finalist mesh refinement and isolated control diagnostics."""
from pathlib import Path
import sys
from feedback18 import optimize
from provider18 import footprint_area,read,save,require,file_hash
from island18 import field
from score18 import Project,evaluate
from study18 import CASES


def refine(root):
    result = {}
    for name,*_ in CASES:
        d = root/name/'out'
        archive = read(d/'joint.json')
        job = read(d/'flyback.json')
        ledger = read(d/'ledger.json')
        chosen = {}
        for k in archive['ranked']:
            layout = archive['records'][k]['layout']
            chosen.setdefault(layout,k)
            if len(chosen)==3:
                break
        candidates = {}
        for tag,k in chosen.items():
            b = ledger[tag]
            path = d/b['board']
            require(file_hash(path)==b['layout']['sha'],'changed winner')
            x = archive['records'][k]
            design = archive['designs'][x['design']]
            scores = [x['metrics']]
            for span in (.95,.65):
                f = field(path,job['model'],direct=True,span=span)
                metrics,states = evaluate(job,design,Project(f,True),footprint_area(b['layout']),steps=40)
                scores.append(metrics)
            candidates[k] = dict(scores=scores,states=states,design=design,layout=tag)
        k = min(candidates,key=lambda key:candidates[key]['scores'][-1]['cycle_loss_W'])
        analysis = optimize(job,candidates[k]['design'])
        save(d/'regulation.json',analysis)
        result[name] = dict(candidates=candidates,selected=k,settings=len(analysis['settings']),
                            eligible=analysis['eligible'],control=analysis['recommended'])
        print(name,k,analysis['eligible'],[round(v,5) for v in (analysis['recommended'] or {}).get('metrics',[])],flush=True)
        save(root/'finalists.json',result)


if __name__=='__main__':
    refine(Path(sys.argv[1]))
