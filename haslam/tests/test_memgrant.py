# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.memgrant against a stand-in for the queue (a thread answering reply.json as haslamq's daemon does)."""
import json
import threading
import time

from haslam import memgrant


def _queue(d, answer, stop):
    """Answer each request in d with answer(request) every 0.05 s until stop is set."""
    while not stop.is_set():
        try:
            r = json.loads((d / "request.json").read_text())
        except (OSError, ValueError):
            r = None
        if r:
            (d / "reply.json").write_text(json.dumps(dict(id=r["id"], t=time.time(), **answer(r))))
        time.sleep(0.05)


def _with_queue(tmp_path, monkeypatch, answer):
    monkeypatch.setenv("HASLAMQ_MEMORY", str(tmp_path))
    monkeypatch.setenv("HASLAMQ_TICK_S", "0.1")
    stop = threading.Event()
    t = threading.Thread(target=_queue, args=(tmp_path, answer, stop), daemon=True)
    t.start()
    return stop


def test_outside_a_queue_nothing_is_asked(monkeypatch):
    monkeypatch.delenv("HASLAMQ_MEMORY", raising=False)
    assert not memgrant.active() and memgrant.request(1 << 30) is None


def test_a_request_waits_while_pending_and_returns_the_grant(tmp_path, monkeypatch):
    calls = []

    def answer(r):
        calls.append(r)
        return dict(state="pending") if len(calls) < 5 else dict(state="granted", granted_mb=r["need_mb"] + 100)
    stop = _with_queue(tmp_path, monkeypatch, answer)
    try:
        a = memgrant.request(2 << 30, "test")
    finally:
        stop.set()
    assert a == dict(granted=True, granted_bytes=(2048 + 100) * 2**20) and len(calls) >= 5
    assert calls[0]["need_mb"] == 2048 and calls[0]["what"] == "test"
    memgrant.release()
    assert not (tmp_path / "request.json").exists()


def test_never_returns_the_ceiling(tmp_path, monkeypatch):
    stop = _with_queue(tmp_path, monkeypatch, lambda r: dict(state="never", ceiling_mb=512))
    try:
        assert memgrant.request(8 << 30) == dict(granted=False, ceiling_bytes=512 * 2**20)
    finally:
        stop.set()


def test_a_queue_that_does_not_answer_is_planned_without(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAMQ_MEMORY", str(tmp_path))
    monkeypatch.setenv("HASLAMQ_TICK_S", "0.02")          # STALE_TICKS ticks: 0.2 s
    assert memgrant.request(1 << 30) is None and not (tmp_path / "request.json").exists()
