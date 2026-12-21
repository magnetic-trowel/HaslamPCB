# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold full-envelope replay for native stage endpoints, with limiting-corner ngspice."""
from pathlib import Path
import sys
from time import sleep
from study17b import read,save,timed,require
from recover16e import checked
from broad15b import simulate
from profile17b import evaluate
from joint16 import file_hash
from spice17 import check


def confirm(d,key):
    item = read(d/(key+'.json'))
    r = read(d/(item['layout']+'.route'))
    path = d/(r['name']+'.kicad_pcb')
    require(file_hash(path)==r['sha'],'changed route')
    m = item['model']
    full = checked(path,m)
    require(full['cycles']==full['modes'],'partial field')
    rows = simulate(m,full,[1.25,1.],True,retry_transition=True)
    # Retain the originally scored auxiliary network to isolate field error.
    aux = {(x['vin'],x['stress']):y for x,y in zip(item['rows'],item['external'],strict=True)}
    duty = evaluate(m,full,rows,[aux[x['vin'],x['stress']] for x in rows],direct=True)
    worst = min(duty['points'],key=lambda x:x['efficiency'])
    v,s = worst['vin_V'],worst['stress']
    diode = m['kind']=='diode'
    stage = dict(m,lines=[v],load_cases=[[v,.1/m['vo']]],forced_pwm_profile=not diode,diode_profile=diode)
    pair = simulate(stage,full,[s],True,retry_transition=True)
    return dict(duty=duty,screen=item['metrics']['cycle_efficiency'],
                errors=[check(m,full,x,512)['error'] for x in pair])


def run(root):
    results = {}
    for name in read(root/'manifest.json'):
        d = root/name
        while not (d/'timing.json').exists():
            sleep(10)
        j = read(d/'joint.json')
        for key in sorted(j['front'],key=lambda k:j['records'][k]['metrics']['cycle_loss_W'])[:3]:
            result,clock = timed(lambda:confirm(d,key))
            results[name+'/'+key] = dict(result,clock=clock)
            print(name,key,result['duty']['worst']-result['screen'],flush=True)
            save(root/'confirmed.json',results)


def rated(root):
    controls = {}
    for rail,x in read(root/'winners.json').items():
        if rail!='stepdown':
            k = x['tradeoff']['rated_leader']
            folder,key = k.split('/')
            controls[k] = confirm(root/folder,key)
    save(root/'rated-confirmed.json',controls)


if __name__=='__main__':
    (rated if '--rated' in sys.argv else run)(Path(sys.argv[1]))
