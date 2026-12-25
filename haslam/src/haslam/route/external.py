# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Other people's routers in the bridge's first-router slot (bridge opts first_router "rubberrouter",
"trouting", "freerouting-build"). Every stage after the first routing is the bridge's own.

None of their source is here: each is a separate program, installed by
tools/research/routing/external/install_external_routers.sh into HASLAM_HOME/external-routers/<name>
(HASLAM_EXTERNAL_ROUTERS names another folder), and run in a bwrap sandbox that has no network and sees only
the system's libraries, the program (read only) and one work folder.

- rubberrouter (https://github.com/fjalvingh/topologicalrouter, GPL-3.0): KiCad's own DSN export with the board,
  project and rule files beside it, which it reads for the custom rules, zones and holes; writes a session.
  It has no time limit: a run past the CPU limit is killed and leaves no board. It drops wiring that is not
  locked, so it gets the board without the bridge's plane escapes and lays its own.
- trouting (https://github.com/TommyHolt/trouting, MIT): the board itself, through its KiCad script; it takes a
  time limit and keeps its best try. Unlocked wiring is dropped too.
- freerouting-build: another Freerouting (opts external_build, a folder with a freerouting*.jar) on the DSN the
  fork gets. With external_board it is also given the board and its project, from which releases from 2.6.0
  read the zones' fill settings, netless copper and minimum widths. The .kicad_dru stays away: the DSN already
  carries those rules (constraints.plan), and 2.6.0 would apply them a second time on other class names.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

HASLAM_HOME = Path(os.environ.get("HASLAM_HOME", Path.home() / ".cache" / "haslambench"))
ROUTERS = ("rubberrouter", "trouting", "freerouting-build")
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


def java():
    p = Path(os.environ.get("HASLAM_JAVA_HOME") or HASLAM_HOME / "jdk-25").resolve()
    if not (p / "bin" / "java").exists():
        raise ExternalRouterError(f"no Java 25 at {p} (HASLAM_JAVA_HOME)")
    return p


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
    """Run a command to its end or its CPU limit. Returns dict(rc, seconds, cpu_s, max_rss_mb, killed)."""
    t0, killed, seen = time.monotonic(), None, 0.0
    with open(log_path, "ab") as lf:
        p = subprocess.Popen(list(map(str, argv)), stdout=lf, stderr=subprocess.STDOUT, start_new_session=True, env=env)
        while True:
            pid, status, ru = os.wait4(p.pid, os.WNOHANG)
            if pid:
                break
            seen = max(seen, tree_cpu_s(p.pid))
            if seen > cpu_limit_s or time.monotonic() - t0 > WALL_FACTOR * cpu_limit_s + 300:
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


def rubberrouter(board, dsn, workdir, *, cpu_s, threads=4, seed=0, heap_gb=4, log=print):
    """Route `board` (its KiCad DSN export at `dsn`). The result's `ses` is the session, None without one."""
    wd = Path(workdir).resolve()
    _beside(board, wd)
    shutil.copy2(dsn, wd / "board.dsn")
    inst, jdk, ses = home("rubberrouter"), java(), wd / "out.ses"
    argv = ["/jdk/bin/java", f"-Xmx{int(heap_gb)}g", f"-XX:ActiveProcessorCount={int(threads)}", "-Djava.awt.headless=true",
            "-cp", "/rr/*", "to.etc.rr.Main", wd / "board.dsn", "-o", ses, "--workers", int(threads), "--heat", int(threads),
            "--seed", int(seed), "--no-teardrops", "--quiet", "--notes", wd / "notes.json"]
    res = run(sandbox(argv, wd, {jdk: "/jdk", inst: "/rr"}), wd / "router.log", cpu_s)
    res["ses"] = str(ses) if ses.exists() and ses.stat().st_size and not res["killed"] else None
    try:
        res["summary"] = json.loads((wd / "notes.json").read_text()).get("summary")
    except (OSError, ValueError, AttributeError):
        res["summary"] = None
    res["ok"] = res["ses"] is not None
    log(f"rubberrouter: rc={res['rc']} {res['seconds']:.0f} s wall, {res['cpu_s']:.0f} s CPU, killed {res['killed']}")
    return res


_TROUTING = """import json, sys
sys.path[:0] = ["/trouting", "/trouting/site"]
from trouting import cli
a = json.loads(sys.argv[1])
best = cli.route_portfolio(a["board"], a["tries"], a["tries"], lambda m: print(m, flush=True), minutes=a["minutes"])
json.dump(best["out"], open(a["out"], "w"))
"""


def _kicad_python(script, args, work, inst, log_path):
    """Trouting's KiCad script in the KiCad container, which gets the work and program folders only."""
    import shlex
    env = dict(os.environ, APPTAINER_CONTAINALL="1", APPTAINER_NO_HOME="1", APPTAINER_BIND=f"{work},{inst}:{inst}:ro")
    argv = [*shlex.split(os.environ.get("HASLAM_KICAD_WRAP", "")), "python3", str(script), *map(str, args)]
    return run(argv, log_path, 3600, env=env)


def trouting(board, workdir, *, cpu_s, threads=6, log=print):
    """Route `board` with `threads` of Trouting's setups at once, each for cpu_s / threads. The result's
    `board` is the routed board, None without one."""
    wd = Path(workdir).resolve()
    _beside(board, wd)
    inst, lg = home("trouting"), wd / "router.log"
    script, out = inst / "trouting_kicad.py", wd / "routed.kicad_pcb"
    dump = _kicad_python(script, ["dump", wd / "board.kicad_pcb", wd / "board.json", "--rip-up"], wd, inst, lg)
    res = dict(rc=dump["rc"], seconds=dump["seconds"], cpu_s=dump["cpu_s"], killed=dump["killed"], max_rss_mb=0.0)
    if (wd / "board.json").exists() and not dump["rc"]:
        a = dict(board=str(wd / "board.json"), out=str(wd / "routes.json"), tries=int(threads),
                 minutes=max(1.0, cpu_s / threads / 60.0))
        (wd / "drive.py").write_text(_TROUTING)
        # the limit is Trouting's own; the kill allows for what it does after its negotiation (at least as long again)
        r = run(sandbox(["/usr/bin/python3", "-I", wd / "drive.py", json.dumps(a)], wd, {inst: "/trouting"}), lg,
                3.0 * cpu_s + 300)
        res.update(rc=r["rc"], killed=r["killed"], max_rss_mb=r["max_rss_mb"], seconds=round(res["seconds"] + r["seconds"], 2),
                   cpu_s=round(res["cpu_s"] + r["cpu_s"], 2))
        if (wd / "routes.json").exists() and not r["rc"]:
            ap = _kicad_python(script, ["apply", wd / "board.kicad_pcb", wd / "routes.json", out, "--rip-up"], wd, inst, lg)
            res["cpu_s"] = round(res["cpu_s"] + ap["cpu_s"], 2)
            res["summary"] = dict(unrouted=len(json.loads((wd / "routes.json").read_text()).get("unrouted") or []))
    res["board"] = str(out) if out.exists() else None
    res["ok"] = res["board"] is not None
    log(f"trouting: rc={res['rc']} {res['seconds']:.0f} s wall, {res['cpu_s']:.0f} s CPU, {res.get('summary')}")
    return res


def freerouting_command(build, workdir, board=None):
    """(command prefix, design files) that run the Freerouting jar in folder `build` in the sandbox on files of
    `workdir`; the design files are copies of `board` and its project, given with the DSN (freerouting.using)."""
    build, wd = Path(build).expanduser().resolve(), Path(workdir).resolve()
    jars = sorted(build.glob("freerouting*.jar"))
    if len(jars) != 1:
        raise ExternalRouterError(f"{len(jars)} freerouting*.jar in {build}: want one")
    files = []
    if board is not None:
        _beside(board, wd / "board-files", (".kicad_pcb", ".kicad_pro"))
        files = sorted((wd / "board-files").iterdir())
    jdk = java()
    opts = os.environ.get("JAVA_TOOL_OPTIONS", "-Xmx2g -XX:ActiveProcessorCount=2").split()
    return sandbox([jdk / "bin" / "java", *opts, "-jar", jars[0]], wd, {jdk: jdk, jars[0]: jars[0]}), files
