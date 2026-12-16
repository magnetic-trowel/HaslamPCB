# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ngspice stamps for all eight jointly coupled paths."""
import numpy as np
from spice3 import simulate
from spice_banks5 import netlist
from diffusion import Spectrum


def circuit(b,x,m,step):
    # Reuse the component-only deck, then replace its two strip paths.
    # Integrate the incremental L curve independently for the SPICE IC.
    grid = b.saturation[:,0]
    u = np.r_[grid[grid<x[7]],x[7]]
    phi = np.trapezoid(np.interp(u,grid,b.saturation[:,1]),u)
    n = sum(len(p.rc)+len(p.rl) for p in b.networks[0].parts)
    init = np.r_[x[0]+sum(x[2:5]),x[8],x[:2],x[13:15],phi,x[11],x[15:17],
                 x[9:11],x[2:4],x[17:17+n],x[12],x[5],x[17+n:-1-len(m.tau)],x[-1]]
    dummy = Spectrum(None,None,np.empty(0),np.empty((0,2)),m.band)
    net = netlist(b,init,dummy,step)
    parts = [p for bank in b.networks for p in bank.parts]
    names = ['Lb','Lv','Ld0x0','Ld0x1','Ld0x2','Ld1x0','Ld1x1','Lch']
    start = ['in','0','in','in','in','out','out','post']
    end = ['bus','probe','d0x0','d0x1','d0x2','d1x0','d1x1','out']
    l = m.L.diagonal().copy()
    l[2:7] += [p.L for p in parts]
    lines = []
    for line in net.splitlines():
        if line.split(' ')[0] in names+['Kpair','Bfeed','Bquiet','Rb','Rv']:
            continue
        lines.append(line.replace('Rw wind out','Rw wind post'))
    def drive(row):
        return [f"({v})*i({name})" for v,name in zip(row,names)]
    elements = []
    vectors = []
    for i,(tau,g,ic) in enumerate(zip(m.tau,m.g,x[-1-len(m.tau):-1],strict=True)):
        elements += [f"Be{i} 0 e{i} I="+"+".join(drive(g)),f"Re{i} e{i} 0 1",
                     f"Le{i} e{i} 0 {tau} ic={ic}"]
    for i,name in enumerate(names):
        elements.append(f"{name} {start[i]} z{i} {l[i]} ic={x[i]}")
        for j in range(i):
            elements.append(f"K{i}x{j} {name} {names[j]} {m.L[i,j]/np.sqrt(l[i]*l[j])}")
        terms = drive(m.R[i])+[f"({v})*v(e{k})" for k,v in enumerate(m.g[:,i])]
        elements.append(f"Bz{i} z{i} {end[i]} V="+"\n+ +".join(terms))
        vectors.append(f"v(z{i},{end[i]})")
    return '\n'.join(lines+['']).replace('.options','\n'.join(elements)+'\n.options').replace(
        'v(fp,bus) v(qp,quiet)',' '.join(vectors))


def reference(b,x,m,step=.05):
    w = simulate(circuit(b,x,m,step),b.period)
    t = w[0]
    def mean(y):
        return np.trapezoid(y,t,axis=-1)/(t[-1]-t[0])
    pos = 16
    currents,losses = [],[]
    for bank in b.networks:
        for p in bank.parts:
            currents.append(w[pos])
            loss = p.R*mean(w[pos]**2)
            pos += 1
            for _,r in p.rl+p.rc:
                loss += mean(w[pos]**2)/r
                pos += 1
            losses.append(loss)
    ports = np.array([w[3],w[4]/b.term,*currents,w[7]])
    copper = mean((ports*w[pos:]).sum(0))
    gate = (w[11]*(w[11]-w[9])+w[12]*(w[12]-w[10]))/b.rg
    loss = mean(b.vin*w[1]+gate-b.load*w[8])
    winding = b.winding*mean(w[7]**2)
    ic = loss-copper-winding-sum(losses)-b.rs*mean(w[1]**2)-mean(w[4]**2)/b.term
    return np.r_[loss,np.ptp(w[4]),copper,max(w[6]),np.ptp(w[8]),min(w[7]),max(w[7]),
                 np.sqrt(mean(ports[2:7]**2)),ic,winding,losses],t,np.array([*currents,w[8]])


def thermal_reference(job,row):
    """Independent DC analogy. 1 A per W, 1 V per K above ambient."""
    from haslam.em.thermal import K_FR4,K_FR4_IN,K_CU
    from spice3 import raw_simulation
    board = job.board
    mesh = board.m
    p = mesh.pitch*.001
    gap = (mesh.layers[0].z-mesh.layers[1].z-mesh.layers[1].t)*.001
    lines = ['Thermal verification','Vsweep sweep 0 0']
    def resistor(a,b,r):
        lines.append(f'R{len(lines)} {a} {b} {r}')
    def node(l,j,i):
        return 1+(l*mesh.ny+j)*mesh.nx+i
    for layer in (0,1):
        sheet = K_FR4_IN*gap/2+(mesh.lab[layer]>=0)*K_CU*mesh.layers[layer].t*.001
        for j in range(mesh.ny):
            for i in range(mesh.nx):
                k = node(layer,j,i)
                if i:
                    resistor(k,k-1,.5/sheet[j,i]+.5/sheet[j,i-1])
                if j:
                    resistor(k,k-mesh.nx,.5/sheet[j,i]+.5/sheet[j-1,i])
                resistor(k,0,1/(board.h*p*p))
                if not layer:
                    resistor(k,node(1,j,i),gap/(K_FR4*p*p))
                q = row['cell_W'][layer,j,i]
                if q:
                    lines.append(f'I{k} 0 {k} {q}')
    for v in mesh.vias:
        j,i = mesh.cell(v.x,v.y)
        area = np.pi*v.plating*(v.drill*.001+v.plating)
        resistor(node(0,j,i),node(1,j,i),gap/(K_CU*area))
    vectors = []
    for (pads,g,_),(ref,watts) in zip(board.junctions,row['parts_W'].items(),strict=True):
        for cell in pads:
            resistor(ref,node(*cell),len(pads)/g)
        lines.append(f'I{ref} 0 {ref} {watts}')
        vectors.append(f'v({ref})')
    lines += ['.control','set wr_singlescale','set numdgt=15','dc Vsweep 0 1 1',
              'wrdata result.dat '+' '.join(vectors),'quit','.endc','.end','']
    return raw_simulation('\n'.join(lines))[1:,0]
