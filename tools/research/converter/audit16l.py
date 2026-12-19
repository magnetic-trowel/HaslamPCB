# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold export, reverse continuation, independent AC decks and exhaustive comparisons."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import sys
from audit16 import independent
from audit16j import quadrature,report
from interference16j import score as coupled,pickup
from joint16 import read,save,require,file_hash,metrics
from field16l import adaptive_pair
from surface16k import network_pair
from spice16i import verify


def control(job):
    # Each distinct physical layout gets an independent electrostatic solve.
    # Recompute magnetics, thermal and time domain on every materialized model.
    d,keys = job
    matrices = {}
    identity = None
    for k in keys:
        path = d/(k+'.kicad_pcb')
        target = d/(k+'.control')
        if target.exists():
            require(file_hash(path)==read(target)['sha'],'stale control')
            continue
        captured = []
        independent((d,k),capture=captured)
        cold = read(d/(k+'.cold'))
        rec = read(d/(k+'.json'))
        data = dict(sha=cold['sha'],seconds=cold['seconds'])
        if 'error' in cold:
            data.update(error=cold['error'])
        else:
            identity = identity or rec['layout']
            require(identity==rec['layout'],'mixed layout')
            m = rec['model']
            rows = cold['rows']
            def cut(pitch):
                if pitch not in matrices:
                    shift = (.15,.15) if pitch==.30 else (0.,0.)
                    matrices[pitch] = adaptive_pair(path,pitch,shift=shift,backend='reverse')
                return matrices[pitch]
            base = captured.pop()
            probe = pickup(path,base)
            pitch = rec['pitch_mm']
            if rec.get('adaptive_core') or 'uncertainty' in rec:
                lo,hi = cut(pitch)
            else:
                if -pitch not in matrices:
                    matrices[-pitch] = network_pair(path,pitch,backend='reverse')
                lo,hi = matrices[-pitch]
            raw,raw_samples = coupled(m,rows,hi,probe)
            coarse,_ = coupled(m,rows,lo,probe,64)
            data['radius'] = {a:abs(raw[a]-coarse[a]) for a in raw}
            if 'uncertainty' in rec:
                data['mesh_radius_V'] = data['radius']['noise_V']
                from bounds16m import envelope
                if 'other' not in matrices:
                    matrices['other'] = adaptive_pair(path,.72,shift=(.36,.36),depth=6,single=True,backend='reverse')
                data['uncertainty'] = envelope(m,rows,(lo,hi,probe),base,raw_samples,raw,
                                               data['radius'],matrices['other'])
            del base
            extra,samples = coupled(m,rows,cut(.30)[1],probe)
            index = max(range(len(rows)),key=lambda j:samples[j]['noise_V'])
            spice = verify(m,cut(.30)[1],rows[index]['frequency_Hz'])
            data['port_error_A'] = quadrature(m,rows[index],probe)
            if 'fine' not in matrices:
                matrices['fine'] = adaptive_pair(path,.24,single=True,backend='reverse')
            fine,_ = coupled(m,rows,matrices['fine'],probe,256)
            data.update(fine=dict(metrics(rows),**fine),flags=cold['flags'],raw=dict(metrics(rows),**raw),
                        common=dict(metrics(rows),**extra),spice=spice,cases=len(rows),worst=rows[index]['vin'])
        save(target,data)
    return len(keys)


if __name__=='__main__':
    root,workers = Path(sys.argv[1]),int(sys.argv[2])
    dirs = [root/n for n in sys.argv[3:]]
    jobs = []
    for d in dirs:
        groups = {}
        for k,x in read(d/'joint.json')['records'].items():
            groups.setdefault(x['layout'],[]).append(k)
        jobs.extend((d,keys) for keys in groups.values())
    print(len(jobs),'layouts',flush=True)
    count = 0
    with ProcessPoolExecutor(workers) as pool:
        for j,f in enumerate(as_completed([pool.submit(control,job) for job in jobs]),1):
            count += f.result()
            if j%5==0:
                print(j,count,flush=True)
    for d in dirs:
        r,_ = report(d)
        print(d.name,r['valid'],r['missed'],r['extra'],r['agreement'],flush=True)
