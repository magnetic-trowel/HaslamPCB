# Low-noise 1 A current driver for mid-infrared quantum cascade lasers

The current driver in our laser gas analysers killed two lasers in a year, at several thousand each. One died when somebody switched off the bench power strip. The other had a loose laser plug: the driver wound itself up to full voltage while the circuit was open and dumped the lot into the laser when contact came back. The replacement must survive both, repeatedly.

These lasers are not like ordinary diodes. They take up to 1 A at 9 to 16 V, which rules out the usual 5 V laser drivers. Both laser leads come to us isolated from the housing, on a 40 cm shielded cable, and the housing is bolted to a grounded optical table.

**What it has to do**

- Source 0 to 1 A into 9 to 16 V, from a 24 V ±5 % desktop supply that is a noisy switcher.
- Current noise no worse than 1.5 µA RMS from 10 Hz to 100 kHz at 1 A. Commercial units halve that.
- Drift under 10 ppm of full scale per °C.
- Modulation input on a coax connector, ±1 V giving ±100 mA, flat to 1 dB from DC to 100 kHz. An earthed function generator puts in a sawtooth of 10 Hz to 1 kHz with a small sine on top.
- Set the current from a PC over USB in steps of 50 µA or finer, and read back actual current, laser voltage and temperature. The PC's ground must not reach the laser circuit.

**Protecting the laser**

A maximum current, set with a screwdriver, that neither the software nor the modulation input can push past, even briefly. A soft start of around 100 ms. A short across the laser whenever the output is off, including when the board has no power. A two-wire interlock loop to the lid switch that drops the output without involving firmware. After any trip it stays off until someone re-arms it, and it says why it tripped.

**The conflict in the middle**

A plain linear stage from 24 V would burn 14 W with a 10 V laser at full current. I want the driver to dissipate under 6 W in total at that point, so some switching looks unavoidable. But the gas signal is an absorption of a few parts in a hundred thousand, detected at the modulation frequency and twice it. Switcher ripple, or its beat with the modulation, shows up as gas that isn't there. Discrete lines in the output current between 1 kHz and 1 MHz should stay under 1 µA. Whatever keeps the heat down must also leave room for the sawtooth, which moves the laser voltage by up to a volt on each ramp.

I have also seen slow drift after each change of current: the part that sheds the heat warms the current-sensing resistor or the reference next to it, and the reading walks for ten minutes.

It bolts to the wall of a 19-inch chassis, natural convection, 10 to 40 °C inside. I'd like the board no larger than 120 x 100 mm, with the laser connector and modulation input at one end and power, USB and interlock at the other. Laser temperature control is a separate unit.
