# LED driver to replace a dead CCFL inverter

The CNC machines in our shop have 10.4 inch LCDs lit by fluorescent tubes. The tubes go pink, the inverters burn out, and new ones are hard to find. White LED strips that fit the tube channel are easy to buy. What I can't buy is a driver that drops into the inverter's place and does as the old wiring tells it.

**Where it goes.** The inverter sat in a metal trough along the edge of the panel, on two screws, one at each end. The space is 110 mm long, 18 mm wide and 8 mm high, including connectors. Machine plug at one end, LED plug at the other. The panel's flat video cable runs right over the top, and I don't want patterns creeping across the picture. Inside the cabinet it gets to 60 °C.

**From the machine.** 12 V, give or take 10 %, taken from the same supply as the LCD's own electronics. If that dips when the backlight starts, the screen resets, so please bring it up gently. There's an on/off line, on above 2.5 V and off below 0.8 V, and a brightness line of 0 to 5 V. Some of our machines give full brightness at 5 V and others at 0 V, so I need a jumper or solder link for that. If the brightness wire falls off, I'd rather have a bright screen than a dark one, whichever way the link is set. A six-way locking plug is fine; I'll make adapter leads for the different machines.

**To the LEDs.** One light bar with 27 white LEDs arranged as three strings of nine. They share a common positive, and each string has its own return wire. Every string wants 40 mA at about 29 V. All three must match closely, or one third of the screen looks dim.

**Dimming.** Down to about 5 % and smooth all the way. Operators send me phone pictures of alarm screens, and I don't want dark bands across them. Whether you vary the current or chop it is up to you, as long as it doesn't show in the photo, flicker to the eye or whistle.

**When things break.** Sooner or later an LED goes open, or someone powers it up with the light bar unplugged. The output must not climb until something pops. With one string open the other two should stay lit at their normal current, so the machine can finish its job. A pinched LED wire shorted to the trough shouldn't start smoking either.

The old inverter made hundreds of volts and this one doesn't need to, which is half the attraction. Even so, the board lies in a metal channel, so nothing live on the underside should be able to touch it. There's no fan and hardly any air, so I'd like it to waste no more than about 0.7 W at full brightness.

Two layers and ordinary parts, please. I'll be ordering twenty.
