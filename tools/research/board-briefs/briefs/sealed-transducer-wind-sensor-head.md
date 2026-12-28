# Mast-head electronics for a rainproof ultrasonic wind sensor

My ultrasonic wind sensor worked well until it rained. The open 40 kHz transducers corroded, and the sealed replacements return about a fortieth of the signal. I need a new board designed around the sealed parts. It measures how long sound takes to cross the wind in each direction, on two axes at right angles.

**Transducers**
- Four sealed 40 kHz piezo cans, 14 mm, each both transmitter and receiver, on 100 mm leads
- Facing pairs 150 mm apart
- With a 12 V drive I received only about 4 mV peak to peak at 245 mm. I expect the new drive to reach tens of volts, within the can's rating.

**Measurement**
- 0 to 40 m/s, any direction, resolving 0.1 m/s
- Zero wind must read below 0.1 m/s from -25 to +50 °C without retrimming
- Four complete readings a second, plus a flag for a blocked or iced path

**Connections**
- One cable down a 10 m mast: 9 to 16 V from a solar battery, and half-duplex RS-485 at up to 115,200 baud
- Under 40 mA average at 12 V
- Nearby lightning induces surges on that cable
- A programming header, used only on the bench

**Mechanical**
- Round board, 60 mm diameter at most, inside the hub where the four arms meet; leads arrive from four sides, the mast cable from below
- Condensation is likely, so I will coat it

**What makes it difficult**
- At 150 mm, 0.1 m/s changes the difference between upwind and downwind travel times by only a quarter of a microsecond. Any delay that differs between channels, or moves with temperature, reads as wind.
- The pulse arrives about 0.4 ms after the burst, on a pin that is itself driven hard on the next shot. Drive leaking through the switching, or a can still ringing, bends the waveform I am timing.
- Locking on to the wrong 40 kHz cycle is an error of roughly 10 m/s.
- My earlier tuned-coil amplifier needed trimming on every unit. I will build twenty, so nothing should need hand adjustment.

The processor, drive circuit and timing method are yours to choose.
