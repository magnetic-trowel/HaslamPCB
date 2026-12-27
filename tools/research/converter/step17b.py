# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run the same validated step-down brief with independent placement seeds."""
from pathlib import Path
import sys
from study17b import verify,save,timed
from buck16b import search


def run(root,budget=24):
    for seed in verify(root)['seeds']:
        d = root/f'stepdown-{seed}'
        if not (d/'timing.json').exists():
            result,clock = timed(lambda:search(root/'research/0',d,seed=seed,budget=budget,light_load="M17b"))
            save(d/'timing.json',clock)
            print(seed,len(result['ranked']),len(result['front']),clock)


if __name__=='__main__':
    run(Path(sys.argv[1]))
