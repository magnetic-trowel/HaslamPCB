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
WAIT_LOOP = "sum(range(3 * 10**6))\nwhile True:\n    time.sleep(0.02)\n"


@pytest.fixture
def short_stall(monkeypatch):
    monkeypatch.setattr(proc, "STALL_S", 3.0, raising=False)
    monkeypatch.setattr(proc, "STALL_POLL_S", 0.2, raising=False)


@pytest.fixture
def waits_do_not_count(monkeypatch):
    """For a stand-in that must be found stalled on a busy test host, where its short sleeps end in waits for a CPU
    (test_waiting_for_a_cpu_counts_as_working tests that rule)."""
    monkeypatch.setattr(proc, "STALL_WAIT", float("inf"), raising=False)


@pytest.fixture
def kicad(tmp_path):
    """Python source that makes a process look like KiCad: KiCad's library mapped."""
    lib = tmp_path / "libkicommon.so.10"
    lib.write_bytes(b"\0" * 4096)
    return f"import mmap, time\n_f = open({str(lib)!r}, 'rb')\n_m = mmap.mmap(_f.fileno(), 0, prot=mmap.PROT_READ)\n"


def test_a_stalled_process_is_stopped(clock, short_stall, waits_do_not_count, kicad):
    with pytest.raises(proc.Stalled, match="stalled"):
        proc.run("t", [sys.executable, "-c", kicad + WAIT_LOOP], timeout=100, capture_output=True, stall=True)
    assert clock.events[-1]["name"] == "stall" and clock.events[-1]["what"] == "t"


def test_a_slow_process_that_works_is_not_stopped(clock, short_stall, kicad):
    """5 % of one CPU for three times the stall time, and input and output kept across the looks at it."""
    slow = ("import sys, time\nd = sys.stdin.read()\nend = time.monotonic() + 9\nwhile time.monotonic() < end:\n"
            "    c = time.process_time()\n    while time.process_time() - c < 0.025:\n        pass\n    time.sleep(0.475)\n"
            "print(d)\n")
    r = proc.run("t", [sys.executable, "-c", kicad + slow], input="done", text=True, capture_output=True, stall=True)
    assert r.returncode == 0 and r.stdout == "done\n"


def test_a_client_of_a_kicad_elsewhere_is_not_stopped(clock, short_stall, waits_do_not_count):
    """docker or ssh: the client used CPU to start, then sleeps while a KiCad it cannot show us works."""
    client = "import time\nsum(range(3 * 10**6))\nend = time.monotonic() + 9\nwhile time.monotonic() < end:\n    time.sleep(0.02)\nprint('ok')\n"
    r = proc.run("t", [sys.executable, "-c", client], text=True, capture_output=True, stall=True)
    assert r.stdout == "ok\n"


def test_waiting_for_a_cpu_counts_as_working(short_stall, monkeypatch):
    """A busy host gives a process at idle priority next to nothing, and it still wants to work."""
    monkeypatch.setattr(proc, "_runs_kicad", lambda pids: True)
    now, state = [0.0], [0.0, 0.0]
    monkeypatch.setattr(proc.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(proc, "_tree_state", lambda pid: (state[0], state[1], False, [pid]))

    def looks(share_waited, n=60):
        w, got = proc.StallWatch(1), []
        for _ in range(n):
            now[0] += 0.2
            state[1] += 0.2 * share_waited
            got.append(w.stalled())
        return any(got)
    assert not looks(0.9)
    assert looks(0.1)


def _watch(code, looks=5):
    """A process that runs `code`, and a StallWatch that has looked at it `looks` times."""
    p = subprocess.Popen([sys.executable, "-c", code])
    w = proc.StallWatch(p.pid)
    for _ in range(looks):
        time.sleep(0.2)
        w.stalled()
    return p, w


def test_a_stopped_process_is_not_stalled(short_stall, waits_do_not_count, kicad):
    """SIGSTOP (a suspended job): no progress, but not its own doing. It stalls only once it runs again."""
    p, w = _watch(kicad + WAIT_LOOP)
    try:
        p.send_signal(signal.SIGSTOP)
        for _ in range(30):                  # twice the stall time
            time.sleep(0.2)
            assert not w.stalled()
        p.send_signal(signal.SIGCONT)
        assert any(time.sleep(0.2) or w.stalled() for _ in range(100))
    finally:
        p.kill()
        p.wait()


def test_time_frozen_together_with_the_watcher_does_not_count(short_stall, waits_do_not_count, kicad):
    """A job queue freezes the whole job (cgroup.freeze): the watcher's next look comes late, and the process has
    done nothing meanwhile."""
    p, w = _watch(kicad + WAIT_LOOP)
    try:
        idle = w.idle
        time.sleep(2 * proc.STALL_S)         # nobody looks, as when both are frozen
        assert not w.stalled() and w.idle <= idle + proc.STALL_POLL_S
    finally:
        p.kill()
        p.wait()


def test_a_stall_kills_what_ignores_sigterm_and_holds_the_output(clock, short_stall, waits_do_not_count, kicad, tmp_path,
                                                                 monkeypatch):
    """The container starter ends on SIGTERM; a KiCad under it that does not kept the pipe open, and reading the
    rest of its output waited for ever."""
    monkeypatch.setattr(proc, "TERM_GRACE_S", 1.0)
    pid, code = tmp_path / "pid", tmp_path / "kicad.py"
    code.write_text(f"import os, signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\nopen({str(pid)!r}, 'w').write(str(os.getpid()))\n"
                    + kicad + WAIT_LOOP)
    try:
        with pytest.raises(proc.Stalled):
            proc.run("t", ["sh", "-c", f"{sys.executable} {code} & wait"], timeout=100, capture_output=True, stall=True)
        for _ in range(100):                 # an orphan: init reaps it
            try:
                with open(f"/proc/{pid.read_text()}/stat") as f:
                    if f.read().rsplit(")", 1)[1].split()[0] == "Z":
                        return
            except OSError:
                return
            time.sleep(0.1)
        raise AssertionError("still running")
    finally:
        try:
            os.kill(int(pid.read_text()), signal.SIGKILL)
        except (OSError, ValueError):
            pass


@pytest.mark.parametrize("text", [dict(text=True, errors="replace"), dict(encoding="utf-8"), {}])
def test_output_of_a_timed_out_run_is_as_asked_when_a_process_outside_the_group_holds_the_pipe(clock, monkeypatch, text):
    """communicate() that runs out of time gives bytes in text mode too, and None for nothing: freerouting.run then
    failed on its log and lost a finished session file."""
    monkeypatch.setattr(proc, "TERM_GRACE_S", 0.5)
    code = ("import subprocess, sys, time\nsubprocess.Popen(['sleep', '20'], start_new_session=True)\n"
            "sys.stdout.buffer.write(b'caf\\xc3\\xa9\\n')\nsys.stdout.flush()\ntime.sleep(60)\n")
    with pytest.raises(subprocess.TimeoutExpired) as e:
        proc.run("t", [sys.executable, "-c", code], timeout=5, capture_output=True, **text)
    want = ("caf\u00e9\n", "") if text else (b"caf\xc3\xa9\n", b"")
    assert (e.value.output, e.value.stderr) == want


@pytest.mark.parametrize("worker", ["1", "0"])
def test_a_stalled_kicad_request_names_its_board_and_operation(clock, short_stall, waits_do_not_count, kicad,
                                                               monkeypatch, tmp_path, worker):
    """The pcbnew helper hung for ever on a zone fill when no deadline was set."""
    from haslam.board import pcbnew_io
    fake = tmp_path / "bridge.py"
    fake.write_text("import os, sys\n"
                    "if sys.argv[1] == 'worker':\n"
                    "    print('{\"haslam_worker\": \"ready\"}', flush=True)\n"
                    "    sys.stdin.readline()\n"
                    "    if os.fork():\n"
                    "        os.wait()\n" + kicad + WAIT_LOOP)
    monkeypatch.setenv("HASLAM_PCBNEW_WORKER", worker)
    monkeypatch.setenv("HASLAM_KICAD_PYTHON", sys.executable)
    monkeypatch.setattr(pcbnew_io, "bridge_script", lambda: str(fake))
    monkeypatch.setattr(pcbnew_io, "kicad_python", lambda: (sys.executable,))
    with pytest.raises(pcbnew_io.PcbnewError, match=r"zone-fills on /some/board\.kicad_pcb stalled"):
        pcbnew_io._run("zone-fills", lambda out: ["/some/board.kicad_pcb", out], 60)
    assert not [w for w in pcbnew_io._ALL if w.key[1] == str(fake)]


# --- a stall is an unknown result, never a zero
def _stalled_drc(monkeypatch, n):
    """route.drc on a board whose DRC lists `n` open connections and whose copper items stall."""
    from haslam.board import pcbnew_io
    from haslam.route import drc

    def stall(*a, **k):
        raise pcbnew_io.PcbnewStalled("pcbnew copper-items on b stalled")
    monkeypatch.setattr(drc.budget, "work_mode", lambda: True)
    monkeypatch.setattr(pcbnew_io, "copper_items", stall)
    monkeypatch.setattr(drc, "canonical_copper_order", lambda *a, **k: {})
    monkeypatch.setattr(drc, "_judged_copy", lambda b: (b, {}))
    monkeypatch.setattr(drc, "_run", lambda *a: dict(violations=[], unconnected_items=[dict(items=[])] * n))
    monkeypatch.setattr(drc, "uncapped_unconnected", lambda *a: pytest.fail("a second stall"))
    return drc


def test_a_stalled_count_past_the_cap_is_an_error(monkeypatch, tmp_path):
    b = tmp_path / "b.kicad_pcb"
    b.write_text("(kicad_pcb)")
    drc = _stalled_drc(monkeypatch, 499)
    with pytest.raises(drc.DrcStalled, match="copper-items"):
        drc.run(b, tmp_path / "d.json")
    assert len(_stalled_drc(monkeypatch, 3).run(b, tmp_path / "d.json")["unconnected_items"]) == 3   # below it KiCad's count stands


def test_a_stalled_input_check_is_unknown_and_not_repeated(clock, monkeypatch, tmp_path):
    from haslam.route import drc, repair
    b, runs = tmp_path / "b.kicad_pcb", []
    b.write_text("(kicad_pcb)")

    def run(*a, **k):
        runs.append(1)
        raise drc.DrcStalled("stalled")
    monkeypatch.setattr(drc, "run", run)
    monkeypatch.setattr(drc, "stage_board", lambda s, i, d: s)
    assert repair.input_errors(b, tmp_path, None) is None and repair.input_errors(b, tmp_path, None) is None
    assert len(runs) == 1 and clock.events[-1]["name"] == "input_errors_unknown"
    more, ref = dict(errors=2, by_type=dict(clearance=2)), dict(errors=1, by_type=dict(clearance=1))
    assert not repair.errors_no_worse(more, ref, None)


def test_an_unchecked_joint_board_never_beats_a_checked_one(monkeypatch, tmp_path):
    """A legal board ranks before an illegal one, and a card of a DRC that did not run had 0 placement errors: it replaced a
    checked board that had some."""
    from types import SimpleNamespace
    from haslam.joint import stages
    from haslam.joint.scorecard import Scorecard, accept
    from haslam.route import drc

    def run(*a, **k):
        raise drc.DrcStalled("stalled")
    monkeypatch.setattr(drc, "run", run)
    monkeypatch.setattr(drc, "stage_board", lambda s, i, d: s)
    cls = next(c for c in vars(stages).values() if isinstance(c, type) and "evaluate" in vars(c))
    st = cls.__new__(cls)
    st.__dict__.update(wd=tmp_path, input=None, opts={}, log=lambda *a: None, brief={}, brief_error=None, terms=None,
                       _load=lambda b: None)
    lay = SimpleNamespace(board=tmp_path / "b", stage={}, status={}, info={}, poses={})
    card, fb = st.evaluate(lay, 1)
    assert fb["drc"] is None and card.to_dict()["placement_errors"] is None
    keep, why = accept(Scorecard(placement_errors=3, unconnected=9, errors=9), card)
    assert not keep and why.endswith(" -> not checked") and "1000000" not in why
