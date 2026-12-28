# Bench exerciser for KSS-213 CD pickups

When a nineties CD player won't read, I need to know whether the pickup or the player is at fault before paying for a scarce replacement. This board replaces the player and puts the signals on my oscilloscope.

It covers one family, the Sony KSS-213 pickup on its KSM-213 deck. The pickup has its own photodiode amplifiers, runs from 5 V and wants a mid-supply reference. Its 16-way, 1 mm flat flex carries, from pin 1: reference, 5 V, E, D, A, B, C, F, ground, laser anode, monitor trimmer, monitor anode, focus+, tracking+, tracking−, focus−. The deck's 6-way JST PH has spindle on 1-2, sled 3-4, limit switch 5-6.

**Laser.** Healthy ones take 35 to 60 mA, the correct figure printed on the label. Regulate light through the pickup's monitor photodiode and show laser current to 1 mA; more than 10 % above the label means it's dying. I also need a separate ceiling, set from the label.

**Lens.** Focus and tracking coils are 7 ohm and rated 200 mA continuous. Sweep focus about ±1 mm at 1 to 5 Hz, then lock on command. The useful zone is 10 micrometres deep. Tracking can stay open loop.

**Motors.** Spindle 0 to 500 rpm by knob, 6 V maximum, about 300 mA to start. Sled both ways, 3 V. Show motor current: a stuck turntable looks just like a dead laser.

**Scope outputs, BNC.** Focus error, tracking error, and the RF sum of A to D at 1 V peak to peak, about twice what the pickup gives. It carries 196 to 720 kHz: keep it flat past 2 MHz, adding under 2 ns of jitter.

The danger is the laser. A microsecond of excess current ruins it, and so does static or a couple of volts backwards. Switch-on, mains loss, a flex pulled out live, or a lost monitor signal must all end with less current, never more. The coils share that flex and brushed motors share the board.

The beam is invisible, so give me a warning lamp and a lid-switch input that kills the laser in hardware.

Power is a 12 V, 1.5 A plug pack. Controls at the front, deck cables at the back. Analog or microcontroller, your choice.
