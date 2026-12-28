# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Create an immutable acceptance manifest before running M17."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import numpy
import scipy
import shapely
from kicad_command import kicad_cli


def briefs():
    for name,kind,lo,hi,out,current in [
            ('stepdown','buck',9,17,2.7,1.2),('stepup','boost',5.8,8.2,11.5,.9),
            ('transition','buck-boost',7.4,14.2,10.5,1.1)]:
        scenario = dict(vin_V=[lo,hi],vout_V=out,rated_A=current,idle_W=.1,idle_fraction=.95)
        for variant,text in enumerate((
            f'Design a nonisolated {kind} converter from {lo}–{hi} V to {out} V at {current} A.',
            f'I need {1000*out:g} mV at {1000*current:g} mA. Input varies from {hi} V down to {lo} V. Use a nonisolated {kind}.')):
            yield dict(family=name,variant=variant,scenario=scenario,expect='evaluate coverage',
                       brief=text+' Spend 95% of the time at 0.1 W output and the remainder at rated load.')
    for category,text,expect in [
        ('units','Convert 10–18 V to 5 at 2 A.','identify missing voltage unit'),
        ('conflict','Single output must be both 3.3 V and 5 V simultaneously.','report conflict'),
        ('mandatory','Use a TPS61088 boost alone to convert 18–22 V to 5 V at 2 A.','reject incompatible stage'),
        ('package','Convert 12–16 V to 5 V at 1 A. Use only a ceramic leadless chip carrier controller.',
         'require verified package evidence')]:
        yield dict(family=category,brief=text,expect=expect)


def freeze(folder):
    base = Path(__file__).resolve().parent
    def git(*args):
        return subprocess.check_output(['git',*args],cwd=base,text=True).strip()
    implementation = git('rev-parse','332d8cc9^{commit}')
    paths = ['tools/research/'+d+'/' for d in ('converter','buck')]
    files = git('ls-tree','-r','--full-tree',implementation,'--',*(':(top)'+d for d in paths)).splitlines()
    models = {}
    for entry in files:
        meta,name = entry.split('\t',1)
        if name.endswith(('.py','.json')) and not Path(name).name.startswith('test_'):
            models[name] = meta.split()[-1]
    if not models:
        raise ValueError('missing frozen sources')
    env = {k:os.environ.get(k) for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS')}
    kicad = subprocess.check_output([*kicad_cli(),'version'],text=True).strip()
    manifest = dict(implementation=implementation,control='--hybrid',candidate='--shared-hybrid',
        platform=platform.system(),machine=platform.machine(),python=platform.python_version(),
        scipy=scipy.__version__,numpy=numpy.__version__,shapely=shapely.__version__,kicad=kicad,
        threads=env,git_blobs=models,briefs=list(briefs()),status='frozen, unexecuted')
    raw = json.dumps(manifest,sort_keys=True,indent=2,ensure_ascii=False).encode()
    folder.mkdir(exist_ok=True,parents=True)
    with (folder/'manifest.json').open('xb') as f:
        f.write(raw)
    print(len(models),len(manifest['briefs']),hashlib.sha256(raw).hexdigest())


if __name__=='__main__':
    freeze(Path(sys.argv[1]))
