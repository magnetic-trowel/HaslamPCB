# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Git snapshots: a job runs a frozen copy of the submitter's tree in its own worktree."""
import os
import queue
import shutil
import sqlite3
import subprocess
import threading
import time
from contextlib import closing
from urllib.parse import quote
from .store import DB, legacy_srcdir, srcdir


GIT_TIMEOUT_S = 600   # longer is stuck (a hung mount): the command fails rather than hold its caller (a staging slot) for good


def _git(root, args, env):
    try:
        return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, env=env, timeout=GIT_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"git timed out after {GIT_TIMEOUT_S:g}s in {root}") from None


def git(root, *args, env=None):
    """git in root, running nothing the repository configures: no hooks, no fsmonitor, no filter drivers (smudge, clean,
    process: e.g. git-lfs). The daemon checks snapshots out, and a post-checkout hook or smudge filter of the submitter's
    repo ran inside it, outside every job limit. Without filters a snapshot stores the working tree's bytes and checks
    them out unchanged (a file kept as an LFS pointer in HEAD is stored in full: correct, but bigger)."""
    drivers = {k[7:].rpartition(".")[0] for k in _git(root, ["config", "--name-only", "--get-regexp", r"^filter\."], env).stdout.splitlines()}
    off = ["core.hooksPath=/dev/null", "core.fsmonitor=false"] + [f"filter.{d}.{k}=" for d in drivers for k in ("smudge", "clean", "process")] \
        + [f"filter.{d}.required=false" for d in drivers]
    r = _git(root, [x for o in off for x in ("-c", o)] + list(args), env)
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or "git failed")
    return r.stdout.strip()


# Snapshot commits are local refs (refs/haslamq/*) that are never pushed. They carry a fixed identity so a snapshot never
# depends on the user's git identity: with none configured (or user.useConfigOnly), `git commit-tree` failed and every
# job silently ran on the live directory.
SNAP_IDENT = {"GIT_AUTHOR_NAME": "haslamq", "GIT_AUTHOR_EMAIL": "haslamq@localhost",
              "GIT_COMMITTER_NAME": "haslamq", "GIT_COMMITTER_EMAIL": "haslamq@localhost"}


def snapshot_or_why(cwd):
    """(snapshot, None), or (None, why the job would run on the live directory)."""
    try:
        root = git(cwd, "rev-parse", "--show-toplevel")
    except (RuntimeError, OSError):
        return None, "not in a git repository"
    try:
        head = git(root, "rev-parse", "HEAD")
        branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
        idx = os.path.join(git(root, "rev-parse", "--absolute-git-dir"), f"haslamq-index-{os.getpid()}")
        env = dict(os.environ, GIT_INDEX_FILE=idx)
        try:
            git(root, "read-tree", "HEAD", env=env)
            git(root, "add", "-A", env=env)
            tree = git(root, "write-tree", env=env)
        finally:
            if os.path.exists(idx):
                os.unlink(idx)
        sha = git(root, "commit-tree", tree, "-p", head, "-m", "haslamq snapshot", env=dict(os.environ, **SNAP_IDENT))
        git(root, "update-ref", f"refs/haslamq/{sha}", sha)  # keeps it from being gc'd
        return dict(root=root, branch=branch, sha=sha, rel=os.path.relpath(os.path.realpath(cwd), os.path.realpath(root))), None
    except (RuntimeError, OSError) as e:
        return None, f"git snapshot of {root} failed: {str(e).splitlines()[-1] if str(e) else type(e).__name__}"


def git_snapshot(cwd):
    """Freeze the working tree (tracked + untracked, not ignored) as a commit; None outside a git repo or on failure."""
    return snapshot_or_why(cwd)[0]


_pending = {}            # worktree path -> threading.Event, set once a background removal of it is done
_lock = threading.Lock()
_work = queue.Queue()
_thread = None
_pruned = [0.0]


def _quiet(root, *args):
    try:
        git(root, *args)
    except (RuntimeError, OSError):
        pass


def _remove(root, src):
    _quiet(root, "worktree", "remove", "--force", src)
    if os.path.lexists(src):         # no longer (or never) a registered worktree: just delete the files
        shutil.rmtree(src, ignore_errors=True)
    if time.time() - _pruned[0] > 3600:   # stale entries of worktrees deleted by other means; hourly is plenty
        _pruned[0] = time.time()
        _quiet(root, "worktree", "prune")


def _unref(root, sha):
    """Delete a snapshot's ref once no queued or running job uses it: a snapshot holds every untracked file (a .env too),
    and the ref kept it for good. git collects it once unreferenced (gc.pruneExpire, two weeks); a retry snapshots anew."""
    try:
        with closing(sqlite3.connect(f"file:{quote(DB)}?mode=ro", uri=True, timeout=30)) as c:
            if c.execute("SELECT 1 FROM jobs WHERE sha=? AND state IN ('queued','running')", (sha,)).fetchone():
                return
    except sqlite3.Error:
        return
    _quiet(root, "update-ref", "-d", f"refs/haslamq/{sha}")


def _worker():
    while True:
        root, src, sha = _work.get()
        try:
            _remove(root, src)
            _unref(root, sha)
        finally:
            with _lock:
                ev = _pending.pop(src, None)
            if ev:
                ev.set()


def drop_worktree(j, wait=True):
    """Remove a job's snapshot worktree, and its snapshot's ref once unused. wait=False queues it for a background
    thread: the daemon's tick must not wait for it. Deleting a source tree on a network home took 20-40 s a job, and
    the daemon then started jobs once every 20-40 s. With wait=True (a start reusing the path, `haslamq cancel`), a queued removal of the same path
    finishes first."""
    global _thread
    if not (j["sha"] and j["root"]):
        return
    old = legacy_srcdir(j["id"])
    if os.path.lexists(old):          # checked out by a daemon from before srcdir: removed with the new one
        _remove(j["root"], old)
    src = srcdir(j["id"])
    if wait:
        with _lock:
            ev = _pending.get(src)
        if ev:
            ev.wait()
        _remove(j["root"], src)
        _unref(j["root"], j["sha"])
        return
    with _lock:
        if src in _pending:
            return
        _pending[src] = threading.Event()
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_worker, name="haslamq-worktrees", daemon=True)
            _thread.start()
    _work.put((j["root"], src, j["sha"]))


def ref(j):
    return f"{os.path.basename(j['root'])}@{j['branch']}:{j['sha'][:7]}" if j["sha"] else "live"
