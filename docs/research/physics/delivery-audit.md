# Independent delivery and grid checks

The replay reopened seven complete delivery exports with the stricter
physical-loop dispatch code and the backward-compatible grid auditor.
Use `python tools/research/converter/audit_delivery27.py SEARCH` in the
KiCad-enabled environment, with the original exports and referenced offer
directories accessible. Pass each search directory containing
`delivery.json` or `recovery.json`. This check used stored DRC results,
fresh specialist geometry audits, receipt and output hashes, reconstructed
intervals and a separate dominance calculation. No new layouts, DRC refills
or field solutions were generated for this audit.

| Archive | Certified members | Retained | Flagged unstable |
|---|---:|---:|---:|
| production21 rail | 2 | 2 | 2 |
| production21 buck6 | 2 | 2 | 2 |
| prod27 up3 | 2 | 2 | 2 |
| rail27 | 5 | 5 | 5 |
| rail28 | 5 | 5 | 5 |
| prod29 up3 | 5 | 5 | 5 |
| rail30 | 5 | 5 | 5 |

All 26 member records passed the archive checks. These are repeated
experiments on a small set of designs. The return recoveries for prod27,
repeat27 and prod29 also passed. A separate older production21 trial2
export lacks `assurance.json` and could not be certified. The historical
exports use one physical loop per specialist. The audit recovered the
single leg from its owner and checked each required hot-loop observation.
A regression exercises the two-leg receipt check with synthetic dispatch
results, including a substituted leg, repeated leg and missing leg.
Two-leg delivery on real hardware remains untested by these archives.

All candidates survived because uncertainty prevented elimination. These
runs give no direct evidence about the accuracy of pruning. Representative
choices are provisional. The archived grids predate `all-axes/2`. The
following additional checks read all available samples directly and do
not upgrade the recorded coverage.

## Raw refinement and phase sensitivity

For each axis, extend the range of the first three samples by the larger
of the two successive absolute changes. Check the fourth sample against
this range. Report relative last-step changes as absolute change divided
by the fourth sample's magnitude when nonzero. The generic board field
and the converter-specific port calculations have different excitations
and observables. Agreement on one does not validate the other.

### prod29, boost

All five delivered boards passed the specialist binding and nine required
model checks. All twenty converter receipts matched their model, pitch
and evaluation context. None of the three converter axes escaped the
fourth-sample check. Peak last-step changes rounded to 0.281% in cycle
copper loss, 0.222% in return loss and 0.174% in host drop.

| Member | Cycle copper mW | Return mW | Host drop mV | Four-phase pickup mV |
|---|---:|---:|---:|---:|
| incumbent | 4.622 | 2.619 | 3.220 | 12.093–12.558 |
| final-p0 | 4.535 | 2.532 | 3.090 | 12.098–12.561 |
| final-p1 | 6.022 | 1.272 | 7.195 | 5.276–5.909 |
| final-p2 | 6.022 | 1.272 | 7.195 | 5.276–5.909 |
| final-p3 | 6.309 | 1.565 | 7.178 | 6.523–7.335 |

The selected final-p1 and final-p2 have distinct geometry digests but
nearly identical responses. They exchange lower pickup and return loss
for greater cycle copper loss and host drop relative to final-p0.
Generic board copper loss changed by up to 7.41% and rail drop by up to
22.3% on the last refinement. The incumbent escaped its copper loss
holdout. A shifted grid exceeded the previous AC copper loss interval
for every candidate, increasing estimates by 5.36–12.25% or about
0.071–0.220 µW. The absolute shift in track heat for the three flagged
alternatives was below 4 × 10⁻¹⁰ in reported units. The old policy
recorded four-phase data only for pickup. Other phase responses cannot
be reconstructed from these exports.

### rail30, battery buck

All five candidates exceeded their overshoot holdout. The selected
final-p0 overshoot progressed through 13.636, 13.489, 13.831 and
14.533 mV. The final-p2 shifted rail drop also escaped the preceding
interval. Checking axes outside the historical monitor list found
additional excursions in switching-node loss on five candidates, loop
resistance on two and junction temperature on one.

Battery loss changed by at most 0.0176% on the last step. The finest
final-p0 and final-p1 estimates are 1822.5057 and 1822.5056 µW.
Their respective retained intervals of approximately 1822.19–1823.63
and 1822.19–1823.69 µW overlap. Their ranking on battery loss is
unresolved. Small changes on this axis do not remove the need for
better overshoot convergence.
