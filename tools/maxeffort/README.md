<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Max effort: one board, as well as haslam can

Scope: the launcher `tools/maxeffort/run.py`, which lays out ONE board with every flow haslam has at large budgets and
keeps the best result. Keys: best-of-K, portfolio, need budgets, stage modules, elastic, one judge.

Goal, in order: a legal board, 0 unconnected, 0 DRC errors, then the physics score (hard violations, then mW_eq).
Compute does not count. Run it rarely, on a board that matters.

## How to use it (LLM or user)

1. **Answer the brief's questions first.** Run `python3 tools/maxeffort/run.py BOARD.kicad_pcb OUT_DIR`. If the physics
   brief (`python -m haslam.circuit.brief BOARD`, #226) still assumes values the board does not state (rail volts,
   cell currents, switching frequency and edge times), the launcher prints them and stops. Write the true values
   into `<stem>.haslam_intent.json` beside the board (haslam.intent/1 `facts`, keys as printed: e.g.
   `nets.<net>.V_V`, `cells.<cell>.I_A`) from the datasheets and the design's operating point, then run again. The
   physics judge uses the same facts, so the result is ranked on true values, not priors. `--facts-done` runs on
   the assumptions anyway (only when the values are truly unknown).
2. **Run.** The same command submits the portfolio through haslamq (priority 5, owner `maxeffort-<OUT_DIR name>`) and
   returns. Wait as the haslamq skill says; do not poll.
3. **Read the ranking.** The last job to finish writes `OUT_DIR/ranking.md` (and `ranking.json`) and copies the winner
   to `OUT_DIR/best.kicad_pcb` with its project files. `python3 tools/maxeffort/run.py rank OUT_DIR` ranks what has
   finished at any time. Each candidate's log, report, DRC and physics status are in `OUT_DIR/cands/<name>/`.

Options: `--k N` seeds per flow (default 8), `--prio`, `--owner`, `--python` (an interpreter with the flows'
packages; default a venv the launcher builds once in `$HASLAM_MAXEFFORT_CACHE`, default `/var/tmp/$USER/maxeffort`),
`--dry-run`. `HASLAM_STAGE_LIBRARY` (a stage template library, if the host has one) lets the stage search judge
library templates first, as the M3 searches did; without it the search starts from its own knobs.

## The portfolio

K seeds x 4 flows, one haslamq job each (2 CPUs, class timed); the two stage flows are skipped when the brief has no
commutation cell (they would repeat their stage-free twins exactly).

| flow | what runs |
|---|---|
| staged-modules | the M3 stage search on this board (free context, fit checked on the input, escape lanes, thermal facts, 48 trials per cell, the candidate's seed), its menus (`m3_modules.py`), then `haslam.joint.cli run` with the combined arm: `stage_soft_out=1`, `stage_pick_axes=W,displaced`, `stage_soft_price=1`, `stage_feed_copper=1`; the default board is delivered when it is cleaner than the held one |
| staged | the same staged run without stage modules |
| elastic-auto | `python -m haslam.elastic IN OUT --budget-x 4 --stages auto --stage-trials 48` (engine from main, #229; stage code from the pinned stage checkout via `HASLAM_STAGE_SRC`) |
| elastic-none | the same with `--stages none` |

Both staged flows: `--time 4 T` (T = the control's 900 s x sqrt(footprints/40), 900-14400 s), `--max-iters 0
--no-modules` (the measured recipe), split `need` (the branch default), `branches=2`, `branch_end=none`.

## Settings and why

Each is tied to a measurement (`tools/research/budget/NEXT-STEPS.md` on budget/alloc, `pst-m3/NEXT-STEPS.md`,
`tools/research/elastic/NEXT-STEPS.md` on room-plan; the engine itself is on main).

1. **Every candidate is routed and judged at the end; no pick before routing.** The placer's objective does not
   predict routing (18/39 boards right); the first route's opens do, but only routing shows them.
2. **K = 8 seeds per flow.** Best of 2 by KiCad's rank: -1.09 opens per run [-1.51, -0.73]; gains continued to K 3-4
   on older data without flattening. 8 is twice the largest K with a measured gain: with cost no object, the seed
   tail is covered past the measured knee.
3. **4 flows.** Different flows fail on different boards (held stages route worse on some boards, the elastic engine
   is less legal on others); the one judge picks per board, so a flow can only add wins.
4. **Staged --time 4 T.** Opens removed per extra CPU-h: 2 T 9.6, 4 T 6.8 (budget-alloc-a2): diminishing, still
   positive at the largest measured point.
5. **Split need (floor at the old split).** Stage budgets from the board's size, never less than the old split gave:
   16 % of staged runs starved the router or repair, and those leave 8.6 fewer opens per run at 4 T [4.8, 12.9]. With
   `--time 4 T` the floors are 4x the old split's, so no stage is starved.
6. **Finishing stage on** (the branch default): it removes opens in the time left, more with more budget. Note: its
   v1 arm added +0.36 DRC errors per run on 2 boards (copper at the edge, hole clearance); the judge ranks those
   below cleaner candidates, so best-of-K absorbs it.
7. **branches=2, branch_end=none.** The route keeps searching beside the finishing tries (hand-off and continue);
   2 is the configuration measured (budget-alloc-n6, br2); `none` gives each branch its full stage budget (runs not
   time-constrained). One CPU per line: jobs ask for 2 CPUs.
8. **Exchange-rate stop: not switchable.** The branch has no setting for it; repair rounds stop below the next
   stage's exchange rate only after their floor (`rate_free_s`), which `--time 4 T` makes 4x the old split's time.
9. **Stage modules, combined arm.** Held stages cut hot-loop losses 2-6x; the soft output pour (r12: held 3/6) and
   the routing-aware pick (2/6) are independent and together are the best arm; the default board is kept when the
   held board is less clean (cli.cleaner). 48 search trials per cell are the M3 r3 searches' count.
10. **Elastic --budget-x 4.** The largest point of elastic-curve-auto; `--stages auto` (no held module = `none`
    exactly) and `--stages none` both run, since auto's neighbours of a held module are not yet equal to none.
11. **One judge.** `tools/haslamres/restart.py judge` (haslam.rank.board_rank: legal, clean, unconnected, new DRC
    errors against the input's own, placement problems; work-mode canonical copy), then `haslam.excite.evaluate`
    and `haslam.intent.objective` (hard violations, then mW_eq on the terms every candidate computed). Physics only
    breaks ties of the KiCad rank.

## Expected cost

Per candidate: staged about 2 x 4 T CPU (two lines), plus the stage search for staged-modules; elastic about 4x the
staged CPU at x1 (room-plan head-to-head), so about 16 T at x4. With K = 8: roughly 8 x (8 + 8 + 16 + 16) T = 384 T
CPU, e.g. about 100 CPU-h on a 40-footprint board (T = 900 s), wall about one candidate's run when the queue has
room. Wall limit per job: 4 x the counted budget (restart.py's work ceiling), doubled for the stage search.

## Pinned code

| key | branch | commit | carries |
|---|---|---|---|
| stage | power/m3-satellites | ddfe9b74 | #228 (stage modules, soft output, pick axes, cleaner fallback) plus budget/alloc 7cfaf7c..5f9ecbc picked in (need budgets with floor, finishing stage, rate stop, round cap, loop.branches, loop.branch_end) |

Both staged flows and the stage synthesis of elastic-auto (`HASLAM_STAGE_SRC`) run from this pin. The elastic engine
(#229), the judge and this launcher run from main.

**Behind main (2026-12-25).** #228 and the finishing stage (#232) are merged; the need split and the branches of
budget/alloc were dropped ([dead-ends-2612-stages § 3](../../docs/research/dead-ends-2612-stages.md)). The pin and
`FREEROUTING_FORK` (37b1a8b, not the pin in `bench/freerouting.ref`) keep the staged flows on code older than main:
drop `PINS` in `run.py` and measure again before trusting them on a board that matters.
