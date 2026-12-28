# Pocket stand-in for a pH electrode, with a gigohm in series

The pH simulator I carried around our water plants has died and is no longer sold. I'd like a better one.

When a pH reading is wrong, the culprit is the electrode, the coax or the transmitter. I unplug the electrode, plug this box in its place and set pH 4, 7 or 10. If the transmitter agrees, I switch a huge resistance in series, like a real glass electrode. If the display then moves, the cable, a damp connector or the transmitter input is leaking.

What it puts out, on one panel BNC:

- 0 mV for pH 7, +177.5 mV for pH 4 and -177.5 mV for pH 10 at 25 °C, all within 0.3 mV
- a slope selector for 10, 25 and 40 °C, since transmitters correct for sample temperature
- one ORP level, +475 mV within 1 mV
- source resistance selectable: direct (under 10 k), 100 M or 1 G. Ten percent is plenty.

With 1 G selected, nothing inside the box may shift the output by more than 0.5 mV, which allows about half a picoamp in total from switches, board surface and everything else touching that node. Plant rooms are humid, my fingers are not clean, and the old box reacted to a hand waved over it. After a level change, with a few metres of coax, I expect to wait a couple of seconds, not to watch a slow creep for a minute while some insulator lets go of its charge.

It runs on two AA cells and must float: nothing connects but the BNC. I want at least 200 hours per set, an automatic switch-off after about 15 minutes, and accuracy that holds until a clear low-battery light says otherwise. Static on the BNC pin shouldn't kill it, but remember that protection parts leak too.

No microcontroller or display; just knobs with printed labels. Use it from 5 to 40 °C. The board goes into a hand-sized metal case with controls on the face and the BNC at the top end. I can solder through-hole parts. Which kind of switch goes near the gigohm end, and how leakage is kept off the output, I leave to you.
