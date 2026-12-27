# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired terminal-array experiment outside the timed comparison."""
from haslam.stage.barrelbank import banks
from parallel19m import selected,load,board,ROOT,R,Pool,np,json,sys,clear,drc,copy_host,extract,filled,apply,antenna
from trial19k import DRIVE
from pathlib import Path
from results19k import read


def trial(job):
    i,src,k=job
    b=board(src/'sun.kicad_pcb')
    extra=banks(b,DRIVE,voids=antenna(b),additional=k)
    dest=R/str(i)/'contacts'/str(k)
    p=copy_host(src,dest)
    p.write_text(apply((src/p.name).read_text(),dict(zones=[],vias=extra)))
    chk=dest/'check'
    ref=copy_host(dest,chk)
    ref.write_bytes(p.read_bytes())
    check=drc(ref)
    if any(check.values()) or not clear(ref):
        return i,k,'rejected',check
    result=extract(ref,.6,filled(ref))
    row=dict(seed=i,pick=k,arm='contacts',added=extra,verified=result)
    (dest/'score.json').write_text(json.dumps(row))
    return i,k,len(extra),round(result['watts'],4),max(result['kelvin_mv'])


def run(out,*,overlay=True):
    rows=selected(load(),24)['m']
    leader=read(out/'summary.json')['winners']['watts']
    source=R/str(leader)/('overlay' if overlay else 'm')/('1' if overlay else str(rows[leader]['pick']))
    jobs=[(leader,source,k) for k in [1,2]]
    jobs.extend((i,R/str(i)/'m'/str(rows[i]['pick']),1) for i in sorted(rows)[:6] if i!=leader)
    completed=set()
    with Pool(6) as pool:
        for result in pool.imap_unordered(trial,jobs):
            print(result,flush=True)
            if result[2]!='rejected' and result[2]>0:
                completed.add(result[:2])
    data=[]
    for i,src,k in jobs:
        f=R/str(i)/'contacts'/str(k)/'score.json'
        if (i,k) in completed:
            before=rows[i]['verified'] if i!=leader or not overlay else read(out/f'extra-{i}.json')['final']
            data.append(dict(read(f),before=before))
    (out/'contacts.json').write_text(json.dumps(data))
    from report19m import release,heat_view
    # Preserve the ideal-pad Kelvin isolation of the parent within 10 nV
    # numerical tolerance. A physical signal accuracy limit is a separate spec.
    eligible=[r for r in data if r['seed']==leader and
              np.all(np.asarray(r['verified']['kelvin_mv'])<=np.asarray(r['before']['kelvin_mv'])+1e-5)]
    if not eligible:
        print('No Kelvin-preserving candidate')
        return dict(attempts=2,eligible=0,exported=False)
    best=min(eligible,key=lambda r:r['verified']['watts'])
    print(release((best,out)),flush=True)
    heat_view(ROOT/f'contacts-{leader}',out)
    return dict(attempts=2,eligible=len(eligible),proposed=len(best['added']),exported=True)


if __name__=='__main__':
    run(Path(sys.argv[1]))
