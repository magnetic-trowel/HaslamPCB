# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""docs/STATE.md and the generated indexes match the tree; the index ranks and dates its links as documented.

    python3 -m pytest tools/docs/tests
"""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"docs_{name}", TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


state, subjects = load("state"), load("subjects")


@pytest.mark.parametrize("script", ["state.py", "subjects.py"])
def test_generated_files_are_current(script):
    r = subprocess.run([sys.executable, str(TOOLS / script), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_changed_default_makes_the_page_stale(monkeypatch):
    before, real = state.render(), state.read
    old = f"SCORE_VERSION = {state.constant('bench/src/haslambench/score.py', 'SCORE_VERSION')}"
    monkeypatch.setattr(state, "read", lambda rel: real(rel).replace(old, "SCORE_VERSION = 999"))
    assert "score v999" in state.render() != before


def test_a_flow_sentence_whose_code_is_gone_is_named(monkeypatch):
    real = state.read
    monkeypatch.setattr(state, "read", lambda rel: real(rel).replace("ref_planes.pre_route(", "gone("))
    with pytest.raises(SystemExit, match="route/bridge.py no longer matches"):
        state.render()


def test_options_reads_defaults_and_comments(monkeypatch):
    monkeypatch.setattr(state, "read", lambda rel: "X = dict(\n    a=True,   # on. More words here\n    b=0.5,\n)\n")
    assert state.options("x.py", "X") == [("a", "True", "on. More words here"), ("b", "0.5", "")]
    assert state.is_switch("True") and state.is_switch("0") and not state.is_switch("0.5")


def test_header_reads_status_and_latest_month():
    page = "# A stage (2026-10)\n\n**Status at HEAD (2026-12-03):** superseded by B, worked before\n"
    assert subjects.header("research/x/a.md", page) == ("superseded", "2026-12")
    assert subjects.header("topics/x/a.md", page)[0] is None
    assert subjects.header("research/x/b-2611.md", "# B\n") == (None, "2026-11")


def test_rank_prefers_state_then_recent_then_not_superseded():
    newest = subjects.month_number("2026-12")

    def rank(rel, text):
        return subjects.rank("escape", rel, text, newest)

    new, old = "# Escape\nStatus: worked (2026-12-01)\n", "# Escape\nStatus: worked (2026-07-01)\n"
    gone = "# Escape\nStatus: superseded (2026-12-01)\n"
    assert rank("STATE.md", "") > rank("research/a.md", new) > rank("research/a.md", old) > rank("research/a.md", gone)


def test_best_section_heading_then_most_mentions():
    secs = [("intro", "Intro", "via"), ("body", "Body", "via via via"), ("vias", "Vias", ""), ("sources", "Sources", "x " * 9)]
    assert subjects.best_section("vias", secs) == "vias"
    assert subjects.best_section("via ", [secs[0], secs[1]]) == "body"
    assert subjects.best_section("nothing", secs) == ""
