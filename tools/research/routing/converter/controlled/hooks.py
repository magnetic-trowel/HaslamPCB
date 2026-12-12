# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os

if os.environ.get("STAGE_TRACE"):
    import time, functools, importlib.machinery as machinery

    targets = dict(line.split(":") for line in """
elastic.stages:synthesize pick
elastic.io:load write judge
elastic.physics:attach
elastic.relax:seed relax
elastic.plan:plan
elastic.realise:realise check
elastic.negotiate:finish bridge plane_audit
elastic.grounds.metrics:measure
elastic.power:finish
elastic.loop:run
elastic.fanout:checkpoint
stage.copper:synthesize_stage _synth_once
place.pipeline:place
place.anneal:Annealer.run
place.clusters:build_macros
place.power_room:escape_grid
route.bridge:route last_mile_only finish_hook
route.repair:loop _last_mile stitch_pours
route.finish:run _pass
route.journal:gate
route.copper_opt:optimize
route.electrical:Gate.measure
route.power_copper:run
route.drc:run
route.constraints:plan
board.pcbnew_io:export_dsn
""".strip().splitlines())

    def trace(fn, label):
        @functools.wraps(fn)
        def wrapper(*a, **kw):
            n = label
            if label.endswith("._pass") and a:
                n += "." + str(a[0])
            if label.endswith(".bridge"):
                n += "." + str(kw.get("tag"))
            start = time.monotonic()
            try:
                return fn(*a, **kw)
            finally:
                with open(os.environ["STAGE_TRACE"], "a") as f:
                    f.write(f"{start} {time.monotonic()} {os.getpid()} {n}\n")

        return wrapper

    orig = machinery.SourceFileLoader.exec_module

    def load(self, m):
        orig(self, m)
        if not m.__name__.startswith("haslam."):
            return
        label = m.__name__[7:]
        for nm in targets.get(label, "").split():
            x = m
            for part in nm.split(".")[:-1]:
                x = getattr(x, part, None)
            name = nm.split(".")[-1]
            if hasattr(x, name):
                setattr(x, name, trace(getattr(x, name), label + "." + nm))

    machinery.SourceFileLoader.exec_module = load
