# SPDX-License-Identifier: GPL-3.0-or-later
"""Process and memory isolation for the native layout pilot. Linux developer host only."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from time import perf_counter


def read(path):
    return path.read_bytes()


def save(path, obj):
    path.write_text(json.dumps(obj, allow_nan=False, sort_keys=True), encoding="utf-8")


def digest(path):
    return sha256(read(path)).hexdigest()


def identities(base):
    return {ext:digest(base.with_suffix(ext)) for ext in (".kicad_pcb",".kicad_pro",".kicad_dru")
            if base.with_suffix(ext).is_file()}


class Stages:
    """One fresh process per operation. Include child time and record peak RSS.

    GNU time reports the largest resident high-water mark in that process
    lineage. This is not a sum of all concurrent workers' peak allocations.
    """
    def __init__(self, out, ledger, wheel):
        self.out = out
        self.ledger = ledger
        # Keep the virtual-environment symlink. Resolving it defeats isolation.
        self.wheel = Path(wheel).absolute() if wheel is not None else None

    def run(self, label, cmd, timeout, *, report=None, accept=(0,)):
        stage = self.ledger["stages"][label] = {}
        self.ledger["failed_stage"] = label
        stats = self.out/(label+".usage")
        start = perf_counter()
        # File-descriptor separation keeps diagnostics out of every JSON report.
        env = dict(os.environ,LC_ALL="C.UTF-8",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",
                   MKL_NUM_THREADS="1",NUMBA_NUM_THREADS="1")
        try:
            cmd = ["/usr/bin/time","-o",stats,"-f","%M %U %S","--",*cmd]
            with (self.out/(label+".log")).open("wb") as log:
                stream = (self.out/report).open("xb") if report else log
                try:
                    proc = subprocess.Popen(cmd,cwd=self.out,env=env,stdout=stream,stderr=log,
                                            stdin=subprocess.DEVNULL,start_new_session=True)
                    try:
                        code = proc.wait(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        stage["timeout"] = True
                        try:
                            os.killpg(proc.pid,signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        proc.wait()
                        raise
                finally:
                    if stream is not log:
                        stream.close()
            stage["exit"] = code
            if code not in accept:
                raise subprocess.CalledProcessError(code,cmd)
            if report:
                return json.loads((self.out/report).read_text(encoding="utf-8"))
        finally:
            stage["wall_s"] = perf_counter()-start
            if stats.exists() and (lines:=stats.read_text().strip().splitlines()):
                fields = lines[-1].split()
                if len(fields)==3 and fields[0].isdigit():
                    stage.update(peak_rss_KiB=int(fields[0]), user_s=float(fields[1]),
                                 system_s=float(fields[2]))
            if sys.exc_info()[0] is None:
                self.ledger.pop("failed_stage",None)

    def reviewer(self, label, args, *, output, accept=(0,)):
        if self.wheel is None:
            raise ValueError("isolated reviewer needs --wheel-python")
        return self.run(label,[self.wheel,"-I","-B","-m","haslam_review.review",*args],
                        240,report=output,accept=accept)

    def stage(self, choice, placed, original):
        receipt = self.reviewer("stage",["start.kicad_pcb","--report","layout.json",
                                        "--variant",choice["id"],"--stage","staged"],output="stage.json")
        result = self.out/"staged"/"board.kicad_pcb"
        files = identities(result)
        if (receipt["parent_sha256"]!=original[".kicad_pcb"] or receipt["variant"]!=choice["id"]
                or receipt["board_sha256"]!=files[".kicad_pcb"]
                or {**files,".kicad_pcb":original[".kicad_pcb"]}!=original):
            raise ValueError("layout receipt or staged project mismatch")
        placed.write_bytes(read(result))

    def native(self):
        self.run("place",[sys.executable,Path(__file__).resolve(),"native"],120)

    def measure(self, pitch):
        command = [self.wheel,"-I","-B"] if self.wheel else [sys.executable]
        command += [Path(__file__).resolve(),"wheel" if self.wheel else "local",str(pitch)]
        self.run("measure", command, 360)


def main(mode):
    """Small fixed worker entry points. No user script or project code is run."""
    if mode=="wheel":
        from haslam_review.review.dc import Snapshot
        from haslam_review.review import trade, __version__
    else:
        from haslam.review.dc import Snapshot
        from haslam.review import trade, __version__
    if mode=="native":
        from haslam.board.pcbnew_io import write_poses
        start = Path("start.kicad_pcb").resolve()
        parts = {f.ref:f for f in Snapshot(start).board.footprints}
        edits = json.loads(Path("decision.json").read_text())["place"]
        poses = {parts[n].uuid:(*p,parts[n].side) for n,p in edits.items()}
        write_poses(start,Path("placed.kicad_pcb").resolve(),poses)
        return
    if mode not in ("wheel","local"):
        raise ValueError("unknown measurement mode")
    save(Path("identity.json"),dict(mode=mode,version=__version__,
                                   isolated=bool(sys.flags.isolated),python=sys.version.split()[0],
                                   review_sha256=digest(Path(trade.__file__))))
    board = Snapshot(Path("board.kicad_pcb").resolve())
    loads = json.loads(Path("loads.json").read_text())
    checks = json.loads(Path("checks.json").read_text())
    report = trade.measure(board,loads,checks,float(sys.argv[2]))
    save(Path("measured.json"),report)
    save(Path("record.json"),trade.record(report))


if __name__=="__main__":
    main(sys.argv[1])
