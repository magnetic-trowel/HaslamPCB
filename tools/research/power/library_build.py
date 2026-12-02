# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the per-chip stage library (PST11) from the local board corpus.

1. Scan every corpus board's file for the common controllers' part numbers (CONTROLLERS).
2. Per hit board: load it, recognise its commutation cells (haslam.circuit.brief), extract one template per cell
   (haslam.stage.library.extract), and grade it by the corpus's stored DRC (drc.json, as saved):
   `board` = the board carries the manifest tag drc-clean; `stage` = no DRC error and no unconnected item inside the
   stage window (members' courtyard hull + 3 mm); `dirty` otherwise (counted, not written).
3. Near-duplicates: boards with equal file sha256 or a corpus fingerprint Jaccard >= 0.75
   (docs/research/data/board-corpus.md#near-duplicate-removal) form a cluster; one board per cluster is kept
   (board tier first, then most templates, then id).
4. Write <out>/lib/<part>.jsonl (every recognised cell, keyed by its controller's part key or pinout class),
   <out>/summary.json and <out>/summary.md (controller, boards, projects, cells, templates per tier).

The library is local data (third-party layouts): never committed. Parsing only; ~30 s on 8 processes.

    python tools/research/power/library_build.py --out /var/tmp/$USER/pst-library [--copy-to DIR] [-j 8]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import os
import re
import shutil
import sys
import time
import traceback
from collections import defaultdict
from pathlib import Path

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))
CONTROLLERS = ["XL4015", "MP1584", "LM2596", "TPS5430", "TPS54331", "TPS563200", "TPS562200", "AP63203", "AP63205",
               "MP2307", "MT3608", "TPS61023", "LMR33630", "LMR14030", "SY8089", "RT8059", "TLV62569", "TPS62130",
               "LTC3115", "MAX17501", "MP2359", "AOZ1282", "TPS5450"]
RX = re.compile("|".join(CONTROLLERS).encode())
ENV_DEPENDENT_CHECKS = ("lib_footprint_issues", "lib_footprint_mismatch")   # as haslambench.tools.summarize_drc


def project_key(row):
    repo = (row.get("repo") or "").strip().lower().rstrip("/")
    repo = re.sub(r"\.git$", "", re.sub(r"^https?://(www\.)?", "", repo))
    return repo or f"{row.get('collection')}:{row['id']}"


def _scan(bid):
    p = CORPUS / "boards" / bid / "board.kicad_pcb"
    try:
        data = p.read_bytes()
    except OSError:
        return bid, None, None
    m = RX.search(data)
    return bid, bool(m), hashlib.sha256(data).hexdigest() if m else None


def _drc_points(bid):
    """Positions of DRC errors and unconnected items in the stored report."""
    try:
        d = json.load(open(CORPUS / "boards" / bid / "drc.json"))
    except (OSError, ValueError):
        return None
    pts = []
    for v in d.get("violations", []):
        if v.get("type") in ENV_DEPENDENT_CHECKS or v.get("severity") != "error":
            continue
        pts += [(it["pos"]["x"], it["pos"]["y"], v.get("type")) for it in v.get("items", []) if "pos" in it]
    for v in d.get("unconnected_items", []):
        pts += [(it["pos"]["x"], it["pos"]["y"], "unconnected") for it in v.get("items", []) if "pos" in it]
    return pts


def _board(args):
    bid, row = args
    from shapely.geometry import Point
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import library as LB
    t0 = time.time()
    try:
        b = load(str(CORPUS / "boards" / bid / "board.kicad_pcb"))
        br = build(b, facts=False)
    except Exception as e:  # noqa: BLE001
        return dict(id=bid, error=f"load/brief: {type(e).__name__}: {e}"[:300])
    clean = "drc-clean" in (row.get("tags") or [])
    pts = None if clean else _drc_points(bid)
    by = {f.uuid: f for f in b.footprints}
    out, errs = [], []
    for c in br.get("structures") or []:
        if c.get("kind") != "commutation_cell":
            continue
        try:
            if clean:
                tier, why = "board", None
            else:
                fps = [by[u] for u in [LB.anchor_of(c)] + [u for _r, u in LB.member_roles(b, c)] if u in by]
                win = unary_union([LB._court(f) for f in fps]).convex_hull.buffer(LB.WINDOW_MM)
                bad = [t for x, y, t in (pts or []) if win.contains(Point(x, y))]
                tier, why = ("stage", None) if pts is not None and not bad else \
                    ("dirty", sorted(set(bad)) or ["no drc.json"])
            t = LB.extract(b, c, dict(board_id=bid, project=project_key(row), repo=row.get("repo"),
                                      collection=row.get("collection"), license_tier=row.get("license_tier"),
                                      pcb_sha256=row.get("pcb_sha256"), drc_tier=tier, drc_errors_in_window=why))
            out.append(t)
        except Exception as e:  # noqa: BLE001
            errs.append(f"{c.get('id')}: {type(e).__name__}: {e} {traceback.format_exc(limit=2)[-300:]}")
    return dict(id=bid, templates=out, errors=errs, features=sorted(LB.board_features(b)),
                seconds=round(time.time() - t0, 2))


def _clusters(boards, sha):
    """Union-find over equal sha256 or exact feature Jaccard >= the corpus threshold."""
    from haslam.stage.library import NEARDUP_JACCARD, jaccard
    ids = sorted(boards)
    parent = {i: i for i in ids}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    fs = {i: set(boards[i]["features"]) for i in ids}
    for a in range(len(ids)):
        for b_ in range(a + 1, len(ids)):
            i, j = ids[a], ids[b_]
            if (sha.get(i) and sha.get(i) == sha.get(j)) or jaccard(fs[i], fs[j]) >= NEARDUP_JACCARD:
                parent[find(i)] = find(j)
    cl = defaultdict(list)
    for i in ids:
        cl[find(i)].append(i)
    return list(cl.values())


def family(part):
    for c in CONTROLLERS:
        if part and c in part.upper():
            return c
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=f"/var/tmp/{os.environ.get('USER', 'user')}/pst-library")
    ap.add_argument("--copy-to", default="", help="also copy lib/ and the summaries here")
    ap.add_argument("--ids", default="", help="file of board ids to use instead of scanning the corpus")
    ap.add_argument("-j", type=int, default=8)
    a = ap.parse_args(argv)
    out = Path(a.out)
    rows = {}
    for line in open(CORPUS / "manifest.jsonl"):
        r = json.loads(line)
        rows[r["id"]] = r
    t0 = time.time()
    sha = {}
    with mp.Pool(a.j) as pool:
        if a.ids:
            ids = [x.strip() for x in open(a.ids) if x.strip()]
        else:
            ids = []
            for bid, hit, h in pool.imap_unordered(_scan, sorted(rows), chunksize=32):
                if hit:
                    ids.append(bid)
                    sha[bid] = h
        print(f"{len(ids)} boards with a listed controller ({time.time() - t0:.0f} s)", file=sys.stderr)
        res = {}
        for r in pool.imap_unordered(_board, [(i, rows[i]) for i in sorted(ids)], chunksize=1):
            res[r["id"]] = r
    print(f"parsed in {time.time() - t0:.0f} s", file=sys.stderr)
    ok = {i: r for i, r in res.items() if "error" not in r}
    keep, dropped = set(), {}
    for cl in _clusters(ok, sha):
        def rank(i):
            ts = ok[i]["templates"]
            return (-sum(t["source"]["drc_tier"] == "board" for t in ts),
                    -sum(t["source"]["drc_tier"] != "dirty" for t in ts), -len(ts), i)
        cl = sorted(cl, key=rank)
        keep.add(cl[0])
        for i in cl[1:]:
            dropped[i] = cl[0]
    lib = out / "lib"
    if lib.exists():
        shutil.rmtree(lib)
    lib.mkdir(parents=True)
    from haslam.stage.library import template_key
    files = defaultdict(list)
    stats = defaultdict(lambda: dict(boards=set(), projects=set(), cells=0, board=0, stage=0, dirty=0,
                                     tmpl_boards=set(), tmpl_projects=set()))
    for i in sorted(keep):
        for t in ok[i]["templates"]:
            part = t["controller"]["part"]
            fam = family(part) or "other"
            for key in (fam, "ALL"):
                s = stats[key]
                s["boards"].add(i)
                s["projects"].add(t["source"]["project"])
                s["cells"] += 1
                s[t["source"]["drc_tier"]] += 1
                if t["source"]["drc_tier"] != "dirty":
                    s["tmpl_boards"].add(i)
                    s["tmpl_projects"].add(t["source"]["project"])
            if t["source"]["drc_tier"] != "dirty":
                files[template_key(t)].append(t)
    for k, ts in files.items():
        with open(lib / f"{k}.jsonl", "w") as fh:
            for t in ts:
                fh.write(json.dumps(t, separators=(",", ":")) + "\n")
    order = CONTROLLERS + ["other", "ALL"]
    table = []
    for k in order:
        s = stats.get(k)
        if s is None:
            table.append(dict(controller=k, boards=0, projects=0, cells=0, templates=0, board_tier=0, stage_tier=0,
                              dirty=0, template_boards=0, template_projects=0))
            continue
        table.append(dict(controller=k, boards=len(s["boards"]), projects=len(s["projects"]), cells=s["cells"],
                          templates=s["board"] + s["stage"], board_tier=s["board"], stage_tier=s["stage"],
                          dirty=s["dirty"], template_boards=len(s["tmpl_boards"]),
                          template_projects=len(s["tmpl_projects"])))
    summary = dict(built=time.strftime("%Y-%m-%d %H:%M"), corpus=str(CORPUS), hit_boards=len(ids),
                   parse_errors={i: r["error"] for i, r in res.items() if "error" in r},
                   extract_errors={i: r["errors"] for i, r in ok.items() if r["errors"]},
                   near_duplicates_dropped=dropped, kept_boards=len(keep), files=len(files), table=table,
                   seconds=round(time.time() - t0, 1))
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    cols = ["controller", "boards", "projects", "cells", "templates", "board_tier", "stage_tier", "dirty",
            "template_boards", "template_projects"]
    md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    md += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in table]
    (out / "summary.md").write_text(
        f"# PST11 stage library ({summary['built']})\n\nhit boards {len(ids)}, kept after near-duplicate removal "
        f"{len(keep)}, dropped {len(dropped)}, parse errors {len(summary['parse_errors'])}, files {len(files)}.\n"
        "cells/templates: every commutation cell on the kept boards, by its controller's family; templates = "
        "board tier (board drc-clean) + stage tier (no DRC error or unconnected item in the stage window).\n\n"
        + "\n".join(md) + "\n")
    print((out / "summary.md").read_text())
    if a.copy_to:
        dst = Path(a.copy_to)
        dst.mkdir(parents=True, exist_ok=True)
        if (dst / "lib").exists():
            shutil.rmtree(dst / "lib")
        shutil.copytree(lib, dst / "lib")
        for f in ("summary.json", "summary.md"):
            shutil.copy(out / f, dst / f)


if __name__ == "__main__":
    main()
