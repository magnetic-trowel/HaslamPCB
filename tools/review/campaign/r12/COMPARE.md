<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# The assisted editor and the independent examiner

See the [combined results](RESULTS.md) and [placement study](PLACEMENT.md).

The reusable [skill](../../../../plugins/haslam/skills/review-pcb/SKILL.md)
and [standalone wheel](../../README.md) work locally. This folder contains
the experiment, which additionally needs native CAD, the full research
solvers and a model for generation. Keep all three separate. Start with
the [protocol](PROTOCOL.md), [registration](REGISTRY.md) and
[decision log](LOG.md).

## What transferred

Both developments descend from R9. Both reserve functional judgment for
the designer, try real copper on copies and give feedback. They split the
work at different points.

| Task | R11, revision 2ab0e771 | Layout kit, revision 9ebf6f00 | R12 choice |
|---|---|---|---|
| Functional knowledge | Pin roles, loads, signed paths, optional intent and access | Blocks, pin customers, protected signals, clocked parts | Ask for priorities and verified pin relationships with no coordinates, retain uncertainty |
| Arrangement | Legalize the author's drawing and compare with constructed arrangements | Construct eight placements from intent | Preserve the drawing, try an extra local placement around actual pins and compare with an independent construction |
| Routing | Support named-pad geometry, optional editor integration and matching of saved copper | Custom maze routing for two layers, power expansion, incremental rebuild and ground-via variants | Keep the host or the author's traces. Use failed exits on one matching pose. Test a connected run, a via or a warm copper patch on a separate copy |
| Revision | Diagnose a saved route, expose candidate edits, keep the physical tradeoffs | In the later workflow, give a new editor independent authority to raise and close open points | Give a fresh reviewer one measured question with evidence and any holds. Check nearby exposure even when the changing conductor is a nominally quiet supply |
| Decision | Compare separate physical axes and solver support | Representative simulated harm and blind reviewer votes | Separate legality, application priorities, support, physical tradeoffs and author preference |
| Dependencies | Standalone reader and geometry engine, optional CAD | Checkout, numerical stack and KiCad | Transfer a Python wheel and skill. Use native CAD for release checks and a separate solver to measure the experiment |

The [original layout study](https://github.com/magnetic-trowel/HaslamPCB/blob/9ebf6f001a0b0361276105dbbb852dbaeba8fdee/docs/research/layout-kit-2612.md)
reported impressive improvements in its own loss function but no wins in
12 drawing judgments of fresh automatically composed layouts. The
[later critique study](https://github.com/magnetic-trowel/HaslamPCB/blob/9ebf6f001a0b0361276105dbbb852dbaeba8fdee/docs/research/layout-last-step-2612.md)
won 21 of 24 overall votes. Electrical-only votes were 9 to 8 with 7
ties. Connector markings, warnings, polarity, thermal reliefs and access
mattered. The R11 campaign used different problems and criteria. These
votes cannot be added to independent comparisons. We transferred the
division of work and the critique approach. We did not import the entire
router, a mandatory second model or a weighted design score.

## Replaying the evidence

Run from the full HaslamPCB research environment. Keep original project
files, raw model messages, local path manifests and unredacted solver
receipts in a private experiment directory. Keep the interpreter, native
KiCad executables, seed, board rules and routing backend fixed. Use
`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`
and `PYTHONHASHSEED=0`. Put the campaign directory, its `r9`, `r10`,
`r10/layout` and this folder on the research PYTHONPATH. Run the
standalone reviewer from its own isolated environment. Check the earlier
and current versions separately.

1. Apply the R10 source, schematic and mechanical preflight. Use the
   selected source digests and terminal definitions in [terminals.json](terminals.json)
   with `r10/ports10.py`. Seal with `sources12.py` using the historical
   circuit index. Check the human and reset pin groups and preserved
   interfaces. Freeze the independent [mesh and field probes](referee/README.md)
   on the resulting fixtures before routing.
2. Generate the anonymous shared drawings with `r10/seed10.py`. Generate
   designer-only requests with `roles12.py`. Collect one immutable receipt
   per question. The harness expects a matching prompt digest, response,
   duration and usage report. No model calls happen in the reviewer.
3. Run `route12.py first` and `constructor`. After the first results use
   `r10/coach10.py` twice, once without assistance for `retry` and once with
   `--assisted` for `coach`. Collect both sets with `seed10.py`.
   Run `route12.py native`, `old` and `new`. Use the R11 pilot and
   wheel for first, native and old and the R12 pilot and wheel for
   constructor and new. Each call takes the work root, pilot, CAD adapter
   and isolated wheel interpreter. A missing response is charged. No
   cherry-picking among unsuccessful starts.
4. Run `decide12.py vote` and `collect` using the same private vote
   directory. Use the native-only chooser on eligible alternative
   literals. Run the other nominations with their matching wheel
   executables and freeze them all with `decide12.py seal`. Use
   `cost12.py` for effort and the independent referee on every nominated
   and unselected candidate. Use `outcomes12.py` with the judgment file,
   pin manifest, an unused JSON destination, and the ordered arms.
   Put `human` last. Keep submitted, refilled and as-saved diagnostics
   separate. The program recomputes the observed frontier and rejects a
   mismatch with the referee.
5. For the [shared draft test](copper/README.md), `early12.py` releases
   irrevocable parents as soon as every preceding choice is accounted
   for. Match its releases against the complete sealed parent file.
   Preserve the original even if the second editor chooses an edit.
   Thermal supplements are a separate experiment.
6. For the [direct-drawing challenge](pen/README.md) use [pencil.json](pencil.json) and
   [pencil_sources.json](pencil_sources.json) with the same admission
   criteria. Exclude all 20 main layout circuits from this additional
   panel. Use the [R10 drawing protocol](../r10/DRAW10.md) with the locked
   R12 wheel. The model supplies the entire intended copper on each try.
   This measures a different operation from the placement experiment.

## Reproduce the panel and check the examples

Use `python inventory12.py "$work/selection" "$work/direct/fixtures" panel.csv`
to regenerate the [27-circuit inventory](panel.csv). The total includes
padless objects. Assigned nets include singletons. Routable nets have
more than one distinct reference and number. The count does not require
a track when the terminals already share metal. Electrical support is
limited to the source declarations. See [the consumer test](DEVELOPMENT.md)
for the separate development cases.

To compare the installation and portable archive, first verify their
trusted checksums. Extract both to fresh folders, install the wheel
offline in one numerical environment and leave a second environment
with only the numerical dependencies. Supply the paths to both Python
interpreters. Use a new output directory.

```sh
python examples12.py "$workshop" "$skill" "$installed" "$numerical" receipts
```

The test runs all 18 documented JSON examples twice in separate working
directories. It compares the staged copper bytes, verifies that the
original routed input was unchanged and checks four saved handoffs
using the standard library alone. The smoke tests additionally prevent
network and child process access. None of these steps runs native DRC.

## Replay selection and verify the distribution

From this directory run the following checks with Python and pytest.
The retention analysis requires the original `routed12` and `cost12.json`
files under the working directory. It compares the displayed alternatives
on each start to an independently reconstructed set. Count a menu only
when at least two distinct outputs clear all gates and have complete data.
Also report singleton menus and failures. A withheld candidate and a
dominated candidate are different states. The pooled comparison asks how
much each method contributed when looking across *all* the submissions.

```sh
python -m pytest -q test_outcomes12.py test_retain12.py test_screen12.py test_rescue12.py
python outcomes12.py "$grade" "$work/selection/pins.json" paired.json r12 r11 unaided seat automatic rerank human
python retain12.py "$grade" "$work" retention.json
python screen12.py "$grade" calibration "$review" "$work/routed12/candidates.json" --workers 2
python screen12.py "$grade" automatic-grid "$review" "$work/routed12/candidates.json" --workers 2 --pitch auto
```

Here `grade` is the sealed judgment file and `review` is the installed CLI
in a fresh virtual environment. Put the single distribution wheel beside
the environment directory. This solver check uses the physical inputs
from the fixture and the nominated and unselected board files. No
independent values are passed to the reviewer. Match on file digests,
project rules, terminal cases and probe keys. Use absolute pickup
magnitudes only where polarity stays resolved. A change in precision,
a repeated mesh, an unrefined current leg or an analytic kernel interval
straddling zero cannot establish a direction on its own. Interpret
relative errors carefully, particularly at near-zero taps.

During a long trial, `prime12.py "$work/nominations" calibration "$review" first.json`
can measure the already-locked artifacts without loading a single grade.
The cache identity includes the candidate bytes and project files,
terminal map, checks, wheel, entry point, measurement code and pitch.
Each cache entry binds its input and output digests. The summary filters
independent strict eligibility, charges the measurements and reports
their peak memory. A warm replay's elapsed time excludes the earlier
worker time. Automatic grids use a separate folder.

### Conditional second slot

In the [secondary test](REGISTRY.md#conditional-retry-experiment-0930-utc)
record the choice and cost **before reading grades**. Use the sealed
cost and trial receipts from the primary study. A valid first drawing
retains its original second trial and choice. A failed first drawing
triggers a separate automatic construction, which has no access to
the model. A successful construction is a provisional submission.
Every author and each slot is charged. Designer intent for the assisted
arm is charged up front, split across its repeat starts.

```sh
python rescue12.py lock "$work" conditional.json
# Save the printed SHA-256 separately as lock_hash before opening grades.
python rescue12.py report "$grade" "$work/selection/pins.json" conditional.json retry.json "$lock_hash"
```

This test uses no additional route or model draws. Report its results
as dependent replays. Use only fixed supports and finite-volume outcomes.
A mesh available only under the earlier nominations cannot confirm this
new selection. No trial from this replay enters the primary comparison.

See [the portable skill instructions](../../README.md#one-folder-for-an-agent)
for the install-free folder or the wheel. The local workflow and referee
do not share a Python installation.

Consult each experiment's README for its additional tests, costs
and limitations. No evidence here constitutes clearance to manufacture.
