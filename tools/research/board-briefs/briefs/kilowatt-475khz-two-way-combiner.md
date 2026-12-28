# Two-into-one 1 kW combiner for a 475 kHz beacon transmitter

Two identical 500 W amplifier modules, driven in phase, have to become one 1 kW, 50 ohm output in our new medium-frequency transmitter for licensed beacon and data stations. We need the board that joins them. The reason for two modules is availability: these stations are unattended, and if one amplifier dies the other must stay on the air until someone can visit. Half of its 500 W then reaches the antenna and the other half goes into the balance resistor.

**Radio side**

- Two 50 ohm inputs, 500 W carrier each, already filtered to a sine by the modules. One 50 ohm output, 1 kW continuous.
- Fixed at 475 kHz, ±5 kHz. Loss under 0.1 dB, and at least 25 dB of isolation between the inputs into a matched load, so that a failed module doesn't upset the healthy one.
- Antennas drift with weather. The modules fold back above 2:1 SWR, so everything must survive full power at 2:1.

At 1 kW the output is 224 V and 4.5 A RMS, but the current circulating in the capacitors can be larger still, and mismatch adds a third. We tried a lumped Wilkinson on the bench and liked it. If you go that way, note that its two inductors store a lot of energy, and in our mock-up they coupled to each other and warmed the metal lid. Wound parts can be fitted by hand here.

**The balance resistor**

It runs cold for years, then has to take 250 W without warning. We'll use a flange-mount part bolted to the chassis heatsink along one long edge of the board, with its tabs soldered to the board. The heatsink and fans are ours, and keep the flange below 100 °C at 250 W.

**Monitoring**

There is no processor and we don't want one. Measure the power going into the resistor. Neither end of it is grounded, and in normal running both ends sit at roughly 160 V RMS of carrier with almost nothing between them; the detector has to see the difference and ignore the rest.

- Above about 25 W in the resistor, light a 24 V, 100 mA panel lamp within 100 ms and latch it until a front-panel button is pressed. Ordinary module mismatch puts less than 10 W there and must not trip it. We want to trim the threshold at final test.
- If the resistor's flange passes 110 °C, open the transmitter's shutdown loop, a 24 V, 50 mA circuit. It must also open if our supply to this board fails or the sensor lead breaks.

An imbalance alone must never shut the station down.

Monitoring power is 24 V DC from the rack, 20 to 28 V. It shares the board with the kilowatt, so expect carrier on every wire and keep it from producing false alarms.

The board lies flat in a 3U tray with 80 mm of height above it, in moving air at up to 50 °C. Inputs come in on one short edge and the output leaves at the other. Please keep it within 220 x 160 mm. RF connector type, capacitor banks, inductor construction and the detector are your choice. The harmonic filter and antenna tuner are separate units.
