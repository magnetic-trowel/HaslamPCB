# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamres.router_of: a command method's router columns (final_state, router_incomplete, router_stop) from its
archived log, and a run whose router budget ran out inside its first pass marked as such (stdlib only)."""
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import haslamres  # noqa: E402


def _log(d, lines):
    d.mkdir(parents=True, exist_ok=True)
    with gzip.open(d / "adapter.log.gz", "wt") as f:
        f.write("\n".join(lines) + "\n")
    return d


def _route_report(stop, passes, unrouted0, incomplete=None, after=()):
    rep = dict(final_state="COMPLETED", autorouter_stop=stop,
               phases=dict(route_passes=passes, unrouted0=unrouted0, unrouted_after=list(after)))
    if incomplete is not None:
        rep["incomplete"] = incomplete
    return json.dumps({"input": "x", "router": dict(seconds=444.7, rc=0, report=rep)})


def test_a_bridge_run_cut_in_its_first_pass_is_marked_not_completed(tmp_path):
    d = _log(tmp_path / "r", ["[haslam.route 10:11:38] freerouting: rc=0 444.7s state=COMPLETED score=5.126766",
                              _route_report("WORK_BUDGET", 0, 3634, incomplete=3615)])
    v = haslamres.router_of(d, {})
    assert v == dict(final_state="COMPLETED", router_stop="WORK_BUDGET in pass 1", router_incomplete=3615)


def test_a_bridge_run_that_finished_passes_keeps_its_stop(tmp_path):
    d = _log(tmp_path / "r", [_route_report("WORK_BUDGET", 3, 500, after=(200, 120, 90))])
    assert haslamres.router_of(d, {}) == dict(final_state="COMPLETED", router_stop="WORK_BUDGET", router_incomplete=90)
    d = _log(tmp_path / "s", [_route_report("COMPLETED", 2, 50, incomplete=0, after=(3, 0))])
    assert haslamres.router_of(d, {})["router_stop"] == "COMPLETED"


def test_a_joint_run_reads_the_bridge_line_and_its_stops(tmp_path):
    # the bridge's log line since it prints the stop and the passes
    d = _log(tmp_path / "new", ["[haslam.joint 10:32:14] bridge: freerouting: rc=0 183.4s state=COMPLETED "
                                "stop=WORK_BUDGET passes=0 (its work budget ran out inside pass 1: 3621 of 3634 "
                                "unrouted) score=3.66"])
    assert haslamres.router_of(d, {})["router_stop"] == "WORK_BUDGET in pass 1"
    # an older joint log: the state from the line, the stop from the joint report, the passes unknown
    d = _log(tmp_path / "old", ["[haslam.joint 10:32:14] bridge: freerouting: rc=0 183.4s state=COMPLETED score=3.66",
                                json.dumps({"seed": 0, "iterations": [{"stops": {"autorouter": "WORK_BUDGET"}}]})])
    assert haslamres.router_of(d, {}) == dict(final_state="COMPLETED", router_stop="WORK_BUDGET",
                                              router_incomplete=None)


def test_an_adapter_run_keeps_its_router_report_and_no_log_gives_nothing(tmp_path):
    r = dict(adapter_meta=dict(router_report=dict(final_state="TIMED_OUT", autorouter_stop="TIMED_OUT",
                                                  board_statistics=dict(connections=dict(incomplete_count=7)))))
    assert haslamres.router_of(tmp_path, r) == dict(final_state="TIMED_OUT", router_stop="TIMED_OUT",
                                                    router_incomplete=7)
    assert haslamres.router_of(tmp_path / "none", {}) == dict(final_state=None, router_stop=None,
                                                              router_incomplete=None)
    assert haslamres.router_of(None, {})["final_state"] is None
