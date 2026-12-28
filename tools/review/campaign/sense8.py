# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Signed high-impedance DC offsets on R8 native host portfolios.

Keep the drive exactly as declared even when a sense pad is also a source
or sink. Check the finite-element pad voltages against the independent
Cartesian method. Both contact models use the original ideal lands.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import time

from haslam.review.dc import Snapshot
import fv8


# Fixed before observing the host offsets. The first two pairs use the
# historical FV transfer pitches and the same two phases per pitch.
CASES = {
    "analog1-211": ("sensor_ref", "GND", "U1.3", "R4.2", (.075, .045)),
    "buck5-347": ("divider_ground", "GND", "R2.2", "U1.6", (.085, .055)),
    "buck6-211": ("output_tap", "/FC_5V", "R7.2", "J3.1", (.05, .025)),
    "up3-347": ("divider_ground", "GND", "R2.2", "U1.2", (.085, .055)),
    "usb1-347": ("pullup_supply", "+5V", "R3.1", "U1.8", (.05, .025)),
}
PITCHES = (.50, .25, .125)


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    with path.open("x") as out:
        json.dump(data, out, allow_nan=False, indent=1)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def cases(root):
    audit = read(root/"host8/audit.json")["records"]
    for key,(label,net,plus,minus,_) in CASES.items():
        p = root/"host8"/key
        for filename,expected in audit[key]["files"].items():
            require(digest(p/filename) == expected, "changed host file "+str(p/filename))
        portfolio = read(p/"trials/portfolio.json")
        decision = read(p/"trials/comparison.json")
        load_path = root/"data"/key.split("-")[0]/"loads.json"
        drive = portfolio["loads"][net]
        require(portfolio["loads"] == read(load_path) and portfolio["pitch_mm"] == .5
                and not decision["unresolved"] and set(decision["records"]) == {"input","trial-01","trial-02"}
                and decision["recommended"] == audit[key]["selected"], "unmatched portfolio")
        for name,r in decision["records"].items():
            source = p/"trials"/name/"board.kicad_pcb"
            require(digest(source) == r["board_sha256"] and not r["issues"], "stale board")
            info = dict(key=key, choice=name, label=label, board_sha256=r["board_sha256"],
                        net=net, positive=plus, negative=minus, injection_A=drive)
            yield info, source, load_path, r["samples"]


def finite_element(s, net, drive, pair, pitch):
    """Reciprocal voltage equals the current-weighted reverse pad voltage at 1 A."""
    plus, minus = pair
    require(plus != minus, "coincident sense pads")
    count = Counter(k for k,_,_ in s.pads.get(net, ()))
    require(all(count[k] == 1 for k in pair), "unknown or ambiguous sense pad")
    forward = s.solve(net, drive, pitch=pitch)
    require("error" not in forward, "unresolved forward drive")
    require(all(k in forward["pad_V"] for k in pair), "inactive sense pad")
    signed = forward["pad_V"][plus] - forward["pad_V"][minus]
    back = s.solve(net, {plus:1., minus:-1.}, pitch=pitch)
    require("error" not in back and all(k in back["pad_V"] for k in drive),
            "unresolved reverse drive")
    reverse = math.fsum(v * back["pad_V"][k] for k,v in drive.items())
    bound = math.sqrt(forward["loss_W"] * back["loss_W"])
    require(forward["mesh_sha256"] == back["mesh_sha256"] and abs(signed-reverse) < 1e-7*bound
            and abs(signed) <= (1+1e-7)*bound, "failed mesh, reciprocity or passivity check")
    return dict(pitch_mm=pitch, signed_V=signed, reverse_V=reverse,
                reciprocity_relative_to_bound=abs(signed-reverse)/bound,
                **{k:forward[k] for k in ("loss_W","drop_V","nodes","mesh_sha256","sample_count")})


def cartesian(source, load_path, pair, net, pitches, cached=None):
    """Accept an archived transfer only for identical code, board, loads and observations."""
    identity = dict(board_sha256=digest(source), loads_sha256=digest(load_path),
                    version=digest(Path(fv8.__file__)))
    raw = read(cached) if cached and cached.exists() else {}
    reused = bool(raw) and all(raw.get(k) == v for k,v in identity.items())
    if not reused:
        raw = fv8.study(source, load_path, [net], pitches, shifted=True, sense=pair)
        raw["version"] = identity["version"]
    require(all(raw[k] == v for k,v in identity.items()) and set(raw["nets"]) == {net},
            "changed finite-volume identity")
    data = raw["nets"][net]
    require(data["injection_A"] == read(load_path)[net] and data["complete"],
            "unresolved transfer "+str([r.get("error") for r in data["samples"]]))
    grid = [(p, tuple(phase)) for p in pitches for phase in fv8.PHASES]
    require([(r["pitch_mm"],tuple(r["phase"])) for r in data["samples"]] == grid, "unmatched grid")
    result = []
    for r in data["samples"]:
        require(tuple(r["sense"]) == tuple(pair) and 0 < r["loss_W"] < math.inf
                and all(0 <= r[k] < 1e-7 for k in ("kcl_relative", "energy_relative",
                    "reverse_kcl_relative", "reverse_energy_relative", "reciprocity_relative_to_bound")),
                "invalid transfer diagnostics")
        delta = r["port_V"][pair[0]] - r["port_V"][pair[1]]
        require(delta == r["sense_V"] and math.isfinite(delta), "inconsistent signed voltage")
        result.append(dict(r, signed_V=delta, reverse_V=r["reverse_ohm"]*r["active_A"]))
    return result, reused


def collect(root, out):
    out.mkdir(parents=True)
    wall, cpu = time.perf_counter(), time.process_time()
    records = []
    for info,source,load_path,known in cases(root):
        k, name, n = info["key"], info["choice"], info["net"]
        s = Snapshot(source)
        require(s.saved.board_sha256 == info["board_sha256"] and not s.connectivity["possible_shorts"]
                and not s.connectivity["split_nets"], "unresolved saved geometry")
        pair = (info["positive"], info["negative"])
        record = dict(info)
        try:
            rows = record["fem"] = []
            for i,h in enumerate(PITCHES):
                sample = finite_element(s, n, info["injection_A"], pair, h)
                if i < 2:
                    require(all(math.isclose(sample[m], known[m+"/"+n][i], rel_tol=1e-7)
                                for m in ("loss_W","drop_V")), "unmatched drive result")
                sample["repeated"] = any(r["mesh_sha256"] == sample["mesh_sha256"] for r in rows)
                rows.append(sample)
            cache = root/"fv-cards"/(k+"-start-transfer.json") if name == "input" else None
            record["fv"],record["reused"] = cartesian(source, load_path, pair, n, CASES[k][-1], cache)
        except (ValueError, ArithmeticError) as exc:
            record["error"] = str(exc)
        write(out/(k+"-"+name+".json"), record)
        records.append(record)
        print(k, name, round(time.perf_counter()-wall, 2), record.get("error","ok"), flush=True)
    write(out/"records.json", records)
    write(out/"run.json", dict(wall_s=time.perf_counter()-wall, cpu_s=time.process_time()-cpu,
                                fv_sha256=digest(Path(fv8.__file__))))
    return records


def polarity(values):
    if min(values) > 0:
        return "positive"
    if max(values) < 0:
        return "negative"
    return "zero" if min(values) == max(values) == 0 else "uncertain"


def magnitude(values):
    # A signed interval reaching both sides of zero permits zero offset.
    lower = 0. if min(values) <= 0 <= max(values) else min(map(abs, values))
    return lower, max(map(abs, values))


def direction(a,b):
    if max(b) < min(a):
        return "lower"
    if min(b) > max(a):
        return "higher"
    return "same" if (min(a), max(a)) == (min(b), max(b)) else "overlap"


def offsets(r):
    if "error" in r:
        return {}
    fv = [v["signed_V"] for v in r["fv"]]
    samples = dict(fv=fv)
    for i,key in enumerate(("fem", "fem_refined")):
        rows = r["fem"][i:i+2]
        if len(rows) == 2 and not any(v["repeated"] for v in rows):
            samples[key] = [v["signed_V"] for v in rows]
    if "fem" in samples:
        samples["envelope"] = samples["fem"] + fv
    return samples


def score(records, out):
    lookup = {(r["key"],r["choice"]):r for r in records}
    require(len(lookup) == len(records) == len(CASES)*3, "missing or duplicate boards")
    comparisons = []
    for key in CASES:
        for a,b in combinations(("input", "trial-01", "trial-02"),2):
            left,right = lookup[key,a],lookup[key,b]
            require(all(left[k] == right[k] for k in ("net","positive","negative","injection_A")),
                    "different drive or polarity")
            x,y = offsets(left),offsets(right)
            views = {}
            for k in ("fem","fem_refined","fv","envelope"):
                if k not in x or k not in y:
                    views[k] = dict(error="unresolved or repeated mesh")
                    continue
                views[k] = dict(signed=direction(x[k],y[k]),
                                magnitude=direction(magnitude(x[k]),magnitude(y[k])),
                                polarities=[polarity(x[k]),polarity(y[k])])
            comparisons.append(dict(key=key, before=a, after=b, **views))
    write(out/"pairs.json", comparisons)
    stats = []
    for r in records:
        info = dict(key=r["key"], choice=r["choice"])
        if "error" in r:
            stats.append(dict(info,error=r["error"]))
            continue
        fv = [v["signed_V"] for v in r["fv"]]
        fine = math.fsum(fv[-2:])/2
        stats.append(dict(info, fv_finest_mean_V=fine, fv_phase_span_V=abs(fv[-1]-fv[-2]),
                          fv_pitch_change_V=fine-math.fsum(fv[:2])/2,
                          fem_minus_fv_V=[v["signed_V"]-fine if not v["repeated"] else None
                                          for v in r["fem"]],
                          signs={k:polarity(v) for k,v in offsets(r).items()},
                          max_reciprocity={m:max(v["reciprocity_relative_to_bound"] for v in r[m])
                                           for m in ("fem","fv")}))
    write(out/"summary.json",stats)
    return comparisons


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="R8 archive containing host8, fv-cards and data")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    rows = collect(args.root, args.out)
    score(rows, args.out)
    if any("error" in r for r in rows):
        raise SystemExit(2)
