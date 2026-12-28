# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline installed-wheel replay against review_dc reference fixtures."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter


def deny(event, args):
    if event in ("socket.connect", "subprocess.Popen", "os.system"):
        raise RuntimeError(event)


def replay(root):
    """Use the native edit and full solve records produced by review_width."""
    from haslam_review.review.session import Session
    from haslam_review.review.__main__ import inspect
    from haslam_review.review.summary import present
    from haslam_review.physics import copper_sheet as sheet
    counts = Counter()
    for path in sorted((root/"native-probes").glob("*/result.json")):
        saved = json.loads(path.read_text())
        name, net, trial = saved["board"], saved["net"], saved["trial"]
        ref = json.loads((root/"heat-ref"/(name+".json")).read_text())
        loads = {net: ref["cases"][net]["injection"]}
        original = root/"native"/(name+".kicad_pcb")
        edited = path.parent/original.name
        def hashes():
            return [sha256(p.read_bytes()).hexdigest() for p in (original,edited)]
        before = hashes()
        assert before[0] == ref["sha256"]
        session = Session()
        baseline = session.snapshot(original)
        report = inspect(baseline, loads, widths=[trial["width_mm"]], refine=True)
        prediction = report["results"][net]["width_probe"]["trials"][0]
        assert prediction["uuid"] == trial["uuid"]
        assert before == hashes()
        change = inspect(session.snapshot(edited, previous=baseline.saved), loads, refine=True)
        sheet._solve.cache_clear()
        sheet._mesh.cache_clear()
        assert change == inspect(Session().snapshot(edited, previous=baseline.saved), loads, refine=True)
        assert before == hashes()
        counts["edited"] += 1
        counts["summary_bytes"] += len(json.dumps(present(report)).encode())
        counts["withheld_after"] += int("error" in change["results"][net])
        counts["same_drc_counts"] += int(saved["before"] == saved["after"])
        if prediction["loss_direction"] == "lower_on_both_meshes":
            counts["predicted_lower"] += 1
            assert saved["delta_W"] < 0
        else:
            counts["uncertain"] += 1
    if counts:
        print(json.dumps(counts))


def run(root):
    sys.addaudithook(deny)
    import numpy as np
    from haslam_review.review.__main__ import inspect
    from haslam_review.review.session import Session
    from haslam_review.review.summary import present
    from haslam_review.review.checks import analyze
    from haslam_review.physics import copper_sheet as sheet
    from haslam_review.physics.incremental import quadratures
    counts, timings, err = Counter(), [], []
    for path in sorted((root/"native").glob("*.kicad_pcb")):
        ref = json.loads((root/"heat-ref"/(path.stem+".json")).read_text())
        loads = {k: v["injection"] for k, v in ref["cases"].items()}
        film = ref["film_W_m2K"]
        def verify():
            assert sha256(path.read_bytes()).hexdigest() == ref["sha256"]
        verify()
        sheet._solve.cache_clear()
        sheet._mesh.cache_clear()
        session = Session()
        start = perf_counter()
        board = session.snapshot(path)
        cold = inspect(board, loads, film=film)
        first = perf_counter()
        verify()
        with quadratures():
            warm = inspect(session.snapshot(path), loads, film=film)
            second = perf_counter()
            changed = {n: {p: i*.5 for p,i in values.items()} for n,values in loads.items()}
            half = inspect(session.snapshot(path), changed, film=film)
        timings.append([first-start, second-first, perf_counter()-second])
        assert session.hits == 2 and cold == warm
        verify()
        for n,r in cold["results"].items():
            h = half["results"][n]
            if "error" in ref["cases"][n] and "error" not in r:
                counts["reference_only_failure"] += 1
                print(path.stem, n, ref["cases"][n]["error"], flush=True)
                continue
            if "error" in r:
                assert h["error"] == r["error"]
                counts["withheld"] += 1
                continue
            for key in ("loss_W", "rise_K", "drop_V"):
                assert np.isclose(h[key]*(2 if key == "drop_V" else 4), r[key], rtol=1e-9, atol=1e-12)
            counts["paired"] += 1
            err.append([abs(r[k]/ref["cases"][n][k]-1) for k in ("loss_W", "rise_K")])
        # Explicit synthetic requests exercise geometry without asserting circuit intent.
        stack = list(board.z)
        if len(stack) >= 2 and "GND" in board.pads:
            layers = {l: stack[i-1 if i else 1] for i,l in enumerate(stack)}
            signals = {t.net: dict(reference="GND", layers=layers) for t in board.board.tracks
                       if t.net and t.net != "GND"}
            if signals:
                cold["checks"] = analyze(board, dict(returns=signals), .125, False)
                cold["checks_sha256"] = sha256(json.dumps(signals).encode()).hexdigest()
                for row in cold["checks"]["returns"].values():
                    if "error" in row:
                        counts["return_unknown"] += 1
                    else:
                        assert 0 <= row["uncovered_mm"] <= row["projected_mm"]+1e-8
                        counts["projections"] += 1
                        counts["transitions"] += len(row["transitions"])
        view = present(cold, limit=0)
        assert view["total"] == len(view["findings"])
        json.dumps(view, allow_nan=False)
        verify()
        print(path.stem, flush=True)
    if not timings:
        raise ValueError("no board fixtures")
    print(json.dumps(dict(counts=counts, boards=len(timings),
                          cold_repeat_half_s=np.percentile(timings,[50,95],axis=0).tolist(),
                          max_relative_loss_rise=np.max(err,axis=0).tolist() if err else None)))
    replay(root)


if __name__ == "__main__":
    if not __debug__ or not sys.flags.isolated:
        raise SystemExit("run with -I and assertions enabled")
    run(Path(sys.argv[1]))
