# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What rail clear's part moves could gain: for each narrow rail corridor of a stored output (its finish zones
stripped, as the board is when rail clear runs), the power pass's rail loss with the corridor's foreign tracks
dropped (route), each free part dropped with its nets' copper in the corridor (move), all its free parts dropped, and
everything foreign dropped (both). A physics screen, no routing.

    exp_move_screen.py BOARD_ID METHOD_ID OUT_DIR [MAX_CORRIDORS]

Writes OUT_DIR/BOARD_ID.json {board, base_mW, corridors: [{net, dW, route, parts: {ref: mW}, all_parts, both}]}.
"""
import gzip, json, os, shutil, sys, tempfile, traceback
from pathlib import Path

here = Path(__file__).resolve()
sys.path[:0] = [str(here.parents[4] / "haslam/src"), str(here.parents[4] / "tools/haslamres")]
import haslamres as H                                       # noqa: E402
from haslam.board import pcbnew_io                          # noqa: E402
from haslam.board.kicad_file import load                    # noqa: E402
from haslam.place import power_room as PR                   # noqa: E402
from haslam.route import power_repair, rail_clear as RC     # noqa: E402

bid, method, out = sys.argv[1], sys.argv[2][:12], Path(sys.argv[3])
cap = int(sys.argv[4]) if len(sys.argv) > 4 else 8
out.mkdir(parents=True, exist_ok=True)
row = H.corpus_rows()[bid]
res = dict(board=bid, method=method, corridors=[])
runs = [(d, r) for d, r in H.board_runs(bid) if r["method_id"][:12] == method and (d / "output.kicad_pcb.gz").exists()]
try:
    d, r = sorted(runs, key=lambda x: (x[1].get("attempt") or 0))[0]
    res["run"] = d.name
    with tempfile.TemporaryDirectory(dir=os.environ.get("HASLAMQ_SCRATCH")) as t:
        raw, p = Path(t) / "raw.kicad_pcb", Path(t) / "board.kicad_pcb"
        with gzip.open(d / "output.kicad_pcb.gz", "rb") as f, open(raw, "wb") as g:
            shutil.copyfileobj(f, g)
        mid = Path(t) / "mid.kicad_pcb"
        power_repair.strip_zones(raw, mid, prefix="haslam-pc:")
        power_repair.strip_zones(mid, p, prefix="haslam-ref:")
        for e in ("kicad_pro", "kicad_dru"):
            q = H.CORPUS / row["path"] / f"board.{e}"
            if q.exists():
                shutil.copy(q, p.with_suffix("." + e))
        q0, pc = RC.measure(p)
        res["base_mW"] = round(q0, 4)
        rails = pc.power | pc.ground
        held = PR.context(load(p, rules=True), loops=False).fixed
        listing = pcbnew_io.edit_routing(p, Path(t) / "listing.kicad_pcb")["routing"]
        cands = RC.corridors(pc)
        res["n_corridors"] = len(cands)
        res["with_parts"] = sum(1 for c in cands if c["fps"])
        # the corridors with parts in them first: what this screen is for
        for c in sorted(cands, key=lambda c: (not c["fps"], -c["dW"]))[:cap]:
            fr = RC.foreign(listing, c["geo"], rails, set()) if c["geo"] else []
            inside = RC.foreign(listing, c["full"], rails, set())
            free = {u: (ref, nets) for u, (ref, nets) in c["fps"].items() if ref not in held}
            e = dict(net=c["net"], dW=round(c["dW"], 4), layers=sorted(c["full"]),
                     held=sorted(ref for ref, _n in c["fps"].values() if ref in held))
            e["route"] = round(q0 - RC.measure(p, drop={x["uuid"] for x in fr})[0], 4) if fr else 0.0
            e["parts"] = {}
            for u, (ref, nets) in free.items():
                e["parts"][ref] = round(q0 - RC.measure(p, drop={x["uuid"] for x in inside if x["net"] in nets},
                                                        drop_fps={u})[0], 4)
            if len(free) > 1:
                nets = set().union(*(n for _r, n in free.values()))
                e["all_parts"] = round(q0 - RC.measure(p, drop={x["uuid"] for x in inside if x["net"] in nets},
                                                       drop_fps=set(free))[0], 4)
            if free:
                e["both"] = round(q0 - RC.measure(p, drop={x["uuid"] for x in inside} | {x["uuid"] for x in fr},
                                                  drop_fps=set(free))[0], 4)
            res["corridors"].append(e)
except Exception as e:  # noqa: BLE001
    res["error"] = f"{type(e).__name__}: {e}"[:300]
    res["tb"] = traceback.format_exc()[-1500:]
(out / f"{bid}.json").write_text(json.dumps(res))
print(json.dumps(res)[:600])
