# SPDX-License-Identifier: GPL-3.0-or-later
"""Extract a blind charging receipt from locked votes and attempts."""
from pathlib import Path
from collections import Counter
from panel12 import W, checked, read, digest, save

def receipt():
    checked()
    votes=W/"votes"
    for k,h in read(votes/"seal.json").items():
        if digest(votes/k)!=h:
            raise ValueError("ballot digest mismatch")
    x=read(W/'delivery.json')
    for key,artifact in (('nominees',votes/'seal.json'),('all_attempts',W/'attempts.json'),
                         ('gate',W/'audit_all.json'), ('frozen',W/'protocol.json')):
        if x[key]!=digest(artifact):
            raise ValueError("expired direct benchmark accounting")
    y=read(W/'costs.json')
    if y['audit_sha256']!=digest(votes/'audit.json'):
        raise ValueError("audit digest mismatch")
    charges={k:v["cost"] for k,v in y['summary'].items()}
    totals=dict(x['sessions']['physical'])
    # Only native and hybrid are separate physical attempts. Hybridblind
    # reuses hybrid and first-drawing diagnostics reuse both original copies.
    for key in ('local_s','review_s','stage_s','cpu_s'):
        totals[key]=sum(charges[k][key]['sum']for k in ['native','hybrid'])
    totals['peak_stage_MiB']=max(charges[k]['peak_stage_MiB']['max'] for k in ['native','hybrid'])
    totals['local_wall_s']=sum(x['physical_local_wall_s'].values())
    totals['serial_s']=totals['model_s']+totals['local_s']
    picks=read(votes/'picks.json')
    nominations=len(read(votes/'digests.json'))
    if x['sessions']['chooser']['sessions']!=nominations:
        raise ValueError("not all nomination calls were charged")
    return dict(receipts={k:digest(W/k)for k in ['votes/seal.json','audit_all.json','attempts.json','delivery.json','costs.json','protocol.json']},
      opportunities=len(read(W/'attempts.json')),nomination_calls=nominations,
      nomination_parse_failures=sum(1 for n in picks.values() if n.get("invalid_response")),
      physical=totals,shared_first=x['sessions']['shared'],nomination=x['sessions']['chooser'],arms=charges,
      scope=y['coverage']+' Physical includes one copy of every observed model response plus all timed stage costs. Per-arm totals have shared inputs and must not be added.')
if __name__=='__main__':
    out=receipt()
    p=W/'fees.json'
    if p.exists():
        if read(p)!=out:raise ValueError("receipt changed")
    else:save(p,out)
    print('fees',digest(p),'nominations',out['nomination_calls'],'invalid',out['nomination_parse_failures'])
    print('physical',out['physical'])
    for a,c in out['arms'].items():
        print(a,*[round(c[n]['max'if n=='peak_stage_MiB'else'sum'],2)for n in ['sessions','total_tokens','model_s','local_s','cpu_s','peak_stage_MiB']])
