# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pause and resume of one elastic run across processes, so a queue short of memory can take a run's memory back
without losing its work (haslamq: a job that exits PAUSED_RC is requeued and resumes).

On with HASLAM_RESUME_DIR (a directory that outlives the process: haslamq's per-job resume directory, which
haslambench binds into its sandbox). The run then:

- at each safe point (loop.run: the top of every plan and draw round and the start of the finish; __main__: before
  the board is written) asks `point(where, state)`. When the pause file (HASLAM_PAUSE_FILE, written by the queue)
  exists, it saves the state there in one pickle (cloudpickle: the design carries closures) with the process clock
  (haslam.budget.snapshot) and exits PAUSED_RC. A safe point is where everything the run goes on with is in the
  state passed: nothing in flight, no child process.
- at its start, `load()` returns the saved state when one exists for the same run: the same arguments, input board
  and haslam source (KEY). The run continues from it with the clock restored (haslam.budget.resume), so under
  HASLAM_BUDGET=work every later decision, and the board written, is what the run would have made without the
  pause. The point it resumed at does not pause again (the run moves on before it can be asked again).
- after each safe point it writes `status.json` (pausable, and the measured seconds from one safe point to the next
  and of the last save), which the queue reads to know how long a pause takes; `pausable` is false while the run is
  in a phase without safe points (stage synthesis, write, judge, bridge).

Without HASLAM_RESUME_DIR nothing here does anything.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import sys
import time
from pathlib import Path

PAUSED_RC = 75             # EX_TEMPFAIL: saved, start me again
ENV_DIR = "HASLAM_RESUME_DIR"
ENV_PAUSE = "HASLAM_PAUSE_FILE"
STATE = "state.pkl"
STATUS = "status.json"


def _source_digest():
    """sha256 over the haslam package's .py files (a state saved by other code is not resumed)."""
    root = Path(__file__).resolve().parents[1]
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.py")):
        h.update(str(p.relative_to(root)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _runtime_modules():
    """Make the modules haslam builds at run time rather than imports: the numba variants of its kernels, executed from
    one source file under another module name (physics.jit._load). A save refers to their functions by that name, and
    a fresh process has no such module until the code that builds it has run, so the save could not be read and every
    resume started afresh."""
    from haslam.physics import jit
    from haslam.route import critical_grid
    if jit.enabled():
        jit.nb()
    critical_grid.kernels()


class Resumer:
    def __init__(self, argv, board, env=os.environ):
        d = env.get(ENV_DIR)
        self.dir = Path(d) if d else None
        self.pause_file = Path(env[ENV_PAUSE]) if env.get(ENV_PAUSE) else (self.dir / "PAUSE" if self.dir else None)
        self.resumed_at = None
        self.key = None
        self._last = None          # (time.monotonic()) at the last safe point
        self.gap_s = 0.0           # the longest time between two safe points seen
        self.save_s = 0.0
        self.pauses = 0            # pauses this run has had before this process
        self.context = None        # the caller's state saved with the loop's (__main__'s context)
        if self.dir is not None:
            h = hashlib.sha256(json.dumps(list(map(str, argv))).encode())
            h.update(Path(board).read_bytes())
            h.update(_source_digest().encode())
            self.key = h.hexdigest()
            self.dir.mkdir(parents=True, exist_ok=True)

    @property
    def on(self):
        return self.dir is not None

    def requested(self):
        return self.on and self.pause_file is not None and self.pause_file.exists()

    def load(self):
        """The state saved for this run ({"main": context, "loop": the loop's state or None}), or None. A state saved for another run (other arguments, board or code)
        is removed."""
        if not self.on:
            return None
        f = self.dir / STATE
        if not f.exists():
            return None
        try:
            _runtime_modules()
            with open(f, "rb") as fh:
                saved = pickle.load(fh)
        except Exception as e:      # noqa: BLE001 - a broken save starts the run afresh
            print(f"resume: cannot read {f} ({type(e).__name__}: {e}): starting afresh", flush=True)
            f.unlink(missing_ok=True)
            return None
        if saved.get("key") != self.key:
            print("resume: the saved state is of another run (arguments, board or code differ): starting afresh",
                  flush=True)
            f.unlink(missing_ok=True)
            return None
        self.resumed_at = saved["where"]
        from haslam import budget
        budget.resume(saved["clock"])
        print(f"resume: continuing at {saved['where']} (saved after {saved['clock']['wall']:.0f} s of run, "
              f"pause {saved.get('pauses', 0) + 1})", flush=True)
        self.pauses = saved.get("pauses", 0) + 1
        return saved["state"]

    def point(self, where, state_fn):
        """A safe point: save `state_fn()` and exit PAUSED_RC when a pause is requested (not at the point the run
        resumed at); record the time since the previous safe point either way."""
        if not self.on:
            return
        t = time.monotonic()
        if self._last is not None:
            self.gap_s = max(self.gap_s, t - self._last)
        self._last = t
        if where != self.resumed_at and self.requested():
            self.save(where, state_fn())
            print(f"resume: paused at {where} (state saved in {self.save_s:.1f} s)", flush=True)
            sys.stdout.flush()
            sys.exit(PAUSED_RC)
        self.status(True)

    def save(self, where, state):
        import cloudpickle
        from haslam import budget
        t = time.monotonic()
        f = self.dir / STATE
        tmp = f.with_suffix(".tmp")
        with open(tmp, "wb") as fh:
            cloudpickle.dump(dict(key=self.key, where=where, state=dict(main=self.context, loop=state),
                                  clock=budget.snapshot(),
                                  pauses=self.pauses), fh, protocol=pickle.HIGHEST_PROTOCOL)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, f)
        self.save_s = time.monotonic() - t
        self.status(False, saved=where)

    def status(self, pausable, **extra):
        """status.json for the queue: whether a pause can be honoured now, and how long one takes (the longest
        time between safe points seen, plus the last save's)."""
        if not self.on:
            return
        s = dict(pausable=bool(pausable), gap_s=round(self.gap_s, 1), save_s=round(self.save_s, 1),
                 t=time.time(), **extra)
        tmp = self.dir / (STATUS + ".tmp")
        tmp.write_text(json.dumps(s))
        os.replace(tmp, self.dir / STATUS)

    def done(self):
        """The run is past its last safe point: its saved state is of no further use."""
        if self.on:
            (self.dir / STATE).unlink(missing_ok=True)
            self.status(False, done=True)


_NONE = None


def current():
    """The process's Resumer (a no-op one until __main__ sets it)."""
    global _NONE
    if _ACTIVE is not None:
        return _ACTIVE
    if _NONE is None:
        _NONE = Resumer([], None, env={})
    return _NONE


_ACTIVE = None


def install(r):
    global _ACTIVE
    _ACTIVE = r
    return r
