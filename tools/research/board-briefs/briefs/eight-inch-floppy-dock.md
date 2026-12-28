# One-box dock for reading 8 inch floppy drives over USB

About 200 eight inch disks have landed on my bench, mostly CP/M with some from a lab's PDP-11, along with two Shugart SA800 drives. At the moment reading one takes a bench supply, a second supply, an adapter board, a flux reader and a lot of crossed fingers. I'd like a single board that does the lot: 24 V brick in, drive on the other side, USB to the laptop.

The drive wants quite a bit. Going by the Shugart manual:

| Rail | Tolerance | Current, max | Ripple p-p |
|---|---|---|---|
| +24 V | ±1.2 V | 1.7 A | 100 mV |
| +5 V | ±0.25 V | 1.0 A | 50 mV |
| -5 V | ±0.25 V | 70 mA | 50 mV |

The brick would be a regulated 24 V, 3 A one that holds within 2%, but its own ripple is probably worse than the drive allows. The manual also insists the 24 V return is a separate wire, joined to the other grounds only back at the supply, which I suppose is now this board. The spindle motor runs from the mains through its own cable. No mains on this board, please.

Signals are the standard 50-way ribbon, up to 3 m. Everything is active low, open collector, 5 V, with 150 ohm pull-ups at the receiving end, and a drive input can ask for up to 40 mA. I need four drive selects, step, direction, head load, write data and write gate going out, and index, track 0, ready, write protect and raw read data coming back. Some other makes want a reduced-write-current line for the inner tracks too, so please allow for it. One drive powered at a time is fine.

For reading I don't want any decoding, only the time between flux transitions, sent to the PC for as many turns as I ask. That can mean 500,000 transitions a second at worst, continuously, with nothing dropped. I'd like 25 ns resolution and jitter well under 50 ns, with index pulses on the same timebase. Any MCU with USB is fine, as I'm writing the firmware from scratch.

Now the scary part. Write gate is active when it's *low*, so a drive that sees that line sag while power is coming up, or while my MCU is still booting, can wipe a stripe off a disk nobody else has a copy of. I want it to be impossible for the board to write unless a physical jumper is fitted, and even with the jumper there must be no blip on that line at power up, at power down, if I yank the brick mid-read, or if USB is there and the 24 V isn't. A light that shows writing is armed would help my nerves.

The other thing I've been bitten by: when the head-load solenoid lets go or the stepper starts, my present setup gets glitches in the flux timing. All that current is switching a few inches from the signal I'm timing, and it comes back along the ribbon and power cable grounds.

Drive power should be switched from the PC, with a short on any rail shutting off rather than cooking a 1970s drive or the laptop. No size limit, it's a bench thing. I'd like to solder the big connectors myself. Two layers if you think that's sensible?
