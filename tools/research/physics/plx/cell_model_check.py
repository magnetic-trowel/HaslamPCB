# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the placer's hot-loop closed forms against the evaluator's field window on human-routed boards.

    cell_model_check.py OUT.jsonl BOARD_DIR [BOARD_DIR ...]     (each holds board.kicad_pcb; run from haslam/, KiCad env)

Per commutation cell: the placer's L at the board's own (human) placement under Knobs.cell_parallel parallel, nearest and
mutual, the per-cap loops, the overshoot budget and the careful L_c; and the cell window's L (haslam.excite.cellquote,
0.125 mm, the human copper). One JSON line per cell (or one error line per board)."""
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path


def check(d, tmp):
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.place.stubs import make_terms
    src = Path(d) / "board.kicad_pcb"
    work = Path(tmp) / Path(d).name
    work.mkdir(parents=True, exist_ok=True)
    p = work / "board.kicad_pcb"
    shutil.copy2(src, p)
    for ext in (".kicad_pro", ".kicad_dru"):
        if (Path(d) / f"board{ext}").exists():
            shutil.copy2(Path(d) / f"board{ext}", work / f"board{ext}")
    b = load(p)
    br = build(b, facts=False)
    if not any(s.get("kind") == "commutation_cell" for s in br["structures"]):
        return [dict(board=Path(d).name, cells=0)]
    poses = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in b.footprints}
    rows = {}
    for mode in ("parallel", "nearest", "mutual"):
        for careful in ((False, True) if mode == "parallel" else (False,)):
            kn = dict(cell_parallel=mode)
            if careful:
                kn["cell_budget"] = "careful"
            t, _ = make_terms(b, br, barrier=0.0, **kn)
            t.total(poses)
            for r in t.breakdown(poses):
                if r.get("kind") != "commutation":
                    continue
                row = rows.setdefault(r["id"], dict(board=Path(d).name, cell=r["id"], footprints=len(b.footprints)))
                if careful:
                    s = next(x for x in t.structs if x.id == r["id"])
                    row["L_careful_nH"] = s.info.get("L_careful")
                    row["alloc_careful_nH"] = s.alloc.value
                    continue
                row[f"L_{mode}_nH"] = r["value"]
                if mode == "parallel":
                    s = next(x for x in t.structs if x.id == r["id"])
                    row["alloc_nH"] = s.alloc.value
                    row["caps"] = {lab: round(c.value(t.st), 3) for lab, c in zip(s.labels, s.comps)}
    t0 = time.time()
    # the field window at the evaluator's code (FIELD_SRC: a checkout of the physics evaluator's haslam commit)
    import subprocess
    qo = work / "quote.json"
    env = dict(os.environ, PYTHONPATH=os.environ["FIELD_SRC"], OMP_NUM_THREADS="1")
    subprocess.run([sys.executable, "-m", "haslam.excite.cellquote", str(p), "-o", str(qo)], env=env, check=True,
                   capture_output=True, timeout=7200)
    q = json.loads(qo.read_text())
    q = q.get("rows", q) if isinstance(q, dict) else q
    for r in q:
        cid = r.get("source") or r.get("cell")
        cid = cid.replace("cell:cell:", "cell:") if cid else cid
        row = rows.get(cid)
        if row is None:
            continue
        row.update(field_state=r.get("state"), L_field_nH=r.get("L_nH"), field_pitch=r.get("pitch"),
                   field_s=r.get("seconds"))
    for row in rows.values():
        row["quote_s"] = round(time.time() - t0, 1)
    return list(rows.values())


def main():
    out = sys.argv[1]
    tmp = os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp(prefix="cmc-")
    with open(out, "a") as fh:
        for d in sys.argv[2:]:
            try:
                rows = check(d, tmp)
            except Exception as e:  # noqa: BLE001
                rows = [dict(board=Path(d).name, error=f"{type(e).__name__}: {e}"[:400], tb=traceback.format_exc()[-800:])]
            for r in rows:
                fh.write(json.dumps(r) + "\n")
            fh.flush()


if __name__ == "__main__":
    main()
