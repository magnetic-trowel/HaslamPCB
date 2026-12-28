# R9 • switching-aware layout review

How should a model and a small local program divide the work of reviewing
a converter? The most useful evidence here comes from the same schematic,
placement and starting copper, with the circuit assumptions held fixed.

[Install the kit](../../../tools/review/README.md) ·
[Review a switcher](../../../plugins/haslam/skills/review-pcb/references/switching.md) ·
[Experiment plan](review-r9-plan.md) ·
[Reproduction](../../../tools/review/campaign/r9/README.md)

## Using the result

1. Start with the **schematic and the actual use case**. The model can
   identify the switching states, sensitive inputs, power source and
   possible bypass paths. It should say which part connects which pins.
   Ask for simultaneous mean terminal currents, commutation step, duty,
   frequency, voltage swing, edge times, reference layers and relevant
   limits. Supply supported values, or report resistance and missing facts.
2. Give the software the geometry. Let it check terminals, find lossy
   stretches including pulsed branches, size parallel connections, account
   for shared clearance, project a rough idea and compare alternatives.
   A stale UUID, hidden thermal break or weak return can defeat an
   apparently generous pour. Retain the original as a candidate.
3. Ask the model to interpret a few **measured** alternatives. Show the
   cost of protecting a sensitive net and call out reversals between
   plausible contacts or excitations. Keep remaining alternatives
   available. Apply only the user's stated requirements.
4. After changing copper, run the original project's native refill,
   connectivity, rule and mechanical checks. Re-read the saved result.
   With just the offline kit, report a proposed edit and outstanding checks.

### What the estimate covers

The matched subtotal adds conduction from the declared simultaneous
means, copper heating from a mean-removed trapezoidal commutation current
and board charging during two hard edges. The assumption on charging is
½ C ΔV² per edge. The switch-node voltage is imposed. Other conductors
are fixed in the nominal electrostatic solve. A tracking follower is a
separate case. The high-frequency path follows the difference between
switch states, which puts the bypass capacitor on different sides of
a buck and boost. See the [ADI hot-loop explanation](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html),
[TI boost-layout guide](https://www.ti.com/lit/an/slvaes4/slvaes4.pdf)
and [MIT switching-energy notes](https://web.mit.edu/6.012/www/SP07-L13.pdf).

In 0.6.1 and later, the lightweight solver uses the imposed terminal
drive as its primary AC estimate. The reduced model shares a basis
across frequencies and contact hypotheses. See the related
[PRIMA approach](https://ieeexplore.ieee.org/abstract/document/712097).
A straight package closure is a separate sensitivity. Pulse losses, mean
losses, charge, loop inductance, magnetic pickup and clamped input
displacement remain separate in the report. Pickup depends on the
declared victim loop. Clamped current does not determine input voltage.
Neither is a universal stability or EMI test.

These are estimates of **layout contributions** at declared operating
points. The subtotal excludes the switch devices, package dissipation,
body-diode recovery, magnetic and capacitor losses, and control
behavior. A 20% reduction in subtotal does not translate to 20% higher
converter efficiency. Actual switching may be soft, discontinuous or in
bursts. Field estimates need the corresponding drive and hardware
correlation. No attempt was made here to certify safety, assembly or
complete prompt compliance.

## Held-out comparison and checkpoint

The first two circuits were development cases. The primary test used three
new converter sections derived from design prompts and three library
circuits. The layouts started from common machine-generated placements
and copper for matched editing, with seeds 9031 and 9173. The editor saw
anonymized geometry, loads and roles. Original human copper stayed out
of the model input. Historical circuit fingerprints were excluded. This
cannot rule out training-set exposure. The prompts cover converter stages
and do not constitute complete product designs.

Astra 6.3 supplied the shared first edit, unaided follow-ups and assisted
choices. In 96 primary calls it used 1,936,130 tokens. R8 and R9 each
had three generated trials per start. Native checks accepted 25/36
unaided follow-ups, 32/36 R8 trials and 36/36 R9 trials. A separate
identity gate held back the LED case, leaving ten matched starts over
five schematics. Later normalization diagnostics remain separate.

The following results use the nominal wall-contact mean DC loss plus
the imposed-terminal pulse and fixed-potential board charging from the
independent verifier. The original R9 campaign used 0.6.0. Do not
attribute its win rates to later builds.

| Matched example | R9 mW | R8 mW | Unaided retries mW |
|---|---:|---:|---:|
| Lift 9031 | 8.727 | 9.400 | 11.960 |
| Solar 9031 | 0.1195 | 0.1616 | 0.1373 |
| Coach 9173 | 0.2859 | 0.3046 | 0.3066 |
| Cap 9031 | 2.484 | — | 1.985 |
| Lift 9173 | 21.640 | — | 15.980 |

R9 cut median paired loss by 21.6% against R8, with nine wins and
one identical layout. Against unaided retries it won four times and
median paired loss rose 6.7%. It beat the two available human controls
on both seeds under this projection. Repeated seeds do not increase the
number of independent human references. Different current assignments
can change that ordering. Exclude the original loaded-model aggregate
from acceptance because a switch tab was treated as an internal shunt
on Lift. Do not generalize these results to efficiency or stability.

### What changed after opening the evidence

- Version 0.6.7 adds an optional complex parallel-capacitor solution.
  Specify branch models, two-terminal substitutions and frequency coverage.
  Check the separate ESR, band truncation and branch peaks. In one Lift
  control, independent dense pulse loss was 48.11–48.20 mW for the small
  capacitor alone and 29.58–29.65 mW with both ports coupled. The
  capacitors used class priors. These are diagnostic AC figures on a
  different layout from Lift 9031 above.
- The focused loss and fixed-victim menu exposed 31 of 40 R9 choices on
  retrospective replay. It preserved all 26 observed point-front and
  31 interval-front choices within this arm. Keep the full alternatives
  for other objectives and revisit them if a later validation fails.
- The reviewer retries a wrong-sign electric coupling only with positive
  results on two successively denser meshes. It retains the failed estimate.
  The coupled-bank and preflight changes passed focused and offline tests.
  Additional independent runs on the latest wheel remain necessary.

### Resume here

The prospective fan and sensor stages have four routed starts. The first
provenance check stopped on a rip-up. The conservative copy policy leaves
all 14 and 7 fan route locks intact. A missing optional display title stopped
the next import. Only the title fallback changed before the new protocol
was sealed. No model calls or grades were collected for those stages.
Resume with the pinned `d2new` protocol and 0.6.7 kit. Seal neutral inputs,
prepare and verify byte identity, rerun all arms and independently check
the results. Keep those results distinct from the primary comparison.

The full Power26 comparison, remaining loaded sensitivities, broader
circuit tests and optional bank-guided native trials were stopped at the
checkpoint. M10 has native checks for eight selected layouts. Withhold
its performance scores pending explicit source and return modeling.
The shared-factor speed prototype changed a proposal and remains excluded.
