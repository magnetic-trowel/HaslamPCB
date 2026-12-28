# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-evaluate all *submitted* files after decisions. No training, editing or rescoring the choices."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter, process_time


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, allow_nan=False, sort_keys=True, indent=1)


def check_files(pcb, record):
    fs = {s:sha(pcb.with_suffix(s)) for s in (".kicad_pcb",".kicad_pro",".kicad_dru")
          if pcb.with_suffix(s).exists()}
    if fs != record["files"] or fs[".kicad_pcb"] != record["pcb_sha256"]:
        raise ValueError("candidate PCB or rules differ from signed inputs")


def jobs(run, human):
    audit = run/"select"/"audit.json"
    locked = read(audit.parent/"frozen.json")
    if sha(audit) != locked[audit.name]:
        raise ValueError("selection changed")
    starts = read(run/"inputs.json")
    data = read(audit)
    if human:
        data.extend(read(human))
    work = defaultdict(list)
    for role in data:
        check_files(Path(role["file"]),role)
        key = role["board"]+"-"+str(role["seed"])
        settings = starts[key]["settings"]
        ident = json.dumps([role["board"], role["files"], settings["loads"], settings["r9"]],sort_keys=True)
        work[sha256(ident.encode()).hexdigest()].append(role)
    return work


def group(root, rows, target, pitch):
    primary = rows[0]
    pcb = Path(primary["file"])
    settings = {}
    labels = []
    inputs = read(root/"inputs.json")
    for row in rows:
        check_files(Path(row["file"]),row)
        key = row["board"]+"-"+str(row["seed"])
        source = root/"starts"/key
        fields = {k:sha(source/(k+".json")) for k in ("r9","loads")}
        if (settings and fields!=settings) or any(inputs[key]["settings"][k]!=v for k,v in fields.items()):
            raise ValueError("comparison settings changed")
        settings = fields
        labels.append({k:row[k] for k in ("board","seed","arm","id","chosen","automatic")})
    # Separate interpreter for every geometry. A warm cache in a drawing session
    # can cut latency, but makes per-file costs dependent on submission order.
    clock = perf_counter()
    proc = subprocess.run([sys.executable,"-I",str(Path(__file__).resolve()),"measure",
                           str(pcb), str(source), str(pitch)],capture_output=True)
    sec = perf_counter()-clock
    if proc.returncode:
        raise RuntimeError(f"review failed on {primary['pcb_sha256']}\n"+proc.stderr.decode()[-1200:])
    result = json.loads(proc.stdout)
    if result["record"]["board_sha256"] != primary["pcb_sha256"]:
        raise ValueError("measured another board")
    for row in rows:
        check_files(Path(row["file"]),row)
    result.update(files=primary["files"], pcb_sha256=primary["pcb_sha256"], labels=labels, settings=settings,
                  pitch_mm=pitch, elapsed_s=sec, source="submitted bytes, no refill or lock edits")
    write(target,result)
    return result


def measure(pcb, path, pitch):
    start = process_time()
    from haslam_review.review import __version__, trade
    from haslam_review.review.dc import Snapshot
    from haslam_review.physics.incremental import quadratures
    with quadratures():
        snapshot = Snapshot(pcb)
        report = trade.measure(snapshot,read(path/"loads.json"),read(path/"r9.json"),pitch)
        record = trade.record(report)
    locked = {k:sum(bool(t.locked) for t in getattr(snapshot.board,k)) for k in ("tracks","vias","zones")}
    try:
        import resource
        kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if sys.platform=="linux" else None
    except ImportError:
        kib = None
    print(json.dumps(dict(record=record,version=__version__,cpu_s=process_time()-start,peak_KiB=kib,
                          locked=locked,fill_inputs_sha256=report["fill_inputs_sha256"],
                          roles_sha256=report["checks_sha256"],loads_sha256=report["loads_sha256"]),
                     allow_nan=False))


def replay(run, output, human=None, workers=1):
    protocol = read(run/"protocol.json")
    pitch = protocol["pitch_mm"]
    work = jobs(run,human)
    output.mkdir(parents=True)
    def solve(key):
        result = group(run,work[key],output/(key+".json"),pitch)
        print(key[:12],len(result["labels"]),result["record"]["issues"],round(result["elapsed_s"],3),flush=True)
        return result
    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(solve,sorted(work)))
    write(output/"index.json",dict(schema="haslam.review.replay/1",records=results,
        protocol_sha256=sha(run/"protocol.json"),selection_sha256=sha(run/"select"/"audit.json"),
        human_sha256=sha(human) if human else None,program_sha256=sha(Path(__file__)),
        expected_kit=protocol["arms"]["r9"]))


if __name__ == "__main__":
    if len(sys.argv)>1 and sys.argv[1]=="measure":
        measure(Path(sys.argv[2]),Path(sys.argv[3]),float(sys.argv[4]))
    else:
        p = argparse.ArgumentParser(description=__doc__)
        p.add_argument("run",type=Path)
        p.add_argument("output",type=Path)
        p.add_argument("--human",type=Path)
        p.add_argument("--workers",type=int,default=1)
        o = p.parse_args()
        replay(o.run,o.output,o.human,o.workers)
