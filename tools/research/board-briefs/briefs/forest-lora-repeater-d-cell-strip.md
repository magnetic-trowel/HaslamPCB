# Five-year power and radio strip for a LoRa repeater in a pipe full of D cells

Solar is no use for a radio repeater on forest tracks where the sun never reaches the ground. My answer is a 40 mm plastic drain pipe strapped to a trunk with 18 alkaline D cells stacked inside. I want to fit it, walk away and come back in five years.

The board sits above the cells in the same pipe. The bore is 36 mm and round, so the board can be 33 mm wide and 120 mm long, with anything tall along the middle. The antenna goes on an SMA at the top end, battery wires at the bottom.

The stack gives about 30 V fresh, and I want to use it down to 16 V. After cold and ageing I reckon on 300 Wh really coming out, which over five years is a bit under 7 mW average for everything. My first one had a cheap converter that burned more doing nothing than the radio did working, and was flat in two months.

What it does:

- Every minute it wakes, listens for 10 seconds, passes on anything it heard, then shuts down. The other radios know the timetable and correct its clock once a day; in between it must stay within two seconds, asleep and cold.
- Traffic is about 100 messages a day, each up to a second on air.
- Once a day it sends its battery voltage.

The radio is LoRa at 869.5 MHz, up to 22 dBm. A ready-made SX1262 module is fine: about 5 mA listening and 120 mA sending, at 3.3 V. Between listening windows I'd like under 20 µA from the battery, counting everything connected to it, even whatever measures the voltage.

If the processor hangs, something separate from it has to cut its power and start it again.

Sooner or later someone will load the cells upside down. That must do no harm.

It will see -15 to 40 °C and the pipe sweats inside. I'll varnish the board, but damp at 30 V can leak as much as the sleeping electronics use, so allow for it. Give me a programming header; the processor is your choice.
