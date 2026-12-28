# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
"""Check width predictions by editing disposable KiCad copies and rerunning the full solver."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def edit(path, destination, uid, width):
    import pcbnew
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    board = pcbnew.LoadBoard(str(path))
    track, = (t for t in board.GetTracks() if t.m_Uuid.AsString() == uid)
    if track.IsLocked() or track.GetWidth() >= pcbnew.FromMM(width):
        raise ValueError("unexpected native track")
    track.SetWidth(pcbnew.FromMM(width))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(destination), board)


def drc(path, dest):
    subprocess.run([os.environ["HASLAM_KICAD_CLI"], "pcb", "drc", "--all-track-errors",
                    "--severity-all", "--format", "json", "-o", str(dest), str(path)],
                   check=True, stdout=subprocess.DEVNULL)
    d = json.loads(dest.read_text())
    return dict(errors=sum(x["severity"] == "error" for x in d["violations"]),
                unconnected=len(d["unconnected_items"]))


def main():
    from review_dc import reference
    from haslam.review.__main__ import inspect
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boards", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--widths", nargs="+", type=float, required=True)
    parser.add_argument("--reports", type=Path, help="reuse prior full review JSON with identical inputs")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    for path in sorted(args.boards.glob("*.kicad_pcb")):
        name = path.stem
        base = json.loads((args.reference / (name+".json")).read_text())
        assert sha256(path.read_bytes()).hexdigest() == base["sha256"]
        loads = {k: v["injection"] for k, v in base["cases"].items()}
        if args.reports:
            report = json.loads((args.reports / (name+".json")).read_text())
        else:
            report = inspect(path, loads, pitch=base["pitch_mm"], widths=args.widths, refine=True)
        assert report["board_sha256"] == base["sha256"]
        choices = []
        for net, row in report["results"].items():
            if "error" in row or "error" in base["cases"][net]:
                continue
            assert row["injection_A"] == loads[net] and row["pitch_mm"] == base["pitch_mm"]
            for t in row["width_probe"]["trials"]:
                if "delta_W" in t and t["width_mm"] in args.widths:
                    choices.append((net, t))
        if not choices:
            print(name, "no screened trial", flush=True)
            continue
        # Compare the largest predicted saving per board and any direction reversals.
        best = min(choices, key=lambda p: p[1]["delta_W"])
        for i, (net, t) in enumerate(choices):
            if (net, t) != best and not t.get("sign_reversal"):
                continue
            case = args.out / f"{name}-{i}"
            case.mkdir()
            original = case / "original"
            original.mkdir()
            copy = original / path.name
            for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
                if path.with_suffix(suffix).is_file():
                    shutil.copyfile(path.with_suffix(suffix), copy.with_suffix(suffix))
            before = drc(copy, case/"before.json")
            edited = case / path.name
            subprocess.run([os.environ["HASLAM_KICAD_PYTHON"], __file__, "edit", str(copy), str(edited),
                            t["uuid"], str(t["width_mm"])], check=True)
            for suffix in (".kicad_pro", ".kicad_dru"):
                if copy.with_suffix(suffix).is_file():
                    shutil.copyfile(copy.with_suffix(suffix), edited.with_suffix(suffix))
            after = drc(edited, case/"after.json")
            actual = reference(edited, base["pitch_mm"])["cases"][net]
            assert actual["injection"] == loads[net]
            result = dict(board=name, net=net, trial=t, before=before, after=after, actual=actual)
            if "error" not in actual:
                result["delta_W"] = actual["loss_W"]-base["cases"][net]["loss_W"]
                result["delta_V"] = actual["drop_V"]-base["cases"][net]["drop_V"]
            (case/"result.json").write_text(json.dumps(result, allow_nan=False))
            print(name, net, t["delta_W"], result.get("delta_W"), before, after, flush=True)
        assert sha256(path.read_bytes()).hexdigest() == base["sha256"]


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[1] == "edit":
        edit(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], float(sys.argv[5]))
    else:
        main()
