# Hot-shoe guard for old high-voltage flashguns

Our photography school lends out 1970s flashguns. Students slide them onto digital cameras, and some cameras come back with a dead hot shoe. The old guns can put more than 300 V on the centre contact, a few with reversed polarity, and some of our cameras are only rated for 6 V. I want a thin adapter that stays on the flash: camera shoe below, flash shoe on top, this board sandwiched between.

When the camera closes its contact, the board fires the flash. The camera's centre contact must never see more than 5 V or 1 mA from us, and never a reversed voltage, including while the flash is being slid on and if the main switching part fails shorted. The camera's switch is electronic, so don't assume a perfect short: allow for up to 1 V across it when closed and a microamp leaking when open.

It should work with anything from 24 to 400 V, centre positive or centre negative, with no selector. Below 24 V it may do nothing, but must do no harm. Firing means dumping the flash's small trigger capacitor, around 0.1 µF, through its trigger transformer: amps for a few microseconds, as hard as a metal contact would, or the tube won't light. Delay under 100 µs.

No battery: they come back flat, and then the student removes the adapter. It has to live on what the flash offers: the trigger voltage often comes through a megohm or more, and every microamp makes it sag, so draw under 5 µA in total at any voltage. Leakage counts. It should be ready within a second of the flash being ready, and must not fire by itself when a charged gun is pushed on and 300 V arrives all at once.

The shoes follow ISO 518, and the adapter should add no more than 10 mm of height, with metal plates carrying the flash's weight. The board is roughly the size of a postage stamp, with the 400 V contact directly above the camera's. Expect sweaty hands and pocket lint.

Single centre contact only, manual flash; no dedicated TTL pins, no mains studio heads. We'll make fifty; keep it cheap.
