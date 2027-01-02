# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind field probes measured before normal dispatch to the final grade roster."""
import csv
from pathlib import Path
import sys

import grade21
import grade_confirm
import grade_novel
import dispatch12 as d
from dispatch12 import g, l, p


def proof(work, study):
    root = work/study
    folder = work/"plan"
    if l.sha(folder/"fieldplan.json") != grade21.PLAN or l.digest(g.pin(folder)) != grade21.HEADER:
        raise ValueError("wrong field plan")
    if study == "edit-video":
        prior = work/"both-video"
        source = root/"warm-exclusive.json"
        stamp = {k: l.sha(path) for k, path in dict(
            dispatch=d.__file__, probe=p.__file__, gates=g.__file__,
            warm=grade_novel.__file__, plan=folder/"fieldplan.json",
            manifest=root/"manifest.json", audit=root/"audit.json", controls=prior/"audit.json").items()}
    elif study == "independent-combined2-socket":
        prior = work/"independent-group2-socket"
        source = root/"control-exclusive.json"
        stamp = dict(program=l.sha(grade_confirm.__file__), dispatcher=l.sha(d.__file__),
                     probe=l.sha(p.__file__), manifest=l.sha(root/"manifest.json"),
                     donor=l.sha(prior/"audit.json"), fieldplan=grade21.HEADER)
    else:
        raise ValueError("unknown precomputation")
    saved = g.readpacket(source)
    if saved["code"] != stamp:
        raise ValueError("changed program, roster or parent")
    parents = {rec["job"] for _, rec in g.frozen(prior, prior/"audit.json")}
    children = {rec["job"]: (row, rec) for row, rec in g.frozen(root, root/"audit.json")
                if rec["job"] not in parents}
    seen = set()
    for job, (row, rec) in sorted(children.items()):
        code, cf, _, pitches = p.pages(root, folder, row, rec)
        for pitch in pitches:
            key = job + "-" + str(pitch)
            file = root/job/("probe-" + str(pitch) + ".json")
            info = saved["jobs"][key]
            payload = g.readpacket(file)
            if (payload["binding"] != code or payload["pitch_mm"] != pitch
                    or payload["window_mm"] != cf["window_mm"]
                    or info["result"][2] != pitch or key in seen):
                raise ValueError("wrong probe")
            seen.add(key)
            yield dict(study=study, job=job, pitch_mm=pitch, precompute_sha256=l.sha(source),
                       probe_sha256=l.sha(file), precompute_wall_s=saved["elapsed_s"],
                       seconds=info["seconds"], cpu_s=payload["cpu_s"], peak_KiB=info["peak_kib"],
                       mesh_s=payload["mesh_s"], terminal_s=payload["terminal_s"],
                       electric_s=payload["electric_s"], terminal_error=payload.get("terminal_error"),
                       electric_error=payload.get("electric_error"))
    if seen != set(saved["jobs"]):
        raise ValueError("unaccounted precomputation")


if __name__ == "__main__":
    rows = [r for s in sys.argv[2:] for r in proof(Path.cwd(), s)]
    with Path(sys.argv[1]).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "precomputed field probes")

