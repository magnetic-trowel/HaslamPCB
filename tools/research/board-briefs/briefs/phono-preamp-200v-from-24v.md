# 200 V plate supply for a valve phono preamp, off a 24 V brick

Customers bring me old valve phono preamps with a burnt-out mains transformer. I'd rather feed the whole thing from a 24 V DC brick than have new ones wound. The two ECC83 heaters go in series straight across the 24 V. I need a board that makes the plate voltage.

It should give 200 V at up to 15 mA. The usual pair takes about 5 mA, but some sets use hungrier valves. The preamp adds roughly 50 µF of its own.

- Wait 30 seconds after power-on for the heaters, then bring the voltage up over about 5 seconds.
- Never go above 250 V, even with no valves fitted.
- After switch-off, or if the brick is yanked, fall below 50 V within 10 seconds.
- Live through a slipped probe shorting the output, charged capacitors and all, and carry on once the short is gone.

The board takes the old transformer's place, 100 x 60 mm at most, about 10 cm from the first valve. That stage is listening to a few millivolts from the cartridge, and its ground is the same 24 V negative yours is. I want under 1 mV rms of ripple and noise on the 200 V at full load, and no added whistle or hiss.

Screw terminals both ends. Mark the live area plainly.
