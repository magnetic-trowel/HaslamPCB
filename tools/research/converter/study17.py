# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Frozen M17 acceptance campaigns. Only the harness is new."""
import sys,hashlib,json,subprocess,os,platform
from pathlib import Path
import numpy,scipy,shapely
from study16q import fixtures,search,timed,read,save,require

ROOT = Path(__file__).resolve().parents[3]
SHA = '1e40c8bb0b693d985cb4ad9fc3c96222aaacb108044f21d8e164962b4d6cbca1'
SEEDS = (1703611,1703633)
RAILS = {'stepup':('boost','boost'),'transition':('crossing','buck_boost')}


def verify(root):
    raw = (root.parent/'.m16aa/acceptance/manifest.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest()==SHA,'manifest changed')
    m = json.loads(raw)
    files = subprocess.check_output(['git','ls-files','--stage'],cwd=ROOT,text=True)
    index = {line.split('\t')[1]:line.split()[1] for line in files.splitlines()}
    require(all(index.get(k)==v for k,v in m['git_blobs'].items()),'frozen source mismatch')
    dirty = subprocess.check_output(['git','diff','--name-only'],cwd=ROOT,text=True).splitlines()
    require(not set(dirty).intersection(m['git_blobs']),'uncommitted solver edits')
    require(all(os.environ.get(k)==v for k,v in m['threads'].items()),'thread settings changed')
    for k,v in dict(python=platform.python_version(),numpy=numpy.__version__,scipy=scipy.__version__,
                    shapely=shapely.__version__,kicad=subprocess.check_output([os.environ['HASLAM_KICAD_CLI'],'version'],text=True).strip()).items():
        require(m[k]==v,k+' changed')
    return m


def spec(b):
    s = b['scenario']
    return dict(vin_V=s['vin_V'],vout_nominal_V=s['vout_V'],current_out_A=s['rated_A'],
                topology=RAILS.get(b['family'],('', 'single_nonisolated_synchronous_buck'))[1])


def run(root):
    root.mkdir(exist_ok=True,parents=True)
    m = verify(root)
    jobs = {}
    for seed in SEEDS:
        for b in m['briefs']:
            if b['family'] not in RAILS or b['variant']:
                continue
            rail,_ = RAILS[b['family']]
            sites,hosts = fixtures(rail,seed,host_seed=41*seed)
            jobs[f'{rail}-{seed}-portfolio'] = dict(rail=rail,sites=sites,hosts=hosts,spec=spec(b),
                options=dict(workers=3,batch=3,variants=4,budget=256,seed=seed,relax=10,
                             evaluation='portfolio',seconds=210 if rail=='boost' else 255))
    save(root/'manifest.json',jobs)
    for name,j in jobs.items():
        d = root/name
        if (d/'timing.json').exists():
            continue
        sites = [dict(s,cases=[h for h in j['hosts'] if h['site']==i],revision=2) for i,s in enumerate(j['sites'])]
        result,clock = timed(lambda:search(j['spec'],d,sites=sites,**j['options']))
        save(d/'timing.json',clock)
        print(name,len(result['records']),len(result['front']),clock,flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]))
