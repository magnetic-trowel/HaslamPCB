# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-pass arms on stored runs: one board's stored outputs of a method, each passed through a post-route command
(haslam.route.power_copper with per-arm options), then scored exactly as the stored run was scored and measured.

    postpass_job.py --board ID --methods 288a499c[,85993b60] --arms ARMS.json --out DIR

ARMS.json: {"arm name": ["power_copper option", ...] or [[pass 1 options], [pass 2 options], ...], ...} (a list of
lists chains passes, each on the previous output; a step may also be {"module": "haslam.route.pad_balance", "args":
["{in}", "{out}", "--report", "{report}"]}, any `python -m` command, {in}/{out}/{report} filled per step); the arm "control" (no post-pass) is always added, and
is re-scored the same way, so each arm is paired with its own untouched output on the same task.
Per run and arm:
1. the task the run was made on is prepared by the harness that prepared it (haslamres' task cache when it can);
2. the output is staged beside the task input's .kicad_pro/.kicad_dru and passed through
   `python -m haslam.route.power_copper IN OUT OPTIONS` (this checkout's haslam). A failed or timed-out post-pass
   falls back to the untouched output (`fallback` true), as a route method's finish would;
3. scored by tools/haslamres/rescore_runs.py in the venv of the harness that scored the stored run (its evaluator);
4. measured by haslam.route.width_human against the corpus board (the human layout) and, on a refilled copy
   (synth/scripts/refill.py), by tombstone_check.py with the ratio and the physics model; with --measure-all also
   pad_balance's judge (pad_balance_check.py, report only) and width_check.py (both verdicts per net) on a netlist
   from corpus_netlist.py (net_current.py tiers since W11.2: DC plan x 3, part ratings, own copper; low confidence warns).
Writes DIR/<board>.json. Runs in the main haslambench venv with KiCad's env.sh sourced (haslamq --kicad).
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools" / "haslamres"))
sys.path.insert(0, str(REPO / "haslam" / "src"))
import haslamres as H                     # noqa: E402

SYNTH = REPO / "tools" / "research" / "llm-design" / "synth" / "scripts"


def sh(cmd, log, env, timeout):
    t = time.time()
    with open(log, "ab") as f:
        f.write(f"\n$ {' '.join(map(str, cmd))}\n".encode())
        f.flush()
        try:
            rc = subprocess.run([str(c) for c in cmd], stdout=f, stderr=subprocess.STDOUT, env=env, timeout=timeout).returncode
            to = False
        except subprocess.TimeoutExpired:
            rc, to = -9, True
    return rc, to, round(time.time() - t, 1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--board", required=True)
    ap.add_argument("--methods", default="288a499c")
    ap.add_argument("--arms", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pc-timeout", type=int, default=1800)
    ap.add_argument("--measure-all", action="store_true",
                    help="also pad_balance's judge and width_check (corpus_netlist.py's netlist) on every arm")
    a = ap.parse_args(argv)
    from haslam.route import width_human as W
    bid = a.board
    arms = {"control": None, **json.loads(Path(a.arms).read_text())}
    out_p = Path(a.out) / f"{bid}.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    row = H.corpus_rows()[bid]
    ws = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp(prefix="postpass-", dir="/var/tmp"))
    src = ws / "src" / bid
    src.mkdir(parents=True, exist_ok=True)
    for p in (H.CORPUS / row["path"]).iterdir():
        if (p.name.startswith("board.") or p.name == "row.json") and not (src / p.name).exists():
            os.symlink(p, src / p.name)
    size = H.board_size_mb(row)
    env = dict(os.environ)
    env.update({k: v for k, v in H.env_sh().items() if k not in env})
    binds = [b for b in env.get("APPTAINER_BIND", "").split(",") if b]
    env["APPTAINER_BIND"] = ",".join(dict.fromkeys(binds + [str(ws), str(H.CORPUS.resolve()), str(REPO)]))
    env["KICAD_CONFIG_HOME"] = str(H.STORE / "kicad-config" / "threads-2")
    env["HASLAM_DRC_TIMEOUT"] = str(900 if size < 20 else 3600)
    env.pop("VIRTUAL_ENV", None)
    log = ws / "job.log"
    human_path = H.CORPUS / row["path"] / "board.kicad_pcb"
    human = W._load(human_path, rules=True)
    ref = W.reference(human)
    wrap = env.get("HASLAM_KICAD_WRAP", "")
    pyh = sys.executable
    res = dict(board=bid, arms=list(arms), runs={})
    want = tuple(m[:8] for m in a.methods.split(","))
    runs = [(d, r) for d, r in H.board_runs(bid) if r["method_id"][:8] in want and not r.get("repro_of")
            and (d / "output.kicad_pcb.gz").exists()]
    for d, r in runs:
        rr = res["runs"][r["run"]] = dict(method=r["method_id"][:8], attempt=r["attempt"], arms={})
        kind = H._run_kind(r)
        phc = H.run_prepared_by(r)
        steps = {}
        task, rc, to = H._prepare(bid, phc, sorted({H.INPUT_KIND.get(kind, kind)}), ws, env, log, steps,
                                  f"prepare-{phc[:8]}")
        if task is None:
            rr["error"] = f"task not prepared (rc {rc}, timed out {to})"
            continue
        inp = task / H.INPUT_KIND.get(kind, kind) / "input"
        stored_eval = (r.get("score_harness") or r.get("harness_commit"))
        cd = H.code_dir(stored_eval)
        py_score = cd.with_name(cd.name + ".venv") / "bin" / "python"
        specs = []
        nl_p = ws / "arms" / r["run"] / "netlist.json"
        if a.measure_all:
            nl_p.parent.mkdir(parents=True, exist_ok=True)
            nl_src = ws / "arms" / r["run"] / "nl-src.kicad_pcb"
            with gzip.open(d / "output.kicad_pcb.gz", "rb") as f, open(nl_src, "wb") as g:
                shutil.copyfileobj(f, g)
            sh([pyh, REPO / "tools" / "research" / "routing" / "corpus_netlist.py", nl_src, nl_p,
                "--copper-from", human_path], log,
               dict(env, PYTHONPATH=str(REPO / "haslam" / "src"), PYTHONHASHSEED="0"), 1800)
            rr["netlist"] = (H.read_json(nl_p) or {}).get("source")
        for arm, opts in arms.items():
            ad = ws / "arms" / r["run"] / arm
            shutil.rmtree(ad, ignore_errors=True)
            ad.mkdir(parents=True)
            for e in ("kicad_pro", "kicad_dru"):
                if (inp / f"board.{e}").exists():
                    shutil.copy2(inp / f"board.{e}", ad / f"routed.{e}")
            with gzip.open(d / "output.kicad_pcb.gz", "rb") as f, open(ad / "routed.kicad_pcb", "wb") as g:
                shutil.copyfileobj(f, g)
            info = rr["arms"][arm] = dict(fallback=False)
            final = ad / "routed.kicad_pcb"
            if opts is not None:
                # one pass (a list of options) or a chain of passes (a list of lists), each on the last one's output
                chain = opts if opts and isinstance(opts[0], (list, dict)) else [opts]
                src_b, secs_all, info["passes"] = ad / "routed.kicad_pcb", 0.0, []
                for k, step in enumerate(chain):
                    dst = ad / f"post{k}.kicad_pcb"
                    for e in ("kicad_pro", "kicad_dru"):
                        if (ad / f"routed.{e}").exists():
                            shutil.copy2(ad / f"routed.{e}", ad / f"post{k}.{e}")
                    if isinstance(step, dict):
                        # any `python -m MODULE` step: {"module": ..., "args": [...]} with {in}, {out}, {report}
                        fill = {"{in}": str(src_b), "{out}": str(dst), "{report}": str(ad / f"pc{k}.json")}
                        cmd = [pyh, "-m", step["module"], *[fill.get(x, x) for x in step.get("args", ["{in}", "{out}"])]]
                    else:
                        cmd = [pyh, "-m", "haslam.route.power_copper", src_b, dst, "--report", ad / f"pc{k}.json",
                               "--timeout", a.pc_timeout, *step]
                    prc, pto, secs = sh(cmd, log, dict(env, PYTHONPATH=str(REPO / "haslam" / "src"), PYTHONHASHSEED="0"),
                                        a.pc_timeout + 600)
                    secs_all += secs
                    rep = H.read_json(ad / f"pc{k}.json") or {}
                    info["passes"].append(dict(rc=prc, timeout=pto, secs=secs, kept=rep.get("kept"),
                                               **({"module": step["module"],
                                                   "report": dict({k2: rep.get(k2) for k2 in ("before", "after", "planned",
                                                              "kept", "removed_mm2", "added_mm2", "gate") if k2 in rep},
                                                              hazards=len(rep.get("hazards") or []))}
                                                 if isinstance(step, dict) else {})))
                    if prc == 0 and dst.exists():
                        src_b = dst                 # a failed step leaves the previous output (the chain's fallback)
                    else:
                        info["fallback"] = True
                info.update(pc_rc=info["passes"][-1]["rc"], pc_timeout=any(p["timeout"] for p in info["passes"]),
                            pc_secs=round(secs_all, 1), pc={"kept": info["passes"][-1]["kept"]})
                final = src_b
            info["final"] = final.name
            specs.append(f"{r['run']}.{arm}={final}:{kind}:0")
            try:
                m = W.measure(final, human_path, {}, human=human, ref=ref)
                info["width"] = m["pooled"]
            except Exception as e:     # noqa: BLE001
                info["width_error"] = f"{type(e).__name__}: {e}"
            flat = [x for st in (opts or []) for x in (st if isinstance(st, list) else
                                                       st.get("args", []) if isinstance(st, dict) else [st])]
            # measured on every arm, on a refilled copy (zones filled as KiCad fills them): tombstone_check with the
            # ratio and the physics model, pad_balance's judge (report only), width_check (both verdicts per net)
            tb = ad / "tomb.kicad_pcb"
            shutil.copy2(final, tb)
            for e in ("kicad_pro", "kicad_dru"):
                if (ad / f"routed.{e}").exists():
                    shutil.copy2(ad / f"routed.{e}", ad / f"tomb.{e}")
            sh([*wrap.split(), "python3", SYNTH / "refill.py", tb], log, env, 1800)
            pyenv = dict(env, PYTHONPATH=str(REPO / "haslam" / "src"), PYTHONHASHSEED="0")
            for model in ("ratio", "physics"):
                tj_p = ad / f"tomb-{model}.json"
                sh([*wrap.split(), "python3", SYNTH / "tombstone_check.py", tb, "--model", model, "--json", tj_p],
                   log, env, 900)
                tj = H.read_json(tj_p) or {}
                info["tombstone" if model == "ratio" else "tombstone_physics"] = dict(
                    checked=tj.get("checked"), warnings=len(tj.get("warnings") or []) if tj else None)
            if a.measure_all:
                sh([pyh, REPO / "tools" / "research" / "routing" / "pad_balance_check.py", tb, ad / "pb.json"], log,
                   pyenv, 1800)
                pb = H.read_json(ad / "pb.json") or {}
                info["pad_balance_check"] = {k: pb.get(k) for k in ("summary", "hazards_by_cause")} if pb else None
                if nl_p.exists():
                    sh([pyh, SYNTH / "width_check.py", tb, nl_p, "--json", ad / "wc.json"], log, pyenv, 1800)
                    wc = H.read_json(ad / "wc.json") or {}
                    nets = wc.get("nets") or {}
                    info["width_check"] = dict(
                        judged=len(nets),
                        fail_ipc=sorted(n for n, x in nets.items() if (x.get("ipc_verdict") or x.get("verdict_ipc")) == "fail"),
                        fail_physics=sorted(n for n, x in nets.items()
                                            if (x.get("physics_verdict") or x.get("verdict_physics")) == "fail"),
                        nets={n: {k: x.get(k) for k in ("ipc_verdict", "physics_verdict", "physics_fail", "i_max",
                                                        "min_mm", "short_mm", "total_mm", "drop_mv", "drop_allow_mv",
                                                        "hot_rise_c", "rise_limit_c", "j_a_mm2", "j_limit_a_mm2")
                                  if k in x}
                              for n, x in nets.items()}) if wc else None
        man_p = ws / f"score-{r['run']}.json"
        rc, to = H.run_logged([py_score, cd / "tools" / "haslamres" / "rescore_runs.py", "--task", task, "--work",
                               ws / "rs", *[x for s in specs for x in ("--run", s)], "--out", man_p], log,
                              dict(env, PATH=f"{py_score.parent}:{env.get('PATH', '')}"),
                              timeout=int(1800 + len(specs) * (600 + 240 * size)))
        man = H.read_json(man_p) or {}
        for arm in arms:
            got = (man.get("runs") or {}).get(f"{r['run']}.{arm}") or {}
            sc = got.get("score") or {}
            rr["arms"][arm]["score"] = {k: sc.get(k) for k in (
                "valid", "clean", "completion", "unconnected", "errors", "errors_by_type", "zones_added",
                "zone_problems", "integrity", "foreign", "vias", "track_length_mm", "score_version")}
            rr["arms"][arm]["score_status"] = got.get("status")
            if got.get("error"):
                rr["arms"][arm]["score_error"] = got["error"]
        shutil.rmtree(ws / "rs", ignore_errors=True)
        out_p.write_text(json.dumps(res))
    res["log_tail"] = H.tail(log, 20) if hasattr(H, "tail") else None
    out_p.write_text(json.dumps(res))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
