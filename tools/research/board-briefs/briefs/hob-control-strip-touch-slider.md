# Replacement touch strip for an old four-zone induction hob

The same induction hob keeps turning up at our town's repair café, working apart from its touch control, and the maker no longer sells the part. We want to build about twenty replacements.

The strip lies flat under black glass-ceramic, 4 mm thick, in a space 290 x 45 mm and 15 mm deep. Nothing may poke through the glass. It is unprinted there; we'll add our own legends on top. It needs ten touch keys (four zones, boost, keep warm, pause, timer, lock, off) and a power slider about 70 mm long. Six digits, one per zone plus a two-digit timer, shine up through the glass. Only red gets through it well.

A six-way flat cable with a 2.54 mm IDC socket brings regulated 5 V, 300 mA at most, already isolated from the mains, and a slow 5 V UART to the power board. I've worked out that protocol and will write the code, so any well-documented microcontroller will do. One more wire at 5 V means heating is allowed, at 0 V stop. If your board crashes or loses power, it must read stop; the power board pulls it low when the cable is out.

What matters in a real kitchen:

- Boiled-over soup, a wet cloth or a pan pushed across the strip must never switch a zone on or turn it up.
- Off must work with wet fingers, within half a second. If the off key is so covered that you can't trust it, all zones shut down after a few seconds.
- It must behave the same cold and at 85 °C, which it reaches when the front zones have run for an hour.

The nearest coil winding is 60 mm from the strip and swings several hundred volts at 20 to 50 kHz. Through this glass a finger changes a key by well under a picofarad, so the coil can easily look like a finger. So can the digits as they switch. Even a thin air gap costs a lot of signal, yet the LEDs need somewhere to go.

Key shapes and positions, sensing method and digit construction are yours. Two layers if that's honestly enough; volunteers will fit the finished boards.
