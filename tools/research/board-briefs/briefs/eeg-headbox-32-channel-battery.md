# 32-channel EEG headbox that runs on a battery

You've done far more low-level analogue than I have, so I'd like you to do this one properly. Our small group (two hobbyists and a university psychology lab) has outgrown a 16-channel open EEG board. We want 32 scalp channels in one box on a belt, streaming to a laptop over Wi-Fi. It's for research and tinkering, not diagnosis, and it won't be sold as a medical device.

The cap comes in on a 34-way, 0.1 inch ribbon header: 32 electrodes, one reference and one bias electrode. That uses every pin, so nothing is left for shields. We'll wire the cap to whatever pin order you choose. Electrodes are wet Ag/AgCl, usually 5 to 20 kohm, and can sit up to 300 mV DC away from the reference.

Our software already talks to the ADS1299, so please use four of the eight-channel version, sampling at 250, 500 or 1000 samples per second. They have to behave as one 32-channel converter. We subtract channels from each other in software, and a sample of skew, or a slightly different reference on one chip, leaves mains hum behind that we can't remove. All 32 share the one reference electrode, there is only one bias electrode, and it should work from the common signal of the whole head. I also want to see which electrodes have come loose, including the reference, while recording.

With the inputs shorted I'd like less than 0.5 uV rms from 0.5 to 100 Hz on every channel, and I mean with Wi-Fi streaming. Here's what worries me: the radio takes over 300 mA in bursts, and access-point beacons come about ten times a second. That's right in the alpha band, so supply dips there would look like a relaxed subject.

The processor is an ESP32-S3 module. Besides Wi-Fi it should write everything to a microSD card, so a dropout doesn't cost us a session. That's roughly 860 kbit/s of converter data, which is no strain, but the card's write current is another lump on the battery.

Power is a single 2000 mAh protected lithium pouch cell on a lead. I need 8 hours at 1000 samples per second. Charging and firmware loading go through USB-C, and this is the one rule I won't bend: nobody may be connected to the cap while the box is connected to a charger or computer. Make that impossible in hardware or mechanically, not a matter of firmware or a label. You choose how.

There's also an event marker input from the stimulus computer, a 5 V logic pulse on a 3.5 mm jack. That computer is plugged into the mains, so isolate the input as a safety barrier, and get the marker into the data within one sample.

Think about what a dead chip could push through an electrode, too. More series resistance is safer but noisier, so pick a compromise and tell me the worst-case current. People will also arrive charged up from the carpet and touch the cap leads.

The enclosure is plastic and pocket-sized, so keep the board within 100 x 70 mm. The cap cable enters at one short end and I'd expect the antenna at the other. A power button, a couple of status LEDs and a battery level reading are plenty. Four layers is fine. Skip accelerometers, displays and Bluetooth extras.
