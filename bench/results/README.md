<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dated benchmark write-ups

Scope: index of the hand-written result reports of 2026-10-22 to 2026-11-13, with the era each belongs to. The reports are records: the numbers in them are never changed. Not here: what the results mean today -> [research map](../../docs/research/README.md); results since mid-November 2026, which live as experiments (`REPORT.md`, `VERDICT.md`) in the results store ([haslamres](../../tools/haslamres/README.md)) and are summarised on the research pages.
Keys: bench results, dated reports, benchmark era, score version, task spec, index of results

Eras do not compare with each other: task specs 4 to 10 and score versions 5 to 12 were in use here (current: [STATE](../../docs/STATE.md)). A blank era means that the report states none.

| Report | Era stated | Subject | Used by |
|---|---|---|---|
| [2026-10-22 qualified k10 baseline](2026-10-22-qualified-k10-baseline.md) | spec 4-5, score 5 | Freerouting 2.5.0 on the 112 qualified boards | [bridge](../../docs/research/routing/haslam-freerouting-bridge.md) |
| [2026-10-23 critical copper v3](2026-10-23-crit-v3-4e88308.md) | spec 5 | critical copper before the bridge | [critical copper](../../docs/research/routing/haslam-critical-copper.md) |
| [2026-10-23 placement, split C, e171267](2026-10-23-place-split-c-e171267.md) | spec 4 | placer legality | [placer](../../docs/research/placement/haslam-placer.md) |
| [2026-10-23 placement, split C, 34fa56b](2026-10-23-place-split-c-34fa56b.md) | spec 5 | closed-loop legality | [exact legality](../../docs/research/placement/haslam-exact-legality.md) |
| [2026-10-24 full benchmark](2026-10-24-full-benchmark-03096d9.md) | spec 6, score 7 | every arm on splits A+B; the split-C part was never completed ("in progress" is its final state) | [staged](../../docs/research/joint/haslam-staged.md) |
| [2026-10-24 joint loop, A+B](2026-10-24-joint-ab-4814e11.md) | score 7 | joint loop against staged | [joint loop](../../docs/research/joint/haslam-joint-loop.md) |
| [2026-10-24 joint loop, last mile](2026-10-24-joint-last-mile-local.md) | score 7 | six split-B boards, local host | [joint loop](../../docs/research/joint/haslam-joint-loop.md) |
| [2026-10-24 joint loop, B6](2026-10-24-joint-loop-b6.md) | | work-in-progress snapshots | [joint loop](../../docs/research/joint/haslam-joint-loop.md) |
| [2026-10-24 last mile, A+B](2026-10-24-last-mile-ab-57487e6.md) | score 6 | last-mile stage | [last mile](../../docs/research/routing/haslam-last-mile.md) |
| [2026-10-24 last mile, C6](2026-10-24-last-mile-c6-57487e6.md) | | last mile on six hard boards | [last mile](../../docs/research/routing/haslam-last-mile.md) |
| [2026-10-24 physics fidelity](2026-10-24-physics-fidelity-92afed4.md) | | PEEC re-scoring in the critical router | [exact physics before routing](../../docs/research/placement/haslam-exact-physics-before-routing.md) |
| [2026-10-24 pipeline, A+B](2026-10-24-pipeline-ab-c9c49d6.md) | spec 6 | place, then bridge | [staged](../../docs/research/joint/haslam-staged.md) |
| [2026-10-24 pipeline, split C](2026-10-24-pipeline-c-c9c49d6.md) | | place, then bridge | [staged](../../docs/research/joint/haslam-staged.md) |
| [2026-10-24 physics ablation](2026-10-24-place-physics-ablation-1ef5bf1.md) | spec 5 | placer with and without physics terms | [physics terms](../../docs/research/placement/haslam-physics-terms.md) |
| [2026-10-24 routability probe](2026-10-24-place-routability-probe-1ef5bf1.md) | spec 6 | placements routed by one router | [placer](../../docs/research/placement/haslam-placer.md) |
| [2026-10-24 restart portfolio](2026-10-24-portfolio-ab-0465818.md) | | seeded restarts in waves | [restart portfolio](../../docs/research/routing/haslam-restart-portfolio.md) |
| [2026-10-25 10x budgets](2026-10-25-crit-v6-10x-1ef5bf1.md) | | longer budgets | [routing dead ends § 1](../../docs/research/routing/haslam-routing-dead-ends.md#1-longer-budgets-did-not-work) |
| [2026-10-25 fixed-interface baselines](2026-10-25-fixed-baselines-814ba9b.md) | spec 8 | tasks with connectors and mechanics fixed | [fixed interface](../../docs/research/placement/haslam-fixed-interface.md) |
| [2026-11-04 pad-edge entry](2026-11-04-pad-edge-entry-59caa02.md) | | pad entries on 12 boards | [pad-edge entry](../../docs/research/routing/haslam-pad-edge-entry.md) |
| [2026-11-04 taut pad tails](2026-11-04-taut-pad-wide-6dc0927.md) | | overhang test, necks | [taut arcs](../../docs/research/routing/haslam-taut-arcs.md) |
| [2026-11-05 critical copper tightened](2026-11-05-crit-tighten-26f47f6.md) | | taut before lock | [routing stages](../../docs/topics/routing/routing-stages.md) |
| [2026-11-05 finish stage](2026-11-05-finish-bf83d62.md) | | one journaled gate against three chained passes | [routing stages](../../docs/topics/routing/routing-stages.md) |
| [2026-11-05 rule D in the fork, phase 1](2026-11-05-fr-entry-03fc6c2.md) | | pad entries inside Freerouting | [routing stages](../../docs/topics/routing/routing-stages.md) |
| [2026-11-05 rule D in the fork, phase 2](2026-11-05-fr-entry-phase2-167451c.md) | | tails planned before the search | [routing stages](../../docs/topics/routing/routing-stages.md) |
| [2026-11-08 notches](2026-11-08-finish-notches.md) | | acute junctions in finish outputs | [routing stages](../../docs/topics/routing/routing-stages.md) |
| [2026-11-08 overhang](2026-11-08-finish-overhang.md) | | copper past the land, by land kind | [routing stages](../../docs/topics/routing/routing-stages.md) |
| [2026-11-11 route-finish-ab](2026-11-11-route-finish-ab.md) | spec 10, score 12 | redesign as default: failed on completion | [routing stages](../../docs/topics/routing/routing-stages.md) |
| [2026-11-13 confirm-default-ab](2026-11-13-confirm-default-ab.md) | | finish in the time left: completion kept, adopted | [routing stages](../../docs/topics/routing/routing-stages.md) |
| [2026-11-13 power copper at THT pads](2026-11-13-power-copper-tht.md) | | necks at through-hole pads | [power copper](../../docs/research/routing/haslam-power-copper.md) |
