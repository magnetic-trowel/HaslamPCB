# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated one-thread M4 jobs. Run from a console for fresh peak working sets."""
import json
import os
import subprocess
import sys
from time import perf_counter

for key in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS","BLIS_NUM_THREADS"):
    os.environ[key] = "1"


def peak():
    if os.name == 'nt':
        import ctypes as c
        class Counters(c.Structure):
            _fields_ = [('cb',c.c_uint32),('faults',c.c_uint32),('peak',c.c_size_t),
                        ('rest',c.c_size_t*7)]
        info = Counters()
        info.cb = c.sizeof(info)
        if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1),c.byref(info),info.cb):
            raise OSError("peak process memory unavailable")
        return info.peak
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)


def worker(case,method):
    import numpy as np
    from control4 import coupon, termination, direct, BAND, GRANT
    from fast4 import Reuse
    from passive4 import project
    reuse = Reuse()
    rows = []
    for edited in (False,True):
        start = perf_counter()
        m,drive,probes = coupon(case,edited)
        if method!='direct':
            model = project(m,band=BAND,grant=GRANT,method=method,reuse=reuse)
        setup = perf_counter()-start
        samples = []
        start = perf_counter()
        repeat = 1 if method=='direct' else 40
        for k in range(repeat):
            for i,f in enumerate((5e5,3.71e6,10e6)):
                loads = termination(case,i)
                if method=='direct':
                    v,p = direct(m,f,drive,loads)
                else:
                    s = model.solve(f,drive,loads)
                    v,p = s.voltage,sum(s.copper.values())
                if k==0:
                    samples.append([*[complex(v[a]-v[b]) for a,b in [drive,*probes]],complex(p)])
        elapsed = (perf_counter()-start)/(repeat*3)
        data = np.asarray(samples,dtype=np.complex128)
        rows.append(dict(setup=setup,solve=elapsed,peak=peak()/2**20,
                         stats={} if method=='direct' else model.stats,
                         samples=data.view(np.float64).tolist()))
        if method!='direct':
            del model
    print(json.dumps(rows,allow_nan=False))


def benchmark():
    import numpy as np
    from control4 import CASES, METHODS
    for case in CASES:
        for method in ('direct',*METHODS):
            raw = subprocess.check_output([sys.executable,'-B',__file__,case,method],text=True)
            rows = json.loads(raw)
            samples = np.array([row.pop("samples") for row in rows]).view(np.complex128)
            if method=='direct':
                ref,control = samples,rows
            else:
                errors = abs(samples-ref)/np.maximum(abs(ref),1e-4)
                if not np.all(errors<.01):
                    raise ArithmeticError((case,method,errors))
                for i,(row,base) in enumerate(zip(rows,control)):
                    saved = base['solve']-row['solve']
                    row['break_even'] = (int(max(0,row['setup']-base['setup'])/saved)+1
                                         if saved>0 else None)
                    row['error'] = float(errors[i].max())
            print(json.dumps(dict(case=case,method=method,rows=rows)),flush=True)


if __name__=='__main__':
    if len(sys.argv)==1:
        benchmark()
    else:
        worker(*sys.argv[1:])
