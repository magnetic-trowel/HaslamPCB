# NAVTEX receiver, 518 and 490 kHz together

A below-deck receiver for a cruising yacht. It listens to the international and national-language NAVTEX channels at the same time, decodes both, keeps the messages, and hands them to the chart plotter. It stays on around the clock, at anchor and under way.

**Reception**
- 100 baud FSK, 170 Hz shift, centred on 518 kHz and on 490 kHz. Both channels run continuously; one must not blank the other.
- Sensitivity as for ship's equipment: 2 µV EMF from a 50 ohm source with under 4 % character errors.
- A signal 70 dB stronger, more than 3 kHz away, should not spoil a message. Medium-wave broadcasters start just above the band.
- Tuning error under 10 Hz from -10 to +55 °C, with no trimming by the owner.

**Antenna**
- An active whip on the pushpit, 50 ohm, on 15 m of coax with a BNC at the board.
- The board feeds it up the same coax: 9 to 15 V DC, 20 mA. A shorted or waterlogged cable must do no harm, and the receiver should report it.

**Connections**
- NMEA 0183 output to the plotter, 4800 or 38400 baud, isolated from the receiver.
- USB-C to read stored messages and change settings from a laptop, which may be on its own charger.
- LEDs for unread message and fault.

**Storage**
- At least 200 messages of 500 characters per channel, surviving loss of power.

**Power**
- 12 or 24 V house battery, 10 to 32 V, with the usual alternator spikes and an occasional reversed connection.
- Under 0.75 W from 12 V, antenna included.

**The difficulty**
- Boat converters and solar chargers put their switching frequencies and harmonics right on these two channels, and this board can do the same to itself. Its own supply, processor and USB must leave no trace that raises the noise on either channel.
- The coax shield, battery negative, plotter and laptop all sit at different noisy potentials. Interference that travels along the shield will look exactly like signal unless the input is designed for it.

**Left to you**
- Analogue mixing or direct sampling, the processor, the filters, and the supply scheme. No display.
