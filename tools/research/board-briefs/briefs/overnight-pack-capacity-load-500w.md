# 500 W constant-current load for capacity testing e-bike and tractor packs

Two of our battery testers have failed with a transistor shorted, which leaves a lithium pack discharging with nobody in the building. That is the failure I need designed out. The packs are refurbished traction packs, 24 to 84 V, and each one is signed off with a measured capacity. The hobby testers we bought also stop at small batteries or get confused when a pack's own BMS disconnects.

The operator sets current (0.1 to 10 A), cut-off voltage and start. The load holds that current, backing off so it never exceeds 500 W, and stops at the cut-off or when the BMS opens. A 72 V, 40 Ah tractor pack takes about six hours, so most tests run unattended. I need amp-hours and watt-hours within 1 %, a reading every second on a microSD card, and a small display with a knob. Pack voltage should be sensed separately from the current leads, which are 1.5 m long.

All the energy goes into heat in transistors on this board, bolted to a tunnel heatsink we already use: 0.08 °C/W with its two 24 V, 0.5 A fans running (three-wire, with tach), room up to 35 °C. The transistors can be hand-fitted leaded parts along one edge; the sink is 250 mm long. Please check their ratings for continuous linear operation at 84 V. Most power MOSFETs are characterised for switching, and a part comfortable at 60 W on paper can develop a hot spot and die at that voltage. Every device must carry its share.

When a BMS opens, the pack simply vanishes, and some reconnect by themselves seconds later. The test must be over by then: no current surge on reconnection, no restart without the operator.

A stopped fan, an overheated sink, a hung processor or loss of our 24 V, 3 A supply must each stop the discharge without relying on firmware. If a transistor fails short, something else must still disconnect the pack. Somebody will also connect a pack backwards.

Processor, number of transistors and connectors are your choice. No charging, no cell-level measurements.
