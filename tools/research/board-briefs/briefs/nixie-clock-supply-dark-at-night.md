# 175 V supply for a six-tube nixie clock, properly dark at night

My clock kit has six nixie tubes on a front board and the logic behind them. The high voltage currently comes from a bought module that fails without warning, and the tubes glow faintly all night because nobody ever gave it an off switch. I want a small supply board of our own that plugs onto the back of the tube board. Some kit builders will be handling this sort of voltage for the first time.

**Input**

- 12 V DC, within 5 %, from a plug-in adapter that also feeds the logic
- people do push the plug in live, and sooner or later someone uses an adapter with the opposite polarity

**Output**

- 170 to 180 V at any load from nothing to 25 mA. Below 170 V an old tube may refuse to light on a cold morning.
- each lit tube takes about 4 mA, and the load jumps whenever digits change or a tube is blanked. No visible dip in the others.
- at least 80 % efficient at 25 mA, which keeps the loss near 1 W. The case is wood with a few small slots, and the room can be 30 °C.
- a slipped screwdriver from output to ground may blow a fuse, but must not burn anything

**Night switch**

- one 3.3 V logic signal from the clock's microcontroller. High means tubes on. Low, floating or unplugged means off.
- off means the output drops below 50 V within two seconds and stays there. Settling at around 12 V is fine.
- the same two seconds apply when the adapter is pulled out, even with no tubes fitted. Builders unplug the clock and reach straight in.
- the tube board adds up to 2 µF of its own on the high-voltage line, so count that too
- whatever empties the output may not cost more than 50 mW while the clock is running, and the whole board should draw under 1 mA from 12 V when off

**Fit**

- no larger than 60 x 30 mm, nothing taller than 10 mm, on two layers
- it sits about 5 mm behind the tube board. Input and night signal enter on one short edge, high voltage leaves at the other.
- a small light that shows when the output is still above about 50 V would be welcome, if it can be done inside the same 50 mW

**What worries me**

Going from 12 V to 175 V in one small board means some node swings a very long way, very fast, thousands of times a second. The tube wires are high impedance and right in front of it, and unlit digits can pick up enough to show a ghostly glow. The logic board's clock crystal is 20 mm away as well. I'd like neither to notice the supply.

Dust collects in these cases for years, so be generous with the spacing around the high voltage, on the connector as well as the board. Mark the live area so a beginner can see it.

Output and input can share a ground; I don't need isolation. How you make the step up and how you drain the output are yours to pick. Digit drivers and the 3.3 V supply for the logic stay on my boards. Please use parts we can still buy in five years, with nothing hand-wound.
