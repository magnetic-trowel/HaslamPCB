# Fog signal and loudhailer that listens through its own horn

In fog on our 11 m sailing boat, usually crewed by two, one person steers and the other watches the radar, so nobody is free to time sound signals, and nobody can hear a reply over the engine. I would like an instrument that does both through the horn already on the mast.

The transducer is a re-entrant horn, 8 ohm, 30 W, reached by 15 m of unshielded two-core cable that shares the mast with a 25 W VHF antenna feed. In transmit it needs the full 30 W, as a synthesised tone or as speech from a fist microphone (electret, with a press-to-talk switch, on a 2 m curly lead). In listen the same horn becomes the microphone. By my estimate a person shouting from 50 m away gives a few tenths of a millivolt at its terminals. The transmit peak on those wires is about 22 V, so the two states differ by roughly 100 dB.

That difference is the instrument problem. I need to be listening within 200 ms of the end of a blast, because a nearby echo or answering hail arrives soon after. The changeover should produce no thump in the cockpit or the horn, and no switching sequence, reset or power failure may put the transmit voltage into the listening amplifier. In listen I care about 300 Hz to 3.4 kHz, with input-referred noise under 2 µV rms over that band with the horn connected. A nearby hail and a distant ship's whistle should both be comfortable to hear. The result goes to a small 8 ohm cockpit speaker at up to 2 W.

The signals, repeated at an interval I can set up to two minutes:

- under power, making way: one prolonged blast
- under power, stopped: two prolonged, about 2 s apart
- sailing: one prolonged, two short

Prolonged is five seconds, short is one. The fundamental should be settable between 250 and 700 Hz to suit the horn. Patterns start at once, and a separate manual horn button must always win over the timer. The controls are a mode knob, a volume knob, the horn button and a few dimmable indicators, all wired to the board from a panel. Hailing pauses the pattern, which then resumes by itself.

Supply is the boat's DC system, and I want one board for both 12 V and 24 V boats: 10 to 32 V in operation, full output throughout. It must survive reversed leads and the usual alternator and windlass transients. Twelve volts cannot make 30 W into 8 ohms directly, so I expect a converter of some kind, and it must not be audible in the listening channel. It can be left on for a whole passage, so waiting should cost less than 1.5 W.

Mast wiring fails. A shorted horn, or either wire touching the grounded mast, must shut the output down without damage and light a fault indicator, and no fault should leave DC across the voice coil.

The board sits in a ventilated plastic case behind the instrument panel, 0 to 50 °C, in salty air, so it will be coated. All wiring should leave along one edge. How you switch between the two states, and what makes the tones, are open. Certification as a ship's whistle, an anchor bell and any network connection are out of scope.
