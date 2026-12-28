# Three-carrier coverage meter for drain pits

Twice now our village flood group has put a battery level logger down a drain pit with a SIM for the wrong network, then had to go back, lift a cast-iron lid and swap it. More pits and pump-house basements are waiting. A phone tells me nothing useful down there because it doesn't use NB-IoT or LTE-M.

I want a box on a rope. It goes into the pit, the lid goes back on, and fifteen minutes later I pull it up and see, for three networks and both technologies, the signal strength and quality, whether it attached, how long that took, and how much energy it cost. Energy matters most: in poor signal the network makes the modem repeat itself, so a site that "works" can still flatten a logger in a year. Sometimes it will stay down overnight, waking hourly.

I've settled on three SIM7080G modems, one per network, each with its own nano-SIM and antenna. One modem switching SIMs won't do, because overnight I want each network to keep its registration and sleep timers as a real logger would. Networks here use the 800, 900 and 1800 MHz bands.

What worries me is fairness. If the middle antenna is simply worse, I'll blame the wrong network. The electrical path from modem to antenna should match within 0.5 dB between channels, and I need a way to plug in a cable and check that. Over the air, in the same spot, I'd like the three within about 3 dB before I apply a correction. A modem transmitting at 21 dBm a few centimetres from another one's antenna will deafen it. I can make the firmware take turns, but the two silent antennas are still sitting there soaking up signal. Internal or external antennas, and how they are arranged, is your call. The box is plastic, and the board can be up to 180 x 95 mm.

The other hard part is the energy reading, separately for each modem. Asleep they draw about 3 µA; transmitting, allow for 600 mA bursts. I'd like 3 % on the energy of an attach and ±1 µA on the sleep current. The burst mustn't sag the modem's supply enough to upset it, whatever you use to measure. My breadboard version claimed 40 µA asleep, and most of that turned out to be creeping in through the serial lines from my 3.3 V processor. The modem's own pins are 1.8 V.

It runs from one protected 3000 mAh lithium cell, charged over USB-C at 1 A or so from any 5 V charger. That has to cover a day of ten pits plus a night. All three modems could burst together overnight, when I'm not controlling them closely.

Pick any processor I can program in C++ over the same USB port. It talks to three modems, reads the current channels fast enough to catch millisecond bursts, writes a microSD card and keeps the time. If it has its own radio, that stays off during measurements. I'll use a small reflective LCD module on a ribbon, plus three buttons I can work in gloves.

It will see 0 to 40 °C and heavy condensation, and it will get knocked against concrete, so nothing tall and wobbly please. SIMs and card can be reached by opening the lid.
