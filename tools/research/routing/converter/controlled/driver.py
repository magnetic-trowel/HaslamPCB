# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os, sys, time, resource, psutil, shutil, json, subprocess
from pathlib import Path

W = Path(__file__).parent.resolve()


def cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


class Run:
    def __init__(self, v, case):
        self.repo = W / v
        self.d = W / "runs" / case / v
        self.d.mkdir(parents=True)
        self.c = self.repo / "tools/research/routing/converter"
        self.s = self.repo / "tools/research/llm-design/synth"
        self.env = dict(
            os.environ,
            PYTHONPATH=":".join(
                map(
                    str,
                    [
                        self.repo / "haslam/src",
                        self.repo / "haslam/tests",
                        self.s / "src",
                        self.s / "scripts",
                        self.c,
                    ],
                )
            ),
            NUMBA_CACHE_DIR=str(self.d / "numba"),
            HASLAM_STAGE_CACHE=str(self.d / "cache"),
        )

    def step(self, label, args, allow=(0,), cwd=None):
        d = self.d
        print(time.ctime(), d, label, flush=True)
        env = dict(self.env, STAGE_TRACE=str(d / (label + ".trace")))
        with open(d / (label + ".log"), "w") as f, open(
            d / (label + ".rss"), "w"
        ) as mem:
            t = time.monotonic()
            c = cpu()
            peak = 0
            p = psutil.Popen(
                list(map(str, args)),
                cwd=cwd or d,
                env=env,
                stdout=f,
                stderr=subprocess.STDOUT,
            )
            while p.poll() is None:
                try:
                    rss = (
                        sum(
                            x.memory_info().rss
                            for x in [p, *p.children(recursive=True)]
                        )
                        / 1048576
                    )
                    peak = max(peak, rss)
                    mem.write(f"{time.monotonic()} {rss:.3f}\n")
                except psutil.NoSuchProcess:
                    pass
                time.sleep(0.02)
            row = dict(
                stage=label,
                wall=time.monotonic() - t,
                cpu=cpu() - c,
                peak=peak,
                rc=p.returncode,
                args=list(map(str, args)),
                pid=p.pid,
                start=t,
            )
            print(label, round(row["wall"], 2), round(peak), p.returncode, flush=True)
            with open(d / "timing.jsonl", "a") as out:
                print(json.dumps(row), file=out)
        if p.returncode not in allow:
            raise RuntimeError(str(d) + " " + label)

    def module(self, label, mod, *args):
        self.step(
            label,
            [
                sys.executable,
                "-u",
                "-m",
                "haslam." + mod,
                *args,
                "--report",
                self.d / (label + ".json"),
            ],
        )

    def obd(self):
        b = self.s.parent / "designs/obd-solar/handoff/unplaced/obd-solar.kicad_pcb"
        self.env["HASLAM_POWER_NETLIST"] = str(b.parent / "netlist.json")
        for suffix in [".kicad_pro", ".kicad_dru", ".haslam_intent.json"]:
            shutil.copy2(b.with_suffix(suffix), self.d)
        return b

    def verify(self, b):
        self.step(
            "drc",
            [
                "kicad-cli",
                "pcb",
                "drc",
                "--refill-zones",
                "--format",
                "json",
                "--severity-all",
                "-o",
                "drc.json",
                b,
            ],
        )
        self.step(
            "electrical",
            [
                sys.executable,
                self.s / "scripts/width_check.py",
                b,
                self.env["HASLAM_POWER_NETLIST"],
                "--json",
                "width.json",
            ],
            (0, 1),
        )


def elastic(v):
    r = Run(v, "obd-elastic")
    b = r.obd()
    r.module(
        "elastic",
        "elastic",
        b,
        r.d / b.name,
        *"--outline fixed --seed 1 --time 180 --budget-x 0.019 --finish negotiate+bridge --fanout-checkpoint early --metrics --stages auto --stage-trials 1".split(),
    )
    r.verify(r.d / b.name)


if __name__ == "__main__":
    for v in ["base", "new"]:
        elastic(v)
