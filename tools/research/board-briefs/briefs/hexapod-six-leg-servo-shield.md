# Uno shield for a 12-servo walking robot

For my robotics project I'm building a six-legged walker with two hobby servos per leg, run by an Arduino Uno R3. With an ordinary 16-channel servo board, one foot caught on a carpet pulls the whole supply down and the robot collapses. I'd like a shield that treats each leg as its own circuit, so five legs keep going when one jams.

**Power.** A separate 6 V supply, good for 10 A, feeds the servos through a connector on the shield. The Uno runs from its own supply, and servo current must never go through its 5 V pin. Lose no more than about a quarter of a volt between the input connector and the servo headers with 10 A shared evenly by the legs. I will plug the supply in backwards at some point.

**Legs.** The servos are MG996R size, about 2.5 A each when stalled at 6 V. A leg starting to move takes 5 A for around 10 ms, which is normal and mustn't trip anything. A leg that keeps drawing more than about 3 A should be cut off within half a second and stay off until my code turns it back on. The code needs to see which leg it was. It also staggers the legs, so they don't all start at once.

One thing caught me out before: a servo with its power off can still be fed through its signal wire. When a leg is cut off, its two signals have to go quiet as well, without waiting for my code to notice.

**Uno side.** Twelve independent 50 Hz servo signals. Leave the serial pins free, since I debug over USB.

**Mechanical.** Uno shield outline, with 12 standard three-pin servo headers grouped and labelled by leg. The Uno's metal USB socket sits underneath, so mind what sticks out below. Two layers.
