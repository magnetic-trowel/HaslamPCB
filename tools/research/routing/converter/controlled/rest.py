# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from driver import Run, W, Path, json, os, sys, shutil
import shlex

py = sys.executable
kpy = shlex.split(os.environ["HASLAM_KICAD_PYTHON"])
exts = (".kicad_dru", ".haslam_intent.json", ".kicad_pro")


def copy_side(b, folder):
    folder.mkdir(exist_ok=True, parents=True)
    for ext in exts:
        p = b.with_suffix(ext)
        if p.exists():
            shutil.copy2(p, folder)
    if (b.parent / "fp-lib-table").exists():
        t = (
            (b.parent / "fp-lib-table")
            .read_text()
            .replace("${KIPRJMOD}", str(b.parent))
        )
        (folder / "fp-lib-table").write_text(t)
    return folder / b.name


def prep(v, board):
    r = Run(v, board + "-prep")
    dd = (
        r.c / "converter-test"
        if board == "converter"
        else r.s.parent / "designs/obd-solar"
    )
    if board == "converter":
        r.step("fixture", [py, dd / "prepare.py"])
    out = dd / "out"
    b = out / (dd.name + ".kicad_pcb")
    wrapper = r.s / ".venv/bin/haslamsynth"
    wrapper.parent.mkdir(parents=True, exist_ok=True)
    wrapper.write_text(
        "#!" + py + "\nfrom haslamsynth.cli import main\nraise SystemExit(main())\n"
    )
    wrapper.chmod(0o755)
    for k in ["build", "board"]:
        r.step(k, [py, r.s / "scripts/pipeline.py", dd, k], (0, 1, 2))
    if board == "obd":
        b = r.obd()
    if board == "converter":
        r.env.update(
            HASLAM_POWER_NETLIST=str(out / "netlist.json"),
            HASLAM_LAYOUT_SET="power_copper.optimization=" + str(r.c / "policy.json"),
        )
        r.step(
            "preflight", [py, r.s / "scripts/pipeline.py", dd, "preflight"], (0, 1, 2)
        )
        r.step(
            "size",
            [
                py,
                r.s / "scripts/pipeline.py",
                dd,
                "size",
                "--time",
                "55",
                "--provisional",
            ],
            (0, 1, 2),
        )
    else:
        r.step("preflight", [py, r.s / "scripts/preflight.py", b, "--probe"], (0, 1))


def end(
    r,
    b,
    converter,
):
    d = r.d
    s = r.s / "scripts"
    dest = copy_side(b, d / "post")
    r.step(
        "silk",
        [
            *kpy,
            s / "finish_board.py",
            b,
            dest,
            "--silk-ref",
            "place",
            "--silk-value",
            "keep",
            "--report",
            "silk.json",
        ],
        (0, 1),
    )
    if not dest.exists():
        shutil.copy2(b, dest)
    ev = copy_side(b, d / "eval")
    r.step("refill", [*kpy, s / "refill.py", dest, ev])
    r.step(
        "final-drc",
        [
            "kicad-cli",
            "pcb",
            "drc",
            "--refill-zones",
            "--format",
            "json",
            "--severity-all",
            "-o",
            "final-drc.json",
            ev,
        ],
    )
    r.step("render", [py, s / "review_render.py", ev, d / "eval"])
    r.step(
        "tombstone",
        [*kpy, s / "tombstone_check.py", ev, "--json", "tombstone.json"],
        (0, 1),
    )
    r.step(
        "final-width",
        [
            py,
            s / "width_check.py",
            ev,
            r.env["HASLAM_POWER_NETLIST"],
            "--json",
            "final-width.json",
        ],
        (0, 1),
    )
    if converter:
        r.step("sweep", [py, W / "sweep.py", ev, r.c / "policy.json", d / "sweep.json"])
    r.step(
        "excite",
        [
            py,
            "-u",
            "-W",
            "ignore",
            "-m",
            "haslam.excite.evaluate",
            ev,
            "--intent",
            ev.with_suffix(".haslam_intent.json"),
            "--cell-pitch",
            "0.125",
            "-o",
            "excite.json",
        ],
        (0, 1, 2),
    )
    if (d / "excite.json").exists():
        r.step(
            "status",
            [
                py,
                "-W",
                "ignore",
                "-m",
                "haslam.intent",
                "status",
                "excite.json",
                "--intent",
                ev.with_suffix(".haslam_intent.json"),
                "--detailed",
                "-o",
                "status.json",
            ],
            (0, 1, 2),
        )
    r.step(
        "return",
        [py, "-m", "haslam.physics.return_path", ev, "-o", "return.json"],
        (0, 1, 2),
    )


def normal(v, room=False):
    r = Run(v, "obd-room" if room else "obd-normal")
    d = r.d
    b = r.obd()

    def dst(k):
        return copy_side(b, d / k)

    if room:
        r.env["HASLAM_SET"] = '{"power_room":2}'
    p = dst("placed")
    r.module(
        "place",
        "cli",
        "place",
        b,
        p,
        *"--time 60 --seed 1 --workers 1 --drc on".split()
    )
    a = dst("routed")
    r.module(
        "route",
        "route.cli",
        "route",
        p,
        a,
        *"--seed 1 --time 120 --last-mile --finish --workdir route-work".split()
    )
    last = dst("joined")
    r.module(
        "lastmile",
        "route.cli",
        "lastmile",
        p,
        a,
        last,
        *"--seed 1 --time 100 --workdir last-work".split()
    )
    final = d / b.name
    r.module(
        "finish",
        "route.cli",
        "finish",
        p,
        last,
        final,
        *"--time 500 --parts tails,taut,power,trim,balance,return_vias --workdir finish-work".split()
    )
    r.verify(final)
    end(r, final, False)


def converter(v, mode, rep=1):
    r = Run(v, "converter-" + mode + str(rep))
    d = r.d
    b = (
        W
        / "base/tools/research/routing/converter/converter-test/out/converter-test.kicad_pcb"
    )
    f = copy_side(b, d)
    pol = r.c / "policy.json"
    r.env["HASLAM_POWER_NETLIST"] = str(b.parent / "netlist.json")
    if mode == "normal":
        p = copy_side(b, d / "placed")
        r.module(
            "place",
            "cli",
            "place",
            b,
            p,
            *"--time 30 --seed 1 --workers 1 --drc on".split()
        )
        a = copy_side(b, d / "routed")
        r.module(
            "route",
            "route.cli",
            "route",
            p,
            a,
            *"--seed 1 --time 60 --workdir route-work".split()
        )
        r.module(
            "copper",
            "route.power_copper",
            a,
            f,
            *"--mode vector --vector-out zones --neck selective --optimization".split(),
            pol
        )
    else:
        r.module(
            "elastic",
            "elastic",
            b,
            f,
            *"--outline fixed --seed 1 --stages auto --stage-trials 1 --finish negotiate+bridge --metrics --optimization".split(),
            pol
        )
    r.verify(f)
    end(r, f, True)


def obd_end(v):
    r = Run.__new__(Run)
    r.repo = W / v
    r.d = W / "runs/obd-elastic" / v
    r.c = r.repo / "tools/research/routing/converter"
    r.s = r.repo / "tools/research/llm-design/synth"
    r.env = dict(
        os.environ,
        PYTHONPATH=":".join(
            map(
                str,
                [
                    r.repo / "haslam/src",
                    r.repo / "haslam/tests",
                    r.s / "src",
                    r.s / "scripts",
                    r.c,
                ],
            )
        ),
        NUMBA_CACHE_DIR=str(r.d / "numba"),
    )
    b = r.obd()
    end(r, r.d / b.name, False)


if __name__ == "__main__":
    for task in sys.argv[1:]:
        print("START", task, flush=True)
        key, *args = task.split(":")
        {
            "prep": prep,
            "normal": normal,
            "converter": converter,
            "obd_end": obd_end,
        }[key](*args)
