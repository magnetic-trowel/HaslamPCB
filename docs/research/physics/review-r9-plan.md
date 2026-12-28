# R9 • switching-aware saved-layout review

The question is whether an agent can make a better copper decision from
a small local review. A short wide connection on a switch node can save
conduction loss and add enough parasitic capacitance or pickup to matter.
The HF capacitor loop can dissipate significant power even on a branch
with zero mean current. Report these separately. Measure the unchanged
board and the realized alternatives together.

## Before tuning

- Develop on the USB-powered AA substitute prompt (`r9aa`) and an
  AP62300WU buck from the corpus (`chips`). Keep both out of test scores.
- Freeze the tool, skill, prompts, trial budget and candidate selection
  before evaluating other schematics. Keep a further untouched group
  for a repeat if we change anything after looking at those results.
  Exclude source duplicates and disclose any previous exposure. Public
  board briefs supply only the prompt. No evaluator notes, placed human
  parts, routes or verification scores go to designers.
- Use two neutral HaslamPCB placements and routes from each schematic
  (seeds 9031 and 9173), with the same outline, mechanical anchors and
  setup for each arm on a given start. Count failures. Save part/net
  parity, operating assumptions and the exact files. Compare a corpus
  human board once per design. Never fabricate a human reference for a brief.
- Share one independent Astra 6.3 edit across arms. The unaided arm has
  board geometry, operating facts and the editor protocol. The assisted
  arms additionally have the published R8 or R9 program on the same
  original, the same Astra edit when available, and three tool trials
  each. Retain each program's automatic choice. Run a blind second
  decision per arm, with native outcomes available to everyone and
  matching skill measurements only in the respective assisted arm.
  Keep automatic and agent decisions separate. Report calls, tokens,
  elapsed times and realized trials. This tests review of an existing
  layout at fixed placement. It does not test schematic generation quality.
- Add a stronger unaided control. Give Astra three more attempts, each
  on the same base with its own preceding edits and native outcomes,
  followed by one selection call. This matches the four geometry attempts
  available to each assisted arm. Ordinary and assisted paths each use
  two calls counting the common first turn. The retry path uses five.
  Count the shared call once in physical totals and once per independent
  deployment in stand-alone costs. Keep unchanged choices, native
  failures, repeats and selection failures in the record. Blind the
  model to the arm label and human layout. Differences in the supplied
  evidence are visible. The author of a public schematic may have seen
  its original. The model gets only the redrawn geometry and circuit
  description, with no reference solution.
- On the final pass include the comparison instructions from each
  corresponding skill with its actual program output. Give all arms
  types and example positions of new native warnings, including changes
  at constant counts. Terminal continuity alone can conceal dangling
  copper. The blinded choice uses no solver scores. Log forced choices
  when only one candidate is eligible.
- Use three new brief circuits (`r9cap`, `r9coach`, `r9desk`) and three
  corpus converters (`solar`, `led`, `lift`) for the first held-out run.
  Reserve `r9stamp` and `protected` for an independent follow-up after
  iteration. Freeze seeds, requests and driver identities before dispatch.
  Any additional screened corpus cases that fail source or routing
  checks stay in the coverage accounting. Prompt-only circuits test the
  chosen implementations of the briefs, with no invented reference PCB.
- The supported metric is conditional layout loss. For clarity, project
  this against magnetic pickup, clamped sensitive-net injection and
  voltage drop as well as the full set of individual axes. Keep contact
  and excitation sensitivities visible. Multiple model estimates of
  one cost are correlated. A tie or a mesh overlap is not evidence of
  a strict win.

## Endpoints and checks

- Freeze one decision per arm before running independent verification.
  Preserve all alternatives for direction and trade-off audits. Keep the
  original on an invalid request and count the failure. Check connectivity,
  original project and rules, attachment, source equivalence, fixed geometry,
  pad/outline and body screens. Record warnings, exclusions, inconclusive
  cases and missing coverage independently of electrical rankings.
- Compare matched mean-current probe loss, voltage drop, HF commutation
  loop loss above the mean, hard switching of the board capacitance,
  pickup where observable, and layout-sensitive loss at the declared
  nominal condition. Show other operating corners separately. Keep
  nondominated trade-offs. No inferred limits, component efficiency,
  EMI sign-off or bench correlation.
- Independently re-extract the **saved, refilled** copper using the full
  solver from tree `3891459257315964637a9ef3351e4dc12a6427b0`, with a
  second discretization. Inspect component and total error, mesh
  sensitivity, resolved directions and loss of meaningful alternatives.
  Unresolved directions and unsupported models remain visible. Distinguish
  solver model disagreement from a physically invalid layout.
- Pair seeds by board. Report denominators, per-board results and losses
  as well as wins. Treat repeated starts and repeated geometry as correlated.
  A reference with rule exceptions can be electrically informative without
  serving as a clean feasibility win.

R8 is the offline 0.5.12 wheel built from the merged tree above.
Its SHA-256 is `5a337819b6e510715254eab71789060ddbbcf9911681ed801122c9ede7689dcf`.
The three shared files changed by main since the pre-merge trial wheel
are `drc_items.py`, `circuit/values.py` and `proc.py`. Both experimental
arms use the same shared files.

## Confirmatory replication

After the first 12 starts and both pilots were opened, freeze the revised
reviewer and the same eight-call design at three additional schematics.
The original comparison remains intact. Do not pool its decisions with
this replication. The pre-dispatch protocol file SHA-256 is
`87250f69c775936e7f6d4186d8c504757e445bfd7311c7feda91a17721b7ec90`.
The 0.6.1 wheel SHA-256 is
`1ab5c33135f168210e1631c92be89f280a946e932d1f3e71b193b4e3a8d0410a`.
Keep both seeds on the 3.3 V stamp brief and the two archival buck
converters labeled `protected` and `m44`. Retain failures at every gate.

In a separate diagnostic, give an independent new session the common
first sketch, local clearance preflight and operating measurements on
the unchanged parent. Withhold native outcomes and other revisions.
Compare this second edit directly with retry 2, which instead sees native
diagnostics. Each path gets one revision, and each falls back to the
original copper on failure. Preserve geometry, warnings and paid effort
for the failures too. Evaluate projected ideas and their combinations
with automatic edits separately, under the three-trial ceiling. No
diagnostic becomes a candidate in the eight-call replication or a new
draw for a failed experiment. Any analysis of the earlier cases is
exploratory.
