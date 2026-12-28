# Classroom shortwave superhet laid out as its own block diagram

This is an AM shortwave superhet for teaching how receivers work: every block is a visible area of the board, in signal order, with a socket to look at the signal and, on four of them, a switch to spoil it. Students at our radio club's evening classes work in pairs with a 50 MHz oscilloscope. No processor and no single-chip radio: the blocks must be real.

**Receiver**
- Tunes 5.9 to 10 MHz, AM broadcast, 455 kHz intermediate frequency.
- Blocks: preselector, mixer, local oscillator, IF filter, two IF stages, detector, AGC, audio.
- Tuning and preselector peaking are separate knobs. Peaking on the wrong response is one of the lessons.
- 10 µV at the antenna, 30 % modulated, should give 10 dB signal-to-noise and comfortable listening.
- Image rejection of 30 dB or better at 7.2 MHz with the preselector in and peaked. The image is only 910 kHz up, at 8.11 MHz, so it is easy to hear once the preselector is out.
- With AGC on, audio changes by less than 10 dB as the input goes from 10 µV to 10 mV.

**Demonstration switches**
- Preselector in or bypassed.
- IF filter in (about 6 kHz wide) or bypassed.
- Second IF stage in or bypassed.
- AGC automatic or a manual gain knob, with a meter or LED bar showing the control voltage.

**Scope sockets**
- One BNC after each block, plus the oscillator and the AGC line, used with a metre of plain coax into 1 MΩ. We feed up to 10 mV from a generator so the early ones show.
- Plugging in, unplugging or shorting any socket must not shift the tuning or the volume audibly.

**Connections and power**
- Antenna: BNC for a 50 ohm feed or signal generator, and a screw terminal for a few metres of wire. Static must not kill the front end.
- Audio: about 200 mW into an 8 ohm speaker on the board, and a headphone jack that mutes it.
- One 9 V block battery or a 9 V plug-in supply, reversible by mistake without damage. It should work down to 6.5 V and draw under 40 mA with the volume down.

**Build**
- 240 x 160 mm at most, to fit our storage cases, knobs along the front edge.
- Surface-mount is fine, but nothing smaller than 0805 among the discrete parts, and block outlines and signal arrows on the silkscreen. No closed screening cans; the point is to see it.
- Classic IF transformers, air-spaced tuning capacitors and the old mixer chips are hard to buy now. Use parts we can still get for a second batch of twenty.

**Where we expect trouble**
- There is around 90 dB of gain between the antenna and the detector, and every tap, switch and coax lead is a way back to the beginning. Our breadboard version whistled with two scope leads plugged in.
- The detector makes harmonics of 455 kHz, and several of them (the 13th, 5.915 MHz, for one) fall inside the tuning range.
- Eight sets run in one room, and each oscillator sits 455 kHz above its dial setting, which is somebody else's station. Keep what comes back out of the antenna BNC below 0.5 mV into 50 ohms.

Circuit choice for every block is open, including the type of mixer and how the tuning is done.
