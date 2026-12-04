# Routability estimators for the haslam placer (dead end)

Scope: defensive publication of the routability estimators tried inside the haslam placer (all negative) and why. Not here: router-in-the-loop alternative -> [joint loop](../joint/haslam-joint-loop.md).
Keys: RUDY, Congestion, w_cong, pad gaps, net crossings, pour access, corridor overflow, cut capacity, channel term, w_chan, CHAN_W, pour fragmentation, pour.py, MST track estimate, probe-select, --probe-jitter, --probe-parallel, connector edge pull, free angles, --angles, anglepolish.py

**Status:** did not work (congestion, pour fragmentation, probe-select, edge pull); untested (free angles).
**First published:** 2026-10-22, commit [537d08f](https://github.com/magnetic-trowel/HaslamPCB/commit/537d08feff641d222ae645461b953c66ae414227) on branch `claude/vigilant-mayer-i91rrr` (channel term [11bb4e3](https://github.com/magnetic-trowel/HaslamPCB/commit/11bb4e3ebf3d07e0ce3e199582854d3872ab273f), pour fragmentation [07a2fdd](https://github.com/magnetic-trowel/HaslamPCB/commit/07a2fdd8c16d5981faa7d4be8ed0ca2d62072e5b), probe-select [f61812b](https://github.com/magnetic-trowel/HaslamPCB/commit/f61812b0f611b2c410873ddea637f53915898fd2)).

Status at HEAD (2026-12-03): the channel term is on by default behind two gates (`place_w_chan` 3, `place_chan_util_gate`, `place_chan_header_gate` in `haslam.route.constraints.DEFAULTS`; chan-ladder, 96 boards: opens −13.6 % [−17.7, −9.4]; [placement routability](placement-routability-2611.md)); `CHAN_W` no longer exists. RUDY stays off (`place_w_cong` 0). `place/pour.py` and its test are removed. `--probe-select`, `--probe-parallel`, `--probe-jitter` and `--angles` remain in `haslam/src/haslam/cli.py`.

Our placements route worse than the human ones on dense boards (split C, 2026-10-24: 30/78 clean vs 43/78, [haslam-staged](../joint/haslam-staged.md); `s2-merit213`, same router: more opens than the human placement on 47 boards, fewer on 10, [audit-2611b](../audit-2611b.md#corrected-beliefs)). We tried to predict and prevent that inside the placer with routability estimators: RUDY and its variants, channel halos, cut capacity, corridors, pour fragmentation, and finally by routing several candidate placements briefly and keeping the best. None of them separates the placements that fail from the ones that route. Grouped here so others can skip them or start from what we measured.

## Idea and how it works

**RUDY congestion** (`place/cost.py`, `Congestion`). On a coarse bin grid each net spreads w + h of its pin bounding box uniformly over the box. The x and y weights are separable, so a net's demand is an outer product and moves are incremental. Pins add escape demand; pads with clearance halos remove supply. Supply per bin = layers x bin area / track pitch x (1 - beta * blocked). Cost = mean over bins of max(0, u - 0.5)^2 with u = demand / supply. RUDY stays in the annealer cost (`w_cong`) and is the base for the joint loop's congestion history ([haslam-joint-loop](../joint/haslam-joint-loop.md)). Its weight in the placer (`place_w_cong`, 30) has never been ablated. It went from 0.3 to 30 in [613e5ba](https://github.com/magnetic-trowel/HaslamPCB/commit/613e5ba51864a173efbc99e2ad8a415832160e13) together with the escape-demand rewrite of the cost, without a recorded sweep. The only evidence for it is across boards: in `cost.py`'s calibration it scores a peak AUC of 0.84 on 55 split-A placements and Spearman +0.42 over 75 human boards, and plain signal HPWL per layer-area does as well (+0.61). Within one board, which is how the annealer uses it, it showed no signal (Results). Outside sources split the same way: kicad-tools found RUDY at chance (0.46-0.57 pairwise), while circuit-skills found a congestion maximum at 0.72 pairwise over 64 boards ([learning_from_layout_data](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/learning_from_layout_data.md)). On 13 merit boards with 25-141 footprints (the P6 sample in [haslam-exact-legality](haslam-exact-legality.md)), the unweighted overflow was 0 at the seed on 9 and at most 0.004 on the rest, so x30 it stays below 0.13 against a wirelength term of 0.4-1.0. Off dense boards the term barely steers. The A/B placement-decide-staged (haslam staged, 213 merit boards, k = 2, 2026-11-07) found no difference: cp1 0.305 / 0.310 / 0.305 for weights 0 / 10 / 30, and completion 0.941 / 0.943 / 0.942. Each paired difference is 1–2 boards, inside the A/A noise of ±2 pp. The weight is now 0 (off) by default.

**Variants studied:** pad gaps, net crossings, pour access, corridor overflow, cut capacity (demand across a cut line vs tracks that fit through it), and a **channel term** `w_chan`: soft halos around pads so a track fits between neighbouring parts' pads.

**Pour fragmentation** (`place/pour.py`; test-only, removed from haslam 2026-11, [last version](https://github.com/magnetic-trowel/HaslamPCB/blob/ca98570e/haslam/src/haslam/place/pour.py)). Per (net, layer): fill region = union of the net's zones inside the edge clearance, minus higher-priority zones of other nets, keepouts and other-net copper grown by clearance, then opened by the zone's minimum width. Pieces across layers are joined by the net's through-hole pads and vias. Count the components that hold the net's pads, plus pads on poured layers that touch no piece: the connections the router must add. A variant adds a minimum-spanning-tree track estimate as obstacles.

**Probe-select** (`--probe-select N`). Place with seeds seed .. seed+N-1 (`--probe-jitter F` moves later candidates' seed stage by F x board span; `--probe-parallel P` runs P at once), route each briefly with the [haslam bridge](../routing/haslam-freerouting-bridge.md) and [last mile](../routing/haslam-last-mile.md), and keep the fewest open connections among candidates within 10% of the best physics.

**Connector edge pull.** A soft term pulling connectors and mounting parts to the board edge, calibrated on human edge rates.

**Free angles** (`--angles STEP`). Parts may take any multiple of STEP degrees in the annealer (heatsink-mount packages keep right angles; CP-SAT stays on right angles). `tools/research/place/anglepolish.py` is a paired test: both arms start from the same finished legal placement and get the same number of low-temperature moves (geometric T0 * hot -> T0 * 1e-4, final legality weight, same seed).

## What we tried

Estimators were measured on three dense sensor boards (paw3395, badjeff-pmw3610, siderakb-pmw3610), our placements against the human ones, each routed with 3 router seeds, and checked against human boards that route (an estimator that flags routable human boards is wrong).

## Results

Study measurements (no results file); small n (1-3 boards, 3 router seeds).

| estimator | result |
|---|---|
| RUDY (several variants), pad gaps, net crossings, pour access | none separates failing from routing placements |
| corridor overflow | flags 42 of 109 human boards that route |
| cut capacity | failed human validation (human boards above capacity route); not built |
| channel term `w_chan`, paw3395 (unconnected, 3 router seeds) | 11/10/10 -> 9/9/2 at weight 1 -> 2/5/3 at weight 3; not validated on human boards; off (`CHAN_W = 0`) |
| pour fragmentation, pads only | human baseline 334/412 pours need nothing; every paw3395 and siderakb placement (ours and human) is one piece: islands appear only once tracks exist |
| pour fragmentation + MST tracks | human 54/76 small two-layer pours need nothing; the most split paw3395 placement (w_chan 3, 6 pads stranded) routes among the best, while two unsplit placements route at 3.7 and 6.7 unconnected; on siderakb the estimate points the wrong way; the routed human paw3395 is as fragmented as ours |
| probe-select, paw3395 (mean unconnected, 900 s finals) | probe 3: 4.7; w_chan 3 + probe 3: 11.0; + jitter 0.15: 7.7; probe 5 + jitter: 3.7; vs w_chan 3 alone 3.3, human 0 |
| edge pull (human edge rates) | USB, barrel, audio 100%; headers 69%; mounting holes 84%; term dropped (rates not reproducible: re-measured on 11,668 boards in [haslam-fixed-interface](haslam-fixed-interface.md): USB 93%, barrel 80%, audio 61% within 2 mm) |
| free angles | no recorded paired result |

## Verdict

Did not work. Reasons:
- On PCBs, RUDY-style demand ranks routability near chance. Our reading (not tested separately): failures come from local escape geometry (caps in the strip between sensor pins and the board edge, a locked sensor taking half the board) that box-spread demand does not see.
- Fragmentation of pours only shows once tracks exist, so a pre-route estimate has nothing to count.
- A 90-140 s probe route reports 7-20 open connections and its ranking does not carry over to a 900 s route; each candidate gets only 46-76 s of placement; the physics slack excluded the best-probing candidate; and jitter barely diversifies candidates because the CP-SAT floorplan pulls seeds back together.
- Edge pull became moot when the mechanical interface was fixed ([haslam-fixed-interface](haslam-fixed-interface.md)), but only on `*-fixed` tasks. In plain `place` mode haslam left half its USB jacks inside the board, so panel connectors are now pinned to the edge after the seed ([haslam-fixed-interface](haslam-fixed-interface.md#edge-connectors-in-plain-place-mode-2026-11)).

What replaced them: let the router judge. The [joint loop](../joint/haslam-joint-loop.md) feeds KiCad's unrouted report back into the placer as congestion history and local windows. Free angles remain an untested idea: run `anglepolish.py` before relying on `--angles`.

## Code

- `haslam/src/haslam/place/cost.py` (RUDY), `engine.py`, `pipeline.py` (`CHAN_W`), `pour.py` (diagnostic; test `haslam/tests/test_place_pour.py`), `haslam/src/haslam/cli.py` (`--probe-select`, `--probe-parallel`, `--probe-jitter`, `--angles`).
- `tools/research/place/anglepolish.py`.
- First appearances: RUDY [537d08f](https://github.com/magnetic-trowel/HaslamPCB/commit/537d08feff641d222ae645461b953c66ae414227) (calibration [bde4bc4](https://github.com/magnetic-trowel/HaslamPCB/commit/bde4bc4ac8f15c6dfe21aee47d4b14a868c0d9da)); `CHAN_W` [11bb4e3](https://github.com/magnetic-trowel/HaslamPCB/commit/11bb4e3ebf3d07e0ce3e199582854d3872ab273f); pour [07a2fdd](https://github.com/magnetic-trowel/HaslamPCB/commit/07a2fdd8c16d5981faa7d4be8ed0ca2d62072e5b); probe-select [f61812b](https://github.com/magnetic-trowel/HaslamPCB/commit/f61812b0f611b2c410873ddea637f53915898fd2), jitter [68a05f2](https://github.com/magnetic-trowel/HaslamPCB/commit/68a05f271ac27d6c1d2810a750a7b19a3bbf9540); `--angles` [6a32272](https://github.com/magnetic-trowel/HaslamPCB/commit/6a322723ca7e85f6136de3655071a9c132c2b163), anglepolish [e171267](https://github.com/magnetic-trowel/HaslamPCB/commit/e171267e73ad11b230df15ac32a9ef9e2e832be0).

## Related

[haslam-placer](haslam-placer.md), [haslam-staged](../joint/haslam-staged.md), [haslam-joint-loop](../joint/haslam-joint-loop.md), [placement algorithm families](../../topics/placement/algorithm-families.md).
