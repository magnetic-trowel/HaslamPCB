# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prime the placement kernels once, outside individual restart deadlines.

Numba's normal cache location includes the absolute source path. Every frozen
layout has a different path. Publish only the placement kernels from a private
scratch compilation and copy them into each worker tree's own locator.
"""
from pathlib import Path
import hashlib
import json
import os
import shutil
import sys
import tempfile


def _exercise(engine):
    """Compile the sampled, batched and Python-proposed move signatures."""
    import numpy as np
    from shapely.geometry import box
    from haslam.board.model import Board, Footprint, Net, Pad, Rules, Stackup
    from .problem import Problem
    from .state import State

    parts = []
    net = Net(name="signal")
    for ref, x in (("R1", 3.), ("R2", 6.), ("R3", 9.)):
        pad = Pad(number="1", net=net.name, kind="smd", shape="rect", size=(.5, .5),
                  lx=0., ly=0., lrot=0., x=x, y=5., layers=["F.Cu"])
        parts.append(Footprint(ref=ref, value="10k", lib_id="R", uuid=ref, x=x, y=5., rot=0.,
                               side="F", locked=False, attrs=["smd"], fields={}, pads=[pad],
                               courtyard=[box(-.5, -.5, .5, .5)]))
        net.pads.append((ref, "1"))
    stack = Stackup(copper=["F.Cu", "B.Cu"], cu_thickness=[.035, .035], gaps=[1.53], er=[4.5], thickness=1.6)
    board = Board(path="warm.kicad_pcb", version=20250114, footprints=parts, nets={net.name: net},
                  outline=[box(0., 0., 12., 10.)], stackup=stack, rules=Rules(clearance=.15, track_min=.15))
    problem = Problem.build(board)
    a = engine.FastAnnealer(problem, State(problem), terms=None, seed=0)
    args = (a.E, a.fast, a.swap_ptr, a.swap_ids)
    engine.sample_uphill(*args, 1, a.lam0, 2, np.zeros(1))
    engine.run_batch(*args, 1, .1, a.lam0, 2, np.zeros(6, np.int64))
    i = int(a.fast[0])
    a._try_python([i], [(a.X[i], a.Y[i], a.K[i])], .1, a.lam0, "shift")


def _sources(path):
    # Only engine.* binaries are copied. Their compiled helpers and
    # constants live in place/ (including crossings.MAX_PINS). Routing
    # changes invalidate the actual solve, not this machine code.
    root = path.parents[1]
    key = hashlib.sha256()
    for src in sorted((root / "place").rglob("*.py")) + [root / "budget.py", root / "__init__.py"]:
        key.update(src.relative_to(root).as_posix().encode())
        key.update(hashlib.sha256(src.read_bytes()).digest())
    return key.digest()


def stamp_snapshot(root):
    """Numba compares source mtime even across byte-identical Git archives.
    Stamp only a freshly copied kernel file, before the first import."""
    path = root / "haslam/src/haslam/place/engine.py"
    if path.resolve()!=path or path.stat().st_nlink!=1:
        raise ValueError("expected an independent frozen engine")
    # Exact integer seconds are representable across archive filesystems.
    # The private shared cache also checks the full digest and toolchain.
    stamp = 946684800 + int.from_bytes(_sources(path)[:4],"big") % 800000000
    os.utime(path,(stamp,stamp))


def _key(engine):
    import llvmlite
    import llvmlite.binding as llvm
    import numpy as np
    import numba
    path = Path(engine.__file__)
    env = {k: v for k, v in os.environ.items() if k.startswith("NUMBA_") and k != "NUMBA_CACHE_DIR"}
    identity = [sys.version, sys.platform, np.__version__, numba.__version__, llvmlite.__version__,
                llvm.get_host_cpu_name(), llvm.get_host_cpu_features().flatten(), env, path.stat().st_mtime]
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode())
    key.update(_sources(path))
    return key.hexdigest()


def prepare(shared, local):
    """Only this user's private cache may supply executable Numba files."""
    import fcntl
    shared.mkdir(parents=True, exist_ok=True, mode=0o700)
    if shared.is_symlink() or shared.stat().st_uid != os.getuid() or shared.stat().st_mode & 0o077:
        raise PermissionError("placement cache must be private to the current user")
    with tempfile.TemporaryDirectory(dir=shared) as scratch:
        os.environ["NUMBA_CACHE_DIR"] = scratch
        from . import engine
        if not engine.HAVE_NUMBA or engine.numba.config.DISABLE_JIT:
            return "disabled"
        source = Path(engine.run_batch._cache.cache_path)
        if source.parent.resolve() != Path(scratch).resolve():
            raise RuntimeError("unsupported Numba cache locator")
        key = _key(engine)
        bucket = shared / key
        with (shared / (key + ".lock")).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            hit = bucket.is_dir()
            if not hit:
                _exercise(engine)
                if not all(any(source.glob(f"engine.{name}-*.nbc"))
                           for name in ("sample_uphill", "run_batch", "try_move")):
                    raise RuntimeError("incomplete placement kernel cache")
                source.rename(bucket)
            target = local / source.name
            target.mkdir(parents=True, exist_ok=True)
            for entry in bucket.glob("engine.*.nb[ci]"):
                with tempfile.NamedTemporaryFile(dir=target, delete=False) as f:
                    with entry.open("rb") as src:
                        shutil.copyfileobj(src, f)
                os.replace(f.name, target / entry.name)
            return "hit" if hit else "compiled"


if __name__ == "__main__":
    if sys.argv[1]=="--stamp-snapshot":
        stamp_snapshot(Path(sys.argv[2]))
    else:
        print(prepare(Path(sys.argv[1]), Path(sys.argv[2])))
