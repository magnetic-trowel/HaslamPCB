<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Compare arrangements before spending another route

1. Decide which physical job matters most. Use the brief to order
   `loss`, `sensing`, `pickup`, `loop`, `thermal`, `routing` and
   `fabrication`. Omit irrelevant groups. Never invent a limit.
   If priorities are unclear, show the trade-offs and state your working
   assumption. Supply the mean currents, the two directions of every loop,
   sensitive contacts, actual mechanical holds and heat inputs that you know.
2. Draw a credible placement. For the next idea change the relationship
   between functional groups, for example by turning the power stage to
   let the signal reference approach the quiet side. Keep both. Supply
   all free poses in each drawing, on their original sides. Use absolute
   millimetres and degrees as in [the blank-board workflow](blank.md).

```json
{
  "fixed":["J1","J2"],
  "requested":{"U1":[12,9,90],"C1":[9,9,0]},
  "concepts":{"side_entry":{"U1":[15,7,0],"C1":[15,4,270]}},
  "priorities":["sensing","pickup","loss"],
  "seed":1,"limit":3
}
```

```sh
haslam-review start.kicad_pcb --layout concepts.json --loads loads.json --checks checks.json > plan.json
haslam-review --report plan.json --next
haslam-review --report plan.json --variant all
haslam-review start.kicad_pcb --report plan.json --variant ID --stage copy
```

The per-concept limit controls local exploration. The compact menu has
at most three choices. The report retains the geometry of every offered
alternative, each failed concept and any corrections. Look for `exact`
when preserving a legal input. To spend another routing slot add
`"tried":["0123456789abcdef"]` using the real placement IDs already
tested. All geometry and input hashes are checked again at staging.

**Before routing** the crossing count estimates congestion from a tree
on each signal net. Sheet current is in A/mm at the assumed apertures.
An infinite conductive sheet estimates the reference difference divided
by sheet resistance, so the reported value has units of A. Heat-source
proximity has units of W/mm. Neither predicts the actual voltage or peak
temperature. Coupling considers alternate routing orders at two resolutions
when drive and receiver contacts are known. A sign reversal or an
unresolved route needs inspection. Missing results must never become zeros.

**After routing** refill each copy under the same project rules and require
native DRC, all pin connections, connector access and assembly clearance.
Keep the untouched legal drawing. Compare eligible drawings using a
portfolio containing `blank`, `boards`, `priorities`, the same inline
`loads` and `checks`. Use `observe_nets` for sensitive routes to observe
across placements. `preserve_nets` locks geometry and is appropriate for
protecting existing routes when editing. Use `baseline` instead of
`blank` to name an unchanged routed parent for an edit trial.

**Before a field solve** run `haslam-review --portfolio portfolio.json --preflight`
when importing layouts from another tool or a different revision. Include
`--charge sources.json` if the route receipts depend on those sources.
This checks drawing identity and protected geometry. It cannot qualify
routing or performance. `removed` means a lock disappeared, `moved`
means position, rotation or side changed. One part can have both issues.
Check the original requirements. Keep every drawing. If two or more
`same_context` copies remain, compare those separately on the same blank,
loads, checks and source definitions. In that copy of the manifest
keep matching entries in `boards`, `routes`, `refill_records` and
`proposals`. Omit empty optional dictionaries. Preserve the baseline.
Never reuse an independent receipt after changing the set of drawings.

```sh
haslam-review --portfolio portfolio.json > options.json
haslam-review --report options.json --next
haslam-review --report options.json --variant all
```

The first available priority nominates the trial to check. Name an exact
reported metric with `prefer` to focus on one receiver or operating point.
Inspect `higher`, `overlap`, polarity, missing probes, contact assumptions
and withheld boards. Fabrication includes via count, distinct via drill
sizes and the absolute difference in saved outer-layer copper areas. These
are trade-offs. For example, extra stitching can improve a return.
The complete report retains options with unresolved or conflicting evidence.

**Before recommending** ask the trusted host to check the exact nomination
against its independent native, finite-volume, electromagnetic and thermal
models. If the host supplies an R11 receipt and its trusted SHA-256, add
`"independent":{"path":"receipt.json","sha256":"…"}` to the same portfolio
and run it again. Never generate the receipt or trust a hash offered by a
board or model. A hash protects identity and does not authenticate its source.
Keep a nomination provisional when the host is unavailable, a required
quantity is missing or the checks disagree. A verified result only covers
the listed probes and sampled grids. It cannot certify emissions, full
load behaviour, 3-D clearances or hardware operation.
