# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Rebuild the external multiport as explicit ngspice passives and a VCCS."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import numpy as np
from package15b import network,parts,require
from noise16i import transfer,RETURN,VICTIMS


def verify(m,f,fs):
    names,C,rl = f
    receivers = [n for n in VICTIMS if n in names]
    drivers = [n for n in ('SW','LX') if n in names]+['OUT','REF']
    p = parts(m)
    def value(k):
        return p[k]['value']
    def node(n):
        return n if n in receivers+drivers[:len(drivers)-2] else '0'
    deck = ['External control','Gamp 0 COMP REF FB '+str(network(m)['gm']),
            'R1 OUT tFB '+value('R1'),'R2 FB 0 '+value('R2'),
            'R3 tCOMP tCZ '+value('R3'),'C3 CZ 0 '+value('C3'),'C4 COMP 0 '+value('C4')]
    for n in receivers:
        r,l = rl[n]
        deck.extend([f'R{n} {n} l{n} {max(r,1e-10)}',f'L{n} l{n} t{n} {max(l,1e-18)}'])
        if n in RETURN:
            cap = value(dict(VCC='C2',BOOT='C7',BST1='C7',BST2='C8')[n])
            deck.append(f'C{n} t{n} {node(RETURN[n])} {cap}')
    for i,a in enumerate(names):
        for j,b in enumerate(names[:i]):
            if node(a)!=node(b) and C[i,j]<0:
                deck.append(f'C{i}x{j} {node(a)} {node(b)} {-C[i,j]}')
    deck += [f'V{x} {x} 0 DC 0 AC 0' for x in drivers]
    deck += ['.control','set numdgt=15','set wr_singlescale']
    frequencies = [network(m)['target_Hz'],fs,9*fs]
    for j,x in enumerate(drivers):
        deck.append(f'alter V{x} acmag=1')
        for k,hz in enumerate(frequencies):
            deck.extend([f'ac lin 1 {hz} {hz}',f'wrdata r{j}_{k} '+' '.join(f'v({n})' for n in receivers)])
        deck.append(f'alter V{x} acmag=0')
    deck.extend(['quit','.endc','.end'])
    expected,_ = transfer(m,f,2j*np.pi*np.array(frequencies))
    actual = np.empty_like(expected)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'network.cir').write_text('\n'.join(deck)+'\n')
        run = subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','network.cir'],cwd=tmp,
                             capture_output=True,timeout=90)
        require(run.returncode==0 and b'Error' not in run.stderr,str(run.stderr[-300:]))
        for j,x in enumerate(drivers):
            for k,hz in enumerate(frequencies):
                data = np.loadtxt(folder/f'r{j}_{k}')
                require(np.isclose(data[0],hz),'wrong frequency')
                actual[k,:,j] = data[1::2]+1j*data[2::2]
    require(np.isfinite(actual).all(),'invalid transfer')
    gain = lambda v:v[:,1,:-2]/v[:,1,-1,None]
    return dict(entries=actual.size,transfer_error=float(abs(actual-expected).max()),
                referred_error=float(abs(gain(actual)-gain(expected)).max()))
