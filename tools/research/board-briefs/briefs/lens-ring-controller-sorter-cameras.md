# C-shaped lens controller for EF lenses on sorting-line cameras

The 36 machine-vision cameras over our parcel sorter wear second-hand Canon EF autofocus lenses because those are cheap and sharp, but an EF lens has no manual aperture and nobody can refocus one without a ladder and a stopped line. I want a controller inside the adapter ring between lens and camera, so focus and aperture can be set from the control room.

The board is an arc. The light path needs a clear 42 mm circle in the middle, the metal housing limits the outside to 62 mm diameter, and a 60 degree sector is missing where the bayonet lock lives. Everything has to pass along the remaining 10 mm band. Eight spring contacts face the lens on a 22.3 mm radius, 2.2 mm apart except for 3.5 mm between the third and fourth. Seen from the lens, the row is centred a quarter turn clockwise from the middle of the missing sector. Nothing else on that face may stand higher than 1 mm; the camera face allows 3.5 mm. Black solder mask, please, and any LED must be off in normal running, since stray light ends up in the picture.

Contact order, starting farthest from the missing sector: motor supply, lens present (grounded by the lens), motor return, logic supply, data to lens, data from lens, clock, logic return.

- Logic supply, 5 to 5.5 V, below 150 mA for our lenses.
- Motor supply, 5 to 6 V. Our older lenses take roughly 1.2 A for some tens of milliseconds when focus starts or hits its end stop.
- Signals are 5 V. The clock is around 80 kHz, idles high, and after each byte the lens itself pulls it low to say it is busy, which we must tolerate and see.

The other end is one cable, in a small locking connector that a technician can change with cold hands. It carries 12 to 24 V DC, a half-duplex RS-485 pair at 115.2 kbit/s with all 36 rings on the same 60 m run, and an exposure-active signal from the camera (opto-isolated output, up to 24 V). The ring must hold off any lens movement while exposure is active. The camera shares the feed, which can spare each ring 1 A at most, and must not notice a lens motor starting. Nor may the ring's own processor.

What has actually cost us downtime:

1. Fitting a lens with power on. The lens contacts wipe sideways across the springs as it turns, bridging neighbours. The first adapters we bought died this way, some taking the lens along. Contacts should be dead until a lens is seated, and any pair shorted together must be survivable.
2. A stalled focus motor left powered. It should be cut off in hardware even if the firmware has crashed.
3. Rings that forgot their address and focus position after a power cut. Both must come back unaided.

I also want USB for bench setup. The motor needn't run from it, but plugging in USB and the line supply together must be harmless.

Ambient is 5 to 45 °C and the ring is clamped against the camera's sensor block, so idle heat becomes image noise: the board itself should stay under 0.3 W with the lens at rest. The housing is bare aluminium at chassis potential, touching the board's rim.

STM32 is what our firmware person knows. Everything else, layer count included, is your decision.
