# Eight-way leakage logger for finding what trips the RCD

"The RCD goes off about twice a week, no idea why" is the call every electrician dreads. I clamp each circuit with a leakage meter for five minutes, find nothing, and leave. Three visits later it's a freezer heater or a damp outside light. I want a box I can leave in the consumer unit cupboard for a week that tells me which circuit did it.

It has eight current inputs, each from a split-core residual transformer clipped round the live and neutral of one circuit together. The transformers are mine: 1000:1, on 1.5 m screened leads. The load current cancels in the core and what's left is the leakage. A domestic RCD trips at 30 mA or somewhat below, and the standing leakage I care about starts at 50 µA, so you're looking at 50 nA from the transformer while the same cable carries 30 A to a shower. I know the clip-on core won't cancel a load that size perfectly and may be a few hundred microamps out. That's my problem. The electronics shouldn't add to it.

What I need from each channel:

- Leakage from 50 µA to 100 mA RMS, within 5 % or 20 µA, whichever is larger, on a transformer that has been calibrated on that channel.
- The 50 Hz leakage split into the part in step with the mains voltage and the part a quarter cycle ahead. A 1 MΩ insulation fault gives 0.23 mA in step. The 10 nF of filter capacitors in a computer gives 0.72 mA that is perfectly normal. A plain meter only shows the total.
- Total leakage up to 2 kHz as well, since inverters put out plenty above 50 Hz.
- One record per second for a week, plus the actual waveform from half a second before to one second after any sudden jump, for all eight channels together. Up to 300 mA peak it should be a true picture; above that I only need to know it went off the scale.

The split is where I expect you to earn your money. With 2 mA of harmless capacitive leakage, one degree of phase error looks like 35 µA of fault. Keep the in-step figure within 50 µA there. The transformer brings its own phase shift, which depends on what it is loaded with and changes a bit with level, so a constant correction only goes so far. All eight channels and the voltage have to be sampled together.

The voltage comes from a fused lead plugged into a nearby socket, 207 to 253 V, 50 Hz. In a three-phase board I'll tell it which phase each circuit is on and the firmware can rotate the angle. That lead is the only mains on the board, and I'll have a laptop on the USB port while it's live, so I want reinforced insulation between the two, suitable for a distribution board (300 V, CAT III). How the voltage signal crosses is up to you, provided its phase shift is known and doesn't wander with temperature.

Then there's the bad day. A dead short to earth puts maybe 1000 A through a core for up to 100 ms before the breaker clears. That's an amp into an input built for nanoamps. Nothing may be damaged, the other seven channels must keep reading properly, and the one that got hit should be accurate again within a second.

Power is an ordinary 5 V USB-C charger; stay under 500 mA. When the RCD trips, the socket feeding my charger probably goes dead too, at the exact moment I care about. The box has to save that recording and carry on for at least another minute, noting that the mains went away. When power returns it starts logging again by itself with the clock still right. A couple of seconds a day of drift is fine, but it must keep time through a day-long outage.

Records go on a removable memory card, and I want to read them over USB as well. On the box I want two-colour lights, one per circuit: green for connected, red for the one that jumped at the last event. One button to mark a moment and one to clear. No radio, since it lives in a steel cupboard.

It goes in a plastic case about the size of a paperback, so the board should stay within 160 x 100 mm. The eight transformer sockets go along one long side and must be ones that don't pull out when somebody shoves the cupboard door. Mains comes in at one short end, and USB, card and lights go at the other. Temperature 5 to 40 °C, dry. The transformer leads will lie in a bundle next to switched mains cables and lighting dimmers, and the board has its own power converter; keep both out of the readings.

Smooth DC leakage from car chargers and solar inverters is out of scope; my transformers can't see it. It never switches anything off.
