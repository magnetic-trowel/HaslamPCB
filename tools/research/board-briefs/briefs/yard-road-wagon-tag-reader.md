# One tag reader for sixteen roads of an H0 yard

Our club's yard has sixteen roads, and nobody ever remembers which wagon is on which. For years an old multi-antenna reader did the job, until it died, and nothing like it is sold any more. I'd like a new board that does the job properly.

Every wagon has an ISO 15693 sticker tag under its floor. Between the rails of each road sits a flat coil, and the board under the baseboard steps through all sixteen and tells the layout computer what it saw. Wagons are parked or creeping, so a complete round in half a second is plenty. That is about 30 ms per road, with time for one retry.

**The coils.** Only about 12 mm is clear between H0 rails, so mine are 12 x 25 mm, three turns on each side, roughly 1.3 uH. Each hangs on up to 1.5 m of thin 50 ohm coax. The coils are little PCBs, with room for two or three small capacitors if you want the tuning out there. Tuning on the main board is fine too, but tell me what goes where. Bear in mind that a tuned coil this size can have 50 V across it at half a watt. The rails sit right beside the coils and shift the tuning, and no two roads are quite the same, so each needs its own trim.

Reading distance is 5 to 12 mm, coil to tag. Some wagons have steel ballast plates, so leave some field in hand.

**What went wrong with the old one:**

- It reported wagons from the road next door. Tracks are about 60 mm apart, and the idle coils were still tuned, so they picked up the field and passed it along. A coil that isn't selected should be properly dead.
- It missed tags whenever locomotives were running. The rails carry the DCC signal, roughly ±15 V square wave at up to 5 A with microsecond edges, a couple of millimetres from my coil.
- One broken coil lead looked just like an empty road. I want to be told that a coil is open, shorted or badly off tune.

**The rest.** An ST25R3916B or similar for the reader, since I've used that family and it can measure its own antenna. Any microcontroller with a free toolchain will do. It reports over 10/100 Ethernet, with USB-C for loading firmware. Sixteen small lamps, one per road, lit when a tag is read, would save me much crawling.

Power is a separate 12 V, 1 A plug-in supply, not the track supply. A derailed wagon or a scuffed cable will sooner or later put a rail onto a coil's shield. That must not wreck the board, or the computer on the other end.

It screws to the underside of the baseboard in a dry clubroom that drops to 5 °C in winter. I'll be plugging in coax lying on my back, so the sixteen connectors want to be in numbered order along one or two edges, spaced for fingers, and tougher than the tiny snap-on type used inside laptops. Ethernet, USB and power go on another edge. Up to 200 x 100 mm.

How you switch one reader among sixteen coils is the real question here, and I leave it to you. The computer software is my job.
