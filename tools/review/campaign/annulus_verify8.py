# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the finite-ring review adapter with the R8 control and FV8.

Use the full research environment. Inputs are immutable host archives
and an earlier annulus_host8.py result directory. Run serially on CPU.
"""
import argparse
import math
from pathlib import Path
import time

from haslam.physics import copper_sheet
from haslam.review import __version__, dc
from annulus_host8 import METRICS, compare, read, save, require, digest


def sources(root, previous):
    meta = read(previous/"run.json")
    counts = {}
    for label, folder in (("host",root/"host8"), ("local",root/"local/host8")):
        manifest = folder/"audit.json"
        require(digest(manifest) == meta["sources"][label], "host manifest changed")
        for key,row in read(manifest)["records"].items():
            if not row["selected"]:
                continue
            trial = folder/key/"trials"
            portfolio = read(trial/"portfolio.json")
            require(digest(trial/"portfolio.json") == row["files"]["trials/portfolio.json"],
                    "changed portfolio")
            boards = read(previous/(key+".json"))["boards"]
            require(portfolio["boards"].keys() == boards.keys(), "incomplete board list")
            counts[key] = len(boards)
            for choice,board in boards.items():
                source = trial/choice/"board.kicad_pcb"
                require(board["sha256"] == digest(source) == row["files"]["trials/"+choice+"/board.kicad_pcb"]
                        and portfolio["loads"] == {k:r["injection_A"] for k,r in board["nets"].items()},
                        "board or load mismatch")
                yield key,choice,source,board
    require(set(counts) == set(meta["keys"]) and sum(counts.values()) == 89,
            "incomplete comparison panel")


def adapter(root, previous, out):
    """Direct public Snapshot.solve, all via-bearing net cases, uncached."""
    out.mkdir(parents=True)
    wall,cpu = time.perf_counter(),time.process_time()
    rows = []
    info = dict(version=__version__, dc_sha256=digest(Path(dc.__file__)),
                kernel_sha256=digest(Path(copper_sheet.__file__)))
    for key,choice,source,board in sources(root,previous):
        s = dc.Snapshot(source)
        require(s.saved.board_sha256 == board["sha256"], "snapshot mismatch")
        for net,ref in board["nets"].items():
            require(ref["via_count"] == sum(v.net == net for v in s.board.vias), "different via count")
            if not ref["via_count"]:
                continue
            for base in ref["annulus"]:
                h = base["pitch_mm"]
                copper_sheet._solve.cache_clear()
                copper_sheet._mesh.cache_clear()
                start,used = time.perf_counter(),time.process_time()
                r = s.solve(net,ref["injection_A"],pitch=h)
                item = dict(key=key,choice=choice,net=net,pitch_mm=h,
                            wall_s=time.perf_counter()-start,cpu_s=time.process_time()-used)
                if "error" in r:
                    item["error"] = r["error"]
                else:
                    require(r["injection_A"] == ref["injection_A"], "changed injection")
                    item.update({m:r[m] for m in (*METRICS,"sample_count","nodes","mesh_sha256")})
                    item["matching_mesh"] = all(r[m] == base[m] for m in ("sample_count","nodes","mesh_sha256"))
                    item["relative"] = {m:abs(r[m]/base[m]-1) for m in METRICS}
                    item["barrel_W"] = math.fsum(v[-1] for v in r["vias"])
                    item["barrel_delta_W"] = item["barrel_W"] - base["barrel_W"]
                    dissipated = math.fsum(r["sheet_loss_W"].values()) + item["barrel_W"]
                    item["residual"] = abs(dissipated/r["loss_W"]-1)
                rows.append(item)
        if choice == "input":
            print(key,len(rows),round(time.perf_counter()-wall,1),flush=True)
    info.update(wall_s=time.perf_counter()-wall,cpu_s=time.process_time()-cpu)
    save(out/"measurements.json",rows)
    save(out/"run.json",info)


def summarize(previous, out):
    rows = read(out/"measurements.json")
    key = lambda r:(r["key"],r["choice"],r["net"],r["pitch_mm"])
    index = {key(r):r for r in rows}
    require(len(index) == len(rows) == 182, "incomplete pilot replay")
    pairs = []
    for family in read(previous/"run.json")["keys"]:
        p = read(previous/(family+".json"))
        for choice,board in p["boards"].items():
            for net,r in board["nets"].items():
                if r["via_count"]:
                    r["annulus"] = [index[family,choice,net,v["pitch_mm"]] for v in r["annulus"]]
        pairs.extend(compare(family,p))
    old = {(r["key"],r["before"],r["after"],r["metric"]):r["direction"]["annulus"]
           for r in read(previous/"pairs.json")}
    changed = [r for r in pairs if r.get("unresolved") or
               r["direction"]["annulus"] != old[r["key"],r["before"],r["after"],r["metric"]]]
    valid = [r for r in rows if "error" not in r]
    result = dict(run=read(out/"run.json"), samples=len(rows), errors=[r for r in rows if "error" in r],
                  matching_meshes=sum(r["matching_mesh"] for r in valid), changes=changed,
                  axes=len(old), solve_s={k:math.fsum(r[k] for r in rows) for k in ("cpu_s","wall_s")},
                  max_relative={m:max((r["relative"][m] for r in valid),default=None) for m in METRICS},
                  max_barrel_delta_W=max((abs(r["barrel_delta_W"]) for r in valid),default=None),
                  max_residual=max((r["residual"] for r in valid),default=None))
    save(out/"summary.json",result)
    return result


# Selected by the largest observed per-net relative change, board relative
# change and absolute change, respectively. No choice of favorable seeds.
FV_CASES = {
    ("buck5-569","trial-01","GND"): (.060,.045),
    ("up3-347","trial-01","GND"): (.055,.035),
    ("buck6-347","input","/V_sw"): (.025,.0125),
}


def refine(root, previous, out):
    """Inspect two finer requests on the same three stress cases, including mesh saturation."""
    out.mkdir(parents=True)
    wall,cpu = time.perf_counter(),time.process_time()
    cases = []
    for key,choice,source,board in sources(root,previous):
        for k,c,net in FV_CASES:
            if (k,c)!=(key,choice):
                continue
            snap = dc.Snapshot(source)
            require(snap.saved.board_sha256 == board["sha256"], "snapshot mismatch")
            ref = board["nets"][net]
            seen = {r["mesh_sha256"] for r in ref["annulus"]}
            case = dict(key=key,choice=choice,net=net,board_sha256=board["sha256"],
                        injection_A=ref["injection_A"], rows=[])
            for pitch in (.125,.0625):
                s = snap.solve(net,ref["injection_A"],pitch=pitch)
                if "error" in s:
                    row = dict(pitch_mm=pitch,error=s["error"])
                else:
                    require(s["injection_A"] == ref["injection_A"], "changed injection")
                    row = {m:s[m] for m in (*METRICS,"sample_count","nodes","mesh_sha256")}
                    row.update(pitch_mm=pitch,repeated=s["mesh_sha256"] in seen)
                    seen.add(s["mesh_sha256"])
                case["rows"].append(row)
                print(key,net,row,flush=True)
            cases.append(case)
    require(len(cases) == len(FV_CASES),"incomplete stress check")
    save(out/"run.json",dict(cases=cases,version=__version__,dc_sha256=digest(Path(dc.__file__)),
                             wall_s=time.perf_counter()-wall,cpu_s=time.process_time()-cpu))


def finite_sheets(sheets, board, net):
    """Move only named FV8 via electrodes to the wall. Leave all links intact."""
    import fv8
    import shapely as sh
    holes = {f"via:{j}:{layer}":sh.Point(v.x,v.y).buffer(v.drill/2,quad_segs=24)
             for j,v in enumerate(board.vias) if v.net == net for layer in board.stackup.copper}
    result = []
    for sheet in sheets:
        shapes = [sheet.metal]
        contacts = []
        for c in sheet.contacts:
            if c.name in holes:
                wall = holes.pop(c.name)
                require(c.shape.contains(wall), "drill outside FV8 landing")
                shapes.append(c.shape)
                contacts.append(fv8.Contact(c.name,wall))
            else:
                contacts.append(c)
        result.append(fv8.Sheet(sheet.thickness,sh.union_all(shapes),tuple(contacts)))
    require(not holes, "unmatched FV8 via contacts")
    return result


def cartesian(root, previous, out):
    import fv8
    from haslam.review.fills import read_saved_copper
    out.mkdir(parents=True)
    wall,cpu = time.perf_counter(),time.process_time()
    stats = []
    for key,choice,source,board in sources(root,previous):
        for (k,c,net),pitches in FV_CASES.items():
            if (key,choice)!=(k,c):
                continue
            ref = board["nets"][net]
            saved,b = read_saved_copper(source,with_board=True)
            require(saved.board_sha256 == board["sha256"] and not saved.warnings, "invalid saved geometry")
            drive = ref["injection_A"]
            sheets,links = fv8.net_model(saved,b,net,drive)
            data = dict(key=key,choice=choice,net=net,board_sha256=board["sha256"],injection_A=drive)
            case = dict(key=key,choice=choice,net=net)
            for model,faces in (("ideal",sheets),("annulus",finite_sheets(sheets,b,net))):
                rows = data[model] = []
                for h in pitches:
                    for phase in fv8.PHASES:
                        rows.append(fv8.solve(faces,drive,h,links=links,phase=phase))
                fine = {m:math.fsum(v[m] for v in rows[2:])/2 for m in METRICS}
                case[model] = dict(mean=fine,
                    fem_minus_fv_pct={m:100*(ref[model][1][m]/fine[m]-1) for m in METRICS},
                    phase_pct=100*abs(rows[2]["loss_W"]-rows[3]["loss_W"])/fine["loss_W"],
                    pitch_pct=100*abs((rows[0]["loss_W"]+rows[1]["loss_W"])/(2*fine["loss_W"])-1),
                    worst_residual=max(v[f] for v in rows for f in ("kcl_relative","energy_relative")))
                print(key,net,model,round(time.perf_counter()-wall,1),flush=True)
            case["change_pct"] = 100*(case["annulus"]["mean"]["loss_W"]/case["ideal"]["mean"]["loss_W"]-1)
            case["separated"] = all(min(v[m] for v in data["annulus"]) > max(v[m] for v in data["ideal"])
                                    for m in METRICS)
            stats.append(case)
            save(out/(key+".json"),data)
    require(len(stats) == len(FV_CASES), "incomplete FV check")
    save(out/"run.json",dict(cases=stats, wall_s=time.perf_counter()-wall, cpu_s=time.process_time()-cpu,
                             fv_sha256=digest(Path(fv8.__file__))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("adapter","cartesian","refine"))
    parser.add_argument("root", type=Path, help="R8 archive with host8 and local/host8")
    parser.add_argument("previous", type=Path, help="archived output from annulus_host8.py")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.mode == "adapter":
        adapter(args.root,args.previous,args.out)
        print(summarize(args.previous,args.out))
    elif args.mode=="refine":
        refine(args.root,args.previous,args.out)
    else:
        cartesian(args.root,args.previous,args.out)
