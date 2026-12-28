# Grain flow and elevator speed node for a combine with no yield monitor

Plenty of paid-off combines run well but lack a yield map. This board is the missing sensor. It rides in a sealed box at the head of the clean-grain elevator, where paddles throw grain against a plate on a load cell. It turns that force into a mass-flow figure and sends it over CAN to a display in the cab, about 10 m away.

The physics sets the difficulty. At 20 t/h the grain pushes on the plate with a mean force of only about 17 N. The cell is a 350 ohm full bridge, 100 N rated, 2 mV/V, so with 5 V excitation the full harvest is under 2 mV and a thin crop is a tenth of that. On top sits a pulse for every paddle, 8 to 15 per second depending on engine speed, and structural vibration from the separator and straw chopper that can momentarily swing the cell through its whole rating in either direction. If the front end clips or aliases on that vibration, the average shifts and no later filtering recovers it. Averaging must cover whole paddle periods, whatever the engine speed.

After field calibration the electronics should hold 1 % of reading, averaged over a few seconds, from 2 to 20 t/h. That means errors of the order of a microvolt at the bridge in the thin crop. The zero can be retaken at each headland, but not mid-pass when the box moves from shade to sun.

Connections, all sealed and on the face that points down:

- load cell on 2 m of shielded cable, run alongside machine wiring
- elevator shaft pickup, a three-wire open-collector Hall sensor powered from the board, up to 100 pulses per second, 2 m
- header-height switch closing to chassis, 8 m of ordinary wire
- moisture cell, powered from machine voltage through the board at up to 100 mA, rated for 30 V at most, returning a 5 V square wave between 10 and 200 kHz
- 12 V and CAN on one cable to the cab

CAN is 250 kbit/s with J1939-style 29-bit identifiers. The node may be at the end of the bus or in the middle; choosing should not need a soldering iron. It should send flow, elevator speed, moisture frequency and header state ten times a second. Calibration is multi-point and has to survive power loss. The processor is your choice, with a way to load firmware on the bench.

Supply is the machine's battery line: 9 to 16 V normally, dips to 6 V when cranking (a reset is acceptable, corrupted calibration is not), and someone will jump-start it from 24 V or connect it backwards. The alternator is old and has no internal clamp, so assume an unsuppressed load dump: around 100 V, from a source of an ohm or two, dying away over 400 ms. The board must come through that undamaged, and so must the moisture cell fed through it. A sensor wire chafed through to chassis or to 12 V should not take the node down permanently or stop the CAN bus for others.

Expect -20 to 70 °C inside the box, constant vibration, dust and night condensation. The assembly will be coated.

GPS, mapping and the display are outside this job. How to filter, how to excite and digitise the bridge, and how to survive the surge are yours to settle.
