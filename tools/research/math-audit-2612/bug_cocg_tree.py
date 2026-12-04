# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""COCG on a loop-free (tree) network: step length a = rz/pq is 0/0; the solve can return converged with a wrong Z.
Exact answer for a series chain: Z = sum R + jw 1^T (L + Lc) 1 (KCL fixes every branch current to 1 A)."""
import numpy as np, warnings, sys
from haslam.em import solve as S
from haslam.em.mesh import Layer, Mesh, Network
INF=float("inf")
bad=tot=0
for pitch in (0.125,0.25,0.1):
  for w in (0.08,0.1,0.127,0.15,0.2,0.25):
    for L in (5,10,20):
      for f in (1e6,1e8):
        m=Mesh.over(0,0,L,1,pitch,[Layer("F",0,0.035,1)])
        m.paint_line(0,"A",[(0.3,0.5),(L-0.3,0.5)],w)
        ja,ia=m.cell(0.3,0.5); jb,ib=m.cell(L-0.3,0.5)
        m.terminals["a"]=[(0,ja,ia)]; m.terminals["b"]=[(0,jb,ib)]; m.port("p","a","b")
        net=Network(m); op=S.Operator(net)
        one=np.ones(net.n_br,complex)
        Zex=net.R.sum()+1j*2*np.pi*f*(one@(op.L_apply(one)+net.Lc_apply(one))).real
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            out,info=S.potentials(m,{"a":1.0,"b":-1.0},f,net=net,op=op)   # production default TOL=1e-5
        Z=out["a"]-out["b"]; tot+=1
        err=abs(Z-Zex)/abs(Zex)
        if not err<1e-3:
            bad+=1; print(f"pitch {pitch} w {w} L {L} f {f:g}: Z={Z:.4g} exact={Zex:.4g} relerr={err:.3g} iters={info['iters']} converged={info['converged']}")
print("wrong",bad,"of",tot)
