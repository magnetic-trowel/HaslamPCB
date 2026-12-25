<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Uses of the held-out boards

One line per experiment on `holdout.txt` or `holdout-hard.txt`, entered before it runs (`haslamres sprint` refuses one without); the
result is filled in after its last look. Rules: [holdout protocol](../../docs/topics/verification/holdout-protocol.md).
A use counts from its first run, also when it is cancelled or its result is not liked.

| use | experiment | suite | entered | question | looks taken | result |
|---|---|---|---|---|---|---|
| 1 | holdout-rail-1 | holdout | 2026-12-24 | rail feed loss in the placer (#324, `power_pull` i2r) on against off, main 4ffcc11ed | - | - |
| 1 | holdout-rail-1-hard | holdout-hard | 2026-12-24 | the same change on the hard stratum, described only | - | - |
