# Feather add-on for a 12 V tank sensor on a long cable

The level sensors on our water tanks want 12 V and talk Modbus over RS-485. There is no mains nearby, so an Adafruit Feather with a LiPo cell will wake up every 15 minutes, power the sensor for a few seconds, read it and go back to sleep.

I need the wing that goes on top of the Feather. It makes 12 V at up to 100 mA from the battery pin, anywhere from 3.3 to 4.2 V, and handles the RS-485 at 9600 baud over 30 m of four-core cable. The Feather's logic is 3.3 V. Some sensors have 100 µF inside, and switching one on must not reset the Feather.

When it's off it has to be properly off: under 5 µA from the battery for the whole wing, with no battery voltage creeping out to the sensor.

The cable is where things go wrong. It gets terminated in the rain by whoever is on shift, so sooner or later the 12 V lands on a data wire or gets shorted to ground. Fix the wiring and it should work. The run is outdoors, so expect surges from distant lightning too.

Standard wing size, 0.9 x 2.0 inches, with the normal Feather headers. Put a four-way screw terminal at one end, clear of the Feather's USB and battery sockets, and mark it in plain words.
