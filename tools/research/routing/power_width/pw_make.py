# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""pw_make.py SCAN.jsonl OUTROOT: one testbed task per board with wide nets.

OUTROOT/<id>/in/board.kicad_pcb (+ .kicad_pro, .kicad_prl): the route task's input (human placement, no tracks), with
each wide net assigned to a net class PW_<w> whose track width is the human's trunk width w (scan's w_h), other class
fields as the project's Default. OUTROOT/<id>/nets.json: {net: {w_h, i_max}}, i_max = IPC-2221 current of w_h at
10 C rise on an outer 35 um layer (the current the human sized the net for). OUTROOT/<id>/reference.kicad_pcb links
the human routing."""
import json, os, shutil, sys
from pathlib import Path

def ipc_current(w_mm, rise=10.0, cu_um=35.0, outer=True):
    area = (w_mm / 0.0254) * (cu_um / 25.4)          # mil^2
    return (0.048 if outer else 0.024) * rise ** 0.44 * area ** 0.725

root = Path(sys.argv[2])
for line in open(sys.argv[1]):
    r = json.loads(line)
    if "err" in r or not r["wide"]:
        continue
    d = Path(r["dir"]); o = root / r["id"]; (o / "in").mkdir(parents=True, exist_ok=True)
    for f in ("board.kicad_pcb", "board.kicad_prl"):
        shutil.copy(d / "route/input" / f, o / "in" / f)
    pro = json.loads((d / "route/input/board.kicad_pro").read_text())
    ns = pro.setdefault("net_settings", {})
    classes = ns.setdefault("classes", [])
    base = next((c for c in classes if c.get("name") == "Default"), classes[0] if classes else {"name": "Default"})
    have = {c["name"] for c in classes}
    asg = ns.get("netclass_assignments") or {}
    nets = {}
    for n, v in r["wide"].items():
        w = round(v["w_h"], 3); cn = f"PW_{w:.3f}"
        if cn not in have:
            c = dict(base); c["name"] = cn; c["track_width"] = w
            c["priority"] = -1000          # KiCad 10: the lowest number wins a composite class
            classes.append(c); have.add(cn)
        asg[n] = cn
        nets[n] = {"w_h": w, "i_max": round(ipc_current(w), 4), "zone": v["zone"], "L_h": v["L"]}
    ns["netclass_assignments"] = asg
    # a pattern naming a wide net exactly would add its class to the composite
    ns["netclass_patterns"] = [q for q in (ns.get("netclass_patterns") or []) if q.get("pattern") not in nets]
    (o / "in/board.kicad_pro").write_text(json.dumps(pro, indent=2))
    (o / "nets.json").write_text(json.dumps({"w_s": r["w_s"], "nets": nets}, indent=1))
    ref = o / "reference.kicad_pcb"
    if not ref.exists(): os.symlink(d / "reference/board.kicad_pcb", ref)
    print(r["id"], len(nets))
