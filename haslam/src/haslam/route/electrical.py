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


def loads(project):
    path = netlist(project)
    if not path:
        return {}
    data = json.loads(path.read_text())
    rows = data.get("nets") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        if os.getenv("HASLAM_POWER_NETLIST"):
            raise ValueError(f"Expected a Haslam netlist at {path}")
        return {}
    return {r["name"]: float(r["i_max"]) for r in rows
            if isinstance(r, dict) and r.get("name") and r.get("i_max") and 0 < float(r["i_max"]) < math.inf}


def compare(before, after):
    """Open -> overloaded is still a failure, but restoring connectivity is progress."""
    lost = sorted(set(before["nets"]) - set(after["nets"]))
    new = sorted(set(after["fail"]) - set(before["fail"]))
    opened = sorted(set(after.get("opens", ())) - set(before.get("opens", ())))
    return dict(accepted=not (lost or new or opened), missing=lost, new_failures=new, new_opens=opened,
                before=before["fail"], after=after["fail"])


class Gate:
    def __init__(self, project, policy=None):
        self.project = Path(project).resolve()
        self.netlist = netlist(project)
        self.injections = injections(project, self.netlist)
        self.policy = policy if policy not in (None, "auto", "off", False) else None
        self.enabled = bool(self.netlist or self.policy)
        self._baseline = None

    def measure(self, board, seconds):
        if seconds <= 0:
            raise TimeoutError("no electrical verification budget")
        with tempfile.TemporaryDirectory(prefix="haslam-check-") as td:
            root = Path(td)
            staged = drc.stage_board(board, self.project, root)
            tool = Path(__file__).resolve().parents[4] / "tools/research/llm-design/synth/scripts/width_check.py"
            cmd = [sys.executable, str(tool), str(staged)]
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
            out = root / "check.json"
            cmd.extend(["--json", str(out)])
            result = proc.run("finish.electrical", cmd, capture_output=True, timeout=budget.wall_timeout(seconds))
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
            return dict(nets=set(nets), fail=failed, opens=opens)

    def check(self, original, candidate, left=lambda: math.inf):
        if not self.enabled:
            return dict(accepted=True, skipped="no power netlist or policy")
        try:
            from hashlib import sha256
            key = sha256(Path(original).read_bytes()).digest()
            if self._baseline is None or self._baseline[0] != key:
                self._baseline = (key, self.measure(original, left()))
            return compare(self._baseline[1], self.measure(candidate, left()))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
            return dict(accepted=False, error=f"{type(exc).__name__}: {exc}")
