<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# haslambench setup: options, containers, disk

Scope: what `bench/scripts/setup.sh` installs and its options, the route without sudo, other operating systems. Not here: the short version and a first run -> [README](README.md).
Keys: setup.sh, `--kicad container`, `--3d`, `--no-fork`, `--no-freerouting`, `--all`, `--dry-run`, `HASLAM_HOME`, `env.sh`, Apptainer, `HASLAM_KICAD_WRAP`, `HASLAM_KICAD_PYTHON`, `HASLAM_FREEROUTING`, haslam-freerouting.pin, `HASLAM_KICAD_THREADS`, `KICAD_APT_VERSION`

## Options and what is installed

- KiCad with sudo on Ubuntu: `kicad kicad-symbols kicad-footprints` from the KiCad 10 PPA, no recommends; `--3d` adds `kicad-packages3d` (~5 GB; `kicad-cli pcb render` shows bare pads without it). `KICAD_APT_VERSION=10.0.8` pins the package; otherwise the PPA's newest is installed and `haslambench doctor` warns when it is not in `KICAD_TESTED_VERSIONS` (`bench/src/haslambench/tools.py`): then run `pytest haslam/tests/test_board_dru_check.py` (passed on 10.0.7 and 10.0.8) and add it.
- `$HASLAM_HOME/env.sh` (sourced by the venv's activate script): `HASLAM_KICAD_WRAP` (empty for a native KiCad) and, for the container set-up, `APPTAINER_BIND` (the checkout); `HASLAM_KICAD_PYTHON` (KiCad's own Python, e.g. `/usr/bin/python3`: the PATH `python3` may be another interpreter without `pcbnew`) for a native KiCad; `KICAD10_SYMBOL_DIR`/`KICAD10_FOOTPRINT_DIR` (haslamsynth reads them) in both.
- Freerouting: upstream 2.5.0 (explicit use only), and the magnetic-trowel fork at the ref in `bench/freerouting.ref` (`2f6c369`, the fork main's control runs, [experiment-tiers](../docs/topics/verification/experiment-tiers.md#the-control-is-main); it equals `CONTROL_FORK` in `tools.py`) built with `tools/research/routing/install_freerouting_fork.sh` and pinned in `$HASLAM_HOME/haslam-freerouting.pin`; an existing pin to another build is kept, with a note. The build needs git and network (Gradle fetches JDK 25; ~2-5 min), runs one Gradle worker (Maven Central answers parallel fetches with 429), retries rate-limited downloads (a transient "Plugin ... was not found" is one) and exits non-zero with the reason when the build fails; with no Java 17+ to start Gradle it first downloads a Temurin JDK 25 into `$HASLAM_HOME/jdk-25` (300 MB). `--no-fork` skips it. The jar is not byte-reproducible (build date): its sha256 differs per build of the same ref.
- `--no-freerouting`: doctor's `freerouting` FAIL is expected and setup still exits 0; any other FAIL makes it exit 1.
- Time and disk, fresh unprivileged account, container path (2026-11-26, 4 shared CPUs): 8 min. `$HASLAM_HOME`: KiCad image 2.5 GB, Apptainer, Freerouting 2.5.0 and the fork build 160 MB each, the fork's source `src/freerouting` 3.2 GB (blobless clone; a full clone is 4.7 GB); `~/.gradle` 0.8 GB. The source and `~/.gradle` are only needed to build another ref: delete them if disk is tight.

## Without sudo

The same script works:
- KiCad runs from the official `kicad/kicad:10.0.7` image, unpacked into `~/.cache/haslambench` (~2.5 GB). It needs no root and no `/dev/fuse`. The image has the symbol and footprint libraries but no 3D models (`--3d` applies to apt only), so `render.sh` shows bare pads.
- It uses an installed Apptainer or Singularity. Without one, it installs Apptainer 1.5.4 rootless into `~/.cache/haslambench/apptainer` (~160 MB) with Apptainer's own `install-unprivileged.sh`, which unpacks EL8 RPMs. Python stand-ins replace `rpm2cpio` and `cpio` if they are missing.
- The rootless install needs x86_64 and unprivileged user namespaces. Check with `unshare -Ur true && echo ok`. Ubuntu 22.04 allows them by default; 24.04 blocks them unless an admin relaxes `kernel.apparmor_restrict_unprivileged_userns`.
- If `python3-venv` is missing, the venv comes from `uv` on `PATH` or in `~/.local/bin`. The script never installs uv (its installer is unpinned code): with neither, it stops and names the command to install uv yourself.
- Freerouting, the venv and `env.sh` all live in your home directory. Set `HASLAM_HOME` to put the large files on another disk.
- `source bench/.venv/bin/activate` picks up the KiCad wrapper. Force this route with `--kicad container`.
- The container sees `$HOME`, `/tmp` and the current directory. For a `--workdir` elsewhere, export `APPTAINER_BIND=/that/path`.

## Other systems

Point `HASLAM_KICAD_CLI` / `HASLAM_KICAD_PYTHON` at KiCad 10. Both accept a command with a wrapper, e.g. `flatpak run --command=kicad-cli org.kicad.KiCad`, or use `HASLAM_KICAD_WRAP` as a prefix for both. The container set-up points `HASLAM_KICAD_WRAP` at `kicad-exec`, which shows KiCad only the CPUs a job may use (`HASLAM_KICAD_THREADS`, else the queue's `HASLAMQ_CPUS`, else `nproc`; `HASLAM_KICAD_THREADS=0` turns the cap off): KiCad otherwise starts one thread per CPU on the machine. The Python must be able to `import pcbnew`. Freerouting is the build named by `HASLAM_FREEROUTING` (a binary or JAR; the JAR needs Java 25), else the one pinned in `$HASLAM_HOME/haslam-freerouting.pin` (the magnetic-trowel fork, the same pin the bridge uses); with neither, runs stop with an error. Nothing picks the newest install. Run `pytest bench/tests` to check the install.
