# Haslam Review wheel

Start with the [review-pcb skill](../../plugins/haslam/skills/review-pcb/SKILL.md).
Version 0.10 adds a [designer and editor handoff](../../plugins/haslam/skills/review-pcb/references/handoff.md).
Keep the model's floorplan, associate two-terminal parts with their
actual service pins, and compete with a rotated, escape-aware alternative.
Give a fresh reviewer one measured problem and compare its response
with independent local edits. Use optional `--spread fin` and `--spread via`
on a saved heat review. The edit is data. Always check new electrical
coupling, routing, fill and assembly on the real copy. The package
requires no account, network, benchmark corpus, editor or model server.
Use a native host for the final connectivity and DRC checks.

Version 0.16.0 adds joint placement and copper growth screening,
current-density and receiver-driven mutations, matched directional
diagnostics and a family-based inspection queue for saved choices.
See [R18](campaign/r18/README.md) for the experiments and limits.

Version 0.15.0 preserves a single author sketch with `author_first`,
accepts per-net routed loss feedback via `evolve`, and offers a
density-weighted copper alternative. Magnetic comparisons distinguish
drive self, partial transfer and closed transfer. See the skill's
first-placement guide for the staged workflow.

Version 0.14.1 retries missing provisional trace escapes with finer
local routing pitches. Field comparison pitches remain matched. A
successful detour does not verify connectivity or class clearances.

Version 0.14.0 solves provisional return sheets and spreading before
routing. Keep an author revision and an independent alternative,
[stage copper experiments and refine shortlisted copies](../../plugins/haslam/skills/review-pcb/references/first.md).
The planning model cannot certify magnetic or thermal performance.

Version 0.13.0 searches for alternate placements using ordered drive
and receiver legs. See [early physics](../../plugins/haslam/skills/review-pcb/references/first.md).
Verify the resulting alternatives on actual routed copper.

Version 0.12.8 applies the [thermal mesh check](../../plugins/haslam/skills/review-pcb/references/heat.md)
to the third comparison grid as well. If an allocation fails, the
reviewer can fit an intermediate spacing while preserving contours,
heat loads and the requested electrical pitch. Check the actual grids
and any remaining holds before using a predicted board temperature.

Version 0.12.7 includes measured costs for every retained layout in a saved
handoff, even when it has no unique minimum. Use `also_retained` for
these alternatives and `polarity_changed` for sign reversals. Names
match the displayed measurements. Regenerate reports that predate
the explicit diagnostic flag before comparing designs.

Version 0.12.6 adds a [compact comparison](../../plugins/haslam/skills/review-pcb/references/pair.md)
for saved charged portfolios. Use `--report menu.json --handoff` to see
per-axis minima and costs. Use `--report menu.json --variant ID` for a
single contrast. The current comparison exposes individual rail loss
and drop, build assumptions and thermal coverage. It keeps unsuccessful
comparisons on hold. Placement advice now distinguishes exploration
from lower estimates. A caught memory allocation failure produces a
structured hold with exit code 1. A process killed by the operating
system cannot issue that hold.

Version 0.12.5 adds `--portfolio FILE --preflight` for checking design and
lock identity before solving. It distinguishes moved parts from lost
locks when importing an independent layout. Every hold remains in force.
See the [paired experiment](campaign/r14/README.md) and
[offline test instructions](campaign/r14/RELEASE.md).

Version 0.12.4 keeps charge diagnostics attached to the correct drawing
even if another field calculation rejects part of a portfolio. A hold
retains all the submitted alternatives for review.

Version 0.12.3 adds the optional [layered thermal solver](../../plugins/haslam/skills/review-pcb/references/heat.md).
On dense multilayer boards, pair `--pitch auto --refine` with
`"solver":"layered"` in the heat declaration. The full thermal matrix
retains its original copper and plating. Independent planar factors
reduce the memory required by the linear solve. Inspect convergence and
the actual grid spacing before comparing temperatures.

Version 0.12.2 refines clipped charge panels near receivers and guard
openings on the common mesh. [Compare all saved copies together](../../plugins/haslam/skills/review-pcb/references/charge.md).
Large magnetic calculations reuse reciprocal terms and apply direct
corrections when full-loop and copper-only patches match. Existing
numerical bounds and diagnostic holds still apply.

Version 0.12 adds [simultaneous pad escapes](../../plugins/haslam/skills/review-pcb/references/parallel.md),
[receiver-aware copper trials](../../plugins/haslam/skills/review-pcb/references/copper.md)
and [contour-preserving thermal retries](../../plugins/haslam/skills/review-pcb/references/heat.md).
For unclear package heating, 0.12.2 can compare the same load shared by
exposed mounting area and by numbered pin. Use `pin_sharing` inside `heat`
and retain both layouts if the tested temperature intervals overlap.
Use `"route_trials":true` in a placement request. For routed boards,
`--assist --charge sources.json` with loads and checks can suggest more
than one compromise. Remeasure the actual saved copper before choosing.

Version 0.11 adds [competing pin exits and independent submissions](../../plugins/haslam/skills/review-pcb/references/parallel.md).
Use `exit_capacity` on the placement request to compare alternative starting
layouts. Register the original and alternative board hashes with `proposals`
to see each measured gain and penalty on a common set of probes.

Version 0.10.15 checks conditional plated through-hole pad lands by layer.
It preserves requested end rings, saved zone connections, live same-net
contacts and the drill obstacle. See [layer checks](../../plugins/haslam/skills/review-pcb/references/checks.md).

Version 0.10.14 adds [drive copper inductance](../../plugins/haslam/skills/review-pcb/references/checks.md#drive-copper-inductance).
Compare the actual current and return paths with `--refine`. A smaller
loop area or lower resistance can accompany a higher inductance.
Keep an independently routed reference as an option. See the
[paired experiment](campaign/r12/RESULTS.md) for the strengths and
limitations of assisted layout.

Version 0.10.13 supports larger one-volt comparisons with `--refine`.
It assembles interactions in blocks and keeps the original matrix
triangle for residual checks. Only a geometric panel limit triggers
the extra work. Check [assumptions and memory](../../plugins/haslam/skills/review-pcb/references/charge.md).

Version 0.10.12 keeps an independent deterministic proposal alongside the
designer's proposal. Compare all saved boards including the original with
`--portfolio portfolio.json --tradeoffs --charge sources.json --refine`.
Common grids show when reducing copper loss could worsen exposure on a
named receiver. Missing evidence suspends elimination and the reader
makes no overall choice. See [comparing proposals](../../plugins/haslam/skills/review-pcb/references/pair.md).

Version 0.10.11 reads [native attempt reports](../../plugins/haslam/skills/review-pcb/references/attempt.md)
without launching the host. Run `haslam-review --drc-report drc.json` and
optionally include the matching `--router-report route.json` to distinguish
an interrupted search from saved-board defects.

Version 0.10.10 adds a [single paired comparison](../../plugins/haslam/skills/review-pcb/references/pair.md).
Run `haslam-review trial.kicad_pcb --before original.kicad_pcb --loads loads.json --tradeoffs`.
Use optional `--checks`, `--charge`, `--pitch auto` and `--refine` to inspect
declared risks together. No additional model call or editor is required.

Version 0.10.9 requires individual electrode refinement in the [one-volt electric pickup check](../../plugins/haslam/skills/review-pcb/references/charge.md).
Run `--charge sources.json` on saved copper. Pass `--before` for common
tiles and `--refine` to vary registration. No invented waveform is
needed. This screen has no effect on nomination or design-rule gates.

Version 0.10.7 separates thermal grid planning from electrical pitches,
checks each physical land that injects heat and distinguishes a declared
bridge from a foreign short. A joined conductor without a solved current
path stays unresolved. Placement evaluates expensive tie breakers only
where earlier keys are equal, with the original order preserved.

Version 0.10.6 checks the exact proposed change for extra solder
imbalance, reduced local gaps to other nets and changed overlap across
layers. Inspect [the preview](../../plugins/haslam/skills/review-pcb/references/improve.md#preview-the-copper) for both the requested and projected edits before
applying either. The advisory gives the author places to inspect.
It has no vote in route acceptance or final electrical ranking.

Version 0.10.5 includes footprints without pads in the inherited
courtyard check. It keeps repeated graphics distinct and exposes cases
with no known mechanical envelope. Inspect [the placement inputs](../../plugins/haslam/skills/review-pcb/references/blank.md)
before committing connector or sensor access.

Version 0.7 adds [placement and named-pad drawing](../../plugins/haslam/skills/review-pcb/references/blank.md),
local fitting and steering, explicit ground access checks, copper alternatives,
driven and sensed path feedback, harmonic pickup and a two-face thermal
screen. The model supplies circuit meaning, poses, paths and priorities.
The engine checks their geometry, stages copies and reports competing
effects on the actual saved copper. Review and staging run without KiCad.
Refill and native DRC still require a compatible CAD host.

Version 0.6 adds [switching guidance](../../plugins/haslam/skills/review-pcb/references/switching.md).
Supply mean currents plus a verified commutation loop and waveform.
Compare saved edits on pulse heating, board charging, sensitive input
coupling, return quality and DC loss. A compact decision includes the
cost of preserving another objective. Loaded switch branches support
optional width and path trials. The review runs locally without KiCad.

Version 0.6.1 adds a [geometry check before editing](../../plugins/haslam/skills/review-pcb/references/improve.md#project-an-idea),
saved-route receipts, concurrent width allocation and terminal checks
after refill. Switching reports separate current imposed at the pads
from the field of assumed straight component links. Recompute saved
comparisons after upgrading. Version 0.6.0 included straight-link
fields in its main pulse estimate.

The 0.6.1 tool reports possible bypass substitutions at both terminals
and can compare explicitly named alternative AC drives. Supply the
schematic and verify contact roles before choosing one. To keep small
matrix solves inexpensive, the standalone command and trial driver
default to one BLAS thread. Numeric library thread settings take precedence,
followed by `OMP_NUM_THREADS`. Importing the review package leaves the
host application's settings unchanged.

Version 0.6.2 also flags thermal connections with no visible path or only
one visible path on a saved input when the project does not establish
a spoke minimum. Inspect `thermal_relief.unverified` on `--summary` and
`--next` or `input_thermal_relief` on an edit preflight. A trace can
connect the pad even if the relief is incomplete. Use the original
editor and project to establish the actual manufacturing requirement.

Version 0.6.3 adds `width_fit` and `fill_preview` on edit preflight.
See the [width and return checks](../../plugins/haslam/skills/review-pcb/references/improve.md#project-an-idea).
Keep unaffected edits, recheck the complete sketch and confirm the
actual connections after refill. The [R9 comparison](../../docs/research/physics/review-r9.md)
reports separate results for each tested version.

Version 0.6.4 shows explicit tracks crossing a thermal gap alongside
the saved pour paths. A track may share copper with the only remaining
spoke. Inspect `explicit_tracks` without adding the counts. A track
touching a poured island provides no proof of a complete return.

Version 0.6.5 allocates width on supply and return traces from both
mean and commutation losses. A switching trial can now combine a
loss-priced width, parallel switch vias and a new bypass corridor.
When a leading trial would cover a fragile thermal connection, the
planner can spend a slot on a separate layout around those reliefs.
Keep the original until refill and verification.

With 0.6.6, add `"pair_access":true` to a placement request to inspect
which pads, vias, traces and keepouts obstruct the direct line between
current terminals. [Read the limits of this geometry check](../../plugins/haslam/skills/review-pcb/references/layout.md#explore-placement)
before acting on a suggested pose.

In 0.6.7, the [optional bypass bank](../../plugins/haslam/skills/review-pcb/references/switching.md#solve-a-parallel-bank)
uses complex branch impedances and the actual shared copper to estimate AC
current, PCB loss and component ESR heating. It keeps the imposed current
case for comparison. `switching.focus` offers a short list on loss and
clamped coupling without pruning the full comparison. On an unphysical
coarse coupling sign, `--refine` now requires two finer positive estimates
and retains the failed mesh for inspection.

Version 0.5 adds per-branch current and loss guidance, clearance-aware copper
edits, placement refinement and comparisons with a chosen starting board.
For small signals sharing a return, [declare two sense pads](../../plugins/haslam/skills/review-pcb/references/checks.md)
to measure their signed DC offset and keep it on the trade-off frontier.
Version 0.5.7 models current spreading through via lands to the drill rim.
Regenerate both sides of a comparison after changing the solver version.
Component pads remain ideal contacts. Since 0.5.8 a malformed project or
rejected custom rule file blocks review and staging. Inspect the
`haslam.review.blocked/1` response, restore the files and repeat. Missing
sidecars can still use defaults. Confirm that those defaults apply.
It works on a saved layout without KiCad, Docker, a router or model access.
A zone refill and native rule checks still require a suitable editor.
Give an agent the [review skill](../../plugins/haslam/skills/review-pcb/SKILL.md)
and [edit workflow](../../plugins/haslam/skills/review-pcb/references/improve.md).
See [the R8 comparison](../../docs/research/physics/review-r8.md) for the
trade-offs, test cases and limits.

Version 0.4 added intent and access checks, conflict-aware placement,
copper proposals and replay of multiple layouts on matched meshes.
Read the [skill workflow](../../plugins/haslam/skills/review-pcb/references/layout.md)
and [R7 results](../../docs/research/physics/review-r7.md).
The [benchmark harness](campaign/README.md) is optional and uses separate
native dependencies and model access. It is excluded from the offline wheel.

Version 0.3 added offline placement search and compact edit reports.
See [the R6 experiment](../../docs/research/physics/review-r6.md) for
the editor contract, comparisons and limits. The optional native routing
and verification harness is separate from the wheel.

Build from a trusted checkout with Python 3.11 or newer and setuptools 77+
installed in the builder. The build stages selected shared modules in a
temporary directory and uses a separate Python namespace so installing the
wheel does not overwrite the full solver. No network calls during build.

```sh
python tools/review/build_wheel.py dist
(cd dist && sha256sum -c haslam_review-*.whl.sha256)
```

For a target machine with compatible NumPy, SciPy (1.12+) and Shapely (2.1+)
already available, only transfer the wheel and the review-pcb skill folder.
Verify the checksum against a trusted build. From that Python environment use
`python -m pip install --no-index dist/haslam_review-*.whl`. If dependencies
are missing, prepare the wheelhouse on a matching OS, architecture and Python
version with internet access. An offline installation then needs only the
wheelhouse, the skill folder and Python with pip.

```sh
python -m pip download --only-binary=:all: -d wheelhouse dist/haslam_review-*.whl
python -m venv review-env
review-env/bin/python -m pip install --no-index --find-links wheelhouse haslam-review
review-env/bin/python -m pip check
review-env/bin/haslam-review board.kicad_pcb --two-pad
```

On Windows use the corresponding executables in `review-env\Scripts`. The
examples use a POSIX shell. Use the exact wheel path where globbing is absent.
No public package index release is assumed. The wheel includes GPL-3.0-or-later
license text. Preserve applicable licenses when redistributing dependencies.

## One folder for an agent

Build the wheel below, then make a standalone skill. The same numerical
dependencies must be available. The archive includes the source, design
rule vocabularies and CLI in a Python zipapp. No HaslamPCB installation,
KiCad, network access or environment change is needed for local review.

```sh
python tools/review/pack_review.py --skill dist/haslam_review-0.19.2-py3-none-any.whl review-pcb.zip
python -m zipfile -e review-pcb.zip skills
python -I skills/review-pcb/scripts/haslam-review.pyz --help
```

Share the complete `review-pcb` folder with the agent. Verify the archive
SHA-256 through a trusted channel. Keep the board in its own directory.
The script honors the same flags as `haslam-review`. The `-I` flag keeps
the board directory and Python environment variables off the import path.
A skill report alone cannot establish final connectivity or native DRC.

For a distribution test use Python with the three numerical dependencies
and no installed HaslamPCB or Haslam Review. From a trusted checkout run
`python -I tools/review/verify_portable.py skills/review-pcb`. This checks
the extracted checksums, loads the rule tables inside the app and runs the
same offline smoke tests as the installed command.

Omit `--skill` to bundle an installable wheel, the same Markdown skill,
worked examples, a netlist checker and offline verification scripts.

## Start with one decision

Compare the board with a separate netlist before editing when one is
available. The optional [source checker](review_source.py) uses the same
installed wheel and accepts KiCad XML and S-expression netlist exports
or a reference board's `--netlist` JSON. See the
[input guide](../../plugins/haslam/skills/review-pcb/references/checks.md).

```sh
python -I tools/review/review_source.py board.kicad_pcb source.xml
```

Keep the project and any custom rules next to the input board. Run
`haslam-review board.kicad_pcb --netlist` to recover terminal names.
Add known loads and [circuit intent](../../plugins/haslam/skills/review-pcb/references/checks.md).
Use one simultaneous DC operating state at a time. If currents are unknown,
start with `--two-pad --summary` to inspect resistance and connectivity.

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --pitch 0.5 --refine --assist > run.json
haslam-review --report run.json --next
haslam-review --report run.json --variant all
```

Exit 1 calls for inspecting the report before editing. Reuse a saved report
for alternatives and individual findings. A proposal predicts local effects.
Refill and remeasure the separate revision before comparing it with its parent.
Use fresh reports from version 0.5 or newer for protected-geometry comparisons.
For a close decision, use `haslam-review --portfolio trials/portfolio.json --refine --next`
to request a third mesh on all baseline portfolio entries. This keeps
the earlier measurements in the sensitivity ranges and identifies
repeated meshes and partially refined loops.

The first step names blocked measurements and flags assumed copper data.
An accidental reversal of a loop leg can make the estimated area vanish.
Verify the leg order and declare any real links between components using
[the loop request](../../plugins/haslam/skills/review-pcb/references/checks.md).
In a comparison, `check_facing` identifies a new or increased facing area
or plate estimate by opposing net. Review what that net does in the circuit.
`check_neighbors` also shows which signal pads gained or lost overlap with
a driven supply or return. Version 0.5.11 subtracts drill bores from the
union of the saved copper for surface and reference projections. Check
the receiver and return path even if those projections hardly changed.
With 0.5.12, `--report comparison.json --summary --limit 0` includes
`drive_area_mm2` and `drive_mohm` together for measured loops.
If the sample ranges of a contrasting choice overlap the input, the short
decision can show it as `withheld` with both ranges.

## Optional native trial host

The [copy-only driver](review_trials.py) is a separate script for an
installed wheel. It can stage several IDs without starting an editor.
Optionally supply a trusted absolute path to KiCad 10 to refill and check
each copy, compare the survivors and produce a short decision. Use only
trusted local projects and reports. Keep the original board.

```sh
python -I tools/review/review_trials.py board.kicad_pcb --report run.json --loads loads.json --checks checks.json --out trials --kicad-cli /absolute/path/to/kicad-cli --next
```

Omit `--kicad-cli` to stage only. Supply `--variant ID` once per selected
edit to override the default two trials. Use `--count 3` for a third trial
including an intermediate switch pour when offered. `--count 4` and
`--count 5` prioritize remaining switch controls. Use a new output directory.

For a model-assisted proposal, use `--edit idea.json --assist` when preparing
the report. The optional `--diversify --count 4` driver policy tries the
author's projected idea, a separate generated solution, a compatible
extension and a different physical approach when available. Read
`planned_tests` in `--report run.json --variant all` before staging. The
policy spends a trial budget without assigning a physical score to
missing estimates. Select experimental layer options by explicit ID.
After native checks use `--report trials/comparison.json --tradeoffs` to
see complementary choices and which measured quantities they sacrifice.
If you already have a different copper layout for the **same placement**,
append `--candidate alternative/board.kicad_pcb` to compare it alongside
the proposals. Keep identical matching project and custom rule files with
both boards. The host copies the candidate, checks assembly and protected
copper, and gives it the same native checks and measurements. It never
loads candidate paths from a report. Review undeclared nets separately.
Use a portfolio for placement changes.

With spare RAM and an editor that supports simultaneous jobs, add `--jobs 2`
to check two copies at a time after the parent passes. The default
is one native process. Staging stays serial. Reports preserve request
order and include separate staging, native and comparison timings.
Exit 1 signals a pending, failed or unresolved check. Inspect
`trials/result.json`, the native DRC reports and `trials/comparison.json`
when available. The short output includes counts by changed warning type,
relative to the input. Read `haslam-review --report trials/comparison.json --next`
for the saved choice and a measured alternative, `--summary --limit 0` for
all trials or `--actions` for details. Compare newly generated teardrops and
protected fills on the refilled parent and edits. Equal counts can still
mean different copper. Warnings, ignored rules, configured exclusions, schematic
parity, access constraints and assembly still need review. Each run uses
one operating state. Remeasure the saved alternatives under every required
state before selecting a layout.

If known, include `--intent intent.json` when creating the proposal report.
The driver rechecks declared access and orientation on refilled copies.
For a manually prepared portfolio, include the same object in `intent`.
Inspect inferred restrictions, unknown body heights and access separately.

Use a saved comparison for follow-up questions without rerunning the solver.
The table shows fine samples, two-mesh directions, worst rails, switch
copper area, plate estimates, changes in land warnings and unresolved cases.
Compare an automatic edit with alternatives that avoid new switch copper.

```sh
haslam-review --report trials/comparison.json --summary --limit 0
haslam-review --report trials/comparison.json --actions
```

Without the driver, write a [portfolio](../../plugins/haslam/skills/review-pcb/references/improve.md)
with a baseline. Save `haslam-review --portfolio portfolio.json` to
`comparison.json`, or add `--actions --limit 0` for both compact views.

## Verify an installation

On an isolated installation with the three numerical dependencies and
no checkout or CAD packages on the import path, run
`review-env/bin/python -I tools/review/smoke_install.py`. This checks the
entry point, proposals, copy-only staging, placement and comparison.

See the [DC guide](../../docs/research/physics/review-dc.md) for commands,
field meanings, coverage and benchmark generation. To compare an isolated
installation with local standalone benchmark results, run the following on
the same fixtures with matching numerical dependency versions.

```sh
review-env/bin/python -I tools/review/check_install.py native standalone --reference reference --tracks
```

The [review skill](../../plugins/haslam/skills/review-pcb/SKILL.md) operates
independently from the design-pcb installation and the full KiCad toolchain.

See [request examples](../../plugins/haslam/skills/review-pcb/references/checks.md)
for the component, return, loop and edit requests, batch syntax and Pareto
comparison. The [neutral JSON format](../../docs/research/physics/review-neutral.md)
works without a KiCad board. The [acceptance report](../../docs/research/physics/review-acceptance.md)
describes measurements and remaining model limitations.

A trusted editor may supply an external JSON record with `--refill-record`.
It must include `refilled` set to true, a nonempty `producer`, and the exact
`board_sha256` and `fill_inputs_sha256` for the refilled output, including
its applicable project sidecars. The tool checks binding only. It cannot
authenticate a producer. The record bypasses the reused-island suspicion
on a candidate. Missing or unsupported fills stay unresolved and saved
geometry stays conditional.
