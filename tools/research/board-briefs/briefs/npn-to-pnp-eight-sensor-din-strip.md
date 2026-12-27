# Eight-way NPN to PNP sensor converter for a machine refit

We're putting a new controller on a twenty-year-old packing machine. The proximity switches are all three-wire NPN: they pull their signal wire to 0 V when they see metal and leave it floating otherwise. The new input cards want +24 V for on. The sensors are buried in the frame, so I want to convert the signals in the cabinet.

One DIN-rail strip, eight channels. Each sensor gets its own three terminals: +24 V, 0 V and signal. Each channel gives one output that goes to +24 V when its sensor is on. A broken or unplugged signal wire must read as off. One LED per channel, readable with the door open, showing what the output is doing.

**Numbers**

- Cabinet supply is 24 V DC, anywhere from 19 to 30 V, shared with contactors and valves.
- Sensors draw up to 30 mA each. When on, their output can sit as high as 2 V; when off, it can leak 0.5 mA.
- Outputs deliver up to 100 mA, because two of them will also drive small relays.
- The fastest sensor counts teeth at 200 pulses a second.
- Sensor cables run up to 15 m, some of it alongside motor leads.

**What goes wrong in real life**

Cables get crushed and wires land in the wrong hole, usually at 2 a.m. Every signal, output and sensor +24 V terminal must survive +24 V or 0 V put on it until someone notices. +24 V onto a 0 V terminal is the breaker's job. Supply reversed, no damage. If one output or one sensor cable is shorted, the other seven keep working, and the bad channel comes back by itself when the short is cleared. A strip with its supply off must not come alive through 24 V landing on an output.

A short can sit there all weekend, in a closed cabinet at 50 °C.

No microcontroller and nothing to configure. Ordinary parts, two layers, 35 mm rail, screw or spring terminals for 1.5 mm² wire, labelled so I don't need the drawing. Keep it as narrow along the rail as the terminals allow. No isolation needed; everything shares the cabinet 0 V.
