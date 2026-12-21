# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Combine numerical checks without redistributing vendor models."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from sys import argv
from kit13 import read,save
from model18f import waveform


def assemble(root):
    out = root/'boards'
    report = read(out/'evidence.json')
    histories = {s:read(root/(s+'.json')) for s in ('cold','startup40','winner','retry','mid')}
    report['vendor'] = histories
    errors = []
    done = set()
    for series in ('winner','retry','mid'):
        for x in histories[series]:
            k = x['v'],x['mA']
            if 'error' in x or k in done:
                continue
            done.add(k)
            v,ma = k
            z = waveform('TPS628437DRLR',1,v,ma)[0]
            errors.append(dict(v=v,mA=ma,series=series,mean_error_mV=1000*(x['mean_V']-1.8),
                         peak_error_pct=100*(z['peak']/x['peak_A']-1),
                         rate_error_pct=100*(z['rate']/x['rate_Hz']-1) if x['rate_Hz'] else None))
    report['errors'] = errors
    save(out/'results.json',report)
    with ZipFile(root/'M18g.zip','w',ZIP_DEFLATED) as bundle:
        for part in report['leaders']:
            path = out/(part.replace('/','-')+'.kicad_pcb')
            bundle.write(path,path.name)
            project = path.with_suffix('.kicad_pro')
            if project.exists():
                bundle.write(project,project.name)
        for name in ('results.json','winners.png','other/winners.png'):
            bundle.write(out/name,name)
    for subset in (errors,[x for x in errors if x['v']>2]):
        print(len(subset))
        for k in ('mean_error_mV','peak_error_pct','rate_error_pct'):
            values = [abs(x[k]) for x in subset if x[k] is not None]
            if values:
                print(k,len(values),sum(values)/len(values),max(values))


if __name__=='__main__':
    assemble(Path(argv[1]))
