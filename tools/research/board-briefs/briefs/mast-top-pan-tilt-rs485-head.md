# Pan-tilt controller, mast top, 100 m from the hut

**Need.** Board for a wildlife camera head. Two motors, eight stored views, one cable down the mast. Camera has its own supply and link; ignore it.

**Motors.** Two 12 V brushed worm-gear motors, pan and tilt. 0.8 A each running, 3 A stalled. Both may move together. The worm holds position with power off.

**Feedback.** One potentiometer per axis, 5 kΩ, 300 degrees of travel, on the output shaft. Leads under 300 mm, bundled with the motor wires.

**Supply.** Site decides: 24 V AC, plus or minus 15 %, or 24-30 V DC, either polarity. Same two terminals. High-line AC peaks near 39 V before any surge. The last board used 40 V parts. It lasted until the first storm.

**Cable.** 100 m, one power pair at 1.5 mm² (about 2.3 Ω there and back), one data pair. Both motors stalled would ask for 72 W, more than a 24 V feed can push through that. The board must not brown itself out trying.

**Data.** RS-485, 9600 baud, half duplex, one head per cable. Commands: jog, stop, store view, go to view, report position. The AC transformer has one leg earthed in the hut, and the RS-485 adapter's ground is earthed there too.

**Behaviour.**
- Returns to a stored view within 0.5 degree, including after a power cut. No homing run.
- After a power cut, goes back to the last view by itself.
- Jog stops if the hut goes quiet for one second. A move to a stored view finishes.
- Stall, or a broken potentiometer wire: stop that axis, report it, keep the other one working.

**Box.** Sealed, 120 x 80 x 55 mm, no vent, in the sun. -25 to +50 °C outside. Condensation happens. Pluggable screw terminals, usable with cold hands.

**Surge.** Nearby strikes, not direct hits. Mast is earthed and an earth terminal is available. Power and data both arrive on the long cable, so both need protection.

**Open.** Microcontroller, motor drivers, converter, whether data is isolated. We write the firmware; leave a programming header.
