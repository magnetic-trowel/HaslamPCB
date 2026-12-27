# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Read-only consumer of completed optimizer steps. Never feed controls back."""
from concurrent.futures import ProcessPoolExecutor
from json import JSONDecodeError
from pathlib import Path
from time import sleep,monotonic
import sys
from audit16l import control
from joint16 import read


def audit(dirs,workers,timeout):
    if not dirs:
        raise ValueError('missing extension directories')
    stop = monotonic()+timeout
    seen = {}
    with ProcessPoolExecutor(workers) as pool:
        while True:
            done = True
            for d in dirs:
                finished = (d/'joint.json').exists()
                try:
                    rows = read(d/'joint.json')['log'] if finished else read(d/'progress.json')
                except (FileNotFoundError,JSONDecodeError):
                    done = False
                    continue
                done &= finished
                for row in rows:
                    k = row['id']
                    if (d,k) not in seen:
                        seen[d,k] = pool.submit(control,(d,[k]))
            for f in seen.values():
                if f.done():
                    f.result()
            if done:
                break
            if monotonic()>stop:
                raise TimeoutError('incomplete run')
            sleep(5)
        print(sum(f.result() for f in seen.values()),'controls')


if __name__=='__main__':
    audit(sorted(Path(sys.argv[1]).glob('long-*-*')),int(sys.argv[2]),int(sys.argv[3]))
