# Little box to split LISN noise into common and differential mode

Can I ask a favour? When a supply of mine fails conducted emissions I never know whether to fix the common-mode choke or the input capacitor. I have two matched 50 ohm LISNs, one in each mains line, and I'd like a passive box that takes both outputs at once and gives me a CM output and a DM output.

Four BNCs, inputs on one side, outputs on the other, in a small die-cast box. No power. 150 kHz to 110 MHz.

What I care about:

- 40 dB rejection of the wrong mode up to 30 MHz, 30 dB up to 110 MHz.
- Each input looks like 50 ohms (20 dB return loss) for either mode, so the LISNs stay honest and I can leave the box in line. The simple circuits people post online get this wrong. I'll put a 50 ohm terminator on whichever output I'm not using.
- Known scale: fed a pure mode, its output sits no more than 6.5 dB below either input, same for both, flat within 1 dB.

The noise can reach 1 V RMS, and there's roughly a third of a volt of 50 Hz leftover on the live side that mustn't upset the cores.

40 dB means the two halves match within about one percent, so winding capacitance and layout are the whole job. Bought transformers or hand-wound, either is fine.
