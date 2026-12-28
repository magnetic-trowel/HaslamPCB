# HaslamPCB

**Describe a circuit board. Get a placed, routed and checked KiCad board, plus the files to order it.**

![A sensor board rendered in KiCad: sixteen footprints for temperature sensors below a milled slot, power supply above it](tools/research/llm-design/designs/bme280-array/fab/bme280-array-iso.png)

*Sixteen temperature sensors on one port, with a milled slot to keep the power supply's heat away from them. Written as
code by an LLM, placed and routed by haslam. [How it was designed](tools/research/llm-design/designs/bme280-array/DESIGN.md).
It has not been built yet.*

> **Are you an LLM or coding agent?** Skip this page. To design a board, read
> [docs/agents/design-a-board.md](docs/agents/design-a-board.md). To review or improve a saved layout,
> use the [offline review skill](plugins/haslam/skills/review-pcb/SKILL.md). To change haslam itself, read
> [docs/agents/improve-haslam.md](docs/agents/improve-haslam.md).

## How it works

1. **You describe the board**: what it does, what powers it, how big it can be.
2. **Your AI assistant writes the circuit** as a short Python file. You can also write it yourself.
3. **Haslam does the layout.** It checks the circuit, draws the schematic, places the parts and routes the tracks. It
   takes currents, heat and noise into account, not just whether the lines connect.
4. **You get a normal KiCad project** to open, inspect and edit, and files in JLCPCB's format.

Haslam never calls an AI model. It is free, open source, and runs on your own computer.

## Try it

### Review an existing layout without KiCad

Give a coding agent the [review-pcb skill](plugins/haslam/skills/review-pcb/SKILL.md)
and the [small Python package](tools/review/README.md). After installation try

```sh
haslam-review board.kicad_pcb --two-pad --summary
```

The agent supplies the circuit intent and operating currents. Haslam computes
where current flows, which paths lose power or drop voltage, and what copper
changes might help. Ask for one next step or compare several alternatives.
The program can stage a separate board. Refill pours and verify native design
rules and mechanics in an editor before accepting a change.

With known currents and critical nets, use the [load and check format](plugins/haslam/skills/review-pcb/references/checks.md).

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --pitch 0.5 --refine --assist > run.json
haslam-review --report run.json --next
```

The saved report keeps the detailed measurements local. The agent can
ask for a single action, a competing proposal or every measured trade-off.
See [the comparison with unaided edits and human layouts](docs/research/physics/review-r8.md)
for the accuracy, runtime and limits of the screen.

### Run the full design pipeline

You need Ubuntu 22.04 or 24.04 on a 64-bit Intel or AMD computer. On anything else, use [Docker](#docker).

```bash
git clone https://github.com/magnetic-trowel/HaslamPCB
cd HaslamPCB
bench/scripts/setup.sh --all     # installs KiCad 10, the router and the Python packages
./quickstart.sh                  # lays out a small USB LED board
```

On a 4-core cloud machine that already had KiCad, the setup took about 4 minutes and the board 6. Then open
`haslam-work/quickstart/routed/usb-led.kicad_pcb` in KiCad.

### Design your own board with Claude Code

Install the plugin once, inside Claude Code:

```
/plugin install haslam --marketplace magnetic-trowel/HaslamPCB
```

Then ask for what you want, for example:

> Design a 40 x 30 mm USB-C powered board with a temperature sensor and an ESP32-C3. I want five, assembled by JLCPCB.

Other coding agents work too: point them at [docs/agents/design-a-board.md](docs/agents/design-a-board.md).

### Lay out a board you already have

If your schematic is done and the parts are on an unrouted KiCad board:

```bash
tools/research/llm-design/synth/scripts/layout.sh my-board.kicad_pcb my-board-routed 1
```

Your file is not changed. The result goes in `my-board-routed/`. This takes minutes for a small board and hours for a large one.

### Design stages

| # | Stage | `pipeline.py` stage: what it runs | Gate |
|---|---|---|---|
| 1 | Requirements and parts | (you) read datasheets (tables and figures, not summaries); check stock and basic/extended status with the JLC parts API | every number has a page citation |
| 1a | Optional converter search | [`power`](#power-converter-research) when the design directory contains `power.json` | selected module recipe and evidence |
| 2 | Circuit as code | (you) `designs/<slug>/parts.py` (part cards), `design.py` (blocks, nets, operating facts and terms, board geometry in `d.board(...)`/`d.place.fixed(...)`, placement relations only where the guide above says; `haslamsynth api` lists every call), custom footprints; a hand `board.json` (outline, holes, fixed parts, pours, keepouts) still works and is merged | — |
| 3 | Schematic and checks | `build`: `haslamsynth jlc` (LCSC numbers of generic passives and the stock of every carded LCSC code, `jlc.json`; for each extended resistor it prints the nearest basic E24 values and their error: switch where the calculation tolerates it, as every extended part adds a setup fee), then `haslamsynth build -v` → `designs/<slug>/out/`: `.kicad_sch`, `.kicad_pro`, `.kicad_dru`, `bom.csv`, `report.md`, `<slug>.haslam_intent.json` | exit 0: 0 unwaived errors (incl. `rules.pin_escape`, `rules.pad_gap`), ERC clean, netlist round trip identical; read every warning in `report.md` |
| 4 | Unplaced board | `board`: `sch_to_board.py out out/board.json` (the build writes it from `d.board`; else the hand `board.json`) at the `size` stage's best outline, else `board.json`'s | board written |
| 5 | Pre-flight | `preflight`: `preflight.py <board> --probe` (KiCad and Freerouting reachable, rules parse, schematic parity, fixed parts legal, fab profile, intent, parts on class priors (`intent.priors`), a 3-minute place-and-route probe: `probe.place` names each unmet relation as requested, design or auto, and WARNs on an unmet requested or design one; `probe.route` names each blocked connection) | 0 FAIL; read each WARN and `blocked:` line. This is the unplaced board's gate: a plain DRC lists every unplaced part |
| 6 | Board size | `size [--start-density D] [--max-density D] [--attempts N]`: `size_search.py` (start at 25 % courtyard density, shrink while the board fits; a failure that is only `starved_thermal` or at most 3 router clearance errors with 0 unconnected is *local* and does not grow the board, the outline is routed again with the next seed; resumable). `board.json` `"outline_required": true` (or a reason string) tries only that outline | a fitting outline: one that passed, or failed only locally (the stage line names those errors for the layout seeds to clear) |
| 7 | Layout | `layout --seed N`: `layout.sh <board> <run> <seed>` (place, route, power copper, board finishing, DRC, `width_check.py`, `tombstone_check.py`; no physics, `HASLAM_EVAL=0`; minutes to hours); prints how far the outline could shrink to the parts' courtyards + 1 mm when that saves ≥ 10 % | ≥ 3 seeds routed (`HASLAM_PIPELINE_SEEDS`); the best has 0 DRC errors, 0 unconnected and passes `width_check` |
| 8 | Physics | `physics`: `haslam.excite.evaluate` + `haslam.intent status` on every passing seed, each saved as it finishes (a rerun reuses finished seeds unless `--fresh`); keeps the seed with the best physics rank (failing last, then hard, then limit + cost); names each violated hard term (value, limit, worst case), says when every seed fails the same term alike (a design issue: no more seeds), and WARNs when a design calc `tj_<ref>[_...]` (C) differs from haslam's junction temperature of that part by > 15 K | that seed: evaluation complete; no `hard` term violated; no `hard` term that matched no observation or rests on uncomputed sources |
| 9 | DRC warnings | `warnings`: the physics stage's seed's DRC warnings by type, plus `tombstone_risk` (`tombstone_check.py`) | each type listed in `designs/<slug>/drc_warnings.json` with a reason |
| 10 | Review | `review`: an independent review, by a reader who did not write the design (a fresh session or sub-agent given `design.py`, `parts.py`, `out/report.md` and the [review checklist](docs/topics/workflow/design-review-checklist.md), or a person) | `designs/<slug>/REVIEW.md` newer than `design.py` and `parts.py`, with header lines `Reviewer: <who>` and `Independent: yes` above its first `##` section; `Independent: no` (a self-review) fails |
| 11 | Fabrication | `fab`: `fab_outputs.py` (silkscreen references, zone refill, review images, DRC, Gerbers, drill, CPL, BOM, renders) | fab-report gate passes; no blocking question open in `report.md`; `fab-report.json` lists extended parts (each a JLC setup fee) |

### Docker

```bash
docker run --rm -it -v "$PWD:/work" ghcr.io/magnetic-trowel/haslampcb
./quickstart.sh /work/quickstart
```

The result appears in `quickstart/` in your current folder.

## What to expect

This is a beta. **Have someone who knows electronics check a board before you order it.**

- **It works best on** 2-layer and simple 4-layer boards: sensors, microcontrollers, small power supplies.
- **It can get the circuit wrong.** The automatic checks catch some mistakes, but miss most of them on unfamiliar circuits.
- **Large, dense boards often end up with connections left to route.** Haslam tells you which.
- **It doesn't match lengths or route coupled pairs for high-speed signals** such as DDR memory or fast USB.
- **Don't rely on it for** mains voltage, large batteries, vehicles, or anything that could hurt someone.
- **We have not yet built and measured a board made with it.** If you do, please tell us how it went.

## Help and feedback

- [Ask a question or show your board](https://github.com/magnetic-trowel/HaslamPCB/discussions)
- [Report a problem, or a bad board](https://github.com/magnetic-trowel/HaslamPCB/issues/new/choose). Bad boards are especially useful to us.
- [Contribute](CONTRIBUTING.md). Changes are accepted when they measurably improve real boards: [how that works](docs/agents/improve-haslam.md).
- [Read the research](docs/INDEX.md) behind it, including what didn't work.

### Run a design end to end

Once the design directory contains the circuit and its board definition,
use the same command for ordinary boards and boards with switching converters.

```sh
pipeline=tools/research/llm-design/synth/scripts/pipeline.py
python "$pipeline" path/to/design run
python "$pipeline" path/to/design status
```

`run` resumes at the first unmet gate, including optional converter synthesis.
It builds the schematic, checks the starting board, searches outlines, routes
seeds and evaluates the passing layouts. On success it prints the selected
KiCad board and evidence directory. Use that path to open the routed PCB.
The board in the design's `out/` directory is the starting board. Both
`status` and successful `physics` selections print the current routed path
while its gates still pass. Inspect `eval/modules.json` for actual
specialist use and `eval/status.json` for the electrical verdict.

For an LLM, `python "$pipeline" path/to/design layouts` returns JSON with the
current selection and passing alternatives. It checks the archived files
without running another search. Use `board_content.groups` to spot seeds
that produced the same board after ignoring UUID fields and top-level item
order. Compare one representative per group first. Every ID retains its own
evidence and can still be selected. Grouping does not establish electrical
equivalence. The host cost uses the design's pricing
model. Specialist frontier flags compare layouts within each search group.
Mesh ranges show observed variation across sampled meshes. They do not
bound physical error. Follow the receipt path for model assumptions and
load profiles. Each layout's `fallback_passives` lists modeled capacitors
and inductors whose nominal values had to be assumed. An empty list still
allows estimated parasitics. Inspect `base_passives` in the evidence folder's
`excite.json` for nominal values, bias corrections and winding resistance
before edits or corner sweeps. Changes to matched passive catalog records
invalidate cached evaluations. A stale archive returns a nonzero exit code.

Choosing a layout with `--select-layout` reruns the layout audit on that
board before refreshing physics. If the audit fails, the previous selection
stays in place. Run `python "$pipeline" path/to/design layouts --audit` to check every
passing board again without changing the selection. It refills zones and
runs KiCad DRC on temporary copies, checks the schematic, nets and ordered
parts, and replays the mechanical and specialist checks. It also reruns the
electrical width check using the current solver and the design's intent
and current injections. Each layout's `audit.width` lists failed nets,
warnings and unresolved inputs. Any failed check gives a nonzero exit code.
This requires the original module offers and KiCad environment. The audit
does not repeat the complete converter simulation or approve fabrication.

The pipeline's `status.json` also records finished layouts under `physics.choices`
and verdicts under `physics.seeds`. To choose another passing layout, use
`python "$pipeline" path/to/design physics --select-layout s2` with its ID.
HaslamPCB checks the archived inputs and reruns physics for that layout.
Pre-finish module options still need host validation before selection.

For a converter, inspect `physics.seeds.<id>.specialist` before recommending a
layout. It reports the local frontier, mesh sensitivity, assumptions and any
battery energy profiles with their model boundaries. The host score ranks
the whole board and can favor a different layout from the specialist's
preference. When `unstable` is true, check `holdout_escapes` and `phase_escapes`
before claiming an improvement. The full evidence is in the corresponding
`physics.evolution` receipt. Changing a receipt invalidates the physics gate.

In `layouts`, the specialist's `frontier` flag applies within its seed.
`specialist_comparison` compares finished boards across seeds with matching
model inputs, operating evidence, loops, grid policy and physical axes.
`objective_bounds` are empirical refinement intervals, not guaranteed error
bounds. A layout dominates another only when its upper endpoint is no worse
than the other's lower endpoint on every axis and strictly better on at
least one. Check `unresolved` pairs and `unranked` layouts before deciding.
Older receipts, missing confirmation meshes and sensitivity failures can
leave layouts unranked. This comparison leaves every passing choice available
and does not change the host's selection.

If a gate fails, inspect its log, address the cause and repeat the command.
A size search can need several batches. Use `--attempts N` to change the batch
size. Use `run --through preflight` for an early check or `run --through fab`
to continue through warning acknowledgments, independent review and fabrication
checks. The runner never supplies its own approvals.

## Power converter research

### Switching placement on the main path

During sizing and layout, HaslamPCB identifies exposed switching cells in
the schematic and generates fresh module placements and routes from the
host footprints. The current specialist targets movable, front-mounted,
two-layer buck and boost cells. Automatic recognition needs no extra file.
The LLM can optionally put `modules.json` beside `design.py` to declare
ownership and require the specialist. For example, a schematic with U1
and L1 on a buck switching net could use

```json
{
  "schema": "haslam.modules/1",
  "modules": [{
    "topology": "buck",
    "roles": {"controller": "U1", "inductor": "L1", "input_caps": ["C1","C2"]},
    "nets": {"vin":"BAT", "vout":"CORE"}
  }]
}
```

Use actual schematic references and resolved net names. Omit known roles
to let the engine infer them. Other roles include `output_caps`,
`bootstrap_cap`, `switches` and `feedback`. Use a full `cell` ID for a
multi-output controller. An explicit capacitor bank narrows ownership.
Contradictions and ambiguous matches fail. Declared modules default to
`required: true`. Set `automatic: false` at the root to limit discovery to
declared and synthesized modules. The optional root `trials` controls the
number of local layout starts per cell (default eight).

Inspect `eval/modules.json` in each layout run. It records proposals,
rejections, host selection, retained geometry, the M19n operator study
and any ordinary-layout fallback. A required module must survive routing
and verification. Keep operating currents, frequency, ripple and thermal
requirements in the normal design intent. A successful layout audit alone
cannot establish closed-loop stability or qualify a board for fabrication.

### Add a converter to a host design

The optional BOM search currently supports one nonisolated battery buck.
It uses the M18 battery models and reference layouts to select parts. M19m
then generates new placement and routing candidates and M19n evaluates
changes on the routed host. The reference layout never enters the host
menu. Before writing the circuit, copy [power19.json](tools/research/converter/power19.json)
to the design directory as `power.json`. Alternatively, put that object
in the `synthesis` field of `modules.json` and omit `power.json`. The example is a small, reproducible search
with one controller. Omit `controller` to let HaslamPCB choose, and omit `layouts`
for the normal 68-layout budget. Supply a supported profile and a noncolliding
`first_ref`. The default `jlc2` matches the host two-layer stack.
Set `HASLAM_CONVERTER_PYTHON` to the research environment's Python if it differs
from the pipeline interpreter. KiCad CLI must be available.

```bash
python tools/research/llm-design/synth/scripts/pipeline.py designs/my-board power
```

Read the printed recipe's `parts` and `selection` for the BOM, land dimensions,
modeled performance, warnings, assumptions and verification coverage. The LLM
supplies reviewed PartDefs and declares the host rails. In `design.py`, with
`cards` keyed by selected MPN (by value for a programming resistor), use

```python
supply = d.block("supply")
buck = supply.power_module(cards, vin="BAT", vout="CORE", gnd="GND")
```

Continue with `pipeline.py designs/my-board run` to build and evaluate the board. The
pipeline supplies the recipe to the schematic, verifies the unplaced board and
offers fresh module alternatives to the host placer during sizing and layout. Research
footprints are geometry references only. Use verified host footprints with matching
lands. A mismatch stops binding. The host may decline a stage during legalization.
Check the routed result and host physics before relying on the module's estimates.
For alternatives run `choices18g.py` on the `search` directory beside the recipe.

### Run the battery buck example

In the Linux layout environment, use a new design directory. The first command
selects a converter recipe and generates a two-layer test fixture with a
resistive load. The second uses the same pipeline as other host designs.

```sh
python tools/research/converter/benchmark19b.py --example designs/battery-buck
python tools/research/llm-design/synth/scripts/pipeline.py designs/battery-buck run
```

The example uses research footprints and incomplete part ratings. Use it to
check integration. It requires independent component and mechanical review
before fabrication. To resume, repeat only the second command.


For a **nonisolated 1.8 V battery buck**, translate the prompt into a copy of
[cell18g.json](tools/research/converter/cell18g.json). Supply the input range,
ambient temperature, load currents in mA and time fractions summing to one.
Supply the battery resistance in ohms and pairs of cumulative discharged mAh
and open-circuit volts. The example uses a normalized 1 Ah curve and an assumed
0.12 Ω source. Ask for missing critical constraints or declare assumptions.
Confirm the fabricator's minimum track width and clearance before enabling fine pitch.

From the repository root in the [research environment](tools/research/converter/README.md)
with KiCad CLI available, run this example in Bash.

```bash
cd tools/research/converter
export PYTHONPATH="$PWD/../buck:$PWD/../../../haslam/src${PYTHONPATH:+:$PYTHONPATH}"
python campaign18h.py cell18g.json run18h 240 5 5924107 0.20
python choices18g.py run18h 1
```

The last four search arguments are placement count, workers, seed and minimum
feature size in mm. Use a new output directory for each run. The default
selection maximizes modeled runtime. Read the returned metrics and assumptions,
then offer alternatives, for example `python choices18g.py run18h 3 loss_W`
for lowest worst-line loss. The exact boards are in `run18h/selected/`.
Keep any matching KiCad project file with its board. The ledger can contain
multiple BOMs per placement, so use the exported board for the chosen BOM.

Report uncertainties and verification gaps alongside the recommendation.
These are research layouts. A DRC pass does not qualify the controller,
assembly, battery life or board for manufacturing. See the
[component validation](docs/research/physics/converter-m18g.md) and
[field extraction benchmark](docs/research/physics/converter-m18h.md).

## License

The code is [GPL-3.0-or-later](LICENSE). Boards you design with it are yours. Docs, data and other material have more
permissive licenses: see [LICENSING.md](LICENSING.md).
