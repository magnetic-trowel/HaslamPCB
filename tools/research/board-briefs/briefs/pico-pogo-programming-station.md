# Pogo-pin programming station with a Pico inside

Programming a batch of fifty small boards is the worst evening of my month. Clip on a lead, start the script, squint at the terminal, unclip, wonder whether I've already done this one. I want to press a board onto spring pins, push one button and get a green or a red light.

**How it goes together.** A Raspberry Pi Pico plugs into sockets on your board, so that I can swap it when I kill it. It should take a Pico 2 as well. The spring pins aren't on your board. Each of my products gets its own drilled plate with pins in it, joined to the station by a 10-way ribbon up to 15 cm long. The ribbon carries target power, ground, the programming lines, a serial receive line for the target's self-test message, and a contact that closes when the lid is down.

**Targets.** Some are ARM chips programmed over SWD, others small AVRs on one-wire UPDI. They run at 1.8, 3.3 or 5 V. The Pico only speaks 3.3 V, so every signal needs translating to whatever the target runs at, and both SWDIO and UPDI are driven from either end of the same wire. SWD at 1 MHz is quick enough. UPDI can go at 225 kbaud.

I don't want a voltage knob, because I'd leave it in the wrong place. The plate should tell the station which voltage it needs, and a missing or half-seated ribbon should mean no power at all.

**The important bit.** Some boards arrive with a solder bridge, and now and then I put one in backwards. Finding out must not cost me the board, the Pico or the USB port. So start gently: feed no more than 10 mA and see whether the supply comes up as it should. My blank boards draw under 3 mA and carry up to 100 µF, so a good one gets there in well under a tenth of a second. Only then allow full power, up to 300 mA, cut off within a millisecond of an overload without waiting for the Pico's code. Please think about what a backwards chip looks like to a gentle supply. It isn't a dead short.

I'd also like the current reading, within 10 % from 5 to 300 mA, because a board that programs perfectly but draws twice the usual current is a fail too.

When no test is running, everything on the pins must be dead: no supply, no leftover charge, and no signal line feeding the target through its protection diodes. My thumb will be on those pins fifty times a night, in a dry room with carpet.

**Power** comes only from the Pico's own USB socket, a laptop or a phone charger, and the total should stay under 500 mA. For 5 V targets, whatever USB gives less 0.3 V is fine.

**On the front edge:** one big button, pass and fail lamps I can see across the bench, and a small buzzer. The Pico's USB socket and its BOOTSEL button need to stay reachable. The images sit in the Pico's flash, and I'll write the code. Two layers, and a size that sits happily under a plate of about 100 x 80 mm.
