# Featherweight adapter from a 32-channel flex probe to an Omnetics headstage

Our new neural probes end in a flat flex tail, and our amplifiers don't take one. A little passive board has to sit between them, for use in a small neuroscience group. My first attempt was poor: neighbouring channels looked correlated even with the probe in plain saline, and I'm fairly sure the copper was doing it.

**Probe side.** The tail is 36 contacts at 0.5 mm pitch, 0.3 mm thick, contacts facing down, into a flip-lock ZIF. Contacts 1 and 36 are ground, 2 and 35 are reference, and 3 to 34 are recording sites. The sites zigzag: the deepest is on contact 3, the next one up is on 34, then 4, then 33, and so on into the middle.

**Amplifier side.** An Intan 32-channel headstage, 24 x 15 mm and just under a gram. Its connector is an Omnetics A79025 (36 pins, 4 guide posts), and I need the half that mates with it. Looking into the headstage's connector with its amplifier chip facing up:

| Row | Left to right |
|---|---|
| Upper | GND, in23 down to in8, REF |
| Lower | REF, in24 up to in31, in0 up to in7, GND |

I want the deepest site on in0, the next on in1, and so on to the shallowest on in31, so nobody ever has to load a channel map again. Please check for mirroring.

The remap means a lot of traces crossing in almost no area, and that's the crux. The sites are around 1 megohm at 1 kHz, the spikes are tens of microvolts, and the amplifier's own noise is 2.4 uV rms. A single picofarad between two channels already leaks about 0.6 % of one into the other. I'd like the board to add less than 1 pF between any pair, connectors aside. Leakage matters too, because flux left under a connector is a resistor at these impedances.

There's also a bench job. Before surgery we check each electrode, short them all together, or gold-plate them one at a time with microamps of DC. So a bench tool needs to reach all 32 channels plus reference and ground without using up the amplifier connector. I'd imagined a tiny card edge, but it could be pads for a pogo jig or a tab we snap off afterwards. Whatever you choose, remember it hangs extra copper on every channel during the real recording.

Half of us tie reference to ground and half don't, so we've taken the reference jumper off the headstages and want a link here instead, changed with an ordinary iron and readable by eye.

It rides on a freely moving animal, so weight is everything: 1.5 g complete with both connectors, and no larger than 24 x 18 mm once any snap-off part is gone. People will still mate and unmate that Omnetics with cold fingers, so the joints mustn't be all that holds it on. We normally fix the board down with a dab of dental acrylic, so give that something to grip away from the contacts.

There's no power on it and no chips. Layer count and board thickness are up to you, and I'd pay for more layers if they really help, but thickness is grams. I'll buy the Omnetics parts and solder them myself.
