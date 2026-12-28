# 13.8 V radio supply for 6 V positive-earth cars

Forty of our club's cars were built before 1956, and most still have a 6 V battery with its positive post bolted to the body. Members want to fit an ordinary modern radio, or run a phone charger or sat-nav, without converting the car. Modern radios expect 12 V with the negative on their metal case, and that case and the aerial screen touch the same body. Rubber bushes under the radio work until somebody plugs in the aerial.

We'd like a board we can build in batches of twenty and hide behind the dash. It takes minus 6 V from the car and the body as positive, and delivers +13.8 V at 4 A continuous with the body as negative.

The car side is unkind. At our terminals, after two metres of old wiring, expect 5.5 to 7.5 V with the engine running, and full output is needed over all of that. On the starter it sags to about 4 V. Full output may drop out then but must come back by itself. The dynamo and its mechanical regulator throw spikes whenever the cut-out opens. People will connect the battery backwards, and a helpful neighbour will eventually jump-start the car from a 12 V battery and leave it connected for a minute. It must survive all that. Full output at 5.5 V means over 11 A coming in.

Car feed, body and output go on heavy screw or blade terminals. There are two thin wires: one from the ignition switch, and one that gives the radio's switch-on lead 12 V while the ignition is on. The radio keeps its clock and station memory from the heavy output, so with the ignition off, and while the starter is turning, that must still hold 12 V or a little over at up to 10 mA. The converter's own appetite in that state should be under 1 mA, because these cars sit for a month at a time.

What sank the last unit we bought was noise. Our members listen to medium wave, 530 to 1700 kHz, and the aerial lead passes about 10 cm from where this will sit. It put a whistle on every weak station. Ours should be inaudible on a blank part of the dial anywhere in that band, at any load. The supply and body wires run beside the aerial too, so what travels along them matters as much as what radiates. If you choose the switching frequency to help, tell us what it does as the input voltage and load change.

Heat is the other worry. At 88 % efficiency, the least we'd accept at 6 V and full load, it sheds about 7.5 W in still air that can reach 55 °C. We plan a closed aluminium box about 120 x 80 x 35 mm, screwed to the bulkhead, and the board may use it as a heatsink. No fan.

If the output is shorted or a bass-heavy amplifier asks for too much, it should limit and recover without anybody reaching behind the dash. A fuse the owner can replace belongs on the car side. No converter fault may put more than 16 V on the radio.

Everything sold for this job is described as an isolated converter. The body is common to both sides, so we are not certain isolation is needed. We leave that to you, provided you've thought through each single failure.
