# Eight isolated pedal outputs from one 24 V brick

We build and repair pedalboards for working guitarists. The supply under the board gets kicked, sweated on and blamed for every noise. I want our own: a slim aluminium bar that takes 24 V DC from a certified external adapter and feeds eight pedals, each as though it had a private battery.

| Outputs | Voltage | Continuous current |
|---|---|---|
| 1 to 6 | 9 V fixed | 500 mA |
| 7 and 8 | 9, 12 or 18 V by switch | 500, 375 or 250 mA |

Every output is a 2.1 mm barrel jack, centre negative, as pedals expect. Regulation 3 % from no load to full load. All eight must deliver full power at once, indefinitely: 36 W out. The adapter is 24 V, 2.7 A; we order it with whatever plug suits the inlet you choose, preferably a locking one. Expect it to be hot-plugged, to sag to 21 V on a bad day, and now and then to be the wrong brick, reversed or up to 30 V. It needn't run on those, only survive them and work again afterwards.

Isolation here isn't for safety, the brick does that. It is for noise and for polarity. Players wire a vintage positive-ground fuzz next to a normal pedal, and the patch cable then ties one output's plus to another's minus. They also use an adapter cable to stack two 9 V outputs for an 18 V pedal, and the two halves never start at quite the same moment. Both must simply work. So no output may share anything with another at DC, including through its indicator, its voltage switch, the jack bodies or the case.

Now the part that sends cheap supplies back to the shop. All the isolated grounds get joined again by the audio cables, and whatever switching current slips through the transformers' winding capacitance flows along those cable shields into a pedal with 60 dB of gain. For scale: 30 pF across a barrier with a 24 V square wave at 300 kHz passes about half a milliamp. With all eight running into that same shield it is hopeless. Between any output's negative and any other's, loaded with 50 ohms, I want no more than 5 mV rms at the switching frequency and its harmonics up to 30 MHz. Differential noise on each output at full load: under 100 µV rms from 20 Hz to 20 kHz and under 2 mV rms beyond.

Second noise trap: eight free-running converters differ by a few hundred hertz or a few kilohertz, and distortion pedals turn those differences into whistles that drift as the box warms up. There must be no difference frequency in the audio band under any combination of loads, including outputs that are idle and might otherwise skip pulses. Analogue delays have clocks of their own from around 10 kHz to a few hundred kilohertz, so I'd rather the supply switched above that and stayed put. No spread spectrum.

Abuse, one output at a time: dead shorts for hours, a pedal with 1000 µF at its input, a reversed cable, a charge-pump pedal that gulps current at start-up. The affected output limits, recovers by itself, and its LED on the panel goes from green to red. The other seven should not move by more than 50 mV. The fault lights need to be readable without giving away the isolation.

Heat is what will decide the design. The bar has no fan and no vents, sits upside down under a wooden or aluminium board on a hot stage at 40 °C, and shouldn't exceed 65 °C on the outside. I'd expect 80 % efficiency or better overall, so around 9 W to get rid of at full load.

Mechanically: one board, 280 x 80 mm at most, and nothing taller than 16 mm above it. The eight jacks go along one long side, 30 mm apart or so because right-angle plugs are fat, with LED and, for 7 and 8, a recessed switch beside each. The 24 V inlet is on a short end, next to a DC output that passes the 24 V through to a second unit (up to another 2.7 A when the customer buys the larger 130 W adapter, so the inlet must carry both; fused separately). Pedalboards get dropped, so heavy magnetics need a proper hold on the board.

Use transformers I can order from a catalogue; we're making batches of fifty and can't wind our own. No microcontroller wanted. How many converters, which topology, and how the clock is shared are all yours.
