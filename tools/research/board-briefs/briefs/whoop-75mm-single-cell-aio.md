# All-in-one flight board for a 75 mm single-cell racing whoop

Our next ducted indoor quad should fly on our own electronics: flight controller, four brushless motor drives and the control receiver on a single board. Pilots fly three-minute heats in gyms, crash constantly, and judge us on weight and on how clean it feels at full throttle on a dying battery.

**Airframe.** The frame takes the usual whoop pattern, four M2 holes with rubber grommets on a 25.5 mm square, board turned 45 degrees to the direction of flight. Nothing may extend past a 33 x 33 mm square, and the corners need relief so the grommets can move. The battery slides in below, leaving 3 mm under the board; above it we have 5 mm. The bare assembled board, without battery lead and bulk capacitor, should weigh 4.5 g or less. Commercial boards get near 3 g.

**Battery.** One high-voltage lithium polymer cell, 4.35 V fresh, about 450 mAh, plugged in live through a short soldered lead. In a punch-out it sags to 2.8 V at our end of the lead for a second or so, and nothing may reset or lose radio link when that happens. We accept a leaded low-ESR capacitor at the battery pads.

**Motors.** Four sensorless three-phase motors, 0802 size, around 25,000 rpm per volt, 12 magnet poles. Budget 6 A peak each, all four at once for up to two seconds, and about 6 A for the whole aircraft averaged over a flight. There is no heatsink, only prop wash, and none of that while it sits armed on the start block. The drives must run one of the open ESC firmwares (Bluejay or AM32) and take bidirectional DShot from the flight controller, because we filter gyro data using motor speed. Motors plug in on small 3-pin connectors, one near each arm.

**Flight controller.** An STM32 that current Betaflight supports, with the ICM-42688-P gyro on SPI. We have tuned around that gyro and will not change it. Its supply should have under 50 uV peak-to-peak of noise, which is Betaflight's own target. We also need battery voltage and total current measurement, flash for flight logs, USB for configuration (a tiny header with an adapter cable is fine if it saves mass).

**Radio link.** 2.4 GHz ExpressLRS receiver on the board, flashable with the stock project firmware. Range needed is one sports hall. Antenna type is up to you, but it has to survive crashes and will be a few centimetres from a video transmitter on 5.8 GHz.

**Camera and video transmitter.** These are separate units above the board. They need 5 V at 1 A, held up even when the cell is at its lowest, plus a serial port for the on-screen display data. No analogue video on the board.

The part that worries us is that everything is on top of everything else. About 24 A is chopped around the rim while the gyro picks up both supply ripple and mechanical stress from a flexing board. On our last prototype the motors ran hot because gyro noise came back to them as throttle twitches, and it got worse as the battery emptied.

Parts on both sides are expected, and so are more than four layers if the current and the routing justify them. Choice of transistors, gate drive, regulators, processors for the motor drives and side for each block is yours.
