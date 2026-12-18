# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Four-arm packaged joint search. Fresh, explicit paths. Independent audit after timing."""
import ctypes as ct
import multiprocessing as mp
import os
from pathlib import Path
import sys
from threading import Event,Thread
from time import perf_counter

from joint16 import search,SPECS,save,read
from audit16 import audit


def rss(pid):
    if os.name!='nt':
        return int(Path(f'/proc/{pid}/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
    kernel = ct.windll.kernel32
    kernel.OpenProcess.restype = ct.c_void_p
    handle = ct.c_void_p(kernel.OpenProcess(0x410,0,pid))
    if not handle:
        return 0
    try:
        data = (ct.c_size_t*12)()
        if not ct.windll.psapi.GetProcessMemoryInfo(handle,data,ct.sizeof(data)):
            raise OSError('working set unavailable')
        return data[1+8//ct.sizeof(ct.c_size_t)]
    finally:
        kernel.CloseHandle(handle)


def timed(fn):
    done = Event()
    samples = []
    def sample():
        while not done.is_set():
            try:
                samples.append(rss(os.getpid())+sum(rss(c.pid) for c in mp.active_children()))
            except (FileNotFoundError,ProcessLookupError):
                pass
            done.wait(.1)
    thread = Thread(target=sample)
    start = perf_counter()
    thread.start()
    try:
        result = fn()
    finally:
        done.set()
        thread.join()
    return result,dict(wall_s=perf_counter()-start,peak_RSS_MiB=max(samples)/2**20,samples=len(samples))


def run(root,arm,rail,workers=4,budget=36):
    if arm not in ('base','deep','local','combo'):
        raise ValueError('unknown arm')
    out = root/(arm+'-'+rail)
    spec = SPECS[rail]
    loads = [[v,.75*spec['current_out_A']] for v in spec['vin_V']]
    opts = dict(budget=budget,batch=6 if arm in ('deep','combo') else budget//2,
                workers=workers,variants=1,seed=161207 if rail=='boost' else 161209)
    if arm in ('local','combo'):
        opts['improve'] = True
    result,profile = timed(lambda:search(dict(spec,load_cases=loads),out,**opts))
    save(out/'timing.json',profile)
    print(out.name,len(result['front']),profile,flush=True)


if __name__=='__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True,parents=True)
    for mode in sys.argv[2:]:
        if mode.startswith('audit-'):
            out = folder/mode[6:]
            report,profile = timed(lambda:audit(out,4))
            save(out/'audit.json',dict(report,profile=profile))
            print(mode,report['cases'],report['missed'],report['extra'],flush=True)
        else:
            run(folder,*mode.split('-'))
