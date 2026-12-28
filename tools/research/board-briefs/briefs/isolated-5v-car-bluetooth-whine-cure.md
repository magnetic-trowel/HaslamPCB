# Isolated 5 V supply to cure alternator whine from a car Bluetooth receiver

Anyone who has fitted a USB-powered Bluetooth receiver to an older car stereo knows the noise: a whine that climbs with engine speed. The receiver takes its ground from the 12 V wiring and again through the audio lead, and alternator current shares the path. Filters rarely cure it. Breaking the loop does.

I want a small module to hide behind the dash. The 12 V accessory feed goes in, a USB-A socket gives 5 V, and there is no DC connection between vehicle ground and USB ground. After that, the audio lead is the receiver's only tie to the car.

**Load.** Most receivers draw 50 to 300 mA in bursts as the radio transmits. A few charge an internal battery, so allow 1 A continuously, with the output inside 4.75 to 5.25 V at the socket.

**Input.** Full output from 9 to 16 V. It may drop out while the engine cranks, provided it comes back cleanly by itself. It must survive a reversed connection and an old-style unclamped load dump, up to 87 V for 0.4 s; switching off during that is fine.

**The catch.** I have tried cheap isolated converters, and they swapped the whine for hiss. Whatever noise current gets across the barrier has one way home, along the audio shield. At light load some also slow down until their switching is itself audible. With the receiver connected but silent, I want less than 100 µV more noise at the stereo's 1 V line input than when the receiver runs from a battery pack, 20 Hz to 20 kHz, at any load from 20 mA up. It shouldn't spoil AM reception either.

The isolation is there for noise, not for shock protection, so don't spend space on mains-grade spacing.

It lives in a closed plastic case of about 70 x 35 x 20 mm, with air around it from -30 to 60 °C, held by cable ties or a screw into whatever metal is handy. That screw must not quietly rejoin the two grounds. Input is a pair of flying leads.

Converter type, transformer, filtering and fusing are yours. An off-the-shelf transformer would be much preferred to a custom one.
