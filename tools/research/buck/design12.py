# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recommend a research design from fresh runs or a verified M11 archive."""
import argparse
import csv
import hashlib
import json
from math import isfinite
from pathlib import Path
import sys
from time import perf_counter

from catalog9b import Choice, build, records
from intake import read_json
from brief12 import conflicts
from pareto10 import prune

DOCS = Path(__file__).resolve().parents[3]/'docs/research/physics'
FILES = {
    'buck-m11-exploration.csv':'2f618052f3c037d812d8dfd95e0efd049f273983b7c56e631c9d24722d7d36ea',
    'buck-m11-challenges.json':'09cdf3273924926b43c31b4d4d019e40a15575dce6dfaee5fea4d20e2b83567b',
}
DOMAIN = dict(topology='single_nonisolated_synchronous_buck', vin_V=[11,15],
              vout_nominal_V=3.32, power_out_W=5)
AXES = ('loss_W','ripple_V','max_C')
METRICS = AXES + ('headroom_A','phase_deg','gain_dB')
PRIORITIES = dict(efficiency=0,ripple=1,temperature=2)
CONTROLLERS = dict(discrete='LM27402MH/NOPB',integrated='TPS62933DRLR')


def contract():
    """Keep the agent's input vocabulary separate from engineering controls."""
    text = dict(type='string',minLength=1)
    number = dict(type='number')
    fields = dict(topology=dict(type='string',description='Use single_nonisolated_synchronous_buck for this topology.'),
                  vin_V=dict(type='array',items=number,minItems=2,maxItems=2),
                  vout_nominal_V=number,power_out_W=number,
                  controller=dict(text,description='Only a mandatory manufacturer part number.'),
                  loss_W=dict(number,description='Upper bound on sampled loss.'),
                  ripple_V=dict(number,description='Maximum peak-to-peak ripple with a 20 MHz filter.'),
                  max_C=dict(number,description='Peak temperature ceiling at 25 C ambient.'),
                  other=dict(text,description='Preserve any other hard requirements here to block an unsupported match.'))
    return dict(name='design_buck',
                description='Copy the brief and extract explicit requirements. Omit unknowns. '
                            'Ask only for missing intent. Report the recommendation with its limitations.',
                parameters=dict(type='object',additionalProperties=False,required=['schema','brief'],
                    properties=dict(schema=dict(const='haslam.design/1'),brief=text,
                        required=dict(type='object',properties=fields,additionalProperties=False),
                        alternatives=dict(oneOf=[dict(type='integer',minimum=1),dict(enum=['front','all'])],
                            description='Omit initially. On request give N other layouts, all frontier layouts or all eligible layouts.'),
                        suggested_controller=dict(text,description='Optional chip lead for comparison.'),
                        priority=dict(enum=list(PRIORITIES),description='Only if the human states a preference.'))))


def population(folder):
    for name,digest in FILES.items():
        data = (folder/name).read_bytes().replace(b'\r\n',b'\n')
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError('M11 evidence revision mismatch')
    with (folder/'buck-m11-exploration.csv').open(encoding='utf8',newline='') as stream:
        for row in csv.DictReader(stream):
            if row['release']!='False' or row['reasons']:
                continue
            key = row['candidate']
            stage,clock,choke,*rest = key.split('/')[1].split('-')
            d = Choice(stage,int(clock),choke,*map(int,rest[:-1]),rest[-1])
            metrics = {k:float(row['reference_'+k]) for k in METRICS if row['reference_'+k]}
            yield key,(d,metrics,row)


def select(candidates,priority):
    vectors = {k:tuple(m[a] for a in AXES) for k,(_,m,_) in candidates.items()}
    front = prune(vectors)
    ranges = [(min(v),max(v)-min(v)) for v in zip(*(vectors[k] for k in front))]

    def rank(k):
        # Use the front's span so one poor dominated design cannot change the choice.
        regret = [(v-lo)/span if span else 0 for v,(lo,span) in zip(vectors[k],ranges)]
        first = regret[PRIORITIES[priority]] if priority else 0
        m = candidates[k][1]
        return (first,max(regret),sum(regret),-m['headroom_A'],
                -m.get('phase_deg',0),-m.get('gain_dB',0),k)

    return min(front,key=rank),front,rank


def layouts(candidates,key,front,rank,count):
    """Keep one compensation choice per geometry. Spread small subsets over the trade-offs."""
    def board(k):
        return candidates[k][2]['sha256']

    def values(k):
        return candidates[k][1]

    representatives = {}
    for k in sorted(candidates,key=lambda k:(k not in front,rank(k))):
        representatives.setdefault(board(k),k)
    others = [k for k in representatives.values() if board(k)!=board(key)]
    summary = dict(eligible=len(representatives),front=len({board(k) for k in front}),
                   best_available_change={a:min(values(k)[a] for k in front)-values(key)[a]
                                          for a in AXES})
    if count is None:
        return summary
    choices = [k for k in others if k in front]
    if isinstance(count,int) and count<len(choices):
        spans = {a:max(values(k)[a] for k in front)-min(values(k)[a] for k in front)
                 for a in AXES}

        def distance(i,j):
            return sum(((values(i)[a]-values(j)[a])/span)**2
                       for a,span in spans.items() if span)

        chosen = [key]
        for _ in range(count):
            k = max(choices,key=lambda i:min(distance(i,j) for j in chosen))
            chosen.append(k)
            choices.remove(k)
        choices = chosen[1:]
    elif count!='front':
        choices = others if count=='all' else others[:count]
    summary['alternatives'] = [
        dict(candidate=k,controller=CONTROLLERS[candidates[k][0].stage],pareto=k in front,
             change_from_recommendation={a:values(k)[a]-values(key)[a] for a in AXES},
             headroom_A=values(k)['headroom_A'],phase_deg=values(k).get('phase_deg'),
             gain_dB=values(k).get('gain_dB')) for k in choices]
    return summary


def design(request,*,detail=False,folder=DOCS,fresh=None,run=None,accelerated=None,verify_margins=False):
    started = perf_counter()
    if verify_margins and accelerated is None:
        raise ValueError('extended verification requires a new accelerated run')
    if sum(p is not None for p in (fresh,run,accelerated))>1:
        raise ValueError('choose one run source')
    if accelerated is not None:
        fresh = accelerated
    base = dict(schema='haslam.design-report/1',release=False)
    if not isinstance(request,dict) or request.get('schema')!='haslam.design/1':
        raise ValueError('expected haslam.design/1')
    brief = request.get('brief')
    if not isinstance(brief,str) or not brief.strip():
        raise ValueError('missing human brief')
    required = request.get('required',{})
    if not isinstance(required,dict):
        raise ValueError('required must be an object')
    count = request.get('alternatives')
    if 'alternatives' in request and count not in ('front','all') and not (type(count) is int and count>0):
        raise ValueError('alternatives must be a positive count, front or all')
    unknown = (set(request)-{'schema','brief','required','priority','suggested_controller','alternatives'}
               | (set(required)-set(DOMAIN)-{'controller',*AXES}))
    if unknown:
        return dict(base,status='unsupported',fields=sorted(unknown))
    missing = [k for k in DOMAIN if k not in required]
    if missing:
        return dict(base,status='needs_intent',missing=missing,
                    next_action='Extract these from the brief. Ask only for unresolved quantities.')
    mismatch = [k for k,v in DOMAIN.items() if required[k]!=v]
    if mismatch:
        return dict(base,status='unsupported',fields=mismatch)
    priority = request.get('priority')
    if priority is not None and (not isinstance(priority,str) or priority not in PRIORITIES):
        return dict(base,status='unsupported',fields=['priority'])
    for obj,k in [(required,'controller'),(request,'suggested_controller')]:
        if k in obj and (not isinstance(obj[k],str) or not obj[k].strip()):
            raise ValueError('expected controller part number')
    limits = {k:required[k] for k in AXES if k in required}
    if any(type(v) not in (int,float) or not isfinite(v) for v in limits.values()):
        raise ValueError('expected finite upper limits')
    suspect = conflicts(brief,required)
    if suspect:
        return dict(base,status='needs_intent',review=suspect,
                    next_action='Reconcile these fields with the original brief. Preserve unsupported requirements '
                                'in required.other. Ask only if the wording remains ambiguous.')
    controller = required.get('controller')
    suggested = request.get('suggested_controller')
    if controller and controller not in CONTROLLERS.values():
        return dict(base,status='needs_model',controller=controller,
                    next_action='Source the manufacturer datasheet, package and model for engineering review.')
    session = None
    if fresh is not None or run is not None:
        from run12 import prepare
        session = prepare(Path(fresh if fresh is not None else run),controller,fresh is not None,
                          accelerated=accelerated is not None,verify_margins=verify_margins)
    def eligible():
        rows = session.population(limits,controller) if session else population(folder)
        return {k:v for k,v in rows if (not controller or CONTROLLERS[v[0].stage]==controller)
                and all(v[1][axis]<=limit for axis,limit in limits.items())}
    candidates = eligible()
    if session and session.manifest.get('accelerated'):
        if not candidates or count=='all' or (isinstance(count,int) and
                count>=len({candidates[k][2]['sha256'] for k in select(candidates,priority)[1]})):
            session.complete(controller)
            candidates = eligible()
    base.update(method='M11 frozen simulation replay',required=required,
                assumptions=dict(ambient_C=25,load='steady full power',ripple_filter_Hz=20000000,
                                 nominal_kHz=500,inductance_uH=5.6),
                coverage=dict(vin_V=[11,13,15],builds=5,conditions_per_design=108,
                              designs=224,layouts=44,hardware=False),
                uncertainty=['Separate sampled extrema may occur at different conditions.',
                             'Continuous worst cases, yield and model error are unknown.',
                             'Finer integrated thermal meshes shifted peaks by up to 1.41 C.'],
                unchecked=['startup and load steps','EMI','production and sourcing','hardware correlation'])
    if session:
        session.describe(base)
        base['intent_sha256'] = hashlib.sha256(json.dumps(request,sort_keys=True,
                                                         allow_nan=False).encode()).hexdigest()
        base['source'] = 'generated' if fresh is not None else 'verified run reuse'
    if not candidates:
        return dict(base,status='no_sampled_match')
    key,front,rank = select(candidates,priority)
    d,m,row = candidates[key]
    parts = build(d)
    mpn = parts['U1']['mpn']
    if mpn!=CONTROLLERS[d.stage]:
        raise ValueError('catalog mismatch')
    if suggested:
        matching = {k:v for k,v in candidates.items() if CONTROLLERS[v[0].stage]==suggested}
        proposal = dict(mpn=suggested,selected=mpn==suggested,
                        modeled=suggested in CONTROLLERS.values(),eligible=len(matching))
        if matching and mpn!=suggested:
            alternative,_,_ = select(matching,priority)
            proposal['change_with_suggested_part'] = {
                k:matching[alternative][1][k]-m[k] for k in AXES}
        base['suggestion'] = proposal
    if priority:
        balanced,_,_ = select(candidates,None)
        if balanced!=key:
            base['change_from_balanced'] = {k:m[k]-candidates[balanced][1][k] for k in AXES}
    stages = {d.stage}
    if count is not None:
        stages.update(v[0].stage for v in candidates.values())
    if 'integrated' in stages:
        base['unchecked'].append('integrated internal compensation and assumed bridge timing')
    if 'discrete' in stages:
        base['unchecked'].append('discrete fault protection and averaged loop model accuracy')
    if not priority:
        efficient = min(front,key=lambda k:(candidates[k][1]['loss_W'],rank(k)))
        if efficient!=key:
            base['change_if_prioritizing_efficiency'] = {
                k:candidates[efficient][1][k]-m[k] for k in AXES}
    base.update(status='research_candidate',candidate=key,controller=mpn,
                layouts=layouts(candidates,key,front,rank,count),
                follow_up='Set alternatives to a count, front or all for other layouts. Best changes are independent.',
                sampled_extrema=m,eligible=len(candidates),front_size=len(front),
                selection=dict(priority=priority,axes=AXES,
                               rule='Priority first, then smallest maximum normalized loss of performance.'))
    if detail:
        bom = records(parts)
        base['evidence'] = dict(brief=brief,revision='59c15221',sha256=FILES,
            board_sha256=row['sha256'],pilot=row['pilot']=='True',
            sources=bom['sources'],unselected_parts=bom['unselected'],
            components={k:p['mpn'] or p.get('value') for k,p in parts.items()},
            comparison='Adaptive screen versus direct KKT and uniform 0.6 mm thermal mesh, shared physics',
            screen_minus_reference={k:float(row['screen_'+k])-v for k,v in m.items()},
            verification='docs/research/physics/buck-engine.md#m11-adaptive-tolerance-exploration')
    if session:
        base['package'] = session.export(key,d)
        base['request_seconds'] = perf_counter()-started
        if detail:
            base['evidence'].update(revision=session.manifest['solver'],
                sha256={'manifest.json':session.revision},verification='audit.json',
                screen_max_error=session.audit['max_error'])
            if session.manifest.get('accelerated'):
                base['evidence']['comparison'] = 'Stressed subset versus both builds. Max errors use matched points only.'
                if session.audit.get('resolved'):
                    base['evidence']['comparison'] = 'Same stressed solves reused. Guards from M12c, not independent errors for this run.'
                    base['evidence']['numerical_guards'] = base['evidence'].pop('screen_max_error')
    return base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request',type=Path,nargs='?')
    parser.add_argument('--contract',action='store_true')
    parser.add_argument('--detail',action='store_true')
    parser.add_argument('--verify-margins',action='store_true',help='Also preserve protection and loop fronts with --accelerated')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--fresh',type=Path,help='Generate and verify boards in a new directory')
    source.add_argument('--accelerated',type=Path,help='Screen, evolve and verify contenders in a new directory')
    source.add_argument('--run',type=Path,help='Rerank an existing verified run')
    args = parser.parse_args()
    try:
        if args.contract:
            result = contract()
        elif args.request:
            with args.request.open(encoding='utf-8-sig') as stream:
                request = read_json(stream)
            result = design(request,detail=args.detail,fresh=args.fresh,run=args.run,
                            accelerated=args.accelerated,verify_margins=args.verify_margins)
        else:
            result = design(read_json(sys.stdin),detail=args.detail,fresh=args.fresh,run=args.run,
                            accelerated=args.accelerated,verify_margins=args.verify_margins)
        print(json.dumps(result,allow_nan=False,indent=2))
    except (ValueError,OSError) as e:
        parser.error(str(e))


if __name__=='__main__':
    main()
