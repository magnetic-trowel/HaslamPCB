# Pocket USB-C headphone dongle with a 4.4 mm balanced socket

Half the headphones that leave my re-cabling bench now have a 4.4 mm balanced plug, and the customer then asks what to plug it into on the train. I want to hand them a finger-sized dongle that hangs off a phone, drives a stubborn 300 ohm pair properly, and is dead quiet with sensitive in-ears.

**What goes in and out.** A USB-C socket on one short end, joined to the phone or laptop by a short detachable cable. On the other short end, a five-contact 4.4 mm socket with the usual wiring: left plus, left minus, right plus, right minus, and ground on the sleeve. No microphone, no 3.5 mm socket, no battery. It has to be a proper USB sound device with its own converter inside. It should work without installing a driver on Android, iPhone, Windows and Mac, and take both the 44.1 and 48 kHz families up to 24-bit/192 kHz in stereo. That needs high-speed USB.

**How loud.**

| Load | What I need |
|---|---|
| 300 ohm over-ears | 4 V RMS between plus and minus, both channels together |
| 16 ohm in-ears | up to 60 mA peak, then limit cleanly |

Neither side of a channel is ground. Each leg swings about 2.8 V either way around zero, and I don't want big capacitors in line with the output, yet the phone's 5 V is all you have.

**How quiet.** Under 3 microvolts of noise between plus and minus, A-weighted, with nothing playing. The last sample I bought hissed, and it also buzzed whenever the phone was hunting for signal: that chopped "dit-dit-dit" from the transmitter coming in on the headphone lead. The phone will be lying against this thing with the lead draped over it, so assume strong transmit bursts at the socket, on any phone band. Whatever makes the amplifier's supply is going to be switching a few millimetres from outputs where microvolts matter.

**Size and heat.** The finished body is 50 x 18 mm and about 12 mm thick, plastic or thin aluminium, not decided yet. The 4.4 mm socket takes a big bite out of that length and most of the thickness, so pick the real part first and build around it. I can buy sockets myself and solder them in if your assembler doesn't stock one.

It lives in a trouser pocket: warm is acceptable, hot is not. At ordinary listening level it should pull under 100 mA from the phone. Flat out into in-ears it can go to 300 mA at 5 V for loud passages. When the phone suspends it, it should properly go to sleep.

**Things that come back to me as repairs.** People push the plug in while music is playing, and the contacts wipe across each other on the way, so any output shorted to any other, or to ground, must do no harm. No thump in the ears when it is plugged into the phone, unplugged, or put to sleep. Static from a wool jumper shouldn't kill it.

Volume comes from the phone; no buttons needed. The choice of USB chip, converter, amplifier and supply scheme is yours. Just check they can really be bought in tens, because several of the popular dongle chips can't.
