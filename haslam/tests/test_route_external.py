# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.external: the sandbox, the CPU limit and the first-router options, without the routers themselves."""
import shutil
import sys

import pytest

from haslam.route import bridge, external

needs_bwrap = pytest.mark.skipif(not shutil.which("bwrap"), reason="no bwrap")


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
    assert "install_trouting.sh" in external.missing("trouting")


FAKE = {"__init__.py": "", "core.py": "WORK = 0\n", "router.py": "import time\n",
        "parallel.py": "def pmap(fn, items, jobs):\n    return iter([fn(i) for i in (items if jobs == 1 else items[::-1])])\n",
        "cli.py": """import struct, time
from . import core
# setup: (search steps to its end, connections it leaves open)
SETUPS = {setups}
def _init_route(board, png, until, stop=None):
    global UNTIL, STOP
    UNTIL, STOP = until, stop
def portfolio(tries):
    return SETUPS[:tries]
def fit_jobs(jobs, n, log):
    return jobs
def _route(setup):
    core.WORK = setup[0]
    t = time.time()
    core.WORK = 0
    work, grace = struct.unpack("<dd", open(STOP, "rb").read())
    if work and setup[0] > work and t > grace:
        return dict(setup=setup, stopped=True, work=work)
    return dict(setup=setup, work=setup[0], unrouted=setup[1], vias=1, length=float(setup[0] == 900), out=dict(setup=setup))
"""}


@needs_bwrap
def test_which_setups_count_does_not_depend_on_which_finished_first(tmp_path):
    """The leanest full route takes 100 steps; the one of 900 is past three times that and past the grace, so it is out
    even where it finished before the stop was set. With a grace longer than all of them, the shorter copper wins."""
    import json
    (tmp_path / "prog" / "trouting").mkdir(parents=True)
    for name, text in FAKE.items():
        (tmp_path / "prog" / "trouting" / name).write_text(text.replace("{setups}", "[(100, 0), (900, 0), (50, 2)]"))
    fake = (tmp_path / "prog" / "trouting" / "cli.py")
    fake.write_text(fake.read_text().replace("float(setup[0] == 900)", "1000.0 / setup[0]"))
    for step_s, want in ((1.0, 100), (1e-3, 900)):
        for jobs in (1, 2):
            wd = tmp_path / f"wd-{want}-{jobs}"
            wd.mkdir()
            (wd / "drive.py").write_text(external._TROUTING)
            a = dict(board="b", out=str(wd / "routes.json"), tries=3, jobs=jobs, seconds=60.0, step_s=step_s)
            res = external.run(external.sandbox(["/usr/bin/python3", "-I", wd / "drive.py", json.dumps(a)], wd,
                                                {tmp_path / "prog": "/trouting"}), wd / "log", 60)
            assert res["rc"] == 0, (wd / "log").read_text()
            assert json.loads((wd / "routes.json").read_text()) == {"setup": [want, 0]}, (step_s, jobs)
            assert json.loads((wd / "routes.json.summary").read_text())["unrouted"] == 0
    # no setup ends within the budget: no board, and no failure
    fake.write_text(fake.read_text().replace("(100, 0), (900, 0), (50, 2)", "(900, 0)"))
    (tmp_path / "none").mkdir()
    (tmp_path / "none" / "drive.py").write_text(external._TROUTING)
    a = dict(board="b", out=str(tmp_path / "none" / "routes.json"), tries=1, jobs=1, seconds=60.0, step_s=1.0)
    res = external.run(external.sandbox(["/usr/bin/python3", "-I", tmp_path / "none" / "drive.py", json.dumps(a)], tmp_path / "none",
                                        {tmp_path / "prog": "/trouting"}), tmp_path / "log", 60)
    assert res["rc"] == 0 and not (tmp_path / "none" / "routes.json").exists(), (tmp_path / "log").read_text()
