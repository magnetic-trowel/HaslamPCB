# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Assemble fresh paired results and programmatic winner exports."""
from pathlib import Path
import sys
from math import isclose
from study17c import read,save,verify,require
from report17 import stats
from light17c import packets,pulse,delay,MINIMUM
from winners17b import render


def comparison(measurements):
    comparison = []
    for row in measurements:
        v,vo,L,fs,i = (row[k] for k in ['vin','vo','L','fs','current'])
        obs = row['obs']
        actual = dict(peak_A=obs['peak_A'],frequency_Hz=obs['current_pulses']/140e-6)
        prior = packets(v,vo,L,fs,i)
        now = pulse('TPS62932DRLR',v,vo,L,fs,i)
        comparison.append(dict(row,prior=prior,updated=now,observed=actual))
    return dict(points=comparison,mean_absolute_error={
        k:{axis:sum(abs(r[k][axis]-r['observed'][axis]) for r in comparison)/len(comparison)
           for axis in ('peak_A','frequency_Hz')} for k in ['prior','updated']})


def summarize(root):
    manifest = verify(root)
    render(root,'M17c')
    campaigns = {}
    copper = set()
    for d in sorted(root.glob('stepdown-*')):
        campaigns[d.name] = read(d/'rank.json')
        j = read(d/'screen.json')
        for k,x in j['records'].items():
            if x['status']!='eligible':
                continue
            copper.add(read(d/(x['layout']+'.route'))['copper'])
            for pt in x['duty']['points']:
                a,b = pt['states']
                require(a['fraction']==.95 and a['power_W']==.1 and isclose(b['fraction'],.05),'profile mismatch')
                out = 1.9+b['power_W']
                require(isclose(out/(out+19*a['bounds_W'][1]+b['bounds_W'][1]),pt['efficiency']),'cycle mismatch')
    stage = read(root/'results.json')
    for p in read(root/'check-plan.json'):
        c = p['copper']
        require(c not in copper,'duplicate geometry')
        if 'error' not in read(root/'checks'/(p['name']+'-'+p['key']+'.json')):
            copper.add(c)
    checks = read(root/'confirmed.json')
    sources = {k:'https://www.ti.com/lit/ds/symlink/'+k+'.pdf' for k in ['tps62932','tps62933','tps61088','tps55340']}
    sources['ltc3119'] = 'https://www.analog.com/media/en/technical-documentation/data-sheets/3119fb.pdf'
    save(root/'evidence.json',dict(freeze=manifest,buck=campaigns,stage=stage,sources=sources,
         vendor_scope='TPS62932 500 kHz 20 pF node, 180-320 us except 15 V short retry 120-260 us. Pulse timing only.',
         primary_failures='15 V stopped at 275.5 us, 2.5 ns step timed out at 900 s.',
         unique_copper=len(copper),delay_s=delay(),thresholds_A=MINIMUM,
         vendor=comparison(read(root/('vendor.json' if (root/'vendor.json').exists() else 'short-control.json'))),release=False,
         confirmation_errors=stats(abs(r['screen']-r['duty']['worst']) for r in checks.values()),
         winners=read(root/'winners.json')))


if __name__=='__main__':
    summarize(Path(sys.argv[1]))
