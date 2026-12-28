# New rotor for a dead spinning-image display

I have a shop display whose spinning blade of LEDs floats a picture in the air. The rotor died and the maker is gone, but the motor, clear guard and power transmitter in the base still work. I want a replacement rotor I can program myself.

The rotor is one PCB, about 205 mm tip to tip, turning at 25 revolutions per second. Both arms carry a line of 2 x 2 mm RGB LEDs of the clocked, two-wire kind, 32 per arm (I can supply them). The rings of one arm should land halfway between those of the other. At 256 columns per turn each column lasts about 156 us, so the data must keep up, and so must the LEDs' own dimming, which on some types is far slower.

Power comes only through the air. The base drives its coil at about 130 kHz with no handshake. My 43 mm ferrite-backed pickup ring fits round the motor flange, 4 mm above the base coil. Rectified, I've measured 9 V loaded and 20 V unloaded, and it gives up at about 7 W. A normal picture averages 5 W in the LEDs, but one bright radial line can pull 2.5 A at 5 V for half a millisecond. That must not reset the processor or shift the colours. An all-white picture may be dimmed.

An ESP32 of some kind should do the rest: Wi-Fi to load pictures while it spins, flash for at least 50 of them, and USB for programming on the bench. A magnet on the base passes under the board once per turn, 30 mm from the centre. The coil's flux must not fool the sensor; a wandering index makes the picture shiver.

This board is also a propeller. At the tips parts feel about 250 g, so nothing tall or heavy goes out there, and my last attempt shook its stand to pieces from imbalance. Aim for balance as built, with trimming at each end. The board bolts to the motor flange with a 5 mm centre hole and four M3 screws on a 16 mm circle, LEDs facing the viewer and the coil behind. Copper close to that coil will steal my 7 W as heat.
