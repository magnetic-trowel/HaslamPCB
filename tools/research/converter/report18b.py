# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Assemble M18b evidence and draw archived KiCad layouts without manual edits."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import sys
from report18 import artwork
from study18b import CASES
from provider18 import read,save,require,barrier,file_hash,digest


def summary(root):
    out = root/'balanced'
    buck = read(out/'checks.json')
    ledger = read(out/'ledger.json')
    report = dict(buck=buck,modes=read(root/'modes.json'),flyback=read(root/'audit.json'),
                  refinement=read(root/'refined.json'),release=False)
    panels = []
    with ZipFile(root/'M18b.zip','w',ZIP_DEFLATED) as z:
        for title,k in [('Buck    /    lowest loss',buck['winner']),('Buck    /    closest voltage',buck['summary']['lowest_error'])]:
            b = ledger[k]
            path = out/b['board']
            require(file_hash(path)==b['layout']['sha'],'buck changed')
            panels.append((title,path,buck['summary']['request'],b['layout'],b))
            z.write(path,'buck/'+path.name)
        for item in ('ledger','checks','summary'):
            z.write(out/(item+'.json'),'buck/'+item+'.json')
        for name,*_ in CASES:
            d = root/name/'out'
            job = read(d/'flyback.json')
            a = read(d/'joint.json')
            require(a['packet_sha256']==digest(job),'changed packet')
            j = report['flyback'][name]
            tuned = read(d/'retuned.json')
            j.update(pulse_control=tuned['selected'],pulse_V=tuned['excursion_V'],
                     pulse_fine_V=tuned['fine_25ns']['excursion_V'])
            j.update(tuned_servo=read(d/'servo-tuned.json'))
            j.update(packet=read(d/'packet.json'),servo=read(d/'servo.json'),seed=a['seed'],request=job['request'],basis=job['model']['basis'],
                     coolest_C=min(t['metrics']['max_C'] for t in a['records'].values()))
            k = j['winner']['id']
            entry = a['records'][k]
            b = read(d/'ledger.json')[entry['layout']]
            path = d/b['board']
            require(file_hash(path)==b['layout']['sha'],'changed layout')
            r = job['request']
            barrier(path,r['corridor_mm'],r['host'])
            x = dict(design=a['designs'][entry['design']],scores=[entry['metrics']])
            panels.append((name,path,r,b['layout'],x))
            for file in (path,d/'joint.json',d/'ledger.json',d/'flyback.json',d/'servo.json',d/'packet.json',d/'retuned.json',d/'servo-tuned.json'):
                z.write(file,name+'/'+file.name)
        save(root/'evidence.json',report)
        z.write(root/'evidence.json','evidence.json')
        for tag,group in [('cell',panels[:3]),('profile',panels[3:])]:
            folder = root/('render-'+tag)
            folder.mkdir(exist_ok=True)
            artwork(folder,group,bank=True,cell=tag=='cell')
            z.write(folder/'flyback.png',tag+'.png')


if __name__=='__main__':
    summary(Path(sys.argv[1]))
