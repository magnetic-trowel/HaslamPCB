# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Revisit unresolved extractions from a completed, unaudited study without re-evolving."""
from pathlib import Path

from joint16 import solve,read,save,require,digest,vector,prune,export,alternatives,file_hash
from study16d import timed


def revisit(out):
    result = read(out/'joint.json')
    policy = read(out/'policy.json')
    require(policy.get('portfolio') and policy['variants']==1 and not (out/'audit.json').exists(),
            'expected unaudited portfolio with one assignment')
    ledger = read(out/'ledger.json')
    axes = result['axes']
    records = result['records']
    recovered = {}
    for k,x in ledger.items():
        if x['status']!='unresolved_field':
            continue
        route = read(out/(k+'.route'))
        m = route['model']
        require(file_hash(out/(k+'.kicad_pcb'))==route['sha'] and x['model']==digest(m),'stale retry')
        new = solve((out,route,[m],axes,{},policy['quotes'],set()))
        if new['status']!='extracted':
            continue
        recovered[k] = x
        records.update(new.pop('records'))
        ledger[k] = dict(x,**new)
        ledger[k].pop('reason')
        ledger[k]['initial_failure'] = x['reason']
    if recovered:
        valid = {k:vector(r['metrics'],axes) for k,r in records.items() if r['status']=='verified'}
        front = sorted(prune(valid),key=lambda k:(valid[k],k))
        result.update(front=front,ranked=front+sorted(set(valid)-set(front),key=lambda k:(valid[k],k)),
                      exports={k:result['exports'].get(k) or export(out,k) for k in front},
                      status='verified_candidates' if front else 'search_exhausted')
        result['recommendation'] = alternatives(result)
        result['ranges'] = {a:[min(records[k]['metrics'][a] for k in front),
                                max(records[k]['metrics'][a] for k in front)] for a in axes} if front else {}
        save(out/'retry-log.json',dict(original=recovered,original_seconds=result['seconds']))
        save(out/'ledger.json',ledger)
        save(out/'joint.json',result)
    return list(recovered)


def close(out):
    t = read(out/'timing.json')
    if not any(x['status']=='unresolved_field' for x in read(out/'ledger.json').values()):
        return
    start = (out/'timing.json').stat().st_mtime-t['wall_s']
    changed,cost = timed(lambda:revisit(out))
    if changed:
        save(out/'retry-time.json',dict(before=t,additional=cost,changed=changed,start=start))
        t['wall_s'] += cost['wall_s']
        t['peak_RSS_MiB'] = max(t['peak_RSS_MiB'],cost['peak_RSS_MiB'])
        t['samples'] += cost['samples']
        save(out/'timing.json',t)
        print('Recovered',changed,flush=True)


if __name__=='__main__':
    import sys
    close(Path(sys.argv[1]))
