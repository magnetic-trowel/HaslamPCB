<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Copy-only closure diagnostic

Keep this follow-up separate from the matched submissions. The tool
works on native files after routing. It requires the host CAD environment
and is outside the portable reviewer. There is no model call or second
Java router invocation. No edits depend on board names or manual paths.

## What the pilot tested

On each early, queue-contended pilot layout with completed preflight,
no reported native errors and one to four opens, [close13.py](close13.py)
made three copies. Every method starts with exactly the same routed PCB
and its own project rules. The host grid search connects the disconnected
copper of a net. The first variant avoids tearing up other nets. The
second can rip and reconnect obstructing traces transactionally. The third
adds finer land-edge search to the second. All disable the optional
via-in-pad fallback and respect locked copper. The search has a 40 s
soft deadline per call. A join already in progress, input setup, file
conversion, cold refill and a second native DRC can exceed it.

| Pilot board | Seed | Proposal | Submitted opens | Join only | Negotiated | With edge retry |
|---|---:|---|---:|---:|---:|---:|
| Humidity | 32417 | fit | 1 | 0 | 0 | 0 |
| Humidity | 32417 | capacity | 2 | 2 | 2 | 1 |
| Humidity | 65519 | fit | 1 | 1 | 1 | 1 |
| Humidity | 65519 | capacity | 3 | 3 | 3 | 3 |
| Touch | 32417 | raw and fit | 3 | 3 | 1 | 1 |
| Touch | 65519 | fit | 4 | 3 | 3 | 3 |

Seven slots produced six distinct inputs. Count the byte-identical
Touch pair once. There were 14 opens, then 12, 10 and 9 respectively
on the separate copies. Only one layout became strictly feasible in
each variant. All three winners were the same ground repair. No change
to the reported arm winners follows from this pilot. The independent
R12 native examiner evaluated every distinct parent and output file
bundle, including different UUID serializations. Every failure still
had a geometric pad disconnection. Passing native checks by itself
establishes no gain on electrical objectives.

## Standalone ablation

Apply one negotiated pass with edge retry under the same search budget
to **any positive** open count after successful route and preflight
checks. Carry clean parents unchanged. Keep failures and nonattempts in
the denominator. Partition the two rounds and retain alias outcomes for
identical copper and rules. Only a new independent strict check can
credit a recovery. Inspect additional warnings and do not adopt an
incomplete edit. This policy was chosen after seeing the pilot on
these circuits. It does not supply independent new-circuit evidence.

Example in the routing environment, with fresh output directories and the
same plan and source receipts used in [the study](PROTOCOL.md).

```sh
python close13.py "$pilot" "$dev" --near
python close13.py "$runs" "$first" --modes edge --unique --alias --arms raw fit capacity independent
python close13_results.py "$public" "$runs" "$first" > first.csv
python close13.py "$runs" "$second" --modes edge --unique --alias --arms retry hybrid capacity2
python close13_results.py "$public" "$runs" "$second" --arms retry hybrid capacity2 > second.csv
```

Use [close13_gate.py](close13_gate.py) in the independent referee
environment. Export both parents and copies for the pilot. To hand
off only fully connected new copies, use `--survivors` and an explicit
round label. No manifest is created for an empty list. Hash and bind the
manifest to the original field plan before grading. Serial time in the
ablation includes native checks and is charged per slot even on cache
hits. CPU time includes children. Peak KiB is the larger of process
and child high-water marks and can include earlier work in that process.
Alias rows reuse the original cost and must be excluded for actual work.

## Results with matched first-round inputs

Of the 32 slots, ten had no eligible route or a prior issue, four were
already connected, and eighteen had eligible open copies. Two pairs
shared exact input artwork and rules. [The receipt table](close13_first.csv)
keeps all 32 slots. The following counts and costs exclude duplicated work.

The 16 distinct inputs had 51 opens before and 40 after the edit. One
serial layout went from eight opens to three but introduced a native
`starved_thermal` error. Discarding that edit left 45 opens. Four other
cases lost opens and none reached zero. The internal connectivity estimate
can disagree with saved geometry. For example the first humidity fit
at seed 32417 predicted three joins gained but retained four native opens
after refill, with six extra warnings. Keep the original in each case.

The 16 passes took 652.39 summed elapsed seconds and 439.62 CPU seconds,
with median elapsed time 36.04 seconds and largest observed process
high-water mark 402.25 MiB. This is additional computation after
submission, performed at low priority on a shared host. It gained zero
new eligible boards for field grading. The pilot's single success
did not reproduce on the first round. Avoid making this pass a default.

## Results with matched second-round inputs

[Second-round receipts](close13_second.csv) contain 24 slots. Seven
had no eligible route or a prior issue, five were already connected,
and twelve had distinct open artifacts. The pass left fewer opens in
eight, the same number in three, and more in one. The count fell from
77 to 49, or 45 if the original is kept on the humidity retry with
four additional opens. The largest reduction was 17 to four on the
second serial capacity proposal. Every attempt still failed connectivity.
The 12 trials took 787.27 summed elapsed seconds and 535.89 CPU seconds,
with median elapsed time 65.80 seconds and largest observed process
high-water mark 385.62 MiB.

Across both rounds the 28 distinct attempted inputs had 128 opens.
The direct output had 89 opens. Retaining the parent when an edit
introduces an error or increases opens leaves 90. Neither rule recovers
a single complete layout. Retain the matched submissions unchanged.
The native failures require no new field ranking. A separate pilot
success on these same boards is insufficient to justify recommending
this pass to the skill. Prioritize access for competing signal and
return paths before ordinary routing and recheck actual refilled planes.
