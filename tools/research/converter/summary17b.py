# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cross-check published fronts and collect portable M17b evidence."""
from pathlib import Path
import sys
from report17 import read,save,require,ranking,stats,brute
from study17b import verify,SHA
from profile17b import PRIORS


def bucks(root):
    pairs = {}
    seen = set()
    for d in sorted(root.glob('stepdown-*')):
        fast,j = (read(d/(name+'.json')) for name in ('screen','joint'))
        def vectors(data):
            return {k:[data['records'][k]['metrics'][a]*(-1 if a=='headroom_A' else 1)
                       for a in j['axes']] for k in j['ranked']}
        left,right = vectors(fast),vectors(j)
        require(brute(right)==set(j['front']),'buck direction or frontier error')
        for k in j['ranked']:
            seen.add(read(d/(j['records'][k]['layout']+'.route'))['copper'])
        pairs[d.name] = dict(clock=read(d/'timing.json'),screened=len(fast['names']),
                deferred=len(j['deferred']),axes=j['axes'],comparison=ranking(left,right),
                errors={a:stats(abs(left[k][i]-right[k][i]) for k in left) for i,a in enumerate(j['axes'])})
    return dict(runs=pairs,copper=len(seen),pulses=read(root/'buck/pulses.json'),
                transients=read(root/'buck/vendor17.json'),stage=read(root/'buck/stage.json'))


def summarize(root):
    manifest = verify(root)
    intake = read(root/'briefs.json')
    require(len(intake)==len(manifest['briefs']),'incomplete intake')
    for b,r in zip(manifest['briefs'],intake,strict=True):
        require(('scenario' in b)==(r['status']=='research_ready'),'unexpected request disposition')
    for i in (0,2,4):
        require(intake[i]['spec']==intake[i+1]['spec'],'paraphrase mismatch')
    for name,j in read(root/'manifest.json').items():
        require(j['spec']==intake[2 if j['rail']=='boost' else 4]['spec'],'wrong spec')
        require(read(root/name/'policy.json')['axes'][:2]==['cycle_loss_W','cycle_high_W'],'unweighted search')
    h = root/'hosts'
    checks = read(h/'duty.json')
    fits = read(h/'plan.json')['jobs']
    host = dict(compatible=sum(j['eligible_hosts'] for j in fits),total=sum(j['total_hosts'] for j in fits),
                summary=read(h/'summary.json'),direct=read(h/'audit.json'),clock=read(h/'cold-clock.json'),
                max_delta=max(x['max_delta'] for x in checks),
                winners={k:dict(name=v['name'],key=v['id'],metrics=v['full'],point=v['duty'])
                         for k,v in read(h/'cycle.json').items()})
    confirmed = read(root/'confirmed.json')
    require(len(confirmed)==12,'missing confirmations')
    endpoints = {k:dict(screen=v['screen'],direct=v['duty']['worst'],errors=v['errors']) for k,v in confirmed.items()}
    rated = {k:x['duty']['metrics'] for k,x in read(root/'rated-confirmed.json').items()}
    sensitivity = read(root/'sensitivity.json')['pairs']
    result = dict(rated_controls=rated,diode_pairs=sensitivity,confirmations=endpoints,frozen_manifest_sha256=SHA,priors=PRIORS,acceptance=manifest,
                  intake=[{k:r.get(k) for k in ('status','spec','issues','blockers','eligible')} for r in intake],
                  buck=bucks(root),native=read(root/'results.json'),hosts=host,winners=read(root/'winners.json'),
                  release=False)
    save(root/'evidence.json',result)


if __name__=='__main__':
    summarize(Path(sys.argv[1]))
