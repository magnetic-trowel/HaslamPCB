# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every external process haslam starts (KiCad, Freerouting, child haslam runs) goes through here.

- Its wall limit is no later than this process's hard deadline (haslam.budget.wall_timeout), and the
  child inherits that deadline as HASLAM_DEADLINE, less a margin to finish in: an inner run can never
  outlive an outer one.
- It runs in a process group of its own, and a limit kills the whole group (SIGTERM, then SIGKILL):
  KiCad runs under a container starter, and killing only the starter left KiCad running.
- Its wall time and CPU go to the ledger under the tool's name (haslam.budget.span), and a limit that
  fires is a ledger event.
- A caller can have it watched for a stall (`stall=True`, StallWatch): KiCad can wait for ever for work that never
  comes, and with no deadline nothing else ends it.

`run` is subprocess.run (it raises subprocess.TimeoutExpired after killing the group); `start` is
subprocess.Popen for a process the caller drives, and `stop` ends one. `publish` replaces a file
atomically, so a run killed at any moment leaves the previous best result whole."""
import contextlib
import locale
import os
import shutil
import signal
import subprocess
import time

from haslam import budget

TERM_GRACE_S = 5.0        # between SIGTERM and SIGKILL of a group
STALL_S = 300.0           # a process that did not work for this long is stalled (StallWatch)
STALL_POLL_S = 5.0        # between two looks at it
STALL_CPU = 0.01          # working: at least this share of the time on a CPU (KiCad's wait loop: 0.001) ...
STALL_WAIT = 0.5          # ... or this share waiting for one. That loop waited 0.05-0.10 of the time at idle priority
                          # on a host with 1.2-1.5 runnable threads per CPU; pinned to one busy CPU it waited 0.81,
                          # which counts as working: its stall is found only when the CPU gets free
KICAD_CODE = ("/libkicommon.", "/_pcbnew.")     # files a KiCad process has mapped (kicad-cli, pcbnew in Python)


class Stalled(subprocess.TimeoutExpired):
    """A process stopped because it had ceased to work (StallWatch); `timeout` is for how long."""

    def __str__(self):
        return f"Command '{self.cmd}' stalled: alive, but no work done for {self.timeout:.0f} seconds"


def _runs_kicad(pids):
    """Whether one of these processes has KiCad's code mapped."""
    for p in pids:
        try:
            with open(f"/proc/{p}/maps") as f:
                if any(k in ln for ln in f for k in KICAD_CODE):
                    return True
        except OSError:
            continue
    return False


def _tree_state(pid):
    """(CPU seconds, seconds its threads waited for a CPU, True when a thread is in the kernel's disk wait or
    stopped, the processes) of `pid` and its live descendants, or None."""
    cpu = budget.proc_cpu(pid)
    if cpu is None:
        return None
    waited, held, todo, pids = 0.0, False, [int(pid)], []
    while todo:
        p = todo.pop()
        pids.append(p)
        try:
            tids = os.listdir(f"/proc/{p}/task")
        except OSError:
            continue
        for t in tids:
            try:
                with open(f"/proc/{p}/task/{t}/children") as f:
                    todo.extend(int(c) for c in f.read().split())
                with open(f"/proc/{p}/task/{t}/stat") as f:
                    held = held or f.read().rsplit(")", 1)[1].split()[0] in "DTt"
                with open(f"/proc/{p}/task/{t}/schedstat") as f:
                    waited += int(f.read().split()[1]) / 1e9
            except (OSError, ValueError, IndexError):
                continue
    return cpu, waited, held, pids


class StallWatch:
    """Whether a KiCad process (or one that started it) has ceased to work, by what it did, not by how long it takes.

    Call `stalled()` about every STALL_POLL_S. It is true once the process, over STALL_S, neither ran on a CPU
    nor waited for one (a busy host), nor was in a disk wait or stopped (SIGSTOP). A look that comes late counts
    as one poll interval: when a job queue freezes this process with the one it watches, the time frozen does not count.
    Never true unless KiCad itself is seen among the processes: a client that has a daemon or another host run
    KiCad (docker, ssh) is idle while KiCad works. Nor where there is no /proc."""

    def __init__(self, pid):
        self.pid = pid
        self.last = time.monotonic()
        self.idle = 0.0
        self.ref = _tree_state(pid)

    def stalled(self):
        now = time.monotonic()
        self.idle += min(now - self.last, STALL_POLL_S)
        self.last = now
        s = _tree_state(self.pid)
        if s is None or self.ref is None:
            self.ref, self.idle = s, 0.0
            return False
        ran, waited = s[0] - self.ref[0], s[1] - self.ref[1]
        # below zero: a thread or child ended and took its share along
        if s[2] or ran < 0 or waited < 0 or ran >= STALL_CPU * STALL_S or waited >= STALL_WAIT * STALL_S:
            self.ref, self.idle = s, 0.0
        return self.idle >= STALL_S and _runs_kicad(s[3])


def child_env(env=None, timeout=None):
    """`env` (default os.environ) with HASLAM_DEADLINE: the earlier of this process's hard deadline and
    `timeout` wall seconds from now, less a margin (10 %, at most 30 s) for the child to finish in."""
    e = dict(os.environ if env is None else env)
    t = min(budget.wall_left(), budget.kept_room(), float("inf") if timeout is None else float(timeout))
    if t != float("inf"):
        e["HASLAM_DEADLINE"] = f"{time.time() + t - min(30.0, 0.1 * t):.3f}"
    return e


def start(argv, *, timeout=None, env=None, **kw):
    """subprocess.Popen in a new process group, with HASLAM_DEADLINE for `timeout` (see child_env)."""
    return subprocess.Popen(argv, env=child_env(env, timeout), start_new_session=True, **kw)


def stop(p, grace=TERM_GRACE_S):
    """End `p`'s process group: SIGTERM, then SIGKILL after `grace` seconds to what is left of it, also when `p`
    itself has ended (a container starter goes on SIGTERM, the KiCad under it may not)."""
    end = time.monotonic() + grace
    try:
        os.killpg(p.pid, signal.SIGTERM)
        while time.monotonic() < end:
            p.poll()                        # reaped, it no longer counts as in the group
            os.killpg(p.pid, 0)
            time.sleep(0.02)
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass                                # nothing left
    except PermissionError:
        return
    p.wait()


def run(tool, argv, *, timeout=None, input=None, capture_output=False, check=False, env=None, stall=False, **kw):
    """subprocess.run of `argv`, booked to the ledger as `tool` (None: to the caller's open span, which then
    also holds what it charges for the run). `timeout` is wall seconds (None: the
    hard deadline only; budget.wall_timeout makes one from a budget), never past the hard deadline;
    past it the whole group is stopped and subprocess.TimeoutExpired raised. `stall`: also stopped when it
    ceases to work (StallWatch), and Stalled (a TimeoutExpired) raised."""
    limit = min(float("inf") if timeout is None else float(timeout), budget.wall_left(), budget.kept_room())
    limit = None if limit == float("inf") else max(0.01, limit)
    if capture_output:
        kw["stdout"] = kw["stderr"] = subprocess.PIPE
    if input is not None:
        kw["stdin"] = subprocess.PIPE
    with budget.span(tool) if tool else contextlib.nullcontext():
        p = start(argv, timeout=limit, env=env, **kw)
        try:
            out, err = _communicate(p, input, limit, stall)
        except subprocess.TimeoutExpired as e:
            stalled = isinstance(e, Stalled)
            budget.event("stall" if stalled else "timeout", what=tool or argv[0], limit_s=round(e.timeout, 1))
            stop(p)
            try:
                out, err = p.communicate(timeout=TERM_GRACE_S)
            except subprocess.TimeoutExpired as rest:      # a process that left the group holds the pipes
                out, err = _as_asked(p, p.stdout, rest.output), _as_asked(p, p.stderr, rest.stderr)
            raise type(e)(argv, e.timeout, out, err)
        except BaseException:
            stop(p, grace=0.0)
            raise
    r = subprocess.CompletedProcess(argv, p.returncode, out, err)
    if check:
        r.check_returncode()
    return r


def _as_asked(p, pipe, got):
    """What communicate() had read of `pipe` when its time ran out (bytes in text mode too, None for nothing) as it
    returns it at the end: text if `p` was started for text, empty for nothing, None without a pipe."""
    if pipe is None:
        return None
    got = got or b""
    if not p.text_mode or isinstance(got, str):
        return got
    # a character may be cut in two at the end
    s = got.decode(p.encoding or locale.getpreferredencoding(False), p.errors or "replace")
    return s.replace("\r\n", "\n").replace("\r", "\n")


def _communicate(p, input, limit, stall):
    """p.communicate, `limit` seconds at most (None: no limit), with `stall` watched by a StallWatch."""
    if not stall:
        return p.communicate(input, timeout=limit)
    watch, end = StallWatch(p.pid), None if limit is None else time.monotonic() + limit
    while True:
        left = STALL_POLL_S if end is None else min(STALL_POLL_S, max(0.0, end - time.monotonic()))
        try:
            return p.communicate(input, timeout=left)       # a call after a timeout goes on where it stopped,
        except subprocess.TimeoutExpired:
            input = None                                    # and takes no input again
            if end is not None and time.monotonic() >= end:
                raise subprocess.TimeoutExpired(p.args, limit)
            if watch.stalled():
                raise Stalled(p.args, STALL_S)


def publish(src, dst):
    """Copy `src` to `dst` atomically (a temporary file beside `dst`, then rename)."""
    tmp = f"{dst}.part-{os.getpid()}"
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)
