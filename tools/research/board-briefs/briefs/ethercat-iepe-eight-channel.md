# EtherCAT vibration node, 8 x IEPE, sampling locked to distributed clocks

**Purpose.** Condition monitoring on a press line. Up to six nodes on one EtherCAT segment, each in a cabinet near its press. Analysis compares phase between presses, so samples from different nodes must line up. Existing free-running nodes drift apart by tens of milliseconds an hour; that is the fault to fix.

**Inputs.** Eight IEPE accelerometers on BNC, coax up to 30 m. Excitation 4 mA constant current per channel, compliance at least 24 V at the connector. Sensor bias is 8 to 12 V with up to ±5 V of signal on top. Pass band 0.5 Hz to 20 kHz. Report open and shorted sensors per channel. Some sensors have their case bonded to the press frame, and the frame sits up to 3 V rms away from the cabinet 0 V, mostly mains harmonics, when the press motor runs.

**Conversion.** 24-bit, all eight channels simultaneous, 51.2 kS/s. Dynamic range 100 dB minimum over the pass band with sources connected and both network ports busy. Channel-to-channel phase within 1° at 10 kHz on one board.

**Timing.** Sample instants on any two nodes within 1 µs of each other, including after a node is power-cycled and rejoins. The sync output of an EtherCAT controller is accurate on average, but individual edges move by nanoseconds to tens of nanoseconds, and that must not cost us the 100 dB. If the network drops, keep sampling on the last good rate and flag it.

**Network.** Two 100BASE-TX ports, in and out, RJ45. Master cycle is 1 ms. 51.2 samples do not fit a cycle evenly, so frames carry 51 or 52 samples per channel plus a count and timestamp: about 1.25 kB of process data each cycle. Node address by rotary switches or stored alias, your call.

**Processor.** Firmware is C, built on the open SOES slave stack, and we know STM32. It moves about 10 Mbit/s of sample data continuously. SWD header. Standard EtherCAT run, error and link LEDs, plus one that shows clock lock.

**Power.** 24 V DC cabinet supply, 18 to 30 V, shared with contactors, reverse connection survivable. Excitation has to hold up at 18 V in. Budget 6 W total.

**Mechanical.** DIN rail housing, 0 to 60 °C, no fan. BNCs along one long edge, network and power on the opposite edge. Length follows from eight BNCs; keep depth under 100 mm.

**Watch.** Converters making the excitation voltage and the logic rails sit on the same board as inputs with a noise floor of a few tens of microvolts. Switching products that alias or beat into the pass band look exactly like a bearing tone, and we will chase them as one.

**Open.** Converter and controller choice, clock architecture, where any isolation goes, filter split between analog and digital. Four layers preferred, six if justified. No sensor TEDS, no local storage.
