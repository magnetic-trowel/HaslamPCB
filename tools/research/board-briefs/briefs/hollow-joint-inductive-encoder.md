# Inductive absolute encoder ring for a hollow robot joint

Limits first, since the housing is already cut.

| Item | Limit |
|---|---|
| Board | round, 88 mm maximum outside diameter |
| Bore | 28 mm clear, for a 25 mm bundle |
| Target | copper on a separate disc, 66 mm maximum diameter, turning with the output |
| Air gap | 1.0 mm nominal, 0.7 to 1.3 mm over tolerance and load |
| Behind the board | motor end plate, aluminium, 3 mm away; no parts on that face |
| Supply | 5 V ±5 % from the joint drive, 200 mA maximum |
| Output | BiSS-C over RS-422, clock up to 2 MHz, 1.5 m cable, 18-bit position |

The board is the sensor. Its own copper forms the excitation and receive windings around the bore. No magnets, because the motor and brake leak field. Electronics and a six-way locking connector live in the outer ring beyond the target, on the target side, 5 mm tall at most. So do four M2.5 screws, equally spaced on an 82 mm circle.

The joint turns a full 360° at up to 60 rpm. The drive needs absolute angle within 100 ms of power-up, without moving. Accuracy ±0.1° after one calibration in the joint, with noise below 0.01° rms. The position loop polls at 10 kHz, and the age of each reading must be constant. Weak signal, open winding or lost position must raise the BiSS error bit, never a plausible wrong angle.

Expect trouble from symmetry. Anything that favours one side of the ring becomes an angle error: winding crossovers, feed lines, a screw, a patch of copper. The end plate is a large conductor and will load the windings. Meanwhile the bundle through the bore carries motor phase leads, 15 A switched at 20 kHz, against receive signals in the millivolts.

How you get an angle both absolute and fine is your decision, as are excitation frequency and processor. The dedicated inductive front-end chips I checked had almost no assembly stock, so choose something obtainable or build it from ordinary parts.

Send the target pattern as a dimensioned drawing; I'll have the disc made. Range is 0 to 70 °C.
