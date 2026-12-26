# haslambench

Benchmark harness for automated and LLM-driven KiCad placement and routing. It
fetches real boards from a manifest, turns them into route and place tasks, runs a
method (an "adapter") on each task k times, and scores every attempt by re-opening
the saved board with `kicad-cli` under the board's own rules. Design rationale:
[docs/topics/verification/harness.md](../docs/topics/verification/harness.md).

**The headline task is `joint-fixed`**: from the circuit, the board outline and the fixed mechanical interface
(connectors, mounting holes, user controls), place and route the whole board, pours and planes included. A task
gives only what is truly given: the outline, keepouts and rule areas, the design rules, the anchored and fixed
parts, antenna radiator copper and copper that connects nothing (no net, or a net no pad carries); the human placement and copper are the reference it is
scored against, never part of the input (task spec 12). Beating the human (fewer DRC errors, say) counts as better.
`route` (the human placement, no copper) and `place` / `place-fixed` (no copper) are diagnostics for the router
alone and the placer alone. Reports list `joint-fixed` first.

## Setup (Ubuntu 22.04/24.04)

```bash
git clone https://github.com/magnetic-trowel/HaslamPCB
cd HaslamPCB
bench/scripts/setup.sh          # KiCad 10 + symbol/footprint libraries, the Freerouting fork (pinned), bench/.venv
                                # --all: also haslam/.venv and the synth venv (docs/agents/design-a-board.md)
                                # --dry-run: print the installs, write env.sh only (bench/tests/test_setup.py)
source bench/.venv/bin/activate
haslambench doctor              # ok/WARN/FAIL per tool; WARN on an untested KiCad version or missing libraries
                                # --pipeline: the design pipeline's pieces (venvs, KiCad libraries, env.sh) must pass
```

What setup does, and its options:
- KiCad with sudo on Ubuntu: `kicad kicad-symbols kicad-footprints` from the KiCad 10 PPA, no recommends; `--3d` adds `kicad-packages3d` (~5 GB; `kicad-cli pcb render` shows bare pads without it). `KICAD_APT_VERSION=10.0.8` pins the package; otherwise the PPA's newest is installed and `haslambench doctor` warns when it is not in `KICAD_TESTED_VERSIONS` (`bench/src/haslambench/tools.py`): then run `pytest haslam/tests/test_board_dru_check.py` (passed on 10.0.7 and 10.0.8) and add it.
- `$HASLAM_HOME/env.sh` (sourced by the venv's activate script): `HASLAM_KICAD_WRAP` (empty for a native KiCad) and, for the container set-up, `APPTAINER_BIND` (the checkout); `HASLAM_KICAD_PYTHON` (KiCad's own Python, e.g. `/usr/bin/python3`: the PATH `python3` may be another interpreter without `pcbnew`) for a native KiCad; `KICAD10_SYMBOL_DIR`/`KICAD10_FOOTPRINT_DIR` (haslamsynth reads them) in both.
- Freerouting: upstream 2.5.0 (explicit use only), and the magnetic-trowel fork at the ref in `bench/freerouting.ref` (`2f6c369`, the fork main's control runs, [experiment-tiers](../docs/topics/verification/experiment-tiers.md#the-control-is-main); it equals `CONTROL_FORK` in `tools.py`) built with `tools/research/routing/install_freerouting_fork.sh` and pinned in `$HASLAM_HOME/haslam-freerouting.pin`; an existing pin to another build is kept, with a note. The build needs git and network (Gradle fetches JDK 25; ~2-5 min), runs one Gradle worker (Maven Central answers parallel fetches with 429), retries rate-limited downloads (a transient "Plugin ... was not found" is one) and exits non-zero with the reason when the build fails; with no Java 17+ to start Gradle it first downloads a Temurin JDK 25 into `$HASLAM_HOME/jdk-25` (300 MB). `--no-fork` skips it. The jar is not byte-reproducible (build date): its sha256 differs per build of the same ref.
- `--no-freerouting`: doctor's `freerouting` FAIL is expected and setup still exits 0; any other FAIL makes it exit 1.
- Time and disk, fresh unprivileged account, container path (2026-11-26, 4 shared CPUs): 8 min. `$HASLAM_HOME`: KiCad image 2.5 GB, Apptainer, Freerouting 2.5.0 and the fork build 160 MB each, the fork's source `src/freerouting` 3.2 GB (blobless clone; a full clone is 4.7 GB); `~/.gradle` 0.8 GB. The source and `~/.gradle` are only needed to build another ref: delete them if disk is tight.

**Without sudo** the same script still works:
- KiCad runs from the official `kicad/kicad:10.0.7` image, unpacked into `~/.cache/haslambench` (~2.5 GB). It needs no root and no `/dev/fuse`. The image has the symbol and footprint libraries but no 3D models (`--3d` applies to apt only), so `render.sh` shows bare pads.
- It uses an installed Apptainer or Singularity. Without one, it installs Apptainer 1.5.4 rootless into `~/.cache/haslambench/apptainer` (~160 MB) with Apptainer's own `install-unprivileged.sh`, which unpacks EL8 RPMs. Python stand-ins replace `rpm2cpio` and `cpio` if they are missing.
- The rootless install needs x86_64 and unprivileged user namespaces. Check with `unshare -Ur true && echo ok`. Ubuntu 22.04 allows them by default; 24.04 blocks them unless an admin relaxes `kernel.apparmor_restrict_unprivileged_userns`.
- If `python3-venv` is missing, the venv comes from `uv` on `PATH` or in `~/.local/bin`. The script never installs uv (its installer is unpinned code): with neither, it stops and names the command to install uv yourself.
- Freerouting, the venv and `env.sh` all live in your home directory. Set `HASLAM_HOME` to put the large files on another disk.
- `source bench/.venv/bin/activate` picks up the KiCad wrapper. Force this route with `--kicad container`.
- The container sees `$HOME`, `/tmp` and the current directory. For a `--workdir` elsewhere, export `APPTAINER_BIND=/that/path`.

Other OSes or setups: point `HASLAM_KICAD_CLI` / `HASLAM_KICAD_PYTHON` at KiCad 10. Both accept a command with a wrapper, e.g. `flatpak run --command=kicad-cli org.kicad.KiCad`, or use `HASLAM_KICAD_WRAP` as a prefix for both. The container set-up points `HASLAM_KICAD_WRAP` at `kicad-exec`, which shows KiCad only the CPUs a job may use (`HASLAM_KICAD_THREADS`, else the queue's `HASLAMQ_CPUS`, else `nproc`; `HASLAM_KICAD_THREADS=0` turns the cap off): KiCad otherwise starts one thread per CPU on the machine. The Python must be able to `import pcbnew`. Freerouting is the build named by `HASLAM_FREEROUTING` (a binary or JAR; the JAR needs Java 25), else the one pinned in `$HASLAM_HOME/haslam-freerouting.pin` (the magnetic-trowel fork, the same pin the bridge uses); with neither, runs stop with an error. Nothing picks the newest install. Run `pytest bench/tests` to check the install.

## Usage

```bash
M=bench/manifests/candidates.jsonl
haslambench fetch   -m $M -j 8                 # download boards at pinned commits (verifies sha256)
haslambench prepare -m $M -j 8                 # convert to KiCad 10, qualify, build route/place tasks
haslambench run --adapter reference --kinds route,place --probe freerouting -j 8 --name human
haslambench run --adapter freerouting -k 1 --timeout 900 -j 8 --name fr-fork      # the pinned fork; deterministic: one attempt
haslambench report haslam-work/results/human haslam-work/results/fr-fork
```

Everything lives under `--workdir` (default `./haslam-work`): `cache/` (fetched files),
`tasks/<id>/{reference,route,place,place-fixed}/` and `results/<run>/<adapter>/<kind>/<id>/attempt-N/`.
Runs resume: re-running with the same `--name` skips finished attempts.

Useful filters on `fetch`/`prepare`: `--tiers permissive`, `--tags rf,ddr`, `--only id1,id2`,
`--limit N`. On `run`: `--splits A,B` (A ≤ 31 pads, B ≤ 100, C larger), `--all` to include
boards whose human layout is not clean.

## Suites

`bench/suites/*.txt` are board-id lists for `--only @FILE`:
- `haslambench tasks --write-suite FILE` writes the boards that qualified on your KiCad version.
- `qualified-kicad-10.0.7.txt`: the 112 manifest boards that qualified on KiCad 10.0.7.
- `pcbworld-d3{a,b,c}-test.txt` are PCBWorld's D3 eval splits (99 / 10 / 10).

### Experiment-tier suites

How to run an experiment on them: [suites/README.md](suites/README.md).

Four lists for the [experiment tiers](../docs/topics/verification/experiment-tiers.md), plus `merit-213.txt` (the 213
merit boards, an archived regression set). Built by `python3 tools/haslamres/suites.py --tags DIR` (seed 20261120) on
2026-11-20 from the results index (100,968 runs), the board-tag suites and the corpus manifest; the same inputs give
the same lists. Rebuild monthly, with a new seed for the random part.

| suite | boards | 4+ layers | footprints, median (range) | CPU-h per method-run of all | boards with own history |
|---|---|---|---|---|---|
| `sprint-frontier` | 59 | 22 | 61 (14-257) | 14 | 59 |
| `sprint-quality` | 80 | 40 | 64 (17-149) | 26 | 24 |
| `ladder` | 300 | 154 | 80 (5-400) | 198 | 94 |
| `canary` | 28 | 20 | 476 (195-2056) | 30 | 22 |

- Shared rules: one board per owner (the account of the board's repository in the corpus manifest), and no owner
  shared between the two sprint suites and the ladder. Human-clean: tag `human_drc_errors.clean` and a prepared task
  whose human layout is clean and complete (`usable_with_reference`).
- `sprint-frontier`: 48 boards that responded in past two-arm A/Bs (open connections differed in at least a third of
  3+ board-seed pairs; mean 0.73), ranked by response per CPU-hour, at most 0.5 CPU-h per run and 400 footprints, a
  quarter with 4+ layers; plus 12 boards drawn at random from the same cost and footprint range. All have run as
  route and place tasks. Built with 60; `acmo0-pedalboard-power-supply-diy-alim10o` was dropped on 2026-12-25 (from
  `merit-500.txt` and `sprint-manifest.csv` too): it has no board outline, in the board file, its archive, an earlier
  revision or its drawings, so every layout has KiCad's `invalid_outline` error and any outline would be invented. A
  rebuild that draws it again must leave it out (feasibility finding `no_board_outline`).
- `sprint-quality`: human-clean, 15-150 footprints, 2 or 4 layers, drawn evenly over the tags `pw_dcdc`,
  `pw_cell_buck`, `dec_rich`, `an_crystal` × layer count.
- `ladder`: human-clean, drawn evenly over six footprint bands (5-20, 21-50, 51-100, 101-150, 151-250, 251-400) ×
  (under 4 layers, 4+); 79 boards have over 150 footprints.
- `canary`: the 10 merit boards over 1,000 pads and the 18 human-clean boards over 400 footprints.
- CPU-h: the sum of each board's mean CPU-h per method-run in the index (corpus sweeps and the human reference left
  out); a board without history gets the mean of its footprint band. This mixes cheap and costly methods. At the
  rates of the restart-wrapped `s2-merit213` controls, one seed of `sprint-frontier` is about 54 CPU-h (bridge) or
  69 (staged place-and-route); `haslamres exp create` prints the estimate it uses.

### Mechanism suites and coverage

- `suites/mech/<name>.txt`: one list per mechanism and per standard kind of circuit (54: `bga` and its ball-count and pitch
  bands, `fine-pitch`, `diffpairs`, `buck`, `pours`, `usb`, ...), for experiments on that mechanism:
  [suites/mech/README.md](suites/mech/README.md). Built by `python3 tools/haslamres/mechsuites.py --tags DIR`.
- [suites/COVERAGE.md](suites/COVERAGE.md): per kind, the usable boards, human-clean boards and owners in the corpus and
  the kind's boards in each suite, by size and layer count; the holes. Built by `python3 tools/haslamres/suite_coverage.py --tags DIR`,
  which also writes `sprint-quality-additions.txt` and `ladder-additions.txt`: boards of kinds the two suites held
  too few of. They are separate lists; the original suites are unchanged.

### Reproducing PCBWorld's routing baseline

PCBWorld's D3 boards are PCBench boards run through PCBWorld's own chain: KiCad 5→9.0.8 conversion, DRC repair, guide generation. Build them with that chain, then import them:

```bash
# in a PCBWorld checkout (https://github.com/LGAI-Research/PCBWorld); builds its KiCad engine
export PCBWORLD_DATA_ROOT=$PWD/var/datasets
bash tools/quickstart/prepare_pcbench.sh --workers 16
# back in this repo
haslambench --workdir haslam-d3 prepare-dir --dir $PCBWORLD_DATA_ROOT/pcbench/exacad_sorted \
  --board-glob processed_v9_guide_v3.kicad_pcb --only @bench/suites/pcbworld-d3a-test.txt --kinds route -j 16
HASLAM_FREEROUTING=<a Freerouting release> haslambench --workdir haslam-d3 run --adapter freerouting --passes 10 -k 5 -j 16 --name fr-release-mp10
```

PCBWorld published Freerouting 2.1.0 `-mp 10` at 0.80 (D3-A) and 0.78 (D3-B) clean-pass @5. Our scoring re-saves boards with KiCad 10 and uses each board's own severities. Expect close but not identical numbers; report both.

## Adapters

| Adapter | What it does |
|---|---|
| `reference` | The human layout: original copper (route) or original placement (place) |
| `noop` | Returns the task input unchanged (lower bound) |
| `freerouting` | Specctra DSN → the pinned Freerouting (the fork, our control; `-mt 1`, analytics off, per-attempt pass schedule, neck-down off, board edge/hole clearances passed, DSN widths clamped to the board minimum) → SES with placement block stripped → import |
| `freerouting-stock` | Same round trip with Freerouting's default settings; for explicit, deliberate use only (stock 2.5.0 is no longer a control) |
| any name + `--command` | External tool; template placeholders `{input} {output} {workdir} {kind} {attempt} {timeout}` |

Example external router: `haslambench run --adapter myrouter --command "python my_router.py {input} {output}"`.
The tool reads `{input}` (a `.kicad_pcb` with its project files beside it) and writes `{output}`.

**Sandbox.** `--command` methods run under bubblewrap (`bwrap`, 0.5 or later):
- no network;
- a private `/tmp`, `/var/tmp` and `/run` (no unix sockets to services outside: the user's systemd and D-Bus, Docker, podman); only the file `/etc/resolv.conf` points to is shown again;
- a home directory that shows only the haslambench tool cache (`HASLAM_HOME`), the current directory and any `--sandbox-ro PATH`;
- the workdir's tasks and results hidden, plus anything in `HASLAM_SANDBOX_HIDE` (colon-separated);
- only the attempt's own work directory writable, plus the method's own step-cache directory: with an absolute `HASLAM_STEP_CACHE`, a subdirectory of it named by the hash of the method's command, so a method replays only its own earlier steps, never another method's (nothing authenticates an entry);
- an environment of only the names in `METHOD_ENV` (`adapters.py`): `PATH`, `HOME`, the locale, the tool locations from `env.sh`, the job settings haslamres pins (`KICAD_CONFIG_HOME`, `JAVA_TOOL_OPTIONS`, `HASLAM_DRC_TIMEOUT`, `APPTAINER_BIND`), `HASLAMQ_CPUS`, `HASLAM_DEADLINE` and the step cache. Credentials and other settings of whoever started the harness stay out; a method's own settings go in its command. `run.json` lists the names (`adapter.sandbox.env`).

A method can't read the human layout it is scored against, download it, or touch other attempts. On timeout the whole sandbox is killed. `--sandbox-net` allows network access, for LLM methods. `--no-sandbox` turns the sandbox off; the report then marks those attempts as unsandboxed.

## Scoring

- **Rebuilt board, reference rules, fresh process.** The scorer never judges the file a method wrote. It rebuilds the board from the task input plus only the changes the task allows:
  - route: the tracks, arcs and vias, copied as KiCad's own re-save of them, plus (score v10) the copper zones the method adds, unfilled, and each pad's own zone connection (`zone_connect`), plus (score v17) the copper graphics it adds on a task net (polygons drawn as power copper);
  - place: each unlocked footprint's position, rotation and side.

  The rebuilt board gets the reference `.kicad_pro`/`.kicad_dru`, zones are refilled, and `kicad-cli pcb drc` runs. Edits to rules, outline, keepouts, the task's zones, other pad properties, layers or nets can't change a score. Rules files a method writes are never read: the output is opened next to the task's own project files.
  - Teardrops, groups and tuning patterns are part of the routing. They are stripped from task inputs and are not transplanted or scored.
- **Integrity (`valid`).** Anything else the method changed is still detected, by comparing KiCad re-saves of output and input with the allowed changes normalized away (`foreign` lists them). Such a result is invalid.
  - Route results must keep placement, pad nets and every other board object, and route only on the board's copper layers and nets.
  - **Added zones** (route, joint and joint-fixed tasks, score v10, v17). A method may pour copper, and since task spec 12 every pour on the board is the method's (the human's are stripped from the inputs). Each added zone must be a copper zone (no rule area or keepout) on the board's enabled copper layers, on a net the task has (no new nets, no net-less zones), and with a unique uuid (KiCad 10.0.7's filler deadlocks on overlapping zones of different nets tied on priority and uuid; with unique uuids it breaks priority ties by uuid, the same way on every fill). Violations make the result invalid (`integrity.zones`, reasons in `zone_problems`). A zone is judged by the copper it fills (v17): KiCad clips the fill to the board outline less the edge clearance and knocks out rule areas that forbid pours, and DRC checks the refilled copper (clearances, edge clearance, `items_not_allowed` in keepouts), and where zones of different nets overlap the filler knocks the winner out of the other with clearance, so an outline drawn past the board edge, across a no-pour keepout or over another net's zone at equal priority is legal, as human pours are drawn, and so is a pour on a board whose Edge.Cuts do not chain into a closed outline (KiCad fills and checks against the outline it infers; v10 to v15 refused all four). The zones the task gives (rule areas, keepouts, net-less copper, antenna radiators) must stay exactly as given. Fills a method writes are ignored: DRC refills every zone, and the uncapped unconnected count fills them too, at start and end alike. Give new zones explicit pad-connection settings (clearance, thermal gap, spoke width) rather than relying on board defaults. No count or area cap; refilling many zones counts against `HASLAM_DRC_TIMEOUT` like anything else. In joint tasks the placement half ignores added zones and pads' zone connection (placement legality is judged on the placement alone); the routing half transplants and checks them onto that placement as in a route task.
  - **Added copper graphics** (route, joint and joint-fixed tasks, score v17). A board-level shape on an enabled copper layer on a task net is routing, transplanted like a track (`graphics_added`; human power copper is often drawn this way). One without a net, or on a new net or another layer, is a foreign change.
  - Place results must keep pad nets and every non-pose property (since score v18 the visible Reference and Value labels of the placed parts may move and turn; hiding, resizing or re-layering one, or taking it off the board, stays a foreign change), leave anchored footprints where they are (locked ones, and ones carrying Edge.Cuts, which are part of the board outline), and not add or remove footprints or copper.
- **Copy check.** `copy` reports how much of the output reproduces the human layout exactly: tracks to 1 µm, or poses to 1 µm and 0.01°; and `copy.zones`, added zones whose outline overlaps a human zone on the same net and a shared layer with IoU ≥ 0.8, except pours over the whole board (IoU ≥ 0.8 with the outline the task gives; counted as `whole_board`): anyone pouring ground makes those; and `copy.graphics`, added copper graphics identical to a human one but for the uuid. `suspect_copy` flags at least 20 tracks and 60% matching, at least 5 parts and 50%, or any copied zone or graphic. It is report-only until calibrated on real methods. The sandbox is the enforcement.
- **Route metrics.**
  - `clean`: valid, 0 unconnected, 0 error-level DRC violations of the method's own. Severities come from the board's own project; library-environment checks are excluded.
  - **Own and inherited violations** (score v16). A violation the task input already has is the input's, not the method's: matched against the input's own DRC report (`drc.json`, written by `prepare` beside each task input) by type and the uuids of its items. Uuids, not positions: the scorer rebuilds every output from the task input, so each input object keeps its uuid, and a match needs no distance tolerance. In route tasks the placement is the input's (integrity), so any matched violation is inherited; where parts move (place, joint, the probe), only violations no placement can change are: inside one footprint, of locked parts and the board, or of the board alone (`tools.rigid_violation`). Inherited errors are left out of `errors`, `errors_by_type`, placement errors, `clean` and `legal`, and reported as `errors_inherited` / `errors_by_type_inherited` (`placement_errors_inherited` on the placement half). The strict DRC is matched against the input under the same strict profile (`drc-strict.json` beside the input, measured once). `shorting_items` between items that carry no net at all (KiCad: "nets <no net> and <no net>", e.g. an imported layer-marker text on net-less copper) join no two nets: dropped, counted in `netless_shorts`. `placement_errors_beyond_human`: the method's own placement-type errors the human layout's DRC does not have, item by item (haslamres `legal_h`). A DRC report lists at most 199 violations per type (499 for some types): a type at that cap in the output is never inherited, since its unlisted violations may be the method's, and its count stays a lower bound (`drc_capped`).
  - `completion`: share of start-of-task unconnected items now routed.
  - `wl_ratio`: track length relative to the human layout.
  - `via_delta`: via count minus the human layout's.
- **Place metrics.**
  - `legal`: valid, no courtyard, clearance, edge-clearance, hole or keepout errors, and no footprint with more pad centres outside the board outline than the same footprint has in the human placement. Edge connectors may overhang as far as the designer's do. Errors inside one footprint (score v13) or among locked parts only (v14) are reported (`placement_errors_library`, `placement_errors_locked`), not judged; a footprint is known by its reference only where no other footprint holds it, so errors among parts sharing one (`REF**`, logos) are judged (v15).
  - `hpwl_ratio` relative to the human placement.
  - With `--probe freerouting`, the rebuilt placement is routed by a fixed router and scored like a route result, Cypress-style. An external router can be the probe: `--probe NAME --probe-command TEMPLATE` (or `probe=NAME,probe_command=TEMPLATE` in an `--arm`, without commas), run sandboxed as a route method.
- **Joint metrics** (`--kinds joint`: place and route in one output, from the place task's input).
  - The output's footprint poses are rebuilt into the place input. Placement integrity and `legal` are judged on that placement alone.
  - Its tracks and vias are then rebuilt onto that placement and scored like a route result.
  - Valid only if both parts are; `clean` also requires `legal`.
  - Baselines: `reference` (the human layout) and `human-freerouting` (Freerouting on the human placement).
- **Place-fixed tasks** (`--kinds place-fixed`, and `joint-fixed` for place and route from its input). A place task frees every unlocked footprint, the connectors and mounting holes too, so a placer can beat the human on wire length with a board that no longer fits its enclosure or cables. Place-fixed keeps the board's mechanical interface at the human pose, locked in the input, so it is scored exactly like a locked footprint (`locked_moved`); everything else is placed. Scoring and baselines are those of `place` and `joint`.
  - Fixed: connectors (USB, pin headers and sockets, JST/Molex/FPC/FFC, terminal blocks, barrel and audio jacks, RF, SD/SIM and card-edge slots, wire pads); mounting (screw holes, standoffs, fiducials, all-NPTH footprints); user-facing parts (switches, keyboard key switches such as Cherry MX, Kailh/Choc and Gateron, buttons, panel pots and encoders, displays, through-hole, light-pipe and LED-bar indicators, buzzers and speakers).
  - Free (the user's choices on borderline parts): programming and debug headers (JTAG, SWD, ISP/ICSP, PDI/UPDI, Tag-Connect, debug or prog in the name, value, description or reference, or a small header whose signal nets are one such interface), SMD LEDs, test points, jumpers and solder bridges (also pin headers with a jumper value), batteries and battery holders, trimmers, IC sockets; also net ties, heatsinks and plug-in modules. UART and display headers stay fixed.
  - The rules follow the placement research classifier (`haslam.place.fixed`); on the 112 qualified boards the two fix the same parts on 99 boards.
  - Rules, first match wins (`kicad_scripts/mech_rules.py` documents each, `rules_version` is recorded): exclusions; KiCad library (`Connector*`, `TerminalBlock*`, `MountingHole*`, `Fiducial*`, `Button_Switch*`, `Potentiometer*`, `Rotary_Encoder*`, `Display*`, `Buzzer_Beeper*`, `LED_THT`, connector makers); all pads NPTH; a THT LED name; a passive/diode/IC library, package name or reference (R, C, D, Q, ...) stops the rest; footprint-name patterns; KiCad symbol names as values (`Conn_01x04`, `SW_Push`); reference prefixes (J, P, H, MH, FID, SW, RV, ...) when the footprint fits. A connector that is a programming or debug header is then freed.
  - The task record lists every fixed part with its class and rule (`tasks["place-fixed"].fixed_mech`) and `movable`. `prepare --fixed-overrides FILE` takes `{"<board id>": {"fix": [refs], "free": [refs]}}` and records what it applied. Designer-locked parts and parts carrying Edge.Cuts stay anchored either way.
  - The human placement must also pass the place-fixed round trip. A board that fails it keeps its other tasks; runs skip only its place-fixed and joint-fixed tasks.
- **Degenerate place tasks.** Each place task records `movable`, the number of footprints a placer may move. A board whose parts are nearly all locked is trivially legal. `run --min-movable N` skips place, joint, place-fixed and joint-fixed tasks with fewer than N movable footprints (default 0: none are skipped).
- **Best-of-k** picks the attempt by clean, then completion, errors, track length (PCBWorld's best-potential @k). The report shows `cp1` (attempt 0) and `cpk`.
- **Rescoring.** After a scoring fix, `haslambench rescore RUN_DIR -j N` scores a run's saved outputs (and saved probe routes) again with the current scorer, without re-running the method. Each attempt records the version it was rescored from.
- **Versions.** Every attempt records `score_version` (`SCORE_VERSION` in `score.py`, now 17):
  - v10: route and joint methods may add zones and set pads' zone connection; outputs without either score exactly as v9.
  - v11: `clean_strict` / `legal_strict` / `errors_strict`: also no violation of `STRICT_CHECKS` (shorts, clearance, hole clearance, copper-to-edge, courtyard overlap, rule-area items) whatever the board's project says; equal to `clean` / `legal` unless the project downgrades one.
  - v12: v10 and v11 together; duplicate uuids matched by content on both sides.
  - v13: placement errors (so `legal`, `legal_strict`) count only violations between footprints; those inside one footprint are reported as `placement_errors_library`.
  - v14: violations of locked parts only (with each other, the board edge, zones, keepouts) are input errors, reported as `placement_errors_locked`.
  - v15: a ref two footprints share names neither (their violations are judged).
  - v16: errors are the method's own: violations the task input already has (by item uuid) are `errors_inherited`, and net-less shorts are dropped (`netless_shorts`); see Route metrics.
  - v18: a footprint text's violation belongs to its footprint, and `unresolved_variable` without any item is matched by its text; both kinds of input error were held against the method on 3 boards. No other violation without an item is inherited. A task input without a board outline is not inherited either: it is reported as blocking (`input-blocking.json`), a defective task to repair or drop.
  - v17: added zones judged by their filled copper (outlines past the edge, across a no-pour keepout or over another zone at equal priority are legal; unique uuids still required); copper graphics on a task net are routing. With task spec 12 the human reference's pours and power polygons reach the scorer as added copper and must pass these rules for the board to qualify.
  - v18: a placement may move and turn the visible Reference and Value labels of the parts it places; the rebuilt board carries them where the method put them, so silkscreen checks judge that. An output that leaves its labels alone scores as in v17.

  Place and joint tasks need task spec 14, route tasks 13 (`TASK_SPEC`, `MIN_TASK_SPEC` in `prepare.py`; the per-spec changes are listed there): (spec 14) footprints that are only silkscreen (logos, labels) stay where the designer drew them, unlocked, instead of being staged with the parts; (spec 13) the pads of every input carry the pin types and names of the board's schematic (`pintypes.json` beside the board file, from [pintypes.py](../tools/haslamres/pintypes.py)) where the board file has none, as the physics evaluator reads them; the design rules are the design's own ([below](#design-rules)); and (spec 12) every task starts from the circuit and the outline, so the copper pours and copper graphics on a net are stripped from every input with the routing; rule areas, keepouts, copper without a net or on a net no pad carries, footprint copper and antenna radiator copper (`kicad_scripts/antenna_rules.py`; never a ground or supply rail) are given and kept. Earlier specs: 11 (tasks limited to the copper layers the board uses, `kicad_scripts/layer_plan.py`), 5 (locked footprints and footprints carrying Edge.Cuts stay in place, teardrops are stripped, repeated footprint uuids are made unique, the human layout must pass the round trip), 7-9 (place-fixed and joint-fixed; classifier `RULES_VERSION` 5 since spec 9), 10 (deterministic preparation). `run` and `rescore` stop with an error on tasks of an older spec: re-run `prepare --force` on those task folders.
- **Red-team tests.** `bench/tests/test_redteam.py` runs cheating methods (move parts, delete a keepout, grow the outline, add a layer, shrink pads, swap nets, ship own rules, read or overwrite the reference, use the network) and requires each to be invalid, blocked or ineffective. Add a case for every new cheat found.

## Design rules

A task is judged by the design's own rules (task spec 13). `kicad-cli pcb import` writes no project, so before, a board
imported from Eagle or Altium, or published without its project, ran under KiCad's defaults (0.2 mm clearance and track,
0.5/0.3 mm via, 0.5 mm copper to edge) that nobody chose. `prepare.correct_rules` writes into every folder of the task:

| `origin` | Rules from | `basis` of a change |
|---|---|---|
| `source` | the Eagle (`.brd`) or Altium (`.PcbDoc`) file the board was imported from: `source_pcb` of a fetched board, `source.*` in a corpus folder | `source` |
| `recorded` | the board's `design-rules.json` (a change set, [feasibility check](../docs/topics/architecture/feasibility-check.md#rules-that-are-not-the-designs-haslamfeasibilitymismatch-stated)), where a value had to be inferred; it replaces the reading of the source | `source`, `human_copper` (no file of the design states the rule; its human copper keeps the value) or both joined by `+` |

- Only loosens, never below the fab's finest. `task.json` `design_rules` lists each change with basis, reason and edits
  (key, before, after), the source's stricter rules (`stricter`: Eagle and Altium state several values where KiCad has
  one; not applied) and the human layout's DRC counts before (`original_drc`).
- A source states minimums; the net class's track width and via stay as imported unless a recorded change sets them.
- `design-rules.json` is task data, not in this repository: beside the board for `prepare-dir`; `prepare` looks in
  `--board-facts DIR` (`DIR/<id>/`, default `$HASLAM_RESULTS/boards`, `~/haslam-baselines/boards`), for `pintypes.json` too.
- `--rules original` (`prepare`, `prepare-dir`) gives the task as imported.
- Not read: PADS, Cadstar and Allegro sources, binary Eagle files (version 5 and older), a KiCad 5 `.pro` of a board that
  has one.

## Manifests

`bench/manifests/*.jsonl`, one board per line: `id`, `repo`, `commit` (40-hex),
`pcb_path`, `license` (required), plus `pcb_sha256`, `license_tier`, stats and
`tags`. Boards are never redistributed; only manifests are committed
(CDLA-Permissive-2.0).

- `candidates.jsonl`: the 297-board benchmark set.
- `wide.jsonl` (13,475) and `wide-noncommercial.jsonl` (843): the second sourcing pass,
  see [wide-board-corpus](../docs/topics/data/wide-board-corpus.md). Filter with
  `--tiers` and `--tags` (e.g. `--tags drc-clean`); `host-robots-restricted` marks rows on
  hosts whose robots.txt disallows raw/git paths.
- `pcb_path` may be an Eagle/Allegro `.brd`, Altium `.PcbDoc`, PADS `.asc` or CADSTAR `.cpa`;
  `fetch` converts it with `kicad-cli pcb import` and `pcb_sha256` stays the upstream hash.
- Rows with `archive_sha256` and `commit: null` are downloads (zip, tar or a single file),
  pinned by that hash.

## Known limitations

- KiCad 10 SES import deletes unlocked copper and applies placement. The adapter strips the SES placement block, and route tasks start without copper.
- Freerouting necks tracks down below the board's minimum width near fine-pitch pads and shrinks some to 75% to meet edge clearance; the `freerouting` adapter disables neck-down, but edge-driven shrinking remains (KiCad flags it as `track_width`).
- Freerouting has no seed flag, so best-of-k varies the pass count (`-mp` 10, 20, 30, ...).
- `inside` uses pad centres against the board outline. Courtyard-vs-edge overhang is not checked.
