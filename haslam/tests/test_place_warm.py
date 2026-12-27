# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Frozen builds share private placement kernels, never worker outputs."""
from pathlib import Path
from types import SimpleNamespace

import pytest
import numpy as np

from haslam.place import warm


def test_snapshot_keys_track_compiled_inputs_and_ignore_route_edits(tmp_path):
    import os
    root=tmp_path.resolve()
    src=root/"haslam/src/haslam"
    path=src/"place/engine.py"
    path.parent.mkdir(parents=True)
    for file in (path,src/"place/crossings.py",src/"budget.py",src/"__init__.py"):
        file.write_text("# kernel dependency")
    warm.stamp_snapshot(root)
    key=warm._sources(path)
    stamp=path.stat().st_mtime
    os.utime(path,(stamp+10,stamp+10))
    (src/"route.py").write_text("# independent")
    warm.stamp_snapshot(root)
    assert (warm._sources(path),path.stat().st_mtime)==(key,stamp)
    (src/"place/crossings.py").write_text("MAX_PINS = 30")
    assert warm._sources(path)!=key
    assert path.read_text()=="# kernel dependency"


def test_cache_is_private_reusable_and_copied(tmp_path, monkeypatch):
    pytest.importorskip("fcntl")
    import haslam.place

    private = tmp_path / "private"
    private.mkdir(mode=0o755)
    private.chmod(0o755)
    with pytest.raises(PermissionError):
        warm.prepare(private, tmp_path / "never")
    private.chmod(0o700)

    # The normal entry point runs in a separate Python process per freeze.
    # Emulate Numba's path-dependent locator without compiling in unit tests.
    calls = []
    monkeypatch.setenv("NUMBA_CACHE_DIR", "before")
    def run(path, key):
        def folder():
            return Path(warm.os.environ["NUMBA_CACHE_DIR"]) / ("place_" + path)
        class Locator:
            @property
            def cache_path(self):
                return folder()
        def exercise(engine):
            calls.append(path)
            folder().mkdir()
            for name in ("sample_uphill", "run_batch", "try_move"):
                for suffix in ("nbc", "nbi"):
                    (folder() / f"engine.{name}-1.{suffix}").write_text(key)
        stub = SimpleNamespace(HAVE_NUMBA=True, numba=SimpleNamespace(config=SimpleNamespace(DISABLE_JIT=False)),
                               run_batch=SimpleNamespace(_cache=Locator()))
        monkeypatch.setattr(haslam.place, "engine", stub, raising=False)
        monkeypatch.setattr(warm, "_key", lambda _: key)
        monkeypatch.setattr(warm, "_exercise", exercise)
        return warm.prepare(private, tmp_path / path)

    assert run("a", "v1") == "compiled"
    (tmp_path / "a/place_a/engine.run_batch-1.nbc").write_text("worker changed it")
    assert run("b", "v1") == "hit"
    assert (tmp_path / "b/place_b/engine.run_batch-1.nbc").read_text() == "v1"
    assert run("c", "v2") == "compiled"
    assert calls == ["a", "c"]


@ pytest.mark.parametrize("compiled", [False, True])
def test_expired_placement_skips_sampling_and_legality_quench(monkeypatch, compiled):
    from haslam.place import anneal, engine

    def unexpected(*args):
        pytest.fail("expired placement started a move")

    cls = engine.FastAnnealer if compiled else anneal.Annealer
    owner = engine if compiled else anneal
    monkeypatch.setattr(owner, "clock_now", lambda: float("inf"))
    monkeypatch.setattr(owner, "kept_room", lambda: -1.)
    monkeypatch.setattr(engine, "sample_uphill", unexpected)
    ann = SimpleNamespace(mov=[1], active=[1], fast=np.array([1]), total_leg=lambda: 1, leg_total=1,
                          report=lambda *args, **kw: ann.ended, lam0=1., propose=unexpected,
                          g=.1, P=SimpleNamespace(g=.1), lam1=2.)
    assert cls.run(ann, cpu_s=1., deadline=4.) == "budget"
    assert cls.quench(ann, 100)["stopped"] == "wall reservation"
