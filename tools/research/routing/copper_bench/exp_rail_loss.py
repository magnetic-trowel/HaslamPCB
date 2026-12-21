# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Total rail loss of an experiment's stored outputs, by the power pass's own physics (haslam.route.rail_clear.measure:
copper_opt's selected loss on every optimized rail of the finished board), per board, method and attempt.

    exp_rail_loss.py BOARD_ID METHOD_ID[,METHOD_ID...] OUT_DIR

Needs KiCad (the pass's export and fills). Writes OUT_DIR/BOARD_ID.json {board, runs: [{method, attempt, loss_mW}]}.
"""
import gzip, json, os, shutil, sys, tempfile, traceback
from pathlib import Path

here = Path(__file__).resolve()
sys.path[:0] = [str(here.parents[4] / "haslam/src"), str(here.parents[4] / "tools/haslamres")]
import haslamres as H                      # noqa: E402
from haslam.route.rail_clear import measure  # noqa: E402

bid, methods, out = sys.argv[1], sys.argv[2].split(","), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
row = H.corpus_rows()[bid]
res = dict(board=bid, runs=[])
for d, r in H.board_runs(bid):
    if r["method_id"][:12] not in [m[:12] for m in methods] or not (d / "output.kicad_pcb.gz").exists():
        continue
    rec = dict(method=r["method_id"][:12], run=d.name, attempt=r.get("attempt"))
    try:
        with tempfile.TemporaryDirectory(dir=os.environ.get("HASLAMQ_SCRATCH")) as t:
            p = Path(t) / "board.kicad_pcb"
            with gzip.open(d / "output.kicad_pcb.gz", "rb") as f, open(p, "wb") as g:
                shutil.copyfileobj(f, g)
            for e in ("kicad_pro", "kicad_dru"):
                q = H.CORPUS / row["path"] / f"board.{e}"
                if q.exists():
                    shutil.copy(q, p.with_suffix("." + e))
            rec["loss_mW"] = round(measure(p)[0], 4)
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"[:300]
        rec["tb"] = traceback.format_exc()[-1500:]
    res["runs"].append(rec)
(out / f"{bid}.json").write_text(json.dumps(res))
print(json.dumps(res["runs"])[:500])
