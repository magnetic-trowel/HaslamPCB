# Four-channel load-cell recorder for heartbeats felt through a bed

Our sleep lab wants to record breathing and heartbeat from someone asleep in an ordinary bed with nothing attached to them, and nobody sells the board for it. There is a load cell under each bed leg. Every heartbeat kicks the body slightly, and the legs feel it. Commercial weighing boards show me body weight and breathing nicely, but the heartbeat is mush.

The numbers explain why. Each cell is a 350 ohm bridge, 2 mV/V, rated 200 kg. Excited at 5 V, that is about 5 µV per newton. The heartbeat recoil is around a newton in total and splits across four legs, so I'm looking for roughly 1 µV riding on up to 5 mV of person, partner and mattress. What I need is noise below 50 nV rms referred to the bridge, from 1 to 20 Hz, on each channel. Breathing sits lower, from about 0.1 Hz, and I want that too. Slow drift over the night is fine; I can filter it.

All four channels must be sampled together, to within a millisecond, because we work out the person's position and the direction of the kick by comparing legs. 100 samples a second or more per channel would do. No taring in hardware, please: the full 200 kg on any one leg has to stay in range, since people sit on corners.

**Hookup.** The board sits in a small closed box under the middle of the bed. Each cell arrives on up to 3 m of shielded cable. Ours have four wires plus shield, but we may buy six-wire ones later, so give me terminals that take either. One cable of up to 10 m goes to a Raspberry Pi outside the room, carrying both data and power. I can put a 12 V, 1 A supply at the Pi end, and I'd expect something nearer 11 V to arrive. The Pi can have a USB adapter for whatever robust serial link you choose. I want raw samples with a counter, so that a lost packet is obvious.

There is also a sync input. On validation nights the ordinary sleep-recording system runs alongside, and it gives a 5 V pulse once a second on a BNC, good for about 10 mA. I need that edge timestamped against the samples to a millisecond. That system has electrodes on the volunteer, so the sync input must be isolated from everything on our board, and our board must not become a path between it and the Pi.

**What I've learned the hard way.** On our breadboard, a warm regulator a few centimetres from the input terminals gave a slow wander that looked exactly like breathing. At tens of nanovolts, every junction between two metals is a thermometer. The other surprise was the excitation: with someone lying down, a wobble of ten parts per million in it is already as big as my noise limit. And the bursts of data must not show up in the samples.

An indicator that all four cells are connected and in range would save us many wasted nights. It should be dark while recording, as people are trying to sleep.

This is research recording only, with no alarms and no diagnosis. Converter, processor, link and board size are up to you. We need five.
