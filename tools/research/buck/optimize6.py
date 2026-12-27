# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M6 finite optimization. No exclusion from approximate objectives alone."""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import numpy as np
from coupon6 import artwork,ROUTES,COST,LIBRARY
from rules6 import check_artwork,Limits,corner,aggregate
from sweep6 import POPS,LINES

UNKNOWN = {'failed','unsupported','unresolved'}
IDS = tuple(route+'-'+pop for route in ROUTES for pop in POPS)


def dominates(x,y):
    return all(a<=b for a,b in zip(x,y,strict=True)) and any(a<b for a,b in zip(x,y))


def frontier(rows):
    """Keep a running skyline. Equal vectors represent distinct candidates."""
    keep = {}
    for key,row in rows.items():
        if row['status']!='feasible':
            continue
        x = row['objectives']
        if len(x)!=4 or not np.isfinite(x).all():
            raise ValueError("invalid feasible objective")
        if any(dominates(y,x) for y in keep.values()):
            continue
        keep = {k:y for k,y in keep.items() if not dominates(x,y)}
        keep[key] = x
    return sorted(keep)


def review_set(*tables):
    """Keep every possible member across supplied meshes and guard outcomes.

    An uncertain design cannot eliminate another. This is a work queue,
    never a declaration of feasibility or a bound on an untested mesh.
    """
    keep = set()
    for rows in tables:
        front = frontier(rows)
        keep.update(front)
        for key,row in rows.items():
            if row['status'] in UNKNOWN and ('objectives' not in row or not any(
                    dominates(rows[k]['objectives'],row['objectives']) for k in front)):
                keep.add(key)
    return sorted(keep)


def evaluate(raw,tier,limits):
    if tier not in ('full','screen'):
        raise ValueError("unknown solver")
    route,pop = raw['id'].split('-')
    status = raw['status']
    if status in UNKNOWN or status=='invalid':
        return dict(status=status,reason=raw['reason'])
    if status!='solved' or pop=='0000':
        raise ValueError("unexpected candidate state")
    if raw.get('lands')!='sheet-v1':
        raise ValueError("obsolete empty-land boundary conditions")
    corners = []
    for vin in LINES:
        pair = raw['points'][str(int(vin))]
        if pair['screen']['modes']>=pair['full']['modes']:
            raise ValueError("expected distinct screened and full controls")
        row = pair[tier]
        if row['vin']!=vin:
            raise ValueError("line mismatch")
        corners.append(corner(row,pop,limits))
    return aggregate(corners,pop)


def audited_front(records,limits):
    """Full controls for a declared subset, including every screen loser."""
    if not records or any(k!=r['id'] or r['status']!='solved' for k,r in records.items()):
        raise ValueError("missing direct control")
    rows = {k:evaluate(r,'full',limits) for k,r in records.items()}
    if any(r['status'] in UNKNOWN for r in rows.values()):
        raise ValueError("unresolved direct control")
    return frontier(rows)


def read(path):
    records = {}
    digests = {}
    for route in ROUTES:
        digests[route] = hashlib.sha256(artwork(route).encode()).hexdigest()
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        r = json.loads(line)
        key = r['id']
        if key not in IDS or key in records:
            raise ValueError("unknown or repeated candidate")
        route,pop = key.split('-')
        if r.get('digest')!=digests[route] and (r.get('digest') or r['status']=='solved'):
            raise ValueError("stale board digest")
        if r['status']=='solved' and set(r['points'])!={'11','13','15'}:
            raise ValueError("missing operating corner")
        if pop=='0000' and r['status']=='solved':
            raise ValueError("empty configuration cannot be solved")
        records[key] = r
    if records.keys()!=set(IDS):
        raise ValueError("incomplete enumeration")
    # Legacy M6.5a archives predate span tags. Never mix such a control
    # with a tagged one or compare different meshes as a single sweep.
    spans = {r.get('span_mm') for r in records.values() if r['status']=='solved'}
    if len(spans)>1 or any(x is not None and (not np.isfinite(x) or x<=0) for x in spans):
        raise ValueError("mixed or invalid panel spans")
    return records


def rank(records,limits=Limits()):
    if set(records)!=set(IDS):
        raise ValueError("incomplete enumeration")
    by_tier = {}
    if any(k!=raw['id'] for k,raw in records.items()):
        raise ValueError("mismatched candidate IDs")
    for route in ROUTES:
        if any(records[route+'-'+p]['status']=='solved' for p in POPS):
            check_artwork(route)
    for tier in ('screen','full'):
        rows = {key:evaluate(raw,tier,limits) for key,raw in records.items()}
        by_tier[tier] = dict(front=frontier(rows),rows=rows)
    direct = by_tier['full']
    incomplete = [k for k,r in direct['rows'].items() if r['status'] in UNKNOWN]
    # Full controls cover all populations, including screen losers and
    # rejected estimates. No fallback to a rejected or unresolved design.
    return dict(status='provisional' if incomplete else 'exhaustive_for_model',
                incomplete=incomplete,hardware_validated=False,
                objectives=['board_W','peak_C','victim_ratio','cost_units'],
                limits=asdict(limits),cost=COST,library={k:asdict(p) for k,p in LIBRARY.items()},
                review=review_set(direct['rows'],by_tier['screen']['rows']),
                frontier=direct['front'],**by_tier)


def write_csv(path,report):
    """One diagnostic per ID, with the full decision beside the raw screen."""
    import csv
    with Path(path).open('x',newline='',encoding='utf-8') as out:
        writer = csv.writer(out,lineterminator='\n')
        writer.writerow(['candidate','status','full_front','screen_front',*report['objectives'],
                         'loss_line_V','temperature_line_V','victim_line_V','hottest',
                         'peak_ripple_V','peak_switch_V','peak_choke_A','reason'])
        for key in sorted(report['full']['rows']):
            row = report['full']['rows'][key]
            corners = row.get('corners',[])
            reason = row.get('reason','')
            detail = ['']*7
            if corners:
                witness = row['witness']
                detail = [witness[k] for k in report['objectives'][:3]]
                detail.append(max(corners,key=lambda c:c['peak_C'])['hottest'])
                for k in ('ripple_V','switch_V','choke_A'):
                    detail.append(max(c['checks'][k]['value'] for c in corners))
                reason = ' '.join(sorted({k for c in corners for k,a in c['checks'].items()
                                          if a['status']!='feasible'}))
            writer.writerow([key,row['status'],int(key in report['frontier']),
                             int(key in report['screen']['front']),
                             *row.get('objectives',['']*4),*detail,reason])


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('records')
    parser.add_argument('output')
    parser.add_argument('--csv',help='Write a compact per-candidate table')
    parser.add_argument('--limits',help='JSON object overriding synthetic experiment limits')
    args = parser.parse_args()
    limits = Limits(**json.loads(Path(args.limits).read_text())) if args.limits else Limits()
    result = rank(read(args.records),limits)
    with Path(args.output).open('x',encoding='utf-8') as out:
        json.dump(result,out,allow_nan=False,separators=(',',':'))
    if args.csv:
        write_csv(args.csv,result)
    print(result['status'],result['frontier'])
