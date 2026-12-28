# ISA slot card that shows what a dead PC is doing

A two-digit POST card gives up exactly when I need it. The 286 or 386 on the bench shows no codes, no clue, and with a rail missing the card is as dead as the board. I want one that works regardless.

It plugs into a 16-bit ISA slot, and has to work in an 8-bit slot too, with the extension fingers hanging free. Its power comes only from USB-C, 5 V at 500 mA at most, from a laptop or phone charger. Never from the slot, and it must never feed the slot either. It will sit in boards that are switched off, and I don't want the chipset half alive through its bus pins.

Without a laptop, the card itself should show:

- the current and previous port 80h codes, readable from above
- +5, -5, +12 and -12 V, each measured to 2 % and marked good, bad or missing
- whether the clock is running, and whether reset is stuck

With a laptop, I want the last few thousand bus cycles before the hang (address, data, type of cycle), triggered on an address or a code. I also want a list of every signal that is stuck high, stuck low or never moves. That means watching all 88 or so signal contacts, including interrupts and DMA. Clocks run from 4.77 to 12 MHz. Capture to memory and send afterwards; nothing needs to stream live.

It only listens. It must load the bus no more than an ordinary card, because a marginal board that starts working, or stops, when I plug in the tester has wasted my afternoon. Expect 5 V signals with ugly ringing. A faulty supply may put 16 V on a 12 V rail or the wrong voltage on the 5 V one, and the card should survive to tell me.

The laptop side must be electrically isolated. These boards often run on the bench from odd supplies, and I've lost a USB port already.

Keep it no taller than an old XT card, about 107 mm, and as short as you can. The gold fingers need a proper bevel. Logic, display and memory are your choice, but nothing obsolete.
