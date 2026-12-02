# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthesized stage templates: a per-chip library of variants for different operating points (PST11 of
docs/topics/architecture/power-stage-human-parity.md; haslam.stage.library, "Origins and variants").

    library_synth.py plan STUDY.json OUT_DIR          the searches (sensitivity.py plan: facts per operating point,
                                                      jobs.jsonl, CPU-h); submit with haslamq submit --jobs
    library_synth.py harvest LIB_DIR CAMPAIGN...      every finished point's judged winner -> a synthesized template,
                                                      merged per layout, written to LIB_DIR/synthesized/<part>.jsonl
    library_synth.py describe LIB_DIR [--part P]      each chip's variants: origin, source, the operating points
                                                      and stackups each layout stands for, judged cost there

A builder campaign is a sensitivity.py campaign (the same STUDY.json format: per chip a library board, its cell, the
operating points to search at); its searches run through haslamq like any other. harvest reads OUT_DIR/ops.json and
OUT_DIR/runs/<point>/: a point counts only when its search finished (a pareto.json); its winner is the feasible
judged trial of least cost_W (DRC no worse than the input board, the other limits within the yardstick: search.py's
constraints), the same choice sensitivity.py report makes. A point without a feasible judged trial yields no
template (listed). Each template records the searched board and project as its source and, when the winning layout
was a library template, that template's lineage, so leave-project-out (haslam.stage.library.match) never seeds a
search with a layout that came from the target's own project. Library data stays local.
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))


def _project(board_id):
    import library_build as LBB
    man = CORPUS / "manifest.jsonl"
    if man.exists():
        for line in open(man):
            if f'"{board_id}"' in line:
                row = json.loads(line)
                if row.get("id") == board_id or row.get("board_id") == board_id:
                    return LBB.project_key(row), row
    return None, {}


def winner(recs):
    """The feasible judged trial of least cost_W (search.py's constraints), else None."""
    ok = [r for r in recs if r.get("cost_W") is not None and r.get("drc_excess", 1) == 0
          and (r.get("other_excess", 1) or 0) <= 0 and r.get("board") and os.path.exists(r["board"])]
    return min(ok, key=lambda r: r["cost_W"]) if ok else None


def judged_of(r):
    row = r.get("cell_row") or {}
    return dict(cost_W=r.get("cost_W"), emission_u=r.get("emission_u"), limit_u=r.get("limit_u"),
                terms=r.get("terms"), L_loop_nH=row.get("L_loop_nH"), R_loop_mohm=row.get("R_loop_mohm"),
                evaluator="haslam.excite.evaluate (search.py trial_judge)")


def _template_index(lib_dir):
    """{search.py layout id: template} for the templates a search could have been seeded from."""
    from haslam.stage import library as LB
    idx = {}
    for t in LB.load_library(lib_dir):
        s = t.get("source") or {}
        tid = "{}:{}".format(s.get("board_id"), s.get("cell_id"))
        if LB.origin(t) == "synthesized":
            tid = "synth:{}:{}".format(tid, LB.layout_key(t))
        idx[tid] = t
    return idx


def harvest_point(camp, row, seed_lib):
    """One finished point of a campaign -> (template or None, note)."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.intent.facts import facts_of
    from haslam.stage import library as LB
    from search import COPPER_KNOBS
    d = camp / "runs" / row["op_id"]
    if not d.exists() or not list(d.glob("*.pareto.json")):
        return None, "not finished"
    recs = [json.loads(line) for f in sorted(d.glob("*.trials.jsonl")) for line in open(f) if line.strip()]
    w = winner(recs)
    if w is None:
        return None, f"no feasible judged trial ({len(recs)} trials)"
    b = load(w["board"])
    cell = next((c for c in build(b, facts=False).get("structures") or [] if c.get("id") == row["cell"]), None)
    if cell is None:
        return None, f"cell {row['cell']} not found on the winner's board"
    fdoc = json.loads((camp / "facts" / f"{row['op_id']}.json").read_text())
    proj, mrow = _project(row["board"])
    lay = w.get("library_template") or (w.get("knobs") or {}).get("layout")
    seeded = None
    if lay and lay != "knobs":
        seeded = _template_index(seed_lib).get(lay) if seed_lib else None
        if seeded is None:
            return None, f"winning layout {lay} not found in the seed library (lineage unknown: not stored)"
    t = LB.synthesized(b, cell, source=dict(board_id=row["board"], project=proj, repo=mrow.get("repo"),
                                            collection=mrow.get("collection"), drc_tier="search"),
                       knobs=w.get("knobs") or {}, copper_keys=tuple(COPPER_KNOBS), facts=facts_of(fdoc),
                       facts_doc=fdoc, judged=judged_of(w), seeded_from=seeded,
                       run=dict(campaign=str(camp), point=row["op_id"], trial=w.get("trial"), board=w["board"],
                                values=row.get("values"), layout=lay or "knobs", rules=w.get("rules")))
    return t, f"trial {w.get('trial')} cost_W {w['cost_W']:.4g} layout {lay or 'knobs'}"


def harvest(a):
    from haslam.stage import library as LB
    lib = Path(a.lib_dir)
    seed_lib = a.seed_library or a.lib_dir
    made, notes = [], []
    for c in a.campaigns:
        camp = Path(c).resolve()
        ops = json.loads((camp / "ops.json").read_text())
        for row in ops["ops"]:
            if row.get("skipped"):
                continue
            if a.chip and row["chip"] not in a.chip:
                continue
            try:
                t, note = harvest_point(camp, row, seed_lib)
            except Exception as e:  # noqa: BLE001
                t, note = None, f"error {type(e).__name__}: {e}"[:300]
            notes.append(dict(campaign=str(camp), point=row["op_id"], stored=t is not None, note=note))
            print(f"{row['op_id']}: {'stored' if t else 'skipped'}: {note}")
            if t is not None:
                made.append(t)
    merged = LB.merge(made)
    out = lib / LB.SYNTH_DIR
    out.mkdir(parents=True, exist_ok=True)
    by_file = {}
    for t in merged:
        by_file.setdefault(LB.template_key(t), []).append(t)
    for k, ts in by_file.items():
        with open(out / f"{k}.jsonl", "w") as fh:     # rewritten from the campaigns given (pass them all)
            for t in ts:
                fh.write(json.dumps(t) + "\n")
    (out / "harvest.json").write_text(json.dumps(dict(campaigns=a.campaigns, points=notes), indent=1))
    print(f"{len(made)} winners -> {len(merged)} synthesized variants in {len(by_file)} files under {out}")
    return 0


def _fmt(x):
    return "-" if x is None else (f"{x:.3g}" if isinstance(x, float) else str(x))


def describe(a):
    from haslam.stage import library as LB
    ts = LB.load_library(a.lib_dir)
    if a.part:
        ts = [t for t in ts if LB.template_key(t) in a.part]
    for chip, vs in sorted(LB.variants(ts).items()):
        print(f"## {chip}: {len(vs)} layouts ({sum(v['origin'] == 'synthesized' for v in vs)} synthesized)")
        for v in vs:
            for p in v["points"]:
                op, st, j = p["operating"] or {}, p["stackup"] or {}, p["judged"] or {}
                print("  {:12s} {:16s} {:60.60s} V {:>6} I {:>5} f {:>8} L {:>8} | {}L h {:>6} | cost_W {}".format(
                    v["origin"], v["layout"], p.get("point") or v["source"], _fmt(op.get("V")), _fmt(op.get("I")),
                    _fmt(op.get("f")), _fmt(op.get("L_ind")), st.get("n_copper") or "?", _fmt(st.get("h_ref_mm")),
                    _fmt(j.get("cost_W"))))
    return 0


def plan(a):
    import sensitivity
    return sensitivity.plan(a)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("plan")
    p.add_argument("study")
    p.add_argument("out_dir")
    p = sp.add_parser("harvest")
    p.add_argument("lib_dir")
    p.add_argument("campaigns", nargs="+")
    p.add_argument("--seed-library", default="", help="library the searches were seeded from (default LIB_DIR)")
    p.add_argument("--chip", action="append", default=[], help="only these chips of the study")
    p = sp.add_parser("describe")
    p.add_argument("lib_dir")
    p.add_argument("--part", action="append", default=[])
    a = ap.parse_args(argv)
    return {"plan": plan, "harvest": harvest, "describe": describe}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
