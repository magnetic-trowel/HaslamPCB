# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched one-edit policies on synthetic analytical fixtures. No live agent."""
from collections import defaultdict
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from random import Random
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


def fixture(layout):
    parts = []
    for i, (net, (length, width, _)) in enumerate(layout.items()):
        for ref, x in (("A",0),("B",length+1)):
            parts.append(f'''(footprint "Test" (layer "F.Cu") (at {x} {i*4})
             (property "Reference" "{net}{ref}") (pad "1" smd rect (at 0 0)
             (size 1 1) (layers "F.Cu") (net "{net}")))''')
        parts.append(f'''(segment (start 0 {i*4}) (end {length+1} {i*4})
                         (width {width})(layer "F.Cu")(net "{net}"))''')
    return '(kicad_pcb (version 20260101)(layers (0 "F.Cu" signal)(2 "B.Cu" signal))' + ''.join(parts)+')'


def run(folder):
    import numpy as np
    from haslam_review.physics import copper_sheet as sheet
    from haslam_review.review.__main__ import inspect
    from haslam_review.review.summary import present
    rng = Random(43501)
    results = defaultdict(list)
    base, edit = folder/"base.kicad_pcb", folder/"edit.kicad_pcb"
    for _ in range(24):
        layout = {net: (rng.randint(3,15), rng.randint(2,8)/10, rng.randint(2,20)/10)
                  for net in ("X","Y","Z")}
        loads = {n: {n+"A.1":i, n+"B.1":-i} for n,(_,_,i) in layout.items()}
        base.write_text(fixture(layout))
        saved = sha256(base.read_bytes()).digest()
        width = .9
        # The task permits one change to the specified width. Exact DC oracle.
        gain = {n: i*i*1.72e-5*l/.035*(1/w-1/width) for n,(l,w,i) in layout.items()}
        for policy in ("length","diagnostics","probes"):
            sheet._solve.cache_clear()
            sheet._mesh.cache_clear()
            start = perf_counter()
            size = 0
            if policy == "length":
                choice = max(layout, key=lambda n:layout[n][0])
            else:
                review = inspect(base, loads, widths=[width] if policy == "probes" else [], refine=True)
                summary = present(review, limit=0)
                size = len(json.dumps(summary).encode())
                if policy == "probes":
                    options = {r["net"]:-r["example_width_trial"]["delta_W"] for r in summary["findings"]
                               if r["example_width_trial"]["loss_direction"] == "lower_on_both_meshes"}
                else:
                    options = {r["net"]:r["loss_W"] for r in summary["findings"]}
                choice = max(options, key=options.get)
            assert saved == sha256(base.read_bytes()).digest()
            l, _, i = layout[choice]
            edit.write_text(fixture({**layout, choice:(l,width,i)}))
            edited = sha256(edit.read_bytes()).digest()
            sheet._solve.cache_clear()
            sheet._mesh.cache_clear()
            verified = inspect(edit, loads, refine=True)
            assert edited == sha256(edit.read_bytes()).digest()
            assert not verified["connectivity"]["possible_shorts"] and not verified["connectivity"]["split_nets"]
            for n, (length,w,amps) in layout.items():
                expected = amps**2*1.72e-5*length/(.035*w) - (gain[n] if n == choice else 0)
                r = verified["results"][n]
                for row in (r, r["refinement"]):
                    assert isclose(row["loss_W"], expected, rel_tol=1e-6)
            results[policy].append([gain[choice]/max(gain.values()), perf_counter()-start, size])
    for policy, rows in results.items():
        gain, seconds, size = np.array(rows).T
        print(policy, len(rows), int(np.isclose(gain,1).sum()), gain.mean(), np.median(seconds), np.median(size))


if __name__ == "__main__":
    if not __debug__ or not sys.flags.isolated:
        raise SystemExit("run with -I and assertions enabled")
    with TemporaryDirectory() as tmp:
        run(Path(tmp))
