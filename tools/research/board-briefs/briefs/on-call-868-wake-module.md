# Radio doorbell module that wakes a sleeping sensor

Roughly 300 leak and temperature sensors sit behind bath panels and in risers in the flats we manage. To save the battery they only report every six hours. When a tenant rings about water I want to stand in the corridor and call a sensor by its number. Leaving its proper radio listening would flatten the cell in weeks, so I need an add-on that only listens for its own number.

The chap who makes our sensor boards will solder this on like a postage stamp. It should be about 18 x 22 mm with solderable half-holes round the edge, parts on top only, no more than 3 mm tall. He gives it:

- 2.2 to 3.6 V straight from a lithium cell, which sags when his main radio transmits
- the aerial, 50 ohm, through a switch on his board. His own transmitter leaks through it, so the input has to survive +10 dBm
- a wake line, which the module drives high when its number is called, and a line back to clear it
- two or three wires for setting the number and for loading code if there is a processor on it

The caller is our own handheld, and we control what it sends. It works in the 869.4 to 869.65 MHz slot at up to 500 mW and can only switch its carrier on and off. Pick whatever speed and pattern suit the receiver, with at least 16 bits of address. A call should wake the right sensor within 100 ms and must not wake its neighbours.

What I need from it:

- hears a call at -55 dBm at the aerial pad, nine times out of ten. By our sums that is about 20 m through partition walls
- draws 1.5 uA or less while listening, on average, in a quiet building, and stays under 5 uA in a busy one
- no more than one false wake a day
- works from -10 to +50 °C, sometimes damp

I'm told the way to do this is a plain diode detector with no powered radio stage, and that at this level it gives only a fraction of a millivolt. Telling that from nothing at all, on this little current and over the whole temperature range, is one hard job. The other is tuning. Our home-made attempt was deaf: on an instrument it turned out a couple of hundred MHz too low, though the sums on paper were right. I'd like the first batch to land near enough that it can be put right by swapping a part or two, with a sensible way to connect a test lead and see where it is.

Phones are the other nuisance. A tenant's mobile a metre away is far stronger than our handheld. The module may go deaf while that is happening, but it shouldn't keep waking the host.

The number has to survive a flat battery. How it gets checked, by a small processor, a ready-made decoder chip or plain logic, is up to you, and so is whether a filter at the front earns the signal it costs. Nothing should need hand-tuning on each unit. The aerial, the main radio and the handheld are not part of this job.
