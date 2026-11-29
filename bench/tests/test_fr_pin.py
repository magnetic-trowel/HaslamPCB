# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslambench's Freerouting is named (HASLAM_FREEROUTING or the bridge's pin), never the newest install."""
import hashlib
import re
from pathlib import Path

import pytest

from haslambench import tools


def _bundle(home, name, jar=b"jar"):
    b = home / name / "bin" / "freerouting"
    b.parent.mkdir(parents=True)
    b.write_text("#!/bin/sh\n")
    (home / name / "lib").mkdir()
    (home / name / "lib" / "freerouting.jar").write_bytes(jar)
    return b


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "HASLAM_HOME", tmp_path)
    monkeypatch.delenv("HASLAM_FREEROUTING", raising=False)
    tools.freerouting_cmd.cache_clear()
    yield tmp_path
    tools.freerouting_cmd.cache_clear()


def test_two_installs_without_a_pin_raise(home):
    _bundle(home, "freerouting-2.5.0-linux-x64")
    _bundle(home, "freerouting-2.6.0-RC10-20261106-linux-x64")   # sorts last: was the default
    with pytest.raises(tools.ToolError, match="pinned"):
        tools.freerouting_cmd()


def test_the_pin_names_the_build(home):
    fork = _bundle(home, "haslam-freerouting-fork-d137fd1")
    _bundle(home, "freerouting-2.5.0-linux-x64")
    _bundle(home, "freerouting-2.6.0-RC10-20261106-linux-x64")
    (home / tools.FR_PIN).write_text("haslam-freerouting-fork-d137fd1/bin/freerouting\n")
    assert tools.freerouting_cmd() == [str(fork)]


def test_a_pin_to_a_missing_build_fails(home):
    (home / tools.FR_PIN).write_text("freerouting-9.9.9-linux-x64/bin/freerouting")
    with pytest.raises(tools.ToolError, match="not a file"):
        tools.freerouting_cmd()


def test_environment_wins_over_the_pin(home, monkeypatch):
    stock = _bundle(home, "freerouting-2.5.0-linux-x64")
    (home / tools.FR_PIN).write_text(str(stock))
    monkeypatch.setenv("HASLAM_FREEROUTING", "/opt/fr/freerouting-2.5.0.jar")
    assert tools.freerouting_cmd() == ["java", "-jar", "/opt/fr/freerouting-2.5.0.jar"]


def test_identity_is_the_bundles_jar(home):
    stock = _bundle(home, "freerouting-2.5.0-linux-x64", jar=b"the 2.5.0 jar")
    ident = tools.freerouting_identity([str(stock)])
    assert ident["path"] == str(stock) and ident["file"].endswith("lib/freerouting.jar")
    assert ident["sha256"] == hashlib.sha256(b"the 2.5.0 jar").hexdigest()


def test_freerouting_ref_is_the_baseline_pin():
    """bench/freerouting.ref (what setup.sh --all builds) moves with the weekly tag's fork pin."""
    ref = tools.freerouting_ref()
    assert ref and re.fullmatch(r"[0-9a-f]{7,40}", ref), ref
    tiers = Path(__file__).resolve().parents[2] / "docs/topics/verification/experiment-tiers.md"
    current = next(ln for ln in tiers.read_text().splitlines() if "Current:" in ln and "baseline/" in ln)
    assert f"fork `{ref}`" in current, (ref, current)
    assert ref == tools.CONTROL_FORK, "bench/freerouting.ref and haslambench.tools.CONTROL_FORK name one control"


def test_freerouting_ref_skips_comments(tmp_path):
    f = tmp_path / "freerouting.ref"
    f.write_text("# a comment\n\n  abc1234  # trailing\nother\n")
    assert tools.freerouting_ref(f) == "abc1234"
    assert tools.freerouting_ref(tmp_path / "missing") is None
