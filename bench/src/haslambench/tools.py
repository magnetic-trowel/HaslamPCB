# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate and drive external tools: kicad-cli, KiCad's Python (pcbnew), Freerouting."""
import functools
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from importlib import resources
from pathlib import Path

HASLAM_HOME = Path(os.environ.get("HASLAM_HOME", Path.home() / ".cache" / "haslambench"))

# Violation types that depend on the local library setup, not on the board.
ENV_DEPENDENT_CHECKS = ("lib_footprint_issues", "lib_footprint_mismatch")

# KiCad versions the docs, the DRC-rule checker's drift tests (haslam/tests/test_board_dru_check.py) and the
# container image were checked on; `haslambench doctor` warns on any other. Add a version here only after
# those tests pass on it (10.0.8: 60 passed, 1 skipped, bme280-array FRICTION F20).
KICAD_TESTED_VERSIONS = ("10.0.7", "10.0.8")   # the design flow (docs, DRU drift tests) was checked on these
# Benchmark comparability: main's control runs on this KiCad and this Freerouting fork (bench/freerouting.ref; haslamres
# sprint). Results from a host with another KiCad or fork are not comparable with them (DRC differs between KiCad
# versions); doctor warns. Move CONTROL_FORK with bench/freerouting.ref.
BASELINE_KICAD = "10.0.7"
CONTROL_FORK = "2f6c369"


class ToolError(RuntimeError):
    pass


# --- resource accounting -------------------------------------------------------------
# Every external process (method, router, KiCad) runs through run_measured, which reads its
# CPU time and peak memory from wait4. Totals accumulate per thread, so the runner (one
# attempt per thread) can split them into method, scoring and probe costs.
#
# The command is not spawned from the runner directly. On exec, Linux folds the high-water
# RSS of the address space being replaced into the new process's ru_maxrss
# (exec_mmap -> setmax_mm_hiwater_rss). Python spawns with vfork/posix_spawn, so that is
# the runner's own address space, and every child reported at least the runner's peak RSS
# (a 1 MB /bin/true read as GBs). _LAUNCHER, a fresh `python -I -S` process of ~10 MB,
# forks and execs the command from its own small address space, reaps it with wait4 and
# reports the command's rusage on a pipe. max_rss_mb is therefore the peak RSS of the
# largest single process in the command's tree (ru_maxrss is a per-process maximum, not
# a sum over the tree), with a floor of the launcher's ~10 MB.
#
# The launcher is a child subreaper and reports RUSAGE_CHILDREN after reaping its orphans.
# wait4 on the command alone lost the whole sandbox: bwrap --unshare-pid takes the exit
# status of its pid 1 from an eventfd and exits without reaping it (bubblewrap.c,
# monitor_child), so every --command method read ~0 CPU seconds (haslamres index: 0.0 for all
# 50+ sandboxed methods, while restart.py's own count for one run was 6,199 CPU s).

_usage = threading.local()

_LAUNCHER = r"""
import os, sys, time, resource
fd = int(sys.argv[1]); argv = sys.argv[2:]
os.set_inheritable(fd, False)
try:  # orphans of the command (bwrap's pid 1) are re-parented here, so their CPU is reaped and counted
    import ctypes
    ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0)  # PR_SET_CHILD_SUBREAPER
except Exception:
    pass
er, ew = os.pipe()
pid = os.fork()
if pid == 0:
    try:
        os.setpgid(0, 0)
        os.execvp(argv[0], argv)
    except OSError as e:
        os.write(ew, str(e.errno).encode())
    os._exit(127)
try:
    os.setpgid(pid, pid)
except OSError:
    pass
os.close(ew)
os.write(fd, b"pid %d\n" % pid)
err = os.read(er, 64)
if err:
    os.write(fd, b"exec %s\n" % err)
_, status, ru = os.wait4(pid, 0)
end = time.monotonic() + REAP_S
while True:  # reap what the command left (bwrap exits before its pid 1 is reaped), for a short while
    try:
        if os.wait4(-1, os.WNOHANG)[0] == 0:
            if time.monotonic() > end:
                break
            time.sleep(0.02)
    except ChildProcessError:
        break
ru = resource.getrusage(resource.RUSAGE_CHILDREN)  # every descendant reaped, whoever reaped it
os.write(fd, ("done %d %r %r %d\n" % (status, ru.ru_utime, ru.ru_stime, ru.ru_maxrss)).encode())
""".replace("REAP_S", "5.0")


def usage_take():
    """Return and reset this thread's accumulated usage of external processes."""
    u = getattr(_usage, "u", None) or dict(cpu_user_s=0.0, cpu_sys_s=0.0, max_rss_mb=0.0, processes=0)
    _usage.u = None
    return dict(cpu_s=round(u["cpu_user_s"] + u["cpu_sys_s"], 3), cpu_user_s=round(u["cpu_user_s"], 3),
                cpu_sys_s=round(u["cpu_sys_s"], 3), max_rss_mb=round(u["max_rss_mb"], 1),
                processes=u["processes"])


def _account(utime, stime, maxrss_kib=None):
    u = getattr(_usage, "u", None)
    if u is None:
        u = _usage.u = dict(cpu_user_s=0.0, cpu_sys_s=0.0, max_rss_mb=0.0, processes=0)
    u["cpu_user_s"] += utime
    u["cpu_sys_s"] += stime
    if maxrss_kib is not None:
        u["max_rss_mb"] = max(u["max_rss_mb"], maxrss_kib / 1024.0)  # Linux: KiB
    u["processes"] += 1


def _read_fd(fd, block):
    os.set_blocking(fd, block)
    data = b""
    while True:
        try:
            b = os.read(fd, 4096)
        except BlockingIOError:
            break
        if not b:
            break
        data += b
    return data


def _parse_report(data):
    rep = {}
    for line in data.decode(errors="replace").splitlines():
        k, _, v = line.partition(" ")
        rep[k] = v.split()
    return rep


class Stalled(subprocess.TimeoutExpired):
    """The command made no CPU progress for `stall` seconds (see run_measured)."""

    def __init__(self, cmd, timeout, stall, output=None, stderr=None):
        super().__init__(cmd, timeout, output=output, stderr=stderr)
        self.stall = stall

    def __str__(self):
        return f"Command {self.cmd!r} made no CPU progress for {self.stall} seconds"


# A command whose process tree uses less than this share of one core over the whole stall
# window is waiting on something that will not come (KiCad's zone filler polls a deadlocked
# job graph at ~0.4% of a core).
STALL_CPU_SHARE = 0.02
_CLK_TCK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


def _tree_cpu_s(pid):
    """CPU seconds of a live process and its descendants, including reaped children
    (Linux /proc; 0 elsewhere)."""
    ticks, stack, seen = 0, [pid], set()
    while stack:
        q = stack.pop()
        if q in seen:
            continue
        seen.add(q)
        try:
            with open(f"/proc/{q}/stat") as f:
                fields = f.read().rpartition(")")[2].split()
            ticks += sum(int(x) for x in fields[11:15])  # utime stime cutime cstime
            for t in os.listdir(f"/proc/{q}/task"):
                with open(f"/proc/{q}/task/{t}/children") as f:
                    stack += [int(c) for c in f.read().split()]
        except (OSError, ValueError, IndexError):
            pass
    return ticks / _CLK_TCK


def run_measured(cmd, timeout=None, cwd=None, env=None, stall=None):
    """subprocess.run(cmd, capture_output=True, text=True) that also accounts the process
    tree's CPU time and peak RSS (wait4, via _LAUNCHER), and kills the whole tree on
    timeout (raises subprocess.TimeoutExpired like subprocess.run).

    With `stall` (seconds), the tree is also killed once it has used less than
    STALL_CPU_SHARE of one core over the last `stall` seconds, and Stalled (a
    TimeoutExpired) is raised: a hang is cut short instead of waiting out the timeout."""
    cmd = [os.fspath(c) for c in cmd]
    rfd, wfd = os.pipe()
    try:
        p = subprocess.Popen([sys.executable, "-I", "-S", "-c", _LAUNCHER, str(wfd), *cmd],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd, env=env,
                             errors="replace", start_new_session=True, pass_fds=(wfd,))
    finally:
        os.close(wfd)
    chunks = {}

    def read(name, f):
        chunks[name] = f.read()

    readers = [threading.Thread(target=read, args=(n, f), daemon=True)
               for n, f in (("out", p.stdout), ("err", p.stderr))]
    for t in readers:
        t.start()
    start = time.monotonic()
    deadline = start + timeout if timeout else None
    timed_out = stalled = False
    tree_s = 0.0
    early = b""
    samples, next_sample = [], start
    try:
        while True:
            pid, status, ru = os.wait4(p.pid, os.WNOHANG)
            if pid:
                break
            now = time.monotonic()
            if stall and now >= next_sample:
                next_sample = now + min(5.0, stall / 4)
                samples.append((now, _tree_cpu_s(p.pid)))
                while len(samples) > 1 and samples[1][0] <= now - stall:
                    samples.pop(0)
                t0, c0 = samples[0]
                stalled = now - t0 >= stall and samples[-1][1] - c0 < STALL_CPU_SHARE * (now - t0)
            if stalled or (deadline and now > deadline):
                timed_out = True
                # The tree's CPU up to now, read before the kill: the launcher's report can be lost in the kill (it
                # is killed itself when reaping takes over 10 s), and its fallback then counts the launcher alone
                # (pst-m3-r2: runs killed at the deadline after 5,339 s read 0.05 CPU s).
                tree_s = _tree_cpu_s(p.pid)
                # Kill the command's group first so the launcher can still reap it and
                # report its usage; then the launcher itself.
                early = _read_fd(rfd, block=False)
                rep = _parse_report(early)
                for g in [int(rep["pid"][0])] if "pid" in rep else []:
                    try:
                        os.killpg(g, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                end = time.monotonic() + 10
                while not pid and time.monotonic() < end:
                    pid, status, ru = os.wait4(p.pid, os.WNOHANG)
                    time.sleep(0.05)
                if not pid:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    pid, status, ru = os.wait4(p.pid, 0)
                break
            time.sleep(0.05)
        rest = _read_fd(rfd, block=True)
    finally:
        os.close(rfd)
    rep = _parse_report(early + rest)
    if "pid" in rep and timed_out:  # the pid may have arrived only after the first read
        try:
            os.killpg(int(rep["pid"][0]), signal.SIGKILL)
        except ProcessLookupError:
            pass
    for t in readers:
        t.join(timeout=30)
    out, err = chunks.get("out", ""), chunks.get("err", "")
    if "done" in rep:
        st, ut, syt, mx = rep["done"]
        p.returncode = os.waitstatus_to_exitcode(int(st))
        ut, syt, mx = float(ut), float(syt), int(mx)
    else:  # launcher killed before it could reap the command: CPU of what it reaped, no peak
        p.returncode = os.waitstatus_to_exitcode(status)
        ut, syt, mx = ru.ru_utime, ru.ru_stime, None
    # a killed tree: at least the CPU it had used when it was killed (the split into user and system time is not
    # known for the difference; it is counted as user time)
    _account(ut + max(0.0, tree_s - ut - syt), syt, mx)
    if "exec" in rep and not timed_out:
        e = int(rep["exec"][0])
        raise OSError(e, os.strerror(e), cmd[0])
    if stalled:
        raise Stalled(cmd, timeout, stall, output=out, stderr=err)
    if timed_out:
        raise subprocess.TimeoutExpired(cmd, timeout, output=out, stderr=err)
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def _first_existing(cands):
    for c in cands:
        if c and Path(c).exists():
            return str(c)
    return None


def _env_cmd(name):
    """An environment variable holding a command, possibly with a wrapper prefix."""
    v = os.environ.get(name)
    return shlex.split(v) if v else None


@functools.lru_cache(maxsize=None)
def kicad_cli():
    """Command prefix for kicad-cli.

    HASLAM_KICAD_CLI overrides it (may include a wrapper, e.g. "flatpak run
    --command=kicad-cli org.kicad.KiCad"); HASLAM_KICAD_WRAP prefixes the default name
    (e.g. "apptainer exec ~/kicad.sif" for KiCad in a container, no root needed).
    """
    cmd = _env_cmd("HASLAM_KICAD_CLI")
    if cmd:
        return cmd
    wrap = _env_cmd("HASLAM_KICAD_WRAP")
    if wrap:
        return [*wrap, "kicad-cli"]
    path = shutil.which("kicad-cli") or _first_existing([
        "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli",
        r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe",
    ])
    if not path:
        raise ToolError("kicad-cli not found; install KiCad 10, or set HASLAM_KICAD_CLI / HASLAM_KICAD_WRAP")
    return [path]


@functools.lru_cache(maxsize=None)
def kicad_python():
    """Command prefix for a Python that can `import pcbnew` (HASLAM_KICAD_PYTHON / HASLAM_KICAD_WRAP)."""
    cmd = _env_cmd("HASLAM_KICAD_PYTHON")
    wrap = _env_cmd("HASLAM_KICAD_WRAP")
    if cmd:
        cands = [cmd]
    elif wrap:
        cands = [[*wrap, "python3"]]
    else:
        cands = [[c] for c in ("/usr/bin/python3", "/usr/bin/python3.12", "/usr/bin/python3.11",
                               "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3",
                               r"C:\Program Files\KiCad\10.0\bin\python.exe") if Path(c).exists()]
    for c in cands:
        try:
            r = subprocess.run([*c, "-c", "import pcbnew"], capture_output=True, timeout=300)
        except OSError:
            continue
        if r.returncode == 0:
            return c
    raise ToolError("no Python with pcbnew found; set HASLAM_KICAD_PYTHON or HASLAM_KICAD_WRAP")


FR_PIN = "haslam-freerouting.pin"   # the same pin as the bridge (haslam.route.freerouting): the fork is the control
FR_REF_FILE = Path(__file__).resolve().parents[2] / "freerouting.ref"   # bench/freerouting.ref


def freerouting_ref(path=FR_REF_FILE):
    """The control's Freerouting fork ref (short sha) from bench/freerouting.ref: its first line that is not a
    comment. setup.sh --all builds and pins this ref; None when the file is absent (an installed wheel)."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return None
    return next((ln.split("#")[0].strip() for ln in lines if ln.split("#")[0].strip()), None)


def _fr_command(path):
    return ["java", "-jar", str(path)] if str(path).endswith(".jar") else [str(path)]


@functools.lru_cache(maxsize=None)
def freerouting_cmd():
    """Command prefix for the benchmark's Freerouting: HASLAM_FREEROUTING, else the build named in
    HASLAM_HOME/haslam-freerouting.pin (a path, absolute or relative to HASLAM_HOME; the bridge uses the
    same pin, written by tools/research/routing/install_freerouting_fork.sh REF --pin). Never the
    newest install: picking by sort order made an RC nightly installed beside 2.5.0 the default.
    There is no stock default; upstream releases run only when named. Raises ToolError when none
    is set or the pinned build is missing."""
    env = os.environ.get("HASLAM_FREEROUTING")
    if env:
        return _fr_command(env)
    pin = HASLAM_HOME / FR_PIN
    if pin.is_file():
        text = pin.read_text().strip()
        path = Path(text).expanduser()
        if not path.is_absolute():
            path = HASLAM_HOME / path
        if not text or not path.is_file():
            raise ToolError(f"{pin} names {text!r}, which is not a file: fix or rewrite the pin")
        return _fr_command(path)
    raise ToolError(f"No Freerouting is pinned: set HASLAM_FREEROUTING, or write a build's path into {pin} "
                    "(tools/research/routing/install_freerouting_fork.sh REF --pin does)")


def freerouting_identity(cmd):
    """{path, file, sha256, source_commit} of the program a Freerouting command runs (the jar of a native bundle, else
    the file itself), for the run's records; {} when it cannot be read. `source_commit` (the fork's short commit, from
    the bundle's VERSION written by install_freerouting_fork.sh, else its haslam-freerouting-fork-<sha> folder name;
    None for other builds) identifies the control: jars built from one commit differ byte-wise (the build date is
    embedded), so `sha256` differs between hosts for the same control and is information only (FRICTION F63)."""
    path = Path(cmd[-1] if cmd[:2] == ["java", "-jar"] else cmd[0])
    target = path
    if not str(path).endswith(".jar"):
        jars = sorted(path.resolve().parent.parent.glob("lib/**/*.jar"))
        if jars:
            target = jars[0]
    commit = None
    for d in (path.resolve().parent.parent, path.resolve().parent):
        v = d / "VERSION"
        if v.is_file():
            commit = (v.read_text(errors="replace").split() or [None])[0]
            break
    if commit is None:
        m = re.search(r"haslam-freerouting-fork-([0-9a-f]{7,40})", str(path))
        commit = m.group(1) if m else None
    try:
        h = hashlib.sha256()
        with open(target, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return dict(path=str(path), file=str(target), sha256=h.hexdigest(), source_commit=commit)
    except OSError:
        return {}


def ops_script():
    return str(resources.files("haslambench") / "kicad_scripts" / "pcbnew_ops.py")


def run_ops(op, *args, timeout=600):
    """Run a pcbnew operation in KiCad's Python; return its JSON result. A run killed by a
    signal with no result (KiCad crashes are sometimes transient) is retried once."""
    cmd = [*kicad_python(), ops_script(), op, *map(str, args)]
    for retry in (True, False):
        try:
            r = run_measured(cmd, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise ToolError(f"pcbnew {op} timed out after {timeout}s")
        lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
        if lines or r.returncode >= 0 or not retry:
            break
    if not lines:
        raise ToolError(f"pcbnew {op} produced no result (rc={r.returncode}): {r.stderr[-800:]}")
    res = json.loads(lines[-1])
    if not res.get("ok"):
        raise ToolError(f"pcbnew {op} failed: {res.get('error')}")
    return res


TRACK_CHECK = "all-track-errors/1"


def run_drc(board, out_json, timeout=None, stall=None):
    """kicad-cli DRC with zone refill; returns the parsed JSON report.

    Timeout defaults to $HASLAM_DRC_TIMEOUT or 900 s (zone refill on big boards is slow).
    A DRC that makes no CPU progress for `stall` seconds ($HASLAM_DRC_STALL, default 600;
    0 disables) is a hang and fails early (see run_measured).
    """
    timeout = timeout or float(os.environ.get("HASLAM_DRC_TIMEOUT", 900))
    stall = float(os.environ.get("HASLAM_DRC_STALL", 600)) if stall is None else stall
    board = Path(board)
    # absolute paths, so wrapped (containerised) kicad-cli does not depend on the cwd
    Path(out_json).unlink(missing_ok=True)
    cmd = [*kicad_cli(), "pcb", "drc", "--all-track-errors", "--format", "json", "--refill-zones", "--severity-all",
           "--units", "mm", "-o", str(Path(out_json).resolve()), str(board.resolve())]
    for retry in (True, False):
        try:
            r = run_measured(cmd, timeout=timeout, cwd=board.parent, stall=stall or None)
        except Stalled:
            raise ToolError(f"DRC stalled: no CPU progress for {stall}s (KiCad hang)")
        except subprocess.TimeoutExpired:
            raise ToolError(f"DRC timed out after {timeout}s")
        # killed by a signal without a report: KiCad crashes are sometimes transient, retry once
        if Path(out_json).exists() or r.returncode >= 0 or not retry:
            break
    if not Path(out_json).exists():
        raise ToolError(f"DRC failed (rc={r.returncode}): {(r.stdout + r.stderr)[-800:]}")
    with open(out_json) as f:
        report = json.load(f)
    report["track_check"] = TRACK_CHECK
    return report


# "Pad 1 of U1 on F.Cu", "Footprint U1"; "Footprint text of U1 (${REV})" names U1, not a part called "text"
_ITEM_REF = re.compile(r"(?:^Footprint (?!text of )| of )(\S+)")
_KEEPOUT_OWNER = re.compile(r"keepout area of (\S+?)\)?$")


def drc_item_refs(v):
    """(footprint refs, board items) of a violation: each item's ref ("... of REF ..." or "Footprint REF"),
    or a board item (edge, zone, track, board text or graphic) when it names none; plus the footprint whose
    own keepout an items_not_allowed names ("keepout area of REF"), else a board-level rule area as a board
    item. A footprint item whose ref KiCad prints empty gives None (unknown)."""
    refs, board = set(), 0
    for it in v.get("items") or []:
        d = it.get("description") or ""
        m = _ITEM_REF.search(d)
        if m and m.group(1) and m.group(1) != "on":
            refs.add(m.group(1))
        elif " of " in d or d.startswith("Footprint"):
            return None
        else:
            board += 1
    desc = v.get("description") or ""
    m = _KEEPOUT_OWNER.search(desc.strip())
    if m:
        refs.add(m.group(1))
    elif "keepout area" in desc or "rule area" in desc:
        board += 1
    return refs, board


def within_footprint(v, refs):
    """A violation between items of one footprint only (its own pads, copper, holes, edge cuts or keepout):
    the library's, the same wherever the part is placed (user decision 2026-11-22). `refs`: each ref on the
    board -> the fixed flag of every footprint holding it (score.footprint_refs). A ref two footprints share
    names neither (REF**, logos, copied mounting holes): stacking two of them is a placement error, so only
    a ref held by one footprint can make a violation `within`; without `refs` none does."""
    got = drc_item_refs(v) if refs else None
    return got is not None and got[1] == 0 and len(got[0]) == 1 and len(refs.get(min(got[0]), ())) == 1


def locked_only(v, refs):
    """A violation between items of locked parts only, or of locked parts and the board (its edge, zones,
    keepouts): an error of the input that no method can change (user decision 2026-11-22). `refs` as
    within_footprint: a ref counts as locked when every footprint holding it may not move (locked, or
    carrying Edge.Cuts), so a shared ref is exact here."""
    got = drc_item_refs(v) if refs else None
    return got is not None and bool(got[0]) and all(r in refs and all(refs[r]) for r in got[0])


def drc_by_scope(report, ignore=ENV_DEPENDENT_CHECKS, refs=None):
    """Error counts by type, split: `within` (inside one footprint, within_footprint), `locked` (else, locked
    parts only, locked_only) and `between` (the rest: what a placement can change). Without `refs` (the
    board's footprints, score.footprint_refs) every error is `between`. Severities as summarize_drc."""
    between, within, lock = {}, {}, {}
    for v in report.get("violations", []):
        if v.get("type") in ignore or v.get("severity") != "error":
            continue
        d = within if within_footprint(v, refs) else lock if locked_only(v, refs) else between
        d[v["type"]] = d.get(v["type"], 0) + 1
    return dict(between=between, within=within, locked=lock)


# KiCad's shorting_items message names the two nets it found joined, "Items shorting two nets (nets A and B)";
# an item that carries no net (board text, graphics, net-less copper) is named "<no net>".
_NETLESS_SHORT = "(nets <no net> and <no net>)"


def netless_short(v):
    """A shorting_items violation whose items carry no net at all (e.g. a board text "L1" touching net-less
    copper): it joins no two nets, so it is not a short (score 16)."""
    return v.get("type") == "shorting_items" and (v.get("description") or "").rstrip().endswith(_NETLESS_SHORT)


# Types KiCad reports without naming an item, about texts of the board file a method cannot write (the scorer
# transplants poses and copper only). Listed, not "every violation without an item": one a method causes is its own.
ITEMLESS_INPUT_TYPES = ("unresolved_variable",)


def no_outline(v):
    """KiCad's invalid_outline for a board without any edge: a defect of the task input itself (there is nothing to
    place or route within), never inherited: score.blocking_errors reports the task as defective."""
    return v.get("type") == "invalid_outline" and "no edges found" in (v.get("description") or "")


def violation_key(v):
    """What identifies a DRC violation across two boards made from one task input: its type and the uuids of its
    items (order-free); its type and text for an ITEMLESS_INPUT_TYPES violation that names no item. None when an item
    has no uuid, and for a missing outline (no_outline): such a violation is never matched."""
    if no_outline(v):
        return None
    if not v.get("items") and v.get("type") in ITEMLESS_INPUT_TYPES:
        return v["type"], v.get("description") or ""
    uu = [it.get("uuid") for it in v.get("items") or []]
    if not uu or not all(uu):
        return None
    return v.get("type"), tuple(sorted(uu))


def _key_counts(report):
    out = {}
    for b in (report or {}).get("violations", []):
        k = violation_key(b)
        if k is not None:
            out[k] = out.get(k, 0) + 1
    return out


def rigid_violation(v, refs):
    """Whether no placement can change a violation: its items are of one footprint only (within_footprint), of
    locked parts and the board (locked_only), or of the board alone (edge, zones, board text and graphics:
    drc_item_refs names no footprint). Then the same violation in a task input and in an output is the input's,
    not the method's. Needs `refs` (score.footprint_refs)."""
    got = drc_item_refs(v) if refs else None
    if got is None:
        return False
    if not v.get("items"):
        return v.get("type") in ITEMLESS_INPUT_TYPES
    return (not got[0] and got[1] > 0) or within_footprint(v, refs) or locked_only(v, refs)


def split_drc(report, base=None, fixed=None, ignore=ENV_DEPENDENT_CHECKS, unsure=()):
    """The violations of a DRC report (ignored checks left out), split three ways (score 16):
      netless    shorting_items between items that carry no net (netless_short): not shorts, dropped;
      inherited  violations the task input already has (`base`: the input's own DRC report): the same type
                 between the same items by uuid (violation_key), each of base's violations matched at most once,
                 and `fixed(v)` true when given (the caller's rule that no allowed change can move the items
                 relative to each other);
      own        the rest: the method's.
    Without `base` nothing is inherited. Severity is not compared: the input and the output share one project.
    Types in `unsure` are never inherited: where the output's report lists only the first violations of a type (its
    cap), the unlisted ones may be the method's, so none of that type is taken off its count."""
    avail = _key_counts(base)
    own, inherited, netless = [], [], []
    for v in report.get("violations", []):
        if v.get("type") in ignore:
            continue
        if netless_short(v):
            netless.append(v)
            continue
        k = violation_key(v)
        if k is not None and avail.get(k) and v.get("type") not in unsure and (fixed is None or fixed(v)):
            avail[k] -= 1
            inherited.append(v)
        else:
            own.append(v)
    return dict(own=own, inherited=inherited, netless=netless)


def unmatched_errors(violations, other):
    """The error-level violations of a list that the DRC report `other` does not have (the same type between the
    same items by uuid, each of other's violations matched at most once)."""
    avail = _key_counts(other)
    out = []
    for v in violations:
        if v.get("severity") != "error":
            continue
        k = violation_key(v)
        if k is not None and avail.get(k):
            avail[k] -= 1
        else:
            out.append(v)
    return out


def errors_by_type(violations):
    """{type: n} of the error-level violations of a list."""
    out = {}
    for v in violations:
        if v.get("severity") == "error":
            out[v["type"]] = out.get(v["type"], 0) + 1
    return out


def summarize_drc(report, ignore=ENV_DEPENDENT_CHECKS):
    """Counts used for scoring. Severities come from the board's own project settings."""
    errors, warnings, by_type = 0, 0, {}
    for v in report.get("violations", []):
        if v.get("type") in ignore:
            continue
        sev = v.get("severity")
        if sev == "error":
            errors += 1
            by_type[v["type"]] = by_type.get(v["type"], 0) + 1
        elif sev == "warning":
            warnings += 1
    return dict(unconnected=len(report.get("unconnected_items", [])), errors=errors,
                warnings=warnings, errors_by_type=by_type)


@functools.lru_cache(maxsize=None)
def versions():
    out = {}
    try:
        out["kicad_cli"] = subprocess.run([*kicad_cli(), "version"], capture_output=True, text=True,
                                          timeout=60).stdout.strip()
    except (ToolError, OSError) as e:
        out["kicad_cli"] = f"unavailable: {e}"
    try:
        out["kicad_python"] = " ".join(kicad_python())
    except ToolError as e:
        out["kicad_python"] = f"unavailable: {e}"
    try:
        cmd = freerouting_cmd()
        out["freerouting"] = " ".join(cmd)
        out["freerouting_identity"] = freerouting_identity(cmd)
    except ToolError as e:
        out["freerouting"] = f"unavailable: {e}"
    return out
