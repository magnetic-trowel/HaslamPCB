# Last-ditch overvoltage guard for a 5 V vintage computer

My 1970s computer runs on a linear supply older than I am: 5 V, 8 A, one big pass transistor between about 10 V of raw DC and boards full of chips nobody makes any more. When that transistor fails it will fail shorted. I want a small board in the 5 V lead that kills the rail before the logic notices, and sacrifices a fuse to do it.

**When it should act.** Normal is 4.75 to 5.25 V. Trip somewhere between 6.0 and 6.4 V, cold or warm (10 to 50 °C). The chips are rated to 7 V absolute maximum, so the rail must never get past that, even when the failure is sudden. Spikes of a few microseconds from the floppy motors must not set it off, and neither must switching on, when the rail climbs slowly from nothing and your circuit is only half awake.

**What it has to swallow.** I first thought of a fat clamp diode, but 8 A at 6 V is 48 W, for as long as the fault lasts. So it should short the rail and stay shorted until I switch off. The raw supply has a 47,000 µF reservoir, which will arrive all at once. After that the transformer can push perhaps 25 A, so the fuse may take a second or so to go. If the regulator is still limiting at 8 A, the fuse may never go at all, and the board has to sit there holding the short for ten minutes without scorching the case.

**In normal use** I can spare 150 mV at 8 A across the whole board, fuse and terminals included.

Screw terminals for 2.5 mm² wire at both ends, a standard fuse I can buy anywhere and change without soldering, and a lamp that tells me the fuse has blown, even though the 5 V rail is dead. I'd also like to prove it works once a year with a bench supply and no computer attached.

Through-hole parts please, two layers, four mounting holes. No microcontroller. Other rails are not its problem.
