<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Improve haslam: instructions for LLM agents and contributors

Scope: how a change to the placer, router or physics is tested and adopted. Not here: designing a board -> [design-a-board](design-a-board.md); tiers and suites in full -> [experiment tiers](../topics/verification/experiment-tiers.md).
Keys: improve haslam, experiment procedure, contributor guide, comparable results

| Part | Path | Does |
|---|---|---|
| haslamsynth | `tools/research/llm-design/synth/` | circuit code → checked KiCad schematic, rules, BOM, operating intent |
| haslam | `haslam/` | placement, routing, physics evaluation |
| haslamq | `tools/haslamq/` | job queue for a shared host |
| haslamres, haslambench | `tools/haslamres/`, `bench/` | benchmark corpus, results store, experiments |

## Procedure and rules

haslam is improved by experiment: a change is adopted when it measurably helps on benchmark boards, paired against a
control, and never by changing how results are scored. The control is current main.

**Extra setup.** The corpus and harness: `source bench/.venv/bin/activate && haslambench doctor`; boards in the corpus
directory, results in `$HASLAM_RESULTS` (default `~/haslam-baselines`, `tools/haslamres/README.md`). Unit tests:
`haslam/.venv/bin/pytest haslam/tests`, `pytest bench/tests`.

**Procedure** (`docs/topics/verification/experiment-tiers.md`, `bench/suites/README.md`):

1. Branch off current main, make one change, add tests, push (merge main in again if it moves before you run).
2. Write `$HASLAM_RESULTS/experiments/<name>/PLAN.md`: the question, the change, the suite, the metrics compared.
3. Choose the boards. A change that acts on every board runs on the sprint suites; a change to one mechanism (BGA escape,
   pours, converters, …) runs on `bench/suites/mech/<mechanism>.txt`. No board over 0.5 CPU-h per run; no total
   limit: size the campaign by its printed estimate, large enough for a result without bogging down the host. Larger
   tiers (ladder, canary) only after a sprint result.
4. Run: `python3 tools/haslamres/haslamres.py sprint <name> --base bridge|staged --commit <sha>` runs your arm against
   main's control (its stored runs where the method matches exactly, else run fresh). Smoke one or two boards first and read their runs.
5. Verdict, paired per board and seed: worked, did not work or undecided, with an interval, in `VERDICT.md`. It weighs
   completion, DRC errors and physics together and keeps the arms no other arm beats on all of them. The headline task is
   `joint-fixed` (circuit, outline and fixed mechanical parts in; no human copper). Mixed results get a per-board look.

**Rules that keep results comparable**

- Scoring code (`bench/src/haslambench/score.py`, the evaluators) defines the benchmark. A fix to it is its own commit that
  says why, and stored results are re-scored, not re-run.
- The control is main at the sha the experiment records, with the Freerouting fork that sha pins; the arm is that main plus
  one change. Both run on counted-work budgets.
- A method's only score is `kicad-cli` on its re-opened output board.

What the code does by default: [`docs/STATE.md`](../STATE.md) (generated). Background: [`docs/INDEX.md`](../INDEX.md) (digests, then topic docs; `research_notes/` is raw evidence).
