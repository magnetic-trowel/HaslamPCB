# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamres.py: what a method or run records as its code, router and environment is checked, not only written down."""
import json
import os
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import haslamres as K  # noqa: E402


def _git(d, *a):
    return subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True, text=True).stdout.strip()


def _repo(d):
    d.mkdir(parents=True)
    _git(d, "init", "-q", "-b", "main")
    _git(d, "config", "user.email", "t@t"), _git(d, "config", "user.name", "t")
    (d / "f.py").write_text("x = 1\n")
    _git(d, "add", "f.py"), _git(d, "commit", "-qm", "one")
    return d


def test_a_moved_or_edited_frozen_checkout_fails_the_job(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "repo")
    one = _git(repo, "rev-parse", "HEAD")
    (repo / "f.py").write_text("x = 2\n"), _git(repo, "commit", "-qam", "two")
    monkeypatch.setattr(K, "STORE", tmp_path / "store")
    monkeypatch.setattr(K, "main_repo", lambda: str(repo))
    d = K.code_dir(one)
    d.parent.mkdir(parents=True)
    _git(repo, "worktree", "add", "-q", "--detach", str(d), one)
    (d.with_name(d.name + ".venv") / "bin").mkdir(parents=True)
    (d.with_name(d.name + ".venv") / "bin" / "haslambench").write_text("")

    def fresh():   # a new job process: nothing checked yet
        monkeypatch.setattr(K, "_FROZEN", set())
        return K._venv(one)
    (d / "untracked.log").write_text("a tool's output in its cwd\n")
    assert fresh()[0] == d
    (d / "f.py").write_text("x = 3\n")             # a debugging edit
    with pytest.raises(SystemExit, match=r"not .* as committed.*\nM f.py"):
        fresh()
    _git(d, "checkout", "-q", "-f", "--detach", "main")   # a stray checkout of another commit
    with pytest.raises(SystemExit, match="as committed: HEAD " + _git(repo, "rev-parse", "main")):
        fresh()
    _git(d, "checkout", "-q", "--detach", "-f", one)
    assert fresh()[0] == d


def _install(root, launcher="#!/bin/sh\necho Freerouting v2.5.0\n"):
    (root / "bin").mkdir(parents=True)
    (root / "lib" / "app").mkdir(parents=True)
    (root / "bin" / "freerouting").write_text(launcher)
    (root / "bin" / "freerouting").chmod(0o755)
    (root / "lib" / "app" / "freerouting.jar").write_bytes(b"jar")
    (root / "lib" / "app" / "freerouting.cfg").write_text("[JavaOptions]\n")
    (root / "VERSION").write_text("37b1a8b fork\n")
    return root / "bin" / "freerouting"


def _identity(b):
    K._INSTALLS.clear()
    return K.install_identity(b)


def test_install_identity_covers_launcher_jars_and_config(tmp_path):
    b = _install(tmp_path / "fr")
    base = _identity(b)
    assert base["source_commit"] == "37b1a8b"
    (b.parent.parent / "lib" / "aaa.jar").write_bytes(b"first jar alphabetically was all that was hashed")
    assert _identity(b)["sha256"] != base["sha256"]
    (b.parent.parent / "lib" / "aaa.jar").unlink()
    assert _identity(b) == base
    for f, text in ((b, "#!/bin/sh\nexec java -Xmx1g\n"), (b.parent.parent / "lib" / "app" / "freerouting.cfg", "[JavaOptions]\n-Xss1m\n")):
        old = f.read_text()
        f.write_text(text)
        assert _identity(b)["sha256"] != base["sha256"]
        f.write_text(old)
    os.symlink("freerouting.jar", b.parent.parent / "lib" / "app" / "link.jar")
    assert _identity(b)["sha256"] != base["sha256"]


def _method_add(monkeypatch, store, **kw):
    monkeypatch.setattr(K, "STORE", store)
    monkeypatch.setattr(K, "kicad_version", lambda: "10.0.7")
    monkeypatch.setattr(K, "resolve_code", lambda spec, allow_dirty=False: ("harness", dict(repo="r", commit="c" * 40)))
    a = dict(name="fr", description="", reference=False, adapter="freerouting", binary=None, command=None, kind="route",
             code=[], harness=None, param=[], timeout=900, kicad_threads=2, build=None, allow_dirty=False)
    K._INSTALLS.clear()
    return K.cmd_method_add(Namespace(**dict(a, **kw)))


def test_an_adapter_method_is_its_whole_install_and_its_copy_is_checked_before_a_run(tmp_path, monkeypatch):
    b = _install(tmp_path / "fr")
    one = _method_add(monkeypatch, tmp_path / "store", binary=str(b))
    (b.parent.parent / "lib" / "second.jar").write_bytes(b"x")
    two = _method_add(monkeypatch, tmp_path / "store", binary=str(b))
    assert one != two                                  # a second jar was "already registered" under the first id
    m = K.find_method(one)
    K._INSTALLS.clear()
    K.check_installs(m)
    Path(m["binary"]).write_text("#!/bin/sh\necho edited\n")   # the stored copy under bins/ changed
    K._INSTALLS.clear()
    with pytest.raises(SystemExit, match=f"{one}: .*bin/freerouting changed since it was registered"):
        K.check_installs(m)


def test_a_method_from_before_whole_installs_has_its_jar_checked(tmp_path):
    b = _install(tmp_path / "fr")
    jar = b.parent.parent / "lib" / "app" / "freerouting.jar"
    m = dict(id="old", name="fr", binary=str(b), recipe=dict(runner=dict(type="haslambench-adapter", binary_sha256=K.sha256_file(jar))))
    K.check_installs(m)
    jar.write_bytes(b"rebuilt")
    with pytest.raises(SystemExit, match="freerouting.jar changed"):
        K.check_installs(m)


def test_a_command_method_records_the_fork_build_it_names_and_a_rebuild_fails_until_registered_again(tmp_path, monkeypatch):
    home = tmp_path / "home"
    b = _install(home / "haslam-freerouting-fork-37b1a8b")
    monkeypatch.setattr(K, "HASLAM_HOME", home)
    cmd = "env HASLAM_FREEROUTING=$HOME/.cache/haslambench/haslam-freerouting-fork-37b1a8b/bin/freerouting {py:haslam} -m x"
    mid = _method_add(monkeypatch, tmp_path / "store", command=cmd)
    m = K.find_method(mid)
    assert m["installs"][str(b)]["source_commit"] == "37b1a8b"
    (b.parent.parent / "lib" / "app" / "freerouting.jar").write_bytes(b"same commit, built again")
    K._INSTALLS.clear()
    with pytest.raises(SystemExit, match="changed since it was registered"):
        K.check_installs(m)
    assert _method_add(monkeypatch, tmp_path / "store", command=cmd) == mid   # registering again records it, same id
    K._INSTALLS.clear()
    K.check_installs(K.find_method(mid))
    with pytest.raises(SystemExit, match="haslam-freerouting-fork-0123456/bin/freerouting: not installed"):
        _method_add(monkeypatch, tmp_path / "store", command=cmd.replace("37b1a8b", "0123456"))


def test_run_json_records_the_environment_the_job_gave_the_harness(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "STORE", tmp_path)
    monkeypatch.setenv("JAVA_TOOL_OPTIONS", "-Xmx99g")   # the daemon's, not what the job set
    env = {"JAVA_TOOL_OPTIONS": "-Xmx3g -XX:ActiveProcessorCount=2", "HASLAM_DRC_TIMEOUT": "900", "OMP_NUM_THREADS": "1",
           "PATH": "/bin", "HOME": "/home/x"}
    m = dict(id="m" * 12, name="m", slug="m", recipe=dict(runner=dict(type="command")), installs={"/fr": dict(sha256="s")})
    adir = tmp_path / "adir"
    adir.mkdir()
    name = K._write_run("b1", m, 0, "t" * 12, "h" * 40, dict(status="ok"), adir, None, dict(drc="d", physics="p"), [], {},
                        Namespace(repro=False, experiment="x"), None, env)
    r = json.loads((K.board_dir("b1") / "runs" / name / "run.json").read_text())
    assert r["java_tool_options"] == "-Xmx3g -XX:ActiveProcessorCount=2"
    assert r["env"] == {"HASLAM_DRC_TIMEOUT": "900", "JAVA_TOOL_OPTIONS": "-Xmx3g -XX:ActiveProcessorCount=2", "OMP_NUM_THREADS": "1"}
    assert r["installs"] == {"/fr": dict(sha256="s")}


def test_only_the_session_that_made_an_experiment_rewrites_it(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "STORE", tmp_path)
    monkeypatch.delenv("HASLAMQ_SESSION", raising=False)
    e = dict(name="x", session="session_A", tier="sprint")
    p = K.exp_dir("x") / "experiment.json"
    K.write_json(p, e)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "session_B")
    with pytest.raises(SystemExit, match="belongs to session session_A, not this one"):
        K.save_exp(Namespace(name="x"), dict(e, tier="canary"))
    assert K.load_exp("x")["tier"] == "sprint"
    K.save_exp(Namespace(name="x", override_session=True), dict(e, tier="canary"))
    assert K.load_exp("x")["tier"] == "canary"
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "session_A")
    K.save_exp(Namespace(name="x"), dict(e, tier="ladder"))
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")              # a person, or a timer
    K.save_exp(Namespace(name="x"), dict(e, tier="sprint"))
    assert K.load_exp("x")["tier"] == "sprint"


def test_on_remote_asks_origin_not_the_local_tracking_refs(tmp_path):
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    repo = _repo(tmp_path / "repo")
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "push", "-q", "origin", "main", "main:feature")
    (repo / "f.py").write_text("x = 2\n"), _git(repo, "commit", "-qam", "two")
    _git(repo, "push", "-q", "origin", "HEAD:feature")
    pushed, top = _git(repo, "rev-parse", "HEAD~1"), _git(repo, "rev-parse", "HEAD")
    K._REMOTE_TIPS.clear()
    assert K.on_remote(str(repo), pushed) and K.on_remote(str(repo), top)
    _git(origin, "update-ref", "-d", "refs/heads/feature")   # deleted on the remote; origin/feature is still here
    assert _git(repo, "branch", "-r", "--contains", top)
    K._REMOTE_TIPS.clear()
    assert K.on_remote(str(repo), pushed) and not K.on_remote(str(repo), top)
