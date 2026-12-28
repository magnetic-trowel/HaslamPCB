# 12 V lead-acid reconditioner, steady or pulsed

**Purpose.** Club workshop. Members bring mobility-scooter and garden-tractor batteries that never got a full charge. We want the textbook corrective overcharge, plus a pulse mode, to find out whether pulses add anything. No claims on the label.

**Treatment.** Battery arrives already charged. Steady mode: 200 mA ±5 %, terminal voltage allowed to rise to a ceiling, then held there. Ceiling switch-selectable, 15.0 or 16.0 V, ±1 %. Ends at 24 h.

**Pulse mode.** Same average 200 mA, same ceiling, same 24 h, otherwise the comparison is worthless. Pulses about 5 A peak, 50 µs wide, near 800 Hz.

**Supply.** 18 to 24 V DC adapter, 1 A, barrel jack. The adapter must not see the 5 A peaks.

**Battery side.** 1 m leads, ring terminals, screw terminals on the board. Expect reversed connection, connection with adapter off, and leads pulled off mid-pulse. No drain above 1 mA when unpowered.

**Problem 1: the leads.** 5 A edges into a metre of loose wire is a transmitter, and the wire's inductance kicks at every turn-off. There is an AM radio in the workshop and it should stay usable. Nobody has asked for fast edges, only for the charge per pulse. Voltage read at the board during a pulse is not battery voltage; neither the ceiling nor the over-voltage stop below may be fooled by it.

**Problem 2: stopping.** Overcharging makes hydrogen, and a bad cell can run hot. Stop on any of: 24 h elapsed, case temperature 50 °C, terminals above 16.5 V. Probe is an NTC on a 1 m lead taped to the case; probe open or shorted also means stop. Over-temperature and over-voltage must cut the current without relying on firmware. Below 12.4 V at start: refuse, show fault. After a mains interruption stay off; do not begin another 24 h.

**Records.** Voltage, current, temperature and delivered Ah once a minute on a 3.3 V serial header. Our logger is battery powered. Capacity testing is done elsewhere.

**Panel.** Start button, mode switch, ceiling switch, three LEDs: running, finished, fault.

**Build.** Two layers. Plastic box, no fan. Through-hole where a member might have to replace a part. Small micro is fine, your choice. Gel batteries, 6 V and 24 V are out of scope.
