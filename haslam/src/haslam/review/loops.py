# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Signed quasi-static loop screens from the board's solved current paths."""
import math

import numpy as np

from haslam.physics.loop_kernel import compress, mutual


def external_links(snapshot, request):
    """Identify closures a component cannot supply. Never silently reverse a leg.

    Zero residual only demonstrates closure of the *assumed* path. For
    example, a reversed return can create two crossing external links and
    cancel the entire magnetic moment. Use actual footprint membership so
    periods in references or pad names cannot change the interpretation.
    """
    declared = request.get("external_links", [])
    if not isinstance(declared, list) or any(
            not isinstance(p,list) or len(p)!=2 or not all(isinstance(t,str) and t for t in p)
            for p in declared):
        raise ValueError("external_links needs ordered [sink, next source] pairs")
    known = set(map(tuple,declared))
    if len(known)!=len(declared):
        raise ValueError("duplicate external link")
    owners = {(p.net, f"{f.ref}.{p.number}"):i for i,f in enumerate(snapshot.board.footprints)
              for p in f.pads}
    found, pending = set(), {}
    for path in ("drive","receiver"):
        if path not in request:
            continue
        legs = request[path]
        if not isinstance(legs,list) or not legs or any(
                not isinstance(leg,list) or len(leg)!=3 or not all(isinstance(s,str) and s for s in leg)
                for leg in legs):
            raise ValueError("expected ordered [net, source pad, sink pad] legs")
        for n,a,b in legs:
            if (n,a) not in owners or (n,b) not in owners:
                raise ValueError(f"missing terminal on {n} from {a} to {b}")
        for i,(n,a,b) in enumerate(legs):
            right,c,_ = legs[(i+1)%len(legs)]
            if owners[n,b]==owners[right,c]:
                continue
            found.add((b,c))
            if (b,c) in known:
                continue
            left,_,d = legs[i-1]
            if len(legs)>1 and owners[left,d]==owners[n,b] and owners[n,a]==owners[right,c]:
                raise ValueError(f"{path} assumes {d} to {a} and {b} to {c} between components. "
                                 f"Check leg direction on {n} and adjacent nets, or specify external_links.")
            pending.setdefault(path,[]).append([b,c])
    if known-found:
        raise ValueError("external_links names an unused or reversed connection")
    return pending


def _link(a, b, pitch):
    # Idealized component path. Subdivide before Neumann quadrature.
    n = max(1, math.ceil(math.dist(a, b)/pitch))
    if n > 100000:
        raise ValueError("component closure exceeds quadrature budget")
    step = (b-a)/n
    return np.c_[a+(np.arange(n)[:, None]+.5)*step, np.broadcast_to(step, (n, 3))]


def contact_sensitivity(snapshot, net, source, sink, pad_v, *, pitch=None):
    """Change in I²R per infinitesimal reassignment of a unit-current leg.

    A voltage difference is the adjoint for a change to either endpoint.
    An extra pad on the same net and package is a question about the
    package model. Coincidence of net names never authorizes a pin swap.
    """
    from collections import Counter
    multiplicity = Counter(key for key,_,_ in snapshot.pads[net])
    rows = []
    for footprint in snapshot.board.footprints:
        roles = {f"{footprint.ref}.{pad.number}":pad.pinfunction or None
                 for pad in footprint.pads if pad.net==net}
        contacts = set(roles)
        for selected,sign in ((source,1.),(sink,-1.)):
            if selected not in contacts:
                continue
            for pin in sorted(contacts-{source,sink}):
                row = dict(terminal=selected,other=pin,terminal_function=roles[selected],
                           other_function=roles[pin] if multiplicity[pin]==1 else None)
                if multiplicity[pin]!=1 or pin not in pad_v:
                    row["unavailable"] = "ambiguous or disconnected contact"
                else:
                    # At unit excitation dR = 2 dI^T V. Sign reverses
                    # when redirecting current OUT of a sheet.
                    row["dR_ohm_per_fraction"] = float(2*sign*(pad_v[pin]-pad_v[selected]).real)
                    if pitch is not None:
                        # Fixed linear sheet. The quadratic coefficient is
                        # positive dissipation under the difference drive.
                        # A negative initial derivative need not imply a
                        # benefit at a finite fraction or the other endpoint.
                        delta = snapshot.solve(net,{selected:1.,pin:-1.},pitch=pitch)
                        if "error" in delta:
                            row["quadratic_unavailable"] = delta["error"]
                        else:
                            row["pair_ohm"] = delta["loss_W"]
                rows.append(row)
    return rows


def bypass_sensitivity(snapshot, legs, rows, volts, pitch):
    """Move both contacts of one possible bypass together, on a fixed sheet.

    Only consider populated, uniquely identified, two-terminal C footprints.
    Treat each pair independently. The two sheets of each substitution are
    distinct because each loop leg has a different net. The voltage adjoint
    supplies the cross term. One resistance solve per contact supplies the
    exact quadratic term, including bends, vias and all parallel copper.
    """
    from collections import Counter, defaultdict
    from haslam.circuit.netlist import Netlist

    nl = Netlist.from_board(snapshot.board)
    counts = Counter(p.refdes for p in nl.parts.values())
    terminals = Counter((n,k) for n in volts for k,_,_ in snapshot.pads[n])
    banks = defaultdict(dict)
    for ref,p in sorted(nl.parts.items()):
        if p.prefix != "C" or "dnp" in p.attrs or counts[p.refdes]!=1:
            continue
        pins = p.active_pins()
        if len(pins)!=2 or pins[0].net==pins[1].net:
            continue
        pair = {pin.net:f"{ref}.{pin.number}" for pin in pins}
        if all(terminals[n,k]==1 for n,k in pair.items()):
            banks[frozenset(pair)][ref] = pair

    result = []
    for i,(net,_,stop) in enumerate(legs):
        j = (i+1)%len(legs)
        other,start,_ = legs[j]
        group = banks.get(frozenset((net,other)),{})
        if len(group)<2:
            continue
        chosen = next((ref for ref,pair in group.items() if pair[net]==stop and pair[other]==start),None)
        if not chosen:
            continue
        for ref,pair in group.items():
            if ref==chosen:
                continue
            candidate = [list(leg) for leg in legs]
            candidate[i][2],candidate[j][1] = pair[net],pair[other]
            record = dict(assumed=chosen,also=ref,drive=candidate)
            result.append(record)
            slope = curve = 0.
            for k,n,old,sign in ((i,net,stop,-1.),(j,other,start,1.)):
                new = pair[n]
                if new not in volts[n]:
                    record["unavailable"] = "unresolved contact on "+n
                    break
                delta = snapshot.solve(n,{old:1.,new:-1.},pitch=pitch)
                if "error" in delta or delta["mesh_sha256"]!=rows[k]["mesh_sha256"]:
                    record["unavailable"] = delta.get("error","different sheet mesh")
                    break
                slope += float(2*sign*(volts[n][new]-volts[n][old]).real)
                curve += delta["loss_W"]
            else:
                record.update(slope_ohm=slope,quadratic_ohm=curve)
    return result


def _loop(snapshot, legs, pitch, contact_layers=None, *, ac=False, passive=None, conductors=None, barrels=None):
    if not isinstance(legs, list) or not legs:
        raise ValueError("expected ordered [net, source pad, sink pad] legs")
    rows, voltages, contacts, parts = [], {}, [], []
    assemblies = []
    for leg in legs:
        if not (isinstance(leg, list) and len(leg) == 3 and all(isinstance(s, str) and s for s in leg)):
            raise ValueError("each leg needs a net and two named terminals")
        net, a, b = leg
        if net in voltages or a == b:
            raise ValueError("use distinct nets and two different terminals per leg")
        response = snapshot.solve(net, {a: 1., b: -1.}, pitch=pitch, _closed=True, _projection=ac)
        if "error" in response:
            raise ValueError(f"{net} {a} to {b} — {response['error']}")
        pins = {}
        for key, g, layers in snapshot.pads[net]:
            if key in (a, b):
                declared = (contact_layers or {}).get(key)
                if declared and declared not in layers:
                    raise ValueError(f"{key} has no copper on {declared}")
                if not declared and len(layers) != 1:
                    raise ValueError(f"{key} needs an explicit package contact layer")
                pins[key] = np.array([*g.centroid.coords[0], snapshot.z[declared or layers[0]]])
                # Use the actual terminal of the solved current moments. A
                # plated land can exist on faces absent from this net's mesh.
                # Two missing links can cancel in the closure residual while
                # halving the projected loop area.
                root = np.asarray(response["pad_origins_mm"][key])
                if not np.array_equal(pins[key],root):
                    start,end = (pins[key],root) if key==a else (root,pins[key])
                    parts.append(_link(start,end,pitch))
        contacts.append((pins[a], pins[b]))
        parts.append(response["moments"].real)
        if conductors is not None and "conductor_support" in response:
            conductors.append(response["moments"].real[response["conductor_support"]])
            if barrels is not None:
                barrels.extend(response.get("barrel_segments", ()))
        if ac:
            assemblies.append((a, response["projection"]))
        voltages[net] = response["pad_V"]
        rows.append(dict(net=net, source=a, sink=b, resistance_ohm=response["power"],
                         sheet_ohm=response["sheet_power"],
                         mesh_sha256=response["mesh_sha256"],sample_count=response["sample_count"],
                         nodes=response["nodes"], fills=sorted(snapshot.zones.get(net, ()))))
        if ac:
            alternatives = contact_sensitivity(snapshot,net,a,b,response["pad_V"],pitch=pitch)
            if alternatives:
                rows[-1]["same_package_contacts"] = alternatives
    for i, (_, stop) in enumerate(contacts):
        j = (i+1) % len(contacts)
        start = contacts[j][0]
        parts.append(_link(stop, start, pitch))
        rows[i]["assumed_link"] = dict(to=legs[j][1], from_mm=stop.tolist(), to_mm=start.tolist())
    m = np.vstack(parts)
    xyz, flow = m[:, :3], m[:, 3:]
    residual = float(np.linalg.norm(flow.sum(axis=0)))
    if not math.isfinite(residual) or residual > 1e-4:
        raise ValueError("current moments do not close")
    # Center the coordinates before forming the signed magnetic moment.
    vector = .5*np.cross(xyz-contacts[0][0], flow).sum(axis=0)
    info = dict(legs=rows, closure_residual_mm=residual, area_vector_mm2=vector.tolist())
    if ac:
        from .eddy import reduce_loop
        inventory = bypass_sensitivity(snapshot,legs,rows,voltages,pitch)
        if inventory:
            info["possible_bypasses"] = inventory
        idle = []
        for net,amps in sorted((passive or {}).items()):
            if net in voltages:
                continue
            # Reuse the declared contacts to identify the connected mesh.
            # No imposed AC current, load impedance or grounded terminal.
            row = snapshot.solve(net,amps,pitch=pitch,_closed=True,_projection=True)
            if "error" in row:
                raise ValueError(f"unresolved passive sheet on {net}: {row['error']}")
            idle.append(net)
            assemblies.append((next(k for k,v in amps.items() if v),row["projection"]))
        info["ac"] = reduce_loop(assemblies,m,pitch,passive=idle)
    return info, voltages, (xyz, flow)


def _magnetic(a, b, pitch, capture=None, reference=None):
    """Compute one signed transfer in its own copper-relative patch frame."""
    origin = np.minimum(a[0].min(axis=0), b[0].min(axis=0))
    first = compress(*a, pitch, origin)
    patches = [first, first if a is b else compress(*b, pitch, origin)]
    counts = [len(p[0]) for p in patches]
    radius = pitch*.45
    if math.prod(counts)>100_000_000:
        from .magnetic import solve, transfer
        if reference is not None:
            diff = transfer(reference,*patches,radius)
            if diff is not None:
                return diff[0],counts,diff[1]
        m, method = solve(*patches, radius)
        if capture is not None:
            capture.append((*patches,radius,m,method))
        return m, counts, method
    return mutual(*patches, radius).real, counts, {}


def _barrel_energy(segments):
    """Finite parallel barrel sections, including signed outgoing/return pairs.

    Entries contain x, y, top z, length and mean wall radius in mm,
    followed by signed unit-drive current. Use the same thin-wall
    geometric mean as physics.barrel, with no dense matrix or mesh pitch.
    """
    from haslam.physics.kernels import m_par

    def terms():
        for i, (x, y, z, length, radius, current) in enumerate(segments):
            if not (length > 0 and radius > 0 and all(
                    math.isfinite(v) for v in (x, y, z, length, radius, current))):
                raise ValueError("invalid barrel geometry or current")
            yield current**2 * m_par(length, length, 0., radius)
            for j in range(i):
                a, b, c, other_length, other_radius, other = segments[j]
                d = math.hypot(x-a, y-b)
                # Consecutive layer sections of one wall share a radius.
                if not d and radius != other_radius:
                    raise ValueError("ambiguous coincident barrel radii")
                yield 2*current*other*m_par(length, other_length, c-z, d or radius)

    return math.fsum(terms())


def _drive_copper(out, source, pitch, barrels=()):
    """Unit-current magnetic energy on the drive's actual copper only.

    This is a quasi-static partial inductance. The regularized Green
    function must have positive energy. Do not turn an invalid estimate
    into a zero or let it hide a usable resistance measurement.
    """
    if not source or len(source) != len(out["drive"]["legs"]):
        out["drive_copper_error"] = "missing conductor current support"
        return
    m = np.vstack(source)
    if not len(m) or not np.any(m[:, 3:]) or not np.isfinite(m).all():
        out["drive_copper_error"] = "no finite conductor current"
        return
    # Isotropic Neumann kernel. Sheet and vertical vectors are
    # orthogonal. A point barrel would have self energy proportional
    # to length squared divided by pitch and cannot converge.
    vertical = m[:, 5] != 0
    m = m[~vertical]
    try:
        if np.count_nonzero(vertical) != len(barrels):
            raise ValueError("missing finite barrel geometry")
        barrel = _barrel_energy(barrels) if barrels else 0.
        value, counts, method = 0., [0], {}
        if len(m) and np.any(m[:, 3:]):
            a = (m[:, :3], m[:, 3:])
            value, counts, method = _magnetic(a, a, pitch)
        value += barrel
        err = method.get("kernel_error_nH", 0.)
        if not (math.isfinite(value + err) and value > err >= 0.):
            raise ValueError("nonpositive or unresolved drive magnetic energy")
    except (ArithmeticError, ValueError) as exc:
        out["drive_copper_error"] = str(exc)
        return
    out["drive_copper_nH"] = value
    out["drive_barrel_nH"] = barrel
    out["drive_copper_patches"] = counts[0]
    if method:
        out["drive_copper_summation"] = method
    if err:
        out.setdefault("kernel_intervals", {})["drive_copper_nH"] = [value-err, value+err]


def _partial(out, source, receiver, pitch, reference=None):
    """Board filaments only. Exclude equipotential fan-in and assumed package links."""
    rows = []
    for leg in (source,receiver):
        if not leg:
            out["copper_partial_error"] = "missing sheet and barrel current support"
            return
        m = np.vstack(leg)
        if not len(m) or not np.any(m[:,3:]):
            out["copper_partial_error"] = "no resolved conductor current"
            return
        rows.append((m[:,:3],m[:,3:]))
    try:
        value, counts, method = _magnetic(*rows,pitch,None,reference)
        if not math.isfinite(value):
            raise ValueError("nonfinite partial inductance")
    except (ArithmeticError, ValueError) as exc:
        out["copper_partial_error"] = str(exc)
        return
    out["copper_partial_nH"] = value
    out["conductor_patches"] = counts
    if method:
        out["conductor_summation"] = method
    err = method.get("kernel_error_nH", 0.)
    if err:
        out.setdefault("kernel_intervals",{})["copper_partial_nH"] = [value-err,value+err]
    if value*out["mutual_nH"]<0:
        out["closure_sensitive"] = True


def _evaluate(snapshot, request, pitch, *, ac=False, passive=None):
    contacts = request.get("contact_layers",{})
    if not isinstance(contacts,dict) or not all(
            isinstance(k,str) and isinstance(v,str) and v in snapshot.z for k,v in contacts.items()):
        raise ValueError("contact_layers maps terminal names to their package contact copper layer")
    if contacts:
        known = {terminal for key in ("drive","receiver") for leg in request.get(key,[])
                 if isinstance(leg,list) for terminal in leg[1:] if isinstance(terminal,str)}
        if contacts.keys()-known:
            raise ValueError("contact_layers names an unused terminal")
    source, barrels = [], []
    drive, volts, a = _loop(snapshot, request["drive"], pitch, contacts,
                            ac=ac, passive=passive, conductors=source, barrels=barrels)
    out = dict(pitch_mm=pitch, drive=drive,
               drive_area_mm2=math.hypot(*drive["area_vector_mm2"]),
               drive_resistance_ohm=sum(r["resistance_ohm"] for r in drive["legs"]))
    if contacts:
        out["contact_layers"] = dict(contacts)
    _drive_copper(out, source, pitch, barrels)
    if "receiver" not in request:
        return out
    receiver = []
    sense, _, b = _loop(snapshot, request["receiver"], pitch, contacts, conductors=receiver)
    shared = {}
    for net, src, dst in request["receiver"]:
        if net in volts:
            v = volts[net]
            if src not in v or dst not in v:
                raise ValueError(f"unresolved shared path on {net}")
            shared[net] = float((v[src]-v[dst]).real)
    full = []
    m, counts, method = _magnetic(a,b,pitch,full)
    if method:
        out["summation"] = method
    radius = pitch*.45
    out.update(receiver=sense, receiver_area_mm2=math.hypot(*sense["area_vector_mm2"]),
               shared_by_net_ohm=shared, shared_ohm=math.fsum(shared.values()), mutual_nH=m,
               patches=counts, regularization_mm=radius)
    if "di_dt_A_per_s" in request:
        out["magnetic_V"] = m*1e-9*request["di_dt_A_per_s"]
    if "current_A" in request:
        out["shared_V"] = out["shared_ohm"]*request["current_A"]
    err = out.get("summation",{}).get("kernel_error_nH")
    if err:
        uncertainty = out.setdefault("kernel_intervals", {})
        uncertainty["mutual_nH"] = [m-err,m+err]
        if "magnetic_V" in out:
            uncertainty["magnetic_V"] = sorted(v*1e-9*request["di_dt_A_per_s"]
                                               for v in uncertainty["mutual_nH"])
    if len(source)==len(request["drive"]) and len(receiver)==len(request["receiver"]):
        _partial(out,source,receiver,pitch,*full)
    else:
        out["copper_partial_error"] = "missing conductor current support"
    if not all(math.isfinite(v) for v in out.values() if isinstance(v, float)):
        raise ValueError("nonfinite coupling")
    return out


def _one(snapshot, request, pitch, *, ac=False, passive=None):
    try:
        if not isinstance(request, dict) or "drive" not in request:
            raise ValueError("expected drive and optional receiver")
        if set(request)-{"drive", "receiver", "di_dt_A_per_s", "current_A", "contact_layers", "external_links"}:
            raise ValueError("unrecognized loop input")
        for k in ("di_dt_A_per_s", "current_A"):
            if k in request:
                if "receiver" not in request:
                    raise ValueError("specify receiver to predict coupling")
                if type(request[k]) not in (float, int) or not math.isfinite(request[k]):
                    raise ValueError(f"expected finite {k}")
        pending = external_links(snapshot,request)
        row = _evaluate(snapshot, request, pitch, ac=ac,passive=passive)
        if pending:
            row["unverified_links"] = pending
            row["warnings"] = ["Check leg direction and external_links between components before using this loop."]
        if request.get("external_links"):
            row["external_links"] = request["external_links"]
        return row
    except (TypeError, ValueError, ArithmeticError) as exc:
        return dict(error=str(exc))


def _drive_sensitivity(row, fine):
    """Expose the first-order zero-core limit as a sensitivity, never a bound.

    The regularized sheet kernel removes a local 1/r singularity over
    a disk whose radius scales with pitch. Its area integral is linear
    in radius to leading order. Include both actual solves in decisions.
    """
    key = "drive_copper_nH"
    from .summary import mesh_stalled
    if (key not in row or key not in fine or mesh_stalled(fine)
            or row.get("unverified_links") or fine.get("unverified_links")
            or not row.get("pitch_mm") or fine.get("pitch_mm") != row["pitch_mm"]/2):
        return
    # For a third pass, use the actual summation uncertainty on the
    # previous level, not its extrapolation from a yet coarser pitch.
    a, b = row[key], fine[key]
    err = [v.get("drive_copper_summation", {}).get("kernel_error_nH", 0.) for v in (row, fine)]
    limit = 2*b - a
    radius = 2*err[1] + err[0]
    if not (math.isfinite(limit + radius) and limit > radius >= 0.):
        fine["drive_copper_raw_nH"] = fine.pop(key)
        fine["drive_copper_error"] = "unresolved pitch projection of drive energy"
        return
    fine["drive_copper_limit_nH"] = limit
    # Keep numerical kernel bounds and sensitivity to the smoothing
    # kernel in one envelope. Every consumer retains the raw levels.
    fine.setdefault("kernel_intervals", {})[key] = [
        min(b-err[1], limit-radius), max(b+err[1], limit+radius)]


def compare_meshes(row, fine):
    """Annotate a finer observation with resolution and polarity checks."""
    fine["sign_reversal"] = [k for k in ("mutual_nH", "shared_ohm")
                             if k in fine and fine[k]*row[k] < 0]
    if "mutual_nH" in row and "mutual_nH" in fine:
        values = [v for r in (row,fine) for v in
                  r.get("kernel_intervals",{}).get("mutual_nH",[r["mutual_nH"]])]
        if min(values)<0<max(values) and "mutual_nH" not in fine["sign_reversal"]:
            fine["sign_reversal"].append("mutual_nH")
            fine["kernel_polarity_unresolved"] = True
    if any("copper_partial_nH" in r for r in (row,fine)):
        values = [v for r in (row,fine) if "copper_partial_nH" in r
                  for v in r.get("kernel_intervals",{}).get("copper_partial_nH",[r["copper_partial_nH"]])]
        if min(values)<0<max(values):
            fine["copper_partial_unresolved"] = True
    fine["same_node_counts"] = all(
        [leg["nodes"] for leg in row[name]["legs"]] ==
        [leg["nodes"] for leg in fine[name]["legs"]]
        for name in ("drive", "receiver") if name in row)
    fine["unrefined_legs"] = [
        [name,b["net"]] for name in ("drive","receiver") if name in row
        for a,b in zip(row[name]["legs"],fine[name]["legs"])
        if a["mesh_sha256"]==b["mesh_sha256"] or a["sample_count"]>=b["sample_count"]]
    _drive_sensitivity(row, fine)


def analyze(snapshot, requests, *, pitch=.125, refine=False, ac_drives=(), passive=None):
    """By ID, with an explicit ordered drive and optional adjoint receiver."""
    if not isinstance(requests, dict) or not requests:
        raise ValueError("expected a nonempty JSON object keyed by loop ID")
    results = {}
    for key, request in requests.items():
        row = results[key] = _one(snapshot,request,pitch,ac=key in ac_drives,passive=passive)
        if "error" in row:
            continue
        row["model"] = ("DC current shape, straight pad-center component closures. "
                        "drive_copper_nH estimates drive partial inductance. "
                        "drive_copper_limit_nH is a first-order mesh sensitivity. "
                        "The drive interval includes it and is not a guaranteed bound. "
                        "Like copper_partial_nH it uses sheet and barrel currents alone. "
                        "It excludes ideal contact and package paths and cannot predict pickup by itself. "
                        "Regularized magnetic and shared DC transfer only. No displacement, "
                        "skin, proximity, transient redistribution or receiver loading. "
                        "Requested pitch may be coarsened on large sheets.")
        row["excitation"] = {k: request[k] for k in ("current_A", "di_dt_A_per_s") if k in request}
        if refine:
            fine = row["refinement"] = _one(snapshot,request,pitch/2,ac=key in ac_drives,passive=passive)
            if "error" not in fine:
                compare_meshes(row, fine)
    return results
