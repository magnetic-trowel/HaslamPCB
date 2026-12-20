# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""bench.py on stored routed outputs of corpus boards: one board, every variant, one JSON line each.

    corpus_bench.py SRC_ROOT BOARD_ID VARIANTS_JSON OUT_DIR [--method c55ff7cd]

The routed board is the stored output of METHOD (default: the raw Freerouting fork, no power pass) with the corpus
board's own .kicad_pro/.kicad_dru beside it. VARIANTS_JSON: {"name": {power_copper options}}. Writes
OUT_DIR/BOARD_ID.json: {variant: bench.score() result}. KiCad-free (synthetic export info, stored fills): ranks
variants; a sprint decides.
"""
import gzip, json, os, shutil, sys, tempfile, time, traceback
from pathlib import Path

src = Path(sys.argv[1]).resolve()
bid, variants, out_dir = sys.argv[2], json.loads(Path(sys.argv[3]).read_text()), Path(sys.argv[4])
method = sys.argv[sys.argv.index("--method") + 1] if "--method" in sys.argv else "c55ff7cd"
sys.path[:0] = [str(src / "tools/haslamres"), str(src / "tools/research/routing/copper_bench")]
sys.argv = [sys.argv[0], str(src), "auto"]
import haslamres as H          # noqa: E402
import bench as B              # noqa: E402

out_dir.mkdir(parents=True, exist_ok=True)
row = H.corpus_rows()[bid]
runs = [d for d, r in H.board_runs(bid) if r["method_id"][:8] == method[:8] and (d / "output.kicad_pcb.gz").exists()]
res = {}
with tempfile.TemporaryDirectory(dir=os.environ.get("HASLAMQ_SCRATCH")) as tmp:
    p = Path(tmp) / "routed.kicad_pcb"
    if runs:
        with gzip.open(runs[0] / "output.kicad_pcb.gz", "rb") as f, open(p, "wb") as g:
            shutil.copyfileobj(f, g)
        for e in ("kicad_pro", "kicad_dru"):
            q = H.CORPUS / row["path"] / f"board.{e}"
            if q.exists():
                shutil.copy(q, p.with_suffix("." + e))
        B.BOARDS[bid] = str(p)
        for name, opts in variants.items():
            B.VARIANTS[name] = opts
            t = time.time()
            try:
                res[name] = B.score(bid, name)
            except Exception as e:  # noqa: BLE001
                res[name] = dict(error=f"{type(e).__name__}: {e}", tb=traceback.format_exc()[-2000:],
                                 secs=round(time.time() - t, 1))
    else:
        res["error"] = f"no stored output of method {method}"
(out_dir / f"{bid}.json").write_text(json.dumps(dict(board=bid, run=str(runs[0]) if runs else None, variants=res)))
print(json.dumps({k: {kk: v.get(kk) for kk in ("loss_mW", "fails", "violations", "secs", "error")}
                  for k, v in res.items() if isinstance(v, dict)}))
