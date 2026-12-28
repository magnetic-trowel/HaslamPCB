# Wideband 3 A bias tee for an amplifier measurement class

Next term my students will measure real power transistors and MMIC amplifiers on a network analyser, and each bench needs a way to feed supply current into the device through the same coax that carries the signal. The little bias tees we own say 6 GHz on the label, but one gives out below 10 MHz and the others are done at 200 mA. I want one board that covers the whole exercise, 100 kHz to 6 GHz, with up to 3 A at 0 to 28 V.

It has three connections. "RF" is an SMA to the analyser or signal source. "RF + DC" is an SMA to the device under test. "DC" is a two-way terminal or pair of 4 mm posts from a bench supply on about a metre of ordinary leads. Up to 10 W of RF may pass through when we run the larger amplifiers. No controller, nothing to configure.

What I would like to put on the students' data sheet:

| | |
|---|---|
| Insertion loss | under 1 dB from 100 kHz to 3 GHz, under 2 dB at 6 GHz |
| Return loss | 10 dB or better at the two band ends, 15 dB from 1 MHz to 3 GHz |
| Ripple | no notch or bump deeper than 0.5 dB against the smooth trend |
| DC path | under 0.15 ohm from DC terminal to SMA, 3 A continuously at 30 °C room temperature |

These must hold with 3 A flowing. That is the point of lesson two: a choke that looks splendid at zero current can lose most of its inductance at three amps, and the bottom of the band goes with it. Lesson one is that an inductor large enough for 100 kHz stops being an inductor at a couple of megahertz.

Lesson three I would prefer not to teach by accident. Students plug supplies in live, pull them out at full current, and short the output with a loose connector. The DC blocking capacitor then dumps its charge into the RF port, perhaps into an analyser worth more than my car, and the long supply leads ring well past 28 V. Tell me what the RF port sees in each of those cases and keep it as small as the 100 kHz requirement allows. The port should also sit at 0 V in normal use, with no slow build-up from capacitor leakage. Reversed supply leads should do no lasting harm.

On the same board, please put a plain through line with its own two SMAs that matches the RF path in length and construction, so students can measure it and subtract the connectors and laminate. The two must not couple enough to confuse either measurement.

It will be handled by twenty pairs of hands, so nothing on top should be too hot to touch, 60 °C at most, without a fan. Laminate, number of layers and the whole choke arrangement are yours; I can solder a few special parts by hand if the assembler does not stock them, but tell me which.
