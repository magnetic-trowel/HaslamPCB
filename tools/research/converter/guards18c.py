# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Measure routed copper rather than the requested width or zone settings."""
from math import dist
from board15 import load,require
from mount5 import saved_fills


def measure(path,power,pour):
    b = load(path)
    traces = [t for t in b.tracks if t.net in power]
    require(traces,'missing power routes')
    fills = list(saved_fills(path))
    area = sum(g.area for _,_,g in fills)
    require(not pour or area>0,'missing expected plane')
    length = sum(dist(t.start,t.end) for t in traces)
    neck = sum(dist(t.start,t.end) for t in traces if t.width<=.200001)
    return dict(neck_mm=neck,length_mm=length,wide_mm=max(t.width for t in traces),
                plane_mm2=area,vias=len(b.vias),requested_pour=pour)


from route15c import Policy


class Fanout(Policy):
    # Reserve an escape for the two outer signal / supply connections
    # before long return branches can encircle the package.
    def prepare(self,*args):
        order = super().prepare(*args)
        priority = (['FB','VIN','SW'],['VIN','FB','SW'],['GND','VIN','FB'],['SW','FB','VIN'])[self.attempt]
        return sorted(order,key=lambda n:priority.index(n) if n in priority else len(priority))


def regressions(reference,current):
    # Only compare identical routed-fixture requests. Surface trade-offs,
    # never silently delete a physics candidate for a sharp transition.
    require(reference['fixture']==current['fixture'],'unmatched capability fixture')
    changes = []
    for metric in ('routed','spread_width_mm','plane_count','front_recalled'):
        if current[metric]<reference[metric]:
            changes.append(metric)
    for metric in ('neck_fraction','peak_C','loss_W'):
        if reference.get(metric) is not None and (
                current.get(metric) is None or current[metric]>reference[metric]+1e-9):
            changes.append(metric)
    return changes


def campaign(base):
    from kit13 import read,digest
    data,ledger,conf = [read(base/f'{name}.json') for name in ('checks','ledger','input')]
    from layout14 import file_hash
    for item in ledger.values():
        if 'layout' in item:
            require(file_hash(base/item['board'])==item['layout']['sha'],'changed fixture board')
    key,*index = data['winners'][0].split(':')
    board = ledger[key]
    metrics = board['alternatives'][index[0]]['metrics'] if index else board['metrics']
    return dict(fixture=digest(conf),routed=data['routed'],plane_count=data['pours'],
            spread_width_mm=max(x['layout']['quality']['wide_mm'] for x in ledger.values() if 'layout' in x),
            neck_fraction=data['neck_fraction'],peak_C=metrics.get('max_C'),
            loss_W=metrics.get('cycle_loss_W',metrics['loss_W']),
            front_recalled=data['hits']/data['full_front'])


if __name__=='__main__':
    import sys
    from pathlib import Path
    from kit13 import read
    baseline = read(Path(__file__).resolve().parents[3]/'docs/research/physics/converter-m18c-evidence.json')
    alerts = {}
    for folder in map(Path,sys.argv[1:]):
        signals = regressions(baseline[folder.name]['guard'],campaign(folder))
        if signals:
            alerts[folder.name] = signals
    print(alerts)
    raise SystemExit(int(bool(alerts)))
