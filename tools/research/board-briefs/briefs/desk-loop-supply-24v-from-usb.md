# 24 V loop supply for the desk, from USB

**Need:** 24 V DC to power two-wire 4-20 mA transmitters while we configure and check them at a desk. Today we carry a bench supply around for a load of 20 mA. Replace it with something that lives in the laptop bag.

**Input:** USB-C socket, 5 V only. Has to work from any laptop port, old ones through an A-to-C cable included, so 500 mA is the ceiling at all times, start-up and shorted output included. Expect 4.5 V at the board on a poor cable.

**Output:** 24 V within 5 % at the sockets, 0 to 50 mA. That runs two transmitters, with room for one driving its fault current. Two 4 mm sockets on 19 mm centres. The user puts his own meter in series; no measuring on this board.

**Noise:** under 10 mV peak to peak at the sockets at 20 mA. Ripple goes straight through some transmitters into the reading, and then people blame the transmitter.

**Shorts:** clips touch several times a day. Limit at no more than 70 mA, hold it into a dead short all day, recover without help. No overshoot past 26 V when the short comes off. Nothing on the case too hot to hold.

**Off means off:** toggle switch on the front. Off = under 0.1 V at the sockets within a second, transmitter connected or not, USB still plugged in. The last unit was a small step-up module. Switched off, it still put nearly 5 V on the clips, and with a short on them it cooked: nothing in it could break the path from USB to output.

**Abuse:** somebody will clip it onto a loop that already has its own supply. Up to 30 V, either polarity, board powered or not. It must survive, and none of that may reach the laptop. A resettable fuse tripping is fine. Expect static too.

**Indication:** one light for output on, one for current limit.

**Not needed:** isolation from USB (the instruction sheet will say desk use with floating transmitters only), HART modem, adjustable voltage, battery.

Converter type, how the limit is done, and whether there is a filter or a linear stage after the converter: your call. Two layers.
