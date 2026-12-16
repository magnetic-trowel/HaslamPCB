# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8a preregistration and passive coupon evidence checks. Standard library only."""
import csv
from hashlib import sha256
import json
from math import isfinite,pi
from pathlib import Path

ROLES = dict(straight='calibration',solid='calibration',rotated='blind',
             spaced='blind',transition='blind',slot='blind')
METRICS = {'R_ohm':0,'L_1MHz_H':1000000,'L_10MHz_H':10000000}
FIELDS = ['board','sha256','role','specimen','metric','Hz']
META = ['fixture','settings','bandwidth_Hz','ambient_C','lot','top_um','core_um',
        'bottom_um','plating_um','raw_sha256','uncertainty_budget']
READINGS = ['current_A','plus_V','minus_V','deembedded_X_ohm','expanded_U_SI']
PRED = ['prediction_SI','model_sha256']


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def plan(root):
    boards = json.loads((root/'boards.json').read_text())
    if set(boards)!=set(ROLES):
        raise ValueError('incomplete board set')
    for name,role in ROLES.items():
        b = boards[name]
        if (b['role']!=role or b['board']!=name+'.kicad_pcb' or b['violations']
                or b['unconnected'] or b['sha256']!=digest(root/b['board'])):
            raise ValueError('invalid board binding')
        for i in range(1,4):
            for metric,hz in METRICS.items():
                yield (name,b['sha256'],role,f'{name}-{i}',metric,str(hz))


def templates(root):
    rows = list(plan(root))
    for role in set(ROLES.values()):
        for kind,fields in [('predictions',PRED),('measurements',META+READINGS)]:
            with (root/f'{role}-{kind}.csv').open('x',newline='') as f:
                w = csv.writer(f,lineterminator='\n')
                w.writerow(FIELDS+fields)
                for row in rows:
                    if row[2]==role:
                        w.writerow([*row,*['']*len(fields)])


def parse(path,fields,expected):
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames!=FIELDS+fields:
            raise ValueError('wrong columns')
        rows = {}
        for row in reader:
            key = tuple(row[k] for k in FIELDS)
            if key in rows or key not in expected or None in row or None in row.values():
                raise ValueError('duplicate, incomplete or unexpected case')
            rows[key] = row
    if set(rows)!=expected:
        raise ValueError('missing cases')
    return rows


def number(s,positive=True):
    x = float(s)
    if not isfinite(x) or (positive and x<=0):
        raise ValueError('invalid reading')
    return x


def measured(r):
    if r['Hz']=='0':
        if r['deembedded_X_ohm']:
            raise ValueError('unexpected reactance')
        return (number(r['plus_V'],False)-number(r['minus_V'],False))/(2*number(r['current_A']))
    if any(r[k] for k in READINGS[:3]):
        raise ValueError('unexpected DC reading')
    return number(r['deembedded_X_ohm'])/(2*pi*int(r['Hz']))


def compare(p,m,u):
    if not 0<u<m or not all(isfinite(v) and v>0 for v in (p,m,u)):
        raise ValueError('invalid estimate or uncertainty')
    # Every possible true value must meet the relative tolerance to pass.
    lo,hi = m-u,m+u
    if .95*hi<=p<=1.05*lo:
        return 'within'
    if p<.95*lo or p>1.05*hi:
        return 'outside'
    return 'inconclusive'


def lock(root,role):
    expected = {k for k in plan(root) if k[2]==role}
    path = root/f'{role}-predictions.csv'
    rows = parse(path,PRED,expected)
    for r in rows.values():
        number(r['prediction_SI'])
    models = {r['model_sha256'] for r in rows.values()}
    if models!={digest(root/'model.json')}:
        raise ValueError('model mismatch')
    return sha256(''.join(digest(p) for p in (Path(__file__),root/'boards.json',root/'protocol.md',
                                             root/'model.json',path)).encode()).hexdigest()


def evaluate(root,role,commitment):
    if lock(root,role)!=commitment:
        raise ValueError('prediction commitment changed')
    expected = {k for k in plan(root) if k[2]==role}
    pred = parse(root/f'{role}-predictions.csv',PRED,expected)
    obs = parse(root/f'{role}-measurements.csv',META+READINGS,expected)
    specs,raws,settings,report = {},{}, {},[]
    for k,r in obs.items():
        if any(not r[f].strip() for f in META):
            raise ValueError('missing bench record')
        for f in ('bandwidth_Hz','top_um','core_um','bottom_um','plating_um'):
            number(r[f])
        number(r['ambient_C'],False)
        s = r['specimen']
        info = tuple(r[f] for f in ('lot','top_um','core_um','bottom_um','plating_um','raw_sha256'))
        if specs.setdefault(s,info)!=info:
            raise ValueError('specimen changed')
        h = r['raw_sha256']
        if raws.setdefault(h,s)!=s or h!=digest(root/'raw'/(s+'.zip')):
            raise ValueError('raw capture reused or changed')
        for field in ('fixture','settings','bandwidth_Hz'):
            tag = field if field=='fixture' else (field,r['metric'])
            if settings.setdefault(tag,r[field])!=r[field]:
                raise ValueError('inconsistent setup')
        p,m,u = number(pred[k]['prediction_SI']),measured(r),number(r['expanded_U_SI'])
        report.append(dict(specimen=s,metric=r['metric'],prediction=p,measurement=m,
                           uncertainty=u,result=compare(p,m,u),relative_error=p/m-1))
    return dict(role=role,hardware_qualified=False,commitment=commitment,rows=report)


if __name__=='__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('role',choices=['calibration','blind'])
    parser.add_argument('--compare',metavar='EXTERNAL_COMMITMENT')
    args = parser.parse_args()
    if args.compare is None:
        print(lock(args.root,args.role))
    else:
        print(json.dumps(evaluate(args.root,args.role,args.compare),indent=2,allow_nan=False))
