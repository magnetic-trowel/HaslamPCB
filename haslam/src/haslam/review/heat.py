# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional operating-heat scenarios. Separate from the land reflow screen."""
from collections import defaultdict
import math

import numpy as np
import shapely as sh

from haslam.materials import K_CU, K_FR4_IN, K_FR4_THROUGH, VIA_PLATING_MM
from . import heat_mesh as fem


def number(x):
    return type(x) in (int,float) and math.isfinite(x)


def validate(spec):
    required = {"ambient_C","h_W_m2K","part_W"}
    if not isinstance(spec,dict) or not required<=spec.keys() or spec.keys()-required-{
            "source","assumptions","contacts","through_contacts"}:
        raise ValueError("heat expects ambient_C, h_W_m2K, part_W and optional contacts, through_contacts, source, assumptions")
    if "through_contacts" in spec and spec["through_contacts"] not in ("lands","lands_and_pin"):
        raise ValueError("through_contacts must be lands or lands_and_pin")
    if not number(spec["ambient_C"]) or spec["ambient_C"]<=-273.15:
        raise ValueError("provide a finite ambient air temperature in °C")
    film = spec["h_W_m2K"]
    if isinstance(film,dict):
        if set(film)!={"F.Cu","B.Cu"}:
            raise ValueError("give both outer surface films")
        films = film["F.Cu"],film["B.Cu"]
    else:
        films = film,film
    if not all(number(v) and v>=0 for v in films) or not sum(films)>0:
        raise ValueError("provide nonnegative effective films in W/(m² K) with at least one exposed face")
    power = spec["part_W"]
    if not isinstance(power,dict) or not all(k and number(v) and v>=0 for k,v in power.items()):
        raise ValueError("part_W maps references to nonnegative watts injected into the board")
    contacts = spec.get("contacts",{})
    if not isinstance(contacts,dict) or contacts.keys()-power.keys():
        raise ValueError("assign contacts only to parts listed in part_W")
    for ref, weights in contacts.items():
        if (not isinstance(weights,dict) or not all(k and number(v) and v>=0 for k,v in weights.items())
                or not math.isclose(math.fsum(weights.values()),1.,rel_tol=1.e-10)):
            raise ValueError(ref+" needs nonnegative pad power fractions summing to one")
    if ("source" in spec and not isinstance(spec["source"],str) or
            "assumptions" in spec and (not isinstance(spec["assumptions"],list) or
                 not all(isinstance(k,str) for k in spec["assumptions"]))):
        raise ValueError("provide source text and a list of assumption strings")
    return films


def heat_balance(spec, area_mm2, *, power=None):
    """Power conservation gives a necessary peak under the declared films.

    The sink-weighted mean rise is P / sum(h A). At least one surface
    reaches that mean. Before placement, use all gross area and part watts
    alone. Drills reduce film area and current adds heat after routing.
    """
    films = validate(spec)
    parts = math.fsum(spec["part_W"].values())
    g = area_mm2*1.e-6*math.fsum(films)
    if not math.isfinite(g) or g<=0:
        raise ValueError("need positive projected board area and heat transfer")
    floor = parts/g
    if not math.isfinite(floor):
        raise ValueError("nonfinite thermal balance")
    info = dict(film_W_per_K=g, part_W=parts, part_only_min_rise_K=floor,
                part_only_min_board_C=spec["ambient_C"]+floor,
                scope="Isothermal lower bound for this area, declared board heat and films alone. "
                      "Check other heat paths, enclosure and package cooling separately.")
    if power is not None:
        info.update(copper_W=power-parts, mean_surface_rise_K=power/g)
    return info


def preliminary(snapshot, spec):
    refs = [f.ref for f in snapshot.board.footprints]
    validate(spec)
    if any(refs.count(k)!=1 for k in spec["part_W"]):
        raise ValueError("heat sources need unique known references")
    area = fem.merge(snapshot.board.outline).area
    answer = heat_balance(spec,area)
    answer["gross_area_mm2"] = area
    answer["pending"] = "Before routing. Uses gross area before drilling. Missing copper heat and hot spots."
    return answer


def contacts(snapshot, mesh, spec):
    """By default share heat by exposed land area on the mounting face."""
    sources = {}
    for ref,watts in spec["part_W"].items():
        mounts = [fp for fp in snapshot.board.footprints if fp.ref==ref]
        if len(mounts)!=1:
            raise ValueError("unknown or ambiguous thermal source "+ref)
        face = mounts[0].side+".Cu"
        j = mesh.layers.index(face)
        shapes = defaultdict(list)
        for pads in snapshot.pads.values():
            for key,poly,layers in pads:
                root,_,pin = key.rpartition(".")
                if root==ref and face in layers:
                    shapes[pin].append(poly)
        if not shapes:
            raise ValueError("no mounting face copper for "+ref)
        requested = spec.get("contacts",{}).get(ref)
        if requested:
            if requested.keys()-shapes.keys():
                raise ValueError("unknown heat pad on "+ref)
            weights = np.zeros(mesh.n)
            for pin,fraction in requested.items():
                share = mesh.land(shapes[pin])
                weights += fraction*share/share.sum()
        else:
            weights = mesh.land(v for polygons in shapes.values() for v in polygons)
        weights /= weights.sum()
        mesh.power[j] += watts*weights
        active = np.flatnonzero(weights)
        sources[ref] = (j,active,weights[active])
    return sources


def transport(mesh,results,watts):
    if not number(watts) or watts<0 or any("error" in r for r in results):
        raise ValueError("unresolved loaded copper field")
    if watts==0:
        return
    total = math.fsum(r["loss_W"] for r in results)
    if not total>0:
        raise ValueError("missing Joule source distribution")
    scale = watts/total
    for row in results:
        for layer,field in row["field"].items():
            mesh.sheet(layer,field["xy_mm"],np.asarray(field["loss_W"])*scale)
        for x,y,layer,_,w in row["vias"]:
            mesh.via(x,y,layer,w*scale)


def switching(s, mesh, signals, pitch, *, fine):
    """Price each separate pulse mode once. Never add mean to RMS currents."""
    from .bank import pricing
    if not signals:
        return 0.,0.
    if len(signals)!=1:
        raise ValueError("need joint timing for simultaneous switching stages")
    row = next(iter(signals.values()))
    if fine:
        row = row.get("refinement",{})
    if "corners" not in row or row.get("same_mesh"):
        raise ValueError("unresolved switching case for operating heat")
    active = pricing(row)
    for leg in active["legs"]:
        amps = active["rms_ac_A"]
        modes = leg.get("drive_patterns_A") or [{leg["source"]:amps,leg["sink"]:-amps}]
        fields = [s.solve(leg["net"],loads,pitch=pitch,field=True) for loads in modes]
        transport(mesh,fields,leg["ac_W"])
    # No local induced-field density in the portable solver. Spread that
    # separate passive loss by participating copper volume and flag coverage.
    induced = 0.
    for net,watts in active.get("induced_W",{}).items():
        if not watts:
            continue
        induced += watts
        weights = np.zeros_like(mesh.power)
        for j,l in enumerate(mesh.layers):
            shapes = [g for n,g,_ in s._shapes.get(l,()) if n==net]
            if shapes:
                weights[j] = s.thickness[l]*mesh.land(shapes)
        if not weights.sum()>0:
            raise ValueError("unmapped induced heat on "+net)
        mesh.power += watts*weights/weights.sum()
    return active["pulse_W"],induced


def sample(s, spec, films, surface, results, signals, pitch, *, fine):
    def run(shift):
        mesh = fem.Mesh(s,*surface,pitch,films,shift=shift)
        return _distribute(s,spec,mesh,results,signals,pitch,fine=fine)
    try:
        data = run(False)
    except fem.ConditioningError as exc:
        # One shifted mesh for a numerically singular cut, with exactly
        # the same load transfer and energy and passivity checks.
        data = run(True)
        data["mesh_recovery"] = dict(reason=str(exc),grid="half-cell translation")
        return data
    if "through_contacts" in spec:
        from .heat_contacts import retry
        retry(data, lambda: run(True))
    return data


def _distribute(s,spec,mesh,results,signals,pitch,*,fine):
    sources = contacts(s,mesh,spec)
    parts = math.fsum(spec["part_W"].values())
    mean = 0.
    for net,row in results.items():
        if "injection_A" not in row:
            raise ValueError("resolve loaded field on "+net)
        field = s.solve(net,row["injection_A"],pitch=pitch,field=True)
        if "error" in field:
            raise ValueError("unresolved copper heat on "+net)
        transport(mesh,[field],field["loss_W"])
        mean += field["loss_W"]
    pulse,induced = switching(s,mesh,signals,pitch,fine=fine)
    if "through_contacts" in spec:
        from .heat_contacts import solve
        theta,data = solve(s,mesh,spec,sources)
    else:
        theta,data = mesh.solve()
    if not math.isclose(data["board_W"],parts+mean+pulse,rel_tol=1.e-7,abs_tol=1.e-12):
        raise ValueError("incomplete thermal input accounting")
    data["balance_limit"] = heat_balance(spec, data["board_mm2"], power=data["board_W"])
    data["balance_limit"]["copper_W"] = mean+pulse
    data.update(pitch_mm=pitch,ambient_C=spec["ambient_C"],part_W=parts,dc_W=mean,pulse_W=pulse,
                area_distributed_induced_W=induced,peak_board_C=data["peak_rise_K"]+spec["ambient_C"],
                contact_rise_K={k:float(theta[j,ids]@weights) for k,(j,ids,weights) in sources.items()})
    return data


_ERRORS = (ValueError,ArithmeticError,sh.errors.GEOSException,np.linalg.LinAlgError)


def analyze(s, spec, results, signals, pitch, refine):
    films = validate(spec)
    try:
        surface = fem.geometry(s)
        row = sample(s,spec,films,surface,results,signals,pitch,fine=False)
    except _ERRORS as exc:
        return {"error":str(exc)}
    row["assumptions"] = dict(
        input=spec, plating_mm=VIA_PLATING_MM,
        k_W_mK=dict(copper=K_CU,laminate_xy=K_FR4_IN,laminate_z=K_FR4_THROUGH),
        contacts="Mounting face pad areas or specified fractions. Contact averages are not junction estimates.",
        sources="Specified part-to-board watts plus loaded copper at fixed 20 °C resistivity. "
                "AC leg heat follows its sheet modes. Passive induced watts spread by metal volume. "
                "Driver and charging dissipation require explicit part_W.",
        model="Steady sheet conduction with laminate, plated walls and two exterior films. "
              "No convection through holes, edge sinks, chassis contact or package spreading.")
    if "through_contacts" in spec:
        row["assumptions"]["through_contacts"] = (
            "Hold total watts and each source pin share fixed. Transfer none, half or all "
            "of the heat on matching plated lands to their far exterior face. Contact "
            "temperatures remain on the mounted side. Independent package fractions give "
            "a conservative lower and attainable upper board rise per tested conductance. "
            "Only matching discrete probes enter comparisons, with separate solves per board. "
            "Pin fit, wetting, lead material and interface resistance are unknown.")
    if refine:
        try:
            b = sample(s,spec,films,surface,results,signals,pitch/2,fine=True)
            b.update(same_mesh=b["mesh_sha256"]==row["mesh_sha256"],denser=b["triangles"]>row["triangles"],
                     delta_K=b["peak_rise_K"]-row["peak_rise_K"])
            row["refinement"] = b
        except _ERRORS as exc:
            row["refinement"] = {"error":str(exc)}
    return row


def notice(row):
    readings = [r for r in (row,row.get("refinement",{})) if "peak_board_C" in r]
    if not readings:
        return dict(error=row.get("error","unresolved board heat"))
    last = readings[-1]
    out = dict(peak_board_C=[float(f"{r['peak_board_C']:.6g}") for r in readings],
               hotspot_mm=last["xy_mm"],layer=last["layer"],injected_W=last["board_W"],
               scope="Only declared heat and loaded copper. This is a steady board estimate, not a junction limit.")
    if "through_contacts" in row:
        from .heat_contacts import collect, notice as contact_notice
        out["through_contacts"] = contact_notice(collect(row))
    if "balance_limit" in last:
        out["balance_limit"] = last["balance_limit"]
    if last["contact_rise_K"]:
        ref = max(last["contact_rise_K"],key=last["contact_rise_K"].get)
        out["warmest_source_contact"] = dict(ref=ref, rise_K=last["contact_rise_K"][ref])
    if last["area_distributed_induced_W"]:
        out["check_induced_heat_W"] = last["area_distributed_induced_W"]
    if "refinement" in row and not row["refinement"].get("denser"):
        out["unresolved"] = row["refinement"].get("error","no denser thermal mesh")
    return out

def readings(row):
    yield "board_rise_K",row["peak_rise_K"]
    for ref,rise in row["contact_rise_K"].items():
        yield "contact_rise_K/"+ref,rise


def record(row,axes,issues,missing):
    from .summary import uncertain_refinement
    fine = row.get("refinement",{})
    if row.get("error"):
        return
    if not fine or uncertain_refinement(fine) or fine.get("pitch_mm")!=row["pitch_mm"]/2:
        issues.append("unresolved thermal refinement")
        return
    if row["area_distributed_induced_W"] or fine["area_distributed_induced_W"]:
        missing.append("spatial distribution of induced heat")
    for key,value in readings(row):
        axes[key] = [value]
    for key,value in readings(fine):
        axes[key].append(value)


def confirm(s,report,ranked,spec,signals,pitch):
    previous = report["checks"]["heat"]["board"]["refinement"]
    try:
        b = sample(s,spec,validate(spec),fem.geometry(s),report["results"],signals,pitch,fine=False)
    except _ERRORS as exc:
        ranked["issues"].append("finer heat solve failed: "+str(exc))
        return
    if b["triangles"]<=previous["triangles"] or b["mesh_sha256"]==previous["mesh_sha256"]:
        ranked["confirmation"]["thermal"] = "No denser board heat mesh. Retained first two samples."
        return
    ranked["confirmation"]["thermal"] = dict(triangles=b["triangles"],peak_board_C=b["peak_board_C"])
    if "through_contacts" in spec:
        from .heat_contacts import attach
        attach(ranked,report["checks"]["heat"]["board"],b)
    for key,value in readings(b):
        ranked["samples"][key].append(value)


def show(row,record,base):
    from .trade import direction,interval
    key = "board_rise_K"
    if key not in record["samples"]:
        return
    values = record["samples"][key]
    row.update(board_rise_K=[float(f"{x:.6g}") for x in values],
               board_heat=direction(interval(record,key),interval(base,key)))
    if "through_contacts" in record or "through_contacts" in base:
        from .heat_contacts import compare
        row["through_contacts"] = compare(record,base)
    contacts = [n for n in record["samples"] if n.startswith("contact_rise_K/")]
    if contacts:
        worst = max(contacts,key=lambda k:record["samples"][k][-1])
        row["warmest_source"] = dict(ref=worst.split("/",1)[1],rise_K=record["samples"][worst][-1])
