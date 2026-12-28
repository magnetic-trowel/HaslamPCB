<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Cold read

You are the designer who has just received these briefs. You have not seen how they were made. For each slug:

1. Read ONLY `briefs/<slug>.md`. Without looking at `meta/` or `reviews/`, sketch the design for yourself: block diagram,
   main parts (real ones), power tree with currents, layer count, floor plan. Then answer:
   - **Blocking questions:** what would you have to ask before starting? (Not things you could sensibly decide.)
   - **Unsound:** which requirement cannot be met, conflicts with another, or uses a wrong fact? Recompute; do not trust.
   - **Locked in:** what does the text decide that the customer has no reason to care about? What gives the answer away?
   - **Dull:** would this board be routine for a designer? Is the stated hard part really the hard part?
2. Now read `meta/<slug>.json`. Does good_design_must follow from the brief, is anything in it wrong, are the size and
   layer estimates credible?
3. Fix what is wrong in the files, minimally, in the same voice and inside the length_band. For "locked in", delete or
   turn into a need. For an unsound requirement, change the number or drop it and correct meta arithmetic too.
   If the opening is "I look after ...", "I run ...", "I repair ...", "Our student team ..." or similar, rewrite the first
   sentence or two so that it starts from the problem or the board. Do not swap in another stock opener.
4. Write `coldreads/<slug>.json`:
   {"slug","sound":1-5,"clear":1-5,"open":1-5 (5 = the designer still has real choices and still knows what is wanted),
    "interest":1-5,"difficulty":1-5 (for an automated circuit + layout pipeline),"rank":1..N within your batch (1 best),
    "blocking_questions":[...],"fixed":[...],"left":["problems not fixed"],"keep":true|false}
   Grade as found, before your fixes, and use the whole scale: a typical good brief is a 3. "keep": false only if, even
   after fixing, the board is unsound, trivial, or out of bounds; say why in "left". You must rank; no ties.
Finish with `python3 validate.py <slugs>` clean. Do not touch briefs outside your list.
