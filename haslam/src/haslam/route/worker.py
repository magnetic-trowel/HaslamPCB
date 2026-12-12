# SPDX-License-Identifier: GPL-3.0-or-later
"""Serial batch worker for trusted placement and routing jobs with absolute paths.

One Python process owns a persistent pcbnew bridge. No IPC listener or network
service. Keep the cwd and toolchain fixed. A failed job stops the batch.
"""

import contextlib
import importlib
import json
import os
import sys
import time
from pathlib import Path

from haslam import budget, settings

MODULES = {
    "place": "haslam.cli",
    "route": "haslam.route.cli",
    "copper": "haslam.route.power_copper",
    "elastic": "haslam.elastic.__main__",
}


def run(job):
    kind = job["stage"]
    args = job["args"]
    if kind not in MODULES or not isinstance(args, list) or not all(isinstance(x, str) for x in args):
        raise ValueError("Invalid routing job")
    if kind in ("place", "route"):
        args = [kind, *args]
    before = os.environ.copy()
    settings._NOTICES.clear()
    budget.set_mode(None)
    started = time.perf_counter()
    with Path(job["log"]).open("w") as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        try:
            rc = importlib.import_module(MODULES[kind]).main(args)
            if rc:
                raise RuntimeError(f"{kind} returned {rc}, see {job['log']}")
            from haslam.board import pcbnew_io

            return dict(
                stage=kind,
                wall_s=time.perf_counter() - started,
                pcbnew_pids=sorted(w.proc.pid for w in pcbnew_io._IDLE if w.proc.poll() is None),
                budget=budget.clock().report(),
            )
        finally:
            for k in set(os.environ) - before.keys():
                del os.environ[k]
            os.environ.update(before)


def main():
    settings.use([])
    # Each response already includes its own report. Keep stdout JSON-only.
    budget._exit_report_registered = True
    # Limit retained state and avoid an unbounded daemon. JSON lines allow
    # the caller to submit a new job after inspecting the previous result.
    for i, line in enumerate(sys.stdin):
        if i >= 64:
            raise ValueError("Start a new worker after 64 jobs")
        print(json.dumps(run(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
