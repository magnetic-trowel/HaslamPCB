# Four-camera selector for a Raspberry Pi 5 inspection stand

Four cameras look at a small printed gear from four sides, and a fifth looks down from above. The Raspberry Pi 5 inside this stand, built for our makerspace's Saturday club for teenagers, has two camera connectors, and one is taken by the overhead camera. All four side cameras therefore have to share the other. Please design the board on top of the Pi that does the sharing.

The side cameras are a mix of Raspberry Pi Camera Module 2 and Module 3. Each sends two MIPI data lanes plus a clock, at a little over 900 Mbit/s per lane. We only ever need one picture stream at a time. We do need speed: all four views in under a second, so changing camera has to cost less than 100 ms. That rules out powering up and configuring a camera every time we select it. All four stay powered, configured and possibly streaming while the Pi listens to one of them. Our script will pause the Pi's receiver around the changeover, so the board only has to switch cleanly and settle within a millisecond.

Connections:

- One ribbon to the Pi's camera port, about 150 mm.
- Four ribbons to the cameras, up to 300 mm each. All five connectors should be the 22-way, 0.5 mm type that the Pi 5 uses. We already own the 22-to-15-way ribbons for the cameras.
- The 40-pin header, for power and control.

Cameras of the same model answer at the same I2C address, so they need separating there too. We would like to use the four-port camera multiplexer support that already exists in Raspberry Pi's Linux. It expects a PCA9544 I2C switch at address 0x70. For the video, GPIO 18 high enables cameras 1 and 2, GPIO 17 high enables 3 and 4, and GPIO 4 picks the first (low) or second (high) of the pair.

Allow 250 mA at 3.3 V per camera, so 1 A in total, taken from the Pi's 5 V header pins. Children unplug things, sometimes with the power on. A camera that locks up, or a ribbon pushed in crooked, should not take down the Pi or the other three. We want to power-cycle each camera from software, and a light showing which one is selected.

What worries me is the ribbon path. A friend tried this with a cheap board and got torn, purple images that improved only when he shortened the cables. The signal here crosses two ribbons, their connectors and whatever switches you add. Meanwhile the three idle cameras may be sending at full rate a few millimetres away. Remember that the same wires also carry slower 1.2 V signalling between bursts. An unpowered camera must not load the shared path or be fed through its data pins.

The board should use the standard Raspberry Pi HAT outline and mounting holes, because the stand is already drilled. Two cameras sit on the left of the Pi and two on the right, so ribbons should leave on both sides. Print the camera numbers large, and mark which way the ribbon contacts face, our most common mistake.

The switch arrangement, the 3.3 V supply and the fault protection are up to you. We don't need to combine pictures, run two cameras at once, or support four-lane cameras.
