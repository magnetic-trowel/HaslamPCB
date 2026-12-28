# 32-wire preamp card for a proportional chamber

The preamps for our university lab's multi-wire chamber sit in a crate two metres away, and we see every pump nearby. Sparks also kill a channel every few weeks. The new card bolts to the chamber and reads 32 wires.

The frame brings the wires out on a single row of pins at 2.54 mm pitch, soldered into the card. They run at +1.8 kV and we test at 2.2 kV. The high voltage arrives on one coaxial lead with an SHV plug, so the card carries the filtering, plus a feed resistor and coupling capacitor per wire. All of that sits beside inputs looking for femtocoulombs, and leakage or corona looks exactly like a particle.

A typical hit is 10 fC over 10 to 100 ns; the largest is 100 fC. Each wire and its pin add about 10 pF. I need pulse height proportional to charge, back within 5 % of baseline 2 µs later. Noise must be under 1 fC rms on the chamber, and half that would be better. The card may pass no more than 2 % of a hit to the next channel. A few femtofarads from an output back to an input will spoil that, or make a channel sing.

Outputs go 3 m to our digitiser on two 34-way, 2.54 mm ribbon headers, sixteen 100 ohm differential pairs each. 100 fC should give about 0.5 V at the far end. Channels should match within 5 % before calibration. I also want a test input for our 50 ohm pulser that puts a known charge into odd or even channels.

When a wire sparks, its full 1.8 kV collapses through the coupling capacitor into the amplifier. The channel must survive that repeatedly, without the protection ruining the noise.

Power is a ±6 V bench supply on a 5 m cable. Stay under 8 W, because warm gas shifts the gain, and no fan: the wires pick up vibration.

Maximum 120 mm wide, since cards sit side by side, and 160 mm deep, outputs opposite the wires. Parts on both sides and six layers are fine. Amplifiers, discrete or integrated, are your choice, but I must be able to buy spares.
