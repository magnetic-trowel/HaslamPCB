# Panel reader for sheep ear tags, HDX and FDX-B

**What it is.** A reader for electronic ear tags to ISO 11784/11785, used while sheep walk through a narrow race. A wire loop in a plastic panel hangs on the side of the race; the electronics box beside it sends each tag number to a scale indicator and a phone. Flocks have both tag types mixed, so both must work.

**Why this is two readers in one.** Both types use a 134.2 kHz field.

- FDX-B tags answer while the field is on, as a very small amplitude modulation at fc/32, or 4.2 kbit/s, on top of the full carrier.
- HDX tags store energy while the field is on and answer only after it stops, by FSK between about 124 and 134 kHz, for roughly 15 ms.

The usual cycle is 50 ms on and 3 ms off, with the off time stretched to 20 ms when an HDX reply is heard and the on time stretched up to 100 ms to finish an FDX-B read. A sheep at 2 m/s passes the loop in about 0.3 s, so we get only a few attempts.

**Performance.** Reliable reads of either type at 50 cm from the middle of the panel with the tag facing it, and 95 % of tags on walking animals.

**Loop.** Up to 600 x 400 mm, about 27 uH and 0.4 ohm at 134 kHz, on a 3 m lead. We expect around 5 A peak at full power, so over 100 V across it. Steel rails near the panel can move the inductance by 10 %, enough to push it right off tune. An installer without an oscilloscope must be able to correct that, or the reader does it itself. A cut or shorted lead must not damage anything. Field strength must be adjustable.

**The difficult part.** The receiver listens on the same coil that just carried the charging field. It must hear millivolt or smaller HDX replies within 1 ms of the field stopping, and left alone the coil is still ringing louder than that. During FDX-B reads, anything that puts amplitude or phase noise on the carrier looks like tag data, including the battery supply and our own regulators.

**Connections.**

- 12 V battery, 10 to 15 V running. Often the farm vehicle's own, so expect load dump, reversed clips and cranking. A reset while cranking is acceptable; damage is not.
- Loop terminals, two wires, safe against wet fingers.
- RS-232 on a 9-way D socket wired as DCE, 9600 baud, 5 m cable to the scale indicator.
- Bluetooth Low Energy to a phone, with the antenna inside the plastic box.
- Outdoor-readable "tag read" lamp, a loud buzzer and one button.
- USB-C for firmware and logs.

**Power.** Average current no more than 0.8 A at 12 V while reading, for an 8 hour day on 12 Ah.

**Processing.** We would like the decoding in software so it can improve after sale. Keep the last 5000 reads with time through a power cut.

**Environment.** Sealed box, dust, hosing down, -10 to 50 °C, vehicle vibration. Board up to 160 x 100 mm. Loop and battery leave at one end, data at the other.

**Left to the designer.** Drive circuit, how the coil is quietened, tuning method, one shared receive path or two, supplies, layer count. The coil and enclosure are ours. Writing to tags is not needed.
