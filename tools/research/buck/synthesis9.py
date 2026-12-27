# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M9a. Enumerate circuits for the first brief, then hand off to placement."""
from argparse import ArgumentParser
from itertools import product
from pathlib import Path
import json
from study import brief
from ports9 import fixtures
from alternate8c import alternate
from real8c import Corner,Compensation
from verify8c import point,HIGH,LOW,skyline,FINE
from circuit9 import circuit,check,export,CHOKES


def evaluate(parts,boundaries):
    check(parts)
    network = Compensation(parts['R3']['ohm'],parts['C8']['F'],parts['R4']['ohm'],
                           parts['C9']['F'],parts['C10']['F'])
    cases = []
    for boundary in boundaries:
        for label,corner in [('nominal',Corner()),('slow',HIGH),('fast',LOW)]:
            if parts['L1']['mpn']==CHOKES['562'][0]:
                corner = alternate(corner)
            if abs(parts['L1']['H']-corner.nominal_uH*1e-6)>1e-14:
                raise ValueError('choke card mismatch')
            score = point(boundary,FINE,True,corner,network=network)
            if 'blocked' in score:
                return dict(pass_limits=False,blocked=score['blocked'])
            # M8c's historical study limits are not part of the design brief.
            score.pop('pass_limits',None)
            cases.append(dict(boundary=boundary['id'],scenario=label,**score))
    points = [p for case in cases for p in case['points']]
    if not points:
        raise ValueError('missing boundary cases')
    return dict(pass_limits=all(p['phase_deg']>0 and p['crossings']==1 and
                                (p['gain_dB'] is None or p['gain_dB']>0) for p in points),
                worst_loss_W=max(p['loss_W'] for p in points),
                worst_ripple_V=max(p['ripple_V'] for p in points),
                peak_A=max(p['peak_A'] for p in points),
                phase_deg=min(p['phase_deg'] for p in points),
                min_crossover_Hz=min(p['fc_Hz'] for p in points),
                cases=cases)


def synthesize(study,out):
    # M8c has only one load/voltage contract. Reject other requirements
    # explicitly until their physics and topology templates are supported.
    if (study.get('schema')!='haslam.buck-study/1' or
            study.get('required')!=dict(topology='single_nonisolated_synchronous_buck',
                                       vin_V=[11,15],vout_nominal_V=3.32,power_out_W=5)):
        raise ValueError('unsupported requirements for M9a')
    boundaries = fixtures()
    scores,parts = {},{}
    for code,r,cap in product(CHOKES,(820,1000,1200,1500),(68,100,150)):
        key = f'{code}-{r}-{cap}'
        network = Compensation(series_R=r,shunt_C=cap*1e-12)
        parts[key] = circuit(code,network)
        scores[key] = evaluate(parts[key],boundaries)
    # Higher minimum crossover and phase margin trade against one another.
    vectors = {k:[v['worst_loss_W'],v['worst_ripple_V'],-v['phase_deg'],-v['min_crossover_Hz']]
               for k,v in scores.items() if v['pass_limits']}
    front = sorted(skyline(vectors))
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError('choose an empty directory to avoid mixing runs')
    out.mkdir(parents=True,exist_ok=True)
    result = dict(schema='haslam.buck-search/1',release=False,required=study['required'],
                  brief=study['brief'],unresolved=study.get('unresolved',[]),
                  assumptions=['M8c proxy temperatures and routing', '500 kHz nominal',
                               'Ripple reported through a 20 MHz measurement filter',
                               'Support circuitry and protection require independent verification'],
                  axes=['worst_loss_W','worst_ripple_V','-phase_deg','-min_crossover_Hz'],
                  front=front,scores=scores)
    for k in front:
        export(out/k,parts[k],study)
    (out/'search.json').write_text(json.dumps(result,allow_nan=False,indent=1)+'\n')
    return result


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--study',type=Path)
    args = parser.parse_args()
    result = synthesize(brief(args.study),args.output)
    print(len(result['scores']),sum(v['pass_limits'] for v in result['scores'].values()),result['front'])
