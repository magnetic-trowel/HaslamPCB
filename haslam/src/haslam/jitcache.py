# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""numba.njit with one on-disk store of machine code, shared by every process and every copy of the code.

numba's own `cache=True` keeps a function's machine code in a folder named by its source file's path. The design
pipeline runs each layout from a frozen copy of the code and haslamq runs jobs from snapshots, so every such run
compiled all kernels again. `njit(**options)` here is `numba.njit(**options)` with another cache behind it:

- **Key = everything the machine code depends on**, not the path: the function's bytecode and constants, the values of
  the globals it reads, by name or through a module (numba freezes them into the code: `physics/_kernels.py` takes mu0 and c0 from
  `haslam.materials`), the same for every kernel it calls, the argument types, the njit options, the CPU (name and
  features), and the Python, numba, llvmlite and numpy versions. numba's key has neither the imported values nor the
  called kernels, which matters once copies of different code share a store.
- **One file per key, written to a temporary name and renamed.** numba numbers its files through an index that each
  process reads, changes and writes back: two processes compiling two signatures at once can both take number 1,
  after which one signature loads the other's code. Without an index, the worst a race does is compile twice.
- **A damaged, truncated or foreign file is a miss** (each file starts with the SHA-256 of its contents and holds its
  key): the kernel is compiled and the file replaced. A folder that cannot be written (read-only, full disk) is
  still read; compiled code is then not stored, and the run goes on.
- A key holding something without a stable value (an object printed with its address) is not stored.
- Files unused for `KEEP_DAYS` are deleted, at most one sweep a day (a hit renews the file's time).

Folder: `NUMBA_CACHE_DIR` when set, else `~/.cache/haslam/numba`. Like numba's cache the files are pickles with native
code: never point it at a folder that code you do not trust can write.
"""
from __future__ import annotations

import dis
import hashlib
import os
import pickle
import sys
import tempfile
import time
import types
import warnings

KEEP_DAYS = 30
SUFFIX = ".haslamjit"
_warned = set()


class Unstable(Exception):
    """A value that no two processes can be trusted to name alike."""


def base_dir():
    """The folder of the store."""
    return os.environ.get("NUMBA_CACHE_DIR") or os.path.join(os.path.expanduser("~"), ".cache", "haslam", "numba")


def _warn(what, msg):
    if what not in _warned:
        _warned.add(what)
        warnings.warn(f"haslam.jitcache: {msg}", RuntimeWarning, stacklevel=3)


def _code(c):
    """What a code object computes, without its file name and line numbers."""
    return ("code", c.co_name, c.co_argcount, c.co_posonlyargcount, c.co_kwonlyargcount, c.co_flags,
            c.co_code.hex(), getattr(c, "co_exceptiontable", b"").hex(), c.co_names, c.co_varnames, c.co_freevars,
            c.co_cellvars, tuple(_value(x, None) for x in c.co_consts))


def _reads(f):
    """{expression: value} of the globals f's code reads: names, and `module.name` for modules that are not libraries."""
    g, out, todo = f.__globals__, {}, [f.__code__]
    while todo:
        c = todo.pop()
        todo += [x for x in c.co_consts if isinstance(x, types.CodeType)]
        ops = [i for i in dis.get_instructions(c) if i.opname not in ("CACHE", "EXTENDED_ARG")]
        for i, after in zip(ops, ops[1:]):
            if i.opname not in ("LOAD_GLOBAL", "LOAD_NAME") or i.argval not in g:
                continue
            v = g[i.argval]
            if isinstance(v, types.ModuleType) and not _library(v.__name__):
                if after.opname not in ("LOAD_ATTR", "LOAD_METHOD") or not hasattr(v, after.argval):
                    raise Unstable(f"module {v.__name__}")
                out[f"{i.argval}.{after.argval}"] = getattr(v, after.argval)
            else:
                out[i.argval] = v
    return out


def _library(name):
    top = name.split(".")[0]
    return top in ("numpy", "numba") or top in sys.stdlib_module_names


def _value(v, seen):
    """A stable description of a value frozen into machine code (`seen`: the kernels already described)."""
    import numpy as np
    if v is None or v is Ellipsis or isinstance(v, (bool, int, float, complex, str, bytes)):
        return (type(v).__name__, repr(v))
    if isinstance(v, np.generic):
        return ("np", v.dtype.str, v.tobytes().hex())
    if isinstance(v, np.ndarray) and not v.dtype.hasobject:
        return ("array", v.dtype.str, v.shape, v.flags.c_contiguous, v.flags.f_contiguous,
                hashlib.sha256(v.tobytes()).hexdigest())
    if isinstance(v, tuple):
        return (type(v).__qualname__, getattr(v, "_fields", None), tuple(_value(x, seen) for x in v))
    if isinstance(v, frozenset):
        return ("frozenset", tuple(sorted(repr(_value(x, seen)) for x in v)))
    if isinstance(v, types.CodeType):
        return _code(v)
    if isinstance(v, types.ModuleType) and _library(v.__name__):
        return ("module", v.__name__)
    if hasattr(v, "py_func") and hasattr(v, "targetoptions"):      # a kernel this one calls
        return _function(v.py_func, v.targetoptions, seen)
    if _library(getattr(v, "__module__", None) or "") and hasattr(v, "__name__"):
        return ("library", v.__module__, getattr(v, "__qualname__", v.__name__))    # versions are in the key
    raise Unstable(f"{type(v).__module__}.{type(v).__qualname__}")


def _function(f, options, seen):
    where = (f.__module__, f.__qualname__)
    if f in seen:
        return ("seen", where, seen[f])
    seen[f] = len(seen)
    cells = [c.cell_contents for c in f.__closure__ or ()]
    return (where, _code(f.__code__), tuple(sorted((k, repr(v)) for k, v in options.items())),
            tuple((n, _value(v, seen)) for n, v in sorted(_reads(f).items(), key=lambda nv: nv[0])),
            tuple(_value(c, seen) for c in cells), _value(f.__defaults__, seen))


def _versions():
    import llvmlite
    import numba
    import numpy
    c = numba.config
    return (sys.implementation.cache_tag, getattr(sys, "abiflags", ""), numba.__version__, llvmlite.__version__,
            numpy.__version__, repr(c.OPT), repr(c.BOUNDSCHECK), repr(c.USING_SVML))


def key_text(f, options, sig, machine):
    """The key of kernel f compiled for argument types `sig` on `machine`; Unstable when it has no stable one."""
    text = repr(("haslam.jitcache 1", _versions(), machine, str(sig), _function(f, options, {})))
    if " at 0x" in text:
        raise Unstable("an object printed with its address")
    return text


def _path(f, key):
    name = "".join(c if c.isalnum() or c in "._" else "_" for c in f"{f.__module__.split('.')[-1]}.{f.__qualname__}")
    return os.path.join(base_dir(), f"{name[:80]}-{hashlib.sha256(key.encode()).hexdigest()[:40]}{SUFFIX}")


def _read(path, key):
    """The stored payload, or None (absent, unreadable, damaged, or another key's)."""
    try:
        with open(path, "rb") as fh:
            blob = fh.read()
    except OSError:
        return None
    if len(blob) < 32 or hashlib.sha256(blob[32:]).digest() != blob[:32]:
        return None
    k, payload = pickle.loads(blob[32:])
    if k != key:
        return None
    try:
        os.utime(path)                  # still in use: see _sweep
    except OSError:
        pass
    return payload


def _write(path, key, payload):
    body = pickle.dumps((key, payload), protocol=5)
    tmp = None
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=os.path.dirname(path))
        with os.fdopen(fd, "wb") as fh:
            fh.write(hashlib.sha256(body).digest() + body)
        os.replace(tmp, path)
    except OSError as e:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        _warn("write", f"cannot store compiled kernels in {os.path.dirname(path)} ({e}); every process compiles them")
        return
    _sweep(os.path.dirname(path))


def _sweep(folder):
    """Delete the store's files that nothing used for KEEP_DAYS, at most once a day."""
    mark, now = os.path.join(folder, ".swept"), time.time()
    try:
        if os.path.exists(mark) and now - os.path.getmtime(mark) < 86400:
            return
        with open(mark, "w"):
            pass
        for e in os.scandir(folder):
            if e.name.endswith(SUFFIX) or e.name.startswith(".tmp-"):
                try:
                    if now - e.stat().st_mtime > KEEP_DAYS * 86400:
                        os.unlink(e.path)
                except OSError:         # another process swept it
                    pass
    except OSError:
        pass


def _cache_class():
    from numba.core.caching import CompileResultCacheImpl, _Cache
    from numba.core.serialize import dumps

    class Impl(CompileResultCacheImpl):
        def __init__(self, f):          # numba's looks for a folder to write to; the store is ours
            self._lineno = f.__code__.co_firstlineno
            self._locator = types.SimpleNamespace(_py_file=f.__code__.co_filename)

    class Cache(_Cache):
        def __init__(self, f, options):
            self._f, self._options, self._impl, self._on = f, dict(options), Impl(f), True

        cache_path = property(lambda self: base_dir())

        def _key(self, sig, codegen):
            try:
                return key_text(self._f, self._options, sig, codegen.magic_tuple())
            except Unstable as e:
                _warn(self._f, f"{self._f.__module__}.{self._f.__qualname__} is compiled by every process: "
                               f"it depends on {e}")
                return None

        def load_overload(self, sig, target_context):
            if not self._on:
                return None
            target_context.refresh()
            key = self._key(sig, target_context.codegen())
            path = key and _path(self._f, key)
            payload = _read(path, key) if key else None
            return None if payload is None else self._impl.rebuild(target_context, pickle.loads(payload))

        def save_overload(self, sig, cres):
            if self._on and self._impl.check_cachable(cres):
                key = self._key(sig, cres.codegen)
                if key:
                    _write(_path(self._f, key), key, dumps(self._impl.reduce(cres)))

        def enable(self):
            self._on = True

        def disable(self):
            self._on = False

        def flush(self):                # Dispatcher.recompile(): code compiled anew has a new key or the same result
            pass

    return Cache


_CACHE = None


def njit(*args, **options):
    """numba.njit with the shared store: `@njit`, `@njit(parallel=True)` or `njit(f)`. A numba whose internals this
    module does not know gets numba's own cache."""
    if args:
        return njit(**options)(*args)

    def deco(f):
        global _CACHE
        import numba
        if _CACHE is None:
            try:
                _CACHE = _cache_class()
            except (ImportError, AttributeError) as e:
                _CACHE = False
                _warn("numba", f"numba {numba.__version__} has another cache interface ({e}); using numba's own cache")
        disp = numba.njit(**options)(f)
        if not hasattr(disp, "_cache"):       # NUMBA_DISABLE_JIT returns f itself; else an unknown numba
            return disp if disp is f else numba.njit(cache=True, **options)(f)
        if not _CACHE:
            disp.enable_caching()
        else:
            disp._cache = _CACHE(f, disp.targetoptions)
        return disp
    return deco
