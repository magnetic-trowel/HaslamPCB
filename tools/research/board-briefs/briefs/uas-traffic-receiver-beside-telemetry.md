# Crewed-traffic receiver for a survey drone, 1090 MHz and 869 MHz

**Need.** Our fixed-wing survey aircraft flies beyond line of sight in New Zealand. The autopilot must know about crewed traffic. Powered aircraft mostly transmit ADS-B; many gliders carry only a collision-warning beacon in the 869 MHz band. One board receives both and reports to the autopilot. Receive only.

**Problem.** The same wing carries our telemetry radio: 1 W, frequency hopping, 921 to 928 MHz, transmitting up to half the time. Antennas are about a metre apart. We measured roughly 30 dB between them, so expect 0 dBm of telemetry at each of our inputs. The last receiver we flew was fine on the bench and went deaf whenever the link was busy.

**RF inputs.** Two SMA, 50 ohm, passive antennas, one per band.

- 1090 MHz: on-off pulses 0.5 us wide, 1 Mbit/s pulse position. Decode at -84 dBm or better, and still decode an aircraft passing close at -15 dBm. A weak message arriving a few microseconds after a strong one should not be lost.
- 869.25 MHz: 2-FSK, 100 kbit/s on air, single channel. -100 dBm or better.
- Both figures may degrade by 3 dB at most with a clean 0 dBm carrier anywhere in 921 to 928 MHz on the input. That is the acceptance test. The telemetry radio's own wideband noise is our problem, not yours.

**Autopilot side.** One 6-pin JST-GH in the usual telemetry-port pinout: 5 V, UART at 3.3 V logic, 57600 baud MAVLink, ground. Position and time come back over the same link, so no GNSS here. USB-C for firmware loading and logging raw messages on the bench.

**Power.** From that JST port, 4.7 to 5.4 V with servo and motor-controller noise on it. Keep the total under 250 mA. USB alone must also run the board.

**Processing.** We write the firmware and handle licensing of the glider protocol. The processor has to capture every 1090 MHz message with 100 ns time resolution or better, without gaps, while servicing the 869 MHz receiver and the UART. Which processor is up to you.

**Self-interference.** Everything digital sits centimetres from inputs working near the noise floor. Clock harmonics or converter noise landing in either band will look like poor range, and we will not find it until flight. We would like to be able to fit a shield can over the RF sections.

**Mechanical.** Slides into a wing bay 70 x 35 mm with 12 mm of height. Both SMAs on one short end, JST and USB on the other. Two M2.5 or larger mounting holes. Under 25 g without antennas. -20 to +60 C, vibration, no airflow.

**Indicators.** Power, and one blink per decoded message in each band.

**Not required.** Transmitting anything, a barometer, a display.
