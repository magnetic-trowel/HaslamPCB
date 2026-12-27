# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent allocation checks and isolated high-water measurements."""
from pathlib import Path
from time import perf_counter
import subprocess
import sys
from study15g import peak_bytes,read,save,file_hash,require,extract,simulate,field_options
from mesh15g import StageBoard,estimate,screen,levels
from broad15b import assemble,BAND
from switch15 import metrics


def budget(path):
    r = read(path.with_suffix('.route'))
    require(file_hash(path)==r['sha'],'layout changed')
    d = StageBoard(path,r['model']['kind'],r.get('span_mm',1.5),True,repair_seams=True)
    return dict(faces=len(d.mesh.xyz),bytes=estimate(d.mesh))


def measure(path,mode):
    r = read(path.with_suffix('.route'))
    m = r['model']
    require(file_hash(path)==r['sha'],'layout changed')
    start = perf_counter()
    if mode in ('ac','plain'):
        x = screen(path,m,r,cache=mode=='ac')
        rows = x['rows']
        history = x['history']
    else:
        if mode=='modal':
            # Rebuild the adaptive mesh from scratch, then solve all modes
            # without transferring any integrals or thermal factors.
            for f,_ in levels(path,m,cache=False):
                d = f['domain']
                del f
            f = assemble(d,True,BAND,4<<30,False,[],perf_counter(),None)
        else:
            require(mode=='cold','benchmark mode')
            f = extract(path,m,True,repair_seams=True,**field_options(r))
        require(f['cycles']==f['modes'],'incomplete control')
        rows = simulate(m,f,[1.25,1.],True,retry_transition=True)
        history = [dict(faces=f['faces'])]
    return dict(seconds=perf_counter()-start,peak=peak_bytes(),metrics=metrics(rows),
                faces=[h['faces'] for h in history],cases=rows)


def benchmark(out):
    # First solved instance of each spread category, with the corresponding
    # unextended geometry for a paired test on exactly the same wiring.
    examples = {}
    names = read(out/'batch.json')['names']
    for n in names:
        r = read(out/(n+'.route'))
        if r.get('parent') and r['spread_mm'] not in examples and all(
                'rows' in read(out/(k+'.'+suffix)) for suffix in ('ac','cold') for k in (n,r['parent'])):
            examples[r['spread_mm']] = (r['parent'],n)
    results = {}
    for i,n in enumerate([n for pair in examples.values() for n in pair]):
        path = out/(n+'.kicad_pcb')
        data = {}
        modes = ['plain','ac','cold','modal']
        for mode in (modes[::-1] if i%2 else modes):
            dest = path.with_suffix('.bench-'+mode)
            if not dest.exists():
                subprocess.run([sys.executable,__file__,'one',str(path),mode],check=True)
            data[mode] = read(dest)
        require(data['ac']['faces']==data['plain']['faces'] and
                data['modal']['faces'][-1]==data['ac']['faces'][-1],'mesh disagreement')
        base = data['ac']['cases']
        for mode,result in data.items():
            cases = result.pop('cases')
            result['error_vs_ac'] = {k:max(abs(x[k]-y[k]) for x,y in zip(base,cases,strict=True))
                                     for k in (*result['metrics'],'copper_W','ac_increment_W')}
        results[n] = data
        save(out/'bench.json',results)
        print(n,flush=True)


if __name__=='__main__':
    mode,out = sys.argv[1],Path(sys.argv[2])
    if mode=='one':
        save(out.with_suffix('.bench-'+sys.argv[3]),measure(out,sys.argv[3]))
    elif mode=='budgets':
        data = {}
        for n in read(out/'batch.json')['names']:
            try:
                data[n] = budget(out/(n+'.kicad_pcb'))
            except (ValueError,ArithmeticError,MemoryError) as exc:
                data[n] = dict(error=str(exc))
        save(out/'budgets.json',data)
    else:
        require(mode=='bench','unknown mode')
        benchmark(out)
