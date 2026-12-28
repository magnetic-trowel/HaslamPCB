# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional parallel bypass model at named capacitor contacts.

Each port is the complete loop if one capacitor carried the unit step.
Their superposition carries a total unit step. Include the common supply
and return metal once, with all self and mutual terms. Added eddy modes
are divergence free, so they never inject terminal current.
"""
import math

import numpy as np
from scipy import sparse

from . import eddy


MODEL = ("Prescribed total pulse and explicit parallel capacitor models. Common sheet, barrel and "
         "mutual fields between the named ports. Ideal pad contacts and DC barrel impedance. "
         "No chip or package model beyond branch impedances. Finite band, no extrapolation. "
         "Check model range, bias, temperature and the participation of other branches.")


def _finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def validate(node):
    b = node["bank"]
    names = [node["drive"], *node.get("alternate_drives", ())]
    if (not isinstance(b, dict) or set(b)!={"source","assumptions","branches","max_Hz"}
            or not isinstance(b["source"], str) or not b["source"].strip()
            or not isinstance(b["assumptions"], list)
            or not all(isinstance(s,str) and s.strip() for s in b["assumptions"])):
        raise ValueError("bank needs source, assumptions, branches by loop and a common max_Hz")
    if (len(names)<2 or not isinstance(b["branches"],dict) or set(b["branches"])!=set(names)):
        raise ValueError("supply exactly one bank branch per named drive including alternates")
    if not _finite(b["max_Hz"]) or b["max_Hz"] < max(c["frequency_Hz"] for c in node["corners"]):
        raise ValueError("bank max_Hz must cover all carriers")
    for name, part in b["branches"].items():
        if not isinstance(part, dict):
            raise ValueError("bank branches need series parameters or impedance samples")
        if (set(part)=={"C_F","ESR_ohm","ESL_H"} and all(_finite(x) and x>=0 for x in part.values())
                and part["C_F"]>0):
            continue
        if set(part)=={"Z_ohm"}:
            table = part["Z_ohm"]
            if (isinstance(table,list) and len(table)>=2
                    and all(isinstance(row,list) and len(row)==3 and all(map(_finite,row))
                            and row[0]>0 and row[1]>=0 for row in table)
                    and all(a[0]<c[0] for a,c in zip(table,table[1:]))
                    and table[0][0]<=min(c["frequency_Hz"] for c in node["corners"])
                    and table[-1][0]>=b["max_Hz"]):
                continue
        raise ValueError("check positive C_F, nonnegative ESR_ohm and ESL_H, or ordered, passive "
                         "Z_ohm rows [Hz, real, imaginary] over the declared band on "+name)


def impedance(part, hz):
    if "Z_ohm" in part:
        f, r, x = np.asarray(part["Z_ohm"],float).T
        if np.min(hz)<f[0] or np.max(hz)>f[-1]:
            raise ValueError("capacitor impedance does not cover the requested band")
        u, v = np.log(hz), np.log(f)
        return np.interp(u,v,r)+1j*np.interp(u,v,x)
    s = 2j*np.pi*hz
    return part["ESR_ohm"] + s*part["ESL_H"] + 1/(s*part["C_F"])


def _ports(snapshot, rows):
    """Require a single changed closing element with both of its contacts."""
    paths = [[(leg["net"],leg["source"],leg["sink"]) for leg in row["drive"]["legs"]]
             for row in rows]
    nets = [p[0] for p in paths[0]]
    if (len(nets)<2 or len(nets)!=len(set(nets)) or
            any([p[0] for p in path]!=nets for path in paths[1:])):
        raise ValueError("bank drives must use the same distinct ordered rails")
    ends = [(i,side) for i in range(len(nets)) for side in (1,2)
            if len({p[i][side] for p in paths})>1]
    if len(ends)!=2 or not any(
            {(i,2),((i+1)%len(nets),1)}==set(ends) for i in range(len(nets))):
        raise ValueError("bank drives may only substitute both pins of one bypass")
    refs = []
    owners = {}
    for part in snapshot.board.footprints:
        for pad in part.pads:
            owners.setdefault(f"{part.ref}.{pad.number}",[]).append(part)
    for path in paths:
        keys = [path[i][side] for i,side in ends]
        a,b = [owners.get(k,()) for k in keys]
        if (len(a)!=1 or len(b)!=1 or a[0] is not b[0] or a[0].ref in refs or keys[0]==keys[1]
                or len([p for p in a[0].pads if p.number])!=2 or "dnp" in a[0].attrs):
            raise ValueError("each bypass must name a different populated two-terminal component")
        refs.append(a[0].ref)
    # Do not silently substitute a different return face on common pins.
    layers = {}
    for row in rows:
        for pin,layer in row.get("contact_layers",{}).items():
            if layers.setdefault(pin,layer)!=layer:
                raise ValueError("inconsistent contact layers across bank drives")
    return paths,refs


def _shared(snapshot, paths, pitch, idle):
    """Assemble net blocks in identical conductor coordinates for every port."""
    cols = [[] for _ in paths]
    assemblies,parts,ranges,moments = [],[],[],[]
    size = 0
    for index in range(len(paths[0])+len(idle)):
        driven = index<len(paths[0])
        solutions = {}
        for k,path in enumerate(paths):
            if driven:
                net,source,sink = path[index]
                amps = {source:1.,sink:-1.}
            else:
                net,amps = idle[index-len(path)]
                source = next(p for p,a in amps.items() if a)
            key = tuple(sorted(amps.items()))
            if key not in solutions:
                r = snapshot.solve(net,amps,pitch=pitch,_closed=True,_projection=True)
                if "error" in r:
                    raise ValueError("bank mesh unavailable on "+net+": "+str(r["error"]))
                proj = r["projection"]
                form = eddy._leg(source,proj,size)
                mat,live,xyz,vectors,columns,unit,end = form
                if not solutions:
                    assemblies.append((source,proj))
                    parts.append(form[:5])
                    reference = r["mesh_sha256"]
                    start = size
                    for block in proj[1][2]:
                        stop = start+2*len(block[0])
                        if stop>start:
                            ranges.append((net,block[5],slice(start,stop)))
                        start = stop
                    if start<end:
                        ranges.append((net,None,slice(start,end)))
                elif (reference!=r["mesh_sha256"] or end!=size+len(parts[-1][1])
                      or not all(np.array_equal(a,b) for a,b in zip(parts[-1][1:],form[1:5],strict=True))):
                    raise ValueError("bypass ports occupy different conductor meshes")
                if driven:
                    if not math.isclose(float(unit @ unit),r["power"],rel_tol=1e-7,abs_tol=1e-14):
                        raise ValueError("inconsistent bank transport energy")
                    moments.append(r["moments"].real)
                solutions[key] = unit if driven else np.zeros_like(unit)
            cols[k].append(solutions[key])
        size += len(parts[-1][1])
    mats,used,points,vectors,columns = zip(*parts)
    transport = np.column_stack([np.concatenate(c) for c in cols])
    live,indices = np.concatenate(used),np.concatenate(columns)
    keep = live[indices]
    geometry = np.vstack(points)[keep],np.vstack(vectors)[keep],indices[keep],size,np.vstack(moments)
    kernel,b,_,h = eddy._aggregate(*geometry,pitch,960)
    return (sparse.block_diag(mats,format="csr"),live,b,kernel,transport,
            eddy._near(assemblies,h),ranges,h,geometry,assemblies)


def _project(s,live,b,kernel,d,local,ranges,h,geometry,assemblies, *, order=12, refine=False):
    """Galerkin projection of sheet, via and field energies. Units Ω and nH."""
    ports = d.shape[1]
    fields = [kernel @ (b @ q).reshape(-1,3) for q in d.T]
    initial = [b.T @ field.ravel()+local*q for field,q in zip(fields,d.T,strict=True)]
    # The mode budget bounds the tall basis on large boards. Reject an
    # incomplete first block rather than dropping any capacitor ports.
    if ports>48:
        raise ValueError("too many ports for the reduced bank basis")
    steps = min(order,48//ports)
    residual,u,_,_ = eddy._circulations(s,live,b,kernel,initial,local,steps)
    if any(np.linalg.norm(u.T @ x)>1.e-6*np.linalg.norm(x) for x in d.T):
        raise ValueError("bank circulation/transport overlap")
    modes = u.shape[1]
    # The economical Krylov grid is enough to generate divergence-free
    # trial functions. A small relative magnetic error can produce a large
    # error in complex current near a parallel resonance. Price *all* their
    # mutual terms again on a finer grid, with the same source/test weights.
    basis = np.column_stack((d,u))
    scale,limit = (3,6144) if refine else (2,3456)
    centers,radius2,deposit,_,step = eddy._deposit(*geometry,h/scale,limit)
    if not step<h or len(centers)<=len(kernel):
        raise ValueError("unresolved magnetic quadrature for bank")
    j = (deposit @ basis).reshape(len(centers),3,-1)
    L = eddy._projected_energy(centers,radius2,j)
    L += (basis.T*eddy._near(assemblies,step)) @ basis
    L = .5*(L+L.T)
    eig = np.linalg.eigvalsh(L)
    if not np.isfinite(eig).all() or eig[-1]<=0 or eig[0] < -1e-11*eig[-1]:
        raise ValueError("non-passive bank inductance")
    loss = {}
    for net,layer,sl in ranges:
        w = basis[sl]
        q = w.T @ w
        if (net,layer) in loss:
            q += loss[net,layer]
        loss[net,layer] = q
    return dict(L=L,R=loss,ports=ports,
                mesh=dict(ports=ports,modes=modes,steps=steps,kcl_residual=residual,
                          basis_patches=len(kernel),basis_patch_mm=h,
                          patches=len(centers),patch_mm=step))


def _solve(R,L,zcap,hz,factors):
    """Unit terminal phasors. Equal port voltage and sum of branch currents = 1.

    Keep the induced current variables in the same system. R is indexed by
    copper layer (None for barrel). Each matrix includes cross terms between
    different port paths, their eddy currents and the shared return.
    """
    m,p = len(L),zcap.shape[1]
    result = np.empty((len(hz),m),complex)
    voltage = np.empty(len(hz),complex)
    error = 0.
    for first in range(0,len(hz),64):
        segment = slice(first,first+64)
        f = hz[segment]
        Z = np.zeros((len(f),m+1,m+1),complex)
        Z[:,:m,:m] = 2e-9j*np.pi*f[:,None,None]*L
        for name,form in R.items():
            if name is None:
                Z[:,:m,:m] += form
            else:
                Z[:,:m,:m] += factors[name][segment,None,None]*form
        idx = np.arange(p)
        Z[:,idx,idx] += zcap[segment]
        Z[:,:p,m] = -1
        Z[:,m,:p] = 1
        b = np.zeros((len(f),m+1,1))
        b[:,m,0] = 1.
        x = np.linalg.solve(Z,b)
        scale = np.abs(Z) @ np.abs(x)+b
        norm = np.max(np.abs(Z @ x - b)/np.maximum(scale,np.finfo(float).tiny))
        if not norm < 1.e-8 or not np.isfinite(x).all():
            raise ValueError("unresolved bypass network")
        error = max(error,float(norm))
        result[segment] = x[:,:m,0]
        voltage[segment] = x[:,m,0]
    return result,voltage,error


def _price(network,bank,refs,names,corner,thickness, *, inspect_harmonics=()):
    """Sum only covered harmonics, with signed phasors and positive power checks."""
    from .switching import spectrum
    args = [corner[k] for k in ("frequency_Hz","duty","rise_s","fall_s")]
    f = args[0]
    variance,_,weights,_ = spectrum(*args,0.)
    hz = f*np.arange(1,len(weights)+1,dtype=float)
    count = int(np.searchsorted(hz,bank["max_Hz"],side="right"))
    if not count:
        raise ValueError("bank does not cover fundamental")
    hz = hz[:count]
    energy = weights[:count]*corner["current_A"]**2
    zm = np.column_stack([impedance(bank["branches"][name],hz) for name in names])
    grouped,factors = {},{}
    for (_,layer),form in network["R"].items():
        grouped[layer] = grouped.get(layer,0.)+form
        if layer is not None and layer not in factors:
            factors[layer] = spectrum(*args,thickness[layer])[3][:count]
    x,v,residual = _solve(grouped,network["L"],zm,hz,factors)
    i = x[:,:len(names)]
    balance = np.max(np.abs(i.sum(axis=1)-1.))
    cap = (i.real**2+i.imag**2)*zm.real
    losses = {}
    for (net,layer),form in network["R"].items():
        power = np.sum((x @ form)*x.conj(),axis=1).real
        if layer is not None:
            power *= factors[layer].real
        losses[net] = losses.get(net,0.)+power
    copper = sum(losses.values())
    total = copper+cap.sum(axis=1)
    discrepancy = np.max(np.abs(v.real-total)/np.maximum(1.e-15,total))
    if not (balance<1e-8 and discrepancy<1e-7 and np.all(total>0)
            and all(np.all(w>=-1e-12*total) for w in losses.values())):
        raise ValueError("bypass port current or real power does not close")
    by_net = {net:float(energy @ value) for net,value in losses.items()}
    branches,probes = {},[]
    for index,(label,ref) in enumerate(zip(names,refs,strict=True)):
        current = i[:,index]
        peak = int(np.argmax(np.abs(current)))
        branches[label] = dict(part=ref,ac_rms_A=math.sqrt(float(energy @ abs(current)**2)),
                               ESR_W=float(energy @ cap[:,index]),
                               peak_transfer=float(abs(current[peak])),peak_harmonic=peak+1)
    peaks = {v["peak_harmonic"] for v in branches.values()}
    for n in sorted({1,3,5,*peaks,*inspect_harmonics}):
        if 1<=n<=count:
            probes.append(dict(n=n,frequency_Hz=float(hz[n-1]),copper_ohm=float(copper[n-1]),
                               current_A2=float(energy[n-1]),
                               branch_A_per_A={label:[float(a.real),float(a.imag)]
                                               for label,a in zip(names,i[n-1],strict=True)}))
    correlation = (i.T.conj() @ (energy[:,None]*i)).real
    return dict(harmonics=count,through_Hz=float(hz[-1]),current_covariance_A2=correlation.tolist(),
                omitted_variance_fraction=max(0.,1.-float(weights[:count].sum())/variance),
                copper_W=float(energy @ copper),by_net_W=by_net,ESR_W=float(energy @ cap.sum(axis=1)),
                branches=branches,probes=probes,kcl_error=float(balance),solve_error=residual,
                power_relative_error=float(discrepancy))


def analyze(snapshot, node, loop, other, passive, *, refine=False, inspect_harmonics=()):
    labels = [node["drive"],*node["alternate_drives"]]
    rows = [loop,*(other[k] for k in labels[1:])]
    paths,refs = _ports(snapshot,rows)
    idle = loop["drive"]["ac"]["passive_nets"]
    if not set(idle)<=passive.keys():
        raise ValueError("missing passive sheets in bank solve")
    if len(labels)>48:
        raise ValueError("too many ports for the reduced bank basis")
    network = _project(*_shared(snapshot,paths,loop["pitch_mm"],[(k,passive[k]) for k in idle]),
                       refine=refine)
    return dict(model=MODEL,mesh=network["mesh"],
                ports={p[0]:[list(q[i][1:]) for q in paths] for i,p in enumerate(paths[0])},corners={
        c["name"]:_price(network,node["bank"],refs,labels,c,snapshot.thickness,
                         inspect_harmonics=inspect_harmonics)
        for c in node["corners"]})


def _drives(pairs,covariance):
    """Real RMS test currents reproducing all quadratic sheet loss cross terms.

    Form terminal covariance before taking a square root. Common conductors
    consequently see the sum of the complex currents before squaring.
    """
    pins = sorted({pin for pair in pairs for pin in pair})
    incidence = np.array([[int(pin==a)-int(pin==b) for a,b in pairs] for pin in pins],float)
    gram = incidence @ np.asarray(covariance) @ incidence.T
    if not np.isfinite(gram).all():
        raise ValueError("unresolved branch current covariance")
    val,vec = np.linalg.eigh(.5*(gram+gram.T))
    tol = len(pins)*np.finfo(float).eps*max(abs(val))
    if not val[-1]>0. or val[0]<-8*tol:
        raise ValueError("bank terminal covariance is not positive semidefinite")
    out = []
    for j in reversed(np.flatnonzero(val>tol)):
        amps = vec[:,j]*np.sqrt(val[j])
        # Project numerical roundoff out of the null common-mode vector.
        amps -= amps.mean()
        amps *= math.copysign(1.,amps[np.argmax(abs(amps))])
        out.append({pin:float(a) for pin,a in zip(pins,amps,strict=True) if a})
    return out


def pricing(row):
    """Inputs for geometry planning. Never mutate any prescribed-case result."""
    pulse = row["corners"][row["operating"]]
    if "bank" not in row:
        return pulse
    bank = row["bank"]
    shared = bank["corners"][row["operating"]]
    nets = dict(shared["by_net_W"])
    legs = []
    for leg in pulse["legs"]:
        name = leg["net"]
        patterns = _drives(bank["ports"][name],shared["current_covariance_A2"])
        legs.append(dict(leg,ac_W=nets.pop(name),drive_patterns_A=patterns))
    return dict(pulse,legs=legs,induced_W=nets,pulse_W=shared["copper_W"],through_Hz=shared["through_Hz"])


def transport(snapshot,leg,pulse,pitch,*,sections=False):
    """Solve RMS drives separately, retaining the original net's AC power."""
    amps = pulse["rms_ac_A"]
    cases = leg.get("drive_patterns_A") or [{leg["source"]:amps,leg["sink"]:-amps}]
    rows = [snapshot.solve(leg["net"],case,pitch=pitch,sections=sections) for case in cases]
    if any("error" in r for r in rows) or not sum(r["loss_W"] for r in rows):
        raise ValueError("unresolved pulse sheet on "+leg["net"])
    return sorted(rows,key=lambda r:-r["loss_W"])


def states(primary):
    return (primary,*primary.get("additional_states",()))
