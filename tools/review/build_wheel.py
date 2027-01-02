# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a standalone wheel from the shared sources with no network access."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "haslam/src/haslam"
MODULES = {
    "": "budget drc_items materials proc",
    "board": "drawings dru_check dru_vocab geom kicad_file model sexpr stackup transform",
    "circuit": "names netlist values",
    "em": "skin",
    "physics": "copper_sheet incremental kernels loop_kernel",
    "place": "legalize problem state writer",
    "review": "__main__ access_guard actions alternatives_brief anchors archive assist attempt bank branch_geometry branch_path branch_vias branch_width charge charge_request checks choices coach commutate compact_width complements concepts contacts contrast copper copper_balance copper_channels copper_followup copper_guarded copper_optimize copper_hybrid copper_joint copper_layers copper_local copper_overlay copper_ports copper_reflow copper_return copper_reuse copper_spread copper_taper copper_transfer crowding dc dc_paths distribute draft drawing eddy edit_exposure edit_preview edit_screen edits electric escape_path exchange exit_capacity evolution families fill_precision fill_preview fills fixed_copper focus focus_probe frontier guarded guide harmonics heat heat_contacts heat_layered heat_mesh heat_sharing intent joint_search layout_cost layout_evidence layout_feedback layout_gap layout_links layout_pickup layout_roles layout_search layout_seat layout_service layout_silk layout_tree loops loss magnetic native_warnings neighbors net_tie neutral open_bridge pad_edges pair pair_access path_search placement placement_fields placement_sheet plane_access plane_paths portfolio probe pulse_array readback realization referee refine reinforce reservations returns rule_inputs selective selection session settle silk_text simulation sketch spectral_axes spokes stage suggest summary switch_area switching trace_paths trade trial_order trial_paths trial_place width_fit witness",
    "route": "arcs copper critical_write land_balance land_model taut_geom tombstone",
}


def stage(dest):
    """Keep the wheel separate from a full haslam install on the same machine."""
    # Lazy imports can evade a basic smoke test. Require an explicit
    # packaging decision for every reviewer module. Never silently ship
    # an unlisted local script or leave out a new runtime dependency.
    declared = {"__init__", *MODULES["review"].split()}
    found = {p.stem for p in (SOURCE/"review").glob("*.py")}
    if declared != found:
        raise ValueError(f"Update the review module list for {sorted(declared ^ found)}")
    shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE")
    shutil.copyfile(Path(__file__).with_name("pyproject.toml"), dest / "pyproject.toml")
    package = dest / "src/haslam_review"
    for folder, names in MODULES.items():
        target = package / folder
        target.mkdir(parents=True, exist_ok=True)
        for name in ["__init__", *names.split()]:
            src = SOURCE / folder / (name + ".py")
            text = src.read_text(encoding="utf-8")
            # Stage only. No edits to shared code or relative imports.
            text = re.sub(r"(?m)^([ \t]*from )haslam(?=\.| )", r"\1haslam_review", text)
            (target / src.name).write_text(text, encoding="utf-8", newline="\n")
    shutil.copytree(SOURCE / "board/dru_vocab", package / "board/dru_vocab")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    out = parser.parse_args().destination.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        stage(tmp)
        env = dict(os.environ, SOURCE_DATE_EPOCH="1704067200")
        subprocess.run([sys.executable, "-I", "-c",
                        "from setuptools.build_meta import build_wheel; build_wheel('dist')"],
                       cwd=tmp, env=env, check=True)
        wheel, = (tmp / "dist").glob("*.whl")
        checksum = sha256(wheel.read_bytes()).hexdigest()
        shutil.copyfile(wheel, out / wheel.name)
        (out / (wheel.name + ".sha256")).write_text(f"{checksum}  {wheel.name}\n", encoding="ascii")
        print(wheel.name, wheel.stat().st_size, checksum)


if __name__ == "__main__":
    main()
