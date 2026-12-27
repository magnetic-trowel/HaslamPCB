# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Trouting (https://github.com/TommyHolt/trouting, MIT) in the bridge's first-router slot (bridge opts first_router
"trouting"), and as the joint loop's second router (loop second_router). Every stage after the first routing is the
bridge's own.

None of its source is here: it is a separate program, installed by tools/research/routing/external/install_trouting.sh
into HASLAM_HOME/external-routers/trouting (HASLAM_EXTERNAL_ROUTERS names another folder). It reads and writes the board
itself, through its KiCad script; the router runs in a bwrap sandbox that has no network and sees only the system's
libraries, the program (read only) and one work folder. It drops wiring that is not locked, so it gets the board without
the bridge's plane escapes and lays its own.

Its limit is counted search steps (budget.RATES "trouting_pop"), not wall time, so a board routes the same on a busy
machine. It keeps its best try."""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from haslam import budget

HASLAM_HOME = Path(os.environ.get("HASLAM_HOME", Path.home() / ".cache" / "haslambench"))
ROUTERS = ("trouting",)
PROJECT_FILES = (".kicad_pcb", ".kicad_pro", ".kicad_dru")
WALL_FACTOR = 4.0       # wall seconds per CPU second allowed past which a process counts as hung


class ExternalRouterError(RuntimeError):
    pass


def home(name):
    root = os.environ.get("HASLAM_EXTERNAL_ROUTERS")
    p = (Path(root) if root else HASLAM_HOME / "external-routers") / name
    if not p.is_dir():
        raise ExternalRouterError(f"{name} is not installed at {p}")
    return p.resolve()


def missing(name):
    """Why router `name` cannot run here, or None."""
    try:
        home(name)
    except ExternalRouterError as e:
        return f"{e} (tools/research/routing/external/install_trouting.sh)"
    return None if shutil.which("bwrap") else f"{name} runs in a sandbox and bwrap is not on PATH"


def sandbox(argv, work, ro=()):
    """`argv` under bwrap: no network, no home folder, an empty /tmp; `work` writable and `ro` ({host path:
    path inside}) read only. Work paths stay the same inside, so a program's messages name real files."""
    work = str(Path(work).resolve())
    out = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8", "--setenv", "HOME", "/tmp",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
           "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for src, dst in dict(ro).items():
        out += ["--ro-bind", str(src), str(dst)]
    return [*out, "--bind", work, work, "--chdir", work, *map(str, argv)]


def tree_cpu_s(pid):
    """User + system CPU seconds of a process and its descendants that still run, with the reaped children's."""
    kids, cpu = {}, {}
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                f = (d / "stat").read_text().rsplit(")", 1)[1].split()
            except (OSError, IndexError):
                continue
            kids.setdefault(int(f[1]), []).append(int(d.name))
            cpu[int(d.name)] = sum(int(x) for x in f[11:15]) / os.sysconf("SC_CLK_TCK")
    todo, total = [pid], 0.0
    while todo:
        p = todo.pop()
        total += cpu.get(p, 0.0)
        todo += kids.get(p, [])
    return total


def run(argv, log_path, cpu_limit_s, env=None):
    """Run a command to its end, its CPU limit or the run's own wall limit (budget.room). Returns dict(rc, seconds,
    cpu_s, max_rss_mb, killed)."""
    t0, killed, seen = time.monotonic(), None, 0.0
    wall_s = min(WALL_FACTOR * cpu_limit_s + 300, max(0.0, budget.room()))
    with open(log_path, "ab") as lf:
        p = subprocess.Popen(list(map(str, argv)), stdout=lf, stderr=subprocess.STDOUT, start_new_session=True, env=env)
        while True:
            pid, status, ru = os.wait4(p.pid, os.WNOHANG)
            if pid:
                break
            seen = max(seen, tree_cpu_s(p.pid))
            if seen > cpu_limit_s or time.monotonic() - t0 > wall_s:
                killed = "cpu" if seen > cpu_limit_s else "wall"
                os.killpg(p.pid, signal.SIGKILL)
                pid, status, ru = os.wait4(p.pid, 0)
                break
            time.sleep(0.5)
    p.returncode = os.waitstatus_to_exitcode(status)
    return dict(rc=p.returncode, seconds=round(time.monotonic() - t0, 2), killed=killed,
                cpu_s=round(max(seen, ru.ru_utime + ru.ru_stime), 2), max_rss_mb=round(ru.ru_maxrss / 1024, 1))


def _beside(board, folder, exts=PROJECT_FILES):
    folder.mkdir(parents=True, exist_ok=True)
    for ext in exts:
        src = Path(board).with_suffix(ext)
        if src.exists():
            shutil.copy2(src, folder / f"board{ext}")


# Its own driver (cli.route_portfolio) limits and stops its setups by the wall clock, so what it returns depends on the
# machine's load. This one gives cli and router a clock that reads the search steps done, and applies the portfolio's
# rule (a setup past three times the steps of the leanest full route, and past 20 s, stops) to the finished setups too,
# so which setups count does not depend on which finished first.
_TROUTING = """import json, os, struct, sys, types
sys.path[:0] = ["/trouting", "/trouting/site"]
from trouting import cli, core, router
from trouting.parallel import pmap
a = json.loads(sys.argv[1])
clock = types.SimpleNamespace(time=lambda: core.WORK * a["step_s"])
cli.time = router.time = clock
stop, grace, least = "stop", 20.0, None
with open(stop, "wb") as f:
    f.write(struct.pack("<dd", 0.0, 0.0))
cli._init_route(a["board"], None, a["seconds"], stop)
setups, done, steps = cli.portfolio(a["tries"]), [], 0
for r in pmap(cli._route, setups, cli.fit_jobs(a["jobs"], len(setups), print)):
    steps += r["work"]
    print({k: v for k, v in r.items() if k in ("setup", "stopped", "unrouted", "vias", "work", "out_of_time")}, flush=True)
    if r.get("stopped"):
        continue
    done.append(r)
    if r["unrouted"] == 0 and (least is None or r["work"] < least):
        least = r["work"]
        with open(stop, "r+b") as f:
            f.write(struct.pack("<dd", 3.0 * least, grace))
if least is not None:
    done = [r for r in done if r["work"] <= 3.0 * least or r["work"] * a["step_s"] <= grace]
best = min(done, key=lambda r: (r["unrouted"], r["vias"], r["length"], r["setup"]))
json.dump(best["out"], open(a["out"], "w"))
json.dump(dict(steps=steps, setup=best["setup"], unrouted=best["unrouted"]), open(a["out"] + ".summary", "w"))
"""


def _kicad_python(script, args, work, inst, log_path):
    """Trouting's KiCad script under KiCad's Python; in the KiCad container it gets the work and program folders only."""
    from haslam.board import pcbnew_io
    env = dict(os.environ, APPTAINER_CONTAINALL="1", APPTAINER_NO_HOME="1", APPTAINER_BIND=f"{work},{inst}:{inst}:ro")
    return run([*pcbnew_io.kicad_python(), str(script), *map(str, args)], log_path, 3600, env=env)


def trouting(board, workdir, *, cpu_s, setups=4, jobs=1, log=print):
    """Route `board` with Trouting's first `setups` setups, `jobs` at once, each for cpu_s / setups counted seconds. The
    result does not depend on `jobs`. Its `board` is the routed board, None without one."""
    wd = Path(workdir).resolve()
    _beside(board, wd)
    inst, lg = home("trouting"), wd / "router.log"
    script, out, routes = inst / "trouting_kicad.py", wd / "routed.kicad_pcb", wd / "routes.json"
    steps = [_kicad_python(script, ["dump", wd / "board.kicad_pcb", wd / "board.json", "--rip-up"], wd, inst, lg)]
    summary = None
    if (wd / "board.json").exists() and not steps[-1]["rc"]:
        a = dict(board=str(wd / "board.json"), out=str(routes), tries=int(setups), jobs=int(jobs),
                 seconds=cpu_s / setups, step_s=budget.RATES["trouting_pop"])
        (wd / "drive.py").write_text(_TROUTING)
        # the limit is the counted one; the kill allows for what follows a setup's negotiation (at least as long again)
        steps.append(run(sandbox(["/usr/bin/python3", "-I", wd / "drive.py", json.dumps(a)], wd, {inst: "/trouting"}), lg,
                         3.0 * cpu_s + 300))
        if routes.exists() and not steps[-1]["rc"]:
            summary = json.loads(routes.with_name(routes.name + ".summary").read_text())
            steps.append(_kicad_python(script, ["apply", wd / "board.kicad_pcb", routes, out, "--rip-up"], wd, inst, lg))
    res = dict(rc=steps[-1]["rc"], killed=steps[-1]["killed"], max_rss_mb=max(r["max_rss_mb"] for r in steps),
               seconds=round(sum(r["seconds"] for r in steps), 2), cpu_s=round(sum(r["cpu_s"] for r in steps), 2), summary=summary)
    res["board"] = str(out) if out.exists() and not res["rc"] else None
    res["ok"] = res["board"] is not None
    log(f"trouting: rc={res['rc']} {res['seconds']:.0f} s wall, {res['cpu_s']:.0f} s CPU, {summary}")
    return res
