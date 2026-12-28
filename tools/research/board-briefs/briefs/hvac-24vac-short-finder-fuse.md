# Resettable electronic fuse that finds shorted thermostat wires

Finding one chafed thermostat wire can cost my air-conditioning students a whole box of 3 A blade fuses, and clip-on resettable breakers can let the transformer cook first. I'd like a handheld box that takes the fuse's place, survives any number of shorts, and shows which wire is bad.

It has a lead that plugs into the blade-fuse socket on the furnace board, a clip for C (common), and four clips for the Y, G, W and O wires. A five-position knob picks where the protected 24 V goes: back to the fuse socket for normal running, or to one of the four wires with the thermostat disconnected. If that wire is shorted, its own red light comes on and stays on until the student presses reset. A green light means it is holding. I want the student to turn the knob. Automatic scanning would bump somebody's compressor.

The supply is the 24 VAC transformer under test, 22 to 28 V, 50 or 60 Hz, 40 to 75 VA. There is no battery, no processor and no code. The thermostat cable may be 30 m.

It must carry 3 A continuously in a closed plastic case without getting uncomfortable to hold. A dead short, perhaps 10 to 25 A rms from these transformers, has to be cut off within about 1 ms of the current passing what a healthy contactor could draw, in either half of the cycle. But a healthy contactor pulls as much as 5 A rms for a few cycles while it closes, and that must not trip it. A lasting smaller overload may take around 100 ms. After a trip it may retry every couple of seconds, three times at most, then stay off.

Two things worry me. During a short the box's own supply collapses to almost nothing, just when it has to act and remember. And whatever it interrupts is inductive, transformer and coil alike, so the current it cuts off will push back hard.

Students will push the fuse plug in backwards and clip C to R. Neither may do damage. About 100 x 60 mm of board, and cheap enough to build twenty. How it senses, switches and times is up to you.
