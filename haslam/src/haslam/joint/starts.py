# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Several independent starts of one joint run; the best finished board is delivered.

Where the anneal ends decides more about the finished board than any later stage does. Two seeds of one flow on 104
sprint boards: 68 and 74 boards clean, 76 with the better of the two, and on the 66 boards clean both times the better
one's routed physics total was 7.7 % lower than their mean [5.6, 10.5]. Judged right after routing the choice keeps 63 %
of that gain, and finishing a board is cheap beside placing and routing it, so every start is finished and the finished
boards are compared.

- A start is this command in a process of its own (haslam.proc) with its own full --time: a start that crashes costs
  that start, not the run. Start 0 has the run's seed, so it is the board a single start gives; start k has
  derive_seed(seed, 0, k).
- Starts are made in rounds of PARALLEL, `starts` (2) of them always. Another round follows only while no finished board
  is clean, up to `starts_max` (8): a clean board gains nothing but physics from more starts, an unclean one still can
  become clean. The rule looks at whole rounds, so it does not depend on which start finishes first. Clean here is the
  benchmark's: errors the input board already has between items no placement moves (drc_items.own_errors) do not count.
- A start is begun only when the longest finished one would still fit the run's wall
  limit (work mode: the limit a single run has, budget.room(); time mode: --time).
- They are judged in start order by the loop's own rule (scorecard.accept): legal, clean, fewer open connections, fewer
  errors, then routed physics. OUTPUT is replaced atomically whenever the best changes, so a run stopped at any moment
  leaves the best board so far, and with no start finished, the first partial board a start wrote.
- The report is the best start's own, plus "starts": every start's seed, status, wall and counted seconds and final card.

One start only: --start (the placement is given), a stage run (it has a menu and a fallback run of its own), under
restart.py (HASLAM_RESUME set: it restarts the command itself), and inside a start (CHILD)."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from haslam import budget, drc_items, proc

from .loop import derive_seed
from .scorecard import Scorecard, accept

CHILD = "HASLAM_START_CHILD"    # set in a start's environment (not an argument: the arguments seed the board's uuids)
PARALLEL = 2                    # starts at once: a run's queue job reserves two CPUs (placer or KiCad, and the router)
POLL_S = 0.5                    # wall seconds between looks at the running starts


def count(a, settings):
    """(starts always made, most starts made while none is clean) of this run (settings: the run's --set overrides,
    {qualified key: value}). `starts` given alone is a fixed number."""
    from .loop import DEFAULTS
    q = {k.rsplit(".", 1)[-1]: v for k, v in settings.items()}
    if a.start or os.environ.get(CHILD) or "HASLAM_RESUME" in os.environ or any(k.startswith("stage_") for k in q):
        return 1, 1
    n = max(1, int(q.get("starts", DEFAULTS["starts"])))
    return n, max(n, int(q.get("starts_max", n if "starts" in q else DEFAULTS["starts_max"])))


def seed_of(seed, k):
    return int(seed) if k == 0 else derive_seed(seed, 0, k)


def argv_of(argv, output, seed, out, report, workdir=None):
    """The run's own arguments for one start: OUTPUT replaced; the seed, report and work directory given again at the end
    (argparse keeps the last). None when `output` is not among them."""
    if output not in argv:
        return None
    i = argv.index(output)
    args = [*argv[:i], str(out), *argv[i + 1:], "--seed", str(seed), "--report", str(report)]
    return args + (["--workdir", str(workdir)] if workdir else [])


def card_of(rep):
    """The Scorecard of a finished start's report, or None: no final card, or a board DRC did not judge."""
    f = (rep or {}).get("final")
    if not isinstance(f, dict) or f.get("unconnected") is None or f.get("errors") is None:
        return None
    return Scorecard(placement_errors=f.get("placement_errors") or 0, unconnected=f["unconnected"], errors=f["errors"],
                     errors_by_type=f.get("errors_by_type") or {}, modules=f.get("modules") or {},
                     flagged=f.get("flagged") or [], method=f.get("method") or "", track_length_mm=f.get("track_length_mm"),
                     vias=f.get("vias"), burnt=f.get("burnt") or [], checked=f.get("checked") or {})


def best_of(starts):
    """The start to deliver, judged in start order whatever order they finished in: the best by scorecard.accept among
    those with a judged board; else the first that wrote any board; else None."""
    best = None
    for s in sorted(starts, key=lambda s: s["k"]):
        if s.get("card") is not None and s["out"].exists() and (best is None or accept(best["card"], s["card"])[0]):
            best = s
    return best or next((s for s in sorted(starts, key=lambda s: s["k"]) if s["out"].exists()), None)


def _room(a):
    """Wall seconds the run may still use."""
    if budget.work_mode():
        return budget.room()
    return float(a.time) - budget.clock().wall()


def _drc(board, project, d):
    """KiCad's report on a copy of `board` with the rules of `project`, in the new folder `d`."""
    from haslam.route import drc
    from .stages import _project
    d.mkdir(parents=True)
    b = d / "board.kicad_pcb"
    shutil.copy2(board, b)
    _project(project, b)
    return drc.run(str(b), str(d / "drc.json"))


class _Input:
    """The run's input board as the clean check needs it: its DRC report and which parts are fixed, read once."""

    def __init__(self, path, root):
        self.path, self.root, self.got = path, root, None

    def get(self):
        if self.got is None:
            from haslam.board import kicad_file
            refs = {}
            for f in kicad_file.load(self.path, rules=False).footprints:
                refs.setdefault(f.ref, []).append(bool(f.locked or f.edge_cuts))
            self.got = _drc(self.path, self.path, self.root / "input-drc"), refs
        return self.got


def is_clean(s, inp, log):
    """Whether a finished start's board needs no other start: legal, all connected, no error but the input's own. KiCad
    judges the board again only when its card shows errors and nothing open. A failed check says no: another start is made."""
    if "clean" not in s:
        s["clean"] = _judge(s, inp, log)
    return s["clean"]


def _judge(s, inp, log):
    c = s.get("card")
    if c is None or c.open:
        return False
    if c.clean:
        return True
    try:
        base, refs = inp.get()
        own = drc_items.own_errors(_drc(s["out"], inp.path, s["out"].parent / "clean-drc"), base, refs)
    except Exception as e:      # noqa: BLE001 - a check that only decides whether to try again: logged
        log(f"start {s['k']}: could not tell the input's errors from its own ({type(e).__name__}: {e})")
        return False
    if not own:
        log(f"start {s['k']}: its {c.errors} errors are the input board's")
    return not own


def _begin(a, k, root, room):
    d = root / f"start{k}"
    d.mkdir(parents=True, exist_ok=True)
    s = dict(k=k, seed=seed_of(a.seed, k), out=d / Path(a.output).name, report=d / "report.json", log=d / "log.txt",
             t0=time.monotonic(), card=None, rep=None, status="running")
    wd = d / "work" if a.workdir else None
    args = argv_of(a.argv, a.output, s["seed"], s["out"], s["report"], wd)
    with open(s["log"], "w") as f:
        s["p"] = proc.start([sys.executable, "-m", "haslam.joint.cli", *args], timeout=room if budget.work_mode() else None,
                            env=dict(os.environ, **{CHILD: "1"}), stdout=f, stderr=f)
    return s


def _end(s, log):
    """Read a finished (or stopped) start's report and pass its log on, whole and in one piece."""
    s["wall_s"] = time.monotonic() - s["t0"]
    try:
        s["rep"] = json.loads(s["report"].read_text())
    except (OSError, ValueError):
        s["rep"] = None
    s["status"] = (s["rep"] or {}).get("status") or f"no report (exit {s['p'].returncode})"
    s["card"] = card_of(s["rep"])
    try:
        for line in s["log"].read_text(errors="replace").splitlines():
            # the child's report (its last line of stdout) and ledger are read from the report file
            if not line.startswith(("{", "[haslam.budget] ")):
                print(f"[start {s['k']}] {line}", file=sys.stderr)
    except OSError:
        pass
    c = s["card"]
    log(f"start {s['k']} (seed {s['seed']}): {s['status']} in {s['wall_s']:.0f} s"
        + (f", {c.unconnected} unconnected, {c.errors} errors, physics {c.physics:.4f}" if c else ""))


def _row(s):
    r = s["rep"] or {}
    b = r.get("budget") or {}
    return dict(start=s["k"], seed=s["seed"], status=s["status"], wall_s=round(s.get("wall_s") or 0.0, 1),
                charged_s=b.get("charged_s"), final=r.get("final"), error=r.get("error"))


def run(a, n, log, most=None):
    """Run `n` starts of the run `a` (the CLI's parsed arguments, with .argv), and up to `most` while none is clean. Writes
    OUTPUT; returns the report."""
    most = max(n, most or n)
    out = Path(a.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    own = a.workdir is None
    root = Path(a.workdir).resolve() if a.workdir else Path(tempfile.mkdtemp(prefix="haslam-starts-", dir=out.parent))
    live, done, delivered = [], [], None
    inp = _Input(Path(a.input).resolve(), root) if most > n else None
    refused = False
    margin = 2 * proc.TERM_GRACE_S      # wall seconds kept to stop the children, deliver and report

    def deliver():
        nonlocal delivered
        b = best_of(done)
        if b is not None and b is not delivered:
            proc.publish(b["out"], out)
            delivered = b
        return b

    try:
        k = 0
        while True:
            while k < n and len(live) < PARALLEL:
                room = _room(a)
                if done and room - margin < max(s["wall_s"] for s in done):
                    log(f"no further start: {room:.0f} s of wall left, the longest took {max(s['wall_s'] for s in done):.0f} s")
                    n = most = k
                    break
                live.append(_begin(a, k, root, room))
                k += 1
            if not live:
                if k < most and not refused and not any(is_clean(s, inp, log) for s in done):
                    n = min(k + PARALLEL, most)
                    log(f"no clean board in {k} starts: up to {n}")
                    continue
                break
            late = budget.work_mode() and budget.room() <= margin
            for s in [s for s in live if late or s["p"].poll() is not None]:
                if s["p"].poll() is None:
                    proc.stop(s["p"])
                live.remove(s)
                done.append(s)
                _end(s, log)
                deliver()
                if (s["rep"] or {}).get("status") not in (None, "ok", "partial") and not s["out"].exists() \
                        and s["wall_s"] < POLL_S + margin and not (s["rep"] or {}).get("iterations"):
                    n, refused = min(n, k), True       # refused before any work (an infeasible board, a bad setting): so would be the others
            if live:
                time.sleep(POLL_S)
        b = deliver()
        rows = [_row(s) for s in sorted(done, key=lambda s: s["k"])]
        src = b or min(done, key=lambda s: s["k"])
        if src["rep"] is not None:
            # paths of the start's own folder become the run's
            rep = json.loads(json.dumps(src["rep"]).replace(json.dumps(str(src["out"]))[1:-1], json.dumps(str(out))[1:-1]))
        else:
            rep = dict(status="partial" if b else "error", error=f"start {src['k']}: {src['status']}", output_exists=bool(b))
        rep["starts"] = rows
        rep["start"] = src["k"]
        if b is not None:
            log(f"start {b['k']} of {len(done)} delivered")
        return rep
    finally:
        for s in live:                  # stopped from outside: the best board so far, else a partial one, is OUTPUT
            proc.stop(s["p"])
        if live:
            done += live
            deliver()
        if own and not a.keep:
            shutil.rmtree(root, ignore_errors=True)
