# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Same-deadline M16h benchmark and separate fixed-circuit controls."""
import csv
from collections import Counter
from pathlib import Path
from shutil import copyfile
import sys
from itertools import combinations

from compare16g import telemetry,limits,comparison
from joint16 import read,save,digest,network,require,signature,file_hash
from audit16 import independent
from check16f2 import challenge


ARMS = ('r2','g','h')


def timing(d,report,records):
    """Check accepted work independently of launch order and worker scheduling."""
    trace = read(d/'timeline.json')
    accepted,late = trace['completed'],trace['late']
    ledger = read(d/'ledger.json')
    require(len(accepted)+len(late)==trace['submitted'],'task count')
    require(all(0<=x['start']<=x['finish']<=report['limit_s'] for x in accepted)
            and all(x['finish']>report['limit_s'] for x in late),'deadline violation')
    require({x['name'] for x in accepted if x['strategy']!='electrical'}==set(ledger),'wrong layout set')
    submitted = {(x['name'],x['model']) for x in accepted}
    require(all((r['layout'],digest(r['model'])) in submitted for r in records.values()),'late trial')
    require(len(submitted)==len(accepted),'duplicate evaluation')
    crosses = [x for x in accepted if x['strategy']=='electrical']
    changed = Counter()
    for x in crosses:
        r = records.get(x['name']+'-'+x['model'][:12])
        if not r:
            changed['unresolved_field'] += 1
            continue
        primary = records[x['donor']]
        require(primary['layout']==x['name'] and signature(primary['model'])==signature(r['model']),
                'incompatible circuit crossover')
        changed[r['status']] += 1
        if all(primary['model'][k]==r['model'][k] for k in ('L','C')) and primary['model']['fs']!=r['model']['fs']:
            changed['frequency_only'] += 1
    fn = read(d/'policy.json')['workers']
    overlap = 0
    for a,b in combinations(accepted,2):
        if a['start']>b['start']:
            a,b = b,a
        overlap += int(a['start']<b['start']<b['finish']<a['finish'])
    busy = sum(min(x['finish'],report['limit_s'])-x['start'] for x in accepted+late)
    return dict(crossovers=len(crosses),results=changed,late=len(late),task_overtakes=overlap,
                submitted=trace['submitted'],time_fraction_queued_or_running=busy/(report['limit_s']*fn))


def matrix(root,v,rail):
    """Compare every loss-winning layout with the same compatible circuit.
    Keep L and C from the streaming leader and vary frequency only. Require
    membership in the input options of each arm before exporting anything.
    """
    leaders = {a:v['leaders'][a+'-'+rail] for a in ARMS}
    ref = root/('h-'+rail)
    base = read(ref/(leaders['h']['id']+'.json'))['model']
    models = [m for m in read(ref/'input.json')['options']
              if signature(m)==signature(base) and all(m[k]==base[k] for k in ('C','L'))]
    result = {}
    for a,r in leaders.items():
        d = root/(a+'-'+rail)
        target = root/('control-'+d.name)
        target.mkdir(exist_ok=True)
        name = r['layout']
        for path in ['input.json',name+'.route',name+'.kicad_pcb']:
            copyfile(d/path,target/path)
        row = result[a] = {}
        for m in models:
            key = name+'-'+digest(m)[:12]
            freq = str(m['fs'])
            require(freq not in row,'ambiguous model at same frequency')
            if signature(m)!=signature(read(d/(name+'.route'))['model']):
                row[freq] = dict(error='different package family')
                continue
            if (d/(key+'.cold')).exists() and key in read(d/'joint.json')['records']:
                data = read(d/(key+'.cold'))
                require(data['sha']==file_hash(d/(key+'.kicad_pcb')),'changed export')
            else:
                save(target/(key+'.json'),dict(layout=name,model=m,compensation=network(m)))
                independent((target,key))
                data = read(target/(key+'.cold'))
            row[freq] = {k:data[k] for k in ('flags','error','values') if k in data}
            if 'values' in data:
                row[freq].update(copper_W=max(x['copper_W'] for x in data['rows']),
                                 loop_nJ=max(.5*e['loop_H']*e['start'][0]**2
                                             for x in data['rows'] for e in x['events'])*1e9)
    return dict(L=base['L'],C=base['C'],boards=result)


def directions(v):
    """Numerical ranking checks on equal input, load and stress."""
    out = {}
    def mark(x,y):
        if not x and not y:
            return 'tie'
        return 'same' if x*y>0 else 'changed'
    for rail in ('boost','crossing'):
        spice,mesh = Counter(),Counter()
        for a,b in combinations(ARMS,2):
            u,w = (v['details'][k+'-'+rail]['ngspice'] for k in (a,b))
            def cases(t):
                return {tuple(row['case']):row for row in t['corners']}
            x,y = cases(u),cases(w)
            require(x.keys()==y.keys(),'unequal operating points')
            for case in x:
                for metric in ('ripple_V','conduction_W','peak_A'):
                    delta = [x[case][k][metric]-y[case][k][metric] for k in ('model','spice')]
                    spice[metric+'_'+mark(*delta)] += 1
            if 'refined' in u and 'refined' in w:
                for i,key in enumerate(v['axes']):
                    delta = [u[k][i]-w[k][i] for k in ('original','refined')]
                    mesh[key+'_'+mark(*delta)] += 1
        out[rail] = dict(spice=spice,mesh=mesh)
    return out


def alternatives(root,v,table):
    from zipfile import ZipFile,ZIP_DEFLATED
    from render16e import panel
    selected = {}
    for objective in ('loss_W','ripple_V'):
        pair = []
        for rail in ('boost','crossing'):
            name = 'h-'+rail
            d = root/name
            ids = read(d/'joint.json')['front']
            r = min((x for x in table if x['rail']==rail and x['arm']=='h' and x['id'] in ids),
                    key=lambda x:(x[objective],x['loss_W']))
            key = r['id']
            model = read(d/(key+'.json'))['model']
            pair.append((d,dict(r,display='%g kHz / %g uF'%(model['fs']/1000,model['C']*1e6))))
            selected[name,key] = (d,r)
        if objective=='ripple_V':
            panel(pair,'Lowest ripple',root/'h-ripple.png',revision='M16h')
        else:
            panel(pair,'Lowest loss',root/'h-loss.png',revision='M16h')
    with ZipFile(root/'winners.zip','w',ZIP_DEFLATED) as z:
        for (name,key),(d,r) in selected.items():
            filename = 'challenge.json' if key==v['leaders'][name]['id'] else 'alternative.json'
            if not (d/filename).exists() or read(d/filename)['id']!=key:
                challenge(d,key,details=True,filename=filename)
            if filename=='alternative.json':
                v['details'][name]['alternative'] = dict(r,ngspice=read(d/filename))
            for path in (r['layout']+'.route',key+'.json',key+'.cold',key+'.kicad_pcb',filename,'input.json'):
                arc = name+'/'+path
                if arc not in z.namelist():
                    z.write(d/path,arc)


def capacitance_control(root,v):
    """Post-search diagnostic only. Check a larger compatible capacitor on
    the winning copper where that combination escaped the timed search."""
    from zipfile import ZipFile,ZIP_DEFLATED
    out = {}
    with ZipFile(root/'capacitance.zip','w',ZIP_DEFLATED) as z:
        for rail in ('boost','crossing'):
            key = 'h-'+rail
            d = root/key
            r = v['leaders'][key]
            m = read(d/(r['id']+'.json'))['model']
            choices = [x for x in read(d/'input.json')['options'] if signature(m)==signature(x)
                       and x['L']==m['L'] and x['fs']==m['fs'] and x['C']>=m['C']]
            x = max(choices,key=lambda x:x['C'])
            layout = r['layout']
            k = layout+'-'+digest(x)[:12]
            timed = k in read(d/'joint.json')['records']
            if not timed:
                dest = root/('cap-'+rail)
                dest.mkdir(exist_ok=True)
                for f in ['input.json',layout+'.route',layout+'.kicad_pcb']:
                    copyfile(d/f,dest/f)
                d = dest
                save(d/(k+'.json'),dict(model=x,layout=layout,compensation=network(x)))
                independent((d,k))
            cold = read(d/(k+'.cold'))
            out[rail] = dict(timed=timed,id=k,C=x['C'],flags=cold.get('flags'),error=cold.get('error'),
                             values=cold.get('values'))
            if 'values' in cold and not cold['flags']:
                checks = next((p for p in ['alternative.json','challenge.json'] if (d/p).exists()
                               and read(d/p)['id']==k),None)
                if not checks:
                    checks = 'cap-check.json'
                    challenge(d,k,details=True,filename=checks)
                out[rail]['ngspice'] = read(d/checks)
                for filename in ('input.json',layout+'.route',k+'.kicad_pcb',k+'.json',k+'.cold',checks):
                    z.write(d/filename,rail+'/'+filename)
    save(root/'capacitance.json',out)


def report(root):
    comparison.NAMES.update(r2='M16f.2',h='M16h')
    comparison.run(root,ARMS,True,revision='M16h')
    v = read(root/'verified.json')
    v['axes'] = ['loss_W','ripple_V','max_C','negative_headroom_A']
    with (root/'all.csv').open(newline='') as stream:
        table = list(csv.DictReader(stream))
    v['unique_valid'] = len({x['key'] for x in table if x['loss_W']})
    v['details'],v['leaders'] = {},{}
    copper,valid = set(),set()
    for key,summary in v['summary'].items():
        d = root/key
        arm,rail = key.split('-')
        rows = [r for r in table if r['arm']==arm and r['rail']==rail]
        ledger = read(d/'ledger.json')
        for x in rows:
            for name in ('loss_W','copper_W','max_C','loop_nJ','ripple_V','headroom_A','min_efficiency'):
                if not x[name]:
                    del x[name]
                else:
                    x[name] = float(x[name])
            fingerprint = ledger[x['layout']]['copper']
            copper.add(fingerprint)
            if 'loss_W' in x:
                valid.add(fingerprint)
        leader = next(r for r in rows if r['id']==summary['winner'])
        data = read(d/(leader['id']+'.json'))
        v['leaders'][key] = dict(leader,**{a:data['model'][a] for a in ('L','fs','C')})
        detail = v['details'][key] = telemetry(d,summary,rows)
        detail.update(spec=read(d/'input.json')['spec'],seed=read(d/'input.json')['seed'],
                      leader_constraints=limits(d,leader))
        if arm=='h':
            detail['time_check'] = timing(d,summary,read(d/'joint.json')['records'])
        result = d/'challenge.json'
        if not result.exists() or read(result)['id']!=summary['winner'] or 'corners' not in read(result):
            challenge(d,summary['winner'],details=True)
        detail['ngspice'] = read(result)
    v.update(unique_copper=len(copper),valid_copper=len(valid))
    v['directions'] = directions(v)
    alternatives(root,v,table)
    v['same_circuit'] = {rail:matrix(root,v,rail) for rail in ('boost','crossing')}
    save(root/'comparison.json',v)


if __name__=='__main__':
    folder = Path(sys.argv[1])
    if '--check-capacitance' in sys.argv:
        capacitance_control(folder,read(folder/'comparison.json'))
    else:
        report(folder)
