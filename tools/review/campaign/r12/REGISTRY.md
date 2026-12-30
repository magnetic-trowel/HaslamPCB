<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Prospective sample and work limits

Before the first blind drawing, 30 December 2026 UTC, local benchmark clock.

* R11 development, role extraction, choice review and copper tuning are
  separate from the following twenty circuits. The R12 pilot set uses the
  anonymized public input declarations in [terminals.json](terminals.json).
  The source key is the unique prefix of the SHA-256 of the native copper.
  The additional [field probes](sources.json) identify driven, observed and
  reference nets. They are not slew rate or insulation declarations.
* Two authoring starts per circuit and the same two routing seeds, 31847
  and 50627. Six small layouts with 6–14 movable parts, six intermediate
  with 18–25, eight larger with 28–88. Publish exact counts. Include
  preserves for non-obvious mechanical interfaces, such as Hall and optical
  positions. Scope is mechanical and electrical layout under the test
  assumptions, excluding antenna performance and firmware.
* Check all declared terminal groups for uniqueness against 108 prior
  records. Keep the two starts dependent in any confidence calculation.
  Use the entire 20-circuit sample. The initial declaration check found
  one return contact at exactly zero net current where two flows cancel.
  Rebuild every probe with [sources12.py](sources12.py), dropping exact
  zeros from injections only. An earlier neutral exporter could not label
  repeated padless artwork. Use the R11 geometry exporter for all arms.
  Neither issue required a model call or a change to the circuit.
* Frozen digests, SHA-256, before any test replies
    * Terminal probes `f598ad5a128ba7042390b721040738ffd7fc20bb01f83ba497f35fef9b8503f3`
    * Electrical sources `a40668ac74db97eb68455843cefda1f5236acb73f8cea5d8806fdb5d5bab5f2c`
    * Case pins and input files `2d3fb4b8eb7381ec71b836308ea3cc53a693950f68f343ca4d3b22cf2c967248`
    * Common first questions `642981db80f6586dfe8401249c7237b98c9062b3450973847200687111751b03`
    * Independent registration, per-board grid plan `3a9f0027ccf6b37e62eaffaf8ede919e55cf264694d20df8f9561f729d233c25`
* **Blind runs.** Use the existing isolated single-turn sessions driver
  with Astra 6.3 and no tools. Seal response receipts. No inspection of
  model placements, routes or field outcomes on the enrolled designs
  during policy development. One shared design-intent call per circuit is
  charged to the assistance. Separate model attempts for native-only and
  measured feedback, each carrying the same brief and one preceding trial.
  Charge nomination calls as additional expense.
* **Blank trials.** Two routing opportunities per policy, 210 seconds of
  native solver budget per opportunity, two passes and no extra finish,
  0.50 mm review pitch, same host, stack and rules. This matches search
  opportunities, not elapsed time. Timeouts, unsatisfied edits, repeated
  poses and malformed replies consume a slot. No substitution across arms.
  R11 and hybrid share a projected first trial and the second measured
  model proposal. Literal controls get a native retry. Deterministic
  construction uses no LLM drawings or inferred model priorities.
  Include a seat-only geometry ablation on the first drawing when available.
  Always keep the initial design available for comparison. Model-only
  selection sees no solver grades. Assisted nominations use reports on
  actual routes. An unresolved electrical comparison does not erase native
  success. Track withheld nominations and the menu separately.
* **Shared drafts.** Per circuit use the first saved, native-clean routed
  parent in seed order, then literal first, fitted first, literal retry,
  R11 second, hybrid second, automatic first and automatic second. Use the
  same project and parent bytes for every arm. No inspection of physics
  to choose parents. Retain failed gates. If none qualify, record the hole.
  This is a conditional test of editing, not additional unseen circuits.
* **Referee.** Native gates and primary field supports are locked before
  model results. Use both .30 and .20 mm nominal grids with identical
  outline registration per board. Report any topology-only fallback
  separately. Different objectives or numerical overlap are not victories
  by a tie-breaker. Human-as-saved comparisons remain separate when
  refill changes the input.

## Implementation lock

At 07:54 UTC before selection or viewing any holdout outcomes, the
R12 placement and editing engine was sealed. The wheel SHA-256 is
`7030f94c5623ba372f2926234d69ecab1f219fc61da5012d9e00831007da624b`.
The wheel and benchmark source list digest is
`0a3b94014e9b4bd819bd5b1106fa6293f4d41b3d20e08db0b6890eec54ca4447`.
The anonymized intent receipt digest is
`880826774b8d45dccfdae63b4d16c5eac37e0d2220158c8b34a7a17d53fb9696`.
Use the same response and pose rules even when a new feature or
presentation change is made later. Freeze late editor and referee
implementations individually before feeding them the held-out drafts.

The R11 comparison uses the prior release for layout and nomination
with the same stated priorities as R12. The unaided model receives
native diagnostics. The assisted model sees feedback about its first
fitted pose. If two valid literal drawings survive, unaided selection
is by a separate native-only model call. An additional reranking arm
holds those drawings constant and changes only who chooses. Thus the
blank comparison measures authoring and selection **with a common route
backend**. It cannot establish an advantage over freehand trace drawing.
