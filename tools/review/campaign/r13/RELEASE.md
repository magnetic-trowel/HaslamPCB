<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Offline release 0.11.0

The [skill](../../../../plugins/haslam/skills/review-pcb/SKILL.md) and
[build recipe](../../README.md) ship the portable reviewer. The router,
native editor, KiCad release checks, independent reference solvers, remote
model and benchmark projects are separate. The zipapp runs locally with
Python 3.11 or later, NumPy, SciPy 1.12+ and Shapely 2.1+. The archive
does not include those numerical dependencies.

| Deliverable | Bytes | SHA-256 |
|---|---:|---|
| Standalone skill | 855009 | `2a5ccbd6b980b4b7777d2e61c27beb72f25b1fc3e4b9a6a3601c9793d08ae715` |
| Examples and wheel | 895176 | `a75532090de8c58e9c5a5156652350a23aef70b2b8a6b3bb52c769cc9364ddb9` |
| Wheel | 777803 | `6198ec0ff96f0c027ace32a35ef898779304856ffbce36a1df6f34cfc4fc6cfd` |

Version alone cannot distinguish the final build at `e16ead43` from
the earlier [trial wheels](runner.md). Use the digests. The revised
queue and fixed-copper support followed first-round evidence.
The package can be built offline with cached dependencies.

## Verification

* 970 source tests and four subtests passed. An earlier test directory
  mixed the old solver and new tests and lacked a CAD fixture. The clean
  tree used the current solver and the required native writer fixture.
  The 33 installed-wheel tests and 39 campaign tests also passed.
* Tested the extracted zipapp in an isolated numerical-only environment
  and the wheel separately, both with external programs off the search
  path. The offline rule tables and archive checksums passed. The final
  archive returned the same three [automatic proposal IDs](COPPER.md).
* The isolated four-board portfolio command with refinement and charge
  took 181.69 seconds elapsed, 173.55 user seconds and 8.08 system seconds.
  Peak RSS was 693,500 KiB. This is a single complete four-way comparison,
  not interactive latency or the time to screen one placement. The JSON
  matched the source run exactly, including all offered trades, measurements
  and the retained set.
* The fixed drawing check confirmed the same signature on both original
  blank and routed Flyup 32417. On 65519 the unassigned rectangle became
  GND copper. Its signature changed and it cannot pass the preservation
  check. A copied board with the drawing removed is blocked in both
  incumbent and common-blank comparisons. Changed project settings also
  held all three initial copper edits. The original rules were restored
  on separate copies before repeating the native checks.
* A passing screen does not establish manufacturability, stability,
  electromagnetic compliance or actual temperatures. Verify with the
  appropriate CAD, mechanical and hardware checks.
