# Differential-pair routing algorithms and tool support

Scope: diff-pair routing algorithms and how open/commercial tools handle pairs. Not here: pair escape in BGAs -> [BGA survey § 4](bga-routing-survey.md#4-diff-pairs-between-package-buses-variable-rules); PNS internals -> [PNS](kicad-pns-router.md).
Keys: differential pair, diff pair, DP, median point, centerline routing, gateway, DP_GATEWAY, FitGateways, DP protection, skew, TUNE_DIFF_PAIR_SKEW, Dubins heuristic, GridDiffPairNet, return vias, pair()

## Recurring patterns
Three: (1) median-point / centerline routing (one virtual wire between P/N merge points, then offset); (2) gateway enumeration for coupled entry/exit (KiCad PNS); (3) joint LP/ILP/SAT constraints (same layer, protection zones, length match). Open implementations: KiCad PNS DP placer (GPL), KRT pose-space centerline A* with Dubins heuristic (MIT), PcbRouter median points (BSD-3). Most autorouters (Altium Situs, Freerouting) expect pairs routed and locked by hand.

## Algorithms

[P-abs unless noted]
| Work | Method | Result |
|---|---|---|
| Fang, Ho, Chang ICCAD'08 | First chip-package-board co-design router with DPs; LP/ILP global routing with 95%/99% variable/constraint reduction "without loss of optimality"; any-angle detail | 100% routability, optimal global WL on 5 industry designs ([IEEE 4681623](https://ieeexplore.ieee.org/document/4681623/)) |
| Yan, Wu, Ma, Wong ICCAD'10 | Optimal single DP + two-stage multi-DP; negotiated-congestion DP routing ignoring length matching → [BGA survey § 4](bga-routing-survey.md#4-diff-pairs-between-package-buses-variable-rules) | — |
| **Li, Chen, Cai, Chen ASP-DAC'12** | Min-cost median points connecting two pins by shortest equal-length wires, then min-cost max-flow routes all pairs simultaneously | Large skew reductions ([IEEE 6164934](https://ieeexplore.ieee.org/document/6164934/)) |
| Electronics Letters 2019 | One-stage median points + paths | 100% length matching |
| J.-T. Yan Integration'15 | Length-constrained DP escape, two phases | — |
| **Wang, Wang, Dong ISPD'13** | Unified ILP for mixed single-ended + DP escape on staggered arrays: DP protection (no other signal near before P/N meet), length matching, non-crossing, resources, width, acute angles; slice-based pruning | ([slides](https://ispd.cc/ispd2026/slides/2013/5_wang.pdf) [P-slides]) |
| Bayless et al. ICCAD'16 | SAT escape with paired vias forced to the same layer | → [escape](escape-routing.md) |
| **Lin, Merrill, Wu, Holtz, Cheng ASP-DAC'21** | Full-board router for complicated constraints and DPs | 100% routability, 0 DRVs, while two SOTA routers failed some cases ([DOI](https://doi.org/10.1145/3394885.3431568)); likely PcbRouter lineage (inferred; full text not obtained) |
| Analog IC DP routing (ICICM'24) | Symmetry, EM, IR aware | Low transfer |

## Tool support

[P/P-code]
- KiCad PNS DP router: a `DP_GATEWAY` is "a pair of points (anchors) with certain orientation, spacing and (optionally) predefined entry paths"; gateways from pads, primitive pairs, cursor and via fitting; `FitGateways` enumerates every entry × target pair (diagonal and straight), scores by gateway priority, coupled ratio and aspect ratio, rejects non-obtuse entry angles, then walks/shoves the coupled pair; DP gap pickup ratio 2.5; `TUNE_DIFF_PAIR` and `TUNE_DIFF_PAIR_SKEW` modes ([pns_diff_pair.h](https://gitlab.com/kicad/code/kicad/-/blob/master/pcbnew/router/pns_diff_pair.h)).
- KRT: centerline in (x, y, θ) with a Dubins heuristic, then P/N offset; pairs ripped/restored as a unit; LVDS batch 28/28 in ~29 s (10–12 M iterations) ([doc](https://github.com/drandyhaas/KiCadRoutingTools/blob/main/docs/differential-pairs.md)).
- PcbRouter: `GridDiffPairNet` routed before signal nets each iteration; pins paired by nearest HPWL; median (merging) points added as pseudo through-hole pins ([GridDiffPairNet.cpp](https://raw.githubusercontent.com/The-OpenROAD-Project-Attic/PcbRouter/master/src/GridDiffPairNet.cpp)); median-point code reference.
- Freerouting: `DifferentialPair` record (coupled spacing, max skew) parsed, but no autoroute package references it; DeepPCB: Freerouting "doesn't natively route differential pairs as pairs" [V].
- Altium Situs: "Differential pairs nets must be manually routed and locked before using the autorouter" [P-doc].
- TopoR: arc-smoothed wires keep constant maximal gap, "important … for differential pairs" [V]. gEDA toporouter: paired-net awareness (`netlist->pair`) [P-code]. FanoutNet MCR: diff-pair term c3 in the A* cost [P]. DeepPCB routes diff pairs (vendor), excludes length matching/skew [V].

## Diff-pair pipeline for haslam

[I]
Status at HEAD (2026-12-25): pairs are re-laid as one object **after** routing, by the finish part `pairs` (`haslam.route.pair_relay`), which a caller names (`finish --parts pairs,...`, bridge option `finish_parts`); off by default until a routed A/B. Freerouting itself still routes a pair as two nets, with the diff-pair gap minimum as their track-track clearance in the DSN ([bridge](freerouting-constraint-bridge.md#constraint-coverage)). `taut` tightens a coupled section as one centreline (`haslam.route.taut`, `pairs="coupled"`). The width and gap a pair needs for its impedance: `haslam.physics.pair_geometry` ([stackup](../rules/stackup.md#pair-width-and-gap-from-the-stackup)). Hazards `pair_uncoupled` and `pair_skew` report what is left (`haslam.route.pairs`, measured by `haslam.bus.scorecard`).

How `pairs` works:
- Per detected pair (tiers `rule`, `interface`) with no locked copper: take both nets' copper out, lay the pair again in the room the board has left, keep it only where it dominates the old copper: opens, vias, difference of the legs' via counts, skew over the interface's limit (end to end over the pair's tree of ends) and length off the rule width no worse, and a smaller signal loop. Length off the width counts each piece times the relative step of its characteristic impedance.
- Width: each layer's rule width. Where it does not fit beside a pad, the leg necks down to the narrowest the rules allow, only in the cells that reach that pad without a break.
- Budget: the part needs the work of the board's own pairs (`pair_relay.need`: searches, and raster cells of each pair's window on every layer), starts only a pair that fits in what is left, and leaves the finish parts after it their needs.
- Signal loop: the sum over the pair's length of `s / sqrt(1 + (s / 2h)^2)`, s the legs' spacing, h the height over the nearest plane (two wires over a plane; saturates at 2h, where each leg returns in the plane under it). It replaces "share of length coupled", which counts a leg 0.1 mm too far the same as one on the other side of the board.
- Two ways to lay it: one leg searched along the other with each step priced by that loop width, in turn until the loop stops shrinking; or one search for the envelope 2w + g, then two mitred legs with side-by-side vias (and a side swap there when the pads need it). The first needs no room for the whole pair.
- Skew: triangles on the shorter leg, down to the interface's limit or the skew the pair had.
- Each pair is one journal entry, so finish's KiCad gate takes back both legs together if they add an error or an open. The pass can cost time but no completion.
- Not done: another net's track lying between the legs is not moved, so such a pair stays apart there. Width and gap come from the board's rules and net class, not from an impedance target.

Not taken:
- Route and lock pairs before bulk routing (Situs/DeepPCB practice): measured, opens x1.34 [1.16, 1.57], because locked pairs take the room of ground escapes ([dead ends 2611b § 5](../../research/dead-ends-2611b.md#5-differential-pairs-routed-first-pair-stage-before-the-bridge)).

Open ideas:
- BGAs with many pairs: median points + min-cost flow (Li 2012) for simultaneous DP escape; DP protection zones as constraints.
- KiCad's gateway DP placer from planner-chosen waypoints for the realization.
- Relation API: `pair(netP, netN, gap, max_uncoupled)`, `return_vias(pair|class)`, layer preference, via limits → [LLM routing evidence](llm-routing-evidence.md).

## Open questions

- No gridless DP router with published coupled-gap guarantees during area routing (as opposed to escape) found.

## Sources

- [routing_classics_supplement.md § Q5](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/routing_classics_supplement.md); [routing_algorithms.md § Q2, Q4](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/routing_algorithms.md)
