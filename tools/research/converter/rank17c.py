# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired light-load model replay on the same rated solutions, with direct controls."""
from pathlib import Path
import sys
from time import sleep
from study17c import read,save,verify,restore,timed,batch,ProcessPoolExecutor
from buck16b import retry,collect,scores,AXES,CYCLE,publish,unique
from report17 import ranking,stats
from random import Random


def run(root):
    m = verify(root)
    axes = [*CYCLE,*AXES]
    for seed in m['seeds']:
        d = root/f'stepdown-{seed}'
        if (d/'rank.json').exists():
            continue
        while not (d/'screen-clock.json').exists():
            sleep(10)
        h,models = restore(d)
        # This held-out run decouples rated extraction and weighted scoring.
        h['light_load'] = 'M17c'
        save(d/'input.json',h)
        names = unique([read(p) for p in sorted(d.glob('*.route'))])
        retry(d,models,names,False)
        a,b = [collect(d,{k:dict(x,light_load=mode) for k,x in models.items()},names)
               for mode in ('M17b','M17c')]
        before,after = [scores(x,axes) for x in (a,b)]
        assert before.keys()==after.keys()
        old = min(before,key=before.get)
        new = min(after,key=after.get)
        # Always include the new and old leaders, plus random archive controls.
        direct = sorted({old,new,*sorted(after,key=after.get)[:3],
                         *Random(seed).sample(sorted(after),6)})
        save(d/'screen.json',dict(records=b,direct=direct,axes=axes,attempts=m['buck_per_seed'],
             names=names,deferred=sorted(set(names)-set(direct))))
        for x in models.values():
            x['light_load'] = 'M17c'
        def check():
            with ProcessPoolExecutor(2) as pool:
                batch(pool,d,models,direct,True)
            return publish(d,models)
        result,clock = timed(check)
        ref = scores(result['records'],axes)
        report = dict(routed=len(names),eligible=len(after),old=old,new=new,
            shift=stats(abs(after[k][0]-before[k][0]) for k in after),
            model_comparison=ranking(before,after),direct_comparison=ranking({k:after[k] for k in ref},ref),
            error_W=stats(abs(after[k][0]-ref[k][0]) for k in ref),
            direct_clock=clock,screen_clock=read(d/'screen-clock.json'),
            old_cost_W=after[old][0]-after[new][0])
        save(d/'rank.json',report)
        print(seed,report['eligible'],report['direct_comparison'],flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]))
