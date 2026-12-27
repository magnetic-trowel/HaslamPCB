# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fresh M17c holdout. Save geometry and independent rated screens before light-load ranking."""
from pathlib import Path
from hashlib import sha256
import sys
from study17b import intake,save,read,timed,require
from buck16b import setup,generate,batch,restore,ProcessPoolExecutor


def verify(root):
    require(sha256((root/'freeze.json').read_bytes()).hexdigest()=='9e1a82468d68356b5e0bc740deb547ad61891ceb4658cffe00196cd483a1d311','holdout changed')
    return read(root/'freeze.json')


def run(root):
    m = verify(root)
    intake(root,m,light_load='M17c')
    for seed in m['seeds']:
        d = root/f'stepdown-{seed}'
        def campaign():
            h,models = restore(d) if d.exists() else setup(root/'research/0',d,seed=seed)
            with ProcessPoolExecutor(m['workers']) as pool:
                for offset in range(0,m['buck_per_seed'],16):
                    if not (d/f'gen{offset}.json').exists():
                        generate(pool,d,h,models,16,offset)
                    batch(pool,d,models,read(d/f'gen{offset}.json')['names'])
        if not (d/'screen-clock.json').exists():
            _,clock = timed(campaign)
            save(d/'screen-clock.json',clock)


if __name__=='__main__':
    out = Path(sys.argv[1])
    if '--stages' in sys.argv:
        from study17b import run as stages
        stages(out,frozen=verify(out))
    else:
        run(out)
