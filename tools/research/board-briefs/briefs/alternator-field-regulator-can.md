# External alternator regulator that respects alternator temperature

Cooked alternators are the fault I get called to most on cruising boats. Somebody swaps in a big lithium bank, the alternator's internal regulator sees a hungry battery and holds full output, and the machine passes 105 °C in about a quarter of an hour. I want a regulator that replaces the internal one, drives the field winding itself and backs off before the windings suffer.

One board has to serve 12, 24 and 48 V boats, set up in software. Field current is up to 10 A on 12 V machines, 6 A on 24 V and 4 A on 48 V, and it can stay there for hours. The far end of the field is grounded inside the alternator, so the board switches the positive side.

**Connections**

- Alternator positive for power, engine ground, and the field wire, about 2 m
- Two battery sense wires, 5 m, from the battery posts
- A 50 mV, 500 A shunt, also 5 m away. Most boats have it in the battery negative, some in the alternator positive, and I want to support both.
- Two thermistor lugs, one on the alternator case and one on the battery
- One stator tap for speed: roughly 50 Hz to 1.5 kHz, a volt or so before excitation and full bus voltage after
- Ignition on, and a "charging permitted" loop from the battery management system
- CAN, in and out, to share the load between two engines and talk to other chargers
- USB for setup, used from a laptop with the engine running

Battery voltage at the posts should hold within 10 mV on a 12 V system, and in proportion on the others. Current within 1 % of full scale is enough. The difficulty is that engine ground can sit half a volt away from battery negative when the alternator is working hard, and it moves with load. The same board is chopping several amps into a large inductance. My last regulator let that chopping into the sense reading, and the voltage hunted at low engine speed.

Failures matter more to me than features. If the field switch fails short, a sense wire falls off, a thermistor goes open or the processor hangs, the field must end up off. An alternator stuck at full field will destroy a battery and may start a fire. Opening the charging-permitted loop has to kill the field without waiting for firmware.

If a battery disconnects under load, the alternator's stored energy lands on this board. Assume 40 V on a 12 V boat and 100 V on a 48 V one, lasting up to half a second. It has to ride through. Reversed battery leads happen too, and I would like that to cost a fuse at worst.

It goes in a sealed metal box on an engine-room bulkhead: 80 °C air, vibration, salt damp and no airflow. The lid or base can take heat out, so tell me which parts need to touch it. With the ignition off it should draw under 1 mA, since boats sit all winter. All wiring should leave from one side through sealed connectors, with the field and power wires kept apart from the sense pairs.

Processor, connectors, switching frequency and the way you measure the shunt are your call. The charging profile firmware is mine. Petrol engine rooms, which need ignition-protected equipment, are out of scope.
