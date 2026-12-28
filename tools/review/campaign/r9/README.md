<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R9 switching review experiment

This is a research harness. For a board review, install the
[small kit](../../README.md) and use the
[review skill](../../../../plugins/haslam/skills/review-pcb/SKILL.md).
The kit omits every script, data file and dependency in this directory.
It reads a saved board without invoking KiCad. A native editor remains
necessary for the **benchmark** to refill and check changed boards.

## Experimental unit

The [plan](../../../../docs/research/physics/review-r9-plan.md) defines the endpoints.
One start is a common connected layout at fixed placement. Each trial
is a copy of that layout under the original project and rules. Create
starts using [board requests](briefs/README.md) and
[archived schematics](corpus/README.md). Exclude earlier projects and
matching schematic fingerprints. Refuse unverified route unlocks.
A locked footprint without pads can remain as fixed non-electrical artwork
when the entire graphic, UUID, side and pose survive every stage.
A preserved copy retains all locks. Never replace a mechanical constraint
with an approximate suggestion.

| Arm | Available edits before choosing | Decision information | Model calls per start |
| --- | --- | --- | ---: |
| ordinary | Common first edit | Native results | 2 |
| retry | Common first edit and three additional independent edits | Prior attempts with rule locations and native results | 5 |
| r8 | Common first edit and up to three R8 trials | Native results, R8 skill excerpt and measured choices | 2 |
| r9 | Common first edit and up to three R9 trials | Native results, R9 skill excerpt and measured choices | 2 |

The unchanged parent is available in each arm. Count failed trials, proposals
blocked before creation and forced decisions. Count the common first call
once when measuring actual usage and once per arm for standalone estimates.
Thus the actual count is eight calls per successful start. The comparison
with retry matches attempt ceilings. Report the different elapsed times and
tokens. A strict native failure excludes that edited copy. Native warnings,
including changes at constant count, go to the decision maker. Warnings
are distinct from errors. A failed response defaults to the original board.
Every selector is a new isolated call. Human layouts are read only by
preparation staff and independent evaluators.

## Running a sealed comparison

Use a private directory outside the checkout with a full HaslamPCB environment.
Use LF sources. Keep chips/AA tuning, main evaluation and replication in
different directories. Preserve the original physical snapshots and
independent operating cases. Use one separate isolated Python installation
of each review kit, with the corresponding unpacked directory. Pin the
versions and hashes including the skill, references and host driver.
The verifier runs on a separate frozen HaslamPCB tree. Avoid shadowing the
campaign scripts by importing a directory of historical scripts ahead of
the current one. Limit numeric library threads to one per worker.

```sh
C="$ROOT/tools/review/campaign"
R="$C/r9"
export PYTHONPATH="$R:$C:$R/briefs:$R/corpus:$ROOT/haslam/src:$ROOT/bench/src:$ROOT/tools/research/converter:$ROOT/tools/research/buck"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export HASLAM_WORKERS=1 PYTHONDONTWRITEBYTECODE=1
python -m pytest -q "$R"
cd "$PRIVATE"
cases=("$B/r9coach" "$B/r9cap" "$B/r9desk" "$A/solar" "$A/led" "$A/lift")
protocol() {
    python "$R/protocol9.py" "$1" matched "${cases[@]}" \
        --r8 "$K8" "$P8" --r9 "$K9" "$P9" --audit "$R/verification" --launcher "$C/sessions.ps1"
}
protocol plan
protocol seal
protocol prepare
```

Here `$B` and `$A` contain generated neutral starts, `$K8` and `$K9`
are unpacked kits and `$P8` and `$P9` are their respective Python executables.
The full environment supplies `HASLAM_KICAD_CLI` and `HASLAM_KICAD_PYTHON`.
`plan` records program digests and the study design. `seal` locks input and
neutral route provenance. `prepare` derives authorized copies, refills and
checks them, then emits isolated prompts only for eligible starts.
Failure of any integrity check invalidates downstream evidence.

Dispatch the generated `first` queue using the signed-in model runner only
where the data owner has authorized sending the listed information. Review
the payloads and SHA-256 digests. A queue contains a manifest, digests and
a child `queue` directory. Only the one-turn prompt text goes to the service.
Never send board files, source locations, human results or private solver
scores. A Windows runner can use a separate clean copy of the queue
directory and its two manifests.

```powershell
./sessions.ps1 -Folder "$queue/queue" -SingleTurn -Workers 3
```

Retain the exact `.in` and `.json` replies under the corresponding
queue directory and the local service logs for accounting. Do not reuse a
thread or replace a failed design by another draw. The first call and
all retries receive the same design facts, geometry grammar and terminal
probes. Retry feedback contains only earlier geometry and native outcomes.

```sh
python -m experiment9 apply matched
python -m trials9 matched matched/r8-01 "$P8" "$K8/tools/review/review_trials.py" --settings r8
python -m trials9 matched matched/r9-12 "$P9" "$K9/tools/review/review_trials.py" --settings r9
skill=plugins/haslam/skills/review-pcb/SKILL.md
cp "$K8/$skill" matched/r8-01/
cp "$K9/$skill" matched/r9-12/
```

For each of 2, 3 and 4 run `python -m retry9 matched N`, dispatch
`attempt-N` as above and run `python -m retry9 matched N --apply`
before generating the next prompts. The two reviewer jobs and retry loop
can run concurrently. Both reviewer jobs use the same pitch and refinement
and verify each imported candidate independently.

```sh
python -m choice9 prepare matched matched/select --retry --r9 r9-12
# Dispatch matched/select. Keep the private answer map outside the model queue.
python -m choice9 freeze matched matched/select
protocol verify
sha256sum matched/select/frozen.json
python "$R/briefs/selection_audit9.py" matched --select select
python "$R/briefs/costs9.py" matched --r8 r8-01 --r9 r9-12 --select select --require-retry --output costs.json
```

## Independent evidence

Pin the last digest externally before releasing the choices to a different
process. Follow [the verifier instructions](verification/REVIEW-R9.md)
for the full field and circuit solve, independent finite-volume check,
duplicate detection, labeling and collection. Run a reference manifest
separately where archival human layouts exist. Carry over the `id`
and `automatic` fields with `aliases9.py`. Feed the merged, labeled
`collect9.py` output to the scorecard.

```sh
python "$R/analysis/scorecard9.py" comparison.json report
```

Compare median and envelope decisions across the four current/contact
models. These calculations share assumptions. They are sensitivity checks
on the same designs. The terminal view uses the same specified current
drive as the reviewer. The other three use a loaded pulse solution plus
their own DC model. The subtotal includes mean conduction, AC copper above
that mean and two hard edges of board charge. It excludes package and
device switching. Read the detailed coupling and geometry fields before
interpreting a lower subtotal. Blank columns are unobserved, never zero.
Compare per board, retain both seeds and count a repeated human only once.
The hindsight columns diagnose missed alternatives. They cannot be used as
a deployed selection rule. Solver ranges cover just the sampled numerical
and model changes.
