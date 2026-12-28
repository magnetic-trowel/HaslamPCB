<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Variant families

A small part of the set. Each family is one base brief plus 4 variants (5 boards). The question a family answers: when one
instruction changes, does the board change in the way it should, and does the rest stay put?

- The base is a complete, natural brief (short or medium band). Each variant is a complete stand-alone brief with nearly the
  same wording: change exactly ONE requirement (plus only what physically must follow from it) and leave every other
  sentence as it is, so that a diff of two briefs shows the change.
- Pick changes that should force a visibly different board: topology, layer count, isolation, connector side, thermal
  path, package, spacing, controlled impedance. Include one variant whose change should move almost nothing (a control).
- Never mention the family or another variant in a brief.
- slug: `<base>-v0` (base), `-v1` ... `-v4`. Meta as usual plus "family":"<base>", "changed":"what differs from v0 in one
  line", "expected_effect":["what should change on the board"], "should_not_change":["..."].
