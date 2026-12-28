# Raspberry Pi HAT that listens for bats

You know the bird recogniser running on my Pi 4 in the attic? The same software has bat models now. They need at least 192 kHz sampling and prefer 384, so I'd like a HAT that records one ultrasonic microphone at 384 kS/s, 16 bits, all night, every night.

The microphone is an SPU0410LR5H-QB, a tiny analogue MEMS part, on a carrier in a tube under the eaves. It has three wires: supply (1.5 to 3.6 V, under 0.2 mA), ground and a single-ended output of up to 400 ohms. I have 2 m of thin shielded cable to it. The HAT powers it, amplifies, filters and digitises.

I care about 15 to 120 kHz. The loudest passes should reach about 200 mV rms at the cable. The microphone's own hiss is around 25 µV rms over that band, and I'd like the board to add less than 10. Traffic and wind below 10 kHz shouldn't use up the range, and anything above half the sample rate mustn't fold back onto the bats.

The catch is that this band is where switching regulators live. On a spectrogram a regulator is a bright horizontal line, and the recogniser will happily call it a bat. The Pi's 5 V is full of that, and its 3.3 V isn't much better. The cable has the same trouble, since its shield is also the signal return. No steady tone above 2 µV at the input, please, with the Pi busy and writing to its disk.

Samples should reach the Pi over its I2S pins as an ordinary sound card, with no gaps. I can patch a Linux driver, but I'd rather not write one from nothing. A few gain steps would help, set from software or by jumper.

Standard HAT outline and holes, with the ID memory so it configures itself. Nothing stacks on top. The microphone needs a connector that locks, at the edge away from the USB sockets, and it should survive a static zap from me on a dry night. Choice of converter, clock and supplies is yours.
