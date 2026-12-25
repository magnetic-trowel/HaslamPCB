# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.jitcache: copies of the same code share compiled kernels, and nothing else ever does."""
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

pytest.importorskip("numba")

from haslam import jitcache  # noqa: E402

SRC = str(Path(jitcache.__file__).resolve().parents[1])
CONST = "MU = 2.0\n"
HELP = """
    from haslam.jitcache import njit
    @njit
    def g(x):
        return x + 1
"""
KERN = """
    from haslam.jitcache import njit
    from kconst import MU
    from khelp import g
    @njit
    def f(x):
        return g(x) * MU
"""
PROBE = "import sys, kern; r = kern.f(eval(sys.argv[1])); print(r, sum(kern.f.stats.cache_hits.values()))"


def _tree(d, const=CONST, helper=HELP, kern=KERN):
    d.mkdir(parents=True)
    (d / "kconst.py").write_text(const)
    (d / "khelp.py").write_text(textwrap.dedent(helper))
    (d / "kern.py").write_text(textwrap.dedent(kern))
    return d


def _env(tree, cache, **kw):
    return dict(os.environ, NUMBA_CACHE_DIR=str(cache), PYTHONPATH=f"{SRC}{os.pathsep}{tree}", **kw)


def _run(tree, cache, arg="3.0", **kw):
    r = subprocess.run([sys.executable, "-c", PROBE, arg], capture_output=True, text=True, env=_env(tree, cache, **kw))
    assert r.returncode == 0, r.stderr
    value, hits = r.stdout.split()
    return float(value), int(hits)


def _files(cache):
    return sorted(p for p in cache.iterdir() if p.name.startswith("kern.f"))


def test_a_copy_of_the_code_loads_what_the_first_compiled(tmp_path):
    cache = tmp_path / "cache"
    assert _run(_tree(tmp_path / "a"), cache) == (8.0, 0)
    moved = _tree(tmp_path / "b", kern="\n\n    # a comment\n" + KERN)
    assert _run(moved, cache) == (8.0, 1)


@pytest.mark.parametrize("change, value", [
    (dict(kern=KERN.replace("* MU", "* MU * 10")), 80.0),
    (dict(const="MU = 5.0\n"), 20.0),                       # physics/_kernels.py reads haslam.materials this way
    (dict(helper=HELP.replace("x + 1", "x + 2")), 10.0),    # a called kernel is compiled into its caller
])
def test_changed_code_or_values_are_compiled_anew(tmp_path, change, value):
    cache = tmp_path / "cache"
    assert _run(_tree(tmp_path / "a"), cache) == (8.0, 0)
    assert _run(_tree(tmp_path / "b", **change), cache) == (value, 0)
    assert len(_files(cache)) == 2


def test_a_value_read_through_a_module_is_in_the_key(tmp_path):
    kern = KERN.replace("from kconst import MU", "import kconst").replace("* MU", "* kconst.MU")
    cache = tmp_path / "cache"
    assert _run(_tree(tmp_path / "a", kern=kern), cache) == (8.0, 0)
    assert _run(_tree(tmp_path / "b", kern=kern), cache) == (8.0, 1)
    assert _run(_tree(tmp_path / "c", kern=kern, const="MU = 5.0\n"), cache) == (20.0, 0)


def test_another_cpu_or_library_version_has_its_own_code(tmp_path, monkeypatch):
    t, cache = _tree(tmp_path / "a"), tmp_path / "cache"
    assert _run(t, cache) == (8.0, 0)
    assert _run(t, cache, NUMBA_CPU_NAME="generic", NUMBA_CPU_FEATURES="") == (8.0, 0)
    assert _run(t, cache) == (8.0, 1)

    def f(x):
        return x
    import llvmlite
    import numba
    here = jitcache.key_text(f, {}, "sig", "cpu")
    assert jitcache.key_text(f, {}, "sig", "cpu") == here
    assert jitcache.key_text(f, {}, "sig", "cpu2") != here
    for mod in (numba, llvmlite):
        with monkeypatch.context() as m:
            m.setattr(mod, "__version__", "0.0")
            assert jitcache.key_text(f, {}, "sig", "cpu") != here


def test_a_damaged_file_is_compiled_and_replaced(tmp_path):
    t, cache = _tree(tmp_path / "a"), tmp_path / "cache"
    _run(t, cache)
    (p,) = _files(cache)
    good = p.read_bytes()
    for bad in (b"", good[:20], good[: len(good) // 2], good[:-1] + bytes([good[-1] ^ 1]), b"x" * 5000):
        p.write_bytes(bad)
        assert _run(t, cache) == (8.0, 0)
        assert _run(t, cache) == (8.0, 1)


def test_a_file_under_another_key_is_not_used(tmp_path):
    a, b, cache = _tree(tmp_path / "a"), _tree(tmp_path / "b", const="MU = 5.0\n"), tmp_path / "cache"
    _run(a, cache)
    (pa,) = _files(cache)
    _run(b, cache)
    (pb,) = set(_files(cache)) - {pa}
    pb.write_bytes(pa.read_bytes())
    assert _run(b, cache) == (20.0, 0)


def test_concurrent_processes_with_different_argument_types(tmp_path):
    """numba's index gives two signatures compiled at once the same data file; here each has its own."""
    t, cache = _tree(tmp_path / "a"), tmp_path / "cache"
    args = {"3": 8.0, "3.0": 8.0, "3+0j": 8.0, "__import__('numpy').float32(3)": 8.0}
    probe = PROBE.replace("print(r,", "print(complex(r).real,")
    for _ in range(2):
        ps = [(v, subprocess.Popen([sys.executable, "-c", probe, a], stdout=subprocess.PIPE, text=True, env=_env(t, cache)))
              for a, v in args.items() for _ in range(2)]
        for v, p in ps:
            out = p.communicate()[0]
            assert p.returncode == 0 and float(out.split()[0]) == v
    assert int(out.split()[1]) == 1 and len(_files(cache)) == 4
    assert not list(cache.glob(".tmp-*"))


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes anywhere")
def test_a_read_only_folder_is_read_and_never_stops_a_run(tmp_path):
    t, cache = _tree(tmp_path / "a"), tmp_path / "cache"
    _run(t, cache)
    cache.chmod(0o555)
    try:
        assert _run(t, cache) == (8.0, 1)
        assert _run(t, cache, "3") == (8.0, 0)          # not stored: compiled, no error
    finally:
        cache.chmod(0o755)
    assert _run(t, tmp_path / "kfile" / "x") == (8.0, 0)
    (tmp_path / "plain").write_text("a file where the folder should be")
    assert _run(t, tmp_path / "plain") == (8.0, 0)


def test_unused_files_go_and_used_ones_stay(tmp_path, monkeypatch):
    monkeypatch.setenv("NUMBA_CACHE_DIR", str(tmp_path))
    old = time.time() - (jitcache.KEEP_DAYS + 1) * 86400
    paths = [str(tmp_path / f"{n}{jitcache.SUFFIX}") for n in ("unused", "used", "new")]
    for p in paths[:2]:
        jitcache._write(p, "k", b"code")
        os.utime(p, (old, old))
    foreign = tmp_path / "notes.txt"
    foreign.write_text("not ours")
    os.utime(foreign, (old, old))
    assert jitcache._read(paths[1], "k") == b"code"         # a hit renews it
    jitcache._write(paths[2], "k", b"code")
    assert os.path.exists(paths[0])                         # swept once today already
    os.unlink(tmp_path / ".swept")
    jitcache._write(paths[2], "k", b"code")
    assert [os.path.exists(p) for p in paths] == [False, True, True] and foreign.exists()


def test_a_value_without_a_stable_name_is_not_stored():
    class Thing:
        pass
    thing = Thing()

    def f():
        return thing
    with pytest.raises(jitcache.Unstable):
        jitcache.key_text(f, {}, "sig", "cpu")


def test_every_haslam_kernel_can_be_shared():
    """A kernel that reads something without a stable description would silently compile in every process."""
    from numba.core.dispatcher import Dispatcher

    import haslam.physics.jit as pj
    import haslam.route.critical_grid as cg
    from haslam.elastic import plan
    from haslam.elastic.grounds import plane
    from haslam.em import route, solve
    from haslam.place import _fastlegal, engine
    from haslam.stage import grid_csr
    n = 0
    for m in (pj.nb(), cg.kernels(), plan, plane, route, solve, _fastlegal, engine, grid_csr):
        ks = [v for v in vars(m).values() if isinstance(v, Dispatcher)]
        assert ks, m.__name__
        for k in ks:
            assert type(k._cache).__module__ == "haslam.jitcache"
            jitcache.key_text(k.py_func, k.targetoptions, "sig", "cpu")
        n += len(ks)
    assert n > 100
