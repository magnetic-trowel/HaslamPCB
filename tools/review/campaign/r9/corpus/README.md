# R9 converter source preparation

This is the optional benchmark builder. Only the evaluator and the editor performing native refill need KiCad. Neither the lightweight review command nor the LLM needs the source archive. Keep all raw designs, local source locators, private histories, generated boards and report paths outside version control.

## Blind split

- Pin each PCB, schematic, project file, child sheet and available license text by SHA-256. Require the published revision in the benchmark manifest or the private public-project locator.
- Exclude earlier projects and exact file hashes from the archive. Also compare the complete physical pin partition, a pin-aware connectivity graph, and an unlabeled graph that ignores net names, reference numbers, passive polarity and placement. Reject on any match. Color refinement can conservatively reject unrelated circuits. It cannot prove a project has never appeared in model training.
- Before placement, export the source schematic with KiCad and require the same component identifiers, symbol UUIDs, values, footprints and connected terminal groups as the layout. Record missing board pin functions, multiple physical lands for one logical pin, and net aliases. Duplicate contacts on different nets are rejected.
- Freeze the component side, outline, user locks, externally accessible parts, mounting and non-electrical artwork. Move all free electrical components to the common center at zero rotation. Remove original tracks, vias and pours and create a fresh ground plane on the back from the outline. Never rank proposals from the human layout.
- Supply the same re-created parent and schematic-derived DC loads to all arms. Keep separate copies of the human project for evaluation only. For comparisons with a human, require exactly matched physical constraints, rules and terminal probes. A failed attempt and a fallback to its input remain separate records.

The first eight source checks covered 221 schematic devices and 482 distinct terminal IDs. The local R1–R8 history contained 61 distinct archived reference files, with 40 pin partitions. A prior reserved source was no longer downloadable. Its known project and file digest are excluded, but its graph was unavailable. The historical screen covers the available experiments and excludes exact graph matches, including renamed versions. Only the named pilots may be examined in development. Keep all other outcomes private until the broader run is frozen.

## Rebuild in a private work directory

Use the full HaslamPCB benchmark environment with the campaign and converter tools on the Python path, and set `HASLAM_KICAD_CLI` to the native CLI. Begin with a writable private work directory. The bundled `history9.json` contains the 61 SHA-256 reference keys and their three placement-independent circuit fingerprints. Its case labels are public campaign aliases or anonymized ordinals. It contains no source geometry. Pass `--history "$ARCHIVE"` to regenerate the same signature format directly from the original campaign archives. Both paths pass the same schema validation before the duplicate checks. The private locator maps each `locator_sha256` in `sources9.json` to the original public repository slug and relative paths named `repo`, `pcb_path`, `sch_path` and `license_path`. Compute its key with SHA-256 of sorted, compact UTF-8 JSON. The Git commit and file digests stay in the public manifest. Missing or modified locators fail closed.

```sh
python source9.py "$REPO" "$WORK" --locators "$LOCATORS"
python source9.py "$REPO" "$WORK" --locators "$LOCATORS" --stage chips
python preflight9.py "$WORK/output/data" "$WORK/preflight.json" --cases chips
```

The first command expects local copies named `raw/<first-nine-PCB-hash-digits>/original.kicad_*` and any declared child sheets or license. Add `--fetch` only to explicitly retrieve missing pins from allowed public sources. Public hardware references outside the main manifest carry a verified license file alongside the local PCB. Review and retain the appropriate original notices before sharing diagrams. The builder never publishes layouts.

Placement uses one worker, seed 9031 or 9173, 25 seconds, connector and mounting locks, no physics guidance and no post-check optimization. Routing uses the same seed, two rounds, 95 seconds, no finish and no post-check optimization. These are internal search budgets. Record actual wall time including initialization, shutdown and queue contention. An external watchdog interrupted some early placement attempts. Use `prepare(..., retry_timeout=True)` only when neither a placement nor a route had been written. This retains the original timeout directory. Never retry a weak result as if it were a missing one.

The review starts are copies, separate from the generated route outputs. Record the source hashes before unlocking anything. Use the neutral-lock helper on each seed directory to check the placed board, router report, routed objects and original source locks. Only authorize a generated lock normalization with its exact provenance digest and a fresh destination. Refill the copy with the source project and restore the project bytes after any editor migration. Count DRC, excluded violations, opens, body overlap and outline checks separately. Preserve failures in the denominator.

## Declared operating cases

`declarations9.py` encodes operating assumptions and exact signed terminal pairs. Every net balances independently, and each AC drive crosses a component to the next leg and closes cyclically. For boosts the duty is the fraction with the switch node high, during transfer to the output. Its complement can include idle time. For bucks the duty is the high-side conduction fraction. The rectangular pulse model and 2, 5 and 12 ns edge times are sensitivity probes. No edge time is presented as a measured rating. The assumed hard charge and discharge produce a board-dependent energy of C times voltage squared per cycle for fixed neighbors. Co-moving terminals require additional treatment.

| Fixture | Source and interpretation | Preflight status |
| --- | --- | --- |
| chips | [AP62300WU](https://www.diodes.com/datasheet/download/AP62300.pdf) at 12 V, 3.328 V and 2 A. C2 closes the difference current through U1 VIN and GND. | Development. Human inductor leaves the outline and native DRC excludes three thermal errors. |
| solar | [AP3015A](https://www.diodes.com/datasheet/download/AP3015.pdf) with [10 µH inductor](https://abracon.com/parametric/inductors/ASPI-0630LR-100M-T15). Assume active pulses during dark operation. The diode and C2 return to U1 GND. | Both starts and source clear. Duty comes from fixed off time over active period. Burst idle unmodeled. |
| led | [TPS61222](https://www.ti.com/lit/ds/symlink/tps61222.pdf) with a supply rail sense pin. U1 output and ground close through C2. | Both starts and source clear, but the winding says 4.7 uF throughout. Use a hypothetical 4.7 µH interpretation for diagnostics only. |
| filtered | [TPS54332](https://www.ti.com/lit/ds/symlink/tps54332.pdf) with a post-filter. | Repeated connector lands, assembly conflicts and mask bridges. Treat as a stress case. |
| rover | [TPS51386](https://www.ti.com/lit/ds/symlink/tps51386.pdf) with isolated bench injection at the bus connector. | Human clear. Both routing attempts have unresolved opens and anchor issues. |
| lift | [XL6009](https://www.mouser.com/datasheet/2/830/DFRobot_03312022_DF00123_DC_DC_Converter_XL60091_D-2935664.pdf) with adjustable output. D1 and C3 close the pulse through U1. | Both starts and source clear. Pin 3 is the active contact. Sharing with the exposed tab is unknown. |
| protected | [LM2596S-5](https://www.ti.com/lit/ds/symlink/lm2596.pdf) with a series polarity diode. | Reserve. Through-hole diode leads are modeled at the component face. |
| shunt | [UC3843](https://www.ti.com/lit/ds/symlink/uc3843.pdf) with a 0.33 Ω external source shunt. D1, C5, R13 and M1 form the pulse loop. | Recognition stress case. Do not use a mismatched inferred cell. |

`observations9.py` checks actual feedback divider and bootstrap contact pairs against the reset schematic. It writes a separate immutable observations file. Absent observations on a fixed-output part do not establish immunity to interference.

## Separate reserve

`reserve9.py` creates only a neutral input from a local, licensed LMR33630ADDA source. It refuses an existing destination. The source must include the private project tree receipt and unmodified licence and README. Keep both with the project and review applicable source-distribution and notice obligations before sharing anything derived from the board.

```sh
python reserve9.py --repo "$REPO" --source "$RESERVE/m44" \
  --locator "$RESERVE/private-locator.json" --primary-locators "$LOCATORS" \
  --primary "$WORK/output/identity.json" --briefs "$BRIEFS/identity_summary.json" \
  --out "$RESERVE/new"
```

The reserved case uses a 12 V to 5 V, 2.5 A design probe. The nominal reference is 1 V and the 100 kΩ upper resistance needs a 25 kΩ lower resistance. For this purpose RV1 contributes 15 kΩ between pins 2 and 3 in series with the 10 kΩ resistor. Pins 1 and 2 of the trimmer are strapped together. The [TI datasheet](https://www.ti.com/lit/ds/symlink/lmr33630.pdf) identifies power ground on pin 1, analog ground on the exposed thermal pad, and 400 kHz nominal switching for the ADDA variant. Treat the assumed 5, 2 and 12 ns edges, ideal duty and the 220 nF local bypass path as conditional sensitivity probes. The 10 µF parallel input capacitor can share the actual pulse. All injected contacts are unique. The duplicated thermal contact remains attached to ground. This step preserves the external headers and resets free parts without running placement, routing, DRC or any field scoring.

## Post-freeze checks

Use `replay9.py CACHE INDEX... --allow BOARD-SEED... --out OUTPUT` with only the authorized pilot identifiers before broad evaluation. Supply `--portfolio-root DIRECTORY` to join saved reviewer alternatives by exact board digest. The script verifies cache hashes and physical supports. It independently sums injected DC losses, reconstructs the declared AC pulse over measured resistance samples and documents the extrapolated contribution. Geometry-derived capacitance and pickup remain distinct dimensions. Both median and observed-envelope dominance are reported. Mesh spreads and pickup sensitivities are neither confidence intervals nor measured bounds. Missing alternatives remain explicitly unverified. No scalar preference is imposed.

Use the verification index from one solver version and one scope for each matched run. Select the frozen pilot or campaign manifest, leaving unrequested designs out of the allowlist. Run these additional checks privately alongside the independent verifier. They use the full repository environment and saved native reports. End users of the lightweight review skill do not need these tools.

```sh
python replay9.py "$CACHE" "$INDEX" --allow chips-9031 chips-9173 \
  --portfolio-root "$RUN" --out "$WORK/audit.json"
python integrity9.py "$WORK/audit.json" "$CACHE" "$RUN" \
  --allow chips-9031 chips-9173 --out "$WORK/physical.json"
python rank9.py "$WORK/audit.json" --target r9 --against ordinary retry r8 human \
  --integrity "$WORK/physical.json" --external "$SUMMARY" --out "$WORK/ranks.json"
python selection9.py "$WORK/audit.json" "$WORK/physical.json" "$RUN" "$RUN/select/audit.json" \
  --allow chips-9031 chips-9173 --out "$WORK/selection.json"
python -m pytest -q test_corpus9.py
```

The physical replay checks the board and DRC digests, terminal partition, package identity, anchors, outline, stack, native opens and errors before and after refill. Strict geometric qualification includes the verifier's two-dimensional mechanical checks. It does not certify three-dimensional fit. Identical normalized track, via, placed-pad and saved-fill geometry under the same model contract counts as a tie. For ranking it spans the extrema of repeated calculations, with the median of their point estimates. Raw evidence is retained for independent arithmetic replay.

Keep the first unaided output and the stronger retry control as separate arms. Never substitute an unchosen attempt or infer matching time or token budgets from physics data. Report unavailable or failed comparisons. The ranks show each objective on its own, including voltage pickup and clamped current at each named feedback net. If a bootstrap is declared, the static perturbation is recomputed for the fixed and tracking cases. These assume fixed victim potential. A physical circuit's susceptibility also depends on its impedance and feedback transfer function.

The nominal layout subtotal adds mean copper dissipation, AC pulse copper and a single hard-charge cycle. Report the triangle, finite-volume, drill-wall and prescribed-terminal variants individually. When present, ideal moving bootstrap replaces fixed bootstrap charging as a second estimate. This subtotal excludes device heat and turnoff energy and cannot predict converter efficiency. A mesh envelope is an observed range under the sampled assumptions. A common point rank can indicate equal samples even where the board payloads differ. The script reports actual file duplicates, overlap, unresolved directions and incomplete frontier coverage separately.

The chosen-arm comparison excludes rejected and unselected attempts. The separate selection audit checks the original file and rule hashes against the frozen trial list, then compares the automatic default and the user's selected arm separately with every eligible alternative. It identifies the proposal family from the saved receipt. Earlier experimental directories in the same working folder do not add options to this comparison. Arm names in the frozen manifest are authoritative. A clear loss gain alongside a reliable feedback regression is a trade-off. Never claim a general win from the loss total alone.

Use `--nominal-only` in the evidence replay when a supplementary diagnostic has extra corners compared to the matched run. This records the unused conditions and keeps the original receipts. Restrict saved reviewer portfolios with `--profiles` when multiple editor builds share the same directory. In `selection9.py`, optional `--recheck` compares a second set of selections only when every board, rule and trial identity is unchanged. It verifies each submitted file under both manifests. The original and reconsidered rankings are kept separate. Direction summaries use one comparison per layout pair and quantity. Independent meshes with opposite signs or overlapping ranges are inconclusive.
