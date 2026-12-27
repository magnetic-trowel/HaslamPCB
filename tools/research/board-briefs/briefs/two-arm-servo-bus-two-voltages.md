# One USB board for a pair of teaching robot arms

In our robotics course each bench has two small arms. A student moves the leader by hand and the follower copies it. Both use six STS3215 smart servos in a daisy chain, but the leader has the 7.4 V version and the follower the stronger 12 V one. Today that means two adapter boards, two power bricks and two USB cables per bench, and every term somebody swaps the bricks. The adapters pass their input straight through, so the 7.4 V servos get 12 V.

I'd like one board per bench: a single 12 V, 10 A supply, one USB-C cable to the laptop, and one port for each arm.

**Data.** The laptop should see two ordinary serial ports, one per arm, without a special driver on Windows or Linux. Each servo chain has a single data wire that carries both directions at 1 Mbit/s, TTL levels, with ground and power beside it. The board has to change direction by itself, because the existing software knows nothing about it. A servo may answer within microseconds of the last bit it receives. A chain is about 1.5 m of thin unscreened wire, with no termination. We poll both arms at 100 Hz or better, and a corrupted packet shows up as a twitch.

**Power.** The leader port needs 5 A. Its servos are rated 6 to 7.4 V, so 7.4 V is the ceiling, including at switch-on, at plug-in and when a student whips the arm round and the motors generate. The follower gets the 12 V supply directly and normally stays below 5 A. But one stalled 12 V servo takes 2.7 A, so six could ask for 16 A. An overload or a short on one arm should shut off that arm only, light its lamp and leave the other arm and the USB connection alone. Switching it back on by hand is fine. USB power must never feed the servos, nor the 12 V supply find its way into the laptop.

**Wrong port.** This is the one I care about most. All the servos use the same three-pin plug. If the 7.4 V arm goes into the 12 V port, nothing may be damaged. I'm open on how. Different first leads for the two arms are acceptable, and we would make those up ourselves. So is a port that finds out what is connected before it applies 12 V. A printed warning is not an answer; we have tried that.

Students also plug and unplug chains with the power on. The instructions tell them not to. The contacts don't always mate in a helpful order, so the data pin has to survive that, and the other arm should carry on working.

**The rest.** The board is clamped at the back of the bench in a printed case without a fan, and people will touch it. Please keep the outside comfortable with the leader port at full load. All cables should leave along one long edge, and I'd like a power lamp for each arm.

We can program a small microcontroller if you decide on one, but a board that needs no firmware from us would be welcome.
