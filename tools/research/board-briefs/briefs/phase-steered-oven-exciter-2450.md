# Four-channel phase-steered exciter for a 2.45 GHz research oven

The research oven in our food-science lab has four antennas in the cavity, each fed by its own 250 W solid-state amplifier, and the researchers move the hot spots around by changing the phase between them. The amplifiers are fine. The thing driving them is a tray of evaluation boards, SMA jumpers and a USB hub. It drifts as the cabinet warms up, the hub drops out when the amplifiers key, and last spring a lasagne thawed at one corner, the match changed, and we lost two amplifier modules before the software noticed. I want one board to replace the tray.

**The RF side**

All four outputs come from one synthesizer, so they are always on the same frequency, settable from 2.40 to 2.50 GHz in 1 MHz steps or finer. The carrier must never leave that band, so outputs stay off until it is locked, and go off if lock is lost.

Our amplifier modules have about 32 dB of gain and want roughly +22 dBm for full power, on 50 ohm SMA. For each channel I need:

- phase over the full 360 degrees, in steps of 6 degrees or smaller
- level adjustable over at least 20 dB below maximum, in steps of about 0.5 dB, plus fully off
- relative phase that stays within 5 degrees of its calibrated value from 15 to 50 °C, once warm
- harmonics at least 30 dB down

Level changes may shift the phase if it is repeatable, because we can store a correction table on the board. Drift is what we can't correct. All four channels should take new settings together, within a few microseconds, up to 100 times a second.

**Watching the power**

Each amplifier has a dual directional coupler, 50 dB down, so there are eight detector inputs on SMA. 250 W forward shows up as +4 dBm. I want readings good to 1 dB after calibration from +4 down to -20 dBm, which is 1 W at the amplifier. The antennas also couple into each other, so a reflected input can briefly see more than its own amplifier's power; +15 dBm must not damage it.

Here is the nasty part. Outputs and detectors share one frequency, so no filter can separate them. An output at +22 dBm that leaks into a detector input only 60 dB down is already enough to spoil a -20 dBm reading by about a decibel, and the error changes with the phase setting, so it looks just like food moving. Leakage from one output to another likewise pulls the phase of whichever is set lower. Aim for 40 dB or better between outputs. Shield cans are fine if the lids come off.

**Shutting down**

The modules are only rated for a 2:1 mismatch at full power, which is about 28 W coming back. The trip must therefore be hardware, one per channel, with a threshold we can set between 10 and 100 W reflected. From the detector input crossing the threshold to that channel's drive being at least 40 dB down, I want 5 microseconds at the most. It latches, drops that channel's amplifier enable line as well, and records which channel tripped. Firmware can set the threshold and clear the latch, but a hung processor must not be able to stop a trip.

The oven door has two independent switch contacts on 5 m of wire. Either one opening kills all four channels without software, and so does a broken wire. This is in addition to the oven's own certified door interlock.

**Everything else**

- To each amplifier: an enable output, 5 V logic, high for on, low from power-up (the modules pull it down if unplugged), and an over-temperature input that is an open collector pulling low.
- To the control PC: wired Ethernet, 10/100 is plenty. No more USB in that cabinet. If the PC goes quiet for a second, all RF goes off.
- Local: a USB or serial service port, a lock light, and an RF-on and a trip light per channel visible from the front.
- Power: 24 V from an auxiliary supply that also runs the cabinet fans, so expect 20 to 28 V with fan noise on it. Keep the board under 15 W in total.

The processor is your choice, and so is the way you do phase and level, as long as I can still buy the parts.

It mounts flat on an aluminium plate in a cabinet that reaches 50 °C, next to the amplifier heatsinks, with a little airflow. Remember that at this frequency a millimetre of circuit board is around five degrees of phase, so if one channel sits in the warm corner beside a regulator and the others don't, I will see it. I would like the four outputs together on one edge, the detector inputs on another, and control and power on a third. Size is flexible up to about 200 x 160 mm.
