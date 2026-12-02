# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Annotate an existing stage library with each template's physical context and, where the scoreboard judged its
source stage, its judged terms (PST11 adaptation, docs/topics/architecture/power-stage-human-parity.md).

    library_annotate.py LIB_IN LIB_OUT [--p0 DIR ...] [-j 4]

For every template in LIB_IN/*.jsonl: `context` = haslam.stage.library.context(source board, cell) (stackup in
physical terms seen from the anchor's side, the stage's operating point from the ledger), and `judged` = the human
arm's cost_W, limit_u and loop L/R from the P0 scoreboard rows (DIR/<board>.human.jsonl) when the source board was
scored. Writes LIB_OUT/<part>.jsonl (same file names); LIB_IN is not changed. Library data stays local.
"""
import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))


def _judged(p0_dirs, board_id, cell_id):
    for d in p0_dirs:
        f = Path(d) / f"{board_id}.human.jsonl"
        if not f.exists():
            continue
        for line in open(f):
            r = json.loads(line)
            if r.get("arm") != "human" or "error" in r:
                continue
            c = (r.get("cells") or {}).get(cell_id)
            if c and c.get("cost_W") is not None:
                row = c.get("cell_row") or {}
                return dict(cost_W=c["cost_W"], limit_u=c.get("limit_u"), L_loop_nH=row.get("L_loop_nH"),
                            R_loop_mohm=row.get("R_loop_mohm"), source=str(f))
    return None


def _one(args):
    t, p0_dirs = args
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage.library import context
    s = t.get("source") or {}
    try:
        b = load(str(CORPUS / "boards" / s["board_id"] / "board.kicad_pcb"))
        cell = next(c for c in build(b, facts=False).get("structures") or [] if c.get("id") == s.get("cell_id"))
        t["context"] = context(b, cell)
    except Exception as e:  # noqa: BLE001
        t["context"] = dict(error=f"{type(e).__name__}: {e}"[:200])
    t["judged"] = _judged(p0_dirs, s.get("board_id"), s.get("cell_id")) or t.get("judged")
    return t


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lib_in")
    ap.add_argument("lib_out")
    ap.add_argument("--p0", action="append", default=[], help="scoreboard output dir with <board>.human.jsonl")
    ap.add_argument("-j", type=int, default=4)
    a = ap.parse_args(argv)
    out = Path(a.lib_out)
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(Path(a.lib_in).glob("*.jsonl"))
    work = [(f.name, json.loads(line)) for f in files for line in open(f) if line.strip()]
    with ProcessPoolExecutor(max_workers=a.j) as pool:
        done = list(pool.map(_one, [(t, a.p0) for _n, t in work]))
    by_file = {}
    for (name, _t), t in zip(work, done):
        by_file.setdefault(name, []).append(t)
    for name, ts in by_file.items():
        with open(out / name, "w") as fh:
            for t in ts:
                fh.write(json.dumps(t) + "\n")
    n_ctx = sum(1 for t in done if "error" not in (t.get("context") or {}))
    n_j = sum(1 for t in done if t.get("judged"))
    print(f"{len(done)} templates: context {n_ctx}, judged {n_j} -> {out}")


if __name__ == "__main__":
    main()
