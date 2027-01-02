# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplemental reciprocal measurements of a disputed shared return.

Run sheet and cut-face models in separate environments on unmodified
receipts. Keep both outcomes including disagreement. Never reclassify a
primary measurement or count a repeated mesh as evidence of convergence.
"""
from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import resource
import time


def read(path):
    return json.loads(path.read_bytes())


def pins(signal):
    def legs(side):
        pairs = signal[side]
        ports = {k: (a, b) for k, a, b in pairs}
        if len(ports) != len(pairs) or any(x == y for x, y in ports.values()):
            raise ValueError("invalid loop")
        return ports
    drive, sense = legs("drive"), legs("receiver")
    common = sorted(drive.keys() & sense.keys())
    if len(common) != 1:
        raise ValueError("this diagnostic requires one shared net")
    net, = common
    return net, *drive[net], *sense[net]


def stimulus(signal):
    net, a, b, c, d = pins(signal)
    return dict(loads={net: {a: 1., b: -1.}},
                sense={"pickup": dict(net=net, positive=c, negative=d)})


def row(data, value, reverse, **other):
    if not (isfinite(value) and isfinite(reverse)):
        raise ArithmeticError("nonfinite resistance")
    return dict(data, forward_uohm=value*1e6, reverse_uohm=reverse*1e6,
                residual_uohm=abs(value-reverse)*1e6, **other)


def sheet(menu, summary, loop):
    from haslam.review.session import Session
    from haslam.physics.incremental import quadratures
    for label, f in menu["boards"].items():
        item = Session().snapshot(Path(f)).with_refill(menu["refill_records"][label])
        if item.saved.board_sha256 != summary["board_sha256"][label]:
            raise ValueError("changed board")
        net, a, b, c, d = pins(menu["checks"]["loops"][loop])
        samples = {}
        with quadratures():
            for mm in (.5, .25, .1625, .125, .10, .08125, .0625):
                started = time.perf_counter()
                out, digests = [], []
                for x, y, u, v in ((a,b,c,d),(c,d,a,b)):
                    r = item.solve(net, {x:1.,y:-1.}, pitch=mm, _closed=True)
                    if "error" in r:
                        raise ValueError(r["error"])
                    out.append((r["pad_V"][u] - r["pad_V"][v]).real)
                    digests.append(r["mesh_sha256"])
                if digests[0] != digests[1]:
                    raise ValueError("nonreciprocal grids")
                key = digests[0]
                yield row(dict(board=label, sha256=item.saved.board_sha256, net=net, pitch_mm=mm),
                          *out, mesh=key, repeated=key in samples,
                          elements=r["sample_count"], seconds=time.perf_counter()-started)
                samples[key] = mm


def cut(menu, summary, loop, grade):
    import gates12 as g
    import dc10
    import inputs10
    binding = g.pin(grade.parent/"plan")
    records = {r["job"]: r for r in read(grade/"judgments.json")["records"]}
    found = set()
    for source, record in g.frozen(grade,grade/"audit.json"):
        label = record["arm"]
        if label not in menu["boards"]:
            continue
        check = records[record["job"]]
        sha = summary["board_sha256"][label]
        if check["file_sha"] != sha or check["arm"] != label or not check["strict"]:
            raise ValueError("different or ineligible source")
        if label in found:
            raise ValueError("repeated label")
        found.add(label)
        _, (_, board, fills) = g.entry(grade, binding, source, record)
        cfg = inputs10.inputs(source["data"],board)
        signal = cfg["loops"][loop]
        if pins(signal) != pins(menu["checks"]["loops"][loop]):
            raise ValueError("different probe")
        net, *_ = pins(signal)
        # Compare the very same registered shared-return grids. Keep the
        # outline and active-cell checks and both overlay variants.
        pitches = check["measurements"]["paired"]["probe_mm"]
        if len(set(pitches)) < 2 or dc10.mesh_sizes(board,pitches) != list(pitches):
            raise ValueError("independent pitches unavailable")
        dc = dc10.dc_study(board,fills,stimulus(signal),pitches=pitches)
        if not dc["complete"]:
            raise ArithmeticError("unresolved FV electrode")
        for key in ("rails","overlay_rails"):
            if net not in dc.get(key, {}):
                continue
            for r in dc[key][net]["samples"]:
                val = r["sense"]["pickup"]
                head = dict(board=label, sha256=sha, net=net, pitch_mm=r["pitch_mm"])
                yield row(head, val["V"], val["reverse_V"], contact=r["contact"],
                          phase=json.dumps(r["phase"]), overlay=key=="overlay_rails",
                          reciprocity=val["reciprocity"], board_seconds=dc["seconds"])
    if found != set(menu["boards"]):
        raise ValueError("incomplete panel")


def main(method, folder, output, loop, grade):
    resource.setrlimit(resource.RLIMIT_AS,(1200*1024**2,)*2)
    menu = read(folder/"bound.json")
    summary = read(folder/"screen.json")
    for k, f in menu["boards"].items():
        if sha256(Path(f).read_bytes()).hexdigest() != summary["board_sha256"][k]:
            raise ValueError("changed menu")
    series = cut(menu,summary,loop,grade) if method=="cut" else sheet(menu,summary,loop)
    rows = []
    for r in series:
        rows.append(r)
        print(r["board"], r["pitch_mm"], round(r["forward_uohm"],6), flush=True)
    with output.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("kib", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=("cut","sheet"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--loop", default="transient")
    parser.add_argument("--grade", type=Path)
    args = parser.parse_args()
    if args.method == "cut" and args.grade is None:
        parser.error("--grade is required for the independent method")
    main(**vars(args))
