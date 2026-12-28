# Filter wheel and focuser board for an astronomy camera

One board has to turn the filter wheel I machine for amateur astronomers and drive the focuser. It mounts inside the wheel housing, right in front of the camera, in a 60 x 40 mm pocket with 9 mm of height. The wheel turns just above it.

Both motors are small geared bipolar steppers, 12 V, 0.3 A per phase. Only one moves at a time. The focuser hangs on a 30 cm lead. Power comes from the camera's 12 V lead, 11 to 14 V. Commands come over USB.

The wheel has seven positions and I can press in magnets wherever you ask. It must return to the same spot within 0.2 mm at the filter centres, about 55 mm out, or dust shadows stop matching the calibration frames. No optical sensors and no lights of any kind, not even a power LED: exposures last ten minutes.

After a move the gearing holds everything, so both motors go completely dead. During an exposure I want under 100 mW used on the board and nothing on it chopping current.

People trip over cables. If 12 V, USB or both vanish halfway through a move, the board must still know the focuser position afterwards to within a few full steps, with no trip to an end stop. Beware that 12 V can die while USB keeps the processor counting steps the motor never made.

Parts are yours.
