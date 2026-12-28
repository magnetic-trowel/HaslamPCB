# In-line booster for passive ribbon microphones

Nine of our sixty hire microphones have needed a new ribbon in three years, mostly after somebody plugged up with 48 V on or used a damaged cable. The other complaint is that ribbons are too quiet. I want a tube that stays on the microphone and cures both.

**What it does**

Female XLR in, male XLR out, balanced throughout, polarity unchanged, powered only by phantom from the desk. Gain is 25 dB, and I mean 25 dB with a real preamp on the end: anywhere from 1.5 k to 3 kohm of load it must stay within 3 dB of that. We bought some advertised at over 30 dB, and half of it vanished.

The ribbons are 200 to 300 ohm types and sound thin if loaded, so give them at least 3 kohm. The booster's own noise should be no worse than 1.5 nV/√Hz at the input, 20 Hz to 20 kHz. The loudest thing we record gives about 40 mV RMS from the ribbon, which should come through under 0.5 % distortion.

**Phantom**

Feeds are the usual 6.81 kohm per leg. Expect 44 to 52 V at the desk, and an honest 10 mA limit per microphone. The cheaper desks sag, so please draw 6 mA or less. Hum or converter whine on the phantom arrives equally on both signal wires and must not reach the recording.

**Abuse it must survive**

- Plugged and unplugged with phantom on, all day. The pins never make contact together, so one leg gets 48 V before the other.
- Either output leg shorted to shield, or the legs swapped.
- Through all of that, no thump of current through the ribbon. Steady DC across it: a few millivolts at most.
- Up to 100 m of cable, with phones and radio transmitters close by.

**Fit**

The tube is aluminium with a 19 mm bore. The board slides in lengthwise, no more than 15 mm wide and 50 mm long, with the XLR solder cups fixed directly to its two ends. Nothing may stand taller than 4 mm on either face.

Transistors, circuit and biasing are up to you, but we cannot hand-match fifty pairs.
