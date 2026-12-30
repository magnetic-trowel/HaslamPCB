<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Layout skill decision log

## 30 December 2026, 07:48 UTC

**Goal** — help the same designer deliver better PCBs across sizes and
circuit families. A tighter drawing or an extra pass through a router
alone is insufficient. See the [protocol](PROTOCOL.md) and [frozen
sample](REGISTRY.md). Continue to expose physical tradeoffs.

**Gap** — R11 increased the number of legal submissions but showed no
clear improvement in conductive loss on its few field-comparable pairs.
In the other branch, independent critique transferred more convincingly
than delegating the whole design. Both can miss a long feeder made worse
by placing a small satellite close to a single IC pin.

**Development evidence** — R11 Storm reached native closure on both starts
with pin escape information. Both remained electrically ungraded because
a physical tie crosses nominal net ownership. In the earlier Pixels case,
a fresh measured editor reduced copper loss and current concentration
versus the plain fresh editor, but increased loop area and mutual pickup.
An additional local spreading proposal reduced estimated rise and current
concentration. On Preamp it also worsened pickup. Keep the original and
require another check. These are development examples.

**Allocation and next test** — placement explores contacts at both ends of
the same loaded part. The copper editor isolates human-readable feedback,
deterministic spreading and their combination on one draft. A separate
referee audits physical gates, copper, thermal and field evidence. The
lead owns the offline skill, paired experiment, charge accounting and
freeze. The first 40 common drawings and 20 role response receipts are
sealed. No inspection of their placements, routing results or fields
until the remaining policy is frozen. Next compare ordinary feedback,
R11 and the combined workflow, isolating model and geometry effects on
the same simple, intermediate and complex circuits.
