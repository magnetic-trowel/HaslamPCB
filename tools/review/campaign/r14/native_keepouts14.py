# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-read migrated keepouts through the native bindings in a separate process."""
import argparse
import json
from pathlib import Path


def flags(zone):
    return (
        zone.GetZoneName(), zone.GetIsRuleArea(), zone.GetPlacementAreaEnabled(),
        zone.GetPlacementAreaSource(), zone.GetPlacementAreaSourceType(),
        zone.GetDoNotAllowTracks(), zone.GetDoNotAllowVias(), zone.GetDoNotAllowPads(),
        zone.GetDoNotAllowFootprints(), zone.GetDoNotAllowZoneFills(),
    )


def read(path, load):
    board = load(str(path.resolve(strict=True)))
    return sorted(flags(zone) for zone in board.Zones())


def audit(folder, load):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    entry = json.loads((folder / "proof.json").read_bytes())["human"]
    before = read(folder / manifest["boards"]["human"], load)
    after = read(Path(entry["migration"]["path"]), load)
    if before != after:
        raise ValueError(f"native keepout flags changed in {folder.name}")
    return dict(id=folder.name, equivalent=True, total=len(before),
                rule_areas=sum(bool(row[1]) for row in before),
                placement_enabled=sum(bool(row[2]) for row in before))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="+", type=Path)
    args = p.parse_args()
    import pcbnew

    print(json.dumps(dict(version=pcbnew.Version(),
                          checked=[audit(folder, pcbnew.LoadBoard) for folder in args.folders])))
