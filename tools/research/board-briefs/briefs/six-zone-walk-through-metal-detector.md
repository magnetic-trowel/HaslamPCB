# Electronics for a six-zone walk-through metal detector

Hi,

The frames and coils of a walk-through metal detector last for decades; the electronics don't, and the makers won't sell boards. I'd like one new main board that drops into the arches we refurbish for event venues, recycling plants and electronics factories, and that we can still repair in ten years.

**What it does**

One post holds a tall transmit coil. The other holds six receive coils stacked from ankle to head. The board drives a current through the big coil, cuts it off sharply, and then listens on all six receivers for the eddy currents dying away in any metal between the posts. The strongest zones light up on a column of lamps, so the guard knows whether to look at a pocket or a shoe.

The opening is 760 mm. The target is a folding pocket knife at the centre, at any height, moving at anything from 0.2 to 2 m/s. An ordinary belt buckle should be possible to tune out. I know those overlap, so please give our firmware the shape of the decay to work with, at several delays after switch-off, and not only one number per zone.

**The coils (ours, fixed)**

- Transmit: 300 µH, 0.8 ohm including 2 m of cable. We want 6 A peak, about 400 pulses a second.
- Six receive coils: about 1.3 mH and 4 ohm each, on screened twisted pairs of 1 to 5 m.

**The difficult part**

The transmit current has to be gone in about 5 µs, which means the coil kicks up to around 400 V. Each pulse holds 5.4 mJ, so a little over 2 W has to go somewhere all day. The kick puts 10 to 20 V on each receiver. By 30 µs after switch-off the receivers must have settled, because the knife at centre is only a few tens of microvolts and fades with a time constant of roughly 100 µs. I'd like noise referred to the receive coil under 1 µV RMS once about 100 ms of pulses are averaged. Anything still ringing, recovering or warming up in that window looks exactly like metal. A buckle right against the post may overload its zone, but it mustn't blind the neighbours or the next pulse.

**Where it lives**

Doorways, so: steel in the floor, a metal door swinging nearby, mains wiring at 50 or 60 Hz, LED lighting and card terminals. Slow or fixed offsets need to be told apart from a person walking through.

Venues also put up to four arches in a row, sometimes a metre apart. Unsynchronised, each one hears its neighbour's pulse. I need a sync link from arch to arch, up to 20 m of cable overall, that holds the firing instants within 1 µs. If the cable is cut, an arch should carry on alone and say so.

**Everything else it connects to**

| What | Details |
|---|---|
| Supply | 24 V, 60 W external brick, or a pair of lead-acid batteries, so 21 to 29 V |
| Lamp columns | two posts, six zones each, 24 V, 100 mA per zone, brightness adjustable |
| Sounder | 24 V, 200 mA |
| Beam sensors | two, 24 V with open-collector outputs, for direction and people counting |
| Guard's panel | small display and keypad on 3 m of cable: 5 V at 200 mA plus a serial link that survives that length |
| Relay contact | dry, 30 V 1 A, for a gate or camera |
| Network | wired 100 Mbit Ethernet for counts and settings |

No radio, please. All six lamps on both columns can be lit while we are measuring, so their dimming is one more thing the receivers will hear.

**People with pacemakers**

They will walk through. We certify the arch for a maximum field, so the peak coil current and the longest pulse need a limit that firmware can't override. If the processor hangs, or the switch or coil fails, the transmitter must stop and stay stopped, with a fault shown. The connector carrying the coil voltage should also be one that a technician can't touch with the power on or swap with a receiver.

**Fitting it in**

The board sits in the crosspiece above people's heads, in a plastic tray 260 x 110 mm with 35 mm of height, no fan, 0 to 45 °C. Transmit cable leaves at one end, the receivers at the other. The rest can go along the long side.

**Yours to decide**

The coil driver and what happens to the pulse energy, whether each receiver gets its own converter or they share, the processor, the supplies, and how the pulses are timed or alternated to reject mains. Our firmware person is comfortable on ARM Cortex-M. Please leave test points on every receive channel and on the coil current; that's how we'll keep these alive. Parts from ordinary distributors, please. Coils, frame, lamps and detection software are on our side.

Shout if any numbers don't add up.
