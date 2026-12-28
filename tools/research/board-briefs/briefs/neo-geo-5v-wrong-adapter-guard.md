# Inline guard for a 5 V-only Neo Geo AES

First-generation Neo Geo home consoles feed the power jack straight to the chips. The later model's adapter has a similar 5.5 x 2.1 mm plug and puts out 10 or 11 V. One mix-up kills the console. I repair these and want a matchbox-size guard that lives in the power lead: adapter plugs in, short soldered tail goes to the console.

- **Normal running:** 5 V, 2 A typical, 3 A peak. The console resets below 4.8 V. Lose no more than 50 mV at 3 A between the jack's solder pins and the tail's solder pads, counting both conductors.
- **Over-voltage:** pass anything up to 5.25 V. Be open before the console sees 5.5 V, over part tolerance and 0 to 50 °C. That includes a correct adapter failing mid-game.
- **Reversed polarity:** nothing reaches the console. Correct polarity is centre negative, sleeve positive.
- **Abuse:** old adapters can float well above their label. Survive 20 V of either polarity indefinitely.
- **After a trip:** stay off until unplugged.
- **Indication:** lights that tell good, too high and reversed apart.

No firmware, no buttons.

One warning: hot-plugging rings on the cable's inductance and can briefly look like a much higher voltage. A good supply must not cause a false trip, and the ring must not reach the console.
