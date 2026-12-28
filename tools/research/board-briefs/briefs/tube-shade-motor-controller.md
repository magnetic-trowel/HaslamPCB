# In-tube controller for a battery roller shade

**Product.** A retrofit roller shade for rented flats: everything lives inside the 32 mm aluminium tube, with no wall box and no account. It joins the customer's own smart home by Matter over Thread, with Bluetooth for setup.

**Space.** The tube's bore is 28 mm. A stationary plastic carrier inside it holds two 18650 cells end to end and, beyond them, a brushed gearmotor. The board lies lengthwise above the cells in the leftover segment: 18 mm wide at most, up to 190 mm long, with about 5 mm of component height along the middle and 3 mm at the edges. One end reaches the plastic end cap, where the USB-C socket, a push button and a status light must be. The other end stops just short of the motor's rear shaft, which carries a small two-pole magnet. The shaft runs parallel to the board and its axis is roughly 6 mm below it.

**Load.** The heaviest shade is 2 kg with a 1.8 m drop, about 0.3 Nm at the tube. The motor draws around 0.4 A lifting and 2 A stalled from the two-cell pack (6.0 to 8.4 V, 2.6 Ah).

**What it has to do**

- Move to any position and stop within 3 mm at the hem, for months without rehoming. The magnet turns a few hundred times per tube turn, so losing count is the real risk. People also tug shades by hand while the electronics are asleep, and we must either notice or be able to recover.
- Be quiet enough for a bedroom at dawn. The electronics must add no whine or click, including during slow, ramped starts and stops.
- Detect an obstruction or a child hanging on the hem from motor current and stop within 200 ms.
- Lower under control. On the way down the shade drives the motor and it becomes a generator. It must stay smooth and silent with a full pack, with an empty one, and if the battery protection has just disconnected.
- Run six months per charge at one full up-and-down a day. We estimate 4 Wh of the pack's 19 Wh goes on movement. Averaged over the day, everything else must stay below 200 µA from the pack while still answering a radio command within a second.

**Charging.** From any 5 V USB-C source, at 1 A or less, in about six hours, with the shade still usable. We also sell a thin window solar strip that plugs into the same socket. It manages 150 mA on a good day and collapses if asked for more. Cell balancing, temperature cut-off and over-discharge protection belong on this board. Behind summer glass the tube interior can reach 55 °C.

**Known difficulties.** The aluminium tube shields everything except the last centimetre or two at the cap, so that is the only place an antenna can work, and it shares that spot with a USB connector. Motor current travels most of the length of an 18 mm strip that also carries the radio, and the position sensor sits right beside a motor with its own stray field. Angle chips of the common kind expect to face the shaft end squarely, which this board cannot do.

**Open.** Position sensing method, motor drive, charger topology, radio chip or module (a pre-certified module is attractive if it fits), and layer count. We would like parts on one side only if that is achievable.
