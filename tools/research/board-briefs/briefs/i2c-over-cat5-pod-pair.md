# I2C down fifty metres of CAT5, one pod at each end

We hang ordinary I2C sensors in growth rooms, up to 50 m of CAT5 away from the controller. Bus buffers gave out at around ten metres. I want a small pod for each end that carries clock and data as two differential pairs, with no microcontroller and no firmware change.

Both ends use the same board; a jumper to say which end it is would be fine. Each has an RJ45 and a 4-way 2.54 mm header with 3.3 V, ground, SDA and SCL. The controller puts its own 3.3 V on that header, a few milliamps at most, so the near pod also takes in 5 V on two screw terminals (4.75 V at worst, 500 mA available). The far end gets its power down the cable and must supply the sensor with 3.3 V within 5 %, at up to 50 mA.

Do the cable sum first. With two pairs for power, 50 m is close to 5 ohms round trip, and the far pod draws most while it is driving both lines low.

The bus runs at 100 kHz. Data must pass both ways, acknowledge bits included, and still meet standard-mode setup time with the full cable delay out and back. Two things have caught people out with this scheme. The return path can feed a low back into its own driver and hold the bus down for ever. And many bus transceivers release the line after about a millisecond of continuous low, while one of our humidity sensors stretches the clock for 15 ms during a conversion. That stretch has to reach the controller intact.

Low levels at both headers must be readable by plain 3.3 V CMOS parts, and a sensor with a weak pull-down must still be able to signal back.

The rooms are dry in winter and people hot-plug the cables, so expect 8 kV contact discharge on the RJ45. Someone will also plug a pod into an Ethernet switch one day; neither should be damaged.

Keep each pod near 25 x 45 mm, RJ45 on one short end and header on the other. Two layers preferred. 400 kHz is not needed, nor isolation.
