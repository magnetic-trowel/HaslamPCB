# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ideal PWM nodal SPICE deck from the saved five-port and duty."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import os
import subprocess
import sys
import numpy as np
from kit13 import read,save
from catalog13 import require
from stage15 import ASSUMPTIONS as A


def external(m,ron):
    """External MOSFETs wired terminal by terminal: gate driven to its actual voltage, channel
    controlled by the VGS of the part's polarity, body diode between its real source and drain.
    A part placed the wrong way round shorts its rail through the body diode."""
    nodes = dict(low=('right','0','V(gb)'),high=('d','right','1-V(gb)'))
    nodes.update(out_low=nodes['low'],out_high=nodes['high'],
                 in_high=('leftbus','left','V(ga)'),in_low=('left','0','1-V(ga)'))
    cards = ['.model body d(is=1e-14 n=1)']
    for s,r in zip(m['card']['switches'],ron):
        n = s['position']
        upper,lower,on = nodes[n]
        drain,source = (dict(upper=upper,lower=lower)[s[k]] for k in ('drain','source'))
        p = s['polarity']=='P'
        cards += [f"Bg{n} g{n} 0 V=V({source})+({s['vgs_on_V']:g})*({on})",
                  f"S{n} {drain} {source} {source if p else f'g{n}'} {f'g{n}' if p else source} m{n}",
                  f".model m{n} sw(ron={r} roff=1e10 vt={abs(s['vgs_on_V'])/2})",
                  f"Db{n} {drain if p else source} {source if p else drain} body"]
    return cards


def deck(board,row,resolution):
    m = board['model']
    factors = row.get('factors',dict(copper=1,winding=1,switch=1))
    R = np.array(board['R'])*row['stress']*factors['copper']
    t = row['stress']
    period = 1/row.get('frequency_Hz',m['fs'])
    h = period/resolution
    i,ci,co = row['events'][0]['start']
    cscale = 1 if t==1 else .8
    ron = [v*factors['switch'] for v in m['card']['ron_typ_ohm']]
    q = row['q']
    mode = row['mode']
    dutyA = 1 if mode=='boost' else q if mode=='buck' else .85+q
    dutyB = 0 if mode=='buck' else 1-q if mode=='boost' else .15+q
    def gate(duty):
        if duty in (0,1):
            return str(duty)
        return f'PULSE(0 1 0 1p 1p {period*duty-1e-12} {period})'
    cards = [f"""M15 switched check
Vbus raw 0 {row['vin']}
Rsource raw src {A['source_ohm']}
Rin in ci {A['esr_in']*t}
Cin ci 0 {A['cin_F']*cscale} IC={ci}
Rout out co {A['esr_out']*t}
Cout co 0 {m['C']*cscale} IC={co}
Iload load 0 {row.get('current_A',m['io'])}
Rcoil coil li {m['dcr']*t*factors['winding']}
Lcoil li right {row.get('effective_L_H',m['L'])+board['L'][4][4]} IC={i}
Va ga 0 {gate(dutyA)}
Vb gb 0 {gate(dutyB)}"""]
    for j,(a,b) in enumerate([('src','in'),('out','load'),('in','leftbus'),
                               ('rect','out'),('left','coil')]):
        cards.append(f'Vs{j} {a} p{j} 0')
        terms = '+'.join(f'({v:.17g})*i(Vs{k})' for k,v in enumerate(R[j]))
        cards.append(f'B{j} p{j} {b} V={terms}')
    drop = A['diode_V'] if m['kind']=='diode' else 0
    if m['kind']!='four':
        cards.append('Vjumper leftbus left 0')
    if 'switches' in m['card']:
        cards += external(m,[v*t for v in ron])
        if m['kind']=='diode':
            cards += ['Sd right d 0 gb bh',f".model bh sw(ron={A['diode_ohm']*t} roff=1e10 vt=-.5)"]
    else:
        if m['kind']=='four':
            cards += ['Sa leftbus left ga 0 ah','Sb left 0 0 ga al',
                      f'.model ah sw(ron={ron[0]*t} roff=1e10 vt=.5)',
                      f'.model al sw(ron={ron[1]*t} roff=1e10 vt=-.5)']
            lo,hi = ron[2:]
        else:
            lo,hi = ron[0],ron[1] if m['kind']=='sync' else A['diode_ohm']
        cards += ['Sc right 0 gb 0 bl','Sd right d 0 gb bh',
                  f'.model bl sw(ron={lo*t} roff=1e10 vt=.5)',f'.model bh sw(ron={hi*t} roff=1e10 vt=-.5)']
    cards += [f"""Vforward d rect {drop}
.options method=gear reltol=1e-8 abstol=1e-11
.tran {h} {4*period} {2.9*period} {h} uic
.control
run
set wr_singlescale
set numdgt=15
wrdata samples.txt v(load) i(Lcoil) i(Vbus)
quit
.endc
.end"""]
    return '\n'.join(cards)+'\n'


def check(board,row,resolution):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'test.cir').write_text(deck(board,row,resolution))
        p = subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','test.cir'],cwd=folder,
                           capture_output=True,timeout=90)
        require(not p.returncode and (folder/'samples.txt').exists(),str(p.stdout[-300:]+p.stderr[-300:]))
        t,v,i,s = np.loadtxt(folder/'samples.txt').T
    end = 4/row.get('frequency_Hz',board['model']['fs'])
    require(t[-1]>=end*(1-1e-8) and t[0]<.75*end,'incomplete transient')
    x = np.r_[.75*end,t[(t>.75*end)&(t<end)],end]
    v,i,s = (np.interp(x,t,z) for z in (v,i,s))
    def mean(y):
        return np.dot(y[1:]+y[:-1],np.diff(x))/(.5*end)
    loss = -mean(s)*row['vin']-mean(v)*row.get('current_A',board['model']['io'])-A['source_ohm']*mean(s*s)
    return dict(output_V=mean(v),peak_A=max(i),min_A=min(i),ripple_V=np.ptp(v),conduction_W=loss)


def compare(out,names,resolution):
    results = []
    start = perf_counter()
    for name in names:
        board = read(out/(name+'.json'))
        direct = read(out/(name+'.cold'))
        if 'R' in direct:
            board.update(R=direct['R'],L=direct['L'])
        for row in direct['rows']:
            measured = check(board,row,resolution)
            ref = dict(row,conduction_W=row['loss_W']-row['edge_W']-row.get('ac_increment_W',0))
            diff = {k:abs(v-ref[k]) for k,v in measured.items()}
            require(all(np.isfinite(x) for x in diff.values()),'nonfinite SPICE comparison')
            results.append(dict(name=name,vin=row['vin'],stress=row['stress'],mode=row['mode'],
                                measured=measured,delta=diff))
    report = dict(resolution=resolution,seconds=perf_counter()-start,rows=results,
                  max_abs={k:max(r['delta'][k] for r in results) for k in results[0]['delta']})
    print(out.name,len(results),report['max_abs'],flush=True)
    save(out/f'spice-{resolution}.json',report)


if __name__=='__main__':
    compare(Path(sys.argv[1]),sys.argv[3:],int(sys.argv[2]))
