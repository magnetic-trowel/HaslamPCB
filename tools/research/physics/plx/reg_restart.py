# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Register the tag's restart-wrapped bridge recipe (control-tag.sh RECIPE=restart, without operating facts) at a
commit, optionally with restart.py --rank-score."""
import argparse, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "tools" / "haslamres"))
import haslamres as H
commit, label, mode = sys.argv[1], sys.argv[2], sys.argv[3]
s7 = commit[:7]
FR = "$HOME/.cache/haslambench/haslam-freerouting-fork-37b1a8b/bin/freerouting"
FRENV = f"HASLAM_BRIDGE_FREEROUTING={FR} HASLAM_FREEROUTING={FR}"
WENV = "env HASLAM_BUDGET=work PYTHONHASHSEED=0 HASLAM_WORKERS=1"
CP = f"cp -r $HOME/.cache/haslambench/numba-default-{s7} numba 2>/dev/null;"
E = f"{WENV} NUMBA_CACHE_DIR=$PWD/numba OMP_NUM_THREADS=1 {FRENV} {{py:haslam}}"
RESTART = f"{WENV} {FRENV} {{py:haslam}} {{code:harness}}/tools/haslamres/restart.py --input {{input}} --output {{output}}"
LM = f"{CP} {E} -m haslam.route.cli lastmile @IN@ @BEST@ @OUT@ --seed @SEED@ --time @TIME@"
RINNER = (f'{CP} if [ "$HASLAM_RESUME" = 1 ]; then {E} -m haslam.route.cli route @BEST@ @OUT@ --seed @SEED@ --time @TIME@; '
          f'else {E} -m haslam.route.cli route @IN@ @OUT@ --seed @SEED@ --time @TIME@; fi')
extra = ""
if mode != "off":
    extra = f" --rank-score '{E} -m haslam.excite.rankscore @BOARD@ --score-out @OUT@ --parts {mode}' --rank-wait"
cmd = (f"{RESTART} --time $(( {{timeout}} / 4 )) --seed {{attempt}} --parallel 4 --first-s 60 --scale-first --slack 1.15 "
       f"--resume 0.5 --final '{LM}'{extra} -- '{RINNER}'")
mid = H.cmd_method_add(argparse.Namespace(
    name=f"{label} bridge restarts {s7}" + (f" rank-score {mode}" if mode != "off" else ""),
    description=f"plx: the tag's restart-wrapped bridge (control-tag.sh RECIPE=restart: parallel 4, first-s 60, scale-first, "
                f"slack 1.15, resume 0.5, --final last mile) without operating facts, at {s7}"
                + (f"; restart.py --rank-score haslam.excite.rankscore --parts {mode} --rank-wait" if mode != "off" else ""),
    reference=False, adapter=None, binary=None, command=cmd, kind="route",
    code=[f"haslam=https://github.com/magnetic-trowel/HaslamPCB.git@{commit}"], harness=commit,
    param=["timeout_s=3600", "timeout_scale=sqrt-fp40", "timeout_cap_s=57600", "parallel=4"], timeout=900,
    kicad_threads=2, build=None, allow_dirty=False))
print("METHOD", mid)
