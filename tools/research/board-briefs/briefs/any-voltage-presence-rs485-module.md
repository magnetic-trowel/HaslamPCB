# Eight-channel voltage-presence module, 5 V to 480 V, RS-485

This module goes in our control panels to tell the PLC whether voltage is present on eight circuits. One day a channel watches a 5 V logic output, the next a 480 VAC motor feeder. The products we can buy want a different model or a plug-in converter for the high end, and sooner or later somebody fits the wrong one. We want the same two terminals to take everything, with no jumper or range setting.

**Field inputs (8)**
- Two terminals per channel, wire 0.2 to 2.5 mm²
- 5 V to 480 V nominal (+10 %), DC in either polarity or 50/60 Hz AC
- On at 4 V and above, DC or AC rms; off at 1.5 V and below
- Draws no more than 1 mA from the circuit being watched
- Steady indication on AC, with no flicker at the zero crossings; changes in the Modbus registers within 100 ms

**Module side**
- 24 VDC supply, 19 to 30 V, shared with contactor coils, 100 mA maximum
- RS-485, two-wire Modbus RTU up to 115.2 kbit/s, 32 modules on up to 500 m of cable, isolated from the 24 V supply as well as from the inputs
- Address set with switches, termination selectable
- One LED per channel, plus power and communication LEDs

**False "on" readings**

This is where our own first attempt failed. An unconnected wire that shares 30 m of multicore with a live 480 V phase picks up about half a milliamp through the cable capacitance, and on a high-impedance input it floats to a hundred volts or more. It has to read off. Allow for 3 nF between the two conductors at 60 Hz. The same channel must still respond to a genuine 4 V source, so a higher threshold is not an answer, and please explain in the design notes how you separate the two cases.

**Isolation**

Neighbouring channels may be on different phases, or one may be on a 5 V circuit that somebody is touching while the next is on 480 V. Treat every channel as a separate 480 V system with overvoltage category III and pollution degree 2: reinforced insulation between channels, and from any channel to the 24 V and RS-485 side. The peak at 480 V plus 10 % is about 750 V, before any surge, which rules out many parts that look suitable. Slots in the board are fine. A failed input component must open quietly, not burn.

**Heat and mechanics**

All eight channels can sit at 480 V indefinitely in a 55 °C panel. Keep each channel below 0.5 W in that state and spread the heat, since the housing is a closed plastic DIN-rail type with no fan. The board can be up to 160 x 110 mm with field terminals along one or both long edges. Supply and RS-485 go on a short edge, away from them. The housing leaves 25 mm above the board.

We will write the firmware, on any small microcontroller you like with a programming header. Because the module only reports status and is not a safety device, nobody will use it to prove a circuit dead; print that on the board. The input circuit, the isolators, whether the sensing powers itself from the input, and the number of layers are for you to decide. We do not need a voltage measurement.
