<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# A second router for the boards ours leaves open

Scope: which other routers close boards our Freerouting fork leaves open, how the joint loop uses one, what it costs. Not here: the restart portfolio of our own router -> [restart portfolio](routing/haslam-restart-portfolio.md); other routers' own claims -> [open-source routers](../topics/landscape/open-source-routers.md).
Keys: second_router, Trouting, RubberRouter, topologicalrouter, TraceMaker, Freerouting 2.6.0, first_router, haslam.route.external, router-trial, router-set, reseed, trouting_pop, install_trouting.sh, accept unchecked DRC, bbox_of

**Status:** works, on by default where Trouting is installed.

## Which router (experiment `router-trial`, 2026-12-24..27)

Only the first routing differs between arms; every later stage of the bridge is the same. 264 corpus boards at their human placement: 164 our
bridge had left open, 100 it had cleaned. "Reseed" is our own router again with another item order, the fair comparison.

| Router | Cleaned of the 164 | Against the reseed (exact McNemar) | Kept of the 100 |
|---|---|---|---|
| ours, same seed again | 18 | | |
| ours, reseed | 36 | | 97 |
| **Trouting** (MIT, `e795e70a`) | **61** | 37 against 12, p 0.0005 | 98 |
| TraceMaker (GPL-3.0-or-later, `db5950f4`) | 56 | p 0.004 | 94 |
| RubberRouter (GPL-3.0, `b07ed7e6`) | 41 | p 0.52 | 96 |

- At equal CPU, our router and Trouting close 36 boards that our router and its reseeds do not, against 8 the other way.
- As a replacement for our router Trouting is undecided: +0.024 [-0.005, +0.047] of the corpus clean. So it is a second router, not the first.
- TraceMaker lost 6 of the 100 clean boards, one more than the rule fixed beforehand allows; RubberRouter is no better than a reseed.
  Freerouting 2.6.0 closed none of the 8 boards of the first trial and took 1.8 times our CPU. Their adapters are not on main: branch `audit/router-trial`.
- The DRC errors Trouting leaves on open boards (300, ours 215) are solder-mask bridges on a few boards (281 of 300, ours 199 of 215).

## How the joint loop uses it

`loop.second_router` (on; a test switch): the kept board that still has open connections after the finishing tries is routed once more, whole,
with Trouting first and the same repair rounds, last mile and checks after it, in the first route's budget again. The loop's acceptance rule
judges the result, so the better board stays. It runs only in wall time our own stages left, and only where Trouting is installed
(`tools/research/routing/external/install_trouting.sh`); otherwise the report's `second_router.skipped` says why.

Trouting is a separate program in a sandbox without network. Two things are done on our side, without changing its files:

- **Counted steps instead of a clock.** Its limits read the wall clock, so its routes depended on the machine's load. Ours reads its search
  steps (`budget.RATES["trouting_pop"]`, 5.5e-7 s, median of 9 boards, 3.6-6.6e-7), and which setups count follows their order, not
  which ended first. The routes of 9 boards were byte-identical with one and with two setups at once.
- **A pad without a grid cell.** Trouting fails on it (2 of the sprint boards); the whole board is searched instead. One of the two
  (atlantis can485) still ended in an error in the benchmark. It routes when started from the finished board, and the cause was not found; the
  report now carries Trouting's own last line.

## Result on the sprint boards (`second-router-1`, `second-router-2`, 2026-12-27)

Placed and routed, one start, 139 boards, seeds 0 and 1, main 8ecb35f0 with and without the second router, one evaluator. 62 boards were run with the
fixed version; on the other 77, where it is never asked, the first version's runs stand. Brackets are 95 % intervals over boards.

| | main | with the second router | difference |
|---|---|---|---|
| Clean runs, of 278 | 158 | **172** | 14 gained, 0 lost, exact McNemar p 0.0001 |
| Open connections, total | 1,896 | **1,598** | -1.07 per run [-1.56, -0.64]; fewer on 51 runs, more on none |
| DRC errors, total | 860 | 862 | 2 thermal reliefs with too few spokes, on one run |
| Physics over loops closed on both boards, log ratio | | | -0.03 [-0.04, -0.01] (lower is better) |
| CPU | 97.6 h | 110.7 h | +14 % [+11, +16] |

- Of 124 runs on those 62 boards, 12 were closed by our own router, 64 kept the second router's board, 39 kept ours, and 9 skipped it for lack of
  wall time. On 23 of the 39 Trouting gave no
  board: no setup ended within the budget (20), it failed (2, one board), or the wall limit ended it (1).
- Against more starts of our own flow: for the 120 runs that did not end clean, the board's other seed was clean in 14, at 57.7 CPU-hours. The second router
  cleaned 14, at 12.5.

## What the first run got wrong

- The wall time held back for the second router starved our own stages: one large board went from 36 to 180 open connections.
- A board whose DRC had not run was accepted over an illegal one, because its placement errors read 0 (fixed on main in #369 meanwhile).
- One setup ran several times past the budget on a large board, was killed, and left nothing. A setup now stops at the whole budget and the best
  board so far is on disk.
