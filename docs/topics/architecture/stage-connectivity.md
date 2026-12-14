# Power-stage connectivity and fabrication

A stage is a proposal until the delivered board has been checked. A missing pad, an absent exit, an open connection or an unauthorized process is a functional failure. The board solver may release a rigid proposal back to ordinary placement. This restores degrees of freedom and requires the board to route those parts.

## Design intent

For a standard process, omit the via-in-pad option. The conservative setting is also explicit.

```json
{"knobs":{"stage":{"via_in_pad":"forbid"}}}
```

Use a [scoped review](#package-review-before-layout) for thermal pads. The following legacy fragment grants general permission and is only appropriate for a process approved across the board.

```json
{"knobs":{"stage":{"via_in_pad":"allow"}}}
```

Legacy warnings, project variables and environment settings cannot grant this permission. A search flag can further restrict the design. Choose the actual copper stack, service currents, converter operating ranges and thermal limits in the existing board and intent inputs. Leave an unknown load unspecified. The stage agent should report its uncertainty before asking the manufacturer to build a design.

## What the checks cover

* The circuit allocator removes a load's assigned bypass capacitors from the provisional far-side converter filters. Controller, inductor and switch sharing still determine grouping. Never substitute membership learned from an isolated board for source membership.
* The source contract compares footprint and pad identifiers, numbers, multiplicities and nets. A placement or flip may change geometry. The contract must survive those operations. External requirements are the intersection of member nets and nets on nonmembers.
* During synthesis a same-net surface pad is available for starting a trace. The conservative raster excludes it from through-via sites. The drill check catches overlap even when the center falls outside the pad. Separate KiCad DRC checks other-net clearance. An explicit allowance may still leave conservative off-pad proposals.
* A fixed core gets the first attempt. Subsequent policies can let fills yield, move nonswitch tracks and restore connections. A failure after the common core repair cannot be fixed by changing the approach direction. That search branch ends before repeating the repair. Exact board and project inputs key refill reuse.
* A complete isolated interface must survive routed-copper connectivity and clearance checks after refill. The export contains lane endpoints and serialized zone boundaries. The board importer rejects partial membership and unauthorized pad vias. The board picker reuses the previous winner's probe only when it represents the same full layout. When routes are missing or the thermal proxy exceeds its budget it can compare releasing all staged groups together. The comparison gives priority to eliminating opens. An improvement in a surrogate cannot buy an open.
* A rerun of KiCad and the copper graph after the last Elastic writer checks transformed ports, incident track width, source pad identity, and connections to remote pads. It is recorded under `stages.final` in the Elastic report for a judged run with held stages. A module with no held bodies must be assessed through the board report and release records.

## Reading the reports

| Field or status | Interpretation |
|---|---|
| failed or incomplete | An invariant failed. A timed-out job has no verified outcome. |
| provisional | A route proposal or an explicitly skipped final judge. |
| isolated_refill | A successful isolated check. The board can still obstruct it. |
| unverified | The final check could not run to completion. |
| connected_after_refill | Board connectivity and geometry checks passed. Requires separate ampacity, thermal and fabrication review. |
| unknown_current_nets | No boundary current from the DC plan. A legal minimum trace does not prove capacity. |
| capacity_verified | Remains false until branch current distribution, bottlenecks, plating and thermal constraints have independent evidence. |

Use the loop quote only to compare closed stages with comparable operating points. It combines switching energy per cycle times frequency and the historical quarter-cycle resistive estimate. It is a surrogate. Adding it to a full evaluator's copper loss would double count. An absent resistance or an open loop cannot supply a quote. Boost duty depends on the input/output ratio, while the ripple calculation uses the switch bus. Estimated diode discontinuous conduction and a 30% prior for missing inductance have distinct labels. A boost outside its step-up region gets no ripple number.

## Reproduce locally

Run from the repository root. Install the Haslam stage and development dependencies, a compatible KiCad 10 CLI and pcbnew Python. The optional rendering tool uses Matplotlib. Use fresh directories outside the checkout. Never commit private input files or the raw logs.

```sh
export PYTHONPATH="$PWD/haslam/src:$PYTHONPATH"
export HASLAM_DATASHEETS="$PACK/datasheets" HASLAM_CORPUS="$PACK"
export HASLAM_STAGE_CACHE="$RUN/cache" OPENBLAS_NUM_THREADS=1
mkdir -p "$RUN"
python -m pytest -q haslam/tests/*stage*py haslam/tests/test_board_kicad_file.py
python tools/research/elastic/stage_audit.py "$PACK" > "$RUN/inventory.jsonl"
python tools/research/elastic/stage_audit.py "$PACK" --replay "$RUN/fixed" > "$RUN/fixed.jsonl"
python tools/research/elastic/stage_audit.py "$PACK" --replay "$RUN/repair" --adaptive > "$RUN/repair.jsonl"
python tools/research/elastic/stage_batch.py "$PACK" "$RUN/corpus" --workers 3 > "$RUN/batch.jsonl"
python -m cProfile -o "$RUN/profile" tools/research/elastic/stage_synth.py "$BOARD" "$RUN/stage.json" --trials 2 --variants 2 --seed 0 --jobs 1
python tools/research/elastic/stage_probe.py "$BOARD"
python tools/research/elastic/stage_probe.py "$BOARD" "$RUN/stage.json"
python -m haslam.elastic "$BOARD" "$RUN/final.kicad_pcb" --stages "$RUN/stage.json" --report "$RUN/report.json" --seed 0
python tools/research/elastic/stage_render.py "$CORE/p0.kicad_pcb" "$CORE/p1.kicad_pcb" "$RUN/ports.png"
```

Set PACK to the unpacked stage pack, RUN to a new private directory, BOARD to a complete unplaced input, and CORE to a repair subdirectory with both channel records. The render shows the front only. The probe runs the same seeded relaxation and coarse routing on the first layout or plain parts. It does not perform final routing. Reuse the same benchmark scripts in a second checkout for a control. Keep processor limits, seeds, KiCad versions, rules and time limits identical. Do not compare wall times from competing workloads as speedups.

## Recovery and current loading

Use the normal design intent. The design agent provides source and load currents, switching frequency, copper stack and authorized process. It can ask the board optimizer to synthesize stages automatically. It should explicitly call out missing current evidence in the design review, even when every KiCad connection is closed. A bare operating-facts document is accepted by the stage tools. For general pipeline use, wrap it under `facts` in a `haslam.intent/1` document.

`stage_synth` defaults to `auto`. After ordinary pour search fails to promote a full group, it tries routing all internal pad trees and exit lanes on the first trial placement, then a board-directed alternative on the initial placement. Trial locks are transient. The original placement locks constrain expansion. Only a module with the same complete cell set can replace the whole group. In research mode `--method both` also compares successful pours with the routed alternatives. `--method wire` uses only the initial placement and `--method pour` isolates the pour path. There is no implicit board timeout in the batch or automatic stage synthesizer. Explicit deadlines and board-level planning budgets still apply.

The optional Numba wavefront solves the same weighted multilayer shortest path as the sparse reference. Each search prioritizes unfinished pads over the exit. A shared perimeter can rescue a walled port. Local KiCad track/via clearance failures feed back pair-specific distances. An axis-constrained linear program can move movable parts to free routing or silkscreen space. Each new geometry must pass the original DRC rules and a separate refill graph/approach check. Failure is local to a search and does not prove physical impossibility.

The full circuit pad plan supplies signed current across the module boundary. For an internal net the design current bound is the greater of total sources and total sinks. Duplicate numeric pads are counted once. The DC screen solves actual filled copper at requested pitches of 0.25 and 0.125 mm. The sheet solver may coarsen large domains. It treats pads and the end of the exit trace as ideal contacts and uses the stack copper thicknesses, plated-barrel network and IPC-2221 calibrated film model. Repeated pad numbers without a specified current split remain unresolved. No DC excitation is distinct from a verified unloaded rail.

A nominal 10 K rise or barrel overload triggers a width or topology change on routed alternatives. For a uniform strip, resistance varies inversely with width and heat transfer area scales with width. The predicted multiplier is the square root of estimated rise divided by allowable rise, with the two-mesh difference added to the estimate. Re-solve at the new geometry. A planar detour gets its own width iteration. Stop when further changes no longer improve the worst overload beyond mesh uncertainty. Reject candidates with a detected remaining overload. Never combine these nominal DC losses with the loop ranking estimate. Missing currents, combined heating, component junctions and RMS transients still require review. The screen always reports `capacity_verified=false`.

## Research commands

Each experiment uses a fresh output directory. The replay tool can resume interrupted groups from its own directory. Use the same inputs and code for a resume. The replay is a pose experiment and excludes the time to generate the saved poses.

```sh
python tools/research/elastic/stage_batch.py "$PACK" "$RUN/pour" --method pour --workers 3
python tools/research/elastic/stage_reopen.py "$RUN/pour" "$RUN/tree" --workers 2 --prepose
python tools/research/elastic/stage_reopen.py "$RUN/pour" "$RUN/trial" --workers 2
python tools/research/elastic/stage_dc.py "$RUN/tree" "$RUN/trial"
python tools/research/elastic/stage_compare.py "$PACK" "$RUN/groups.csv" --arm pour="$RUN/pour" --arm tree="$RUN/tree" --arm trial="$RUN/trial"
python tools/research/elastic/stage_wave_bench.py sparse
python tools/research/elastic/stage_wave_bench.py implicit
```

An export requires the exact source group, member references and exit net multiset. A connected geometry with a failed electrical estimate can appear separately as an isolated refill without an export. Only compare quotations between arms using the same operating points. Review any changed mesh, unmodeled channels, via utilization, DC coverage and final board evidence before choosing a candidate.

For a human-layout reference, run the command below on a saved campaign that has the normalized copies of all input boards. It writes sensitive local KiCad reports, cached quotes and a summary with the same case and group numbers. Use a fresh output directory when inputs or code change.

```sh
python tools/research/elastic/stage_reference.py "$PACK" "$RUN/pour" "$RUN/human"
```

Compare closed loops only. The loop window can differ when placement changes. Do not interpret a smaller local estimate as measured efficiency. The board's DRC counts repeat across its groups. On a delivered Elastic board, `stages.final.warnings_by_type` preserves the board-wide KiCad warning counts separately from the error gate. Review dangling vias and slivers even when all required paths connect.

The reference script excludes boards with opens or KiCad errors before calculating electrical values. It requests 0.125 mm pitch and lets the evaluator double it when a window exceeds 100,000 layer cells. The smaller window budget limits memory use on large original boards. Check `max_pitch_mm` before interpreting a ratio. The stage quote in the module records a finer requested pitch when an initial solve fails. The reference workers exit between projects to release solver allocations.

To check whether the original pours remain attractive under corrected current inputs, run `python tools/research/elastic/stage_rescore.py "$RUN/pour" "$RUN/rescored"` on a complete batch. This keeps the selected geometry fixed and checks lane demand, independent KiCad DRC, nominal sheet loading and the loop estimate. A provisional row does not guarantee ampacity. Compare only groups whose original export passed the source contract. The case index assumes every project produced a stage report.

## Define a load before moving copper

The design agent should give a known output current in amperes, with the cell ID from the full circuit. For example, a service point can be recorded as follows.

```json
{
  "schema": "haslam.intent/1",
  "facts": {
    "cells": {
      "cell:buck:U1": {"I_out_A": 1.2, "why": "Continuous load at the specified rail voltage"}
    }
  }
}
```

Leave an unknown value absent. The stage tool freezes a design assumption on the source board. It writes the resolved facts in the work directory as `operating.json` and includes `load_definition` in the result. A cell without a stated load gets the brief's own estimate (`haslam.excite.loads.stage_default`: its role's share of the weakest output-equivalent rating of its parts, with that estimate's interval; a motor leg takes the ledger's I_out record). Nothing is hashed: the same circuit always gets the same load. Each assumed load is recorded in the facts' `provenance.assumed` (value, interval, source, basis and the facts key that states it) and is listed as an assumption by every reader. Preserve that sidecar when reopening a stage. The importer preserves actual service conditions and may replace only the previous generated evaluation loads. A generated allocation on a rail with one identified output follows its new current, retaining relative consumer shares. Ambiguous generated allocations are removed. Independently specified parts keep their loads.

The load cases move an assumed load over its own assumed interval (`haslam.stage.operating_cases.probe`); a stated load never moves. The model uses the weakest available output-equivalent rating. A class prior or an estimate from DCR and body size has substantial uncertainty. Review the provenance and rating intervals in `limits.json`. A device with a rated peak switch current can still fail at the proposed output, for example because the inductor saturates during ripple peaks. A scenario is never a new manufacturer's rating. Keep explicit operating points unchanged when screening at the two load extremes.

## The exit can move

The contract owns one external connection per required net. It does not own a permanent XY location. On a walled refill, search again from same-net pads and connected tracks on all copper layers. Charge for crossing existing fill and keep physical conductors and holes as obstacles. A new track can displace the pour. An alternate release can reach a different layer, subject to the process restrictions. Maintain the old width floor and the new layer's current requirement. Write to a new candidate and re-run KiCad, the terminal contract and every approach check before publishing new coordinates. The caller discards failed candidate files. A successful move can leave a redundant branch. Check that branch for stubs, parasitic capacitance, noise and cost.

A width-limited internal branch gets a separate experiment only after ordinary attempts fail. Its temporary trace may use a narrower legal manufacturing width. The external connection must regain its current width. Every constricted net requires a nominal sheet result and must pass peak rise and barrel checks. Try added copper along overloaded runs and repeat the solve. Never export the temporary pilot. A fully rated service rail still requires AC, thermal and board-level confirmation.

The exported `ports` are relative to the anchor, suitable for attachment. `escapes` records the diagnostic absolute coordinates of the current candidate and `previous_port` when applicable. Do not place the old port on the delivered board. Feed neighboring pad positions to `--placement-context` for approach preferences. Reopen the saved pose to negotiate a different direction. The isolated check proves individual approaches. A routed board still needs the transformed port, remote pad and width audit after its last refill.

Evaluate one grown candidate against the connected tree. The loop estimate must improve with no increase in summed inductance or resistance. Compare the same solved DC rails and reject higher total sheet loss or peak rise. The two energy models overlap. Do not add the figures. For an integrated inductor with no exposed switch, a separate `scope` of `external_input_loop` describes only the land-to-capacitor loop. The internal switching path is unavailable.

## Reproduce with private data

Start with a complete saved batch containing the original boards, intent sidecars, stage reports and working poses. The following commands assume a fresh private run directory. Pose reuse measures routing separately from the cost of generating placements. Worker count controls resource sharing.

```sh
E=tools/research/elastic
python "$E/stage_define.py" "$RUN/pour" "$RUN/defined"
python "$E/stage_campaign.py" "$RUN/defined" "$RUN/search" --workers 2
python "$E/stage_reuse.py" "$RUN/defined" "$RUN/reuse"
python "$E/stage_reference.py" "$PACK" "$RUN/defined" "$RUN/human" --defined --workers 1
mkdir -p "$RUN/closed"
for project in "$RUN/search"/*; do
    ln -s "$(realpath "$project/final")" "$RUN/closed/$(basename "$project")"
done
python "$E/stage_select.py" "$RUN/closed" "$RUN/selected" --offer reuse="$RUN/reuse"
python "$E/stage_proof.py" "$RUN/selected" "$RUN/audit"
```

The campaign saves the initial attempt, alternate poses, branch trials, growth comparisons and two fixed-layout stress solves separately. The independent audit reports movements, layer changes, unknown currents, DRC errors and warnings, and missing or undersized track endpoints. A nonzero narrow count requires investigation. The selection command expects unchanged inputs in one operating directory. Regenerate every candidate if inputs change. The historical experiment applied the changes in sequence. A fresh run with the integrated code can find a different earlier success.

## Side and layer are separate decisions

The placement context supplies an XY approach vector for each external net. Its terminal preference has the same cost at the same XY on any layer. A replacement exit that already faced the requested half of the stage must keep facing that half during growth. It may slide on the perimeter or change layers. An approach is a preference in the initial search. It is not an exact connector position or a guarantee of a particular rectangular edge.

Select the stackup and thermal limit once. The lane router applies a separate width floor to each copper layer using the actual thickness, inner or outer status, and governing width rules. Preserve the previous exit width floor during relocation. At 1 A with the default IPC-2221 model and 10 K rise target, the calculated widths for 35 and 18 µm outer layers are 0.3004 and 0.5841 mm. For inner layers they are 0.7814 and 1.5195 mm. Apply manufacturing minima and round up for fabrication. The conservative initial sizing does not replace the nominal sheet solve. Unknown current leaves a process-width approach with unverified capacity. An unspecified thickness defaults to 35 µm. The independent approach test only allows a hypothetical single barrel to carry a known load within its via model. Actual routed barrel currents are checked separately. A flip or change of stackup requires a new check.

Run `stage_side.py` on a saved fixed-port campaign to replay its blocked copper expansions with explicit approach preferences. Each preference points toward the prior exit's dominant side, measured from the component envelope. The CSV records failures, accepted growth, layer changes and wrong-half counts. This is a controlled side request, independent of a placed downstream router.
## Package review before layout

The design LLM should run the following on the original board before handing off a power stage. The ordinary board summary includes the same questions. For new schematics, `haslamsynth build` prints a package check for converter controllers and likely exposed-pad packages even without verbose output. A package name is a screening hint only.

```sh
python -m haslam.stage.assembly board.kicad_pcb > package-review.json
```

Read the exact manufacturer's PDF for the ordering code and package. Inspect the pin table, bottom view, PCB land drawing, stencil drawing, thermal and layout sections. Cite the document, revision and PDF pages. Check the pin numbering against the schematic and the copper footprint, including separately numbered exposed pads. Record the intended net and plane, whether vias are required, permissible drill and annulus dimensions, count, pitch, solder mask, paste windows and any restrictions. If a vendor specifies exact hole locations, use a reviewed footprint containing them. A count range cannot express an exact pattern.

A hole inside a solderable thermal land is via-in-pad. Vias in an adjacent extension beyond the solder land may carry heat through a short, wide connection. An exposed switching pad requires its own net. A floating or no-connect pad must follow its own datasheet. Never copy neighboring ground pours into either one. Neither a board photograph nor a manufacturer PDF authorizes a fabrication process. Confirm the selected shop's capabilities and the assembler's solder-loss and voiding constraints separately. A hole supplied inside the approved footprint is modeled as existing geometry. It grants no additional drilling rights.

Use `assembly.exposed_pads` in the board spec. The compiler writes `knobs.stage.exposed_pads` in the intent. With `haslamsynth`, use `d.haslam.exposed_pad(ref, pad, net, decision="forbid")` or supply a reviewed decision and all evidence as keyword arguments. The builder binds value and footprint from the design. The following conservative response is for an illustrative device, with no shop approval.

```json
{"assembly":{"exposed_pads":[
  {"ref":"U1","value":"DEMO","lib_id":"Example:QFN","pad":"25","net":"PGND","decision":"forbid"},
  {"ref":"U1","value":"DEMO","lib_id":"Example:QFN","pad":"26","net":"SW","decision":"forbid"}
]}}
```

For an exception set `decision` to `allow` only on the reviewed return pad. Supply all of these additional fields.

| Field | Evidence or value |
|---|---|
| `role`, `vendor_vias` | `return` and either `permitted` or `required` |
| `pdf`, `revision`, `pages` | Document identifier or URL, revision string, list of positive integer PDF pages |
| `drill_mm`, `diameter_mm` | Exact hole and copper land diameters in mm |
| `min_new`, `max_new` | Integer bounds on additional routed holes in that land, excluding embedded holes |
| `treatment` | `open`, `tented_top`, `tented_bottom`, `plugged` or `filled_capped` |
| `mask_paste`, `fab_source`, `assembly_source` | Reviewed stencil and mask guidance, documented fabrication capability, documented assembly approval |

Missing or contradictory information keeps the exception disabled. A malformed review invalidates the exception list. The compiler reports rejections and pending reviews. Haslam checks evidence fields and geometry. The LLM and responsible engineer check the evidence itself. Treatment and stencil requirements are recorded for assembly review. The router does not create stencil artwork, fab notes or via fills. Keep an exception disabled when the delivered fabrication files cannot implement the specified treatment. A required but unavailable process leaves an engineering issue open even when a route passes DRC. Never use the legacy board-wide `via_in_pad="allow"` to grant one pad permission. An explicit board-wide prohibition vetoes local exceptions.

## Coupled heat and the next stage

`haslam.stage.thermal.package_plan` prices packages once from the source circuit at the sustained operating point. `P_sustained_W` replaces the modeled part heat. The sheet solver deposits triangle losses and half of each barrel section's loss at each landing. The steady-state solve includes simultaneous sources, copper and package temperature coefficients, board dielectric, metal, plated holes, air and specified sinks. An isolated module has an approximate rim and remote load. `final_audit` re-evaluates the complete board after connectivity checks. Missing DC flows, unmodeled power, AC winding and core losses and class-based package resistances preclude thermal signoff.

Read `module.thermal.requests` or call `haslam.elastic.stages.thermal_requests(design)` after each pose change. The latter yields alternatives in board coordinates. A request includes return net, layer, source thickness, connected polygon with holes, **incremental** square millimeters, expected temperature benefit and remaining excess. They are mutually exclusive trials. Preserve the original module, refill a scratch copy, recheck the moved exit corridor and all currents, then solve the actual board again. A flip changes the layer. Recheck its thickness and thermal result. The isolated prediction holds electrical current distribution fixed until refill. A predicted success triggers a finer solve. No amount of modeled benefit authorizes drilling, losing a connection or overloading a barrel.

Reproduce the additional experiments on private inputs with `E=tools/research/elastic` and `PYTHONPATH=haslam/src:$E`. Here `selected` is the saved set of stage manifests, with the source files and all referenced geometry still present. `search` contains the failed channel attempts.

```sh
python "$E/stage_blockage.py" selected search figures
python "$E/stage_retry_compact.py" selected retries --strategy internal
python "$E/stage_negotiate.py" selected search repair CASE GROUP
python "$E/stage_collect.py" selected joined repair/candidate.json
python "$E/stage_thermal.py" joined heated --jobs 2
python "$E/stage_thermal_report.py" heated report
python "$E/stage_spread.py" heated trials --ranks 2
python "$E/stage_crossheat.py" routed.kicad_pcb --source original.kicad_pcb
python "$E/stage_exposed.py" routed.kicad_pcb REF PAD --source original.kicad_pcb
```

The repair tools operate on saved poses. Recheck recovered candidates with `stage_proof.py`. The negotiated stress case covers an integrated synchronous buck without an allocated board load. It keeps those board currents unknown and reports its independent current split. `stage_spread.py` never overwrites a selected layout. Omitting the optional loop evaluation with `--thermal-only` limits that run to geometry and thermal screening.

## Checking the requested load before placement

Each converter definition retains its selected output current. A reduced downstream
draw does not cancel the output delivery requirement. A motor phase can have no
load in the nominal DC plan. An ERC power flag on a reference input does not
make it a supply pin. Use an explicit per-rail fact for its bias.

1. Retain the original full-circuit identities, terminal multiplicities, return
   domain and capacitor ownership. A shared loop capacitor requires one pose.
   A ground pull-down on a gate does not identify a driver. On a discrete
   boost the low-side device can be the anchor. A resistor on a dedicated,
   labelled transistor source or emitter can be the return conductor. This
   topological inference does not establish its wattage or the operating point.
   Review `unsupported_switches` even on a board with no failed recognized groups.
2. Carry every original pad through refill. A redundant primitive contained in
   the same numbered solder land may be removed from the list of search targets.
   It remains present for collision tests and final pad checks. A repeated part
   reference is ambiguous even when two parts have the same value. Correct the
   annotation upstream. A reference-keyed export must never drop either pose.
3. Try a nominal route. Check the actual output element and port together
   at the greater of the nominal boundary magnitude and declared output load.
   A buck sources at its inductor. A boost uses its rectifier, high-side switch
   or rail-side power pins. A four-switch converter has one physical output at
   the boost leg. A feedback connection alone cannot carry the output.
   Check direct bridge outputs for each switch separately. The single-pin
   cases bound nonnegative parallel splits on a fixed linear resistive mesh.
   This does not bound AC loss, simultaneous heating or opposite pin currents.
4. If a landing is too narrow, release the endpoint, keep the downstream
   approach and try a different layer or a wider trunk. A loaded barrel can
   force a relaunch on the energized pad layer. If traces still run hot, grow
   clipped copper, then refill and remeasure. Additional copper can narrow an
   adjacent path or isolate a return. Every retained result must keep its solved
   nominal nets and must pass the nominal and independent path limits.
5. Carry `current_A` and `design_current_A` separately. The second is a sizing
   envelope. Do not add the two, copy the larger current into the DC plan, or
   substitute zero for a missing current. Elastic checks the greater known value
   against the actual landing layer, including after flips. A known overload
   disqualifies the module. An unresolved path stays visible. A passing
   `path_screen` is a DC estimate. Keep `capacity_verified` false.

### Closed-loop candidate refinement

Each complete, nominally screened isolated interface enters a copper search
before the final capacity gate. This runs in both normal synthesis and
`--resume-stage`. Set `--feedback-steps N` to control the number of attempted
edits per interface. The default is six. The elastic Python entry point
takes the same budget as `feedback_steps` and keys its cache on that budget
and the refinement code. A fallback capacity repair that changes copper
creates a new interface. Revisit that repaired layout once with its own
budget, check the result again and retain the qualified repair if the new
layout fails. Zero runs the earlier capacity repair
and selection without the new search. The older `--improve-outputs` option
still enables output growth. Use the same load definition and placement
context across comparisons. An overall deadline prevents starting further
edits. It does not interrupt an active KiCad or numerical solve.

The search uses these steps.

1. Preserve the original module, full-board operating facts, stackup, rules,
   required external nets, protected approaches and assembly permissions.
   Screen the DC plan, independent phase and output cases, and package heat.
   A separate isolated stress injection and a missing thermal excitation
   currently bypass this refinement.
2. Rank overloaded paths by rise relative to the 10 K sheet limit, squared
   barrel utilization and squared required-to-present width ratio. On driven
   lands, use a clearance raster weighted by the estimated squares of copper.
   Clamp individual segment widths by distance to obstacles, then price the
   resulting path using copper thickness. Reserve successive launches
   together. Reconnect displaced trees or protect the trees that failed
   reconnection. For a return crossing, estimate the extra resistance of two
   plated barrels when sizing a wider trace on the opposite face.
3. When a spreading request exists, test the requested connected copper in
   board coordinates. Combine it with local branch widening when applicable.
   A walled port triggers another proposal clipped to the current copper
   envelope. A worse switching loop moves another layer ahead in the queue.
   Clearance pairs reported by KiCad feed the next launch attempt.
4. Skip standalone branch growth already contained in a generated solid
   branch zone with matching rules and higher priority than every competing
   pour on that layer. Mixed proposals and priority conflicts still go through
   simulation. Work on a new board copy for every edit. Refill and run DRC, check
   identity, via permissions, actual landing widths and geometric access.
   Physically invalid proposals stop here. Recompute DC sheet losses, drops,
   via utilization, switching-loop L and R, independent terminal extremes,
   package dissipation and board rise on surviving geometry. The thermal
   model uses the simultaneous board load plan. Independent stress cases
   are separate experiments. Adding them together would double-count loads.
5. Reject lost coverage, new overloads, worsened switching-loop estimates,
   resolved sheet regressions and higher peak temperature or total modeled
   dissipation. Use the sum of the before and after sheet intermesh differences
   as a sensitivity band. Confirm provisional winners on matched finer thermal
   grids. A change of sign rejects the move. Keep the last accepted board
   and regenerate proposals from its measurements. Partial repairs still have
   to pass the independent final capacity gate. Keep `capacity_verified` false.

The module's `feedback.baseline` and `feedback.steps` record the measurements,
attempted nets, layer, step timings, rejection reasons and available fine-grid
checks. Use them to distinguish a blocked exit, an uncertain solve and a
thermal failure. Fine estimates use an isolated-stage boundary model. The
full board still needs integration, DRC, re-excitation and an electrothermal
solve with actual airflow and heat sinks.

For a saved private campaign with the original boards, project rules, operating
facts and stage paths still available, use a new output directory per replay.

```sh
E=tools/research/elastic
export PYTHONPATH=haslam/src:$E
python "$E/stage_feedback.py" MEASURED TRIALS 2-1 21-6 29-0 57-0 --steps 6 --jobs 2
python "$E/stage_feedback_check.py" MEASURED CHECKS TRIALS
python -m pytest -q haslam/tests/test_stage_feedback.py
```

The replay numbers projects in sorted directory order starting at one and
groups within a project starting at zero. Each candidate JSON is diagnostic.
The second command checks winners against the original manifest, reruns
KiCad and evaluates both layouts on matched grids. Confirm a clear
`decision`, true `consistent`, an estimated `path` and the individual package
limits before reporting results. Review warnings separately.

An example for the design LLM follows.

> Keep the declared current, duty cycle and required exit side fixed during
> layout optimization. For each blocked port, identify the obstructing net
> and report whether moving the return or clipping a spreading request restored
> access. Compare the same loads on both layouts. List over-limit packages,
> unresolved currents, thermal model assumptions and supporting PDF pages
> for any special via process. Leave missing fabrication permission unresolved.

### Assembly review and heat handoff

`assembly_review.parts[].enclosed_returns` describes a necessary clearance
test with every other component absent. If even a zero-width route cannot
leave and no via centre fits clear of the solder lands, moving nearby parts
cannot fix that return. A positive on-land centre area alone grants no permission.
A review request for the design LLM might read as follows.

> Check the package drawing, pin functions, recommended PCB layout, stencil
> and assembly notes for this exact ordering code. Determine which separate
> exposed lands are returns, switching nodes or isolated. Cite page and revision.
> Record which holes are required, optional or forbidden and their geometry.
> Check the board house and assembler's process for filling, capping, tenting,
> mask and paste. If the available process does not satisfy the package, mark
> it blocked and describe a supported footprint or package change.

A legacy SMD with an existing enclosed plated array may lack KiCad's heatsink
pad classification. The repair checks common numbered copper, covered drill
centres on both faces, absence of drill mask or paste openings, and unambiguous
SMD construction. It transfers only verified existing pad identifiers.
No drill, stencil or mask geometry is added. Recheck the resulting board.

Use `thermal.requests` as individual alternatives. Each gives a layer, copper
thickness, added square millimetres, placement-relative geometry, predicted
benefit and remaining rise above goal. Refill and solve again after placement.
The board-wide `thermal.supply_limits` and `shortfalls` show requested and
delivered load when a feed caps current. Do not sum these repeated board
records over modules. `cooling_budget` gives a separate optimistic bound.
For board plan area A and surface coefficient h, the ideal conductance of both
exposed faces is 2hA. At the goal rise the minimum extra conductance is
max(0, package watts / goal rise − 2hA). The equivalent extra board area
means additional exposed laminate under the same assumptions. Adding an
internal plane cannot create that exterior area. Check actual airflow, mounting,
sinks and duty cycle before treating a deficit as a physical limitation.
A declared sink or negative power slope needs a separate model.

### Replaying isolated campaigns

Use a fresh work directory per experiment with matching KiCad, project files,
converted board, intent, load definitions and saved landing candidates.
The scripts use one-based sorted board indices and zero-based groups.
A replacement list for `stage_upgrade.py` looks like
`{"1":["trials/1-0/candidate.json"]}`. A group is identified by its cell IDs,
so an obsolete group index alone never authorizes replacement.

```sh
E=tools/research/elastic
python "$E/stage_reconcile.py" ORIGINAL REBUILT --offers membership.json
python "$E/stage_output_bench.py" REBUILT OUTPUTS --repair
python "$E/stage_phase_bench.py" REBUILT PHASES --repair
python "$E/stage_phase_bench.py" REBUILT PHASES --prove
python "$E/stage_upgrade.py" REBUILT MEASURED --offers selected.json --jobs 2
python "$E/stage_efficiency.py" MEASURED TRUNKS --jobs 2
python "$E/stage_accept.py" MEASURED TRUNKS FINAL
python "$E/stage_capacity_report.py" FINAL TABLES --before REBUILT
```

The membership manifest is keyed by board number. Each value contains a
`files` list of modules or stage documents and optionally a `source` path
to the same board with reviewed intent. The replacement project rules and
board bytes must match. The efficiency replay targets newly rebuilt groups.
To include earlier thermal metrics use a `stage_thermal.py` replay of REBUILT
as the comparison root. Treat `stage.json` as a diagnostic archive and use
`screened.json` for handoff. The latter excludes known path overloads and
retains unresolved cases for review. Neither is a manufacturing release.
The optional recovery tools `stage_geometry.py`, `stage_launch.py`,
`stage_fan.py` and `stage_rows.py` consume actual saved pilot poses.
They are independent proposals. Recheck them with the same source and load gates.
