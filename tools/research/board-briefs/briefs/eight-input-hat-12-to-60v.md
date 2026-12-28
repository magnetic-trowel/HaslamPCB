# Eight machine inputs for a Raspberry Pi, 12 to 60 V, no jumpers

Our shop has machines from four decades. Some switch 12 V, most 24 V, and two old transfer lines use 48 V that floats up to 60 V. I log limit switches and PLC outputs on Raspberry Pi 4s, and I'm fed up with input boards that need a jumper or a different resistor for each machine.

I want one board that takes any of these on any input. The trouble with a plain resistor: size it for 2.5 mA at 12 V and at 60 V it passes about 13 mA and burns three quarters of a watt. So each input should draw about the same current whatever the voltage, 2 to 3 mA.

**Inputs.** Eight, in two groups of four. All are switched to positive, with a common return per group. The two groups usually belong to different machines, so they are isolated from each other and from the Pi. On by 10 V, off below 3 V, and in between I don't care. Cables run up to 30 m beside contactor wiring. Reversed wiring at 60 V must do no harm.

**Pi side.** A HAT+ with its ID EEPROM, fitted over a Pi 4 on 16 mm spacers. Nothing goes on top of it, so each input can simply have its own GPIO. These are slow signals; seeing a change within 10 ms is plenty. The machines keep switching while the Pi is off.

**Terminals.** Ten wires of up to 1 mm² in pluggable screw blocks along one edge, clear of the Pi's own sockets. I also want a light per input for fault finding with the Pi running.

**Heat.** Even at a steady current, eight inputs at 60 V come to about 1.2 W, up to 0.15 W in each, and a parked machine can hold them on for a whole weekend. The board sits above a warm Pi in a closed cabinet at 45 °C. Spread the heat out, and don't pick tiny parts for the job.

Two layers, please. Whether you use ready-made input chips or build the current limiting from small parts is up to you.
