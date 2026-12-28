# Lens motor driver for a Raspberry Pi wildlife camera

My final-year project is a camera that watches a nest box day and night. The lens is a motorised CS-mount type with three tiny steppers inside, for zoom, focus and iris, and a filter that slides in front of the sensor by day to block infrared. I need the board that drives it all. The lens leads are bare wires, so pick any plug.

It sits a few millimetres behind the image sensor board, so it can be 25 x 45 mm at most. One four-wire lead, 20 cm, goes to the Pi: 5 V, ground and 3.3 V I2C.

The steppers are 5 V bipolar types with about 50 ohms per winding, so 100 mA each. Only one needs to move at a time, up to 800 steps a second. There are no position switches; I home against the end stops.

The filter has a single coil and stays where it was last put. It wants a 100 ms push, one direction or the other, at up to 300 mA. Left on, it cooks. The pulse has to end on time even if the Pi crashes halfway or the I2C bus locks up, and the motors should switch off too.

I refocus while recording. Motor current mustn't draw stripes in the picture, and warmth reaches the sensor as noise, so at rest I want the board under 50 mW.
