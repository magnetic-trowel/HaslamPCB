# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently check an efficiency proposal against a screened campaign.

Apply per-group results only to the same campaign. Run serially per board.
Any increase in estimated junction temperature or peak rise blocks promotion.
"""

import argparse
import json
from pathlib import Path
import time
from haslam.board.kicad_file import load
from haslam.stage.options import operating_facts
from haslam.stage.thermal import package_plan, annotate
from stage_synth import source_circuit
from stage_efficiency import dominates
from stage_proof import verify


def check_heat(before, after):
    if before["state"] != "estimated" or after["state"] != "estimated":
        raise ValueError("missing coupled solve")
    if (
        after["junction_C"] > before["junction_C"]
        or after["peak_rise_K"] > before["peak_rise_K"]
        or after["solved_rails"] < before["solved_rails"]
        or after["excess_K"] > before["excess_K"]
    ):
        raise ValueError("thermal regression")


def check(path, candidate, dest):
    t = time.monotonic()
    data = json.loads(path.read_text())
    src = Path(data["board"])
    m = json.loads(candidate.read_text())
    if m["source"]["board"] != str(src):
        raise ValueError("source mismatch")
    (g,) = [i for i, r in enumerate(data["groups"]) if r["cells"] == m["cells"]]
    (prior,) = [x for x in data["modules"] if x["cells"] == m["cells"]]
    if not dominates(prior, m) or m["path_screen"]["state"] != "estimated" or m["escapes"] != prior["escapes"]:
        raise ValueError("not comparable")
    dest.mkdir(parents=True, exist_ok=True)
    doc = dest / "trial.json"
    doc.write_text(json.dumps(dict(data, modules=[m])))
    (proof,) = verify(doc, dest)
    if proof["group"] != g or any(proof[k] for k in ("opens", "errors", "narrow")):
        raise ValueError("independent geometry check failed")
    full = source_circuit(src, load(str(src.parent / "stage.work" / src.name)))
    full.path = str(src)
    start = time.monotonic()
    after = annotate(m, m["source"]["stage_board"], package_plan(full, operating_facts(src)))
    before = prior["thermal"]
    check_heat(before, after)
    return dict(proof=proof, module=m, elapsed_s=time.monotonic() - t, thermal_s=time.monotonic() - start)


def apply(path, dest, results):
    data = json.loads(path.read_text())
    old = path.parent / "proof.json"
    checks = json.loads(old.read_text())
    by = {r["proof"]["group"]: r for r in results}
    if len(by) != len(results):
        raise ValueError("duplicate offer")
    for g, r in by.items():
        rec = data["groups"][g]
        if rec["cells"] != r["module"]["cells"]:
            raise ValueError("wrong cell group")
        (idx,) = [i for i, m in enumerate(data["modules"]) if m["cells"] == rec["cells"]]
        data["modules"][idx] = r["module"]
        rec["choice"] = r["proof"]["choice"] = "trunk"
    checks = [by[r["group"]]["proof"] if r["group"] in by else r for r in checks]
    data["thermal_profile"]["incremental_check_s"] = sum(r["elapsed_s"] for r in results)
    data["thermal_profile"]["incremental_thermal_s"] = sum(r["thermal_s"] for r in results)
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "proof.json").write_text(json.dumps(checks))
    (dest / "stage.json").write_text(json.dumps(data, allow_nan=False))
    screened = json.loads((path.parent / "screened.json").read_text())
    keep = {tuple(x["cells"]) for x in screened["modules"]}
    (dest / "screened.json").write_text(
        json.dumps(
            dict(
                data, modules=[m for m in data["modules"] if tuple(m["cells"]) in keep], failed=screened["failed"]
            ),
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "proposals", "dest"):
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    if a.dest.resolve() == a.root.resolve():
        ap.error("use a fresh directory")
    for i, p in enumerate(sorted(a.root.glob("*/stage.json")), 1):
        results = []
        for file in sorted(a.proposals.glob(f"{i}-*/candidate.json")):
            try:
                results.append(check(p, file, file.parent / "proof"))
            except (ValueError, RuntimeError) as exc:
                print(file.parent.name, str(exc), flush=True)
        apply(p, a.dest / p.parent.name, results)
