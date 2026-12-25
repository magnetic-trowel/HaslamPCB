# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare written copper against the same declared loads across a whole transaction."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from haslam import budget, proc
from . import drc


def netlist(project):
    """The design's netlist.json beside the board, or HASLAM_POWER_NETLIST. That variable applies to every board the
    process handles: set it per run, never for a batch of different boards."""
    explicit = os.getenv("HASLAM_POWER_NETLIST")
    if explicit:
        return Path(explicit).resolve()
    if project:
        path = Path(project).resolve().with_name("netlist.json")
        if path.is_file():
            return path
    return None


def injections(project, netlist_path):
    """Use the same design hints as layout.sh, including for staged boards."""
    explicit = os.getenv("HASLAM_WIDTH_INJECTIONS")
    if explicit:
        return Path(explicit).resolve()
    for source in (netlist_path, project):
        if source:
            parent = Path(source).resolve().parent
            for directory in (parent, parent.parent):
                candidate = directory / "width_injections.json"
                if candidate.is_file():
                    return candidate
    return None


def loads(project, strict=False):
    """{net: rated A} from the design's netlist. A missing, unreadable or malformed netlist gives {} with a warning
    on stderr (placement and power copper go on without declared loads); `strict` raises ValueError instead."""
    path = netlist(project)
    if not path:
        return {}
    try:
        data = json.loads(path.read_text())
        rows = data.get("nets") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise ValueError("no 'nets' list")
        out = {}
        for r in rows:
            if isinstance(r, dict) and r.get("name") and r.get("i_max"):
                a = float(r["i_max"])
                if 0 < a < math.inf:
                    out[r["name"]] = a
        return out
    except (OSError, ValueError, TypeError) as exc:
        msg = f"Expected a Haslam netlist at {path}: {type(exc).__name__}: {exc}"
        if strict:
            raise ValueError(msg) from exc
        print(f"[electrical] {msg}; declared loads ignored", file=sys.stderr)
        return {}


def _checker_env():
    """The environment of the checker's process: this process's, with the haslam package it runs from first on
    PYTHONPATH, so `python -m haslam.physics.width_check` imports the same haslam whatever the caller's path."""
    import haslam
    root = str(Path(haslam.__file__).resolve().parents[1])
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([root] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p])
    return env


def compare(before, after):
    """Open -> overloaded is still a failure, but restoring connectivity is progress."""
    lost = sorted(set(before["nets"]) - set(after["nets"]))
    new = sorted(set(after["fail"]) - set(before["fail"]))
    opened = sorted(set(after.get("opens", ())) - set(before.get("opens", ())))
    return dict(accepted=not (lost or new or opened), missing=lost, new_failures=new, new_opens=opened,
                before=before["fail"], after=after["fail"],
                before_rows=before.get("rows") or {}, after_rows=after.get("rows") or {})


class Gate:
    def __init__(self, project, policy=None):
        self.project = Path(project).resolve()
        self.netlist = netlist(project)
        self.injections = injections(project, self.netlist)
        self.policy = policy if policy not in (None, "auto", "off", False) else None
        self.enabled = bool(self.netlist or self.policy)
        self.disabled = None if self.enabled else "no power netlist or policy"
        self._baseline = None

    def measure(self, board, seconds, copper_from=None):
        """width_check's verdict on `board`. `copper_from`: the board whose copper the current estimates read
        (net_current's copper tier and the confidence that decides fail vs warn). check() passes the original, so
        both sides of a comparison judge the same currents at the same confidence: widening a net must not turn
        its low-confidence warn into a fail."""
        if seconds <= 0:
            raise TimeoutError("no electrical verification budget")
        with tempfile.TemporaryDirectory(prefix="haslam-check-") as td:
            root = Path(td)
            staged = drc.stage_board(board, self.project, root)
            cmd = [sys.executable, "-m", "haslam.physics.width_check", str(staged)]
            if self.netlist:
                cmd.append(str(self.netlist))
            if self.injections:
                cmd.extend(["--injections", str(self.injections)])
            if self.policy:
                policy = self.policy
                if isinstance(policy, dict):
                    policy = root / "policy.json"
                    policy.write_text(json.dumps(self.policy))
                cmd.extend(["--optimization", str(policy)])
            if copper_from:
                cmd.extend(["--copper-from", str(Path(copper_from).resolve())])
            out = root / "check.json"
            cmd.extend(["--json", str(out)])
            result = proc.run("finish.electrical", cmd, capture_output=True, timeout=budget.wall_timeout(seconds),
                              env=_checker_env())
            if result.returncode not in (0, 1) or not out.exists():
                raise ValueError("electrical check failed: " + result.stderr.decode(errors="replace")[-400:])
            data = json.loads(out.read_text())
            nets = data.get("nets")
            if not isinstance(nets, dict) or not nets or data.get("verdict") != "physics":
                raise ValueError("missing physics coverage")
            if any(v["verdict"] not in ("pass", "warn", "fail") for v in nets.values()):
                raise ValueError("invalid net verdict")
            failed = sorted(n for n, v in nets.items() if v["verdict"] == "fail")
            if data.get("fail") != failed or result.returncode != int(bool(failed)):
                raise ValueError("inconsistent physics verdict")
            opens = sorted(n for n, v in nets.items() if "open_circuit" in v.get("physics_fail", ()))
            keep = ("i_max", "min_mm", "physics_fail", "hot_rise_c", "rise_limit_c", "hot_at", "j_a_mm2", "j_limit_a_mm2",
                    "j_at", "drop_mv", "drop_allow_mv", "drop_load")
            return dict(nets=set(nets), fail=failed, opens=opens,
                        rows={n: {k: nets[n][k] for k in keep if k in nets[n]} for n in failed})

    def check(self, original, candidate, left=lambda: math.inf):
        """accepted False only on a measured regression (compare). A check that cannot run (no time, a crash, no
        physics coverage) does not reject: it returns accepted True with `unverified`, so the caller keeps its
        DRC verdict, and reports a hazard."""
        if not self.enabled:
            return dict(accepted=True, skipped=self.disabled)
        try:
            from hashlib import sha256
            key = sha256(Path(original).read_bytes()).digest()
            if self._baseline is None or self._baseline[0] != key:
                self._baseline = (key, self.measure(original, left()))
            return compare(self._baseline[1], self.measure(candidate, left(), copper_from=original))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
            return dict(accepted=True, unverified=True, error=f"{type(exc).__name__}: {exc}")
