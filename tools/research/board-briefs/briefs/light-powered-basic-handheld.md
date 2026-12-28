# A pocket BASIC computer with no battery that carries on where it stopped

Donated tablets don't last in village schools where the mains is on when it feels like it. At the few I visit they have died one by one as their batteries went. So I want to build a small programmable computer, like the ones I learned on, that has no battery at all. Solar cells on the face, a reflective screen, 30 keys, a BASIC interpreter. A child types in a program, runs it, and if somebody's sleeve covers the cells and it dies, it comes back on the same line of the same program when the light returns. No boot screen, no lost work, ever.

I did some sums and they frightened me, so please check my thinking.

The cells will be glass amorphous silicon ones, the calculator kind, glued to the front and wired to the board. I have room for about 55 cm². The maker's table says that size gives 84 µA at 3.0 V under 200 lux of fluorescent light, so about 250 µW, and I'd guess 600 µW at 500 lux. That's before the harvester takes its cut. Open circuit they sit near 5 V indoors and could pass 6 V in full sun, where they'd also give hundreds of times the current. Kids will leave it on a windowsill, and that mustn't hurt it.

For the screen I like the Sharp 2.7 inch memory LCD, LS027B7DH01A or similar, 400 x 240, on its flat cable. It holds a still picture on around 50 µW. The catch is that it wants 5 V for the panel but 3 V logic, so the cost of making that 5 V counts too.

For the brain I'd use an MSP430FR5994, because its memory is FRAM and I already have the interpreter half ported. Flat out at 8 MHz it burns around 3 mW, over ten times what the cells give in a dim room, so it has to nap most of the time and work in sips. What I'm hoping for:

- at 200 lux, sitting at the prompt and typing, it runs indefinitely; I think that means 120 µW or less for everything, screen included, while it waits for a key
- at 500 lux, programs average something like a 1 MHz clock, which is about what I grew up with
- in total darkness, 20 seconds with the picture up and the keys still working, then a tidy shutdown
- from completely dead, running again within 2 minutes at 300 lux

That last one worries me. I've read that harvester chips are very poor at starting from nothing, and if I put in a huge capacitor to survive the dark, it'll take forever to fill in the morning. Is there a clever way to have both?

The bit I really can't get wrong is the save. The processor has 8 kB of ordinary RAM that has to be copied into FRAM before the lights go out. It needs a warning with enough energy still in hand to finish, every time: cold, warm, old capacitor, someone mashing keys, screen halfway through a redraw. And if the light hovers right at the edge, I don't want it flickering on and off all afternoon, never getting anywhere. The interpreter would also like to know how much energy is stored, so it can slow down before it has to stop, but finding out mustn't eat a noticeable part of what we've got.

Same with the keys. With 30 of them, a finger resting on one through a whole lesson shouldn't drain it. They're surface-mount tactile switches on this same board, big enough for clumsy hands, 9 mm or more between centres. Fingerprints and chalk dust get everywhere, so leakage across the board matters when the whole thing lives on microamps.

The board is also the front panel: screen on top, cells in the middle, keys at the bottom, held in two hands. I've drawn the case around 100 x 165 mm, and everything on the back has to be under 5 mm tall. Think about where thumbs land, because one shaded cell shouldn't drag the others down with it.

There's a small header on the bottom edge with programming signals and a 3.3 V serial port, so a teacher can load programs from a laptop. The adapter may power the computer. When it's plugged in but the laptop is off, it mustn't suck the computer dry.

No sound, no backlight, no radio. Some teachers will want to repair these, so no parts with hidden pads if there's a sensible alternative, but I'd give that up to get the microwatts. Two layers if it works. What harvester, what storage, and how the warning is made, I leave to you.
