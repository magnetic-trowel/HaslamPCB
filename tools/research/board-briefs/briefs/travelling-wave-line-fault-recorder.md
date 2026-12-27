# Travelling-wave fault recorder, one per line end

Purpose: locate faults on 60 km rural transmission lines to within one tower span, about 300 m, so the crew drives to the right pole. One unit in the relay room at each end. Each records the first wavefront of a fault and time-stamps it. A server compares the two times. 1 µs of disagreement is 150 m on the ground.

**Signal inputs**
- Three phases, sampled simultaneously, 20 MS/s or faster, 12 bits or better.
- Sensors are split-core clamps around the relay current-transformer secondary wiring. We supply them. Nothing on this board is ever in series with a CT circuit.
- Clamp output: 10 mV per ampere into 50 Ω, flat 2 kHz to 2 MHz, falling at 6 dB per octave below that. Coax, up to 3 m, BNC.
- Wavefronts of interest: 2 mV to 500 mV, either polarity, microsecond rise. Full 50 Hz fault current is still present underneath at up to 35 mV peak.
- Noise below 0.3 mV rms referred to input, over 2 MHz.

**Recording**
- Continuous capture; trigger on the front, not on the 50 Hz.
- Keep 2 ms before and 10 ms after. Hold at least eight records, because auto-reclosing produces several events within seconds. No dead time between them.

**Time**
- Each sample traceable to UTC within 100 ns, input connector to stamp, with GNSS locked. This includes a configurable correction for up to 30 m of antenna cable, which on its own is about 150 ns.
- GNSS lost: error no more than 1 µs after one hour, room temperature moving by 5 °C. Every record carries a lock state and an estimated error.
- Active GNSS antenna on the roof, 3.3 or 5 V bias, SMA. Lightning country.

**Other interfaces**
- 10/100 Ethernet to the station router. Records upload when the link is there and wait when it isn't.
- One isolated input, 88 to 150 V DC, from the breaker trip circuit. Routine switching also launches waves, and this tells us which events were real.
- USB for service. LEDs: power, time lock, record stored.

**Power**
- 24 V DC nominal, 18 to 32 V, from an isolated DIN-rail supply on the station battery. 12 W maximum, including oscillator warm-up.
- Store completed records so they survive a power cut. No battery.

**Environment**
- Relay panel, indoors, -10 to +55 °C, no fan. Ten-year service.
- Board 160 x 100 mm for our existing case. BNCs and SMA on one short edge, everything else on the other.

**Known problems**
- Disconnector switching puts damped bursts of about 1 MHz on every cable in the room, up to 2.5 kV common mode. That is inside our band. Inputs must survive it, and it should not fill the record memory with false events.
- The old unit stamped the trigger interrupt instead of the sample. Its error moved with processor load and we never got it out.
- The frequency reference shares the case with a switching supply and a busy logic device. It drifts when either warms it.

**Open**
- FPGA or another way to move the data, memory type, ADC, oscillator and how it is disciplined, protection scheme. The GNSS receiver is also yours to choose, as long as it can be bought.

**Not included**
- Cellular modem, fault-distance calculation, protection tripping.
