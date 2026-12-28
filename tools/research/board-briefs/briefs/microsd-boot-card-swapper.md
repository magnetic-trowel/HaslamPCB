# Remote microSD swapper that keeps up with fast boot cards

Every night a shelf of embedded Linux boards gets a fresh image. The gadget that used to move the boot card between the build server and the board under test has died, and it was never happy with newer processors anyway: anything that ran the card at DDR50 or SDR104 threw read errors at random. I'd like a better one.

Mechanically it is a card with a body on the end. One end is a microSD-shaped tongue that goes into the target's slot. The body stays outside, holds the real microSD card in a push-push socket, and has a USB-C connector facing away from the target. From the server, over that one USB 2.0 cable, I want to hand the card to the target or to the server, where it shows up as an ordinary USB drive. A Linux command-line tool will do the switching. About 20 MB/s when writing an image is plenty.

Towards the target it should be as close to invisible as you can get it. SDR104 is the goal: 208 MHz clock, four data lines and a command line, 1.8 V signalling after the card starts at 3.3 V. We are adding a tongue, a switch and a second connector to every line of a bus meant for a card sitting directly in its slot. Hosts do tune their sampling point, which forgives some delay, but not ringing, skew or a pile of capacitance. If a particular target can't manage it I can cap that one at SDR50 (100 MHz), so that is the floor.

Power is where I got bitten before:

- Once a card has gone to 1.8 V signalling, only a power cycle brings it back to 3.3 V. Its supply has to drop below 0.5 V for at least a millisecond, on every handover and every time the target switches off its own slot. A card half-powered through its data pins doesn't count as off.
- The target may be dead while USB is live, or the other way round. Neither may feed the other through the signal lines or the card supply.
- With no USB cable plugged in, it should just behave like the card being in the slot, running off the target's 3.3 V.

A card can pull a few hundred milliamps while writing. USB is a normal 500 mA port and has to run everything on the board plus the card when the server has it.

I'd also like two open-drain outputs on a small header, controlled over USB, good to 5 V and 50 mA. Those go to the target's reset and boot-select pins, because most boards don't notice that a card has changed until they are reset. Two LEDs, one showing who has the card and one for activity.

The tongue has to follow the microSD outline: 11 mm wide, contacts in the standard positions, roughly 0.7 mm thick where the slot grips, which means picking a stock board thickness and living with it on the whole board. Nothing can be mounted on the part that goes into the slot. Keep the body light and not much wider than 25 mm, since the slot is all that holds it up. Gold on the contacts, for a few hundred insertions.

Card reader chip, signal switches and how the USB side is arranged are up to you. No case, just heat-shrink.
