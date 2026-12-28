<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Reviewing briefs

You did not write these. Read GUIDE.md, then for each slug read `briefs/<slug>.md` as if you were the engineer who must
design it from that text alone, and only then `meta/<slug>.json`. Look for:

1. **Physics and arithmetic.** Redo the sums: power in vs out, battery life, ADC range and noise vs the accuracy asked,
   Johnson noise of the stated source impedance in the stated bandwidth, link rate, dissipation in the stated enclosure,
   voltage ratings, creepage class. Requirements that cannot all be met are the worst defect.
2. **Parts and standards.** Named parts exist, are obtainable, and do what is claimed (check any you are not sure of);
   standards, pinouts, levels and connector facts are right.
3. **Contradictions and gaps.** Anything a designer would have to come back and ask before starting (supply range, load
   current, interface level, connector). Deliberate open choices are fine; missing facts are not.
4. **Too long or over-specified.** The brief must stay inside its length_band (terse 130-240, short 240-380, medium
   380-580, long 580-850 words). If you add a fact, cut something less important. Do not patch a gap that a competent
   designer can sensibly decide: put it in meta "left_open" instead.
   **Too prescriptive.** Component values, net names, layout instructions, a chosen topology the customer has no reason
   to care about, or a hint that gives the answer away. Turn it into the requirement or the symptom.
5. **Too vague or generic.** Watch-outs that would fit any board; padding.
6. **Buildable.** One KiCad PCB, JLCPCB-manufacturable; est_parts and est_layers credible.
7. **Voice.** Reads like a real person's request, not a template or a list of buzzwords. No stock openers, no repeated
   phrases across the batch.
8. **Meta.** good_design_must items are checkable and follow from the brief; traps are real; sources plausible.

Fix what you find directly in the files, with the smallest change that makes it right; keep the voice. Run
`python3 validate.py <slug>...` until clean. If an idea is unsound beyond repair, set `"rejected": "<reason>"` in its meta.
Write `reviews/<slug>.json`: {"slug":..., "verdict":"ok|fixed|rejected", "score":1-5 (5 = would be proud to include),
"defects":["what was wrong, each with the fix"], "checked":["what you recomputed or looked up"]}.
