# Raspberry Pi HAT for four long strings of greenhouse sensors

Our nursery has a 90 m glasshouse with DS18B20 temperature probes on one long cable to a Raspberry Pi 4. Twenty-four probes worked. When we got past thirty and added more cable, readings began to vanish, and one spade through the cable takes out the lot. I want to split it into four cables, each up to 50 m of Cat5 with ten probes along it on short tails, and a HAT that looks after each one separately.

**What I need from it**

- All forty probes read once a minute, with no bad readings I have to filter out by hand.
- Cut or short one cable and the other three carry on. The software should be able to say which cable it was, and whether the 5 V or the data wire is shorted.
- An LED per cable, so whoever is on shift can see the fault.
- A shorted cable must not reset the Pi or need a new fuse. It recovers once mended.

The probes are the three-wire kind: 5 V, data and ground. Each takes up to 1.5 mA while converting, so a full cable needs only about 15 mA. The Pi's 5 V pins feed everything.

The data line is what beats us. Fifty metres of cable is about 2.5 nF, and a probe can only sink about 4 mA, so the usual resistor lifts the line too slowly, and a much smaller one leaves the probe little to spare. The Pi has to read the bit within 15 µs of the start. Its own pins are 3.3 V and must never see the 5 V from the cables, including when the Pi is shut down and only its 5 V rail is alive.

The cables run past vent motors and along a metal frame, and part of one goes outdoors, so expect nearby lightning to get in.

**Fitting it**

Usual HAT outline and all four mounting holes, with the ID EEPROM, to the HAT+ rules. Leave room for a cooler underneath, and don't tie up GPIO pins you don't need. Pluggable screw terminals along one edge. The box is sealed but gets to 50 °C and sometimes sweats.
