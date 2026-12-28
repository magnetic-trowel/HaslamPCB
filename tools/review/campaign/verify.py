# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from the campaign directory with KiCad and the full Haslam environment.

Place tools/research/converter on PYTHONPATH for the independent geometry check.
Each input has its own output directory. --dc-only checkpoints before excitation.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter

import numpy as np
from compare19n6 import geometry
from haslam.board.kicad_file import load
from haslam.excite import evaluate
from haslam.physics import copper_sheet
from haslam.route import drc
from haslam.route.critical_recheck import _z_of, fills_of
from haslam.route.power_copper import PowerCopper


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plain(obj):
    if isinstance(obj, np.ndarray):
        return plain(obj.tolist())
    if isinstance(obj, np.generic):
        return plain(obj.item())
    if isinstance(obj, dict):
        return {str(k): plain(v) for k,v in obj.items()}
    if isinstance(obj, (list,tuple,set)):
        return [plain(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def native(src, inp, dst, path):
    for suffix in (".kicad_pro",".kicad_dru"):
        if inp.with_suffix(suffix).exists():
            shutil.copyfile(inp.with_suffix(suffix),path.with_suffix(suffix))
    subprocess.run([os.environ["HASLAM_KICAD_PYTHON"],"cad.py",inp,path,"{}"],check=True)
    check = drc.run(str(path),str(dst/"drc.json"),cache=False)
    errors = Counter(v["type"] for v in check["violations"] if v["severity"]=="error")
    opens = len(check["unconnected_items"])
    board = load(path)
    same = geometry(load(src/"human.kicad_pcb"),board,json.loads((src/"fixed.json").read_text()))
    return dict(geometry=same,errors=errors,opens=opens,clean=not errors and not opens and same["feasible_2d"],
                refilled_sha256=sha(path),drc_sha256=sha(dst/"drc.json"),via=len(board.vias))


class Probes:
    """Independent DSN pad extraction and KiCad refill, sharing the sheet kernel."""

    def __init__(self,path):
        self.pc = PowerCopper(path,{},log=lambda *_:None)
        self.pads = defaultdict(list)
        for group in self.pc.sp.pads_by_fp.values():
            for p in group:
                if p.kind=="pad" and isinstance(p.owner,tuple) and p.net:
                    self.pads[p.net].append((f"{p.owner[0]}.{p.owner[1]}",p.geom,p.layers))
        self.layers,self.z = _z_of(self.pc.board)

    def solve(self,net,inj,pitch,closed=False):
        amps = sum(v for v in inj.values() if v>0)
        if not amps or not all(math.isfinite(v) for v in inj.values()):
            raise ValueError("invalid current")
        board = self.pc.board
        counts = Counter(k for k,_,_ in self.pads[net])
        if any(counts[k]!=1 for k in inj):
            raise ValueError("missing or ambiguous driven contact")
        pads = [(k if counts[k]==1 else f"{k}#{i}",g,ll)
                for i,(k,g,ll) in enumerate(self.pads[net])]
        r = copper_sheet.evaluate(net,board.tracks,board.vias,pads,self.pc.fills.get(net,{}),
                                  {k:v/amps for k,v in inj.items()},dict(self.pc.sp.tcu),
                                  board.stackup.thickness,dict.fromkeys(self.layers,0.),
                                  pitch=pitch,z=self.z,electrical_only=True,
                                  loss_map="closed" if closed else True)
        # A pitch request can hit the mesh cap. Compare actual sampled locations.
        digest = hashlib.sha256()
        for layer,xy,_ in r["loss_map"]:
            digest.update(layer.encode())
            digest.update(np.asarray(xy,dtype="<f8").tobytes())
        stats = dict(injection_A=inj,nodes=r["nodes"],loss_W=r["power"]*amps**2,
                     drop_V=r["drop"]*amps,worst_sink=r["load"],unit_power_W=r["power"],
                     unit_drop_V=r["drop"],mesh_sha256=digest.hexdigest())
        return stats,r.get("moments")

    def loop(self,drive,pitch):
        if not drive:
            raise ValueError("no bypass drive")
        contacts,legs = [],[]
        area,flow = np.zeros(3),np.zeros(3)
        for net,start,stop in drive:
            row,m = self.solve(net,{start:1.,stop:-1.},pitch,closed=True)
            if m is None:
                raise ValueError("missing closed current moments")
            pair = []
            for key in (start,stop):
                g,ll = next((g,ll) for k,g,ll in self.pads[net] if k==key)
                if len(ll)!=1:
                    raise ValueError(f"ambiguous contact layer at {key}")
                pair.append(np.array([g.centroid.x,g.centroid.y,self.z[next(iter(ll))]]))
            contacts.append(pair)
            legs.append(dict(net=net,**row))
            area += np.cross(m[:,:3].real,m[:,3:].real).sum(axis=0)/2
            flow += m[:,3:].real.sum(axis=0)
        # Straight ideal links through packages. Integrate each segment analytically.
        for (_,a),(b,_) in zip(contacts,contacts[1:]+contacts[:1]):
            area += np.cross(a,b)/2
            flow += b-a
        residual = float(np.linalg.norm(flow))
        if not residual<=1e-4 or not np.all(np.isfinite(area)):
            raise ValueError(f"loop closure residual {residual} mm")
        return dict(legs=legs,area_mm2=float(np.linalg.norm(area)),area_vector_mm2=area,
                    closure_residual_mm=residual)

    def sample(self,loads,drive,pitch):
        nets = {}
        for net,inj in loads.items():
            try:
                nets[net] = self.solve(net,inj,pitch)[0]
            except Exception as exc:
                nets[net] = dict(error=repr(exc))
        total = None
        if nets and all("loss_W" in r for r in nets.values()):
            total = sum(r["loss_W"] for r in nets.values())
        try:
            loop = self.loop(drive,pitch)
        except Exception as exc:
            loop = dict(error=repr(exc))
        return dict(pitch_mm=pitch,nets=nets,sum_probe_loss_W=total,loop=loop)


def verify(board,inp,dst,dc_only=False):
    start = perf_counter()
    src = Path("data")/board
    dst.mkdir(parents=True,exist_ok=True)
    path,stats = dst/"board.kicad_pcb",dst/"stats.json"
    if inp.resolve()==path.resolve():
        raise ValueError("output would overwrite input")
    files = [src/k for k in ("human.kicad_pcb","fixed.json","checks.json","loads.json")]
    files += [p for p in (inp.with_suffix(".kicad_pro"),inp.with_suffix(".kicad_dru")) if p.exists()]
    files += [Path("cad.py"),Path(__file__),Path(copper_sheet.__file__),Path(evaluate.__file__)]
    key = dict(board=board,input_sha256=sha(inp),sources={p.name:sha(p) for p in files})
    row = json.loads(stats.read_text()) if stats.exists() else dict(**key,dc={},excitation={})
    if any(row.get(k)!=v for k,v in key.items()):
        raise ValueError("different input or verifier, use a new output directory")
    previous = row.get("elapsed",0.)

    def save(status):
        row.update(status=status,elapsed=previous+perf_counter()-start)
        tmp = stats.with_suffix(".tmp")
        tmp.write_text(json.dumps(plain(row),allow_nan=False,default=str))
        tmp.replace(stats)
        print(board,dst,status,round(row["elapsed"],2),flush=True)

    try:
        row.pop("error",None)
        if "clean" not in row:
            row.update(native(src,inp,dst,path))
            save("native")
        elif sha(path)!=row["refilled_sha256"] or sha(dst/"drc.json")!=row["drc_sha256"]:
            raise ValueError("native checkpoint changed")
        if row.get("status")=="done":
            return
        loads = json.loads((src/"loads.json").read_text())
        drive = json.loads((src/"checks.json").read_text()).get("loops",{}).get("bypass",{}).get("drive")
        probes = None
        for pitch in (.5,.25):
            if str(pitch) not in row["dc"]:
                probes = probes or Probes(path)
                row["dc"][str(pitch)] = probes.sample(loads,drive,pitch)
                save("native")
        row["distinct_mesh"] = {}
        for net in loads:
            a,b = (row["dc"][p]["nets"][net].get("mesh_sha256") for p in ("0.5","0.25"))
            row["distinct_mesh"][net] = a!=b if a and b else None
        save("dc")
        if dc_only:
            return
        if not row["errors"] and not row["opens"]:
            b = probes.pc.board if probes else load(path)
            fills = probes.pc.fills if probes else fills_of(path)
            for pitch in (.42,.32):
                if str(pitch) in row["excitation"]:
                    continue
                try:
                    ev = evaluate.evaluate(str(path),pitch=pitch,cell_pitch=pitch/2,nsub=2,
                                           n_corners=2,b=deepcopy(b),fills=fills,log=lambda *_:None)
                    sample = {k:ev[k] for k in ("cells","observations","total","ledger","open_cells",
                                                "dc_open_rails","mesh","notes") if k in ev}
                except Exception as exc:
                    sample = dict(error=repr(exc))
                row["excitation"][str(pitch)] = dict(pitch_mm=pitch,cell_pitch_mm=pitch/2,**sample)
                save("dc")
        else:
            row["excitation_skipped"] = "native errors or opens"
        save("done")
    except Exception as exc:
        row["error"] = repr(exc)
        save("error")
        raise


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board")
    parser.add_argument("input_path",type=Path)
    parser.add_argument("output_dir",type=Path)
    parser.add_argument("--dc-only",action="store_true")
    args = parser.parse_args()
    verify(args.board,args.input_path,args.output_dir,args.dc_only)
