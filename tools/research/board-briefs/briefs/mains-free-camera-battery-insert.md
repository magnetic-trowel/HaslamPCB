# USB-C insert that replaces a camera battery

People who film interviews and church services run out of battery at the worst moment. We want to sell them a dummy battery for the Canon cameras that use LP-E6 family packs. It slides into the battery compartment, a short lead comes out through the notch in the door, and the user plugs in the USB-C charger they already own. The camera then runs all day.

There are plenty of these on sale, and the complaint is always the same: the camera announces an exhausted battery and shuts down in the middle of a take, although the charger is easily big enough. We want ours to be the one that doesn't.

**What the camera takes**

We want 8.0 V at the two power contacts. From our own logging, the camera draws about 0.5 A when idle and 1.5 A while recording. When autofocus, stabiliser and shutter all move together it jumps to 3 A for up to 100 ms, and the jump arrives in tens of microseconds. The voltage at the contacts must stay between 7.7 and 8.3 V through all of that. It must never pass 8.4 V, including when the charger is plugged in, pulled out or changes its mind, because that would put a customer's expensive camera at risk.

**What feeds it**

The lead is 25 cm long, thin enough for the door notch, and ends in a USB-C socket that we buy ready moulded. Its power, ground and CC wires solder to your board. Beyond that socket is the customer's own cable, often two metres and not a good one.

Our first sample asked the charger for 9 V, which looked like enough for an 8 V output. It worked on the bench supply and failed in the field: a charger at the low end of its tolerance, less the loss in the cable and lead at 3 A, left less than 8 V at the board. So please don't count on 9 V. Full performance is needed from any USB PD charger of 30 W or more. With anything weaker, the output should stay off, so that the user finds out before the event and not during it.

**Heat and space**

The shell is sealed plastic and sits inside a camera that is already warm, so take 45 °C as the air around the board. Recording is 12 W continuous, and we'd like no more than 1.2 W lost inside the block. A hot spot against the shell wall is as bad as a high total.

The space inside is 50 x 33 mm and 14 mm high, board included. The lead enters at one short end; the contact springs solder on at the other. There is no fan, no vent and no room for a user control. Audio people will have a microphone preamplifier a few centimetres away, so the converter mustn't start whining or drop into audible bursts at idle current.

**Yours and ours**

We handle the shell, the contacts and getting the camera to recognise the insert. You choose the converter, how it negotiates with the charger, and where the energy for the peaks comes from. No battery cells inside, please, since they complicate shipping. We'd prefer a board that needs no programming at the factory, but we can load a configuration once if it saves space. Expect a few thousand a year, assembled by machine, two layers if that works thermally.
