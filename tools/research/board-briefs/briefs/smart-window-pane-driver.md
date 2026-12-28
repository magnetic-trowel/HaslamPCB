# Stand-alone driver for one electrochromic window

The tinting glass in our building works, but the central system is dying and nobody will sell me one spare pane. I want one ceiling-void board per window instead.

Each pane is about 1.5 m² on an existing two-wire lead, 5 to 20 m long and up to 1 ohm in total. A good one logs up to 3.5 V at the glass while changing, about 1.2 V to hold, polarity reversed to clear. Current peaks at 1.5 A, tails away over half an hour, and totals roughly 300 coulombs each way.

- Supply: 24 V DC building feed, 18 to 30 V
- Control: any tint level by Modbus over RS-485, daisy-chained, up to 40 windows, plus a dry-contact wall switch that works when the bus is dead
- Settings: per-pane voltage, current and charge limits, kept through power cuts

More than 4 V on the glass ruins it for good, and must be impossible even if the processor crashes or one part fails. The lead's voltage drop has to be worked out, not sensed at the pane. Set glass voltage within 50 mV at hold, 150 mV at peak current, and count charge within 2 % over a full change so the tint doesn't creep.

If anything looks wrong, let go of the glass and say so on the bus and an LED. Pluggable screw terminals, please: I'm on a ladder.
