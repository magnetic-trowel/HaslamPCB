# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.proc: one wall deadline through every layer, group kills, the ledger, atomic results."""
import os
import signal
import subprocess
import sys
import time

import pytest

from haslam import budget, proc


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.delenv("HASLAM_DEADLINE", raising=False)
    c = budget.set_mode("time")
    yield c
    budget.set_mode("time")


def test_a_timeout_kills_the_whole_group(clock, tmp_path):
    """subprocess.run's timeout killed only the direct child (KiCad's container starter); KiCad ran on."""
    pid = tmp_path / "pid"
    with pytest.raises(subprocess.TimeoutExpired):
        proc.run("t", ["sh", "-c", f"sleep 30 & echo $! > {pid}; wait"], timeout=0.5)
    time.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)
    assert clock.events[-1]["name"] == "timeout" and clock.events[-1]["what"] == "t"


def test_the_child_inherits_an_earlier_deadline(clock, monkeypatch):
    monkeypatch.setenv("HASLAM_DEADLINE", f"{time.time() + 100:.3f}")
    budget.set_mode("time")
    r = proc.run("t", ["sh", "-c", "echo $HASLAM_DEADLINE"], capture_output=True, text=True, timeout=1000)
    left = float(r.stdout) - time.time()
    assert 85 < left < 100            # the parent's deadline less its margin, not 1000 s
    r = proc.run("t", ["sh", "-c", "echo $HASLAM_DEADLINE"], capture_output=True, text=True, timeout=10)
    assert float(r.stdout) - time.time() < 10


def test_the_ceiling_leaves_time_to_finish_before_a_parents_deadline(monkeypatch):
    monkeypatch.setenv("HASLAM_DEADLINE", f"{time.time() + 100:.3f}")
    budget.set_mode("work")
    try:
        budget.set_ceiling(1000.0)        # 4x would be 4000 s: the parent's 100 s wins
        assert budget.clock().ceiling == pytest.approx(80.0, abs=1.0)
        assert budget.wall_left() == pytest.approx(100.0, abs=1.0)
        assert budget.wall_timeout(5000.0) == pytest.approx(100.0, abs=1.0)   # work mode: the deadline only
    finally:
        budget.set_mode("time")


def test_without_a_deadline_the_run_has_its_own(clock):
    budget.set_ceiling(100.0)
    assert budget.clock().ceiling == budget.CEILING_FACTOR * 100.0
    assert budget.wall_left() == pytest.approx(budget.HARD_FACTOR * 100.0, abs=1.0)
    assert budget.wall_timeout(30.0) == 30.0          # time mode: the caller's seconds, within the deadline


def test_the_ledger_books_a_tool_and_its_childrens_cpu(clock):
    proc.run("busy", ["python3", "-c", "sum(range(3 * 10**7))"])
    row = clock.ledger_rows()["busy"]
    assert row["n"] == 1 and row["child_cpu"] > 0.1 and row["wall"] >= row["child_cpu"] * 0.5


def test_publish_replaces_atomically(tmp_path):
    a, dst = tmp_path / "a", tmp_path / "out"
    a.write_text("new")
    dst.write_text("old")
    proc.publish(a, dst)
    assert dst.read_text() == "new"
    assert not list(tmp_path.glob("out.part-*"))


def test_a_child_started_under_a_keep_ends_before_the_kept_wall(monkeypatch):
    import subprocess
    import time as _t
    from haslam import budget
    monkeypatch.delenv("HASLAM_DEADLINE", raising=False)
    try:
        budget.set_mode("work", rates={"poll": 0.0})
        budget.set_ceiling(10.0)                        # 40 s of wall room
        t0 = _t.monotonic()
        with budget.keep_wall(lambda: 39.0):            # 1 s for the child
            with pytest.raises(subprocess.TimeoutExpired):
                proc.run("t", ["sleep", "30"])
        assert _t.monotonic() - t0 < 15
    finally:
        budget.set_mode("time")


# ----------------------------------------------------------------------------- stalls
# what KiCad's zone filler does when two zones wait for each other: some work, then short sleeps for ever
WAIT_LOOP = "import time\nsum(range(3 * 10**6))\nwhile True:\n    time.sleep(0.02)\n"


@pytest.fixture
def short_stall(monkeypatch):
    monkeypatch.setattr(proc, "STALL_S", 3.0, raising=False)
    monkeypatch.setattr(proc, "STALL_POLL_S", 0.2, raising=False)


def test_a_stalled_process_is_stopped(clock, short_stall):
    t = time.monotonic()
    with pytest.raises(proc.Stalled, match="stalled"):
        proc.run("t", [sys.executable, "-c", WAIT_LOOP], timeout=60, capture_output=True, stall=True)
    assert time.monotonic() - t < 30
    assert clock.events[-1]["name"] == "stall" and clock.events[-1]["what"] == "t"


def test_a_slow_process_that_works_is_not_stopped(clock, short_stall):
    """5 % of one CPU for three times the stall time, and input and output kept across the looks at it."""
    slow = ("import sys, time\nd = sys.stdin.read()\nend = time.monotonic() + 9\nwhile time.monotonic() < end:\n"
            "    c = time.process_time()\n    while time.process_time() - c < 0.025:\n        pass\n    time.sleep(0.475)\n"
            "print(d)\n")
    r = proc.run("t", [sys.executable, "-c", slow], input="done", text=True, capture_output=True, stall=True)
    assert r.returncode == 0 and r.stdout == "done\n"


def _watch(argv, looks, pause=0.2):
    """[stalled()] over `looks` looks at a process, and the process (still running)."""
    p = subprocess.Popen(argv)
    w = proc.StallWatch(p.pid)
    got = []
    for _ in range(looks):
        time.sleep(pause)
        got.append(w.stalled())
    return got, p, w


def test_a_stopped_process_is_not_stalled(short_stall):
    """SIGSTOP (a suspended job): no progress, but not its own doing. It stalls only once it runs again."""
    _, p, w = _watch([sys.executable, "-c", WAIT_LOOP], 5)
    try:
        p.send_signal(signal.SIGSTOP)
        for _ in range(30):                  # twice the stall time
            time.sleep(0.2)
            assert not w.stalled()
        p.send_signal(signal.SIGCONT)
        assert any(time.sleep(0.2) or w.stalled() for _ in range(40))
    finally:
        p.kill()
        p.wait()


def test_time_frozen_together_with_the_watcher_does_not_count(short_stall):
    """A job queue freezes the whole job (cgroup.freeze): the watcher's next look comes late, and the process has
    done nothing meanwhile."""
    _, p, w = _watch([sys.executable, "-c", WAIT_LOOP], 5)
    try:
        time.sleep(2 * proc.STALL_S)         # nobody looks, as when both are frozen
        assert not w.stalled() and w.idle < proc.STALL_S / 2
    finally:
        p.kill()
        p.wait()


def test_a_process_that_was_never_seen_working_is_not_stalled(short_stall):
    """A process tree this process cannot see into looks idle from the start."""
    got, p, _ = _watch(["sleep", "30"], 20)
    p.kill()
    p.wait()
    assert not any(got)


@pytest.mark.parametrize("worker", ["1", "0"])
def test_a_stalled_kicad_request_names_its_board_and_operation(clock, short_stall, monkeypatch, tmp_path, worker):
    """The pcbnew helper hung for ever on a zone fill when no deadline was set."""
    from haslam.board import pcbnew_io
    fake = tmp_path / "bridge.py"
    fake.write_text("import os, sys\n"
                    "if sys.argv[1] == 'worker':\n"
                    "    print('{\"haslam_worker\": \"ready\"}', flush=True)\n"
                    "    sys.stdin.readline()\n"
                    "    if os.fork():\n"
                    "        os.wait()\n" + WAIT_LOOP)
    monkeypatch.setenv("HASLAM_PCBNEW_WORKER", worker)
    monkeypatch.setenv("HASLAM_KICAD_PYTHON", sys.executable)
    monkeypatch.setattr(pcbnew_io, "bridge_script", lambda: str(fake))
    monkeypatch.setattr(pcbnew_io, "kicad_python", lambda: (sys.executable,))
    with pytest.raises(pcbnew_io.PcbnewError, match=r"zone-fills on /some/board\.kicad_pcb stalled"):
        pcbnew_io._run("zone-fills", lambda out: ["/some/board.kicad_pcb", out], 60)
    assert not [w for w in pcbnew_io._ALL if w.key[1] == str(fake)]
