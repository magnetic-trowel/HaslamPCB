# Battery-free replacement for the 8K score RAM in old pinball machines

I have lost two pinball boards to leaking AA cells, and the only reason the cells are there is to hold high scores and settings in an 8K x 8 static RAM. I want a little board that plugs into the RAM's socket and remembers by itself, so the batteries can come out for good. If it works I will build a couple of hundred for people who can swap a socketed chip but not modify a circuit board.

It replaces a 6264 in a 28-pin, 0.6 inch wide DIP socket. The processors are 1 to 2 MHz 8-bit types and the original RAMs were 150 ns.

Byte-wide FRAM is the obvious memory, but it isn't quite a RAM:

- It captures the address when chip enable falls. Some of these machines hold chip enable low and just change the address, or let it glitch between cycles. My first try, a bare chip on an adapter, worked in one game and scrambled another.
- The ones that will run below 4.5 V want nearly CMOS high levels. An old TTL bus may only promise 2.4 V.
- The 6264 has a second, active-high enable on pin 26. Depending on the machine it is tied high, used as a memory-protect line, or left open. Open has to count as enabled.

Power comes only from the socket. Some boards feed it through the old battery diode, so expect 4.2 to 5.25 V while the bus still swings to the full 5 V. At switch-off it sags slowly and the processor writes rubbish on its way down. An access already started must finish and no new one may begin. The machines hold reset for at least 100 ms at power-up. Success is a thousand random power cuts with the memory intact.

Keep it to 36 x 19 mm and 9 mm above the socket; other chips crowd round. The pins must suit an ordinary worn socket without spreading its contacts.

No firmware, please, and no jumpers if possible. Parallel FRAM is often out of stock at the assembler, so tell me if the memory needs buying elsewhere. Boards that keep decryption keys in battery RAM are not part of this.
