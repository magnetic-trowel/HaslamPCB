<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Hybrid layout experiment

## Decision

Where does an offline skill help the same model most on a different PCB?
Keep clean routing yield separate from physical quality. Losing a filled
return, consuming more power to save a drill, or trading lower magnetic
coupling for more capacitive pickup must be visible. There is no scalar
winner score. The unit of generalization is a circuit, with multiple
starts per circuit. Report each complexity stratum and every failure.

### Prior evidence and hypotheses

* R11 (`2ab0e771`) fits literal poses, constructs alternatives and
  nominates from actual routes. In the earlier 14-start comparison,
  10 versus 7 unaided starts passed strict checks. Only five pairs had
  common complete field evidence. Of those, three traded objectives,
  one was the same board and one overlapped numerically. No demonstrated
  decrease and two increases in copper loss. Reproduce the old locks
  before interpreting. Do not count these boards as unseen.
* The other branch (`skill/layout-kit` at `9ebf6f00`, shared R9
  ancestor `df51c352`) translates intent into complete designs using
  KiCad and a custom router. Design votes on three tasks favored the
  other approach in all 12 comparisons. Its later, fresh-review workflow
  won 21 of 24 overall votes, but only 9 to 8 with 7 ties electrically.
  Those are preferences on different trials, not independent field results.
* Test what transfers. The designer knows which pin a part serves, which
  interfaces cannot move, and which measurements matter. The program can
  check pin parity, angle, package clearance, fanout, return and feeder
  geometry many more times. Test the same drawing, with and without that
  division of labor. Give a second editor measured evidence on an
  already routed copy. Compare to a plain fresh editor and to the
  deterministic operation alone. Preserve the parent.

## Enrollment and isolation

1. Develop using earlier boards only. Freeze code, model prompts, prior
   circuit fingerprints, inputs, seeds, budgets, comparators and selection
   policy before opening test results. Keep later diagnosis separate.
   Never tune against a held-out result and count a rerun as new evidence.
2. Source permissively licensed, commit-pinned public KiCad projects.
   Verify layout bytes, rule sidecars and schematic terminal partition.
   Exclude previous starts, exact pin-group matches and topology collisions
   with the historical index. Check original open and error counts, fixed
   mechanical holds, and suitability for a neutral reset. Never borrow the
   human positions of free parts, track paths, pours or field results.
   An unseen circuit here means new to the campaign and its screening
   record. Foundation model pretraining is unknown.
3. Include compact and dense designs. Group by number of free components,
   publish total footprints, net counts, layer counts and exact free counts
   so boundaries can be inspected. Do not restrict the sample to converters
   or to shapes the assistance handles well. Assign the loads and thermal
   assumptions from circuit terminals, prior to seeing new layouts.
4. Supply the same outline, fixed mechanical interfaces, PCB stack, actual
   rules, package side and local pad geometry, keepouts, electrical roles
   and operating probes to both methods. Hide project identity and human
   layout. Use real isolated Astra 6.3 sessions, no tools or previous
   conversations. The same first model response belongs to every arm.
   A model job is one fresh sample. A seed controls the router and search,
   not service randomness. Never resample a malformed drawing.

## What to count

* **Blank start.** Literal Astra with ordinary native feedback, R11
  projection and competition, and a combined design. Keep an automatic
  construction and remove the model or measurement where possible.
  Record both trial outcomes, even for unused or failed slots. Use
  identical native routing opportunity. Share identical work only by
  matching the physical inputs and native parameters. Charge the full
  cost to each arm. A selected route and a hindsight best-of-menu result
  are different statistics.
* **Shared draft.** Choose by a fixed order among routed drafts before
  inspecting solver scores. Hold the original and use the same draft and
  sidecars across a model-only revision, a deterministic revision,
  a combination, and a measured second review. Charge parent generation
  separately. Count parent holds, unchanged proposals, infeasible edits,
  disabled facilities and missing evidence. Parent retention is not a win.
* Freeze nominations and artifact digests before independent assessment.
  Require same parts, nets, poses where fixed, and rule files. Count
  route failure, physical infeasibility, saved opens, saved native DRC
  errors, refill changes, refill opens/errors and unresolved geometry
  separately. Keep an as-submitted human reference independent of changes
  due to a different refill. Never score a broken board as efficient.
* Compare full-solver intervals on like-for-like inputs. Show separate
  copper and via dissipation, voltage/reference shift, current concentration,
  sensitive loops, flux, susceptibility, capacitive and fringe-field
  proxies where supported, thermal and copper-usage results. Distinguish
  geometric indicators, electrical stress probes, and measurements of a
  real product. Use overlap or missing evidence when appropriate. Do not
  call an absent effect zero or a surrogate an EMI compliance result.
* Record gross, cached and generated tokens, request time, workflow time,
  local peak memory, verification work, failures and unavailable telemetry.
  Distinguish aggregate worker time from elapsed wall time. No historical
  labor cost is available for the human designs. Preserve raw evidence
  locally with digests in the public record.
