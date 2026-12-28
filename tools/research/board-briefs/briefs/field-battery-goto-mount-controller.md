# Two-axis go-to mount controller, 12 V field battery

**Need:** one board to replace an ESP32 module, a CNC shield and a loose boost converter on a home-built equatorial telescope mount. The present stack resets on cold nights. Firmware is OnStepX, so ESP32 stays.

**Motors:** two bipolar steppers, 200 steps/rev, 0.9 A per phase, 2.8 ohm. Reduction to the sky is 720:1 on both axes.

- Tracking: one sky revolution per sidereal day. Under two full steps per second, for hours.
- Slewing: 2 degrees per second, both axes together, about 240 rpm at the motor. Runs out of torque on 12 V, fine on 24 V.

**Power:** 12 V lead-acid or LiFePO4 pack on 3 m of thin lead. 10 to 14.6 V at the board, dips to 9 V when a slew starts. Someone will connect it backwards in the dark. The board makes its own 24 V for the motors, about 20 W total while slewing. A small battery has to last the night, so aim for under 5 W while tracking.

**Must not happen:**

- Logic reset during a slew. Position is lost and the night's alignment with it.
- Visible star trailing from rough microsteps. The boost converter will sit next to the motor drivers, and while tracking their currents are small and must stay smooth.

**Other connections:** Wi-Fi to a phone, with the antenna clear of the metal case. USB for firmware and planetarium software; the guide camera's corrections come that way too, so no guide port. Locking plugs for the motors and the battery.

**Environment:** -15 to 30 °C, heavy dew, no fan. No light on the board brighter than a dim red.

**Open:** driver choice, how the 24 V is made, board size. Two layers if you can. Limit switches, hand controller, focuser and dew heaters are out of scope.
