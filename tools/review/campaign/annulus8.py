# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""R8 contact sensitivity, isolated from editor operation and campaign scoring.

Run python annulus8.py for the analytic control or pass a trusted local JSON
mapping families to named boards. Each entry contains board (relative path),
injection_A (GND terminal currents), and reference (the archived decision
record with board_sha256 and paired samples from 0.50 and 0.25 mm).

Only GND is recomputed. The other rails remain the same archived samples.
No board or report is modified. Do not treat a sensitivity run as a pass
of independent geometry, connectivity or native checks.
"""
from collections import Counter
from dataclasses import replace
from itertools import combinations
import json
import math
from pathlib import Path
import time

import shapely as sh

from haslam.board.model import Via
from haslam.physics import copper_sheet
from haslam.review.dc import Snapshot, _mesh


PITCHES = (.50, .25)
MODELS = ("ideal", "annulus")


def annuli(vias, fills, layers):
    """Keep each barrel intact. Conduct through the ring up to the drill wall.

    The kernel unions the outer discs with the tracks and pours, then removes
    the ideal inner discs. Nothing is counted twice. Sizes here are simulation
    inputs only and must never be serialized as manufacturing geometry.
    """
    copper = {k:list(v) for k,v in fills.items()}
    inner = []
    for v in vias:
        if (not 0 < v.drill < v.size or v.type != "through" or set(v.layers) != set(layers)):
            raise ValueError("this control requires full-span vias with positive rings")
        disc = sh.Point(v.x, v.y).buffer(v.size/2)
        for layer in v.layers:
            copper.setdefault(layer, []).append(disc)
        inner.append(replace(v, size=v.drill))
    return inner, copper


def solve(vias, fills, pads, tracks, currents, thickness, z, board_h, pitch, model, *, net="GND"):
    if model not in MODELS:
        raise ValueError("unknown contact model")
    if model == "annulus":
        vias, fills = annuli(vias, fills, thickness)
    if not all(math.isfinite(i) for i in currents.values()):
        raise ValueError("non-finite injection")
    amps = math.fsum(i for i in currents.values() if i > 0)
    if not amps or not math.isclose(amps, -math.fsum(i for i in currents.values() if i < 0),
                                    rel_tol=1e-10):
        raise ValueError("unbalanced injection")
    distribution = {k:v/amps for k,v in currents.items() if v}
    data = copper_sheet.evaluate(net, tracks, vias, pads, fills, distribution,
                                 thickness, board_h, dict.fromkeys(thickness, 0.),
                                 z=z, pitch=pitch, electrical_only=True, loss_map="review")
    loss = data["power"]*amps**2
    layers = {l:float(w.sum())*amps**2 for l,_,_,w in data["density"]}
    barrels = math.fsum(row[-1] for row in data["via_dc"])*amps**2
    supplied = math.fsum(data["pad_V"][k].real*v*amps for k,v in currents.items() if v)
    residual = max(abs(loss-supplied), abs(loss-math.fsum(layers.values())-barrels))/loss
    if not math.isfinite(residual) or residual > 1e-5:
        raise ValueError("terminal or volume power mismatch")
    return dict(loss_W=loss, drop_V=data["drop"]*amps, sheet_W=layers, barrel_W=barrels,
                residual=residual, nodes=data["nodes"], pitch_mm=pitch,
                **_mesh((layer, xy) for layer, xy, _, _ in data["density"]))


def control(pitches=(*PITCHES, .05, .025, .0125)):
    """One ampere radially in, through one barrel, then radially out."""
    layers = ("F.Cu", "B.Cu")
    via = Via("control", "GND", 0., 0., .6, .3, list(layers))
    rim = sh.Point(0,0).buffer(.4).difference(sh.Point(0,0).buffer(.3))
    pads = [(key, rim, [layer]) for key,layer in zip(("a", "b"), layers)]
    # Independent 20 C expressions in mm. Check ring and barrel separately
    # so the larger series barrel term cannot hide an inaccurate sheet.
    sheet = 1.72e-5 * math.log(.3/.15)/(2*math.pi*.035)
    barrel = 1.72e-5 * 1.545/(math.pi*.32*.020)
    rows = []
    for pitch in pitches:
        r = solve([via], {}, pads, [], {"a":1., "b":-1.}, dict.fromkeys(layers, .035),
                  {"F.Cu":0., "B.Cu":1.545}, 1.58, pitch, "annulus")
        r["ring_relative_error"] = max(abs(r["sheet_W"][l]/sheet-1) for l in layers)
        r["barrel_relative_error"] = abs(r["barrel_W"]/barrel-1)
        rows.append(r)
    return dict(expected_ring_ohm=sheet, expected_barrel_ohm=barrel, rows=rows)


def reversal(pitches=(.05,.025)):
    """A finite via ring reverses the ideal strap-versus-via ranking.

    Define both electrodes directly in the independent Cartesian method.
    This fixture never relies on the production via contact default.
    """
    import fv8
    # The 3 mm square internal pads leave 0.6 mm between facing edges.
    # A 1 mm outer disc reaches both, a 0.3 mm hole clears both.
    pads = tuple(fv8.Contact(name, sh.box(x-d/2,-d/2,x+d/2,d/2))
                 for name,x,d in (("A",0.,1.),("P",3.,3.),("N",6.6,3.),("B",10.,1.)))
    feed = [sh.box(0.,-.15,3.,.15), sh.box(6.6,-.15,10.,.15)]
    drive = {"A":1., "B":-1., "P":0., "N":0.}
    center = sh.Point(4.8,0.)
    outer = center.buffer(.50, quad_segs=24)
    inner = center.buffer(.15, quad_segs=24)
    samples = {}
    for name,electrode in (("strap",None), ("ideal",outer), ("annulus",inner)):
        metal, contacts, sheets, links = list(feed), list(pads), [], []
        if electrode is None:
            metal.append(sh.box(3.,-1.5,6.6,1.5))
        else:
            metal.extend([sh.box(3.,-.15,6.6,.15),outer])
            contacts.append(fv8.Contact("top",electrode))
            sheets.append(fv8.Sheet(.035,outer,(fv8.Contact("bottom",electrode),)))
            links.append(fv8.barrel("top","bottom",.30,1.565))
        sheets.append(fv8.Sheet(.035,sh.union_all(metal),tuple(contacts)))
        rows = samples[name] = []
        for pitch in pitches:
            for phase in ((.5,.5), *fv8.PHASES):
                row = fv8.solve(sheets,drive,pitch,links=links,phase=phase)
                row["signed_V"] = row["port_V"]["P"] - row["port_V"]["N"]
                rows.append(row)
    return dict(strap_V=1.72e-5*.6/(3.*.035), samples=samples)


def measure_net(s, net, currents, reference):
    if (s.saved.board_sha256 != reference["board_sha256"] or reference["issues"]
            or s.issues.get(net) or net in s.connectivity["split_nets"]
            or s.zones.get(net,set()) - {"saved_unverified"}):
        raise ValueError("unmatched or unresolved geometry for " + net)
    raw = s.pads[net]
    counts = Counter(k for k,_,_ in raw)
    if any(counts[k] != 1 for k in currents):
        raise ValueError("missing or ambiguous terminal")
    pads = [(k if counts[k]==1 else f"{k}#{i}",g,ll) for i,(k,g,ll) in enumerate(raw)]
    vias = [v for v in s.board.vias if v.net == net]
    samples = reference["samples"]
    for key, values in samples.items():
        if key.startswith(("loss_W/", "drop_V/")) and (
                len(values) != len(PITCHES) or not all(math.isfinite(v) for v in values)):
            raise ValueError("invalid paired reference")
    result = dict(board_sha256=s.saved.board_sha256, via_count=len(vias), injection_A=currents,
                  ideal=[], annulus=[])
    for i,h in enumerate(PITCHES):
        for model in MODELS[::1 if not i else -1]:
            # A different board can have exactly the same network.
            # Time an independent, uncached solve in this process.
            copper_sheet._solve.cache_clear()
            copper_sheet._mesh.cache_clear()
            wall, cpu = time.perf_counter(), time.process_time()
            try:
                row = solve(vias, s.fills.get(net, {}), pads, s.board.tracks, currents,
                            s.thickness, s.z, s.board.stackup.thickness, h, model, net=net)
                if model == "ideal" and any(not math.isclose(row[m], samples[m+"/"+net][i], rel_tol=1e-7)
                                           for m in ("loss_W","drop_V")):
                    raise ValueError("ideal solve differs from the archived net reference")
            except (ValueError, ArithmeticError) as exc:
                row = dict(pitch_mm=h, error=str(exc))
            row.update(wall_s=time.perf_counter()-wall, cpu_s=time.process_time()-cpu)
            result[model].append(row)
    return result


def measure(board, currents, reference):
    result = measure_net(Snapshot(board), "GND", currents, reference)
    samples = reference["samples"]
    if any("error" in row for m in MODELS for row in result[m]):
        return result
    result["ranges"] = {}
    for model in MODELS:
        bounds = result["ranges"][model] = {}
        for metric,total,combine in (("loss_W","probe_W",math.fsum), ("drop_V","max_drop_V",max)):
            ground = [r[metric] for r in result[model]]
            terms = [v for k,v in samples.items() if k.startswith(metric+"/") and k!=metric+"/GND"]
            bounds[metric+"/GND"] = [min(ground),max(ground)]
            bounds[total] = [combine(op(v) for v in [ground,*terms]) for op in (min,max)]
    return result


def compare(a, b):
    """Direction of b relative to a using every per-net observation."""
    if "ranges" not in a or "ranges" not in b:
        return {"unresolved":True}
    def direction(x,y):
        if y[1] < x[0]:
            return "lower"
        if y[0] > x[1]:
            return "higher"
        return "same" if x==y else "overlap"
    return {m:{k:direction(x,b["ranges"][m][k]) for k,x in a["ranges"][m].items()} for m in MODELS}


def run(path):
    data = json.loads(path.read_text())
    results = {}
    for family,group in data.items():
        first = next(iter(group.values()))
        if any(row["injection_A"]!=first["injection_A"] or
               row["reference"]["signature"]!=first["reference"]["signature"] for row in group.values()):
            raise ValueError("unmatched operating case or design")
        boards = {key:measure(path.parent/spec["board"], spec["injection_A"], spec["reference"])
                  for key,spec in group.items()}
        pairs = [dict(before=a, after=b, **compare(boards[a],boards[b])) for a,b in combinations(boards,2)]
        results[family] = dict(boards=boards, pairs=pairs)
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=Path)
    args = parser.parse_args()
    output = dict(control=control(), reversal=reversal(),
                  scope="GND contact sensitivity only. Other rails held at archive values.")
    if args.manifest:
        output["results"] = run(args.manifest)
    print(json.dumps(output, allow_nan=False, indent=2))
