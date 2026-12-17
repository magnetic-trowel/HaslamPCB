# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild the catalog portfolio and independently check the emitted circuit and limit margins."""
import sys
from pathlib import Path
from time import perf_counter
from kit13 import CONTROL,control,create,digest,library,read,save
from catalog13 import reviewed,require,selection
from validate13 import inspect_job
from replay13 import execute


def audit(out):
    lib = library()
    db,reviews = reviewed()
    job = out/'job'
    project = create(CONTROL,job)
    for k,v in dict(control(project['id'],lib),**selection()).items():
        save(job/(k+'.json'),v)
    report,data = inspect_job(job)
    require(set(report['eligible'])==set(db['controllers']),'incomplete catalog')
    start = perf_counter()
    results = out/'results'
    run = execute(job,data,report,results)
    evidence = dict(model=lib['model_revision'],elapsed_s=perf_counter()-start,
                    release=False,applications={})
    for name,summary in run['results'].items():
        actual = read(results/(name+'.json'))
        card = db['controllers'][name]
        family = card['family']
        fixture = lib['fixtures'][family]['inputs']['parts']
        parts = actual['parts']
        require(set(fixture)==set(parts),'BOM mismatch')
        nodes = {}
        for ref,p in fixture.items():
            if name==family or ref!='U1':
                require(p==parts[ref],'different component '+ref)
            else:
                for key in ('lands','package','functions','pins'):
                    require(p[key]==parts[ref][key],'footprint mismatch')
            for pin,net in p['pins'].items():
                if net:
                    nodes.setdefault(net,[]).append(ref+'.'+pin)
        require(nodes==actual['nets'] and parts['U1']['mpn']==card['mpn'],'net or device mismatch')
        require(actual['claims']==reviews['policy'] and not actual['claims']['rank'],'claim mismatch')
        rows = actual['rows']
        require(len(rows)==30 and len({(i,r['vin'],r['card']) for i,r in rows})==30,'coverage')
        error = None
        if family=='integrated':
            error = max(abs(min(card['high_min_A']-r['peak_A'],
                                card['low_min_A']-(r['peak_A']-r['ripple_A']))-r['headroom_A'])
                        for i,r in rows)
            require(error<1e-12,'wrong trip model')
        evidence['applications'][name] = dict(mpn=summary['mpn'],conditions=len(rows),
            binding=reviews['bindings']['controllers/'+name],bom=digest(parts),nets=digest(nodes),
            routes=summary['routes'],min_headroom_A=min(r['headroom_A'] for _,r in rows),
            margin_recalculation_error_A=error,checks=actual['checks'])
    save(out/'audit.json',evidence)
    print(evidence['elapsed_s'],list(evidence['applications']))


if __name__=='__main__':
    audit(Path(sys.argv[1]))
