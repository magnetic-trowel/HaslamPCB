# Three-inhibit power switch card for a student satellite

The inhibit card our club flew twice is no longer made. Its one job: nothing in the satellite gets power until it has left the dispenser and the red-tagged pin is out. No processor, no firmware.

Two sources pass through it. The battery is two lithium-ion cells, 6.0 to 8.4 V, 4 A continuous. The solar panels arrive already combined, up to 13 V open-circuit and 1 A. Each source gets three switches in series on its way to the satellite's power system, with less than 100 mV lost across the card at full current. In orbit, charging current of up to 1 A flows back through the battery switches.

Three plunger switches sit in the satellite's feet, on 20 cm wires. Each closes when its foot is free, and each controls one inhibit in both sources. A broken wire must read as "still in the dispenser". A fourth contact, closed while the safety pin is in, holds everything off whatever the plungers say.

The launch people will ask whether the three are truly independent, so no single failed part may turn on more than one inhibit. Current must not sneak round either: not backwards through a transistor, not from panels to battery, not through the access port's umbilical contacts, which charge the battery at up to 1 A while the satellite stays dead.

During the months before launch the card may take 1 µA from the battery in total. In orbit, under 100 µA.

Launch vibration can bounce a plunger for a few milliseconds and that must not wake anything. In orbit, if a plunger is pressed again for more than 100 ms, the output must fall below 1 V so that the computer truly restarts, because its transmit timer has to begin again. The load has about 1000 µF on it, and the battery's protection opens at 10 A.

An inspector with an ordinary multimeter, working only through the access port, must be able to show each inhibit is open, and see each one work in turn while the other two still block. A slipped probe there must not bypass anything.

Up to 50 x 50 mm, bolted to the frame, -20 to +60 °C, in vacuum. Locking connectors.
