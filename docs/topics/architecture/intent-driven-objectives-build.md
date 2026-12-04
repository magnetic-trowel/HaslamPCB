<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Intent-driven objectives: router changes, build order and acceptance tests

Scope: how haslam builds intent-driven objectives: router changes, build order and acceptance tests. Not here: the catalogue, the intent document, the tiered objective and the status -> [intent-driven-objectives](intent-driven-objectives.md).
Keys: intent router, W × Z prices, incremental re-route, `buys`, band-selective weights, lexicographic hard tier, copper policy, intent build order

**Results**
- Intent changes only the weights W of the router's W × Z prices; field solves are reused, so a new intent generation re-routes only nets whose price moved.
- Built: the intent package, observations with references, the tiered objective and the router's copper policy with its lexicographic hard tier; not built: `buys`, band-selective weights, incremental re-route, the server surface.

Tags: [M] measured here, [I] our inference.

## How the router consumes intent

`pnr.PhysRouter` already separates the field solve (`solve_fields`, cached by `_sig`) from the weights (`_weights`). The prices are W × Z ([physics-driven-design](physics-driven-design.md) §2). Intent changes only W:

| Requirement | With intent (before: `phi_prime(u)` capped at 5, harm/Ω widths) |
|---|---|
| any term | ∂C/∂x_t = `rate_t` (cost) or `rate_t·[x_t > max_t]` (limit); hard terms: [objective](intent-driven-objectives.md#objective-formulation) |
| supply noise past half its rail | priced at the evaluator's cap (`haslam.excite.observe.implausible`, `cap_V`): values clipped, no slope above it; a hard term on it gives `noise_prediction_capped` (warn, "unverified"), never `hard_term_violated` |
| loss, drop | closed-form widths in mW_eq/Ω (`haslam.intent.route`); `knobs.route.width.*` clamp the ladder |
| heating | IPC-2221 floor from the intent's limit, or none if heating is a cost |
| band coupling | spectral weights only from harmonics inside each term's band, times the rate |
| cable CM | declared cables only |
| thermal to heatsink | new knob `route.via_array[region]`, priced by ∂θ/∂via (`haslam.em.thermal`) |
| return continuity, decap priority | `_cut_costs` and the placer, weighted by the terms' rates |

Before intent: `phi_prime(u)` per (observer, aggressor) pair capped at `PHI_SLOPE_CAP` = 5; `_dc_per_ohm` (harm/Ω) → `_dc_width` ladder; an IPC-2221 floor at `dcp.dT_max`; one 10 MHz band, or `--spectral` weights from all harmonics; cable CM unpriced (`UNPRICED = ("cm",)`).

**Incremental follow:** a new generation recomputes `_weights` without new solves and re-routes nets whose price moved over 20 %, largest change first; `_route_verified` still guards each candidate.

## Code changes, in order

**Built** (`haslam/src/haslam/intent/`, `python -m haslam.intent catalog|status|compare|relations|priors`, `haslam.em.pnr --intent`; measured in [field-solver-routing-and-intent](../../research/physics/field-solver-routing-and-intent.md)): schema, units, specificity, `neutral/1` and `legacy/u`, errors as fixes; observations with references instead of u; tiers, per-term corners and contribution rows; the router's closed-form copper policy, intent-scoped pair prices and lexicographic hard tier. **Not built:** derived-observable AST, `buys` in the status, band-selective spectral weights, knob-driven incremental re-route, the `route.via_array` knob, the MCP surface ([mcp-tool-surface-spec](../kicad/mcp-tool-surface-spec.md)).

**Built since** (HEAD 2026-12-03): the board's own intent file `<stem>.haslam_intent.json` and its `facts` applied to the brief (`haslam.intent.facts`); sections (`haslam.intent.sections`); placement relations (`haslam.intent.relations`, compiled by `haslam.place.relations` for `haslam place --intent`, [llm-relations](../placement/llm-relations.md)); terms and knobs read by design stages (`haslam.intent.uses`: `pickup.peak` → placer victim budget, `heat.track` and `drop.rail` → critical router, `route.width.min_mm`/`max_mm`); the physics advisor (`haslam.intent.advise`: priced what-if circuit edits in `status`, first order or solved) and its file-based session (`python -m haslam.intent.session open|show|solve|decide|answer|verify`).

**Acceptance tests:**
- **Ranking flips with intent:** the boost board's human and 0.2 mm router layouts under intent A (plastic case, no cables, loss cost) and B (1.5 m unshielded cables on J1, J2 with a CISPR 32 B rate). A must prefer the human layout; B may prefer the router's; both name the dominant term.
- **No intent → `neutral/1`;** copper loss decides.
- **Traceability:** rows sum to the objective; each cites a term id. **Incremental:** one rate change re-routes only nets whose price moved.
- **`score.py` and cp1/cpk untouched;** this is haslam's internal objective.

## Conflicts and open questions

See [intent-driven-objectives § Conflicts and open questions](intent-driven-objectives.md#open-questions).

## Sources

- In-repo: `haslam/src/haslam/em/pnr.py` (`PhysRouter`, `solve_fields`, `_weights`, `_dc_per_ohm`, `_dc_width`, `_cut_costs`, `_route_verified`, `PHI_SLOPE_CAP`, `UNPRICED`), `haslam/src/haslam/intent/route.py`, `haslam/src/haslam/excite/`.

See also: [intent-driven-objectives](intent-driven-objectives.md), [physics-driven-design](physics-driven-design.md), [mcp-tool-surface-spec](../kicad/mcp-tool-surface-spec.md).
