# Electronic electroscope that shows plus and minus

Static electricity is the demonstration everybody loves in our hands-on science room, and the part that never quite works is showing which sort of charge you have. The gold-leaf electroscope moves the same way for both. The well-known version with one transistor and one LED is wonderfully sensitive, but it only really understands negative, and after a strong positive charge it sticks.

So I'd like a proper wand. Point it at a rubbed balloon and a blue light comes on for negative. Point it at the hair the balloon was rubbed on and a red one comes on for positive. The light gets brighter as you move closer. On a dry day I want the first glimmer at about 3 m from a well-rubbed balloon and full brightness at about 1 m, and there should be a high and a low sensitivity setting because a Van de Graaff machine is a different animal.

**Zero.** A button sets "nothing here" as the zero. After that it should hold for a full minute with both lights dark while a teacher talks. My own attempt managed about four seconds before one light crept on. I had it on ordinary stripboard with the button wired straight to the input, and breathing on it made things worse. By my estimate the plate collects only a few picocoulombs from a balloon at 3 m, so a leak of a tenth of a picoamp is enough to spoil the minute. The room can reach 70 % humidity. I don't expect good charging then, but I'd like the wand itself not to be the weak link.

**Zaps.** Children will touch the plate, with the balloon and with their fingers, and sparks of 10 kV or more will jump to it. The wand has to survive that all day and work again after a press of the button. Whatever protects the input mustn't leak away the very thing we're measuring, which is where I got stuck.

**Mains.** The room is full of mains wiring, and its field at the plate can be as strong as the balloon's. That must not light the lamps or make them glow both at once. A response within half a second is quick enough.

**The rest**

- Runs from a 9 V block battery, from fresh down to 6.5 V. One should last a school term, say 30 hours of use, with a warning when it's nearly flat.
- An on/off switch, the zero button and the sensitivity switch, all worked by small hands.
- The board slides into a plastic tube of 40 mm inside diameter. The sensing plate is at the front, the lights are just behind it where both child and audience can see them, and the battery is at the back.
- There is no earth wire. A metal band around the handle connects the circuit to the child's hand, so the reading is relative to the child. I accept that shuffling across a carpet will upset it.

No microcontroller, please. I like to show older pupils the board and explain every part. Surface mount is fine, but leave the sensitive part visible, with no metal can over it. Whether the plate is part of the board or a separate disc, and how the zero button does its job without becoming the leak, I leave to you.
