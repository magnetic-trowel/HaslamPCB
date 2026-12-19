# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pre-solve predictions versus held-out full field controls."""
from collections import Counter
from pathlib import Path
import sys
from compare16l import compare_campaigns,read
from profile16l import bench


def example(d,campaign):
    """Largest verified loss saving among joint edits that also lower pickup."""
    from render16e import panel,load
    choices = [x for x in campaign['moves']['pairs'] if x['operator']=='joint'
               and x['parts'] and x['delta']['noise_V']<0 and x['delta']['loss_W']<0]
    if not choices:
        return None
    pair = min(choices,key=lambda x:x['delta']['loss_W'])
    rows = []
    for side in ('parent','child'):
        k = pair[side]
        rec = read(d/(k+'.json'))
        ctrl = read(d/(k+'.control'))
        v = ctrl['fine']
        route = read(d/(rec['layout']+'.route'))
        name = k+'.kicad_pcb'
        rows.append((d,dict(id=k,layout=rec['layout'],board=name,sha=ctrl['sha'],
            controller=rec['model']['card']['mpn'],stack=route['stack'],min_efficiency=v['efficiency'],
            vias=len(load(d/name).vias),title=('Before' if side=='parent' else 'After')+'    /    '+', '.join(pair['parts']),
            display=rec['layout']+'   %.4g mV'%(1000*v['noise_V']),**v)))
    panel(rows,'Joint move',d.parent/(d.name+'-move.png'),revision='M16m')
    return pair


def study(d,campaign):
    records = read(d/'joint.json')['records']
    ledger = read(d/'ledger.json')
    calls = Counter()
    detail = Counter()
    for name,item in ledger.items():
        mutation = item.get('mutation') or {}
        if mutation.get('method')!=item['strategy']:
            continue
        w = mutation.get('work',{})
        for k in ('pad_trials','pad_s','local_solves','local_s','local_nodes','parent_nodes',
                  'joint_states','fallback','pad_fallback'):
            calls[k] += w.get(k,0)
        if w.get('joint_states'):
            calls['joint'] += 1
            calls['joint_with_support'] += int(w['chosen_state']>0)
    for x in campaign['moves']['pairs']:
        for k in ('noise_V','loss_W'):
            y = x['delta'][k]
            if y:
                detail[k+'_pairs'] += 1
                estimate = x['estimate']
                guess = estimate['noise_V' if k=='noise_V' else 'weighted_squares']
                detail[k+'_right'] += int(y*guess>0)
                detail[k+'_abstain'] += int(guess==0)
                detail[k+'_field'] += int(y*x['field'][k]>0)
                if k=='noise_V' and 'geometry_V' in estimate:
                    detail['local'] += 1
                    detail['local_right'] += int(y*guess>0)
                    detail['previous_right'] += int(y*estimate['geometry_V']>0)
    errors = Counter()
    for k,a in records.items():
        if 'uncertainty' not in a:
            continue
        control = read(d/(k+'.control'))
        if 'uncertainty' not in control:
            continue
        fast = a['uncertainty']
        cold = control['uncertainty']
        if fast['corner']!=cold['corner']:
            errors['changed_corner'] += 1
            continue
        for x,y in zip(fast['runs'],cold['runs'],strict=True):
            if 'unresolved' in x or 'unresolved' in y:
                errors['unresolved'] += 1
                continue
            errors['matched'] += 1
            for key in ('noise_V','ripple_V','max_C','headroom_A','loss_W'):
                errors[key] = max(errors[key],abs(x[key]-y[key]))
        if a['status']=='verified':
            high = control['fine']['noise_V']
            base = a['metrics']['noise_V']
            # Compare with the original mesh-pair radius at this pitch.
            r = control['mesh_radius_V']
            expanded = a['radius']['noise_V']
            errors['original_inside'] += int(abs(base-high)<=r)
            errors['grid_inside'] += int(abs(base-high)<=max(r,abs(fast['grid']['noise_V']-base)))
            errors['inside'] += int(abs(base-high)<=expanded)
            errors['widened'] += int(expanded>r+1.e-12)
    return dict(calls=calls,signs=detail,uncertainty=errors,example=example(d,campaign))


if __name__=='__main__':
    root = Path(sys.argv[1])
    if sys.argv[2]=='profile':
        bench(root,Path(sys.argv[3]),'lm',(8,9))
    else:
        compare_campaigns(root,int(sys.argv[2]),('l','m'),study,tolerances=True)
