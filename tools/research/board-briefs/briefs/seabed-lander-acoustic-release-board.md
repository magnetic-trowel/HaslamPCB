# Acoustic release electronics for a seabed lander

Hi,

The lander is a frame of instruments held on the seabed by a ballast weight. After about 400 days we come back with a ship and call it. It should answer so we can find the range, and on command open the hook and float up. If it lets go early we lose a year of data. If it never lets go we lose the lander.

## Sound

One ceramic transducer, resonant near 11 kHz, does both jobs. It looks like 10 nF, with about 500 ohms in parallel at resonance.

- **Listening:** coded commands between 8 and 14 kHz. At 3 km we expect around 100 µV rms at the transducer; please decode down to 20 µV, through ship noise and dolphins.
- **Replying:** a 10 ms ping at 20 W electrical, roughly 300 V peak to peak. It leaves a fixed time after the command arrives, steady to 0.3 ms, because that delay goes straight into our range figure. We may ask every 5 seconds.

So the microvolt input hangs on the same two terminals as those 300 volts. It must be listening again within 50 ms of every ping. The ceramic also makes its own voltage when knocked on deck, even switched off.

## Batteries

The main pack is primary lithium, 7 Ah, 12 V nominal but anywhere from 8 to 13 V with age, cold and load. It is happy at 2 A and sags badly beyond that.

Listening should average under 1 mW from the pack, all losses included. Deployments slip (one lander waited two years) and I want most of the energy kept for the release.

## The release

One board for both our hooks:

- a 12 V gearmotor, 1.2 A running, 5 A if stalled, about 15 seconds to open, with an end switch at each end of travel;
- a corrosion link: 0.5 A DC through a wire in seawater, needing up to 6 V, for up to ten minutes.

Motor landers carry a link as well, as a spare way out. After a motor release the board should ping whether the hook really opened, and retry if not.

Six landers may be within earshot, so each has its own code. Release takes two commands, arm then release, within a minute. Beyond that, no single stuck transistor, crashed processor or battery dip may move the hook, including while the supply collapses or comes back.

If the main electronics die, a small independent timer on its own 12 V, 1.5 Ah pack fires the link at a date set before launch. It should share as little as possible with the main side, and must not become a new way to release early.

## Housing

The board slides into a tube of 76 mm bore: at most 65 mm wide and 200 mm long. Transducer, hook and batteries connect at one end. At the other a 3.3 V serial port for code, date and log. Seabed is 2 to 4 °C, a tube in the sun 50 °C, and salt air gets in whenever we open it.

A visible sign that it is armed, and a safe way to test the hook circuit on deck, would help.

## Up to you

Receiver, processor, transmitter, energy storage, and how the two release paths join. The deck unit, housing and hooks exist, and we can change the command coding if you propose something better.

Thanks!
