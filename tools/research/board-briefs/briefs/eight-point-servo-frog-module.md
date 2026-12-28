# Eight servo points under a model railway, without the twitch

Club layout, N and OO, micro servos as slow point motors. At every switch-on a few servos jump and a train ends up on the floor. I want one module per baseboard that doesn't.

- Eight SG90-size servos on standard three-pin plugs, leads up to 2 m. About 0.5 A moving, 2 A at worst.
- One push button and two lamps per point, on a panel 2 m away. Throw takes about 3 seconds. Only one point moves at a time; further presses queue.
- Each point's frog (the metal crossing in the rails) changes polarity halfway through the throw. Relay contacts, 5 A, isolated from everything else.
- Input 12-16 V AC or DC. Our old transformers reach 18 V AC unloaded.
- End positions set at the module, no laptop.

**The twitch.** Power up, power down and brown-out must cause no movement beyond what a bare servo makes on its own when fed. A servo with its supply off can still be fed through its signal wire. After any power cut, points, lamps and frogs must still agree, including when the cut came mid-throw; finishing that throw slowly on return is fine.

**Heat.** It sits under a baseboard for an eight-hour show, no fan. Eight relays held in all day is warmth and current I'd rather avoid.

Screw terminals for track and power. Processor and relay type are yours.
