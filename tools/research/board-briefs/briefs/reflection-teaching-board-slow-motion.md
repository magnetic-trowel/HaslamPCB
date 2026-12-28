# Bench board that shows apprentices what a fast signal does on a wire

My apprentice repair technicians can solder and follow a drawing, and not one of them believes that a plain copper track can ring, echo, or upset the track beside it. I want a board that shows them, on the 100 MHz two-channel scopes we already have.

The trouble is that the show is over in a few nanoseconds and those scopes just smear it. So the board has two jobs. First, make its own sharp step, 300 ps or quicker, and send it down tracks half a metre long, folded up to fit. Second, replay what happened in slow motion: catch one sliver of each repeat, a bit later each time, and give me a trace stretched so that a 50 ns window fills a few milliseconds. That goes out on a BNC, with a second BNC to trigger the scope.

The tracks I want, all 50 ohm unless the lesson is that they aren't:

- a good one, to compare against
- one that crosses a slot cut in the copper underneath
- one with a dead-end branch about 50 mm long
- two running side by side for most of their length, with the idle one viewable at both ends

I want to pick the track, look at the sending end or the far end, and switch the ending: resistor at the start, resistor at the end, the two-resistor split type, or nothing. Switches or jumpers, no menus. Big labels.

What matters is that the good track really is good. If it shows bumps over about 3 % between its two ends, the lesson is lost, and faults next door mustn't show up on it. Same with looking: the pick-off can't put a dent in the signal it is measuring. All told, sharpness on the slow trace should be 450 ps or better, and steady enough that the line doesn't look furry.

Power is any USB-C phone charger. Keep it to 160 x 100 mm so it fits our storage racks. It'll get poked and shorted by accident, so nothing exposed should die from that. How the sampling is done, and whether there is a small processor behind it, is up to you.
