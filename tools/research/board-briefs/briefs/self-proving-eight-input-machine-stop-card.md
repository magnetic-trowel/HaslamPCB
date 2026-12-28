# Input card for old presses that keeps testing itself

Hi,

Old presses get gate switches, light curtains and floor mats added decades later. I want one card that takes those signals and notices when it can no longer read them. This version is for evaluation ahead of a formal safety assessment and won't guard a machine yet. The direction is Category 2, performance level d.

**What it does**

Eight 24 V inputs, two enable outputs. Each enable holds in one of two contactors in series with the motor. Everything healthy: both on. Any trip: both off within 20 ms. Any internal or wiring fault: both off and latched until someone presses reset, with the reason reported.

**What we'll plug in, over up to 30 m of cable**

| Inputs | Device |
|---|---|
| 2 | light curtain on the same cabinet supply, two powered 24 V outputs |
| 4 | two gate switches, two dry contacts each |
| 2 | safety mat, two conductive plates that touch when stepped on; each plate is a loop with a wire at both ends |

The contacts and the mat need their 24 V from the card. I can fit a resistor at the far end of a contact if that helps tell an open gate from a broken wire. Separately, there is a feedback contact from the contactors and a reset button.

**Proving the inputs**

Every input should be exercised in both directions, all eight within 100 ms, while the machine runs. Catch an input stuck on, stuck off, shorted to 24 V or 0 V, open, or bridged with its neighbour. One solder bridge between two channels must either show up in the test or do no harm.

The curtain blinks its own outputs off for up to 300 µs, about ten times a second, and that must not read as a trip. It also watches them, so if your test pushes voltage back up its wire, it will declare a fault. Off, they leak up to 2 mA, which must still read as off.

**Power and isolation**

The sensor side runs from the cabinet's 24 V, anywhere from 19 to 30 V. The contactors have their own 24 V supply with a separate 0 V, and take up to 0.5 A per output. The card reports to the machine controller over RS-485, on a third ground. Keep the three groups isolated from one another. The cables share trunking with motor drives, so it must survive a 1 kV surge to earth on the field wiring. Somebody will wire 24 V backwards.

**What matters most**

Whatever checks the processor can't depend on the processor, its clock or its supply. If one regulator fails with its input straight through to its output, the enables must still be able to drop. Either enable must also be able to drop with the other one's switch welded shut. Please send a one-page list of faults with the design: what catches each one, and how fast.

**Fitting it in**

It goes in a DIN-rail housing that takes a board up to 120 x 100 mm. Sensor plugs go along one long side; supply, contactors and RS-485 go along the other. No plug may fit the wrong socket. 0 to 55 °C, no fan, and a light per input and enable.

Processor count, test method and filtering are yours. Firmware is ours; leave test points where we can force each fault.

Thanks
