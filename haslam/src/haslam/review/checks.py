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


def analyze(snapshot, requests, pitch, refine):
    if not isinstance(requests, dict) or not requests or requests.keys() - {
            "returns", "loops", "edits", "parts", "preserve_nets", "compact_nets", "suggest"}:
        raise ValueError("checks expects returns, loops, edits, parts, suggest, compact_nets or preserve_nets")
    result = {}
    if "suggest" in requests:
        from . import suggest
        result["suggest"] = suggest.analyze(snapshot, requests["suggest"])
    fixed = protected(requests)
    compact = compact_nets(requests)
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
        result["loops"] = loops.analyze(snapshot, requests["loops"], pitch=pitch, refine=refine)
    if "edits" in requests:
        from . import edits
        probes = edits.analyze(snapshot, requests["edits"], fixed=fixed, compact=compact)
        result["edits"] = {str(i): dict(row, model=probes.get("model"))
                           for i, row in enumerate(probes["trials"])}
    if not all(result.values()):
        raise ValueError("empty check request")
    return result
