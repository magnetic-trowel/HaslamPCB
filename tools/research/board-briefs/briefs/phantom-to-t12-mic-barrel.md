# Barrel adapter: 48 V phantom in, 12 V T-power out

I rescued two old film shotgun mics, the T-powered kind. They still sound lovely, and nothing I own can run them any more. My recorder only does 48 V phantom. Could you design me the little board that goes inside an in-line XLR barrel and sorts that out? I'd like to build four: two for me, two for a friend with the same problem.

One end is a male XLR that plugs into the cable to the recorder. The other is a female XLR that the microphone plugs into. The recorder feeds 48 V, anywhere from 44 to 52, through 6.81 k in each leg. It is only obliged to give me 7 mA, so please live inside that. The mic wants 12 V, give or take 2, between pins 2 and 3 through 180 ohms in each leg, positive on pin 2. It draws about 6 mA. So nearly everything I'm allowed goes to the microphone and there is very little left to run your circuit on. Do check it still regulates with a recorder at the low end of its range.

Here's the catch, and it's why everybody gave up on T-power. With phantom, supply noise lands on both wires equally and cancels. Here the 12 V sits across the audio pair, so any hiss on it *is* audio. The mic maker's manual asks for less than 5 µV of unweighted noise on the feed, and under 2 µV weighted. That's the number I care about most. I record quiet interiors, and if I can hear the adapter there's no point to it.

Audio should go straight through with polarity unchanged: flat within half a dB from 40 Hz to 20 kHz into a normal mic input of 2 k or more, and clean at the volt or so these mics put out when somebody shouts. No gain, no transformer unless you can make a case for one. The recorder must not see any of the 12 V, and it shouldn't be drawing more current from one leg than the other either.

It'll have a rough life. People plug and unplug mics with phantom on, so whatever charge is sitting in there must not go through the recorder's input or the mic. A shorted cable should do no harm for as long as it lasts. On set there are radio mic transmitters, 50 to 100 mW, sometimes in the same bag, and long cables hanging off both ends. I don't want buzzes or chirps from them.

The barrel I bought leaves room for a board about 14 mm wide and 55 mm long, with 7 mm of clearance above it and 4 mm below. It must be one board, wired or soldered to the connectors at each end; tell me which you prefer. The shell is metal and should do some good as a shield. Outdoors means roughly -10 to 45 °C, and damp mornings.

Please mark the board clearly with which end is which, and "T12 MICS ONLY", because 12 V across a dynamic or ribbon mic could ruin it. A few old mics were wired with the polarity reversed; ignore those, mine are both standard. No LED, no switch, no battery. How you make 12 V that quiet on a milliamp is up to you, and two layers ought to be plenty.
