# End cap that turns a small lithium cell into a 1.5 V AA

My physics classes get through a depressing number of AA batteries in clocks, motor kits and toys. Rechargeable NiMH cells give 1.2 V, and some of our clocks and radios give up on that early. I'd like a cap that sits on a lithium-ion cell and makes the pair behave like an ordinary 1.5 V AA.

A full-length 14500 cell already fills the battery holder, so I plan to use the shorter 14430 size: 14 mm across, 43 mm long, about 500 mAh, with no protection circuit inside. An AA is at most 50.5 mm long, which leaves roughly 7 mm for the cap, including a contact nipple of the normal AA shape. The board is a 13 mm disc sitting on the cell's positive end. A thin metal strip down the side of the cell brings up the negative, and the bare can end remains the AA's negative terminal.

It should deliver 1.5 V, give or take 3 %, at up to 1 A from a cell anywhere between 4.2 V and 3.4 V. Below 3.4 V I want the output to sag gradually, to about 1.1 V at 3.0 V, so that battery gauges and slowing motors still give a warning. At 3.0 V it switches off and stays off until the cell has been recharged, drawing next to nothing.

A wall clock should run for most of a year. A converter drawing 20 µA for itself would waste a third of the cell over a year, so please keep it to 10 µA or less.

Pupils will short it, stall motors with it and push the cell in backwards. None of that may damage the cap or overheat the cell pressed against it. Most of our kits use two or four in series, and the cells never run down together. When one switches off, the others keep pulling current through it and drag its output below zero, and it has to survive that too.

Cells come out of the cap and go into a proper lithium charger, so there is no charging on this board. We'd build about 60. I'll sort out the plastic sleeve and the strip, but please tell me what contacts the board needs.
