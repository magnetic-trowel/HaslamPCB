# Haslam Review 0.2.0 acceptance

**Local evaluation release.** Use on a copy to choose edits and verify the
result. Keep the original design tool for DRC, schematic consistency and
refill. The review never signs off a design. All paths, loads and boundary
conditions used here are test stimuli.

## Reproduction

See the [build guide](../../../tools/review/README.md) and [DC experiment](review-dc.md).
The small wheel is 264616 bytes, SHA256
`b215fe91f876a9c0befa2a33bd699f77e99ce89a9ad4719b22ea5356dbc528e3`.
Installed offline in a new Ubuntu Python 3.12.3 environment with NumPy 2.5.5,
SciPy 1.18.1 and Shapely 2.2.0. These dependencies dominate the approximately
182 MiB environment. No KiCad, network or external executables on the
client path. The reference host has the full software and KiCad 10.

Use disposable native copies in a fixture directory. Run the reference
with the full engine and the rest with the installed wheel. Optional
native-probes records come from tools/research/physics/review_width.py.

```sh
python tools/research/physics/review_dc.py reference fixtures/heat-ref --pitch .125 fixtures/native/*.kicad_pcb
review-env/bin/python -I tools/review/acceptance.py fixtures
review-env/bin/python -I tools/review/edit_trials.py
```

The 26 inputs comprise the original 16 DC boards plus analog1, analog2,
usb1, usb2, motor3, buck2 and boost5 from the earlier library comparison
and three RF boards pinned in bench/manifests/wide.jsonl. The RF IDs are
dominik-workshop-wifi-ble-antenna-wifi-ble-antenna,
hahasdp-ucsc-hahardware-915-pcb-antenna-01 and
kamilix2003-phase-shifter-antenna-array. Their source digests matched the
manifest. Native conversion reported font substitution and a legacy zone
conversion. Both paths used the same refilled output bytes.

## Measured coverage

* Paired 249 of 257 net stimuli. Eight remained withheld for connectivity,
  unavailable fill or contact ambiguity. Maximum absolute relative deviation
  was 0.713% in total copper loss and 1.956% in peak self-heating. The full
  comparison shares the sheet kernel. The reference originally omitted
  net-assigned board drawings from the zone input, breaking an antenna feed.
  Including those conductors removed that mismatch. Native DRC found no open
  there. These are DC measurements on RF boards, not RF antenna simulations.
* Native DRC board-level unconnected-item flags matched on all 26 boards,
  including two positive boards. All three boards with native shorting-items
  violations were flagged. One additional antenna board had possible contacts
  with unassigned copper. This comparison does not score every DRC marker.
* Synthetic projection requests on nets with a named GND returned 185
  screens and 174 transitions. Twenty requests were unresolved. A projected
  gap is evidence to investigate, not a measured detour. No intent was inferred
  from these test requests.
* The automatic survey found hypotheses on 15 boards. Of 79 hypotheses,
  38 required contact disambiguation. Trying the first unambiguous path of
  each kind per board yielded four two-mesh loop results and four withheld
  cases. This checks dispatch, not classification precision. The independent
  rectangular-loop Neumann integral, reversal and reciprocity tests check
  the magnetic model. The solve uses DC current shapes. Predictions omit
  receiver transfer, package internals and broadband redistribution.
* Across 16 native edits, all 12 clear predicted loss reductions agreed
  in direction with the refilled full solve. Four marginal cases remained
  unresolved. Native error and open counts stayed unchanged. Six candidate
  comparisons conservatively withheld a result for reused islands. These
  were selected trial edits, not a random accuracy sample or proof of DRC.
* 268 targeted tests passed across the reviewer, board parser, shared field
  and susceptibility paths. Sixteen analytical two-axis layouts reproduced
  every strict loss and loop-area dominance relationship. Overlap and
  missing coverage tests protect undecided cases. This does not demonstrate
  Pareto preservation for arbitrary real circuits.

## Runtime and edit selection

The final isolated 26-board run took 30.14 s and peaked at 175172 KiB RSS.
The table reports in-process elapsed times, including cold board reads.
No startup, output serialization or editor time is charged to the rows.
Full reference timing includes native extraction. Host load varied, so these
figures are indicative. Repeat and half-load results agreed with cold results
and expected scaling. A real geometry change still pays for a new snapshot.

| Measurement | Median | p95 |
|---|---:|---:|
| Full native reference | 2228 ms | 5585 ms |
| Review with cold geometry and fields | 558 ms | 1727 ms |
| Repeat snapshot and conditions | 2.49 ms | 8.59 ms |
| Same geometry at half current | 2.03 ms | 5.56 ms |

Batch sessions retain three parsed snapshots with contact graphs keyed by
path, board, sidecars and comparison baseline. The sheet kernel reuses meshes
and unit-current solutions with identical physical inputs. An identical
assembled operator can reuse its last factorization within a batch. Changed
inputs recompute coupled diagnostics. No persistent background process.

Each matched synthetic task permits widening one of three independent traces
to 0.9 mm. All 24 tasks use a fresh cold verification and a closed-form loss
oracle. The length-only baseline chooses the longest stroke. Diagnostics pick
the highest loss. Probes choose the largest measured reduction. Summary size
is JSON bytes, not agent tokens. Times include the verification.

| Policy | Optimal choices | Mean fraction of best saving | Median time | Median summary |
|---|---:|---:|---:|---:|
| Length only | 13/24 | 73.95% | 93 ms | 0 B |
| Diagnostics | 19/24 | 94.08% | 90 ms | 2455 B |
| Measured probes | 24/24 | 100% | 137 ms | 5474 B |

This deterministic comparison isolates choice quality. It does not measure
a live LLM's end-to-end performance.

## Blind editor follow-up

Four fresh agents each chose one stroke on the same 12 real net cases from
the successful native trials above. Each list contained the screened edit
and up to six other narrower strokes in shuffled order. Geometry alone led
to nine choices matching the screened edit. Adding exclusive loss gave ten.
Adding measured coarse and refined loss changes also gave ten. Identifying
the exact rejected strokes and reasons gave twelve. The four input tables
were 3228, 3714, 4501 and 4774 bytes. The agent interface did not expose
total token counts. These were selection tasks, not autonomous CAD sessions.

Native replay of the three distinct alternative choices showed why scalar
loss and error counts are insufficient. The down4 alternative reduced loss
by 2.20 mW at 1 A versus 1.27 mW but introduced a 0.25 mm edge-clearance
reading against the board's 0.50 mm rule without changing the error count.
The solar1 alternative saved 1.80 mW versus 0.21 mW and failed conservative
clearance screening, with no new native error description. The up3 alternative
saved 1.41 mW versus 2.42 mW. The screened edits are a biased sample, not
proof of global optimality or a guarantee that all rejected edits are unsafe.

## Further evaluation

Live model token accounting, cross-OS
installation, a bundled executable comparison, production EMI correlation,
broader part models, moving components, stitching and local pour optimization
remain follow-ups. An unverified edit should remain a hypothesis.
