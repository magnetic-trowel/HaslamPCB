# Pickup and timing board for a watch timing stand

Quiet ladies' movements vanish from my old watch timing machine when the kettle is on, and it picks up a buzz whenever a laptop is plugged into the wall. I service mechanical watches all day, so I'm making a new stand and need the electronics for its head.

The watch sits in a sprung clamp with its crown and case pressed against a metal post. Bonded to that post is an ordinary 20 mm piezo disc, wired with about 5 cm of screened lead. Electrically it is a capacitor of 10 to 20 nF. The board should appear to a computer over USB-C as a standard audio device, mono, 48 kHz, 16 bits or better, with a serial port on the same cable reporting the time of each tick. USB also powers it, at under 100 mA.

Rate is how many seconds a day the watch gains or loses. One second a day is only 11.6 parts per million, so the board's own clock has to be good to 1 ppm between 15 and 30 °C, with a stored correction I can set once by feeding in the 3.3 V pulse per second from a GPS receiver. Times must come from that clock and never from the computer's. Watches tick 5 to 10 times a second.

Amplitude is how far the balance swings, and it is harder. Each tick is really several small sounds. The first is faint, the last can be fifty times louder, and the time between them, around 7 ms on a common 28,800-beat movement, gives the swing. One degree there is about 26 microseconds, so I want each sound's onset placed to 10 microseconds or so. An amplifier that rings, or a filter that smears, puts the first sound in the wrong place. If the loud one overloads the input on a big pocket watch, it has to come back cleanly, long before the next tick 100 ms later.

The useful sound is roughly 3 to 20 kHz. Voices, footsteps and hum lie mostly below that and shouldn't use up the headroom. In that band I'd like the electronics to add no more than 1 microvolt RMS referred to the disc. Gain needs about 40 dB of adjustment, set from the computer or automatically.

The awkward bit is that everything lives together. USB traffic comes in 1 ms bursts, so the supply current wobbles at 1 kHz, and its harmonics fall right across the band I'm listening to. The laptop's switching charger puts its rubbish on the USB ground too, and the metal post, the watch and my hand are all connected to the pickup end. I touch that post all day in a dry workshop, so expect static.

The head tilts through the six positions we test in, so please sense which way it is facing and label the readings, without that sensor's traffic showing up in the sound.

The board fits inside the head, behind the post, so 70 x 40 mm at most and no taller than 12 mm with parts. The piezo lead comes in at one short end and USB leaves at the other. The head is aluminium and can serve as a screen. The pickup is centimetres away and hears vibration as well as voltage.

The microcontroller, converter and amplifier are your choice. I'll write the display software.
