# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import sys, json
from pathlib import Path
from haslam.route.power_copper import PowerCopper
from haslam.physics import operating_copper as op
import itertools

pc = PowerCopper(Path(sys.argv[1]), {}, log=lambda *a, **kw: None)
b = pc.board
ports = {}
for fps in pc.sp.pads_by_fp.values():
    for p in fps:
        if p.kind == "pad" and isinstance(p.owner, tuple):
            ports.setdefault(p.net, []).append(
                (f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers)
            )
specs = json.load(open(sys.argv[2]))["nets"]
rows = []
for vin, hz, vout in itertools.product(
    (12, 48, 120, 240), (0, 50, 60, 400), (5.1, 9, 12, 20)
):
    row = dict(vin=vin, hz=hz, vout=vout, nets={})
    for name, s in specs.items():
        entry = dict(s)
        if name in ("VIN", "PGND"):
            entry.update(amps=3 * vout / (vin * 0.9), hz=hz)
        res = op.evaluate(
            entry,
            name,
            b.tracks,
            b.vias,
            ports[name],
            pc.fills.get(name) or {},
            entry["injections"],
            pitch=0.125,
        )
        assert res["resistance_model"] == "sheet", res
        row["nets"][name] = {
            k: res[k] for k in ("loss_w", "drop_mv", "hot_rise_c", "physics_fail")
        }
    rows.append(row)
Path(sys.argv[3]).write_text(json.dumps(rows))
