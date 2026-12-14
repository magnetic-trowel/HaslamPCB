# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ask the job queue for memory before a large allocation, instead of reading the host's free memory.

On a shared host the free memory (MemAvailable) is everyone's: jobs that each plan for a share of it at the same time
plan for the same memory several times over (three evaluator jobs on one board each planned a hot-loop window for 85 %
of 150 GB free and together held 100 GB). Inside a haslamq job ($HASLAMQ_MEMORY: a folder in the job's scratch) a
caller states what it is about to need (request); the queue answers once it has set that much aside for the job, after
freezing or waiting for other batch work as for any job short of memory, or answers that not even a host free of batch
work could hold it, with that ceiling. The caller then plans for exactly what it was granted, and the queue keeps it
set aside until release.

Protocol (files in $HASLAMQ_MEMORY, written whole by rename):
  request.json  {"id": n, "need_mb": MB beyond what the job uses now, "what": text}   (the job; removed by release)
  reply.json    {"id": n, "state": "pending" | "granted" | "never", "granted_mb", "ceiling_mb", "t"}  (the queue)
The queue rewrites reply.json every tick while a request is open ($HASLAMQ_TICK_S). No reply newer than the request
within STALE_TICKS ticks (the daemon is down or restarting) and request() returns None: the caller plans as it would
outside a queue.
"""
from __future__ import annotations

import json
import os
import time

STALE_TICKS = 10      # daemon ticks without a reply before the queue is taken as not answering
_seq = [0]


def active():
    """True inside a haslamq job that can grant memory."""
    d = os.environ.get("HASLAMQ_MEMORY")
    return bool(d) and os.path.isdir(d)


def _write(path, obj):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def _read(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def request(nbytes, what="", log=None):
    """Ask for `nbytes` beyond what this job uses now and wait for the queue's answer. Returns
    {"granted": True, "granted_bytes": the job's whole grant} once set aside, {"granted": False, "ceiling_bytes": what
    the job could have at most beyond its use now} when not even a host free of batch work could hold it, or None
    outside a queue or when the queue does not answer (plan as without one). Waits as long as the queue says pending."""
    if not active():
        return None
    d = os.environ["HASLAMQ_MEMORY"]
    tick = float(os.environ.get("HASLAMQ_TICK_S") or 2.0)
    _seq[0] += 1
    rid = int(time.time() * 1000) * 1000 + _seq[0]
    need_mb = nbytes / 2**20
    _write(os.path.join(d, "request.json"), dict(id=rid, need_mb=need_mb, what=what))
    t0, last, said = time.time(), time.time(), False
    while True:
        r = _read(os.path.join(d, "reply.json"))
        if r and r.get("id") == rid:
            last = time.time()
            if r.get("state") == "granted":
                return dict(granted=True, granted_bytes=float(r.get("granted_mb") or 0) * 2**20)
            if r.get("state") == "never":
                return dict(granted=False, ceiling_bytes=float(r.get("ceiling_mb") or 0) * 2**20)
            if not said and log:
                log(f"memory: waiting for the queue to set aside {need_mb / 1024:.1f} GB ({what})")
                said = True
        elif time.time() - last > STALE_TICKS * tick:
            release()
            if log:
                log(f"memory: the queue did not answer within {time.time() - t0:.0f}s; planning without it")
            return None
        time.sleep(min(1.0, tick / 2))


def release():
    """The memory asked for is no longer needed (or the plan changed): the queue stops setting it aside."""
    d = os.environ.get("HASLAMQ_MEMORY")
    if d:
        try:
            os.unlink(os.path.join(d, "request.json"))
        except OSError:
            pass
