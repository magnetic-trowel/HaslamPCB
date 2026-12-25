# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.external: the sandbox, the CPU limit and the first-router options, without the routers themselves."""
import shutil
import sys

import pytest

from haslam.route import bridge, external, freerouting

needs_bwrap = pytest.mark.skipif(not shutil.which("bwrap"), reason="no bwrap")


def test_command_is_replaced_only_inside_the_block(monkeypatch):
    monkeypatch.setenv("HASLAM_BRIDGE_FREEROUTING", "/fork/bin/freerouting")
    with freerouting.using(["/other/freerouting"]):
        assert freerouting.command() == ["/other/freerouting"]
    assert freerouting.command() == ["/fork/bin/freerouting"]


def test_freerouting_build_leaves_the_custom_rules_out(tmp_path, monkeypatch):
    jdk, build, wd, inp = (tmp_path / n for n in ("jdk", "build", "wd", "in"))
    (jdk / "bin").mkdir(parents=True), build.mkdir(), wd.mkdir(), inp.mkdir()
    (jdk / "bin" / "java").touch(), (build / "freerouting-2.6.0.jar").touch()
    for ext in external.PROJECT_FILES:
        (inp / f"x{ext}").write_text(ext)
    monkeypatch.setenv("HASLAM_JAVA_HOME", str(jdk))
    cmd, files = external.freerouting_command(build, wd, inp / "x.kicad_pcb")
    assert cmd[-1] == str(build / "freerouting-2.6.0.jar") and "--unshare-all" in cmd
    assert freerouting._jar(cmd) == cmd[-1]
    assert [f.name for f in files] == ["board.kicad_pcb", "board.kicad_pro"]
    with freerouting.using(cmd, files):
        argv = freerouting._argv(wd / "b.dsn", wd / "b.ses", wd / "u", wd / "r", 60, 0, {})
    i = argv.index("-de")
    assert argv[i + 1:i + 5] == [*map(str, [wd / "b.dsn", *files]), "-do"]
    with pytest.raises(external.ExternalRouterError):
        external.freerouting_command(wd, wd)


@needs_bwrap
def test_sandbox_hides_home_and_network(tmp_path):
    (tmp_path / "wd").mkdir()
    code = ("import os,socket\n"
            f"print('home', os.path.exists({str(bridge.__file__)!r}), 'net', len(socket.if_nameindex()))\n"
            "open('made', 'w').write('x')\n")
    res = external.run(external.sandbox(["/usr/bin/python3", "-c", code], tmp_path / "wd"), tmp_path / "log", 60)
    assert res["rc"] == 0 and not res["killed"], (tmp_path / "log").read_text()
    assert "home False net 1" in (tmp_path / "log").read_text() and (tmp_path / "wd" / "made").exists()


def test_run_stops_at_the_cpu_limit(tmp_path):
    # the work is in a child: the limit counts the whole tree
    spin = f"import subprocess,sys; subprocess.run([{sys.executable!r}, '-c', 'while True: pass'])"
    res = external.run([sys.executable, "-c", spin], tmp_path / "log", 1.0)
    assert res["killed"] == "cpu" and 1.0 <= res["cpu_s"] < 10


def test_missing_router_is_named(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_EXTERNAL_ROUTERS", str(tmp_path))
    with pytest.raises(external.ExternalRouterError, match="trouting"):
        external.home("trouting")
