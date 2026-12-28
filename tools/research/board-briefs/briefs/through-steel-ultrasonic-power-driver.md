# Drive board for ultrasonic power through a steel wall

**Purpose.** We fit instruments inside sealed steel tanks where nobody may drill for a cable. A piezo disc glued to the outside of the wall sends ultrasound to a matching disc inside, which powers a sensor. This is the outside board. The inner unit is a separate project.

**Load.** The disc is 38 mm across and 2.5 mm thick, about 5 nF, on up to 1 m of coax. The wall is 10 mm steel. Together they resonate at several frequencies between 750 kHz and 1 MHz, some useful and some not, each perhaps 10 kHz wide. The peaks move by several kilohertz with temperature, and every glue joint is different. The board must sweep the range at start-up, pick the best peak, and follow it while delivering power.

**Output.** Up to 15 W real power into the disc, adjustable, at up to 120 V peak. We need 5 W to arrive inside. At these frequencies the disc is mostly a capacitor, so it circulates 3 A peak or more whatever the real power is. The wall is one of the disc's two electrodes, and it is earthed. The 24 V supply is earthed elsewhere on the plant, and we don't want plant current in the drive circuit.

**Return data.** The inner unit answers at 1 kbit/s, Manchester coded, by switching its load, which changes our drive current by about 1 %. That has to be recovered on the same two wires, during power transfer. Supply ripple or a restless tracking loop looks exactly like data.

**Supply and interface.** 18 to 30 V DC, 2 A maximum. Isolated RS-485 to the plant controller for settings, received data, drive frequency and power. A thermistor on the disc must stop the drive before the glue softens, at about 80 °C.

**Survival.** Cables get cut and discs fall off. An open, shorted or detached disc must not damage the output stage, even at full drive.

**Environment.** Sealed, unventilated box bolted to the tank, -20 to 50 °C ambient. The drive frequency lies in the AM broadcast band, so harmonics and cable radiation matter.

Drive topology, matching, processor and demodulation method are open. Hazardous-area approval is not part of this job.
