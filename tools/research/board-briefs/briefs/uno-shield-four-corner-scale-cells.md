# Uno shield for a bathroom-scale platform

Dead bathroom scales are full of good load cells, and four under a sheet of plywood make a 200 kg platform for a beehive, a keg or a patient dog. What lets me down is the wiring: twelve thin wires, a blob of solder and a cheap amplifier whose reading wanders.

A shield for the Arduino Uno R3 with one three-pin plug per corner. Each cell is a 50 kg half-bridge, two gauges of about 1 k with a shared middle wire. The four combined give about 1 mV per volt at 200 kg. The board joins the four into one bridge and digitises it. Any cell should work in any corner, each on up to 1 m of wire.

I want 10 readings a second. With a steady dummy bridge plugged in instead of the cells, readings over one minute should stay within a 50 g band. That is about a microvolt. Creep in the cells is my problem.

The Uno's 5 V is ugly. It sits anywhere from 4.6 to 5.1 V depending on USB or barrel jack, and it jumps whenever a relay or a display on the shield above switches. The weight must not jump with it.

Headers have to pass through so another shield can stack on top, plugs reachable from the side, and the USB socket clear. Hand-solderable, two layers, and please print which wire goes where.
