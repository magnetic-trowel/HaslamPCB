# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold all-mode confirmation and renders for the two efficiency and pickup extremes."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import sys
from attach16r import group,read,save,require,file_hash
from winners16r import render
from flow16x import resources
from study16x import run


def verify(job):
    root,r = job
    d = root/r['folder']
    k = r['key']
    j = read(d/'frozen.json')
    h = read(d/'holdout.json')['hosts'][r['host']]
    path = d/(k+'-'+str(r['host'])+'.replay')
    if path.exists():
        return path.name
    prior = next(x for x in read(d/(k+'.audit'))['rows'] if x['host']==r['host'])
    if 'full' in prior:
        row = prior
    else:
        row, = group(d,[k],j['sites'],[h],audit=True,accelerate=False,all_modes=True,only_full=True)['rows']
    require(not row['full']['flags'] and row['pose']==r['pose'],'winner mismatch')
    data = read(d/(k+'.json'))
    b = read(d/(data['layout']+'.route'))
    save(path,dict(name=d.name,id=k,layout=b['name'],host=r['host'],condition=h,
                   controller=data['model']['card']['mpn'],stack=b['stack'],pose=row['pose'],
                   spec=j['spec'],full=row['full']['metrics'],control=r['metrics'],resources=resources(d,k),
                   loss_split=row['full']['loss_split'],board=k+'.kicad_pcb',sha=file_hash(d/(k+'.kicad_pcb'))))
    return path.name


def report(root):
    result = read(root/'comparison.json')
    picks = {k:v for k,v in result['picks'].items() if k.endswith(('efficiency','noise_V'))}
    unique = {(v['folder'],v['key'],v['host']):v for v in picks.values()}
    run(verify,[(root,r) for r in unique.values()],3)
    leaders = {}
    for tag,r in picks.items():
        leaders[tag] = read(root/r['folder']/(r['key']+'-'+str(r['host'])+'.replay'))
    save(root/'leaders.json',leaders)
    roles = [(version+'-'+axis,title,1) for version in ['10','11']
             for axis,title in [('efficiency','Efficiency'),('noise_V','Feedback pickup')]]
    for role in roles:
        render(root,'M16o.'+role[0][:2],winners=leaders,roles=[role])
    with ZipFile(root/'winners.zip','w',ZIP_DEFLATED) as z:
        for name in ['leaders.json','comparison.json','ledger.json']:
            z.write(root/name,name)
        for name in ['comparison.json','ledger.json']:
            if (root/'conditional'/name).exists():
                z.write(root/'conditional'/name,'conditional/'+name)
        for axis,_,_ in roles:
            z.write(root/(axis+'.png'),axis+'.png')
        for tag,r in leaders.items():
            z.write(root/r['name']/r['board'],tag+'.kicad_pcb')


if __name__=='__main__':
    report(Path(sys.argv[1]))
