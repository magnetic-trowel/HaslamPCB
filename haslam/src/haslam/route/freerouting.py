# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run Freerouting (2.5.x CLI) on a DSN with explicit, isolated settings.

Freerouting merges settings from defaults, `freerouting.json` in its user-data folder,
the DSN, environment variables named FREEROUTING__* and the command line (in that order of
precedence). A host's leftover freerouting.json or environment could silently change
results, so every run gets a private, empty user-data
folder (`--user_data_path`) and an environment without FREEROUTING__* variables, and every
setting the bridge depends on is passed on the command line.

The build is always named, never guessed (command()): HASLAM_BRIDGE_FREEROUTING, else the build
pinned in HASLAM_HOME/haslam-freerouting.pin (default HASLAM_HOME ~/.cache/haslambench; written by
tools/research/routing/install_freerouting_fork.sh REF --pin), else HASLAM_FREEROUTING; with none of
them it fails. It used to take the newest HASLAM_HOME/haslam-freerouting-fork-* by file time, so an
experiment's wrapper installed there silently became every run's router. The bridge wants the
magnetic-trowel fork (it honours `min_trace_width_um`). Settings an older build does not know are
logged as unknown and ignored.
"""
import re

from haslam import budget, proc
import contextlib
import fcntl
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import stepcache

HASLAM_HOME = Path(os.environ.get("HASLAM_HOME", Path.home() / ".cache" / "haslambench"))

# Settings that stop Freerouting from drawing tracks narrower than their class: automatic
# neck-down at pins is off, and so is the fanout pre-pass, whose escape insertion retries a
# blocked segment at 3/4, 3/5 and 1/2 of the class half-width whether or not neck-down is
# enabled (FoundConnectionInserter.insertFanoutMicroNeckdown, Freerouting 2.5.0).
NO_NARROWING = {"automatic_neckdown": "false", "fanout.enabled": "false"}


class FreeroutingError(RuntimeError):
    pass


PIN_FILE = "haslam-freerouting.pin"


def _as_command(path):
    return ["java", "-jar", path] if str(path).endswith(".jar") else [str(path)]


_USING = []         # command prefixes using() put in the pinned build's place, the innermost last


@contextlib.contextmanager
def using(cmd, beside=()):
    """Within the block, command() is `cmd` (an argv prefix): one routing by another build, the rest by the pinned one.
    `beside`: more design files given with the DSN (releases from 2.6.0 take the board and project there)."""
    _USING.append((list(cmd), [str(f) for f in beside]))
    try:
        yield
    finally:
        _USING.pop()


def command():
    """Command prefix for Freerouting: HASLAM_BRIDGE_FREEROUTING, else the build named in
    HASLAM_HOME/haslam-freerouting.pin (a path, absolute or relative to HASLAM_HOME), else HASLAM_FREEROUTING.
    Raises FreeroutingError when none is set or the pinned build is missing: a run never picks a
    build by itself."""
    if _USING:
        return list(_USING[-1][0])
    env = os.environ.get("HASLAM_BRIDGE_FREEROUTING")
    if env:
        return _as_command(env)
    pin = HASLAM_HOME / PIN_FILE
    if pin.is_file():
        text = pin.read_text().strip()
        path = Path(text).expanduser()
        if not path.is_absolute():
            path = HASLAM_HOME / path
        if not text or not path.is_file():
            raise FreeroutingError(f"{pin} names {text!r}, which is not a file: fix or rewrite the pin")
        return _as_command(path)
    env = os.environ.get("HASLAM_FREEROUTING")
    if env:
        return _as_command(env)
    raise FreeroutingError(
        f"No Freerouting build is pinned: set HASLAM_BRIDGE_FREEROUTING, or write a build's path into {pin} "
        "(tools/research/routing/install_freerouting_fork.sh REF --pin does)")


@dataclass
class Run:
    rc: int | None
    ses: Path | None
    log: str
    seconds: float
    timed_out: bool = False
    report: dict = field(default_factory=dict)
    argv: list = field(default_factory=list)


def _hms(s):
    s = max(1, int(s))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("FREEROUTING__")}
    # one CPU and a lean collector: the harness runs several boards in parallel
    opts = env.get("JAVA_TOOL_OPTIONS", "")
    for o in ("-XX:+UseSerialGC", "-XX:ActiveProcessorCount=1"):
        if o.split("=")[0].split(":")[-1] not in opts:
            opts = (opts + " " + o).strip()
    # a bounded heap: by default the JVM may take a quarter of the cgroup's memory and, on a
    # long budget, grows toward it whether or not the board needs it (HASLAM_FR_XMX, e.g. 6g)
    if "-Xmx" not in opts:
        opts = (opts + " -Xmx" + env.get("HASLAM_FR_XMX", "6g")).strip()
    env["JAVA_TOOL_OPTIONS"] = opts
    return env


def _gb(v):
    v = str(v).strip().lower()
    mult = {"k": 1 / 2 ** 20, "m": 1 / 1024, "g": 1.0, "t": 1024.0}
    return float(v[:-1]) * mult[v[-1]] if v and v[-1] in mult else float(v) / 2 ** 30


def _host_gb():
    """Memory this process may use: the cgroup limit if one is set, else MemTotal."""
    lims = []
    for f in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            t = Path(f).read_text().strip()
            if t.isdigit() and int(t) < 2 ** 60:
                lims.append(int(t) / 2 ** 30)
        except OSError:
            pass
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                lims.append(int(line.split()[1]) / 2 ** 20)
    except OSError:
        pass
    return min(lims) if lims else None


def slots():
    """How many Freerouting JVMs may run at once on this host, across processes: HASLAM_FR_SLOTS,
    else 60% of the host's memory over the heap cap (at least 1). Several agents or jobs on a
    small host otherwise get JVMs OOM-killed (rc -9), which silently degrades their results."""
    if os.environ.get("HASLAM_FR_SLOTS"):
        return max(1, int(os.environ["HASLAM_FR_SLOTS"]))
    host = _host_gb()
    if not host:
        return None
    xmx = _gb(os.environ.get("HASLAM_FR_XMX", "6g"))
    return max(1, int(0.6 * host // (xmx + 0.5)))


class _Slot:
    """A host-wide slot (flock on one of N files in HASLAM_FR_LOCKDIR, default /tmp/haslam-fr-slots);
    waits for a free one. No-op when the directory cannot be used."""

    def __init__(self, timeout=None):
        self.f = None
        self.waited = 0.0
        self.timeout = timeout      # give up waiting after this many seconds (None: wait on)
        self.gave_up = False

    def __enter__(self):
        n = slots()
        d = Path(os.environ.get("HASLAM_FR_LOCKDIR", "/tmp/haslam-fr-slots"))
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            return self
        if not n:
            return self
        t0 = time.monotonic()
        while True:
            for i in range(n):
                try:
                    f = open(d / f"slot{i}", "a")
                except OSError:
                    return self
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self.f, self.waited = f, round(time.monotonic() - t0, 1)
                    return self
                except OSError:
                    f.close()
            if self.timeout is not None and time.monotonic() - t0 >= self.timeout:
                # no slot within the budget: run without one rather than never
                self.waited, self.gave_up = round(time.monotonic() - t0, 1), True
                return self
            time.sleep(1.0)

    def __exit__(self, *exc):
        if self.f is not None:
            fcntl.flock(self.f, fcntl.LOCK_UN)
            self.f.close()


# Freerouting's job clock starts after the JVM has started and the DSN is loaded; at its
# job_timeout it asks the router to stop and waits up to 30 s for it to stop between items
# (RoutingJobSchedulerActionThread.GRACE_PERIOD), then writes the session. A process is
# killed only after that grace and the write: earlier, under load, there is no session.
GRACE_S = 45.0
SLOT_WARN = 0.10     # a slot wait above this share of the budget is logged


def _pins(dsn):
    """Pins on the nets of a Specctra file: a pass's time grows as its square."""
    try:
        text = Path(dsn).read_text(errors="replace")
    except OSError:                      # the router reports a missing input itself
        return 1
    return max(1, sum(len(m.split()) for m in re.findall(r"\(pins\s+([^)]*)\)", text)))


PASS_DONE = re.compile(r"Auto-routing pass #\d+ on board .* was completed")


_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}) ")
_ROUTE_PASS = re.compile(r"Auto-routing pass #\d+ on board .* was completed in ([0-9.]+) seconds"
                         r"(?: with score [0-9.]+ \((\d+) unrouted)?(?:.*?allocated ([0-9.]+) GB)?")
_PASS_STEPS = re.compile(r"Auto-routing pass #\d+: (\d+) search steps so far in the pass loop")
_STAGE_START = re.compile(r"Auto-routing stage started .* for (\d+) unrouted")
_STAGE_DONE = re.compile(r"(Auto-routing|Optimization) stage (?:completed|interrupted)[^,]*?(?:,| ).*?completed in ([0-9.]+) seconds")
_STAGE_END_UNROUTED = re.compile(r"Auto-routing stage (?:completed|interrupted).*?final score: [0-9.]+ \((\d+) unrouted")
_STOP_IN_PASS = re.compile(r"Stopping the auto-router in pass #(\d+): its work budget is spent")


def phases(log, wall_s):
    """Where a Freerouting run's wall time went, from its log: `outside_s` before its first and after its
    last log line (JVM start and exit), `load_s` up to the routing stage, the routing passes (`route_pass_s`
    each), `opt_passes` and `opt_s` of the optimizer (it runs only on a fully routed board), `other_s` the
    rest (fanout, saving). `unrouted0` and `unrouted_end` are the connections unrouted when the routing stage
    started and ended (`unrouted_end` also when no pass finished), `stopped_in_pass` the pass the work budget
    stopped part way (None: it stopped between passes, or not on the work budget). For calibrating
    haslam.budget's rates (tools/research/budget/fr_calibrate.py)."""
    from datetime import datetime
    ts, first_route, first_opt = [], None, None
    route_pass, stage = [], {}
    opt_passes = 0
    unrouted0, unrouted, alloc, steps = None, [], [], []
    unrouted_end, stopped_in_pass = None, None
    for ln in (log or "").splitlines():
        m = _TS.match(ln)
        if not m:
            continue
        t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f").timestamp()
        ts.append(t)
        if first_route is None and "Auto-routing stage started" in ln:
            first_route = t
            if (u := _STAGE_START.search(ln)):
                unrouted0 = int(u.group(1))
        if first_opt is None and "Optimization stage started" in ln:
            first_opt = t
        if (k := _PASS_STEPS.search(ln)):
            steps.append(int(k.group(1)))
        if (r := _ROUTE_PASS.search(ln)):
            route_pass.append(float(r.group(1)))
            unrouted.append(int(r.group(2)) if r.group(2) else None)
            alloc.append(float(r.group(3)) if r.group(3) else None)
        elif "Optimizer pass #" in ln and "Optimizer pass #" in ln.split("] ", 1)[-1][:20]:
            opt_passes += 1
        if (d := _STAGE_DONE.search(ln)):
            stage[d.group(1)] = float(d.group(2))
        if (e := _STAGE_END_UNROUTED.search(ln)):
            unrouted_end = int(e.group(1))
        if (k := _STOP_IN_PASS.search(ln)):
            stopped_in_pass = int(k.group(1))
    span = (ts[-1] - ts[0]) if ts else 0.0
    route_s, opt_s = stage.get("Auto-routing", sum(route_pass)), stage.get("Optimization", 0.0)
    return dict(wall_s=round(wall_s, 2), outside_s=round(max(0.0, wall_s - span), 2),
                load_s=round(first_route - ts[0], 2) if first_route and ts else None,
                route_passes=len(route_pass), route_pass_s=[round(x, 2) for x in route_pass], route_s=round(route_s, 2),
                unrouted0=unrouted0, unrouted_after=unrouted, unrouted_end=unrouted_end, stopped_in_pass=stopped_in_pass,
                alloc_gb=alloc, steps=steps,
                opt_passes=opt_passes, opt_s=round(opt_s, 2),
                other_s=round(max(0.0, span - route_s - opt_s - ((first_route - ts[0]) if first_route and ts else 0.0)), 2))


def _record(run, dsn, pins, budget_s, passes, settings):
    """Phases into the run's report; one JSON line per run to HASLAM_FR_RECORD when it is set."""
    ph = phases(run.log, run.seconds)
    run.report["phases"] = ph
    path = os.environ.get("HASLAM_FR_RECORD")
    if path:
        rec = dict(dsn=str(dsn), pins=pins, dsn_kb=round(Path(dsn).stat().st_size / 1e3, 1) if Path(dsn).exists() else None,
                   mode=budget.clock().mode, budget_s=budget_s, passes=passes, settings=settings or {},
                   state=run.report.get("final_state"), autorouter_stop=run.report.get("autorouter_stop"),
                   optimizer_stop=run.report.get("optimizer_stop"), timed_out=run.timed_out, **ph)
        with open(path, "a") as f:
            f.write(json.dumps(rec) + "\n")


# Freerouting's pass loop under counted budgets (fork autorouter.max_work, work_pass_weight,
# work_unrouted_weight): a pass costs, in nominal seconds,
#     RATES["fr_work"] x work_scale(pins) x search steps + FR_PASS_S x pins + FR_UNROUTED_S x unrouted x pins
# A search step costs more on a larger board, (pins / FR_SCALE_REF_PINS) ** FR_SCALE_EXP up to FR_SCALE_MAX:
# per-pass fits over 76-1,484 pins (tools/research/budget/fr_fit.py, 2026-11-14) put a step at 3e-6 s on
# 148 pins, 7e-6 s on 430, 2.2e-5 s on 821 and 1.4-3e-5 s on 1,184-1,484 (hence the cap). One rate per
# work unit for all boards (the model before) charged a 821-pin board's routing at under half its time and
# a 148-pin board's at three times it. The fork counts work units = steps + weights x pins per pass, so a
# run's weights are these seconds over its board's step (pass_weights).
FR_SCALE_REF_PINS = 430.0
FR_SCALE_EXP = 1.43
FR_SCALE_MIN, FR_SCALE_MAX = 0.05, 3.0
FR_PASS_S = 0.012            # nominal seconds per pass started and board pin
FR_UNROUTED_S = 6.7e-5       # ... per unrouted connection (at the pass's start) and board pin
FR_FILL_S = 2.7e-4           # nominal seconds per unit of pour fill work (the fork's work_fill_weight: per fill
                             # computed and per clearance shape cut out of it, in the passes and the optimizer).
                             # 2.98e-4 (routing passes, least squares) and 2.97e-4 (an optimizer pass) on a
                             # 432-pin board with plane nets (2026-11-17), 2.6e-4 with FR_OPT_STEP below; before,
                             # its passes took 3x their charge and its optimizer 24x
FR_OPT_STEP = 5.0            # an optimizer search step in search steps of a routing pass (the fork's
                             # work_optimizer_step_weight): 4.3-5.4x on 182 and 328 pins without pours
# A build that meters shape search tree work (the fork's work_tree_weight, TreeWorkMeter: tree nodes visited
# in overlap queries and room completion) prices it apart from the steps. The tree work is what a step's
# pins-scaled rate stood in for: a step that opens a large room, a search's setup and an insertion all
# visit tree nodes, and the first pass's per-connection bound tries many connections for few steps each,
# so steps alone missed most of its time (a 1,305-pin board's bounded first pass ran 2.3x its unbounded
# one at the same count). Fitted 2026-12-18 on 497 segments of 50 connections each, 10 boards of 547-3,063
# pins, each routed bounded (work mode) and unbounded (no work budget), by the fork with progress counts:
#     seconds = r x work_scale(pins) x steps + tau x tree nodes        (pooled R^2 0.987)
# against r' x work_scale(pins) x steps alone (R^2 0.681; per board actual/model 0.85-78). Per board and
# mode the fit's actual/model is 0.66-1.26 (0.85-1.26 without the 988-pin board whose segments are
# almost all tree work). The fit's seconds are this host's, and a nominal second is a second of the idle reference
# host (haslam.budget), so both terms are charged as fitted: a step costs r x work_scale(pins), FR_STEP_SHARE_TREE
# (r / RATES["fr_work"]) of RATES["fr_work"] x work_scale(pins), and a tree node costs FR_TREE_S = tau. (Scaling both
# by RATES["fr_work"] / r' instead, to keep the level of the steps-only charge, charged 4.8x the seconds Freerouting
# ran: on the SparkFun XRP controller (663 pins, 6 layers) an 810 s first-route budget bought 144-202 CPU s and 1-3
# passes, against 714-1000 CPU s by a build without tree metering; r' is a steps-only rate that misses the tree work
# RATES["fr_work"] includes, not a host speed.)
FR_STEP_SHARE_TREE = 0.0582  # r / RATES["fr_work"] = 5.35e-7 / 9.2e-6
FR_TREE_S = 5.94e-8          # tau: seconds per tree node visited (fit above)
FR_OPT_MAX_PASSES = 10       # work mode: the optimizer's pass cap (it otherwise stops on its improvement
                             # threshold, or on the wall-clock ceiling: not deterministic)
_WORK_LINE = re.compile(r"(?:Auto-routing pass #\d+: \d+ search steps and|Optimizer work after pass #\d+:) "
                        r"(\d+) work units so far")
_HOOK = {}
_OPT_HOOK = {}


def has_work_budget(cmd=None):
    """Whether the Freerouting build takes autorouter.max_work (the jar holds its setting name).
    HASLAM_FR_WORK_BUDGET=0 says no for any build (to compare builds on the same arguments)."""
    import zipfile
    if os.environ.get("HASLAM_FR_WORK_BUDGET") == "0":
        return False
    jar = _jar(cmd)
    if jar not in _HOOK:
        ok = False
        try:
            with zipfile.ZipFile(jar) as z:
                ok = any(n.endswith("settings/AutorouterSettings.class") and b"work_unrouted_weight" in z.read(n)
                         for n in z.namelist() if n.endswith(".class") and "AutorouterSettings" in n)
        except (OSError, zipfile.BadZipFile, TypeError):
            ok = False
        _HOOK[jar] = ok
    return _HOOK[jar]


def _jar(cmd=None):
    """The Freerouting build's jar: on the command line, or lib/freerouting.jar next to its launcher."""
    argv = cmd or command()
    jar = next((a for a in argv if a.endswith(".jar")), None)
    if jar is None and argv:
        jar = str(Path(argv[0]).resolve().parent.parent / "lib" / "freerouting.jar")
    return jar


def takes_setting(name, cmd=None):
    """Whether the Freerouting build takes autorouter.`name` (its AutorouterSettings class holds the name)."""
    import zipfile
    jar = _jar(cmd)
    key = (name, jar)
    if key not in _OPT_HOOK:
        ok = False
        try:
            with zipfile.ZipFile(jar) as z:
                ok = any(name.encode() in z.read(n) for n in z.namelist()
                         if n.endswith("settings/AutorouterSettings.class"))
        except (OSError, zipfile.BadZipFile, TypeError):
            ok = False
        _OPT_HOOK[key] = ok
    return _OPT_HOOK[key]


def counts_optimizer_work(cmd=None):
    """Whether the Freerouting build counts its optimizer's work into autorouter.max_work and logs
    it ("Optimizer work after pass #N: W work units so far in the job."): then a run's last work
    count covers its optimizer, and _charge charges no optimizer passes on top."""
    import zipfile
    jar = _jar(cmd)
    if jar not in _OPT_HOOK:
        ok = False
        try:
            with zipfile.ZipFile(jar) as z:
                ok = any(b"Optimizer work after pass" in z.read(n)
                         for n in z.namelist() if n.endswith("BatchOptimizer.class"))
        except (OSError, zipfile.BadZipFile, TypeError):
            ok = False
        _OPT_HOOK[jar] = ok
    return _OPT_HOOK[jar]


def _overhead(dsn):
    try:
        kb = Path(dsn).stat().st_size / 1e3
    except OSError:
        kb = 0.0
    return kb


def job_work(counts):
    """The work units a job logged: its last count, or with a build that counted each pass loop from
    zero (haslam-fr-maxwork-9cf145d: the fallback loops), the sum of each loop's last count."""
    total, prev = 0, 0
    for c in map(int, counts):
        if c < prev:
            total += prev
        prev = c
    return total + prev


def work_scale(pins):
    """A search step's nominal seconds on a board of `pins` pins relative to RATES["fr_work"] (the
    step on FR_SCALE_REF_PINS pins)."""
    return min(FR_SCALE_MAX, max(FR_SCALE_MIN, (pins / FR_SCALE_REF_PINS) ** FR_SCALE_EXP))


def unit_scale(pins, tree=False):
    """A work unit's nominal seconds on this board relative to RATES["fr_work"]: work_scale(pins), and
    with a build that meters tree work (`tree`) FR_STEP_SHARE_TREE of it, since its tree nodes carry
    the rest (FR_TREE_S)."""
    return work_scale(pins) * (FR_STEP_SHARE_TREE if tree else 1.0)


def tree_metered(cmd=None):
    """Whether the Freerouting build prices shape search tree work (autorouter.work_tree_weight)."""
    return takes_setting("work_tree_weight", cmd)


def pass_weights(pins, rate, tree=False):
    """The fork's work_pass_weight and work_unrouted_weight on this board (work units, each a search
    step of rate x unit_scale(pins, tree) nominal seconds), for FR_PASS_S and FR_UNROUTED_S."""
    step = rate * unit_scale(pins, tree)
    return FR_PASS_S / step, FR_UNROUTED_S / step


def fill_weight(pins, rate, tree=False):
    """The fork's work_fill_weight on this board (work units per unit of pour fill work), for
    FR_FILL_S; None when FR_FILL_S is not set."""
    return None if FR_FILL_S is None else FR_FILL_S / (rate * unit_scale(pins, tree))


def tree_weight(pins, rate):
    """The fork's work_tree_weight on this board (work units per tree node visited), for FR_TREE_S."""
    return FR_TREE_S / (rate * unit_scale(pins, True))


def _charge(run, dsn, pins):
    """Charge a finished run by what it did: its start-up, its pass loop's work units (a build with
    the work budget logs them; scaled to the board, work_scale) or else its passes x pins^2, and its
    optimizer passes, unless the build counts those in its work units (counts_optimizer_work)."""
    size = pins ** 2
    kb = _overhead(dsn)
    budget.charge("fr_run", 1)
    budget.charge("fr_dsn_kb", kb)
    w = _WORK_LINE.findall(run.log or "")
    counted = bool(w) and has_work_budget()
    if counted:
        # in search steps of the reference board (RATES["fr_work"] nominal seconds each); in time mode
        # (counted only) the fork's own default weights, so a calibration reads the steps from the log
        budget.charge("fr_work", job_work(w) * run.report.get("work_unit_scale", work_scale(pins)))
    else:
        budget.charge("fr_pass_pin2", max(1, len(PASS_DONE.findall(run.log or ""))) * size)
    opt = (run.report.get("phases") or {}).get("opt_passes") or 0
    if opt and not (counted and counts_optimizer_work()):
        budget.charge("fr_opt_pass_pin2", opt * size)


@budget.in_span("freerouting")
def route(dsn, ses, workdir, *, passes=0, settings=None, budget_s=600.0, margin_s=None, hard_s=None,
          log_path=None):
    """_route (below), with its charge in the ledger's row "freerouting". In work mode (haslam.budget) the budget becomes Freerouting's own work budget
    (autorouter.max_work: it stops cleanly before the pass that would start past it, a counted stop
    the same on any host) less its start-up, and the optimizer gets a pass cap; a build without that
    setting gets a pass cap, budget_s / the nominal seconds of a pass. The job timeout is then only
    the run's wall ceiling. Either way a finished run is charged by what it did (_charge)."""
    pins = _pins(dsn)
    size = pins ** 2
    if not budget.work_mode():
        run = _route(dsn, ses, workdir, passes=passes, settings=settings, budget_s=budget_s, margin_s=margin_s,
                     hard_s=hard_s, log_path=log_path)
        _record(run, dsn, pins, budget_s, passes, settings)
        _charge(run, dsn, pins)               # counted only
        return run
    rates = budget.clock().rates
    settings = dict(settings or {})
    unit = None
    if has_work_budget():
        tree = tree_metered()
        unit = unit_scale(pins, tree)
        left = budget_s - rates["fr_run"] - rates["fr_dsn_kb"] * _overhead(dsn)
        pw, uw = pass_weights(pins, rates["fr_work"], tree)
        settings.update({"autorouter.max_work": str(max(1, int(left / (rates["fr_work"] * unit)))),
                         "autorouter.work_pass_weight": f"{pw:.6g}",
                         "autorouter.work_unrouted_weight": f"{uw:.6g}"})
        # the optimizer's steps, the pour fills and the tree work, on a build that prices them
        fw = fill_weight(pins, rates["fr_work"], tree)
        if fw is not None and takes_setting("work_fill_weight"):
            settings["autorouter.work_fill_weight"] = f"{fw:.6g}"
        if tree:
            settings["autorouter.work_tree_weight"] = f"{tree_weight(pins, rates['fr_work']):.6g}"
        if takes_setting("work_optimizer_step_weight"):
            # an optimizer step keeps its seconds: its tree work is not metered apart, so with a smaller
            # work unit it takes as many more units
            settings["autorouter.work_optimizer_step_weight"] = f"{FR_OPT_STEP / (unit / work_scale(pins)):.6g}"
        cap = passes
    else:
        cap = max(1, int(budget_s / max(1e-9, rates["fr_pass_pin2"] * size)))
        cap = min(passes, cap) if passes else cap
    settings.setdefault("optimizer.max_passes", str(FR_OPT_MAX_PASSES))
    # the job timeout is only a safety stop: CEILING_FACTOR x this call's budget (budget.stage_wall),
    # not the whole run's ceiling, so a run whose counted stop fails still leaves the rest of the run
    # its time; Freerouting stops between items there and writes what it has
    wall = budget.stage_wall(budget_s)
    run = _route(dsn, ses, workdir, passes=cap, settings=settings, budget_s=wall, margin_s=30.0,
                 hard_s=wall + GRACE_S, log_path=log_path)
    if run.timed_out or run.report.get("final_state") == "TIMED_OUT":
        run.report["wall_stop"] = True
        budget.note_wall_stop("freerouting")
    run.report["passes_done"], run.report["passes_cap"] = len(PASS_DONE.findall(run.log or "")), cap
    if settings.get("autorouter.max_work"):
        run.report["max_work"] = int(settings["autorouter.max_work"])
    if unit is not None:
        run.report["work_unit_scale"] = unit
    _record(run, dsn, pins, budget_s, cap, settings)
    _charge(run, dsn, pins)
    return run


def _route(dsn, ses, workdir, *, passes=0, settings=None, budget_s=600.0, margin_s=None, hard_s=None,
           log_path=None):
    """Route `dsn` into `ses`. `passes` caps the autorouter passes (0 = until it stops
    improving). Freerouting's own deadline (job_timeout) is `budget_s` less its start-up
    (`margin_s`, default min(15 s, 10%)) and, in time mode, less the time spent waiting for a host slot
    (_Slot; a wait over SLOT_WARN of the budget is logged; in work mode the wait is wall time and
    costs Freerouting nothing): it then stops between items and
    writes what it has routed. The process is killed only at `hard_s` (default budget_s +
    GRACE_S), also counted from the call. Returns a Run (ses None when nothing was written)."""
    workdir = Path(workdir).resolve()
    dsn, ses = Path(dsn).resolve(), Path(ses).resolve()
    settings = fork_settings(dsn, settings)
    user = workdir / "fr-user"
    user.mkdir(parents=True, exist_ok=True)
    result = workdir / f"{ses.stem}.result.json"
    if ses.exists():
        ses.unlink()
    margin = margin_s if margin_s is not None else min(15.0, 0.1 * budget_s)
    key = _cache_key(dsn, ses, workdir, user, result, passes, settings) if stepcache.enabled() else None
    if key:   # HASLAM_STEP_CACHE: the same DSN and settings routed before replay that session (see stepcache)
        hit = _replay(key, ses, result, workdir, budget_s, margin, hard_s, log_path, passes, settings, dsn, user)
        if hit is not None:
            return hit
    # the wait for a slot is part of the caller's budget: Freerouting gets what is left of it,
    # and after the budget it runs without a slot (a wait without end would hang the caller)
    # (work mode: a wait costs no budget, so it waits as long as the wall ceiling allows)
    work = budget.work_mode()
    # work mode: the wait is wall time, not work, so it neither shortens Freerouting's run nor gives up before the
    # wall ceiling (4 x the budget); otherwise a loaded host cut a window's router to its 5 s floor (window-ends:
    # two identical runs, 147 s vs 5 s at the same window)
    with budget.span("freerouting-slot-wait"):
        slot = _Slot(timeout=(budget.CEILING_FACTOR * budget_s) if work
                     else max(1.0, budget_s - margin - 5.0)).__enter__()
    waited = slot.waited or 0.0
    if slot.gave_up:
        print(f"[haslam.route {time.strftime('%H:%M:%S')}] warning: no Freerouting slot within {waited:.0f}s; "
              "running without one", flush=True)
    if waited > SLOT_WARN * budget_s:
        print(f"[haslam.route {time.strftime('%H:%M:%S')}] warning: waited {waited:.0f}s for a Freerouting slot "
              f"({waited / max(budget_s, 1e-9):.0%} of the {budget_s:.0f}s budget; HASLAM_FR_SLOTS / HASLAM_FR_XMX)",
              flush=True)
    lost = 0.0 if work else waited
    job_s = max(5.0, budget_s - margin - lost)
    hard = max(job_s + 5.0, (hard_s if hard_s is not None else budget_s + GRACE_S) - lost)
    argv = _argv(dsn, ses, user, result, job_s, passes, settings)
    try:
        t0 = time.monotonic()
        timed_out, rc = False, None
        try:
            r = proc.run(None, argv, timeout=hard, cwd=workdir, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, errors="replace", env=_env())
            out, rc = r.stdout, r.returncode
        except subprocess.TimeoutExpired as e:
            timed_out, out = True, e.stdout
    finally:
        slot.__exit__()
    dt = time.monotonic() - t0
    if log_path:
        Path(log_path).write_text(out or "")
    report = {}
    try:
        report = json.loads(result.read_text())
    except (OSError, ValueError):
        pass
    _keep_raw(ses, out, result)
    _print_necking(out)
    if key:
        _store(key, rc, dt, timed_out, out or "", report, ses, result, workdir, job_s)
    return Run(rc=rc, ses=ses if ses.exists() and ses.stat().st_size > 0 else None, log=out or "",
               seconds=round(dt, 2), timed_out=timed_out,
               report=dict(_summary(report, out or ""), slot_wait_s=slot.waited, job_timeout_s=round(job_s, 1),
                          **({"slot_gave_up": True} if slot.gave_up else {})),
               argv=argv)


def fork_settings(dsn, settings):
    """`settings` plus what a DSN written for the fork asks: `haslam_pin_entries` when the DSN holds
    the fr_entry scope (rule D tails and class width floors; other builds ignore the setting and
    skip the scope)."""
    s = dict(settings or {})
    try:
        with open(dsn, "rb") as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - (8 << 20)))
            tail = f.read()
    except OSError:
        return s
    if b"(haslam_pin_entries" in tail:
        s.setdefault("haslam_pin_entries", "true")
    return s


def pin_entry_stats(log):
    """The fork's summary line of rule D tails (`haslam_pin_entries: k=v ...`), as a dict, or {}."""
    out = {}
    for line in (log or "").splitlines():
        i = line.find("haslam_pin_entries:")
        if i >= 0:
            out = {}
            for kv in line[i + len("haslam_pin_entries:"):].split():
                k, _, v = kv.partition("=")
                try:
                    out[k] = int(v)
                except ValueError:
                    out[k] = v
    return out


def _argv(dsn, ses, user, result, job_s, passes, settings):
    argv = [*command(), "-de", str(dsn), *(_USING[-1][1] if _USING else ()), "-do", str(ses), "-mt", "1", "--gui.enabled=false", "-da",
            f"--user_data_path={user}", f"--router.result_json={result}",
            f"--router.job_timeout={_hms(job_s)}"]
    if passes:
        argv += ["-mp", str(int(passes))]
    for k, v in (settings or {}).items():
        argv.append(f"--router.{k}={v}")
    return argv


def _cache_key(dsn, ses, workdir, user, result, passes, settings):
    """Step-cache key of a Freerouting run: the DSN's bytes (its work directory normalised), the
    program's jars, argv without its paths or job timeout (a run that stopped by itself does not
    depend on it; _replay checks that it fits; _timeout_key adds it for one that did), and the JVM
    options."""
    argv = _argv(dsn, ses, user, result, 0, passes, settings)
    exe = argv[2] if argv[:2] == ["java", "-jar"] else argv[0]
    rest = [a for a in argv[3 if argv[:2] == ["java", "-jar"] else 1:] if not a.startswith("--router.job_timeout=")]
    rest = stepcache.norm_argv(rest, workdir, ((dsn, "<DSN>"), (ses, "<SES>"), (user, "<USER>"), (result, "<RESULT>")))
    return stepcache.make_key("freerouting", dict(
        tool=stepcache.tool_sha(shutil.which(exe) or exe), java=argv[:2] == ["java", "-jar"], argv=rest,
        dsn=stepcache.file_sha(dsn, workdir), jvm=_env().get("JAVA_TOOL_OPTIONS", "")))


TIMEOUT_BUCKET_S = 10.0   # runs that stopped at their job timeout are keyed by it, in steps of this


def _stopped_by_itself(report, log):
    s = _summary(report, log)
    return (bool(report) and report.get("final_state") != "TIMED_OUT" and s.get("autorouter_stop") != "TIMED_OUT"
            and s.get("optimizer_stop") != "timed_out")


def _timeout_key(key, job_s):
    return stepcache.make_key("freerouting-timed-out", dict(base=key, job=round(job_s / TIMEOUT_BUCKET_S)))


def _store(key, rc, dt, timed_out, log, report, ses, result, workdir, job_s):
    """Cache a run that wrote a session and was not killed. One that stopped by itself is the result
    under any job timeout it fits in (key without it); one that stopped at its job timeout is the
    result under that timeout (key with it, to TIMEOUT_BUCKET_S)."""
    ok = rc == 0 and not timed_out and ses.exists() and ses.stat().st_size > 0
    if ok:
        own = _stopped_by_itself(report, log)
        logf = Path(workdir) / f"{ses.stem}.cache-log"
        logf.write_text(log)
        stepcache.put(key if own else _timeout_key(key, job_s),
                      dict(step="freerouting", rc=rc, seconds=round(dt, 3), job_s=round(job_s, 1), stopped_by_itself=own,
                           final_state=report.get("final_state")),
                      {"ses": ses, "result": result, "log": logf}, workdir)
        logf.unlink()
    stepcache.charge("freerouting", False, dt, dt, key, cacheable=ok)


def _replay(key, ses, result, workdir, budget_s, margin, hard_s, log_path, passes, settings, dsn, user):
    """A Run from the cache, or None: a run that stopped by itself and fits in this call's job
    timeout and kill time (with no slot wait), else one that stopped at this call's job timeout.
    Charged its recorded duration."""
    t0 = time.monotonic()
    job_s = max(5.0, budget_s - margin)
    hard = max(job_s + 5.0, hard_s if hard_s is not None else budget_s + GRACE_S)
    for k in (key, _timeout_key(key, job_s)):
        with stepcache.reading(k) as meta:
            if meta is None or meta["seconds"] > hard - 2.0 or (k == key and meta["seconds"] + 2.0 > job_s):
                continue
            logf = Path(workdir) / f"{ses.stem}.cache-log"
            try:
                stepcache.restore(meta, {"ses": ses, "result": result, "log": logf}, workdir)
            except OSError:
                continue
        log = logf.read_text(errors="replace")
        logf.unlink()
        if log_path:
            Path(log_path).write_text(log)
        try:
            report = json.loads(result.read_text())
        except (OSError, ValueError):
            report = {}
        _keep_raw(ses, log, result)
        _print_necking(log)
        stepcache.charge("freerouting", True, meta["seconds"], time.monotonic() - t0, k)
        return Run(rc=meta["rc"], ses=ses, log=log, seconds=meta["seconds"], timed_out=False,
                   report=dict(_summary(report, log), slot_wait_s=0.0, job_timeout_s=round(job_s, 1),
                               step_cache="hit"),
                   argv=_argv(dsn, ses, user, result, job_s, passes, settings))
    return None


def _autorouter_stop(log, final_state):
    """Why the autorouter's pass loop ended (the fork's StopReason), from its log: it logs
    stagnation, no-improvement and work-budget stops; a job past its deadline ends TIMED_OUT; otherwise the
    loop ran out of work (COMPLETED: every connection it could attempt was routed)."""
    if "not able to improve the board" in log:
        return "NO_IMPROVEMENT"
    if "has not improved by more than" in log:
        return "STAGNATION"
    if "its work budget is spent" in log:              # autorouter.max_work, before a pass or (e3de56f) in one
        return "WORK_BUDGET"
    if final_state == "TIMED_OUT":
        return "TIMED_OUT"
    return "COMPLETED" if final_state else None


def first_pass_cut(report):
    """True when a run's autorouter budget (its work budget, or the clock) ran out before its first pass
    finished: the connections after the cut were never tried, though the job's final_state is COMPLETED (a
    work-budget stop ends the job normally). From a run's report (route's `report`, with its `phases`)."""
    ph = (report or {}).get("phases") or {}
    return ((report or {}).get("autorouter_stop") in ("WORK_BUDGET", "TIMED_OUT") and ph.get("route_passes") == 0
            and bool(ph.get("unrouted0")))


def stop_text(report):
    """How a run's autorouter stopped, for its log line: the stop reason and the passes it finished, and, for a
    run cut in its first pass (first_pass_cut), the connections it left unrouted of those it started with."""
    r = report or {}
    ph = r.get("phases") or {}
    text = f"stop={r.get('autorouter_stop')} passes={ph.get('route_passes')}"
    if first_pass_cut(r):
        left = r.get("incomplete") if r.get("incomplete") is not None else ph.get("unrouted_end")
        what = "work budget" if r.get("autorouter_stop") == "WORK_BUDGET" else "time"
        text += f" (its {what} ran out inside pass 1: {left if left is not None else '?'} of {ph['unrouted0']} unrouted)"
    return text


def _optimizer_stop(log):
    """Why the optimizer stage ended, from Freerouting's log (the result file does not say)."""
    if "Stopping optimizer because the improvement" in log:
        return "below_threshold"
    if "Optimizer stage timed out" in log:
        return "timed_out"
    if "Stopping the optimizer before pass" in log:      # the job's work budget, spent in its passes
        return "work_budget"
    if "Skipping optimization stage" in log:
        return "skipped"
    return None


_PASS_LINE = re.compile(r"Auto-routing pass #(\d+) on board '[^']*' was completed in ([\d.]+) seconds "
                        r"with score ([\d.]+) \((\d+) unrouted and (\d+) violations")
_NECK_LINE = re.compile(r"Start necked: (\d+) connection.*?, (\d+) did not route")
_POUR_CONNECTED = re.compile(r"Connected (\d+) group\(s\) of copper that foreign tracks")
_POUR_CUT_OFF = re.compile(r"(\d+) pin\(s\) or via\(s\) are cut off from the fill")


_NECKING = re.compile(r"(Start necked|Start at need|Start at class width|Need-width retry): (\d+) [^,]*, (\d+) ")
_NEED_BY_NET = re.compile(r"Need-width retry by net \(routed/failed\): ([^\n]*)")


def _print_necking(log):
    """The fork's counts of connections it laid narrower than their class (start necked, start at need, need-width
    retry: routed / not; the retry's per-net counts) as lines of the run's own log, so a run's output keeps them for
    diagnosis."""
    got = [f"{m.group(1).lower()} {m.group(2)}/{m.group(3)}" for m in _NECKING.finditer(log or "")]
    if got:
        print(f"[haslam.route {time.strftime('%H:%M:%S')}] freerouting necking (routed/not): {'; '.join(got)}",
              flush=True)
    for m in _NEED_BY_NET.finditer(log or ""):
        print(f"[haslam.route {time.strftime('%H:%M:%S')}] freerouting need-width retry by net (routed/failed): "
              f"{m.group(1).strip()}", flush=True)


def _keep_raw(ses, log, result):
    """With HASLAM_FR_RAW_DIR set (restart.py sets it per attempt), a copy of this run's whole log and
    result file goes there; the work directory holding them is deleted when the bridge ends."""
    d = os.environ.get("HASLAM_FR_RAW_DIR")
    if not d:
        return
    try:
        Path(d).mkdir(parents=True, exist_ok=True)
        stem = f"{time.time_ns()}-{os.getpid()}-{ses.stem}"
        (Path(d) / f"{stem}.log").write_text(log or "")
        if result.is_file():
            shutil.copy2(result, Path(d) / f"{stem}.result.json")
    except OSError as e:
        print(f"[haslam.route {time.strftime('%H:%M:%S')}] warning: could not keep the Freerouting log: {e}", flush=True)


def telemetry(report, log):
    """What happened inside a Freerouting run, from its log and result file: `loops` holds, for
    each pass loop of the run (the first, then one per fallback attempt that routed), the unrouted
    count and seconds per pass (`unrouted`, `seconds`); `fallback` the fork's fallback attempts
    (strategy, stop reason, unrouted, seconds; `chosen` is the attempt kept); `start_necked` the
    connections routed at the neck width from the start (`routed`, `failed`); `pour_connected`
    groups of copper the fork joined after foreign tracks cut them off from a pour and
    `pour_cut_off` the pads and vias still cut off, which its connectivity counts as connected.
    `start_necked`, `pour_connected` and `pour_cut_off` are lists, one entry per line the fork
    logged. `fallback` is the result file's whole entry, each attempt also under the short names
    `violations` and `seconds`. A telemetry with nothing to say is {}. Nothing is left out or
    capped here: the size limit is on what is stored (restart.py, keep_fr_raw)."""
    out = {}
    loops, last = [], None
    for m in _PASS_LINE.finditer(log or ""):
        n = int(m.group(1))
        if last is None or n <= last:
            loops.append(dict(unrouted=[], seconds=[], violations=[]))
        loops[-1]["unrouted"].append(int(m.group(4)))
        loops[-1]["seconds"].append(round(float(m.group(2)), 2))
        loops[-1]["violations"].append(int(m.group(5)))
        last = n
    if loops:
        out["loops"] = loops
    fb = ((report or {}).get("phases") or {}).get("fallback") or {}
    if fb.get("attempts"):
        out["fallback"] = dict(fb, attempts=[dict(a, violations=a.get("new_or_changed_violations"),
                                                  seconds=a.get("duration_seconds")) for a in fb["attempts"]])
    if necks := [dict(routed=int(m.group(1)), failed=int(m.group(2))) for m in _NECK_LINE.finditer(log or "")]:
        out["start_necked"] = necks
    if pours := [int(m.group(1)) for m in _POUR_CONNECTED.finditer(log or "")]:
        out["pour_connected"] = pours
    if cut := [int(m.group(1)) for m in _POUR_CUT_OFF.finditer(log or "")]:
        out["pour_cut_off"] = cut
    return out


def _summary(d, log=""):
    """The parts of Freerouting's result file the bridge reports, plus why each stage stopped:
    `autorouter_stop` is the fork's StopReason for the chosen attempt (COMPLETED: nothing left
    to route; STAGNATION / NO_IMPROVEMENT: its score stopped improving; TIMED_OUT: the clock;
    MAX_PASSES), `optimizer_stop` is below_threshold, timed_out, work_budget (the job's work budget, spent
    in the optimizer's passes) or skipped."""
    if not d:
        return {}
    use = d.get("resource_usage") or {}
    fb = (d.get("phases") or {}).get("fallback") or {}
    att = fb.get("attempts") or []
    chosen = next((a for a in att if a.get("strategy") == fb.get("chosen")), att[-1] if att else {})
    ar_stop = chosen.get("stop_reason") or _autorouter_stop(log, d.get("final_state"))
    conn = (d.get("board_statistics") or {}).get("connections") or {}
    return dict(final_state=d.get("final_state"), router_score=d.get("normalized_score"),
                incomplete=conn.get("incomplete_count"), connections=conn.get("maximum_count"),
                optimizer_score=d.get("optimizer_score"), cpu_s=use.get("cpu_time"),
                peak_mb=use.get("peak_memory"), app_version=d.get("app_version"),
                autorouter_stop=ar_stop, optimizer_stop=_optimizer_stop(log),
                **({"pin_entries": pe} if (pe := pin_entry_stats(log)) else {}),
                **({"telemetry": t} if (t := telemetry(d, log)) else {}))
