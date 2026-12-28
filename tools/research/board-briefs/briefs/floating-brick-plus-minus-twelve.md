# Plus and minus 12 V from a single 24 V brick

You know how every op-amp project and small synth wants plus and minus 12 V, and how the supply always ends up being the worst part of the build? I have a drawer full of 24 V, 3 A desktop bricks. What I'd like is a little board that takes one of those and makes a solid midpoint, so the brick's plus becomes +12 V, its minus becomes -12 V, and the middle is my ground.

I've done the usual versions. Two resistors are hopeless. A rail-splitter chip gives you 20 mA or so. A beefed-up op-amp does work, until the load is lopsided, and mine always is: a row of LEDs and a logic board on the plus side, and next to nothing on the minus. At 1.5 A of difference the linear approach has to burn 18 W, which is a heatsink bigger than the synth. I'd like this one to waste a couple of watts at most and need no fan.

What I'm after:

- Up to 2 A from each side, with any difference between them up to 1.5 A, in either direction. Either side may also be completely unloaded.
- The midpoint within 1% of true centre, so 120 mV, across all of that. If the brick itself is a bit high or low, both rails can follow it.
- Quiet enough for audio. Say under 10 mV peak to peak of switching ripple on each rail, and nothing that whistles or lands in the audio band, even with almost no load. The synth spends its life idling.
- Happy starting into around 1000 µF per rail, with both rails coming up together.

Now the part that scares me. The brick holds 24 V across the pair no matter what. If I slip with a screwdriver and short +12 V to ground, the middle gets dragged up to the plus wire and the -12 V side suddenly sees the full 24. Half my modules have 16 V capacitors on their supply pins. So with one side shorted or badly overloaded, or with the midpoint circuit itself dead, the other side must not go past about 15 V. Shutting everything off is fine. I'd like it to stay off until I unplug the brick, with a light that says it tripped.

One more catch, for anyone else who builds it. The trick only works if the brick's output floats. Some have the negative tied to mains earth, and then connecting the midpoint to an earthed mixer or scope shorts out half the supply. I've checked mine and they float. Please put a clear warning on the board where the brick plugs in, and make sure an earthed one leads to a trip and not to smoke.

The brick has a 5.5 x 2.1 mm plug, centre positive, but I've met one wired the other way round, so survive that too. Output on a three-way screw terminal, plus a light per rail. Somewhere about 50 x 80 mm would suit my cases, with four M3 holes and nothing taller than 25 mm. It lives in a closed plastic box.

I'll be soldering the first one myself, so I'd like to avoid parts whose only pads are underneath, though I'll cope with one if it earns its place. How you make the midpoint and how you catch the fault are yours to choose.
