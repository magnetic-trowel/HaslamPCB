# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild PCB paths, audit direct impedances, switching and ngspice."""
from dataclasses import replace
from pathlib import Path
from time import perf_counter
import numpy as np
from banks5 import Bank,example
from cases45 import CASES
from full_banks5 import full,CASES5,replay
from mount5 import PCB,PORTS,Mounted,extract
from qualify46 import reference
from qualify_banks5 import error,shared,spice,vector
from switch5 import Switching


def terminals(*args):
    # Synthetic terminal data only. Discard the fixture's lumped lands.
    return tuple(Bank(tuple(replace(p,mount_R=0.,mount_L=0.) for p in bank.parts))
                 for bank in example())


def direct(m):
    freq = np.array([0.,5e5,1.5e6,13e6,21e6,100e6,1e9])
    ref = np.stack([reference(m.assembly[0],f)[0] for f in freq])
    def norm(z):
        return np.linalg.norm(z,axis=(1,2))
    for order in (0,4):
        model = m.reduced(order)
        dz = model.impedance(freq)-ref
        d = max(norm(dz)/norm(ref))
        r = max(norm(dz.real)/norm(ref.real))
        print(m.refs,len(model.tau),d,r,flush=True)
        if not max(d,r)<(.001 if order else 1e-7):
            raise ArithmeticError("mount impedance mismatch")


def geometry_checks(mounts):
    board = Path(__file__).resolve().parents[1]/"llm-design/designs/bme280-array/fab/bme280-array.kicad_pcb"
    local = extract(board,('U2.6','U2.5'),('C1',),window=(10.6,9.9,18.2,17.4),
                    span=1.5,simplify=.04,inset=.05)
    print("existing board",local.digest,local.ports.R,local.ports.L)
    direct(local)
    def losses(pair):
        engine = Switching(Mounted(terminals,pair))
        parts = engine.score(CASES['nominal'],'screen')['parts_W']
        return np.array([parts[k+'.shared.mount'] for k in ('Cin','Cout')])
    base = losses(mounts)
    for options in (dict(span=.5),dict(depth=4),dict(depth=6)):
        pair = [extract(PCB,*p,**options) for p in PORTS]
        delta = abs(losses(pair)/base-1)
        print(options,'relative mounting loss change',delta,flush=True)
        if not max(delta)<.01:
            raise ArithmeticError("check mount discretization")


def qualify():
    start = perf_counter()
    mounts = [extract(PCB,*p) for p in PORTS]
    reduced = Mounted(terminals,mounts)
    print('mount seconds',perf_counter()-start,reduced.digest)
    for m in mounts:
        direct(m)
    geometry_checks(mounts)
    provider = Mounted(terminals,mounts,0)
    _,x,c,b = Switching(provider).evaluate(CASES['nominal'],'screen',13.)
    replay(b,x,c.model,.4)
    Switching(reduced).score(CASES['nominal'],'screen')
    controls = list(full(CASES5,provider))
    benchmark(controls,reduced)


def benchmark(controls,reduced):
    for level in Switching.levels:
        times,errors = [],[]
        for ctl in controls:
            name,vin = ctl['name'],ctl['vin']
            layout = CASES[name]
            ref = shared(np.array(ctl['values']))
            trials = []
            for _ in range(3):
                e = Switching(reduced)
                rows = [e.score(layout,level,vin) for _ in range(2)]
                trials.append([row['seconds'] for row in rows])
                errors.extend(error(vector(row),ref) for row in rows)
            times.append(np.median(trials,axis=0))
            print(name,level,times[-1],flush=True)
        worst = np.max(errors,axis=0)
        print(level,np.median(times,axis=0),worst,'full median',
              np.median([c['seconds'] for c in controls]),flush=True)
        if not max(worst)<.01:
            raise ArithmeticError("1% full-solver gate")
    compare_spice(controls,reduced)


def compare_spice(controls,reduced):
    for ctl in controls:
        layout,vin = CASES[ctl['name']],ctl['vin']
        matched = spice(Switching(reduced),layout,vin,return_reference=True)
        screen = vector(Switching(reduced).score(layout,'screen',vin))
        d = max(error(screen,matched))
        print("screen vs spice",ctl['name'],d,flush=True)
        if not max(d,max(error(matched,shared(np.array(ctl['values'])))))<.01:
            raise ArithmeticError("SPICE discrepancy")


if __name__=='__main__':
    qualify()
