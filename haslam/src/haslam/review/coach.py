# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded, read-only placement feedback for the author of a routed draft."""
from .anchors import mounting
from collections import Counter
from math import dist
from shapely.geometry import Point, LineString

from .attempt import inspect as inspect_attempt
from .dc import Snapshot
from .layout_feedback import _loaded, samples
from .summary import digest


def feedback(board_path, checks, loads, drc, measured=None):
    snap = board_path if isinstance(board_path, Snapshot) else Snapshot(board_path)
    if measured is not None:
        for field, expected in (("board_sha256", snap.saved.board_sha256),
                                ("fill_inputs_sha256", digest(snap.saved.inputs)),
                                ("loads_sha256", digest(loads)), ("checks_sha256", digest(checks))):
            if measured.get(field) != expected:
                raise ValueError("mismatched measurement " + field)
    attempt = inspect_attempt(drc, limit=3) if drc is not None else {}
    native = attempt.get("native", {})
    parts = snap.board.footprints
    counts = Counter(f.ref for f in parts)
    free = {f.ref for f in parts if counts[f.ref] == 1 and not (mounting(f) or f.locked or f.edge_cuts)}
    pads = [(net, pin, geom) for net, entries in snap.pads.items() for pin, geom, _ in entries]
    points = {(net, pin): (g.centroid.x, g.centroid.y) for net, pin, g in pads}
    repeated = Counter((net, pin) for net, pin, _ in pads)
    out = dict(schema="haslam.review.coach/1", verified=False,
               scope="Draft hypotheses. Respect all fixed poses, keepouts and function. "
                     "Re-route, refill, check native DRC and remeasure alternatives.",
               holds=attempt.get("holds", ["no_native_report"]))
    if native:
        out.update(opens=native["opens"], errors=native["errors"],
                   anchors="Supplied DRC anchors only, confirm same revision. Nearby pads may be unrelated.")
    conflicts = []
    for loc in native.get("locations", []):
        xy = loc["items_mm"][:2]
        nearest = []
        for p in xy:
            if pads:
                net, pin, _ = min(pads, key=lambda t: t[2].distance(Point(p)))
                nearest.append([net, pin])
        row = dict(kind=loc["kind"], mm=xy, nearest=nearest)
        if len(xy) == 2 and dist(*xy):
            line = LineString(xy)
            near = [p for n,p,g in pads if p.rsplit(".",1)[0] in free
                    and n not in {k[0] for k in nearest} and line.intersects(g)]
            if near:
                row["inspect_projected_pad_crossings"] = sorted(set(near))[:3]
        conflicts.append(row)
    if conflicts:
        out.update(conflicts=conflicts, first="Free the escape on its own layer. Rotate or shift "
                   "a movable neighbor away from the exit before moving a tightly paired group.")

    def corridor(net, a, b):
        result = [net,a,b]
        if all(repeated[net,k] == 1 for k in (a,b)):
            u,v = points[net,a],points[net,b]
            result.append([round(y-x,3) for x,y in zip(u,v)])
        return result

    out["vectors"] = "Net, from pin, to pin, optional delta mm (right, down). Face paired pins inward."
    blocked = bool(out["holds"])
    m = measured if measured and not blocked else {}
    out["loops"] = []
    for key, loop in list(checks.get("loops", {}).items())[:2]:
        obs = m.get("checks", {}).get("loops", {}).get(key, {})
        item = {k:[corridor(*leg) for leg in loop.get(k, [])[:4]] for k in ("drive","receiver")}
        item.update({k:samples(obs,k) for k in ("drive_copper_nH","magnetic_V","shared_V")
                     if k in obs})
        out["loops"].append(item)
    if out["loops"]:
        out["pairing"] = ("Compress drive and return together over continuous reference. "
                          "Keep receiver small and outside that corridor. Separate shared return necks. "
                          "Pickup estimates depend on closure.")
    if checks.get("sense"):
        out["protect_sense"] = [[s["net"],s["positive"],s["negative"]]
                                for s in list(checks["sense"].values())[:3]]
        observed = m.get("checks", {}).get("sense", {})
        out["sense_V"] = {k:samples(observed[k],"sense_V") for k in list(checks["sense"])[:3]
                          if "sense_V" in observed.get(k,{})}
    if m.get("warnings"):
        out["inspect_measurement_warnings"] = len(m["warnings"])
    rows = [(n,r) for n,r in m.get("results",{}).items() if "loss_W" in r and "error" not in r]
    if rows:
        out["loaded"] = []
        for net, row in sorted(rows,key=lambda x:-x[1]["loss_W"])[:3]:
            if not any(row.get("injection_A",{}).values()):
                continue
            r = _loaded(row)
            r["span"] = corridor(net,*r.pop("widest_voltage_span"))
            r.pop("sheet_W",None)
            r.pop("initial_saving_W_per_S",None)
            tracks = [(t["exclusive_loss_W"], layer, t) for layer,a in row.get("attribution",{}).items()
                      for t in a.get("tracks",[]) if t.get("exclusive_loss_W")]
            if tracks:
                w,layer,t = max(tracks,key=lambda a:a[0])
                r["exclusive_track"] = [layer,t["start_mm"],t["end_mm"],t["width_mm"],round(w,12)]
            out["loaded"].append(r)
        out["try"] = ("Reserve broad exits on costly spans, clear nearby obstacles for widening or "
                      "parallel vias. Track entries give layer, ends, width mm, exclusive W. "
                      "Check drop and pickup separately. Mesh peaks are local clues.")
    else:
        out["missing"] = "No usable loaded DC. Spans below are geometric only."
        spans = []
        for net,pins in loads.items():
            for a,i in pins.items():
                for b,j in pins.items():
                    if i>0>j:
                        spans.append((min(i,-j),corridor(net,a,b)))
        out["possible_paths"] = [s for _,s in sorted(spans,key=lambda x:-x[0])[:3]]
    return out
