# DCF77 phase-modulation time server, PoE, internal ferrite rod

**Request:** one board for a wall box that receives the 77.5 kHz longwave time signal from Mainflingen and serves NTP. Used by building managers and tower-clock restorers in Central Europe, indoors, where no GPS antenna can be fitted.

**Why not a standard receiver module:** those decode the once-per-second amplitude dips, good to milliseconds at best. The carrier also has a pseudo-random phase code: ±15.6°, 512 chips each second, 120 carrier cycles per chip. This board must correlate against it. Amplitude decoding is a fallback only.

**Targets**
- Second edge within 100 µs of UTC, after the user has entered the distance to the transmitter, up to 1000 km away.
- Still decoding at 100 µV/m, the level expected near the 2000 km limit. Under 500 km the field is above 1 mV/m. No overload or manual gain setting between the two.
- Signal lost: drift no more than 20 ms in 24 h, room temperature moving ±5 °C.
- NTP reply timestamps taken in hardware.

**Antenna**
- Ferrite rod, 10 mm diameter, 100 mm long, on this board along the top edge, horizontal. Winding is yours to specify.
- Tuning shifts with temperature and with whatever metal is behind the wall. Needs trimming without opening the box.
- A very sharp resonance is no help here. The phase code occupies about ±650 Hz around the carrier, and any filter delay that moves with tuning moves the second edge with it.
- A rod has a null along its axis, so some walls will be wrong. Provide a terminal for a passive remote rod on up to 10 m of shielded pair.

**Power and network**
- One RJ45: 10/100 Ethernet with 802.3af PoE. No other supply. Stay inside class 1 (3.84 W at the board).

**Other connections**
- Minute contact for a slave-clock driver: isolated solid-state closure, 60 V, 100 mA, on a 2-way screw terminal. No false pulses through a reboot, or the tower clock gains a minute.
- Isolated 1 PPS test output, 5 V logic, on a pin header.
- Small monochrome SPI display on a short ribbon: time, signal quality, network address. Two buttons.

**Processor:** STM32H5 with Ethernet, for existing NTP code. Sampling clock and timekeeping must come from one reference oscillator that firmware can compare with the carrier.

**Main risk: the board receives itself.**
The rod shares a box with a PoE converter, Ethernet, a display and a processor. The load is only about a watt. Our earlier trial used a converter rated at several hundred kilohertz, harmless on paper, and at that light load it still put noise right across the band.
Acceptance: with the rod in place and everything running (network traffic, display updating), noise within ±650 Hz of 77.5 kHz rises by no more than 3 dB compared with the front end alone on a battery. Provide a way to make that comparison.

**Mechanical**
- Plastic wall box. Board up to 160 x 100 mm, 25 mm height above it. RJ45 and terminals on the bottom edge.
- The box itself puts no metal near the rod.
- 0 to 45 °C, no ventilation.

**Open to the designer:** front-end topology, sampling scheme, tuning method, PoE converter type and frequency, oscillator grade.

**Out of scope:** battery backup, GNSS input, Wi-Fi, driving slave clocks directly, enclosure.
