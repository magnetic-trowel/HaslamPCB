# Four-camera coax hub with a second output for the data logger

The capture box that brings four cameras into our small weeding robot has a dead port and has been discontinued. It also never did the thing we wanted most: when the robot steers into the crop, I want to replay exactly the frames the control computer saw. So I'd like to make our own replacement.

The four cameras are staying. Each is a 1928 x 1208, 12-bit raw, 30 frames per second module with a DS90UB953 serializer inside, on a 50 ohm coax of up to 8 m with a FAKRA code Z plug. Video comes down the coax at about 4 Gbit/s, a 50 Mbit/s control channel goes back up, and the same centre conductor carries the camera's power. The cameras take 9 to 14 V at their end and draw 2 W each, 3 W for a few milliseconds at start-up.

I've settled on the DS90UB960 deserializer, since it speaks to those cameras and can send the same stream out of both its CSI-2 ports. Both outputs should be four-lane MIPI on the 22-pin, 0.5 mm flat-cable connector used by the Raspberry Pi 5 and Jetson Orin Nano, with the pinout those boards expect and ribbons of up to 200 mm. The first goes to the robot's computer, which also does all the setup over the 3.3 V I2C on that ribbon. The second goes to the logger. It only listens, has its own supply and may be off, rebooting or unplugged while the robot is driving, and none of that may disturb the first output or the control bus.

Power is the robot's 24 V battery: 18 to 32 V in practice, with spikes to about 45 V when the wheel motors brake, and somebody will eventually connect it backwards.

The cable faults are what killed the old box. Coaxes get pinched, and connectors get plugged in live. A camera line shorted to its shield has to be cut off on its own while the other three keep streaming without a dropped frame. The computer needs to see which port failed and how much current each camera is drawing, and to be able to power-cycle one port.

There's also a sync input, a 5 V pulse at 30 Hz from our positioning receiver over 3 m of coax. All four shutters should start within 10 µs of each other on every pulse. That input should survive a brush with 24 V.

The part I'd worry about is where power joins the signal. Whatever feeds DC to each coax has to stay invisible to the data from the control channel's megahertz up to 2 GHz even at a camera's full current. Ripple from the supplies lands on the same wire as the control channel. Four of these feeds and ten MIPI pairs all crowd around one chip.

It lives in a sealed aluminium box beside the battery, -10 to 60 °C outside, no fan, bolted to a frame that shakes. Coaxes enter on one long side; the ribbons leave on the opposite one. Keep the board within 120 x 90 mm to fit the old plate. Four layers if the chip allows it, six if not.

Regulators, protection and coax power filters are your call. I'll write the driver configuration. No recording, compression or processing on this board.
