# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Separate diagnostic experiment on fixed placements after the blind campaign."""
import json,sys,traceback
from multiprocessing import Pool
from field19i import DRIVE
from trial19j import SENSE,ROOT,load,copy_host,serialize,drc
from audit19j import extract
from haslam.stage.trunks import route_power


def retest(seed,retries=1):
    folder=ROOT/'ranked'/str(seed)/'j'
    if not (folder/'score.json').exists():
        return seed,'missing'
    dest=ROOT/'kelvin'/str(seed)
    pcb=copy_host(folder,dest)
    raw=(folder/'sun.kicad_pcb').read_text().split('\n(segment ')[0].rstrip()+')'
    pcb.write_text(raw)
    b=load(pcb)
    try:
        for index in range(retries):
            try:
                final,initial,vias,tries=route_power(b,DRIVE,{**SENSE,'U2.8':'R2.2'},seed+index*104729,
                    plane='GND',spread=[n for n in DRIVE if not n.startswith('SW')],price=[42,16,68,8][index%4])
                break
            except ValueError:
                if index+1==retries:
                    raise
        (dest/'center.pcb').write_text(serialize(raw,b,initial,vias))
        pcb.write_text(serialize(raw,b,final,vias))
        checks=drc(pcb)
        if any(checks.values()):
            return seed,str(checks)[:100]
        d=extract(pcb,.3)
        from field19i import score,unpack,response
        import numpy as np
        center=load(dest/'center.pcb')
        detail=score(center,*unpack(center),{},as_built=True)
        d['mutual']=.1*np.sqrt(response(center,detail,[],.125).noise(np.zeros((1,2)))[0])
        (dest/'score.json').write_text(json.dumps(d))
        return seed,tries,round(d['watts'],4),d['kelvin_mv']
    except ValueError as e:
        return seed,str(e)[:60]
    except Exception:
        traceback.print_exc()
        return seed,'error'


if __name__=='__main__':
    with Pool(3) as pool:
        for row in pool.imap_unordered(retest,map(int,sys.argv[1:])):
            print(row,flush=True)
