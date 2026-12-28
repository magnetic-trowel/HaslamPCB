# Replacement tip preamplifier for a home-built tunnelling microscope

The preamp in our scanning tunnelling microscope, a home-built one of the piezo-buzzer kind, has died. It used an OPA124, which is obsolete. I'd like a proper replacement, also for the two schools that copied the machine.

The board sits in the scan head a centimetre from the tip and turns the tunnelling current into a voltage. Everything goes back to the controller over 50 cm of thin, floppy cable, because a stiff cable carries vibration into the head.

What I need from the current channel:

- 10 pA to 10 nA, either direction, with 10 nA giving a few volts at the controller (its ADC takes ±10 V differential)
- bandwidth (-3 dB) of 5 kHz, no peaking or ringing
- under 2 pA rms of noise in that bandwidth with the tip withdrawn
- zero that stays within 5 pA over an evening at room temperature

I have been using a 100 megohm feedback resistor, but stray capacitance of a third of a picofarad already uses up the bandwidth, so the board itself is part of the circuit.

The same board should pass the bias to the sample. The controller sends ±2 V, and I mostly work around 50 mV. On the old machine the preamp's ground sat about 50 mV away from the controller's, which read as a tunnelling current with no sample in place. The bias the sample sees, relative to the tip, should follow the controller's setting to within 1 mV whatever the two grounds do, with less than 30 µV rms of noise over 5 kHz. The current signal must not pick up the ground difference either. The sample holder and its wire are about 100 pF.

The four quadrant drives and the Z drive for the scanner also arrive on this cable and land on this board, where hair-thin wires take them to the piezo disc. They swing ±10 V and ramp at up to 400 V/s. A hundredth of a picofarad from one of those to the tip is 4 pA of false current that looks just like surface detail. Flux residue does something similar at DC. Any insulator near the tip connection that can flex or hold charge will also turn footsteps into signal.

Tips crash. The input has to survive sitting against the sample at full bias for as long as it takes me to notice, and be back to normal within 10 ms of lifting off.

Power is ±12 V from linear supplies in the controller. Keep the board's total dissipation below 200 mW: warmth in the head makes the tip drift across the sample.

It must be no larger than 32 x 24 mm and light, no more than 8 mm tall on the component side, with two M2 mounting holes. The tip wire attaches at the middle of one short edge and the cable at the opposite one. I can clean and bake the finished board. The head has a grounded metal cover, but mains hum got into the old one through every gap, so a small shield over the input part of this board would be welcome.

Amplifier choice, how the signal is driven down the cable, the cable connector and layer count are up to you. I want parts that will still be on sale in five years. No digital parts on the board, and no switching converters. The controller stays as it is.
