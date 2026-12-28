# Rechargeable 9 V block for a shortwave receiver

Every lithium replacement for a 9 V PP3 battery puts its step-up converter on every band of my portable shortwave receiver, right on top of the weak stations I log. I need a board for a block that is no noisier than an alkaline battery, from 150 kHz to 30 MHz.

The finished block must fit the standard envelope, 48.5 x 26.5 x 17.5 mm including the two snaps, holding this board and one bare lithium pouch cell of about 500 mAh, roughly 8 mm thick. Output is 9 V within 5 %, typically 30 mA, never under 15 mA, and up to 100 mA on audio peaks. I expect about five hours at 30 mA. It charges from USB-C in under three hours; I never listen while it charges.

The receiver's ferrite rod and whip are within 5 cm of the block. A smooth output on an oscilloscope therefore proves little: the inductor's stray field and any noise current common to both snaps will get in anyway. My conducted target is every converter product below 10 µV across the terminals in a 9 kHz bandwidth. Light-load bursts are just as bad: they land in the audio.

The radio's switch is the only switch. With it off, the block should draw under 30 µA from the cell, yet be ready within half a second of switching on. How is up to you.
