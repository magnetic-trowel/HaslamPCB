# 16 A red/green/blue LED driver for structured-light inspection heads

When the LED driver in one of our optical inspection heads dies, the line stops. The heads project coloured stripe patterns onto parts, each from a DLP light engine with one red, one green and one blue high-power LED, lit one at a time. The present drivers run out at 6 A, get cooked, and give no clue what went wrong. I want a replacement board that a shift electrician can swap in five minutes, with a light that says why it stopped.

**The job.** One LED on at a time, 2 to 16 A, adjustable separately for each colour. The three share a common anode. At full current red sits at about 2.6 to 3.2 V and green and blue at 3.6 to 4.6 V, so the worst case is about 74 W into the LEDs, and the colours can run back to back with almost no rest. The projector controller gives three 3.3 V strobe lines, active high, up to 1000 colour changes a second, with 5 µs between one colour ending and the next starting. Current should be within 5 % of its setting 10 µs after the strobe and never overshoot by more than 10 %. Going from green to red is the nasty one: whatever voltage the green LED needed is still there when red switches on, and red LEDs are what we replace most.

Set currents arrive over I2C at 3.3 V from the same controller. Stay dark until they do. Hold each to 3 %, cold or hot, because drift between colours shows up as false rejects.

**Supply.** A 24 V, 150 W brick on most stations and a 19 V one on the older ones, so 18 to 26 V at the connector. People plug it in live. The integrated drivers I've found stop at 20 V.

**Wiring.** The LEDs are on about 100 mm of heavy lead, bolted at the engine end. I can't shorten it. Cutting 16 A quickly in that much wire makes a voltage kick on every colour change, and I suspect that is what kills the present boards. The strobe and I2C cable is about 300 mm and runs beside the LED leads.

**When things go wrong, go dark.** These must work without any software:

- a strobe stuck on longer than 20 ms, or two strobes on together
- an LED open or shorted
- current flowing when no strobe is on, which is what a failed switch looks like
- LED heatsink above 75 °C, from a 10 k NTC (B 3950) in the engine, or its cable missing
- board too hot
- the guard-door dry contact opening

Faults latch until power is cycled or the controller pulls a 3.3 V reset line low. I'd like one open-drain fault output, and an indicator that tells an electrician which it was without a laptop.

**Where it lives.** Inside the head on an aluminium bracket, 120 x 80 mm available, 20 mm of height above the board, about 1 m/s of air from the engine fan, up to 50 °C in summer. The bracket can take heat from the underside. Power and LED terminals go on one long edge and signals on the other. No connector should be possible to plug in wrongly.

How you do all this is your decision. I'd rather pay for copper than for call-outs.
