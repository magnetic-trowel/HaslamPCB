# Climb-rate sensor for our club's thermal gliders

Our juniors fly 2 to 3 m thermal gliders with ordinary barometric varios. Pull up elevator and the vario cheers, so they circle in air that isn't rising. I want one that reports the change of height plus V²/2g, so trading speed for height reads as nothing.

It takes pitot and static from a tube on the fin through two 2 mm silicone hoses. Airspeed runs from 6 to 35 m/s. After filtering, 0.1 m/s of lift should stand out within about a second. Readings go down the receiver's FrSky S.Port wire (single-wire, inverted, 57,600 baud) and the transmitter makes the tone. Add USB for updates.

Power is the receiver rail, 4 to 8.4 V, shared with four servos that yank it about. Stay under 50 mA.

The fuselage pod is the difficulty. The board can be at most 22 mm wide and 60 mm long, with 12 mm of height including hoses, which must leave from the nose end; the three-wire servo lead (supply, ground, S.Port) from the tail end. Ten centimetres of height is only 1.2 Pa. Pod air pressure wanders with airspeed by more than that, sun comes through the thin glass skin and the warm receiver sits alongside. Any of these looks like lift.

Which sensors, how the height sensor gets its static air, and whether an accelerometer helps are up to you. 3D-printed parts are fine.
