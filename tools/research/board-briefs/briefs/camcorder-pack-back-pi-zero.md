# Camcorder-pack back for a Pi Zero 2 W

Our small field sound recorders, built fifty at a time, have a Raspberry Pi Zero 2 W and a USB audio interface inside. Customers already own the Sony-style NP-F packs that camera crews use. I want one board between the two: Pi on one face, pack sliding onto the other, no loose wires for a customer to break.

**The pack.** Two lithium-ion cells in series, 8.4 V full and about 6 V empty. The big ones hold about 47 Wh, weigh 320 g and measure roughly 71 x 39 x 60 mm. So the pack is larger than the Pi, which is 65 x 30 mm. The board may grow to the pack's footprint but no further. The Pi mounts by its own four holes and its 40-pin header. For the pack, use a commonly sold plastic NP-F adapter plate with sprung contacts, screwed to the board. Its back is flat, so whatever pokes through under it has to be dealt with. The pack's weight should go into screws, not solder joints.

**Power out.** 5.1 V at up to 2 A into the Pi's 5 V header pins, right down to an empty pack. A recorder normally draws about 2 W and I'd like 20 hours of that from a 47 Wh pack, so light-load efficiency counts as much as the full-load figure. At 2 A the heat has nowhere obvious to go: there is a plastic plate and a warm battery on one side and a Pi on the other. Nothing on the board should pass 85 °C in a 35 °C afternoon.

**One button.**

- Off: a press starts the Pi.
- Running: a short press shows charge on four LEDs for a few seconds.
- Running: a two-second hold asks the Pi to shut down. Power goes only once it has finished.
- Frozen Pi: a ten-second hold cuts power regardless.

A pack running low must go through the same clean shutdown, early enough that the pack's own protection never gets there first. Raspberry Pi OS has standard overlays for a shutdown request and a "safe to cut power" signal, and I'd like to use those rather than write a driver. The Pi does not drive that signal pin until it has booted, and that must not turn the recorder off.

**Off means off.** These sit in a kit bag for months with the pack on. Under 10 µA from the pack, please, including the charge gauge and anything that leaks into an unpowered Pi through its GPIO. Sliding a pack on makes the contacts chatter, and that must not switch the unit on.

**Someone will plug in USB.** The Zero's micro-USB power socket joins straight to the same 5 V pins. A customer will connect a phone charger with the pack fitted. Nothing may be damaged, and no current may be pushed into the pack.

Keep the Zero's card slot and sockets usable, and leave as many GPIO free as you can. Its Wi-Fi antenna is on the board itself, and we use it to reach a phone across a room, so please think about what ends up behind it.

Packs are charged on their own chargers, so there is no charging here. We don't need the official HAT+ badge or its ID memory. Converter and button logic are your choice. Two layers if it works.
