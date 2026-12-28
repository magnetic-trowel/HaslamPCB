<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Fresh R9 converter layouts from board requests

These are independent schematic fixtures for a **layout review** experiment. They exercise converter stages derived from the public requests at `31f8fa61825a261a1619ba87ca6af490e801c141`. The generator reads only the specified request text and the in-tree component records. It checks each request's Git blob ID. No answer keys, grading notes, human poses or human tracks enter these fixtures. The separate corpus comparison supplies human references.

The same schematic, package models, board outline and mechanical terminals go to every arm. HaslamSynth generates the electrical connectivity and footprints. HaslamPCB places and routes the free components. The reviewer only sees a saved candidate. KiCad and the full toolchain belong on the benchmark host, leaving the lightweight review workflow independent of KiCad.

| Fixture | Request slug | Nominal active probe | Vendor source | Scope |
| --- | --- | --- | --- | --- |
| `r9aa` pilot | `usb-c-aa-cell-stand-in` | 5 V to 3 V, 1 A | [AP61100](https://www.diodes.com/datasheet/download/AP61100.pdf) | Forced PWM, resistor-selected 1.5 or 3 V, axial tabs and mid-span pigtail. External protective hardware, enclosure and AM reception remain open. |
| `r9coach` holdout | `coach-stay-alive-5v-module` | 15 V track, 14 V rectified to 5 V, 150 mA | [TPS54302](https://www.ti.com/lit/ds/symlink/tps54302.pdf) | Bridge and buck. One DC polarity for the return probe. DCC, storage, 27 V survival and inrush remain open. |
| `r9cap` holdout | `supercap-dregs-five-volt` | 2 V to 5 V, 250 mA | [TPS61022](https://www.ti.com/lit/ds/symlink/tps61022.pdf) | Precharged can, crank open, external enable and mode signal. The 0.9 V corner assumes prior startup. Cutoff, restart and short handling remain open. |
| `r9desk` holdout | `desk-loop-supply-24v-from-usb` | 5 V to 24 V, 50 mA | [TPS61170](https://www.ti.com/lit/ds/symlink/tps61170.pdf) | External Schottky and compensation network, two 19 mm pitch socket contacts. Limiters, source protection, disconnection and stability remain open. |
| `r9stamp` reserve | `stamp-3v3-edge-pad-regulator` | 12 V to 3.3 V, 2 A | [AP63203](https://www.diodes.com/datasheet/download/AP63200-AP63201-AP63203-AP63205.pdf) | 12 mm square, 0.6 mm stackup, five plated half-holes on one pitch row. Height, thermal transfer into the host, transient survival and fabrication process remain open. |

The fixture definitions in `schematics.py` and `contracts.py` record the deliberate engineering choices. Passive ratings, the 2/5/10 ns edge sensitivity cases and nominal efficiencies for DC probes are assumptions. The nominal, slow low-input and fast high-input snapshots are a sensitivity sample. Their combinations do not bound every component or operating condition. The bare board results cannot establish delivered efficiency, EMI compliance or product readiness. Keep these designs out of fabrication.

## Reproduce the inputs

Use a complete HaslamPCB checkout with the native Python environment, KiCad 10, its symbol and footprint libraries and the project's pinned router. Set the usual `HASLAM_KICAD_CLI`, `HASLAM_KICAD_PYTHON`, `KICAD10_SYMBOL_DIR`, `KICAD10_FOOTPRINT_DIR` and `HASLAM_BRIDGE_FREEROUTING`. Run here with `ROOT` pointing to the checkout and `OUT` to a fresh local workspace. Set `CORPUS` to the directory containing the R9 corpus helper `identity9.py`. The pilot used Python 3.12.3, KiCad 10.0.9, Shapely 2.2.0 and Pillow 13.0.0 on Linux.

```sh
export PYTHONPATH="$ROOT/haslam/src:$ROOT/bench/src:$CORPUS"
python -m unittest discover -v
python run.py --root "$ROOT" --out "$OUT" r9aa r9coach r9cap r9desk r9stamp
python run.py --root "$ROOT" --out "$OUT" --existing r9aa --route 9031 9173
python run.py --root "$ROOT" --out "$OUT" --existing r9coach r9cap r9desk --route 9031 9173
```

Keep the last command's logs and boards sealed until the pilot changes are fixed. Leave the reserve unrouted until replication. At that point run the same `--existing` command with `r9stamp` alone. Each attempt has one worker, a 25 s requested placement budget, no placement physics, a 95 s routing budget, two rounds, no router finish and no automatic field recheck. Real elapsed time includes compilation and native work, which can exceed the requested time. Every attempted placement or route writes a result even on failure. Preserve the report counts and actual boards, including incomplete cases. Never select a seed by its later score.

The local `build/` directory retains the full native schematic projects, the round-trip checks and any unwaived warnings. The `data/<fixture>/` directory contains the neutral unplaced reference, input contracts and project rules. The per-seed `board.kicad_pcb` is the filled, routed artifact when available. `operating.json` describes mean probes. `switching.json` records clock evidence, pulse assumptions and corners. `observations.json` separately declares only verified high-impedance divider taps and capacitor-referenced bootstrap followers. An internal divider pin directly on a low-impedance output does not qualify. `loads.json` includes simultaneous return currents with the appropriate signs. A boost with an external rectifier splits its mean switch-node flow between the switch and diode.

Use `identity9.py` from the corpus benchmark on the import path together with `haslam`. Supply the frozen map of historic and current corpus fingerprints. The audit checks terminal-level and footprint equality against the schematic, genuine no-connects, balanced currents, loop directions, fixed references and absence of initial routes. It rejects matches in terminal groups, pin-aware graphs and unlabeled graphs within the explicit comparison set. This screens for duplicates in that set. It cannot establish novelty against every design ever published.

```sh
python audit_briefs9.py "$OUT/data" "$HISTORY_AND_CORPUS" r9aa r9coach r9cap r9desk r9stamp
python -m unittest -v test_brief_roles9 test_neutral_locks9
```

Treat this directory as a source-only reproduction kit. The scripts define the circuit declarations and the small castellated test footprint. Vendor links document operating assumptions. The checkout supplies the request text, component records and build system. KiCad supplies library symbols and footprints at runtime. Keep those generated projects, vendor documents, corpus boards, native logs, private selector records and caches outside version control. They can contain third-party material, absolute paths or service metadata. The source and documents follow the repository's GPL-3.0-or-later and CC-BY-4.0 terms respectively. Apply the project's KiCad library annotations before distributing projects that embed library content.

## Optional matched control for generated routing locks

The host's final-connection stage can lock generated traces and vias. Those locks remain in the original experiment. A **separate** control can let all arms edit that fresh machine copper. Use only a host-generated fixture with its own trusted input hashes and zero routes before placement and after placement. Never invoke this on an incoming user design or use a hash supplied by a treatment arm.

```sh
python neutral_locks9.py "$OUT/data/r9aa/9031"
python neutral_locks9.py "$OUT/data/r9aa/9031" --new-directory "$CONTROL" --authorize-generated-locks "$PIN"
```

If the original routed export is archived elsewhere, pass the same `--routed` path in both calls. First audit the evidence and independently freeze the printed `authorization_sha256` as `PIN`. The digest covers start, placed, routed and final board hashes, project rules, the route and placement reports, the manifest of fixed interfaces and exact route UUIDs. The helper refuses authored routes, protected items, ambiguous repair provenance or a different digest. It creates a new directory, leaves the original board and all component locks in place, and verifies identical copper geometry and a text difference confined to the identified route flags. Independently refill and recheck both boards before running the matched arms.

The campaign host can also attest an **unchanged copy** when a board has additional pre-existing locked graphic footprints. They must be pad-free drawings on silk, fabrication or documentation layers only. A reference string alone cannot establish this. Each declared interface must still be physically locked and the placement report must name exactly the declared set. Compare raw KiCad object hashes and independently parsed geometry hashes for every locked footprint across the start, placed, routed and saved snapshots. These cover UUIDs, poses, properties, graphic layers and individual drawing identities.

In this mode no route or zone may be locked anywhere. The start and placed snapshots must have no prior tracks, vias, copper artwork or filled zones. An unfilled host plane outline is allowed. The attestation records `unchanged_art`, the locked object hashes and the verified drawing layers. The helper bypasses the route writer, checks the board's byte digest and reports `copied_unchanged`. This path cannot authorize any lock release. Missing physical locks, altered drawings, electrical features inside extra footprints or unresolved identities fail preflight. The ordinary authorization and its original hashes remain unchanged for exact declarations.

## Independent pilot diagnostics

```sh
python pilot_parity9.py "$PILOT1" "$PILOT2" --arm r8-01 --arm r9-00 --cache "$CACHE" --output "$REPORT"
```

Pass the later arm names with repeated `--arm`, or omit that flag to include every completed trial group. Each directory needs `inputs.json`, `starts/`, and the corresponding arm results. The tool checks all saved boards against the original input and project rules, including failed ordinary proposals and human references where available. It reports the host's actual fallback separately. Matching geometry keys identify repeats despite regenerated KiCad item IDs.

The geometric diagnostic reports feedback trace length, minimum in-plane gap, broadside overlap and the dimensionless integral of trace length divided by local coplanar edge gap. It uses the actual KiCad zone refill, evaluates both switch-only and switch-plus-bootstrap exposure, and records the change between 50 µm and 25 µm midpoint integration steps. Pads and vias contribute their planar footprints. The model omits shielding, vertical wall coupling, high-frequency voltage division and magnetic cancellation. It locates possible coupling problems and cannot predict noise voltage. Keep these axes separate from conduction and switching loss. Confirm finalists with independent physical extraction.

## Frozen selectors and resource accounting

Set `CAMPAIGN` to the campaign working directory, `CHOICES` to its frozen selector subdirectory name, and `R8` and `R9` to the two exact arm directory names. Keep these reports in a private output directory. Use a new cache for independent checking or when upgrading KiCad or its Python bindings. All commands read saved work. Only the native geometry diagnostic calls KiCad.

```sh
python selection_audit9.py "$CAMPAIGN" --select "$CHOICES"
python pilot_parity9.py "$CAMPAIGN" --select "$CHOICES" --cache "$CACHE" --output "$OUT/parity.json"
python costs9.py "$CAMPAIGN" --select "$CHOICES" --r8 "$R8" --r9 "$R9" --require-retry --output "$OUT/costs.json"
python advice_audit9.py "$CAMPAIGN/$R9" --output "$OUT/advice.json"
```

- The evidence audit rereads the actual blinded requests and saved candidates. It checks hashes, eligibility menus, source geometry, verbatim assisted instructions, measured tables and switching snapshot identity. Independent reconstruction of warning counts and coordinates detects moved issues even when totals stay constant. It checks earlier retry prompts separately. Missing warning details produce a nonzero exit and a coverage count. A historical retry with only aggregate diagnostics can have a fully updated selector and incomplete generation feedback.
- The native audit uses the original project rules on private board copies. Its frozen mode compares every eligible option with the exact machine start, including pose, anchor, lock, pad, net, outline and stack parity. It reports absent courtyards, overlaps after a 5 µm courtyard inset and outlines exceeded. Inspect these findings separately from connectivity. A screen of two-dimensional courtyards cannot guarantee enclosure or assembly fit. The audit includes rejected first edits and human references only in the earlier unfiltered mode.
- The cost report counts the common first edit once in the campaign and again within each independent standalone estimate. Cached input and reasoning tokens are subsets. Host stages may run native workers concurrently. Their nested timings are kept separate. Summed service seconds measure serialized work. Peak RSS refers to a local child process. The total excludes replaced selector submissions, unrelated pilot runs and remote machine memory.
- The advice audit pairs proposed actions with the measured trial by ID. It distinguishes the original proposal from the host's automatic recommendation. The blind selector can still choose a different option. For an alternate choice, reload the actual saved file before following a location or identifier from an earlier measurement. See [the development notes](R9_ADVICE.md) for pilot-specific caveats.


## Static comparison from saved boards

Use `python render9.py panels.json plate.png` with the full HaslamPCB Python environment, Pillow and DejaVu Sans. PNGs and the hash audit can be regenerated without running KiCad. Resolve acceptance and refill status first. This tool reads the saved geometry only. The caller supplies the decision and caption for each panel. A rejected proposal and the retained candidate are different snapshots.

```json
{
  "title": "Adapter layouts",
  "subtitle": "Shared schematic and starting route",
  "focus": ["C1.1", "U1.3", "U1.2", "C1.2"],
  "zoom_title": "Input loop contacts",
  "panels": [
    {"path":"start/board.kicad_pcb", "arm":"Start", "status":"Baseline", "caption":"Fresh automatic route."},
    {"path":"trial/board.kicad_pcb", "arm":"Review", "status":"Conditional", "caption":"Electrical verification pending."}
  ]
}
```

Give one to six boards on the same layer stack. Paths resolve relative to the JSON specification. Pin each panel with the board file's optional `sha256` for archival comparisons. Omit `focus` to disable detail crops or override it per panel with the relevant terminal list. The renderer adds detail at a common scale when the terminals occupy a sufficiently small part of each layout. White outlines identify these pads. The detail represents the declared terminals and does not infer a current trajectory.

The full PNG, `plate-small.png` and `plate-audit.json` report the corresponding views, labels, layer names, drill counts, fill warnings, scales and source hashes. No source paths are copied to the audit. Keep input manifests private if they contain local paths. Run `python -m unittest -v test_render9` to exercise the hole cutouts, label collision rules and snapshot guards.
