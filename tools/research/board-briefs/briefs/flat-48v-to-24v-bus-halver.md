# Flat 48 V to 24 V bus halver for a robot, 500 W without a big inductor

You know power electronics better than I do, so tell me if I'm being daft. My robot has a 14-cell lithium pack (42 V empty, 58.8 V full) and two 24 V wheel drives I already own and like. The only space left for a converter is a slot between the battery tray and the floor pan: 110 x 60 mm, and 6 mm high. That's 6 mm for everything, board included.

I gave up on a buck converter when every inductor that could take the current was too tall. Then I read about switched-capacitor converters that simply halve the input, with ceramic capacitors carrying the energy across. That suits me. The drives accept 18 to 32 V, so half of whatever the pack happens to be is fine and I don't need regulation.

What it has to do:

- 21 A continuous at the output, which is 500 W at a nominal pack, and 30 A for a second when the robot climbs a ramp.
- At least 97.5 % efficient at full load. That still leaves about 13 W to lose in a slot with no airflow. The aluminium battery tray sits directly above and I can press the board against it through a thermal pad. The tray reaches 45 °C and is bonded to the robot frame, so nothing live may touch it.
- When the drives brake, a few amps come back for a second or so. I'd like that to pass through to the pack.
- Switched off, it should take under 100 µA from the pack, because the robot sometimes sits for a month.

Three things scare me. The first is plugging in: I connect the pack by hand, live, and there's about 2,200 µF inside the two drives plus whatever you put on the board. Without an inductor, only stray resistance limits that current. It has to come up gently every time, including when I bounce the connector or switch off and straight back on. The drives can stay disabled until it says it's ready.

The second is a short on the 24 V side, which I have managed twice already with a loose screw. I want it to shut down and survive without the 60 A pack fuse being the thing that saves it. Latching off is fine.

The third is a fault that puts pack voltage onto the 24 V bus. The drives die at 36 V, and a single failed transistor on your board mustn't take them with it.

I've also been warned that ceramic capacitors lose a good part of their value with 24 to 29 V across them, and here they carry the whole load current as AC. Please size them on what they really are, not what's printed on the reel.

The pack comes in at one short end and the 24 V leaves at the other. Any connector I know is taller than the slot, so wires or copper strip soldered flat is fine. I also need an on/off input and a "ready" output, both 3.3 V logic sharing the pack negative, on something thin.

Switching frequency, controller and transistors are up to you. The ready-made controller chip people recommend for this was out of stock where I order assembled boards, so I'm open to building the function from ordinary gate drivers and a small controller.
