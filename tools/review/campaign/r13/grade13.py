# SPDX-License-Identifier: GPL-3.0-or-later
"""Export submissions and a comparison sheet using sealed R12 referee evidence.

Put the R12 referee and R10 lock on PYTHONPATH. Use run12.py freeze, export,
then run12.py measure --humans with the printed SHA-256. Use run12.py gallery
before plates. The manifest takes the first route of each enrolled policy.
Missing artifacts consume a slot, with no substitute.
"""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

ARMS = {"raw": "Unaided Astra", "fit": "R12 fit", "capacity": "R13 capacity",
        "independent": "R13 independent", "human": "Published layout"}
SECOND = {"retry": "Unaided retry", "hybrid": "R12 retry", "capacity2": "R13 retry",
          "human": "Published layout"}


# The retry driver reuses the underlying projection code under these names.
RUNNER = {"retry": "raw", "hybrid": "layout", "capacity2": "capacity"}


def export(plan, runs, out, second=False):
    import lock10 as lock
    refs = lock.read(plan / "humans.json")
    rows = []
    for ref in refs:
        board, seed = ref["board"], ref["seed"]
        for arm in (SECOND if second else ARMS):
            if arm == "human":
                continue
            file = (runs / f"{board}-{seed}" / arm / "board.kicad_pcb").resolve()
            if not file.exists() or not (file.parent / "result.json").exists():
                print("missing", board, seed, arm)
                continue
            trial = lock.read(file.parent / "result.json")
            if (trial["seed"] != seed or trial["arm"] != RUNNER.get(arm, arm) or trial["name"] != board
                    or trial["sha256"] != lock.sha(file) or trial["source_intact"] is not True):
                raise ValueError("misassigned or altered route")
            rows.append(dict(board=board, seed=seed, data=ref["data"], id="second" if second else "first",
                             stage="layout", arm=arm, chosen=True, file=str(file),
                             files=lock.hashes(lock.board_files(file))))
    lock.seal(rows + refs)
    if out.exists() and lock.read(out) != rows:
        raise ValueError("refuse to overwrite a previous nomination")
    lock.write(out, rows)
    print(len(rows), "proposals", len(refs), "reference slots", lock.sha(out))


def slots(root, runs, out, second=False):
    """Join release gates to every scheduled slot, without promoting a runner status."""
    import csv
    import gates12
    import lock10 as lock
    grade = gates12.readpacket(root / "judgments.json")
    sealed = lock.read(root / "manifest.json")
    if grade["manifest"] != sealed["manifest_sha256"]:
        raise ValueError("unbound judgments")
    rows = {(v["board"],v["seed"],v["arm"]):v for v in grade["records"]}
    if len(rows) != len(grade["records"]):
        raise ValueError("one selected artifact per slot required")
    table = []
    arms = SECOND if second else ARMS
    for board, seed in sorted((b,s) for b,s,k in rows if k=="human"):
        for arm in arms:
            rec = rows.get((board,seed,arm))
            row = dict(board=board, seed=seed, arm=arm, artifact=bool(rec), status="missing",
                       passed=False, blocking_checks="", submitted_human=None, refill_changed=None,
                       saved_opens=None, saved_errors=None, mechanical=None, refill_opens=None,
                       refill_errors=None, nominal=False, paired=False, sha256="")
            if arm != "human":
                directory = runs / f"{board}-{seed}" / arm
                if (directory / "result.json").exists():
                    trial = lock.read(directory / "result.json")
                    if (trial["arm"], trial["name"], trial["seed"]) != (RUNNER.get(arm,arm),board,seed):
                        raise ValueError("mixed results")
                    if rec and trial["sha256"] != rec["file_sha"]:
                        raise ValueError("runner and independent digests differ")
                    if not rec and (directory / "board.kicad_pcb").exists():
                        raise ValueError("ungraded route")
                    row.update(status="submitted" if rec else
                               "placement DRC" if trial["status"]=="placement DRC" else
                               "no candidate" if trial["status"]=="no candidate" else "no saved route")
                elif rec:
                    raise ValueError("missing runner record")
            else:
                row.update(status="original", submitted_human=rec["submitted_human"])
            if rec:
                reasons = []
                if rec["submitted"]["opens"] or rec["refill"]["opens"]:
                    reasons.append("opens")
                if rec["submitted"]["errors"] or rec["refill"]["errors"]:
                    reasons.append("DRC")
                if not rec["mechanical"]:
                    reasons.append("mechanical")
                if "submitted netless" in rec["issues"] or "refilled netless" in rec["issues"]:
                    reasons.append("fixed copper")
                if rec["changed_fill"]:
                    reasons.append("changed fill")
                if not rec["strict"] and not reasons:
                    reasons.append("other")
                row.update(passed=rec["strict"], blocking_checks=";".join(reasons),
                           mechanical=rec["mechanical"],
                           saved_opens=rec["submitted"]["opens"], saved_errors=rec["submitted"]["errors"],
                           refill_opens=rec["refill"]["opens"], refill_errors=rec["refill"]["errors"],
                           refill_changed=rec["changed_fill"], sha256=rec["file_sha"],
                           **{scope:rec["measurements"].get(scope,{}).get("complete",False)
                              for scope in ("nominal","paired")})
            table.append(row)
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    for arm in arms:
        group = [x for x in table if x["arm"]==arm]
        print(arm, len(group), "slots", sum(x["artifact"] for x in group), "submitted",
              sum(x["passed"] for x in group), "strict")


def fronts(root, out):
    """Reuse R12's exact interval comparator on all eligible matched arms."""
    import csv
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r12"))
    from front12 import sensitivity
    from effects12 import packet
    study = packet(root / "judgments.json")
    points = []
    for board, seed in sorted({(r["board"], r["seed"]) for r in study["records"]}):
        pool = [r for r in study["records"] if (r["board"],r["seed"]) == (board,seed)]
        for scope in ("nominal","nominated","paired"):
            usable, front, _ = sensitivity(pool, scope)
            for r in pool:
                if r["arm"] == "human":
                    continue
                artifact = r["artifact_sha"]
                points.append(dict(board=board, seed=seed, scope=scope, arm=r["arm"],
                                   sha256=artifact, eligible=artifact in usable,
                                   distinct_eligible=len(usable),
                                   **{axis: artifact in survivors if artifact in usable else None
                                      for axis,survivors in front.items()}))
    fields = ["board","seed","scope","arm","sha256","eligible",
              "distinct_eligible","primary","electric","stress"]
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(points)


def plates(root, out, scope, second=False, runs=None, display=None):
    import csv
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    import gates12
    import lock10 as lock
    from sheet12 import raster
    grade = gates12.readpacket(root / "judgments.json")
    gallery = root / "gallery"
    info = lock.read(gallery / "pareto.json")
    if any(info[k] != grade[k] for k in ("manifest", "fieldplan")):
        raise ValueError("mixed studies")
    out.mkdir(parents=True, exist_ok=True)
    arms = SECOND if second else ARMS
    if display:
        if runs or not 1 <= len(display) <= 8 or len(display)!=len(set(display)) or not set(display) <= {r["arm"] for r in grade["records"]}:
            raise ValueError("choose up to eight distinct measured arms without a runner folder")
        arms = {k:arms.get(k, SECOND.get(k, k)) for k in display}
    reasons = {}
    fronts(root, out / "fronts.csv")
    if runs:
        path = out / ("slots-second.csv" if second else "slots.csv")
        slots(root, runs, path, second)
        with path.open(encoding="utf-8", newline="") as f:
            reasons = {(r["board"], int(r["seed"]), r["arm"]): r["status"] for r in csv.DictReader(f)}
    for board, seed in sorted({(r["board"], r["seed"]) for r in grade["records"]}):
        rows = {r["arm"]: r for r in grade["records"] if r["board"] == board and
                r["seed"] == seed and r["chosen"]}
        height = 190 + 655*((len(arms)+1)//2)
        page = Image.new("RGB", (1830, height), "#e9f1f2")
        pen = ImageDraw.Draw(page)

        def label(x, y, s, size=23, ink="#193843", bold=False):
            face = "DejaVuSans" + ("-Bold" if bold else "") + ".ttf"
            font = ImageFont.truetype(face, size)
            pen.text((x,y), s, fill=ink, font=font)

        grid = "Paired field grids" if scope == "paired" else "Primary field grids"
        label(35, 16, f"{board.title()}    /    {seed}   ·   {grid}", 37, bold=True)
        label(36, 70, "Top copper in orange   •   bottom in cyan   •   internal in violet   •   dashed component outlines on back")
        for i, (arm, title) in enumerate(arms.items()):
            title = {"fitjoin":"R12 + pilot closure", "rawedge":"Unaided + closure",
                     "fitedge":"R12 + closure", "capacityedge":"R13 + closure",
                     "first":"First software edit", "forecast":"Forecast software edit", "compact":"Compact software edit",
                     "r13-first":"R13 + first edit", "r13-forecast":"R13 + forecast edit",
                     "originedit":"Astra edit", "plainedit":"Astra revision",
                     "origin-projected":"Astra edit, projected",
                     "origin-extended":"Astra edit, extended",
                     "plain-projected":"Astra revision, projected",
                     "plain-extended":"Astra revision, extended"}.get(arm,title)
            if arm == "raw" and "capacity2" in rows:
                title = "Unaided retry"
            if "capacity2" in rows and arm in ("first","forecast"):
                title = ("Astra" if "raw" in rows else "R13") + " + " + arm + " edit"
            x, y = 32 + i % 2 * 900, 125 + i // 2 * 655
            label(x, y, title, 30, bold=True)
            r = rows.get(arm)
            if not r:
                reason = reasons.get((board,seed,arm), "missing")
                label(x, y + 100, f"No submitted layout   ·   {reason}")
                continue
            status = ("As saved" if r["submitted_human"] else "Check mechanics" if r["submitted_clean"] else "Saved errors") if arm == "human" else (
                "Strict pass" if r["strict"] else "Held")
            label(x+525, y+4, status, 25, "#146252" if status in ("As saved", "Strict pass") else "#a63129", True)
            diagram = info["images"][r["artifact_sha"]]
            file = gallery / "boards" / diagram["filename"]
            if lock.sha(file) != diagram["sha256"]:
                raise ValueError("modified render")
            with TemporaryDirectory() as folder:
                png = Path(folder) / "board.png"
                raster(file.read_text(), png, diagram["width"], diagram["height"])
                with Image.open(png) as image:
                    pic = ImageOps.contain(image.convert("RGB"), (864, 485), Image.Resampling.LANCZOS)
            pen.rectangle((x, y+49, x+864, y+534), fill="#081927")
            page.paste(pic, (x + (864-pic.width)//2, y+49+(485-pic.height)//2))
            q = r["measurements"].get(scope, {})
            def value(axis, scale, method):
                data = q.get("axes", {}).get(axis, {})
                return f"{scale*data[method]['median']:.3g}" if method in data else "—"
            if r["strict"] or (arm == "human" and r["submitted_clean"]):
                dc = value("dc_W", 1e3, "peec")
                rise = value("thermal_rise_K", 1, "steady")
                loops = [v["peec"]["median"] for k,v in q.get("axes",{}).items()
                         if k.split("/")[0]=="loop_H" and "peec" in v]
                ind = f"{loops[0]*1e9:.3g}" if len(loops)==1 else "—"
                label(x,y+548, f"Copper   {dc} mW      Loop   {ind} nH      Board rise   {rise} K", 24, bold=True)
                pitches = ", ".join(str(p) for p in q.get("probe_mm", []))
                label(x,y+588, f"Field pitch   {pitches} mm" if pitches else "No compatible field support")
            else:
                d = r["submitted"]
                label(x, y+548, f"Saved opens   {d['opens']}     DRC errors   {d['errors']}     Mechanical pass   {r['mechanical']}")
                why = " / ".join(k for k in ("submitted netless", "geometric pad disconnection",
                    "submitted mechanical feasibility") if k in r["issues"])
                label(x, y+588, "Held from ranking" + ("   ·   " + why if why else ""))
        if len(arms) % 2:
            x, y = 955, height - 685
            label(x,y,"How to read this comparison",30,bold=True)
            for j,s in enumerate((
                "The same circuit and seed appear in each panel.",
                "Only submitted designs that passed every gate",
                "receive an electrical assessment. The published",
                "layout is a separate as-saved reference.",
                "",
                "Drive inductance concerns a declared loop.",
                "Board rise uses a fixed test load. The full",
                "comparison includes receiver coupling, current",
                "concentration and contact-model uncertainty.",
                "Distinguish differing tradeoffs from wins.",
            )):
                label(x,y+72+45*j,s,26)
        label(32, height-52, "PEEC and thermal medians. A dash marks missing or multiple values. Inspect intervals and coupling in the gallery.", 23)
        suffix = "-second" if second else ""
        page.save(out / f"{board}-{seed}-{scope}{suffix}.png")


def offers(plan, parent_manifest, offers, out, board, seed, parent_arm):
    """Bind independent post-route alternatives under the parent project settings."""
    import lock10 as lock
    parents = lock.read(parent_manifest)
    human, = (r for r in lock.read(plan / "humans.json")
              if r["board"] == board and r["seed"] == seed)
    parent, = (r for r in parents if r["arm"] == parent_arm and
               r["board"] == board and r["seed"] == seed)
    rows = [dict(parent, arm="raw"), human]
    sidecars = lambda hashes: {k:v for k,v in hashes.items() if k != lock.PCB}
    for name in ("first","forecast","compact"):
        file = (offers / "same-rules" / name / "board.kicad_pcb").resolve()
        if not file.exists():
            continue
        receipt = lock.read(offers / (name + ".json"))
        files = lock.hashes(lock.board_files(file))
        if (files[lock.PCB] != lock.sha(offers / name / file.name)
                or receipt["parent_sha256"] != parent["files"][lock.PCB]
                or sidecars(files) != sidecars(parent["files"])):
            raise ValueError("unexpected copper, parent or project settings")
        rows.append(dict(parent, arm=name, id="offer", file=str(file), files=files))
    if len(rows)==2:
        raise ValueError("no eligible files to evaluate")
    lock.seal(rows)
    if out.exists() and lock.read(out)!=rows:
        raise ValueError("refuse to change the offer cohort")
    lock.write(out, rows)
    print(len(rows)-2, "software proposals", lock.sha(out))


def witness(root, out):
    """Summarize a single post-route ablation on shared full field supports.

    Require a single excitation and victim. The compact axis labels drop
    private net names, and therefore cannot represent multiple probes.
    """
    import csv
    from itertools import combinations
    from math import isfinite
    import gates12

    report = gates12.readpacket(root / "judgments.json")
    records = report["records"]
    arms = {r["arm"]:r for r in records}
    if not {"raw", "human"} <= arms.keys() or len(arms) != len(records):
        raise ValueError("one copy per arm, including both controls")
    if len({(r["board"], r["case"], r["seed"]) for r in records}) != 1:
        raise ValueError("mixed ablations")
    axes = {}
    pitches = set()
    for arm, rec in arms.items():
        study = rec["measurements"]["paired"]
        if not (rec["submitted_human"] if arm=="human" else rec["strict"]):
            raise ValueError("held copy")
        if not study["complete"] or study["electric_gaps"]:
            raise ValueError("incomplete ablation")
        pitches.add(tuple(study["probe_mm"]))
        for group, key in [("axes","direction"),("extra","observations"),("electric","electric")]:
            for name, values in study[group].items():
                axis = name if group=="extra" else name.partition("/")[0]
                if group=="extra" and name not in {
                        "copper/maximum_A_mm2","copper/via_peak_A_mm2","copper/via_W",
                        "portion_W/fill_only"}:
                    continue
                table = axes.setdefault((axis,key,name),{})
                table[arm] = values
    if len(pitches)!=1 or len({k[0] for k in axes})!=len(axes):
        raise ValueError("ambiguous probes")
    pairs = {(v["left_arm"],v["right_arm"]):v for v in report["comparisons"]
             if v["scope"]=="paired"}
    def compare(a,b):
        if not a or a.keys()!=b.keys():
            raise ValueError("unmatched contact methods")
        outcomes = set()
        for method, x in a.items():
            y = b[method]
            for q in (x,y):
                if not (isfinite(q["high"]) and 0 <= q["low"] <= q["median"] <= q["high"]):
                    raise ValueError("invalid physical interval")
            if x["high"] < y["low"]:
                outcomes.add("lower")
            elif y["high"] < x["low"]:
                outcomes.add("higher")
            elif x["low"]!=x["high"] or y["low"]!=y["high"]:
                outcomes.add("overlap")
        if {"lower","higher"} <= outcomes:
            return "reversal"
        if "overlap" in outcomes:
            return "overlap"
        return next(iter(outcomes),"equal")
    rows = []
    for (axis,key,name),table in sorted(axes.items()):
        for a,b in combinations(arms,2):
            if (a,b) not in pairs:
                a,b = b,a
            if compare(table[a],table[b])!=pairs[a,b][key][name]:
                raise ValueError("direction replay disagrees")
        for arm, methods in sorted(table.items()):
            for method, v in sorted(methods.items()):
                row = dict(axis=axis,arm=arm,method=method,low=v["low"],median=v["median"],high=v["high"])
                for control in ("raw","human"):
                    row["vs_"+control] = "" if control==arm else compare(methods,table[control])
                rows.append(row)
    with out.open("w",encoding="utf-8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("verified",len(pairs)*len(axes),"paired directions",len(rows),"ranges")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)
    for name, func, keys in [("export", export, ["plan","runs","out"]), ("slots", slots, ["root","runs","out"]),
                             ("plates", plates, ["root","out"])]:
        parser = sub.add_parser(name)
        parser.set_defaults(func=func)
        parser.add_argument("--second", action="store_true")
        for key in keys:
            parser.add_argument(key, type=Path)
    parser.add_argument("--runs", type=Path)
    parser.add_argument("--display", nargs="+")
    parser.add_argument("--scope", choices=["nominal", "paired"], default="paired")
    parser = sub.add_parser("offers")
    for key in ("plan","parent_manifest","offers","out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("board")
    parser.add_argument("seed", type=int)
    parser.add_argument("parent_arm")
    parser.set_defaults(func=offers)
    parser = sub.add_parser("witness")
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.set_defaults(func=witness)
    args = vars(p.parse_args())
    args.pop("func")(**args)
