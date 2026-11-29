# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Register loop-enabled staged methods (the control-w48 staged recipe without --max-iters 0) at a commit."""
import argparse, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "tools" / "haslamres"))
import haslamres as H
commit, label = sys.argv[1], sys.argv[2]
sets = sys.argv[3:]
ctl = H.find_method("85993b60a886")
t = ctl["recipe"]["runner"]["template"].replace("numba-default-dfbd333", f"numba-default-{commit[:7]}")
assert " --max-iters 0" in t
t = t.replace(" --max-iters 0", "") + "".join(f" --set {kv}" for kv in sets)
mid = H.cmd_method_add(argparse.Namespace(
    name=f"{label} loop {commit[:7]}" + "".join(f" --set {kv}" for kv in sets),
    description=f"plx: the control-w48 staged recipe with the joint loop's repair windows on (no --max-iters 0) at {commit[:7]}"
                + "".join(f" --set {kv}" for kv in sets),
    reference=False, adapter=None, binary=None, command=t, kind=ctl["recipe"]["kind"],
    code=[f"haslam=https://github.com/magnetic-trowel/HaslamPCB.git@{commit}"], harness="baseline/2026-w48",
    param=[f"{k}={v}" for k, v in ctl["recipe"]["params"].items()], timeout=900,
    kicad_threads=ctl["recipe"]["environment"]["kicad_threads"], build=None, allow_dirty=False))
print("METHOD", mid)
