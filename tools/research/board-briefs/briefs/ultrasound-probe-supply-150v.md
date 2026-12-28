# Supply board for a handheld teaching ultrasound probe

Stacks under our 64-channel transmit/receive board. For phantoms only, never people.

**Input:** USB-C receptacle, 5 V only. Assume 4.4 to 5.5 V after cable drop. It needs a 3 A source; if the port offers less, keep the high voltage off and say so. USB 2.0 high-speed data passes through to the upper board.

**Outputs, on the board-to-board connector:**

| Rail | Load | Ripple, p-p, to 20 MHz |
|---|---|---|
| +HV and -HV, 15 to 75 V, tracking within 1 % | 25 mA average each | 0.1 % |
| +5 V and -5 V analogue | 120 mA each | under 100 uV |
| 1.2 V analogue | 1.6 A | under 100 uV |
| 1.8 V analogue | 1 A | under 100 uV |
| 3.3 V logic | 300 mA | 15 mV |

**Control:** I2C at 3.3 V from the upper board sets the HV level and enables each rail; input current is read back. We also send a 1 MHz clock.

The transmitters fire for about 1 % of the time, up to 5000 bursts a second. HV may droop 1 % during a burst and must recover before the next.

The receivers above are looking for microvolts between 1 and 15 MHz, where converter harmonics fall. Our prototype supply left drifting diagonal lines across the image. Every switcher must run locked to our clock, or a division of it, so leakage stays put. Magnetic pickup counts as much as rail ripple: the receiver chips sit about 6 mm above your board.

**Envelope:** 85 x 42 mm, nothing taller than 5 mm on top, 2 mm underneath. USB on one short end.

**Heat:** 75 % overall efficiency or better at full load. The case is sealed; the underside can press on an aluminium spine through a gap pad. Ten minutes at full load, 25 °C ambient, nothing above 85 °C.

**Safety:** there can be 150 V between the HV rails. A hardware enable line must kill HV regardless of I2C, and both rails must fall below 30 V within a second of shutdown or unplugging.

Topology, start-up order, shielding, layers and the mating connector are yours; the upper board will follow your pinout.
