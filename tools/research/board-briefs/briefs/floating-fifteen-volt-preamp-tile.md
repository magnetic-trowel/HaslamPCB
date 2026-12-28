# Floating ±15 V supply tile for a sensor preamp

I need a small supply module that solders flat onto a preamplifier board like a component. In: 5 V ±5 % from the instrument. Out: +15 V and -15 V, up to 50 mA each, within 3 %, isolated from the input. The two loads are rarely equal.

The preamp's ground belongs to a sensor at the end of a 3 m cable, and it has to float with it. Isolation is there to break the ground loop, not for safety: 500 V DC for a minute is enough.

Noise on each output should be below 100 µV RMS from 20 Hz to 20 kHz at full load. What spoiled the bought modules I tried was the barrier. Every switching edge pushes a little current through the transformer's own capacitance, and its only way home is along my sensor cable, where the preamp sees it. I want no more than 30 pF from input to output in total, and the least switching current through it that you can manage.

Keep switching above 200 kHz. Aim for 70 % efficiency at full load. The rest is heat under a shield can, at up to 50 °C.

At most 25 x 35 mm and 10 mm tall, solderable by hand along its edges, nothing on the underside. A shorted output must not destroy it. Topology is yours; use a catalogue transformer.
