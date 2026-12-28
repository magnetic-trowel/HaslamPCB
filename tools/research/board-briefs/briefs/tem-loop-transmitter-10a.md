# Loop current transmitter for shallow TEM soundings, 10 A off in 5 µs

**Use.** Field transmitter for a hydrology group mapping aquifers in the top few tens of metres. One wire loop on the ground, one battery, two people, forty stations a day. A separate receiver, already owned, records the ground's decay after each current cut-off. The transmitter sets the timing; the receiver follows.

**Load.** Single-turn square loop, 20 m on a side, 2.5 mm² copper: about 150 µH and 0.55 to 0.65 ohm, with a nanofarad or so of stray capacitance that changes with wet grass. A 10 m loop (about 70 µH, 0.3 ohm) is used on some sites. Up to 3 m of twisted lead between box and loop.

**Waveform.** +10 A, off, -10 A, off, equal quarters. Repetition 25 or 30 Hz, selectable to suit local mains, plus one slower rate at a quarter of that.

- Current flat and settled within 2 ms of turn-on, repeatable to 0.5 % from pulse to pulse and between polarities, over the whole battery range.
- Turn-off from 10 A to zero in 5 µs or less into the 20 m loop, as a straight ramp with a short damped foot, identical in both polarities.
- After the ramp: below 1 mA within 10 µs, below 10 µA from 100 µs until the next pulse. No ringing.

**Why it is hard.** A 5 µs ramp needs about 300 V across the loop, from a circuit that runs on 12 V. Each cut-off returns 7.5 mJ, up to 60 times a second, and it must go somewhere that behaves identically cold and hot. When the clamp lets go, the loop and its stray capacitance want to ring at several hundred kilohertz. Whatever leaks through the bridge afterwards also flows in the loop, and the receiver cannot tell it from the earth. The current regulator is a suspect as well: its ripple decides exactly what current is being cut, and its switching must not reach the loop during the off time.

**Supply.** 12 V lead-acid or LiFePO4 battery, 11.0 to 14.6 V at the terminals under load, 2 m leads with clips. Assume it will be connected backwards. Unregulated, the loop would draw 17 A or more and drift as the wire warms. A 24 Ah battery must last 3 hours of transmitting.

**Signals to the receiver.** Two BNCs, both isolated from the loop and battery; receiver cables are up to 30 m.

- Sync: 5 V logic, edge at the start of each ramp, polarity identifiable, jitter under 20 ns.
- Current monitor: 0.1 V per ampere into high impedance, good enough to digitise the ramp with 100 ns detail. The loop terminals move by hundreds of volts in under a microsecond while this is measuring, and that must not appear in the record.

**Controls.** Start/stop, rate switch, 3 A / 10 A switch, current-in-regulation lamp, fault lamp. No radio.

**Protection.** Loop open, loop shorted, wire pulled off a terminal mid-pulse, battery low: stop and show a fault, no damage. The loop terminals carry hundreds of volts, so they are shrouded and nothing transmits until start is held for a second.

**Environment.** Sealed plastic case, -10 to +45 °C, full sun, dropped occasionally. No vents or fan. An aluminium plate in the lid is available for heat.

**Open.** Regulator type, bridge devices, clamp scheme and voltage, damping, current sensor, controller. The receiver and its coil are out of scope.
