# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Equal-window common scores, finer-field controls and geometry-derived winner panels."""
from zipfile import ZipFile,ZIP_DEFLATED
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
import numpy as np
from audit16j import report,brute,read,save,vector,AXES,require,file_hash,field,pickup,coupled
from render16e import panel,load
from check16f2 import challenge
from statistics import median

RAILS = ['boost','crossing']
OBJECTIVES = dict(efficiency='efficiency',quiet='noise_V',cool='max_C',loss='loss_W',knee=None)


def summarize(root,arms=('i','j')):
    campaigns,pool = {},{}
    designs = set()
    for rail in RAILS:
        whole = {}
        for arm in arms:
            d = root/(arm+'-'+rail)
            result,good = report(d)
            run = read(d/'joint.json')
            records = run['records']
            ledger = read(d/'ledger.json')
            designs.update((ledger[r['layout']]['copper'],k.split('-')[-1]) for k,r in records.items())
            winners = {}
            fine = {k:x['fine'] for k,x in good.items()}
            for k,x in good.items():
                whole[arm+k] = vector(x['fine'],AXES)
            for label,a in OBJECTIVES.items():
                sign = -1 if a=='efficiency' else 1
                if a:
                    k = min(fine,key=lambda key:sign*fine[key][a])
                else:
                    # Display only. Maximize distance toward the ideal corner
                    # from the chord joining the two single-axis winners.
                    xy = {key:(x['loss_W'],x['noise_V']) for key,x in fine.items()}
                    edge = brute(xy,2)
                    points = np.array([xy[key] for key in edge])
                    span = np.ptp(points,axis=0)
                    norm = (points-points.min(axis=0))/np.where(span>0,span,1.)
                    k = edge[int(np.argmin(norm.sum(axis=1)))]
                r = records[k]
                info = read(d/(r['layout']+'.route'))
                board = k+'.kicad_pcb'
                m = r['model']
                winners[label] = dict(id=k,layout=r['layout'],board=board,sha=good[k]['sha'],
                    stack=info['stack'],controller=m['card']['mpn'],vias=len(load(d/board).vias),
                    min_efficiency=fine[k]['efficiency'],**fine[k],display=r['layout']+'   %.3g mV'%(1000*fine[k]['noise_V']),
                    fs=m['fs'],L=m['L'],C=m['C'],method=info['strategy'],online=k in run['front'],
                    original_noise_V=good[k]['common']['noise_V'],worst_input_V=good[k]['worst'])
            errors = [abs(x['common']['noise_V']-x['fine']['noise_V'])/x['fine']['noise_V']
                      for x in good.values() if x['fine']['noise_V']]
            result.update(winners=winners,median_noise_change=median(errors),p90_noise_change=float(np.quantile(errors,.9)),
                          leaders={a:min(x[a] for x in fine.values()) for a in ('loss_W','noise_V','max_C','ripple_V')})
            campaigns[d.name] = result
        front = brute(whole,len(AXES))
        edge = brute({k:(v[0],v[4]) for k,v in whole.items()},2)
        pool[rail] = dict(total=len(front),counts=Counter(k[0] for k in front),
                          loss_pickup=Counter(k[0] for k in edge),
                          curve=[dict(arm=k[0],id=k[1:],loss_W=whole[k][0],noise_V=whole[k][4])
                                 for k in sorted(edge,key=whole.get)])
    save(root/'results.json',dict(campaigns=campaigns,pool=pool,distinct_designs=len(designs),distinct_copper=len({a for a,b in designs})))
    return campaigns


def refine(job,cut=False,adaptive=False,tolerances=False):
    d,k = job
    path = d/(k+'.kicad_pcb')
    cold = read(d/(k+'.cold'))
    require(file_hash(path)==cold['sha'],'changed board')
    m = read(d/(k+'.json'))['model']
    from recover16e import checked
    from broad15b import extract,simulate
    base = checked(path,m,density=True)
    if adaptive:
        from field16l import adaptive_pair
        fine = adaptive_pair(path,.18,single=True)
    elif cut:
        from surface16k import network_pair
        fine = network_pair(path,.18)[1]
    else:
        fine = field(path,.08,adaptive=True)
    probe = pickup(path,base,step=.00020)
    active,samples = coupled(m,cold['rows'],fine,probe,512)
    if adaptive:
        for label,h,args in [
            ('shifted',.18,dict(shift=(.09,.09))),
            ('reference',.30,{}),
            ('uniform',.30,dict(uniform=True)),
            ('vertical',.30,dict(depth=6))]:
            matrix = adaptive_pair(path,h,single=True,**args)
            delta,_ = coupled(m,cold['rows'],matrix,probe,512)
            active[label+'_noise_V'] = delta['noise_V']
    elif cut:
        shifted = network_pair(path,.18,shift=(.09,.09))[1]
        delta,_ = coupled(m,cold['rows'],shifted,probe,512)
        active['shifted_noise_V'] = delta['noise_V']
    if tolerances:
        from corners16m import corners
        peak = max(range(len(samples)),key=lambda j:samples[j]['noise_V'])
        active['endpoints'] = corners(m,base,cold['rows'][peak],fine,probe)
    del base
    try:
        other = extract(path,m,True,span=1.35,repair_seams=True,grant=6<<30,density=True)
        cases = simulate(m,other,[1.,1.25],True,retry_transition=True)
        reference,_ = coupled(m,cases,fine,pickup(path,other,step=.00020),512)
        active['alternate_mesh_noise_V'] = reference['noise_V']
        del other
    except (ArithmeticError,ValueError,MemoryError) as exc:
        active['alternate_error'] = str(exc)
    peak = max(range(len(samples)),key=lambda j:samples[j]['noise_V'])
    point = cold['rows'][peak]
    check = dict(active,peak=samples[peak],corner=[point[a] for a in ('vin','stress','current_A','frequency_Hz')])
    save(d/(k+'.refined'),check)
    filename = k+'.challenge'
    if not (d/filename).exists():
        challenge(d,k,filename=filename)


def present(root,campaigns,arms=('i','j')):
    with ZipFile(root/'winners.zip','w',ZIP_DEFLATED) as z:
        for arm in arms:
            for label in OBJECTIVES:
                rows = []
                for rail in RAILS:
                    d = root/(arm+'-'+rail)
                    winner = campaigns[d.name]['winners'][label]
                    rows.append((d,winner))
                    for suffix in ('.kicad_pcb','.json','.control','.refined','.challenge'):
                        name = winner['id']+suffix
                        if (d/name).exists() and d.name+'/'+name not in z.namelist():
                            z.write(d/name,d.name+'/'+name)
                panel(rows,dict(efficiency='Highest minimum efficiency',quiet='Lowest near-clock pickup',
                                cool='Lowest peak temperature',loss='Lowest worst loss',knee='Loss and pickup trade-off')[label],
                      root/(arm+'-'+label+'.png'),revision='M16'+arm)
        for label in ('quiet','loss','efficiency'):
            rows = []
            for rail in RAILS:
                key = OBJECTIVES[label]
                arm = min(arms,key=lambda a:campaigns[a+'-'+rail]['winners'][label][key]*
                          (-1 if key=='efficiency' else 1))
                d = root/(arm+'-'+rail)
                w = campaigns[d.name]['winners'][label]
                rows.append((d,dict(w,display='M16'+arm+' '+w['display'])))
            panel(rows,dict(quiet='Lowest near-clock pickup',loss='Lowest worst loss',
                            efficiency='Highest minimum efficiency')[label],
                  root/('pooled-'+label+'.png'),revision='Combined')
        z.write(root/'results.json','results.json')


if __name__=='__main__':
    root = Path(sys.argv[1])
    campaigns = summarize(root)
    jobs = sorted({(root/n,w['id']) for n,r in campaigns.items() for w in r['winners'].values()})
    with ProcessPoolExecutor(int(sys.argv[2])) as pool:
        list(pool.map(refine,jobs))
    for d,k in jobs:
        for w in campaigns[d.name]['winners'].values():
            if w['id']==k:
                w.update(refined=read(d/(k+'.refined')),power=read(d/(k+'.challenge')))
    results = read(root/'results.json')
    results.update(campaigns=campaigns)
    save(root/'results.json',results)
    present(root,campaigns)
