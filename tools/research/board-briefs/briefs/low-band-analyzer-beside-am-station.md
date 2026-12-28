# Antenna analyzer for 160 metres that shrugs off broadcast stations

I have a tall vertical for 160 metres and several AM broadcast stations nearby, one of them at 1700 kHz. With nothing transmitting on my side, a scope on the open end of the feedline shows 10 V peak to peak by day and more at night. Every handheld analyzer I've borrowed gives nonsense on it, and I'm told some of them blow their bridge diodes. A big high-pass filter, calibrated out, gets me by, but it's useless near the broadcast band, where a friend at a small station needs to measure.

You know RF better than I do, so would you take this on? I'd like a field instrument that measures complex impedance from 100 kHz to 4 MHz with all that on the antenna.

What I'm after:

- R and X (sign included) within 2 % of the impedance magnitude from 10 to 250 ohms, and still useful to 1000 ohms
- that accuracy with 20 V peak to peak of foreign RF on the open feedline, from several stations at once, as long as I'm 20 kHz or more from any carrier
- 1.5 to 2.5 MHz in 100 points, in 10 seconds or so
- about 10 mW into 50 ohms from its own source. More would make the job easier, but I don't want to put a real signal on the broadcast band

By my sums the stations can arrive 14 dB stronger than the test signal, and 2 % accuracy means trusting a reflected signal some 45 dB below it. So we're digging for something about 60 dB under the interference. Narrow filtering deals with a clean carrier, but only if nothing ahead of it bends. If two stations mix in the front end, the product can land right on my measuring frequency and look like antenna. A protection clamp that starts to conduct on peaks would do the same, without my noticing.

It does need protecting. A vertical that isn't grounded collects static, and storms pass nearby, though I'll disconnect when one is close. Connecting a charged antenna shouldn't kill it, and nor should 10 minutes of the stations at that level with the thing switched off.

It should run for 6 hours in the field from lithium cells I can replace, and charge from USB-C. Please watch the power converters. They switch right in the range I'm measuring, and I don't want birdies that look like a resonance. USB also takes the data to a laptop. The laptop and its charger will then be hanging off the same ground as the antenna, and the readings shouldn't change when I plug it in.

For the front panel I want an N connector on the top edge, a colour display of about 3 inches on a ribbon cable that I can read in sunlight, a knob with a push switch, and two buttons. Before a sweep, show me the strength of what's coming in from the antenna, and if a point was overloaded, mark it instead of drawing it. Open, short and load calibration should be stored in the instrument. It'll be hand-held in a metal case, used from -10 to 40 °C, and a calibration should last an afternoon of warming up in the sun.

The sensing method, receiver and signal processing are your call. Four layers is fine. One port is enough.
