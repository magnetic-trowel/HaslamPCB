# Isolated keypad-bus interface for DSC and Vista alarm panels

Lets owners put their own wired panel on home automation: read status, press keys with their own code. Installs inside the panel's steel can.

**Panel side.** Screw terminals: supply, ground, two bus wires. One board, selectable for either:
- DSC PowerSeries: clock and data, about 12.6 V, 1 kHz clock. Keypads pull data low.
- Honeywell Vista: one wire each way, 2400 and 4800 baud, about 12 V. Keypads drive their wire high.

**Network side.** ESP32-S3 module. Wi-Fi where it works; elsewhere a permanent USB-C cable to the owner's server. Antenna outside the can, on a lead.

**Power.** From the panel's auxiliary output, 10 to 15 V, so it survives a mains outage. Average draw under 60 mA; the battery belongs to the siren. USB may come and go, and must not feed the panel.

**Isolation.** The server is earthed and the panel floats, so nothing conductive may join the two sides. 1 kV test is enough.

The usual optocoupler circuit loads the bus and rounds its edges until keypads misbehave. While listening, I want under 0.5 mA taken from either bus wire and less than 10 µs added delay.

Even if the firmware hangs or reboots, a bus wire held active longer than about 20 ms must be released by hardware. An unpowered board must be invisible to the panel.

Terminals sit beside the 16 V AC and siren wiring; expect miswiring and surges.
