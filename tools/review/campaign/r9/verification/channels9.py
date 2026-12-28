# SPDX-License-Identifier: GPL-3.0-or-later
"""Full-board copper loss split by net, sheet, barrel and terminal treatment."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import math
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.spatial import cKDTree

import cold8
import matrix9
import measure9 as m
import spectrum9
import verify
from haslam.em.mesh import MM
from haslam.excite.circuit import lump_into


ORDERS = (1,3,5,9,20,50)


def labels(net):
    """Copper labels before terminal contraction, never assigned to lumped parts."""
    mesh = net.m
    by_branch = np.full(net.off["l"],-1,dtype=int)
    for direction,filaments in net.fil.items():
        i = net.off[direction]
        layer = net.layer_of_sub[filaments["s"]]
        by_branch[i:i+len(layer)] = mesh.lab[layer,filaments["j"],filaments["i"]]
    by_location = {(v.x*MM,v.y*MM):v.net for v in mesh.vias}
    for i,via in enumerate(net.vseg):
        by_branch[net.off["v"]+i] = by_location[via[2],via[3]]
    if np.any(by_branch < 0):
        raise ArithmeticError("unassigned conductor branch")
    return by_branch


def nearby(mesh, driven):
    """Min center-to-center distance from an idle cell to the driven nets."""
    locations = np.array(np.nonzero(mesh.lab>=0)).T
    tags = mesh.lab[tuple(locations.T)]
    coords = locations.astype(float)
    coords[:,0] = np.asarray([l.z+l.t/2 for l in mesh.layers])[locations[:,0]]
    coords[:,1:] *= mesh.pitch
    tree = cKDTree(coords[np.isin(tags,[mesh.nets.index(n) for n in driven])])
    return {n:float(np.min(tree.query(coords[tags==i])[0]))
            for i,n in enumerate(mesh.nets) if n not in driven and (tags==i).any()}


def split(joule, net, tag, driven):
    stop = net.off["v"]
    nets = net.m.nets
    sheet = np.bincount(tag[:stop],weights=joule[:stop],minlength=len(nets))
    vias = np.bincount(tag[stop:],weights=joule[stop:net.off["l"]],minlength=len(nets))
    quantities = {n:dict(sheet_W=float(sheet[i]),via_W=float(vias[i]),total_W=float(sheet[i]+vias[i]))
                  for i,n in enumerate(nets) if sheet[i]+vias[i]>0}
    idle = {n:q["total_W"] for n,q in quantities.items() if n not in driven}
    return dict(driven_sheet_W=math.fsum(quantities[n]["sheet_W"] for n in driven),
                driven_via_W=math.fsum(quantities[n]["via_W"] for n in driven),
                idle_sheet_W=math.fsum(quantities[n]["sheet_W"] for n in idle),
                idle_via_W=math.fsum(quantities[n]["via_W"] for n in idle),
                idle_net=max(idle,key=idle.get) if idle else None, by_net=quantities)


def ports(bm, cfg, b, mode, source, facts, freqs):
    drive, = cfg["drives"].values()
    prescribed = defaultdict(float)
    for n, plus, minus in drive:
        prescribed[plus] += 1.
        prescribed[minus] -= 1.
    active_nets = set(cfg["loads"]) | {n for n,_,_ in drive}
    terminals = set(prescribed)
    if mode in ("active","all","coupled"):
        terminals |= {t for t,pads in bm.pads.items() if pads and pads[0][2].net and
                      (mode != "active" or pads[0][2].net in active_nets)}
    patterns = {f:dict(prescribed) for f in freqs}
    if mode=="coupled":
        brief = m.B.build(b,facts=facts,inverting=True)
        brief,intent = m.evaluate.S.resolved_legs(brief,deepcopy(facts))
        bd = m.evaluate.M.build(b,brief)
        cells = m.evaluate.S.add_all(bd,brief,intent=intent)
        s, = [x for x in cells if x.name==source]
        for f in freqs:
            raw = bd.circuit.solve(f,[s])[s.name]["Ja"]
            patterns[f] = {k:v for k,v in raw.items() if abs(v)>1e-12}
            terminals |= set(patterns[f])
        terminals |= {p for elem in bd.circuit.elems if elem.pa and elem.pb for p in (elem.pa,elem.pb)}
    for t in sorted(terminals):
        if mode=="point":
            layer,_,pad = bm.pads[t][0]
            xy = bm.transform.pad_xy(bm.fp_of[t],pad)
            bm.m.terminal(t,bm.li[layer],xy=xy,net=pad.net)
        else:
            bm.pad(t)
    if mode=="coupled":
        lump_into(bd.circuit,bm.pad,lambda a,b,zf,nm:bm.m.part(a,b,name=nm,zf=zf))
    return patterns


def solve(folder,pitch,mode,nsub,*,skin=True,orders=ORDERS):
    tic = perf_counter()
    path = folder/"native"/"board.kicad_pcb"
    e = cold8.read(folder/"evidence.json")
    sha = verify.sha(path)
    if sha!=e["native"]["refilled_sha256"]:
        raise ValueError("unsealed geometry")
    cfg = e["config"]
    b,fills = m.read_board(path)
    b, changes = m.model_board(b,cfg)
    b.stackup,_,_ = m.evaluate.assume_stackup(b)
    sw, = cfg["drives"]
    driven = {n for n,_,_ in cfg["drives"][sw]}
    c = cfg["points"]["nominal"][sw]
    freqs = [k*c["frequency_Hz"] for k in orders]
    source = "cell:"+e["recognition"][sw]["id"]
    facts = e["full"][e["conditions"]["nominal"]]["facts"]
    bm = m.BoardMesh(str(path),m.evaluate.board_window(b),pitch,nsub=nsub,b=b,fills=fills)
    if any(bm.topology.get(k) for k in ("joins","unresolved","not_bridged")):
        raise ArithmeticError("unresolved field topology")
    patterns = ports(bm,cfg,b,mode,source,facts,freqs)
    mesh = bm.m
    net = m.ES.Network(mesh)
    tag = labels(net)
    op = m.ES.Operator(net)
    result = dict(mode=mode, board=sha, pitch=mesh.pitch, nsub=nsub, copper_terms=sorted(mesh.terminals),
                  model_inputs=changes, orders=orders, skin=skin, driven=sorted(driven), harmonics=[],
                  idle_distances_mm=nearby(mesh,driven), topology=bm.topology)
    for f in freqs:
        inj = dict(patterns[f])
        # The circuit source includes a small numerical shunt admittance.
        # Apply the backend's island-wise largest-terminal correction only
        # within the requested linear solve tolerance. Record every change.
        islands = defaultdict(list)
        for pad in inj:
            islands[int(net.comp[net.term_node[pad]])].append(pad)
        corrections = {}
        tol = 1e-8
        for group in islands.values():
            residual = sum(inj[k] for k in group)
            if abs(residual)>tol*max(abs(v) for v in inj.values()):
                raise ArithmeticError(f"unbalanced current pattern at {f:g} Hz")
            chosen = max(group,key=lambda k:abs(inj[k]))
            corrections[chosen] = [residual.real,residual.imag]
            inj[chosen] -= residual
        base = net.R
        try:
            if skin:
                net.R = m.hotloop._skin_R(net,f,nsub)
            ratio = net.R[:net.off["v"]]/base[:net.off["v"]]
            (v,info), = m.ES.potentials_many(mesh,[inj],f,net=net,op=op,light=True,tol=tol,leak=1e-12)
        finally:
            net.R = base
        if info["unbalanced"] or not info["converged"]:
            raise ArithmeticError(f"unbalanced or unconverged drive at {f:g} Hz")
        joule = np.real(info["sys"].zdiag)*np.abs(info["I"])**2
        supplied = math.fsum((v[t]*np.conj(i)).real for t,i in inj.items())
        passive = float(joule[net.off["l"]:].sum())
        copper = float(joule[:net.off["l"]].sum())
        if not (m.positive(copper) and m.positive(float(supplied))):
            raise ArithmeticError("invalid source or copper dissipation")
        split_loss = split(joule,net,tag,driven)
        if not math.isclose(math.fsum(x["total_W"] for x in split_loss["by_net"].values()),
                            copper,rel_tol=1e-10):
            raise ArithmeticError("split copper does not sum to branch dissipation")
        parts = {}
        for k,(_,_,z) in enumerate(net.lump):
            i = net.off["l"]+k
            parts[z.name] = dict(abs_A=abs(info["I"][i]),loss_W=joule[i])
        result["harmonics"].append(dict(Hz=f,watts=copper,passive_W=passive,
            port_W=supplied,energy_relative=abs(supplied-copper-passive)/supplied,
            iterations=info["iters"], current_A={k:[v.real,v.imag] for k,v in inj.items()},
            skin_range=[float(ratio.min()),float(ratio.max())],
            balance_correction_A=corrections, branches=parts,**split_loss))
    if tuple(orders)==ORDERS:
        result["weights"] = spectrum9.distribution(c,result["harmonics"])
    result["seconds"] = perf_counter()-tic
    return verify.plain(result)


if __name__=="__main__":
    cli = matrix9.args(__doc__)
    cli.set_defaults(pitch_mm=(.15,))
    cli.add_argument("--mode",nargs="+",choices=("active","ports","point","all","coupled"),
                     default=("active","all","coupled"))
    cli.add_argument("--nsub",type=int,default=2)
    cli.add_argument("--orders",type=int,nargs="+",default=ORDERS)
    cli.add_argument("--no-correction",action="store_true")
    a = cli.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    failed = False
    for pitch in a.pitch_mm:
        for mode in a.mode:
            for row,folder,_ in matrix9.entries(a.index,a.cache,a.manifest,a.only,a.seed,a.arm):
                name = f'{row["board"]}-{row["seed"]}-{row["code"][:8]}-{pitch}-{a.nsub}-{mode}'
                if a.no_correction:
                    name += "-raw"
                if tuple(a.orders)!=ORDERS:
                    name += "-"+"-".join(map(str,a.orders))
                try:
                    z = solve(folder,pitch,mode,a.nsub,skin=not a.no_correction,orders=tuple(a.orders))
                except Exception as exc:
                    print(name,"error",repr(exc),flush=True)
                    failed = True
                    continue
                cold8._write(a.out/(name+".json"),z)
                print(name,[round(h["watts"]*1e3,3) for h in z["harmonics"]],
                      "pulse",round(z["weights"]["pulse_W"]*1e3,4) if z.get("weights") else None,
                      "skin", [round(h["skin_range"][1],5) for h in z["harmonics"]],
                      "max energy residual",max(h["energy_relative"] for h in z["harmonics"]),
                      "seconds",round(z["seconds"],2),flush=True)
    if failed:
        raise SystemExit("incomplete test, see error rows")
