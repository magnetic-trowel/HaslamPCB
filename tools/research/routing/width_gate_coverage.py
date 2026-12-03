# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Width-gate coverage and verdicts per estimate tier, on the human layouts and a method's stored outputs (W11.2).

    width_gate_coverage.py --out DIR [--methods 288a499c] [--boards FILE] [--limit N]    # measure (read-only)
    width_gate_coverage.py --report DIR [-o REPORT.md]                                    # tables from DIR/*.json

Per board (every corpus board with a stored run of a method in --methods, or the ids in FILE): the human layout and
each stored output (output.kicad_pcb.gz, original attempts only) are copied to scratch, refilled (synth/scripts/
refill.py, KiCad), given a netlist by corpus_netlist.py (net_current.py's tiers; the copper tier and the class-prior
cap read the human layout, `--copper-from`) and judged by width_check.py (both verdicts per net). Also the plan-only
netlist (`--tiers dc_plan`, corpus-combo's) for the before/after coverage. Writes DIR/<board>.json; nothing in the
corpus or the run store is changed. Runs in the haslam venv with KiCad's env.sh (haslamq --kicad); ~10-30 s per
board-run, one CPU.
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
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SYNTH = REPO / "tools" / "research" / "llm-design" / "synth" / "scripts"
CN = REPO / "tools" / "research" / "routing" / "corpus_netlist.py"


def sh(cmd, env, timeout=1800):
    try:
        p = subprocess.run([str(c) for c in cmd], env=env, timeout=timeout, capture_output=True, text=True)
        return p.returncode, (p.stdout + p.stderr)[-2000:]
    except subprocess.TimeoutExpired:
        return -9, "timeout"


def judge(board, human, ws, env, wrap):
    """{netlist: summary, nets: {net: verdicts}} of one board file (copied, refilled, estimated, judged)."""
    ws.mkdir(parents=True, exist_ok=True)
    tb = ws / "board.kicad_pcb"
    if str(board).endswith(".gz"):
        with gzip.open(board, "rb") as f, open(tb, "wb") as g:
            shutil.copyfileobj(f, g)
    else:
        shutil.copy2(board, tb)
    for e in ("kicad_pro", "kicad_dru"):
        if Path(human).with_suffix(f".{e}").exists():
            shutil.copy2(Path(human).with_suffix(f".{e}"), ws / f"board.{e}")
    out = {}
    rc, log = sh([*wrap.split(), "python3", SYNTH / "refill.py", tb], env)
    out["refill_rc"] = rc
    py = sys.executable
    rc, log = sh([py, CN, tb, ws / "nl-plan.json", "--tiers", "dc_plan"], env)
    plan = json.loads((ws / "nl-plan.json").read_text())["source"] if rc == 0 else {"error": log[-300:]}
    rc, log = sh([py, CN, tb, ws / "nl.json", "--copper-from", human], env)
    if rc != 0:
        return dict(out, error=f"corpus_netlist rc {rc}: {log[-300:]}", plan=plan)
    nl = json.loads((ws / "nl.json").read_text())
    rc, log = sh([py, SYNTH / "width_check.py", tb, ws / "nl.json", "--no-estimate", "--json", ws / "wc.json"], env)
    wc = json.loads((ws / "wc.json").read_text()) if (ws / "wc.json").exists() else {}
    nets = {}
    for d in nl["nets"]:
        r = (wc.get("nets") or {}).get(d["name"])
        nets[d["name"]] = dict(kind=d["kind"], tier=d["tier"], confidence=d["confidence"], i_max=d["i_max"],
                               i_max_src=d.get("i_max_src"), shape_src=d.get("shape_src"), judged=r is not None,
                               **({k: r.get(k) for k in ("physics_verdict", "ipc_verdict", "physics_fail", "min_mm",
                                                          "hot_rise_c", "drop_mv", "drop_allow_mv", "j_a_mm2")}
                                  if r else {}))
    return dict(out, plan=plan, netlist=nl["source"], width_rc=rc, nets=nets)


def measure(a):
    sys.path.insert(0, str(REPO / "tools" / "haslamres"))
    import haslamres as H
    rows = H.corpus_rows()
    want = tuple(m[:8] for m in a.methods.split(","))
    if a.boards:
        ids = [l.strip() for l in Path(a.boards).read_text().splitlines() if l.strip() and not l.startswith("#")]
    else:
        # one glob over the run folders (named <slug>.<method id8>.a<attempt>) instead of reading every corpus
        # board's run.json files: that walked ~14,700 boards' records over NFS and took longer than the measuring
        ids = sorted({p.parent.parent.name for m in want for p in (H.STORE / "boards").glob(f"*/runs/*.{m}.a*")}
                     & set(rows))
    ids = ids[:a.limit] if a.limit else ids
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({k: v for k, v in H.env_sh().items() if k not in env})
    env["PYTHONPATH"] = str(REPO / "haslam" / "src")
    env["PYTHONHASHSEED"] = "0"
    wrap = env.get("HASLAM_KICAD_WRAP", "")
    root = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp(prefix="wgc-", dir="/var/tmp"))
    binds = [b for b in env.get("APPTAINER_BIND", "").split(",") if b]
    env["APPTAINER_BIND"] = ",".join(dict.fromkeys(binds + [str(root), str(H.CORPUS.resolve()), str(REPO)]))
    for i, bid in enumerate(ids):
        p = out_dir / f"{bid}.json"
        if p.exists():
            continue
        human = H.CORPUS / rows[bid]["path"] / "board.kicad_pcb"
        res = dict(board=bid, human=judge(human, human, root / bid / "human", env, wrap), runs={})
        for d, r in H.board_runs(bid):
            if r["method_id"][:8] in want and not r.get("repro_of") and (d / "output.kicad_pcb.gz").exists():
                res["runs"][r["run"]] = dict(method=r["method_id"][:8], attempt=r["attempt"],
                                             **judge(d / "output.kicad_pcb.gz", human, root / bid / r["run"], env,
                                                     wrap))
        p.write_text(json.dumps(res, indent=1))
        shutil.rmtree(root / bid, ignore_errors=True)
        print(f"[{i + 1}/{len(ids)}] {bid}: {len(res['runs'])} runs", flush=True)


def report(a):
    rows = [json.loads(p.read_text()) for p in sorted(Path(a.report).glob("*.json"))]
    lines = [f"# Width gate coverage (W11.2): {len(rows)} boards", ""]
    for which in ("human", "runs"):
        items = [r["human"] for r in rows] if which == "human" else [x for r in rows for x in r["runs"].values()]
        items = [x for x in items if "nets" in x]
        pw = sum(x["netlist"]["power_nets"] for x in items)
        before = sum(x["plan"].get("judged", 0) for x in items)
        after = sum(len(x["nets"]) for x in items)
        t = defaultdict(Counter)
        for x in items:
            for d in x["nets"].values():
                k = (d["tier"], d["confidence"])
                t[k]["nets"] += 1
                if d["judged"]:
                    t[k]["judged"] += 1
                    t[k][d.get("physics_verdict")] += 1
        title = "human layouts" if which == "human" else "stored outputs"
        lines += [f"## {title} ({len(items)} boards / runs)", "",
                  f"Power nets {pw}; with a current: plan only (corpus-combo) {before} ({before / max(pw, 1):.0%}), "
                  f"all tiers {after} ({after / max(pw, 1):.0%}).", "",
                  "| tier | confidence | nets | judged | physics fail | warn | pass | fail or warn rate |",
                  "|---|---|---|---|---|---|---|---|"]
        for k in sorted(t):
            c = t[k]
            bad = c["fail"] + c["warn"]
            lines.append(f"| {k[0]} | {k[1]} | {c['nets']} | {c['judged']} | {c['fail']} | {c['warn']} | {c['pass']} | "
                         f"{bad / max(c['judged'], 1):.0%} |")
        lines.append("")
    txt = "\n".join(lines)
    if a.o:
        Path(a.o).write_text(txt + "\n")
    print(txt)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--methods", default="288a499c")
    ap.add_argument("--boards")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--report")
    ap.add_argument("-o")
    a = ap.parse_args(argv)
    if a.report:
        report(a)
    elif a.out:
        measure(a)
    else:
        ap.error("--out or --report")
    return 0


if __name__ == "__main__":
    sys.exit(main())
