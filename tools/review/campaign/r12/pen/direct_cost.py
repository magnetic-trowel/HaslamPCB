# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-lock direct drawing attempts, charges and failure mechanisms.

Read only sealed responses, trial outputs and the independent handoff.
No additional decision is taken by this script.
"""
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median
import re

from cost10 import metered
from panel12 import W, branches, checked, digest, jobs, read, save

def summarize():
    checked()
    votes = W / 'votes'
    for k,h in read(votes/'seal.json').items():
        assert digest(votes/k) == h
    attempts=read(W/'attempts.json')
    costs=read(W/'costs.json')
    picks=read(votes/'picks.json')
    if costs['audit_sha256'] != digest(votes/'audit.json') or len(attempts) != 112:
        raise ValueError("missing sealed costs or attempts")
    metrics = {}
    errors=defaultdict(Counter)
    terms=defaultdict(Counter)
    stats=defaultdict(Counter)
    timing=defaultdict(Counter)
    profile=defaultdict(list)
    sessions={}
    series=defaultdict(dict)
    selected=Counter()
    roles={}
    evidence={}
    for one in attempts:
        board=one['board']
        k=f"{board}-{one['seed']}"
        arm=one['arm']
        turn=int(one['id'][4:])
        assisted=arm=='hybrid'
        stem,mode=branches(turn)[int(assisted)]
        p=W/(stem+mode)/k
        origin=W/stem/'jobs'/k
        session=read(origin/'session.json')
        token=(stem,k)
        previous=sessions.setdefault(token,metered(session))
        assert previous==metered(session)
        trial=read(p/'result.json')
        assert trial['source_intact'] and digest(p/'result.json')==one['receipt']
        if one['chosen']:
            selected[arm]+=1
        n=one['opens'] or 0
        e=one['errors'] or {}
        if one['state']=='native':
            label='clear'
        elif not one['compiled']:
            label='uncompiled'
        elif n and e:
            label='both'
        elif n:
            label='opens'
        else:
            label='errors'
        counts=stats[arm]
        counts[label]+=1
        counts['opens_total']+=n
        counts['errors_total']+=sum(e.values())
        counts['native_attempts']+=bool(one['attempted'])
        counts['fit_fallback']+=one['basis']=='fallback'
        counts['fit_direct']+=one['basis'] not in (None,'fallback')
        counts['observed_moves']+=bool((p/'observations.json').exists() and read(p/'observations.json').get('fitted'))
        counts['observed_path_changes']+=bool((p/'observations.json').exists() and read(p/'observations.json').get('drawing_changes'))
        counts['omitted_measurements']+=bool(assisted and label=='clear' and not (p/'measured.json').exists())
        counts['incomplete_measurements']+=bool((p/'record.json').exists() and read(p/'record.json').get('issues'))
        errors[arm].update(e)
        for task,x in trial.get('stages',{}).items():
            timing[arm][task+'_wall_s']+=x['wall_s']
        profile[arm].append(trial['total_s'])
        prev=series[k].setdefault(arm,[])
        assert len(prev)==turn-1
        prev.append(label)
        if board not in roles:
            root=Path(jobs('first')[k]['data'])
            tests=read(root/'checks.json')
            plan=read(root/'roles.json')
            roles[board]={'load':set(read(root/'loads.json')),
                          'drive':{n for obj in tests.get('loops',{}).values() for n,a,b in obj.get('drive',[])},
                          'receiver':{n for obj in tests.get('loops',{}).values() for n,a,b in obj.get('receiver',[])},
                          'sensitive':set(plan.get('preserve_nets',[]))}
        if n:
            drc=read(p/'drc.json')
            assert len(drc['unconnected_items'])==n
            for row in drc['unconnected_items']:
                names={m.group(1) for item in row.get('items',[])
                       for m in [re.search(r'\[(.*?)\]',item.get('description',''))] if m}
                terms[arm]['gaps']+=1
                if not names:
                    terms[arm]['unknown_net']+=1
                for role,nets in roles[board].items():
                    terms[arm][role]+=bool(names&nets)
        if one['compiled']:
            direct=read(p/'geometry.json')
            assert digest(p/'geometry.json')==trial['compiled']
            if k not in evidence:evidence[k]={}
            evidence[k][f'{arm}{turn}']=dict(vias=len(direct.get('vias',[])),traces=len(direct.get('tracks',[])),
                                              pours=len(direct.get('pours',[])),option=one.get('basis'))
    draws=len(sessions)
    assert draws==98
    physical=Counter()
    for session in sessions.values():
        physical.update(session)
    chooser=Counter()
    for label,pick in picks.items():
        if 'answer'in pick:
            chooser.update(metered(pick))
    assert len(picks)==70
    physical.update(chooser)
    first=Counter()
    for (stem,k),v in sessions.items():
        if stem=='first':first.update(v)
    assert physical['sessions']==draws+chooser['sessions']
    actual=Counter()
    for arm in ['native','hybrid']:
        single=costs['summary'][arm]['cost']
        for a in ['input_tokens','output_tokens','cached_input_tokens']:
            actual[a]+=single[a]['sum']
    for k in actual:
        blind=sum(metered(entry)[k] for lab,entry in picks.items() if lab.endswith('-hybridblind') and 'answer' in entry)
        assert actual[k]-first[k]+blind==physical[k]
    for arm in ['native','hybrid']:
        data=costs['summary'][arm]
        metrics[arm]=dict(outcomes=stats[arm],errors=errors[arm],open_roles=terms[arm],
          timings=timing[arm],median_trial_s=median(profile[arm]),prefix=data['prefix_clean'],
          strict_pending=True,nominations=selected[arm])
    per={}
    for k,seq in series.items():
        per[k]=dict(attempts=seq,choices={arm:picks[k+'-'+arm]['choice'] for arm in costs['summary']},
                    first_became_clean={a:next((i for i,x in enumerate(s,1)if x=='clear'),None)
                                        for a,s in seq.items()})
    wc={str(t):read(W/('turn%d.json'%t))['wall_s'] for t in range(1,5)}
    return dict(frozen=digest(W/'protocol.json'),nominees=digest(votes/'seal.json'),
                all_attempts=digest(W/'attempts.json'),gate=digest(W/'audit_all.json'),
                sessions=dict(physical=physical,chooser=chooser,shared=first),
                lane=metrics,physical_local_wall_s=wc,cases=per,
                scopes='Roles overlap and are counted once per native gap. Uncompiled starts remain failures. Native yield is provisional until independent gates. Full first-drawing costs charged to each runnable strategy separately, counted once in physical usage. Hybridblind reuses hybrid drawings. First controls reuse originals.',
                geometry=evidence)
if __name__=='__main__':
    payload=summarize()
    target=W/'delivery.json'
    if target.exists():assert read(target)==payload
    else:save(target,payload)
    print('delivery',digest(target))
    print('physical',payload['sessions']['physical'])
    costs=read(W/'costs.json')['summary']
    for k,v in costs.items():
        print(k,v['prefix_clean'],v['selected'],
              {a:round(v['cost'][a]['sum' if a!='peak_stage_MiB' else 'max'],2)
               for a in ['sessions','total_tokens','local_s','cpu_s','model_s','serial_s','peak_stage_MiB']})
    for a,v in payload['lane'].items():print(a,v['outcomes'],v['open_roles'],v['errors'].most_common(5))
