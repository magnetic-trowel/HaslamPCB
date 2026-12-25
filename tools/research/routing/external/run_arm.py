# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One run of the router trial: route a row of the router test set with one arm and score it.

    python3 run_arm.py ROW ARM SEED --placements DIR --csv bench/suites/router-set.csv --out DIR

Only the first router differs between arms; the bridge's stages after it are the same. The score is KiCad's DRC of
the written board, opened again from its file with the input's project and with its zones refilled: opens, and
errors the input does not have (haslambench.tools.split_drc). CPU is everything the run's processes used: the kernel's count
of the processes waited for, plus what ran in a bwrap sandbox, which that count misses (Sampler).
Needs PYTHONPATH with haslam and haslambench, and the KiCad and Freerouting variables of the bridge."""
import argparse
import csv
import json
import os
import resource
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


def arm_sets(arm, share_s, threads):
    """The --set options of an arm; share_s is the fork's own share of the budget for the first routing."""
    if arm == "fork":
        return []
    if arm == "fr26":
        return ["first_router=freerouting-build"]
    if arm == "tracemaker":
        # its 8 variants share the fork's budget in CPU seconds; the other settings are the hybrid's (bench/suites/README)
        return ["first_router=tracemaker", "tracemaker=db5950f4-thread-cpu-clock", "bridge.ball_escapes=false", "tm_clock=cpu",
                f"tm_seconds={share_s / 8:.0f}"]
    if arm in ("trouting", "rubberrouter"):
        # RubberRouter takes no limit: it gets room to end and its CPU is reported; the null is topped up to it
        cpu = share_s if arm == "trouting" else 8 * share_s
        return [f"first_router={arm}", f"external_threads={threads}", f"external_cpu_s={cpu:.0f}"]
    raise SystemExit(f"unknown arm {arm}")


class Sampler(threading.Thread):
    """CPU of the processes inside bwrap below this one, and the peak resident memory of the whole tree.

    bwrap's process namespace has its own init, whose CPU never reaches this process's RUSAGE_CHILDREN (4 s of work in
    it counted as 0.01 s). So the last CPU time seen of each such process is summed; at most one interval each is lost."""

    def __init__(self, interval_s=0.25):
        super().__init__(daemon=True)
        self.interval_s, self.seen, self.peak_rss, self.stop = interval_s, {}, 0, threading.Event()

    def sample(self):
        procs, kids = {}, {}
        for d in Path("/proc").iterdir():
            if d.name.isdigit():
                try:
                    head, tail = (d / "stat").read_text().rsplit(")", 1)
                except (OSError, ValueError):
                    continue
                f = tail.split()
                procs[int(d.name)] = (head.split("(", 1)[1], f)
                kids.setdefault(int(f[1]), []).append(int(d.name))
        todo, rss = [(k, False) for k in kids.get(os.getpid(), [])], 0
        while todo:
            pid, boxed = todo.pop()
            name, f = procs[pid]
            rss += int(f[21])
            if boxed:
                self.seen[pid, f[19]] = int(f[11]) + int(f[12])
            todo += [(k, boxed or name == "bwrap") for k in kids.get(pid, [])]
        self.peak_rss = max(self.peak_rss, rss)

    def run(self):
        while not self.stop.wait(self.interval_s):
            self.sample()

    def done(self):
        self.stop.set()
        self.join()
        return sum(self.seen.values()) / os.sysconf("SC_CLK_TCK"), self.peak_rss * os.sysconf("SC_PAGE_SIZE")


def score(tools, board, inp, wd):
    wd.mkdir(parents=True, exist_ok=True)
    staged = wd / "board.kicad_pcb"
    shutil.copy2(board, staged)
    for ext in (".kicad_pro", ".kicad_dru"):
        if inp.with_suffix(ext).exists():
            shutil.copy2(inp.with_suffix(ext), staged.with_suffix(ext))
    return tools.run_drc(staged, wd / "drc.json")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("row"), ap.add_argument("arm"), ap.add_argument("seed", type=int)
    ap.add_argument("--placements", required=True), ap.add_argument("--csv", required=True), ap.add_argument("--out", required=True)
    ap.add_argument("--threads", type=int, default=4), ap.add_argument("--physics", help="tools/haslamres/physics_board.py")
    a = ap.parse_args()
    from haslambench import tools
    row = next(r for r in csv.DictReader(open(a.csv)) if r["row"] == a.row)
    d = Path(a.out, a.row, f"{a.arm}.s{a.seed}").resolve()
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(Path(a.placements, a.row), d / "in")
    inp, out, t = d / "in" / "board.kicad_pcb", d / "out" / "board.kicad_pcb", float(row["time_s"])
    cmd = [sys.executable, "-m", "haslam.route.cli", "route", str(inp), str(out), "--seed", str(a.seed), "--time", f"{t:.0f}",
           "--workdir", str(d / "wd"), "--report", str(d / "report.json")]
    for s in arm_sets(a.arm, 0.6 * t, a.threads):
        cmd += ["--set", s]
    t0, sampler = time.monotonic(), Sampler()
    sampler.start()
    with open(d / "log.txt", "w") as lf:
        rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    boxed_s, peak = sampler.done()
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    res = dict(row=a.row, arm=a.arm, seed=a.seed, rc=rc, wall_s=round(time.monotonic() - t0, 1),
               cpu_s=round(ru.ru_utime + ru.ru_stime + boxed_s, 1), cpu_sandbox_s=round(boxed_s, 1),
               max_rss_mb=round(peak / 2**20), opens=None)
    try:
        rep = json.loads((d / "report.json").read_text())
        r = rep.get("router") or {}
        res["router"] = {k: r.get(k) for k in ("rc", "seconds", "cpu_s", "killed", "summary", "ok", "timed_out")}
        res["router"]["state"] = (r.get("report") or {}).get("final_state")
        res["status"] = rep.get("status")
        rounds = (rep.get("repair") or {}).get("rounds") or []
        res["opens_round0"] = (rounds[0] or {}).get("unconnected") if rounds else None
    except (OSError, ValueError):
        pass
    if out.exists():
        base, got = score(tools, inp, inp, d / "score-in"), score(tools, out, inp, d / "score-out")
        own = tools.errors_by_type(tools.split_drc(got, base)["own"])
        res.update(opens=len(got.get("unconnected_items", [])), errors=sum(own.values()), errors_by_type=own,
                   clean=not got.get("unconnected_items") and not own)
        if a.physics:
            p = d / "physics.json"
            subprocess.run([sys.executable, a.physics, "--input", str(inp), "--board", f"out={out}", "--out", str(p)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            res["physics_file"] = p.exists()
    (d / "result.json").write_text(json.dumps(res, indent=1))
    shutil.rmtree(d / "wd", ignore_errors=True) if res["opens"] is not None else None
    print(json.dumps(res))


if __name__ == "__main__":
    main()
