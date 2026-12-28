# PTP to IRIG-B, PPS and 10 MHz converter

Our substations now distribute time over Ethernet, but the older protection relays, fault recorders and frequency counters only understand coax. This unit sits in the relay cabinet, follows the PTP grandmaster on the station network and feeds the old equipment.

**Network and power**
- One 100BASE-TX copper port, PTP slave with hardware timestamps, power utility profile (IEC/IEEE 61850-9-3). All switches in the path are PTP-aware.
- 48 V station battery, 36 to 60 V, floating, with relay-coil surges on it. Under 12 W, including oven warm-up.

**Outputs, all BNC, each isolated from the chassis, the battery and the other outputs (1.5 kV test)**
- Two IRIG-B DC level shift and two 1PPS: 5 V logic, at least 2.5 V into 50 ohms. The code carries year and IEEE C37.118 control bits.
- Two IRIG-B amplitude modulated: 1 kHz carrier, 3 Vpp mark, 10:3 ratio, loads of 600 ohms and up.
- Two 10 MHz sine, 1 Vrms into 50 ohms, -140 dBc/Hz or better at 1 kHz offset, for the counters.
- Coax runs reach 100 m, about half a microsecond of delay, so each output pair needs its own delay setting.

**Timing**
- Locked: within 200 ns of the grandmaster, with the DC-shift and PPS edges within 50 ns of each other at equal delay settings.
- Network lost: under 1 µs of drift in the first hour, after a day of lock and with cabinet air moving no more than 5 °C. That is an average frequency error below 2.8 parts in 10¹⁰.
- The time-quality bits and a dry alarm contact must report holdover and loss of accuracy honestly.

**Where it gets difficult**
- In holdover the oscillator is on its own. A few hundred microvolts of drift on a tuning input, or heat from the supply and line drivers, uses up much of that microsecond. A draught across the oven does the same.
- Ethernet activity and the drivers' once-per-second current steps must not show up on the 10 MHz.

**Mechanical**
- DIN-rail box, convection cooled, -10 to 55 °C. BNCs on the front, power, network and alarm terminals underneath.

Controller, oscillator, isolation scheme and local setup port are yours to choose. No GNSS receiver or web interface.
