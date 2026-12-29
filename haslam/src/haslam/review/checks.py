# SPDX-License-Identifier: GPL-3.0-or-later
"""Dispatch only explicit physical requests. Never guess a signal's return."""
import math


def _lines(snapshot, net, row):
    from haslam.physics.kernels import z0_air_hj, eps_eff_hj
    stack = snapshot.board.stackup
    rows = []
    for layer, plane in row["layers"].items():
        widths = sorted({t.width for t, _ in snapshot._strokes.get((net, layer), ())})
        if not widths:
            continue
        i, j = stack.copper.index(layer), stack.copper.index(plane)
        if i not in (0, len(stack.copper)-1) or abs(i-j) != 1:
            rows.append(dict(layer=layer, unavailable="requires outer trace above adjacent reference"))
            continue
        h, er = stack.gaps[min(i,j)], stack.er[min(i,j)]
        if not h or h <= 0 or not er or er < 1 or not math.isfinite(h+er):
            rows.append(dict(layer=layer, unavailable="missing dielectric"))
            continue
        for width in widths:
            rows.append(dict(layer=layer, reference_layer=plane, gap_mm=h, er=er, width_mm=width,
                             stackup=stack.source, ideal_ohm=z0_air_hj(width,h)/math.sqrt(eps_eff_hj(width,h,er))))
    row["microstrip"] = rows
    row["line_model"] = ("Uniform isolated zero-thickness microstrip over an infinite plane. "
                         "Excludes slots, differential coupling, mask, transitions and dispersion. "
                         "Use only as a cross-section estimate.")


def _parts(snapshot, expected):
    if not isinstance(expected, dict):
        raise ValueError("parts must be keyed by reference")
    rows = {}
    for ref, spec in expected.items():
        if not isinstance(spec, dict) or not spec or spec.keys() - {"lib_id", "pads"}:
            raise ValueError("part must specify lib_id or pads")
        pins = spec.get("pads", {})
        if not isinstance(pins, dict) or not all(isinstance(k, str) for k in pins.values()):
            raise ValueError("map pad numbers to expected net names")
        if not pins and not spec.get("lib_id"):
            raise ValueError("missing part evidence")
        matches = [f for f in snapshot.board.footprints if f.ref == ref]
        if len(matches) != 1:
            rows[ref] = dict(error="missing or duplicate reference", count=len(matches))
            continue
        f = matches[0]
        actual = {k: sorted({p.net for p in f.pads if p.number == k}) for k in pins}
        row = rows[ref] = dict(expected=spec, lib_id=f.lib_id, pads=actual)
        if spec.get("lib_id", f.lib_id) != f.lib_id or any(actual[k] != [v] for k,v in pins.items()):
            row["error"] = "footprint or pad assignment differs from intent"
    return rows


def _names(requests, key):
    if not isinstance(requests, dict):
        raise ValueError("expected checks object")
    nets = requests.get(key, [])
    if not isinstance(nets, list) or not all(isinstance(n,str) and n for n in nets):
        raise ValueError(f"{key} must list explicit net names")
    return set(nets)


def protected(requests):
    return _names(requests, "preserve_nets")


def compact_nets(requests):
    return _names(requests, "compact_nets")


def probe_restrictions(snapshot, fixed=(), compact=()):
    """Legacy probes cannot enforce a switch-node envelope. Reserve the whole net."""
    board = snapshot.board
    reasons = {item.net: "locked" for group in (board.tracks, board.vias, board.zones)
               for item in group if item.locked and item.net}
    reasons.update(dict.fromkeys(compact, "compact_nets"))
    reasons.update(dict.fromkeys(fixed, "preserve_nets"))
    return reasons


def sense_ports(requests):
    """Only retain the requested fine-grid terminal voltages."""
    if "sense" not in requests:
        return {}
    specs = requests["sense"]
    if not isinstance(specs, dict) or not specs:
        raise ValueError("sense requires named measurements")
    ports = {}
    for key, spec in specs.items():
        if (not isinstance(spec, dict) or set(spec)!={"net","positive","negative"}
                or not all(isinstance(s,str) and s.strip() for s in (key,*spec.values()))
                or spec["positive"]==spec["negative"]):
            raise ValueError("each named sense measurement needs a net and distinct positive and negative pads")
        ports.setdefault(spec["net"],set()).update((spec["positive"],spec["negative"]))
    return ports


def offset(row, spec):
    """Measure a common reference on one connected net, preserving existing currents."""
    if "error" in row:
        raise ValueError(f"unavailable loaded net {spec['net']} — {row['error']}")
    if any({spec["positive"],spec["negative"]}.issubset(group) for group in row.get("ideal_pad_groups",())):
        raise ValueError("sense pads share one ideal electrode on "+spec["net"])
    drops = row.get("pad_V",{})
    for tap in (spec["positive"],spec["negative"]):
        if tap not in drops:
            raise ValueError(f"unknown, ambiguous or disconnected sense pad {tap} on {spec['net']}")
    voltage = drops[spec["positive"]] - drops[spec["negative"]]
    if not math.isfinite(voltage):
        raise ValueError("non-finite sense voltage")
    return voltage


def _sense(snapshot, specs, results, refine):
    from collections import Counter
    counts = Counter((net,key) for net,pads in snapshot.pads.items() for key,_,_ in pads)
    rows = {}
    for name, spec in specs.items():
        net = spec["net"]
        row = rows[name] = dict(spec)
        try:
            if not results or net not in results:
                raise ValueError("provide the simultaneous currents on "+net)
            taps = {spec["positive"],spec["negative"]}
            if any(counts[net,t]!=1 for t in taps):
                raise ValueError("unknown or ambiguous sense pad on "+net)
            if not any(taps.issubset(g) for g in snapshot.connectivity["terminal_groups"][net]):
                raise ValueError("sense pads lack a finite path on "+net)
            result = results[net]
            voltage = offset(result,spec)
            row.update(sense_V=voltage,pitch_mm=result["pitch_mm"])
            for branch in result.get("dc_one_ports",()):
                if taps.intersection(branch["unloaded_pads"]) and taps.issubset(
                        set(branch["unloaded_pads"]) | set(branch["boundary_pads"])):
                    row["one_port"] = dict(**branch,scope="Ideal boundary under these loads. "
                        "Test actual contact area and tap bias before relying on zero offset.")
                    break
            if refine:
                fine = result.get("refinement",{})
                v = offset(fine,spec)
                row["refinement"] = dict(sense_V=v,pitch_mm=fine["pitch_mm"],same_mesh=fine["same_mesh"],
                                         denser=fine["denser"],sign_reversal=min(v,voltage)<0<max(v,voltage))
        except ValueError as exc:
            row["error"] = str(exc)
    return rows


def roles(requests):
    """Validate the policy shared by the geometry-only and electrical paths."""
    if not isinstance(requests, dict) or not requests or requests.keys() - {
            "returns", "loops", "sense", "contacts", "edits", "parts", "preserve_nets", "compact_nets",
            "compact_widths", "suggest", "switching", "heat", "return_trials", "layer_trials"}:
        raise ValueError("checks expects returns, loops, switching, sense, contacts, heat, return_trials, layer_trials, "
                         "edits, parts, suggest, compact_nets, compact_widths or preserve_nets")
    if "contacts" in requests:
        from .contacts import validate
        validate(requests["contacts"])
    if "heat" in requests:
        from .heat import validate
        validate(requests["heat"])
    fixed = protected(requests)
    compact = compact_nets(requests)
    if "return_trials" in requests:
        from .copper_return import validate
        validate(requests["return_trials"],requests.get("loops"),compact)
    drives = set()
    if "switching" in requests:
        from . import switching
        spec = requests["switching"]
        if not isinstance(requests.get("loops",{}),dict):
            raise ValueError("expected named loops")
        switching.validate(spec, compact, requests.get("loops", {}))
        drives = switching.drives(spec)
    if "compact_widths" in requests:
        widths = _names(requests, "compact_widths")
        switching_nodes = set(requests.get("switching", {}).get("nodes", {}))
        if (not widths or len(widths)!=len(requests["compact_widths"]) or
                not widths <= compact-fixed-switching_nodes):
            raise ValueError("compact_widths requires unique editable compact_nets without a switching model. "
                             "Use explore_width on modeled switching nodes.")
    return fixed,compact,drives


def analyze(snapshot, requests, pitch, refine, *, results=None):
    fixed, compact, drives = roles(requests)
    result = {}
    if "compact_widths" in requests:
        result["compact_widths"] = {n:(dict(allowed=True, scope="existing straight strokes, unknown edge cost")
                                        if n in snapshot.board.nets else dict(error="unknown compact net"))
                                    for n in sorted(requests["compact_widths"])}
    if "return_trials" in requests:
        result["return_trials"] = dict(permissions=dict(request=requests["return_trials"],experimental=True))
    if "layer_trials" in requests:
        result["layer_trials"] = dict(permissions=dict(request=requests["layer_trials"],experimental=True))
    if sense_ports(requests):
        result["sense"] = _sense(snapshot, requests["sense"], results, refine)
    if "contacts" in requests:
        from . import contacts
        result["contacts"] = contacts.analyze(snapshot,requests,results,pitch,refine)
    if "suggest" in requests:
        from . import suggest
        result["suggest"] = suggest.analyze(snapshot, requests["suggest"])
    if compact:
        result["compact_nets"] = {n:dict(compact=True) if n in snapshot.board.nets
                                  else dict(error="unknown compact net") for n in sorted(compact)}
    if fixed:
        result["preserve_nets"] = {net: (dict(protected=True) if net in snapshot.board.nets
                                          else dict(error="unknown protected net")) for net in sorted(fixed)}
    if "parts" in requests:
        result["parts"] = _parts(snapshot, requests["parts"])
    if "returns" in requests:
        from . import returns
        rows = result["returns"] = returns.analyze(snapshot, requests["returns"])
        for net, row in rows.items():
            if "error" not in row:
                _lines(snapshot, net, row)
    if "loops" in requests:
        from . import loops
        idle = {n:r["injection_A"] for n,r in (results or {}).items() if r.get("injection_A")}
        result["loops"] = loops.analyze(snapshot,requests["loops"],pitch=pitch,refine=refine,
                                        ac_drives=drives,passive=idle)
    if "switching" in requests:
        from . import switching
        result["switching"] = switching.analyze(snapshot, requests["switching"], compact,
                                                result.get("loops", {}), refine,preserve=fixed,
                                                passive=idle if "loops" in requests else {})
    if "heat" in requests:
        from . import heat
        result["heat"] = {"board":heat.analyze(snapshot,requests["heat"],results or {},
                                                result.get("switching",{}),pitch,refine)}
    if "edits" in requests:
        from . import edits
        probes = edits.analyze(snapshot, requests["edits"], fixed=fixed, compact=compact)
        result["edits"] = {str(i): dict(row, model=probes.get("model"))
                           for i, row in enumerate(probes["trials"])}
    if not all(result.values()):
        raise ValueError("empty check request")
    return result
