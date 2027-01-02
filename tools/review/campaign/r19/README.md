<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R19 · What does deterministic copper add to an author's placement?

[Enrollment](ENROLLMENT.md) · [Author runs](runner.md) · [Copper](COPPER.md) · [Using the skill](../../../../plugins/haslam/skills/review-pcb/references/families.md)

## Reusable changes

1. Pass a trusted label-to-path map to --families with --assist and
   --stage. Each input gets a separate child directory using the single
   design assist code. IDs are never treated as paths. Inputs are hashed
   before and after staging. Failure on one route does not erase another.
2. Preserve the draft, designer edit, older deterministic proposal and
   newer proposal. Bind physical duplicates to one representative. For
   the experiment, give each eligible parent two registered edits with
   the same frozen generator. The general tool also offers other variants.
3. Link each child to its actual routed parent. Compare edits to that
   parent, and placement changes to the shared draft. Compare equal edit
   roles and flag placement reversals only when disjoint matched intervals
   change order. This tests the placement prediction before using it for
   a new move. There is no learned model or transfer of scores between boards.
4. Keep the entire original hold. If magnetic comparison alone fails on
   refinement, localize it and schedule nonmagnetic checks. Keep paired
   and electric measurement order separate. A held inspection is diagnostic.
   Later versions can rerun unaffected families on fresh common grids and
   make a separate loss-only comparison on two pitches with geometric
   overlay perturbations. These diagnostics do not remove a global hold.
5. Exercise a native multilayer input and higher-current switching and
   analog loads. Audit actual layer use. Additionally use the sensor
   stack on fixed routing from Dimmer and Bridge and generate internal
   ground and supply planes on copies. All original controls remain intact.

## Evidence boundaries

The author path uses the same model and native router for each start.
The model proposes poses. Literal means the host accepts the poses without
the assisted fitting step. No human drawing or referee data reach the
designer. Neither the software nor the user hand-edited a benchmark layout.
All rankings are conditional on the registered imposed currents, sources
and thermal assumptions. Temperature rise, electrostatic charge and loop
parameters are simulations and proxies. They do not demonstrate operation
at a rated current, regulatory compliance, radiated emissions, victim
waveforms or long-term reliability.

The frozen R18 queue (0.16.3) uses fit, hybrid and capacity2 plus edits
on the two revisions. R19 (0.17.0) adds fit edits, the literal author retry
and its edits. Each software menu shares the same archived parent and
child files wherever available. The gallery's narrower R18 opportunity
column uses fit and the capacity2 family as in R18. The full R19
opportunity set is larger by construction. Use copper-matched.csv for
equal roles. Avoid interpreting its best per-axis envelope as one
available PCB. The actual local queue is scored separately from that
retrospective opportunity.

Hash-pinned local decision wrappers are select19.py and control19.py.
Registration and native checks determine the candidates. The wrappers
do not import the numerical referee. Bind all decisions before scoring
with results19.py. Score unavailable fit as no shared draft even where
the raw scheduler message groups that case with too few distinct choices.
Run resources19.py for CPU, elapsed and peak per-process RSS accounting.
Times include load from concurrent independent workers. They are not
serial speed benchmarks. Evidence keys use the original arm and board IDs.

## Post-observation diagnostics

* 0.17.1 retries failed placement searches with separate envelopes for
  disjoint physical islands. It preserves courtyards, lands, drill and
  clearance rechecks. In particular, gaps between through-hole pin rows
  need not be occupied on the opposite face. Both failed Dimmer fits
  were rerun from the same poses, then separately revised and regraded.
* 0.17.2 rechecks unaffected families after layout-specific holds, with
  a fresh comparison rather than simply removing bad columns. Losing
  the draft or retaining fewer than two choices blocks the follow-up.
  Both sensor follow-ups still had unresolved charge sign. Bridge 29021
  recovered a separate screen after setting aside one held edit. The
  other Bridge seed remained held. No original hold was lifted.
* 0.17.3 adds a dedicated DC-only diagnostic, scored with dc19.py.
  Rerun solve in the installed wheel environment on the saved
  portfolios, then audit against the independent copper CSVs. Possible
  short, stale fill, topology, numerical or identity failures must be
  checked independently. Keep held global comparisons and the partial
  results distinct. See the skill instructions for the offline command.
* stack19.py and stack_results19.py are a separate intervention. Freeze
  the extra project inputs with the R12 reference code. Use the R14
  automatic nomination, heat and evidence protocol on each board in
  isolation. Hold outer traces, footprint poses and vias fixed and validate
  equality after native reserialization. Compare an unaided blank route
  with a fitted route per seed (second blank attempt and recovered fit
  for Dimmer). The inner planes use solid contacts. The stack assumption
  changes as well. Do not attribute every difference to routing or count
  these as additional unseen originals.

## Release verification

The packaged review-pcb 0.17.3 zip SHA-256 is
`49666eb8494c50bfcd561deb0399ac1a52e3996b38e1d657562d027a48ebccf0`.
The matching wheel SHA-256 is
`e41e5e70f340e168388e292bc1d7a077fec3657e00d9961788e2e626a19b494c`.
1,080 tests plus 13 subtests passed. A standalone skill replay of PFET
29021 preserved the hold, withheld magnetic axes and reproduced the
wheel's DC bands to within 5.0e-18 W. Solver commands require NumPy,
SciPy and Shapely. The saved-report handoff ran with site packages
disabled. Native CAD and full reference grading are separate tools.
